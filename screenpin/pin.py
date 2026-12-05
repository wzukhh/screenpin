"""XWayland process used only to display the application's pinned images."""
import json
import math
import os
import sys
import subprocess

import cairo
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk


class Pin(Gtk.Window):
    def __init__(self, image, placement=None, shadow='black'):
        super().__init__(title='ScreenPin · 贴图')
        self.image = image
        self.base_width = image.get_width()
        self.base_height = image.get_height()
        self.zoom_timer = 0
        self.shadow_color = Gdk.RGBA()
        self.shadow_color.parse(shadow)
        self.menu = Gtk.Menu()
        color = Gtk.MenuItem(label='阴影颜色…')
        color.connect('activate', lambda *_: subprocess.Popen(
            [sys.executable, '-m', 'screenpin', '--shadow-color']))
        self.menu.append(color)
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
        origin = None
        if placement:
            display = self.get_display()
            outputs = [screen.get_monitor_plug_name(i) for i in range(display.get_n_monitors())]
            index = (outputs.index(placement['output']) if placement['output'] in outputs
                     else placement['index'])
            if 0 <= index < len(outputs):
                g = display.get_monitor(index).get_geometry()
                x, y, w, h = placement['rect']
                left, top = round(x * g.width), round(y * g.height)
                self.base_width = max(1, round((x+w) * g.width) - left)
                self.base_height = max(1, round((y+h) * g.height) - top)
                # Keep the shadow inside the target monitor even for edge crops.
                self.padding = max(0, min(self.padding, left, top,
                                          g.width - left - self.base_width,
                                          g.height - top - self.base_height))
                origin = (g.x + left - self.padding, g.y + top - self.padding)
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
        if origin is not None:
            self.move(*origin)
        self.show_all()
        if origin is not None:
            self.move(*origin)
        self.connect('destroy', self.clear_zoom_timer)

    def resize_to_image(self):
        self.resize(max(1, round(self.base_width * self.scale)) + self.padding * 2,
                    max(1, round(self.base_height * self.scale)) + self.padding * 2)
        self.canvas.queue_draw()

    def draw_pin(self, canvas, cr):
        width = self.base_width * self.scale
        height = self.base_height * self.scale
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
                cr.set_source_rgba(self.shadow_color.red, self.shadow_color.green,
                                   self.shadow_color.blue, 0.018 + (9 - spread) * 0.003)
                cr.fill()

        cr.translate(padding, padding)
        cr.rectangle(0, 0, width, height)
        cr.clip()
        cr.scale(width / self.image.get_width(), height / self.image.get_height())
        Gdk.cairo_set_source_pixbuf(cr, self.image, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BEST)
        cr.paint()
        cr.restore()
        if self.zoom_timer:
            self.draw_zoom(cr, width, height)

    def draw_zoom(self, cr, width, height):
        text = f'{self.scale:.0%}'
        cr.save()
        cr.set_font_size(13)
        box_width = cr.text_extents(text).x_advance + 16
        x = self.padding + max(0, (width - box_width) / 2)
        y = self.padding + max(0, min(10, height - 24))
        self.rounded_box(cr, x, y, box_width, 23, 7)
        cr.set_source_rgba(.09, .12, .16, .88)
        cr.fill()
        cr.move_to(x + 8, y + 16)
        cr.set_source_rgb(1, 1, 1)
        cr.show_text(text)
        cr.restore()

    def clear_zoom_timer(self, *_):
        if self.zoom_timer:
            GLib.source_remove(self.zoom_timer)
            self.zoom_timer = 0

    def show_zoom(self):
        self.clear_zoom_timer()
        def hide():
            self.zoom_timer = 0
            self.canvas.queue_draw()
            return False
        self.zoom_timer = GLib.timeout_add(950, hide)
        self.resize_to_image()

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
        if not delta:
            return True
        self.scale = min(3, max(0.08, self.scale * (1.15 if delta < 0 else 1 / 1.15)))
        self.show_zoom()
        return True

    def reset_zoom(self, *_):
        self.scale = 1.0
        self.show_zoom()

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
            message = json.loads(line)
            if 'file' not in message:
                for window in windows:
                    window.shadow_color.parse(message['shadow'])
                    window.canvas.queue_draw()
                continue
            path = message['file']
            try:
                image = GdkPixbuf.Pixbuf.new_from_file(path)
                window = Pin(image, message['placement'], message.get('shadow', 'black'))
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
