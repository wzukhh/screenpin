"""Capture through the public XDG Desktop Portal."""
import os
from pathlib import Path
import re
import stat
import uuid

from gi.repository import Gio, GLib

PORTAL = 'org.freedesktop.portal.Desktop'
PATH = '/org/freedesktop/portal/desktop'


def capture_file_identity(file, requested_at_ns):
    """Recognize a fresh GNOME screenshot returned by our portal request."""
    path = file.get_path()
    pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
    if not path:
        return None
    path = Path(path)
    pictures = Path(pictures or GLib.get_home_dir())
    if (path.suffix.lower() != '.png'
            or not re.search(r'\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2}', path.name)
            or path.parent.is_symlink()
            or path.parent.parent.resolve() != pictures.resolve()):
        return None
    try:
        info = path.lstat()
    except OSError:
        return None
    if (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
            and info.st_nlink == 1 and info.st_ctime_ns >= requested_at_ns):
        return path, info
    return None


def forget_capture(identity):
    """Remove only the portal output that was decoded by the editor."""
    path, expected = identity
    current = path.lstat()
    fields = ('st_dev', 'st_ino', 'st_ctime_ns', 'st_mtime_ns', 'st_size')
    if any(getattr(current, field) != getattr(expected, field) for field in fields):
        return False
    path.unlink()
    return True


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


def output_pixel_sizes():
    """GNOME's active scanout sizes, indexed by logical monitor origin."""
    interface = 'org.gnome.Mutter.DisplayConfig'
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        state = bus.call_sync(interface, '/org/gnome/Mutter/DisplayConfig', interface,
                              'GetCurrentState', None, None, Gio.DBusCallFlags.NONE,
                              2000, None).unpack()
    except GLib.Error:
        return {}
    modes = {spec[0]: (mode[1], mode[2])
             for spec, available, _ in state[1] for mode in available
             if mode[-1].get('is-current')}
    sizes = {}
    for x, y, _, transform, _, monitors, _ in state[2]:
        if len(monitors) == 1 and monitors[0][0] in modes:
            size = modes[monitors[0][0]]
            sizes[x, y] = size[::-1] if transform % 2 else size
    return sizes


def has_capture_permission(bus):
    store = 'org.freedesktop.impl.portal.PermissionStore'
    try:
        reply = bus.call_sync(store, '/org/freedesktop/impl/portal/PermissionStore',
                              store, 'GetPermission',
                              GLib.Variant('(sss)', ('screenshot', 'screenshot', APP_ID)),
                              None, Gio.DBusCallFlags.NONE, 3000, None)
        return 'yes' in reply.unpack()[0]
    except GLib.Error:
        return False


def screenshot(bus, callback):
    token = 'screenpin_' + uuid.uuid4().hex
    sender = bus.get_unique_name()[1:].replace('.', '_')
    expected = f'{PATH}/request/{sender}/{token}'
    subscription = None
    done = False

    def finish(uri=None, error=None):
        nonlocal done
        if done:
            return
        done = True
        bus.signal_unsubscribe(subscription)
        callback(uri, error)

    def response(connection, sender_name, path, interface, signal, parameters):
        if path != expected:
            return
        status, results = parameters.unpack()
        if status == 0 and results.get('uri'):
            finish(results['uri'])
        elif status == 1:
            finish()
        else:
            finish(error=f'GNOME 未提供截图（响应码 {status}）。可在设置 → 应用 → ScreenPin 中检查截图权限。')

    def requested(connection, result, *unused):
        try:
            path, = connection.call_finish(result).unpack()
            if path != expected:
                finish(error='截图服务返回了意外的请求路径。')
        except GLib.Error as error:
            finish(error=error.message)

    subscription = bus.signal_subscribe(
        PORTAL, 'org.freedesktop.portal.Request', 'Response', expected, None,
        Gio.DBusSignalFlags.NONE, response,
    )
    options = {'handle_token': GLib.Variant('s', token),
               'interactive': GLib.Variant('b', False)}
    bus.call(PORTAL, PATH, 'org.freedesktop.portal.Screenshot', 'Screenshot',
             GLib.Variant('(sa{sv})', ('', options)), GLib.VariantType.new('(o)'),
             Gio.DBusCallFlags.NONE, -1, None, requested)
