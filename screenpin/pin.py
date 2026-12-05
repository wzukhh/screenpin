"""XWayland process used only to display the application's pinned images."""
import json
import os
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk


class Pin(Gtk.Window):
    def __init__(self, image):
        super().__init__(title='ScreenPin · 贴图')
        self.image = image
        self.menu = Gtk.Menu()
        close = Gtk.MenuItem(label='关闭贴图')
        close.connect('activate', lambda *_: self.destroy())
        self.menu.append(close)
        self.menu.show_all()
        self.scale = min(1, 720 / image.get_width(), 540 / image.get_height())
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_focus_on_map(False)
        self.set_wmclass('screenpin-pin', 'ScreenPin')
        self.canvas = Gtk.DrawingArea()
        self.add(self.canvas)
        self.canvas.connect('draw', self.draw_pin)
        self.canvas.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                               Gdk.EventMask.SCROLL_MASK |
                               Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.canvas.connect('button-press-event', self.press)
        self.canvas.connect('scroll-event', self.scroll)
        self.connect('key-press-event', self.key_press)
        self.resize_to_image()
        self.show_all()

    def resize_to_image(self):
        self.resize(max(1, round(self.image.get_width() * self.scale)),
                    max(1, round(self.image.get_height() * self.scale)))
        self.canvas.queue_draw()

    def draw_pin(self, canvas, cr):
        cr.scale(self.scale, self.scale)
        Gdk.cairo_set_source_pixbuf(cr, self.image, 0, 0)
        cr.paint()

    def press(self, canvas, event):
        if event.button == 1:
            self.begin_move_drag(1, int(event.x_root), int(event.y_root), event.time)
        elif event.button == 3:
            self.menu.popup_at_pointer(event)
        else:
            return False
        return True

    def scroll(self, canvas, event):
        if event.direction == Gdk.ScrollDirection.SMOOTH:
            _, _, delta = event.get_scroll_deltas()
        else:
            delta = -1 if event.direction == Gdk.ScrollDirection.UP else 1
        self.scale = min(3, max(0.08, self.scale * (1.15 if delta < 0 else 1 / 1.15)))
        self.resize_to_image()
        return True

    def key_press(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        return False


def run():
    from gi import require_foreign
    require_foreign('cairo')

    windows = set()
    buffer = b''

    def close(window):
        windows.discard(window)
        if not windows:
            Gtk.main_quit()

    def receive(fd, condition):
        nonlocal buffer
        chunk = os.read(fd, 65536)
        if not chunk:
            Gtk.main_quit()
            return False
        buffer += chunk
        while b'\n' in buffer:
            line, buffer = buffer.split(b'\n', 1)
            path = json.loads(line)
            try:
                image = GdkPixbuf.Pixbuf.new_from_file(path)
                window = Pin(image)
                windows.add(window)
                window.connect('destroy', close)
            except (GLib.Error, OSError) as error:
                print(f'贴图打开失败：{error}', file=sys.stderr)
            finally:
                try:
                    os.unlink(path)
                except FileNotFoundError:
                    pass
        if not windows:
            Gtk.main_quit()
        return True

    GLib.io_add_watch(0, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, receive)
    Gtk.main()
