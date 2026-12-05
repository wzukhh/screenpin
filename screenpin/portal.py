"""Read a single frame per authorized display through the ScreenCast portal."""
from contextlib import ExitStack
import os
from pathlib import Path
import uuid

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gio, GLib, Gst

PORTAL = 'org.freedesktop.portal.Desktop'
PATH = '/org/freedesktop/portal/desktop'
CAST = 'org.freedesktop.portal.ScreenCast'
APP_ID = 'io.github.wzukhh.ScreenPin'


def capture_connection():
    # GTK can use the shared connection before capture. The registry requires
    # Register to be the first portal call on this specific connection.
    bus = Gio.DBusConnection.new_for_address_sync(
        Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None),
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
        Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
    try:
        bus.call_sync(PORTAL, PATH, 'org.freedesktop.host.portal.Registry', 'Register',
                      GLib.Variant('(sa{sv})', (APP_ID, {})), None,
                      Gio.DBusCallFlags.NONE, 3000, None)
    except GLib.Error:
        bus.close_sync(None)
        raise
    return bus


def request(bus, context, method, signature, args, options):
    token = 'screenpin_' + uuid.uuid4().hex
    options['handle_token'] = GLib.Variant('s', token)
    sender = bus.get_unique_name()[1:].replace('.', '_')
    path = f'{PATH}/request/{sender}/{token}'
    loop = GLib.MainLoop.new(context, False)
    responses = []

    def received(connection, name, object_path, interface, signal, parameters):
        responses.append(parameters.unpack())
        loop.quit()

    sub = bus.signal_subscribe(PORTAL, 'org.freedesktop.portal.Request', 'Response',
                               path, None, Gio.DBusSignalFlags.NONE, received)
    timer = GLib.timeout_source_new_seconds(120)
    timer.set_callback(lambda *_: loop.quit() or False)
    timer.attach(context)
    try:
        reply = bus.call_sync(PORTAL, PATH, CAST, method,
                              GLib.Variant(signature, (*args, options)), None,
                              Gio.DBusCallFlags.NONE, 5000, None)
        if reply.unpack()[0] != path:
            raise ValueError('系统返回了意外的共享请求标识。')
        loop.run()
        if not responses:
            raise ValueError('等待显示器授权超时，请重新按 F1。')
        status, result = responses[0]
        if status == 1:
            raise InterruptedError()
        if status:
            raise ValueError(f'GNOME 未能完成 {method}（{status}）。')
        return result
    finally:
        timer.destroy()
        bus.signal_unsubscribe(sub)


def grab_frames(bus, session, streams):
    Gst.init(None)
    pending = []
    frames = []
    with ExitStack() as cleanup:
        for node, metadata in streams:
            result, fds = bus.call_with_unix_fd_list_sync(
                PORTAL, PATH, CAST, 'OpenPipeWireRemote',
                GLib.Variant('(oa{sv})', (session, {})), None,
                Gio.DBusCallFlags.NONE, 5000, None, None)
            fd = fds.get(result.unpack()[0])
            cleanup.callback(os.close, fd)
            pipeline = Gst.parse_launch(
                'pipewiresrc name=source num-buffers=1 ! videoconvert ! '
                'video/x-raw,format=RGB ! gdkpixbufsink name=sink sync=false post-messages=false')
            cleanup.callback(pipeline.set_state, Gst.State.NULL)
            source = pipeline.get_by_name('source')
            source.set_property('fd', fd)
            if 'pipewire-serial' in metadata:
                source.set_property('target-object', str(metadata['pipewire-serial']))
            else:
                source.set_property('path', str(node))
            pipeline.set_state(Gst.State.PLAYING)
            pending.append((metadata, pipeline))

        for metadata, pipeline in pending:
            message = pipeline.get_bus().timed_pop_filtered(
                6 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
            if message is None:
                raise ValueError('未及时收到桌面画面，请重新按 F1。')
            if message.type == Gst.MessageType.ERROR:
                raise ValueError(message.parse_error()[0].message)
            picture = pipeline.get_by_name('sink').get_property('last-pixbuf')
            if picture is None:
                raise ValueError('未收到桌面画面。')
            frames.append((metadata.get('position'), picture.copy()))
    return frames


def capture(choose=False):
    context = GLib.MainContext.new()
    token_file = Path(GLib.get_user_state_dir()) / 'screenpin' / 'display-token'
    with ExitStack() as cleanup:
        context.push_thread_default()
        cleanup.callback(context.pop_thread_default)
        bus = capture_connection()
        cleanup.callback(bus.close_sync, None)
        session = request(bus, context, 'CreateSession', '(a{sv})', (), {
            'session_handle_token': GLib.Variant('s', 'sp_' + uuid.uuid4().hex)
        })['session_handle']

        def close_session():
            try:
                bus.call_sync(PORTAL, session, 'org.freedesktop.portal.Session', 'Close',
                              None, None, Gio.DBusCallFlags.NONE, 2000, None)
            except GLib.Error:
                pass
        cleanup.callback(close_session)
        options = {'types': GLib.Variant('u', 1), 'multiple': GLib.Variant('b', True),
                   'cursor_mode': GLib.Variant('u', 1), 'persist_mode': GLib.Variant('u', 2)}
        if not choose and token_file.exists():
            options['restore_token'] = GLib.Variant('s', token_file.read_text().strip())
        request(bus, context, 'SelectSources', '(oa{sv})', (session,), options)
        result = request(bus, context, 'Start', '(osa{sv})', (session, ''), {})
        if result.get('restore_token'):
            token_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            Gio.File.new_for_path(str(token_file)).replace_contents(
                result['restore_token'].encode(), None, False, Gio.FileCreateFlags.PRIVATE, None)
        if not result.get('streams'):
            raise ValueError('GNOME 没有返回已授权的显示器。')
        return grab_frames(bus, session, result['streams'])
