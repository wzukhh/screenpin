"""XWayland process used only to display the application's pinned images."""
import json
import math
import os
import sys

import cairo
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
        original = Gtk.MenuItem(label='原始大小（100%）')
        original.connect('activate', self.reset_zoom)
        self.menu.append(original)
        close = Gtk.MenuItem(label='关闭贴图')
        close.connect('activate', lambda *_: self.destroy())
        self.menu.append(close)
        self.menu.show_all()
        self.scale = 1.0
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        self.padding = 12 if visual is not None and screen.is_composited() else 0
        if self.padding:
            self.set_visual(visual)
            self.set_app_paintable(True)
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
        self.resize(max(1, round(self.image.get_width() * self.scale)) + self.padding * 2,
                    max(1, round(self.image.get_height() * self.scale)) + self.padding * 2)
        self.canvas.queue_draw()

    def draw_pin(self, canvas, cr):
        width = self.image.get_width() * self.scale
        height = self.image.get_height() * self.scale
        padding = self.padding
        cr.save()
        if padding:
            cr.set_operator(cairo.OPERATOR_SOURCE)
            cr.set_source_rgba(0, 0, 0, 0)
            cr.paint()
            cr.set_operator(cairo.OPERATOR_OVER)
            for spread in range(9, 0, -1):
                self.rounded_box(cr, padding - spread, padding - spread + 2,
                                 width + 2 * spread, height + 2 * spread, spread + 1)
                cr.set_source_rgba(0, 0, 0, 0.018 + (9 - spread) * 0.003)
                cr.fill()

        cr.translate(padding, padding)
        cr.rectangle(0, 0, width, height)
        cr.clip()
        cr.scale(self.scale, self.scale)
        Gdk.cairo_set_source_pixbuf(cr, self.image, 0, 0)
        cr.paint()
        cr.restore()

    @staticmethod
    def rounded_box(cr, x, y, width, height, radius):
        radius = min(radius, width / 2, height / 2)
        cr.new_sub_path()
        cr.arc(x + width - radius, y + radius, radius, -math.pi / 2, 0)
        cr.arc(x + width - radius, y + height - radius, radius, 0, math.pi / 2)
        cr.arc(x + radius, y + height - radius, radius, math.pi / 2, math.pi)
        cr.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
        cr.close_path()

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

    def reset_zoom(self, *_):
        self.scale = 1.0
        self.resize_to_image()

    def key_press(self, window, event):
        if event.keyval in (Gdk.KEY_0, Gdk.KEY_KP_0):
            self.reset_zoom()
            return True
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
