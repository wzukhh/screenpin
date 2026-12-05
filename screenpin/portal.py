"""Capture through the public XDG Desktop Portal."""
import uuid

from gi.repository import Gio, GLib

PORTAL = 'org.freedesktop.portal.Desktop'
PATH = '/org/freedesktop/portal/desktop'


def screenshot(callback):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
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
            finish(error='GNOME 未返回截图。')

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
               'interactive': GLib.Variant('b', True)}
    bus.call(PORTAL, PATH, 'org.freedesktop.portal.Screenshot', 'Screenshot',
             GLib.Variant('(sa{sv})', ('', options)), GLib.VariantType.new('(o)'),
             Gio.DBusCallFlags.NONE, -1, None, requested)
