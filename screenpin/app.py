"""ScreenPin editor and desktop application."""
from collections import deque
from dataclasses import replace
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

import cairo
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('PangoCairo', '1.0')
gi.require_foreign('cairo')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from screenpin import portal, render
from screenpin.icons import toolbar_icon


class Editor(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='ScreenPin')
        self.set_decorated(False)
        self.set_default_size(960, 700)
        self.app = app
        self.picture = None
        self.marks = []
        self.history = deque(maxlen=100)
        self.click_mark = None
        self.preview = None
        self.active_mark = None
        self.transparent_editor = False
        self.desktop_source = None
        self.brush_point = None
        self.background = None
        self.anchor = None
        self.selection = None
        self.adjusting = None
        self.crop = None
        self.tool = 'arrow'
        self.sizes = {'arrow': 4, 'rect': 4, 'ellipse': 4, 'pen': 4, 'text': 24, 'mosaic': 36}
        self.text_editor = None
        self.text_drag = None
        self.hover_cursor = None
        self.status = Gtk.Label(label='按 Print Screen 或 F1 截图。', xalign=0)
        def icon_button(label, icon, action):
            button = Gtk.Button()
            button.add(toolbar_icon(icon))
            button.set_tooltip_text(label)
            button.get_accessible().set_name(label)
            button.connect('clicked', lambda *_: action())
            return button

        self.output_actions = [
            icon_button('保存 PNG', 'save', self.save),
            icon_button('贴图（F3）', 'pin', app.pin_current),
            icon_button('完成并复制（回车或双击选区）', 'done', self.copy),
        ]
        self.toolbar = Gtk.Box(spacing=3, margin=4)
        self.controls = Gtk.Box(spacing=2)
        self.toolbar.pack_start(self.controls, False, False, 0)
        self.tool_buttons = {}
        first = None
        for tool, label in [
                ('move', '移动选区'), ('rect', '矩形'), ('ellipse', '椭圆'), ('arrow', '箭头'),
                ('pen', '画笔'), ('mosaic', '马赛克'), ('text', '文字（点击编辑，拖动移动）')]:
            radio = Gtk.RadioButton.new_from_widget(first)
            radio.set_mode(False)
            radio.add(toolbar_icon(tool))
            radio.set_tooltip_text(label)
            radio.get_accessible().set_name(label)
            radio.connect('toggled', self.select_tool, tool)
            self.controls.pack_start(radio, False, False, 0)
            self.tool_buttons[tool] = radio
            if first is None:
                first = radio
        self.tool_buttons['arrow'].set_active(True)
        style = Gtk.MenuButton()
        self.stroke_label = Gtk.Label(label='4 px')
        self.stroke_label.set_name('stroke-width')
        self.stroke_label.set_width_chars(6)
        self.stroke_label.set_max_width_chars(6)
        style.add(self.stroke_label)
        style.set_tooltip_text('调整线宽或字号（也可在画布滚动）')
        style.get_accessible().set_name('线宽与字号')
        popover = Gtk.Popover.new(style)
        settings = Gtk.Box(spacing=6, margin=8)
        popover.add(settings)
        style.set_popover(popover)
        self.controls.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 2)
        self.color = Gtk.ColorButton()
        red = Gdk.RGBA()
        red.parse('#e5484d')
        self.color.set_rgba(red)
        self.color.set_tooltip_text('标注颜色')
        self.color.connect('color-set', self.refresh_text_style)
        self.controls.pack_start(self.color, False, False, 0)
        self.controls.pack_start(style, False, False, 0)
        self.width_label = Gtk.Label(label='粗细')
        settings.pack_start(self.width_label, False, False, 0)
        self.width = Gtk.SpinButton.new_with_range(1, 48, 1)
        self.width.set_value(4)
        self.width.set_width_chars(3)
        self.width.set_tooltip_text('原图像素。把鼠标放在画布上滚动也可调整。')
        self.width.connect('value-changed', self.change_size)
        settings.pack_start(self.width, False, False, 0)
        settings.show_all()
        self.toolbar.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 2)
        self.undo_button = icon_button('撤销', 'undo', self.undo)
        self.toolbar.pack_start(self.undo_button, False, False, 0)
        for button in self.output_actions[:-1]:
            self.toolbar.pack_start(button, False, False, 0)
        close = icon_button('取消（Esc）', 'cancel', self.close)
        self.toolbar.pack_start(close, False, False, 0)
        self.toolbar.pack_start(self.output_actions[-1], False, False, 0)
        self.output_actions[-1].set_name('finish')

        self.canvas = Gtk.DrawingArea()
        self.canvas.set_can_focus(True)
        self.canvas.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                               Gdk.EventMask.BUTTON_RELEASE_MASK |
                               Gdk.EventMask.POINTER_MOTION_MASK |
                               Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.canvas.connect('draw', self.draw_canvas)
        self.canvas.connect('button-press-event', self.press)
        self.canvas.connect('motion-notify-event', self.motion)
        self.canvas.connect('button-release-event', self.release)
        self.canvas.add_events(Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.canvas.connect('leave-notify-event', self.leave_canvas)
        self.canvas.connect('scroll-event', self.scroll)
        self.canvas.connect('size-allocate', lambda *_: self.refresh_text_style())
        self.connect('key-press-event', self.key_press)
        self.overlay = Gtk.Overlay()
        self.overlay.add(self.canvas)
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                             valign=Gtk.Align.END, halign=Gtk.Align.CENTER)
        self.panel.get_style_context().add_class('background')
        strip = Gtk.ScrolledWindow()
        strip.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        strip.set_propagate_natural_width(True)
        strip.add(self.toolbar)
        self.panel.pack_start(strip, False, False, 0)
        self.panel.pack_start(self.status, False, False, 0)
        self.overlay.add_overlay(self.panel)
        self.panel.set_name('screenpin-tools')
        self.overlay.connect('get-child-position', self.panel_position)
        self.add(self.overlay)
        self.update_actions()

    def begin_selection(self, background, monitor, placement=None, pixel_grid=None):
        self.desktop_source = Gdk.cairo_surface_create_from_pixbuf(
            background, 1, None)
        self.pixel_grid = pixel_grid
        self.background = background
        self.frame_size = (background.get_width(), background.get_height())
        self.capture_monitor = monitor
        self.panel.set_no_show_all(True)
        self.panel.hide()
        if placement:
            screen, index, area = placement
            self.capture_monitor = index
            self.set_screen(screen)
            self.set_visual(screen.get_rgba_visual())
            self.set_app_paintable(True)
            # A managed dock can span the work area without a fullscreen backdrop.
            self.set_type_hint(Gdk.WindowTypeHint.DOCK)
            self.set_keep_above(True)
            self.set_skip_taskbar_hint(True)
            self.realize()
            self.move(area.x, area.y)
            self.resize(area.width, area.height)
            self.transparent_editor = True
        else:
            self.fullscreen_on_monitor(self.get_screen(), monitor)
        self.show_all()
        if placement:
            self.get_window().move_resize(area.x, area.y, area.width, area.height)
            self.get_window().set_opaque_region(cairo.Region())
            self.get_window().focus(Gdk.CURRENT_TIME)
        self.canvas.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), 'crosshair'))

    def desktop_transform(self):
        area = self.canvas.get_allocation()
        w, h = self.frame_size
        scale = min(area.width / w, area.height / h)
        return scale, (area.width - w * scale) / 2, (area.height - h * scale) / 2

    def desktop_point(self, event):
        scale, x, y = self.desktop_transform()
        return (max(0, min(self.frame_size[0], (event.x - x) / scale)),
                max(0, min(self.frame_size[1], (event.y - y) / scale)))

    def crop_pixels(self, x, y, w, h):
        # Selection, annotations and export all use the portal image's pixel grid.
        return self.background.new_subpixbuf(x, y, w, h)

    def select_region(self, event):
        end = self.desktop_point(event)
        x, y = map(math.floor, map(min, self.anchor, end))
        right, bottom = map(math.ceil, map(max, self.anchor, end))
        self.anchor = self.selection = None
        if right - x >= 2 and bottom - y >= 2:
            self.edit_region(x, y, right, bottom)
        self.canvas.queue_draw()

    def edit_region(self, x, y, right, bottom):
        self.crop = x, y
        self.set_picture(self.crop_pixels(x, y, right-x, bottom-y))
        self.app.region_selected(self)
        self.tool_buttons['move'].set_active(True)
        self.panel.set_no_show_all(False)
        self.panel.show_all()
        self.status.set_no_show_all(True)
        self.status.hide()
        self.canvas.grab_focus()

    def bounds(self):
        if self.crop is not None:
            x, y = self.crop
            return x, y, x + self.picture.get_width(), y + self.picture.get_height()
        if self.selection is not None:
            ax, ay = self.anchor
            bx, by = self.selection
            return math.floor(min(ax,bx)), math.floor(min(ay,by)), math.ceil(max(ax,bx)), math.ceil(max(ay,by))
        return None

    def panel_position(self, overlay, child, allocation):
        if child != self.panel or self.crop is None:
            return False
        _, y, right, bottom = self.bounds()
        scale, left, top = self.desktop_transform()
        w, h = overlay.get_allocated_width(), overlay.get_allocated_height()
        allocation.width = min(w, child.get_preferred_width()[1])
        allocation.height = min(h, child.get_preferred_height()[1])
        max_y = h - allocation.height
        below = round(top + bottom * scale) + 8
        above = round(top + y * scale) - 8 - allocation.height
        allocation.x = max(0, min(w - allocation.width, round(left + right * scale) - allocation.width))
        allocation.y = below if below <= max_y else max(0, min(max_y, above if above >= 0 else max_y - 4))
        return True

    def handles(self):
        x, y, r, b = self.bounds()
        return [(i, j, px, py) for i, px in enumerate((x,(x+r)/2,r))
                for j, py in enumerate((y,(y+b)/2,b)) if (i,j) != (1,1)]

    def draw_frame(self, cr):
        x, y, r, b = self.bounds()
        scale, left, top = self.desktop_transform()
        px, py = left+x*scale, top+y*scale
        cr.set_source_rgb(.36,.78,1)
        cr.set_line_width(1.5)
        cr.rectangle(px, py, (r-x)*scale, (b-y)*scale)
        cr.stroke()
        if self.crop is not None:
            for _, _, hx, hy in self.handles():
                cr.arc(left+hx*scale, top+hy*scale, 3, 0, 2*math.pi)
                cr.fill()
        label = f'{r-x} × {b-y}'
        cr.set_font_size(12)
        width = cr.text_extents(label).width + 12
        lx = max(0, min(px, self.canvas.get_allocated_width()-width))
        ly = py-22 if py>=22 else py+4
        cr.set_source_rgba(.08,.12,.16,.92)
        cr.rectangle(lx,ly,width,18)
        cr.fill()
        cr.set_source_rgb(1,1,1)
        cr.move_to(lx+6,ly+13)
        cr.show_text(label)

    def adjust_region(self, event):
        (i,j), start, bounds = self.adjusting
        x,y,r,b = bounds
        end = self.desktop_point(event)
        dx,dy = (round(a-b) for a,b in zip(end,start))
        w,h = self.frame_size
        if (i,j) == (1,1):
            dx,dy = max(-x,min(w-r,dx)), max(-y,min(h-b,dy))
            x,y,r,b = x+dx,y+dy,r+dx,b+dy
        else:
            if i == 0: x = max(0,min(r-2,x+dx))
            if i == 2: r = max(x+2,min(w,r+dx))
            if j == 0: y = max(0,min(b-2,y+dy))
            if j == 2: b = max(y+2,min(h,b+dy))
            ox,oy = self.crop
            if (x,y) != (ox,oy):
                def shifted(marks):
                    return [replace(m, points=[(a+ox-x,c+oy-y) for a,c in m.points]) for m in marks]
                self.marks = shifted(self.marks)
                self.history = deque((shifted(m) for m in self.history), maxlen=self.history.maxlen)
        self.crop = x,y
        self.picture = self.crop_pixels(x,y,r-x,b-y)
        self.overlay.queue_resize()
        self.canvas.queue_draw()

    def select_tool(self, button, tool):
        if not button.get_active() or not hasattr(self, 'width') or self.tool == tool:
            return
        self.finish_text()
        self.preview = None
        self.text_drag = None
        self.active_mark = None
        self.canvas.queue_draw()
        self.tool = tool
        self.brush_point = None
        if self.canvas.get_realized():
            name = 'move' if tool == 'move' else 'crosshair'
            self.set_canvas_cursor(name)
        self.stroke_label.get_parent().set_sensitive(tool != 'move')
        self.color.set_sensitive(tool not in ('move', 'mosaic'))
        if tool == 'move':
            return
        typography = tool == 'text'
        self.width_label.set_text('字号' if typography else '笔刷直径' if tool == 'mosaic' else '粗细')
        self.width.get_adjustment().configure(self.sizes[tool], 10 if typography else 1,
                                              144 if typography else 256 if tool == 'mosaic' else 48, 1, 5, 0)

    def set_canvas_cursor(self, name):
        if name != self.hover_cursor and self.canvas.get_window() is not None:
            self.canvas.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name))
            self.hover_cursor = name

    def change_size(self, spin):
        if self.tool == 'move':
            return
        self.stroke_label.set_text(f'{spin.get_value_as_int()} px')
        self.sizes[self.tool] = spin.get_value()
        if self.preview is not None and self.preview.tool == self.tool:
            self.preview.width = self.sizes[self.tool]
            self.canvas.queue_draw()
        elif self.active_mark is not None and self.marks[self.active_mark].tool == self.tool:
            self.marks[self.active_mark] = replace(self.marks[self.active_mark], width=spin.get_value())
            self.canvas.queue_draw()
        if self.tool == 'mosaic':
            self.canvas.queue_draw()
        self.refresh_text_style()

    def scroll(self, canvas, event):
        if self.picture is None or self.tool == 'move':
            return False
        if event.direction == Gdk.ScrollDirection.SMOOTH:
            _, _, delta = event.get_scroll_deltas()
        elif event.direction in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.DOWN):
            delta = -1 if event.direction == Gdk.ScrollDirection.UP else 1
        else:
            return False
        if delta:
            step = 2 if self.tool == 'text' else 1
            self.width.set_value(self.width.get_value() + (step if delta < 0 else -step))
        return True

    def update_actions(self):
        for button in self.output_actions:
            button.set_sensitive(self.picture is not None)
        self.controls.set_sensitive(self.picture is not None)
        self.undo_button.set_sensitive(bool(self.history))

    def set_picture(self, picture):
        self.finish_text(cancel=True)
        self.text_drag = None
        self.tool_buttons['move'].set_sensitive(self.crop is not None)
        if self.crop is None:
            self.tool_buttons['arrow'].set_active(True)
            self.status.set_no_show_all(False)
            self.status.show()
        self.picture = picture
        if self.crop is None:
            self.desktop_source = None
        self.active_mark = None
        self.marks.clear()
        self.history.clear()
        self.preview = None
        self.status.set_text(f'{picture.get_width()} × {picture.get_height()} 像素')
        self.update_actions()
        self.canvas.queue_draw()

    def transform(self):
        if self.crop is not None:
            scale, x, y = self.desktop_transform()
            return scale, x + self.crop[0] * scale, y + self.crop[1] * scale
        width, height = self.picture.get_width(), self.picture.get_height()
        area = self.canvas.get_allocation()
        area.height = max(1, area.height - self.panel.get_allocated_height())
        scale = min(max(1, area.width - 24) / width, max(1, area.height - 24) / height, 1)
        return scale, (area.width - width * scale) / 2, (area.height - height * scale) / 2

    def position(self, event, clamp=False):
        scale, left, top = self.transform()
        x, y = (event.x - left) / scale, (event.y - top) / scale
        width, height = self.picture.get_width(), self.picture.get_height()
        if clamp:
            return min(width, max(0, x)), min(height, max(0, y))
        return (x, y) if 0 <= x < width and 0 <= y < height else None

    def draw_canvas(self, canvas, cr):
        if self.transparent_editor and self.background is not None:
            cr.save()
            cr.set_operator(cairo.OPERATOR_CLEAR)
            cr.paint()
            cr.restore()
        else:
            cr.set_source_rgb(0.14, 0.15, 0.17)
            cr.paint()
        if self.background is not None:
            scale, x, y = self.desktop_transform()
            cr.save()
            cr.translate(x, y)
            cr.scale(scale, scale)
            source = self.desktop_source
            cr.set_source_surface(source, 0, 0)
            # Mutter downsamples the integer-scale GTK buffer for fractional
            # displays. Preserve source texels on expansion before that pass.
            device_scale = canvas.get_scale_factor() * scale
            pattern = cr.get_source()
            if self.pixel_grid and self.transparent_editor and device_scale > 1:
                # The portal rounded each monitor crop to whole source pixels.
                # Map its fractional origin and pixel centres into the actual
                # drawing buffer before Mutter samples it for this display.
                width, height, fx, fy = self.pixel_grid
                sx = width / canvas.get_allocated_width()
                sy = height / canvas.get_allocated_height()
                buffer_scale = canvas.get_scale_factor()
                pattern.set_matrix(cairo.Matrix(
                    xx=scale*sx, yy=scale*sy,
                    x0=x*sx + fx - (1 - sx/buffer_scale)/2,
                    y0=y*sy + fy - (1 - sy/buffer_scale)/2))
            pattern.set_filter(cairo.FILTER_NEAREST if device_scale >= 1 else cairo.FILTER_BILINEAR)
            cr.get_source().set_extend(cairo.EXTEND_PAD)
            if self.transparent_editor and self.crop is not None:
                cr.rectangle(*self.crop, self.picture.get_width(), self.picture.get_height())
            else:
                cr.rectangle(0, 0, source.get_width(), source.get_height())
            cr.fill()
            cr.restore()
        if self.picture is None:
            if self.selection is not None:
                self.draw_frame(cr)
            return
        scale, left, top = self.transform()
        cr.save()
        cr.translate(left, top)
        cr.scale(scale, scale)
        hidden = self.text_editor['index'] if self.text_editor else None
        marks = [mark for index, mark in enumerate(self.marks) if index != hidden]
        if self.preview is not None and self.text_drag is not None:
            marks[self.text_drag[0]] = self.preview
        elif self.preview is not None:
            marks.append(self.preview)
        render.draw(cr, self.picture, marks, paint_background=self.crop is None)
        if self.tool == 'mosaic' and self.brush_point is not None:
            cr.new_path()
            cr.arc(*self.brush_point, self.sizes['mosaic'] / 2, 0, 2 * math.pi)
            cr.set_source_rgba(0, 0, 0, .75)
            cr.set_line_width(3 / scale)
            cr.stroke_preserve()
            cr.set_source_rgb(1, 1, 1)
            cr.set_line_width(1 / scale)
            cr.stroke()
        cr.restore()
        if self.crop is not None:
            self.draw_frame(cr)

    def record(self, mark, index=None):
        self.history.append(self.marks.copy())
        if index is None:
            self.marks.append(mark)
        elif mark is None:
            self.marks.pop(index)
        else:
            self.marks[index] = mark
        self.update_actions()

    def color_tuple(self):
        color = self.color.get_rgba()
        return color.red, color.green, color.blue, color.alpha

    def find_text(self, point):
        x, y = point
        for index in range(len(self.marks) - 1, -1, -1):
            mark = self.marks[index]
            if mark.tool != 'text':
                continue
            left, top = mark.points[0]
            layout = render.text_layout(self.canvas.create_pango_layout(''), mark)
            width, height = layout.get_pixel_size()
            if left - 3 <= x <= left + width + 3 and top - 3 <= y <= top + height + 3:
                return index
        return None

    def start_text(self, point, index=None):
        self.active_mark = None
        mark = self.marks[index] if index is not None else None
        if mark is not None:
            point = mark.points[0]
            self.width.set_value(mark.width)
            self.color.set_rgba(Gdk.RGBA(*mark.color))
        view = Gtk.TextView(wrap_mode=Gtk.WrapMode.NONE, left_margin=5, right_margin=5,
                            top_margin=4, bottom_margin=4, accepts_tab=False)
        view.set_tooltip_text('Shift+Enter 换行 · Ctrl+Enter 完成文字 · Enter 复制截图')
        view.get_accessible().set_name('截图文字标注')
        css = Gtk.CssProvider()
        view.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        frame = Gtk.ScrolledWindow(halign=Gtk.Align.START, valign=Gtk.Align.START)
        frame.add(view)
        self.text_editor = {'index': index, 'point': point, 'view': view,
                            'frame': frame, 'css': css}
        view.get_buffer().set_text(mark.text if mark is not None else '')
        view.get_buffer().connect('changed', lambda *_: self.layout_text())
        view.connect('preedit-changed', self.preedit_changed)
        view.connect('key-press-event', self.text_key)
        view.connect('scroll-event', self.scroll)
        self.overlay.add_overlay(frame)
        self.overlay.set_overlay_pass_through(frame, False)
        frame.show_all()
        self.refresh_text_style()
        view.grab_focus()
        self.canvas.queue_draw()

    def text_value(self):
        buffer = self.text_editor['view'].get_buffer()
        return buffer.get_text(*buffer.get_bounds(), False)

    def preedit_changed(self, view, text):
        if self.text_editor is not None:
            self.text_editor['composing'] = bool(text)

    def text_key(self, view, event):
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.finish_text()
            return True
        return False

    def refresh_text_style(self, *unused):
        if self.text_editor is None:
            return
        scale, _, _ = self.transform()
        red, green, blue, alpha = self.color_tuple()
        size = max(8, round(self.sizes['text'] * scale))
        self.text_editor['css'].load_from_data(
            (f'textview, textview text {{font-family: Sans; font-weight: bold; font-size: {size}px; '
             f'color: rgba({round(red*255)}, {round(green*255)}, {round(blue*255)}, {alpha}); '
             'background-color: #262a32;}').encode()
        )
        self.layout_text()

    def layout_text(self):
        if self.text_editor is None:
            return
        scale, left, top = self.transform()
        x, y = self.text_editor['point']
        frame = self.text_editor['frame']
        area = self.canvas.get_allocation()
        offset_x = max(0, min(round(left + x * scale) - 6, area.width - 90))
        offset_y = max(0, min(round(top + y * scale) - 5, area.height - 40))
        mark = render.Mark('text', [(x, y)], self.color_tuple(), self.sizes['text'],
                           self.text_value() or '               ')
        layout = render.text_layout(self.canvas.create_pango_layout(''), mark)
        width, height = layout.get_pixel_size()
        frame.set_margin_start(offset_x)
        frame.set_margin_top(offset_y)
        frame.set_size_request(min(max(100, round(width * scale) + 23), max(90, area.width - offset_x)),
                               min(max(32, round(height * scale) + 12), max(36, area.height - offset_y)))

    def finish_text(self, cancel=False):
        if self.text_editor is None:
            return
        editor = self.text_editor
        text = self.text_value()
        index = editor['index']
        self.text_editor = None
        editor['frame'].destroy()
        if not cancel:
            mark = render.Mark('text', [editor['point']], self.color_tuple(),
                               self.sizes['text'], text) if text.strip() else None
            if index is not None or mark is not None:
                if index is None or mark != self.marks[index]:
                    self.record(mark, index)
                if mark is not None:
                    self.active_mark = index if index is not None else len(self.marks) - 1
        self.canvas.grab_focus()
        self.canvas.queue_draw()

    def press(self, canvas, event):
        if event.button == 3 and self.background is not None and self.picture is None:
            self.destroy()
            return True
        if event.button == 1 and self.background is not None and self.picture is None:
            self.anchor = self.selection = self.desktop_point(event)
            return True
        if event.button != 1 or self.picture is None:
            return False
        if event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
            if self.crop is None or self.position(event) is None or self.text_editor is not None:
                return False
            # GTK sends an ordinary second press before the double-click.
            self.preview = self.text_drag = self.adjusting = None
            if self.click_mark is not None and self.marks and self.marks[-1] is self.click_mark:
                self.undo()
            self.click_mark = None
            self.copy()
            return True
        self.canvas.grab_focus()
        if self.text_editor is not None:
            self.finish_text()
            point = self.position(event)
            if point is None or self.find_text(point) is None:
                return True
        point = self.position(event)
        if point is not None and self.tool in ('move', 'text'):
            index = self.find_text(point)
            if index is not None:
                self.tool_buttons['text'].set_active(True)
                mark = self.marks[index]
                self.active_mark = None
                self.width.set_value(mark.width)
                self.color.set_rgba(Gdk.RGBA(*mark.color))
                self.active_mark = index
                self.set_canvas_cursor('grabbing')
                self.text_drag = (index, point, mark)
                return True
        if self.crop is not None and self.preview is None:
            pt = self.desktop_point(event)
            scale, _, _ = self.desktop_transform()
            nearest = min(self.handles(), key=lambda h: math.dist(pt,h[2:]))
            if math.dist(pt,nearest[2:])*scale <= 6:
                self.adjusting = nearest[:2],pt,self.bounds()
                return True
            if self.tool == 'move' and self.position(event) is not None:
                self.adjusting = (1,1),pt,self.bounds()
                return True
        point = self.position(event)
        if point is None or self.tool == 'move':
            return False
        self.active_mark = None
        if self.tool == 'text':
            self.start_text(point)
        else:
            self.preview = render.Mark(self.tool, [point], self.color_tuple(), self.sizes[self.tool])
        self.canvas.queue_draw()
        return True

    def move_text(self, event):
        index, start, original = self.text_drag
        point = self.position(event, clamp=True)
        dx, dy = point[0] - start[0], point[1] - start[1]
        scale, _, _ = self.transform()
        if self.preview is None and math.hypot(dx, dy) * scale < 4:
            return
        layout = render.text_layout(self.canvas.create_pango_layout(''), original)
        width, height = layout.get_pixel_size()
        x, y = original.points[0]
        x = max(0, min(x + dx, self.picture.get_width() - width))
        y = max(0, min(y + dy, self.picture.get_height() - height))
        self.preview = replace(self.marks[index], points=[(x, y)], width=self.width.get_value())
        self.canvas.queue_draw()

    def leave_canvas(self, *_):
        self.brush_point = None
        self.canvas.queue_draw()
        return False

    def motion(self, canvas, event):
        if self.tool == 'mosaic' and self.picture is not None:
            self.brush_point = self.position(event)
            self.canvas.queue_draw()
        if self.text_drag is not None:
            self.move_text(event)
            return True
        if self.adjusting is not None:
            self.adjust_region(event)
            return True
        if self.anchor is not None:
            self.selection = self.desktop_point(event)
            self.canvas.queue_draw()
            return True
        if self.preview is None:
            if self.picture is not None and self.tool == 'text':
                point = self.position(event)
                over_text = point is not None and self.find_text(point) is not None
                self.set_canvas_cursor('grab' if over_text else 'text')
            return False
        point = self.position(event, clamp=True)
        if self.preview.tool in ('pen', 'mosaic'):
            if point != self.preview.points[-1]:
                self.preview.points.append(point)
        else:
            self.preview.points[1:] = [point]
        self.canvas.queue_draw()
        return True

    def release(self, canvas, event):
        if event.button == 1:
            self.click_mark = None
        if event.button == 1 and self.text_drag is not None:
            self.move_text(event)
            index, _, original = self.text_drag
            self.set_canvas_cursor('grab')
            self.text_drag = None
            if self.preview is None:
                self.start_text(original.points[0], index)
            else:
                if self.preview != original:
                    self.record(self.preview, index)
                self.preview = None
                self.canvas.queue_draw()
            return True
        if event.button == 1 and self.adjusting is not None:
            self.adjust_region(event)
            self.adjusting = None
            return True
        if event.button == 1 and self.anchor is not None:
            self.select_region(event)
            return True
        if event.button != 1 or self.preview is None:
            return False
        self.motion(canvas, event)
        if self.preview.tool in ('pen', 'mosaic') and len(self.preview.points) == 1:
            self.click_mark = self.preview
        self.commit_preview()
        return True

    def commit_preview(self):
        if self.preview is None:
            return
        if self.text_drag is not None:
            self.record(self.preview, self.text_drag[0])
            self.text_drag = None
        elif self.preview.tool in ('pen', 'mosaic') or self.preview.points[0] != self.preview.points[-1]:
            self.record(self.preview)
            self.active_mark = None if self.preview.tool == 'mosaic' else len(self.marks) - 1
        self.preview = None
        self.update_actions()
        self.canvas.queue_draw()
        return True

    def undo(self):
        self.text_drag = None
        self.active_mark = None
        if self.preview is not None:
            self.preview = None
            self.canvas.queue_draw()
            return
        if self.text_editor is not None:
            self.finish_text(cancel=True)
            return
        if self.history:
            self.marks = self.history.pop()
            self.update_actions()
            self.canvas.queue_draw()

    def key_press(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if self.picture is not None:
            if event.keyval == Gdk.KEY_F3:
                self.app.pin_current()
                return True
            if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                if self.text_editor is not None and self.text_editor.get('composing'):
                    return False
                if not event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK):
                    self.copy()
                    return True
        if self.text_editor is not None and self.text_editor['view'].is_focus():
            return False
        if self.background is not None and self.picture is None:
            return False
        if not event.state & Gdk.ModifierType.CONTROL_MASK:
            return False
        action = {
            Gdk.KEY_z: self.undo,
            Gdk.KEY_c: self.copy,
            Gdk.KEY_s: self.save,
            Gdk.KEY_t: self.app.pin_current,
            Gdk.KEY_v: self.paste_into_editor,
            Gdk.KEY_n: self.app.capture,
        }.get(Gdk.keyval_to_lower(event.keyval))
        if action:
            action()
            return True
        return False

    def copy(self):
        if self.picture:
            self.finish_text()
            self.commit_preview()
            picture = render.flatten(self.picture, self.marks)
            # The focused editor may be on a different display connection
            # from the tray. Keep ownership on that connection after closing.
            clipboard = Gtk.Clipboard.get_for_display(self.get_display(), Gdk.SELECTION_CLIPBOARD)
            clipboard.set_image(picture)
            self.get_display().flush()
            self.destroy()

    def save(self):
        if self.picture is None:
            return
        self.finish_text()
        self.commit_preview()
        dialog = Gtk.FileChooserDialog(title='保存 PNG', transient_for=self,
                                       action=Gtk.FileChooserAction.SAVE)
        dialog.add_buttons('取消', Gtk.ResponseType.CANCEL, '保存', Gtk.ResponseType.ACCEPT)
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name('截图.png')
        pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        if pictures:
            dialog.set_current_folder(pictures)
        path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.ACCEPT else None
        dialog.destroy()
        if path:
            try:
                render.flatten(self.picture, self.marks).savev(path, 'png', [], [])
                self.status.set_text(f'已保存 {Path(path).name}')
            except GLib.Error as error:
                self.app.error(error.message)

    def paste_into_editor(self):
        self.finish_text()
        def replace_picture(picture):
            self.background = self.crop = None
            self.unfullscreen()
            self.panel.set_valign(Gtk.Align.END)
            self.set_picture(picture)
        self.app.clipboard_image(replace_picture)


class ScreenPin(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='io.github.wzukhh.ScreenPin',
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.capturing = False
        self.selectors = []
        self.pin_process = None
        self.pin_files = None
        self.indicator = None
        self.editor_display = None
        self.shadow_dialog = None
        self.shadow_path = Path(GLib.get_user_config_dir()) / 'screenpin' / 'shadow-color'
        self.shadow_color = Gdk.RGBA(0, 0, 0, 1)
        try:
            stored = Gdk.RGBA()
            if stored.parse(self.shadow_path.read_text().strip()):
                self.shadow_color = stored
        except (OSError, UnicodeError):
            pass

    def do_startup(self):
        Gtk.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_data(b"""
            #screenpin-tools { background: #242d38; color: #f1f4fa; border-radius: 10px; }
            #screenpin-tools button { background: transparent; border: none; box-shadow: none;
                color: #f1f4fa; min-width: 26px; min-height: 28px; padding: 2px; }
            #screenpin-tools #stroke-width { font-family: monospace; }
            #screenpin-tools button:hover { background: #404e60; }
            #screenpin-tools button:checked, #screenpin-tools #finish { background: #305875; }
            #screenpin-tools button:disabled { color: #87909b; }
        """)
        self.editor_css = css
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def editor_placement(self, monitor):
        name = os.environ.get('DISPLAY')
        if not name:
            return None
        if self.editor_display is None:
            self.editor_display = Gdk.Display.open(name)
            if self.editor_display:
                Gtk.StyleContext.add_provider_for_screen(self.editor_display.get_default_screen(),
                    self.editor_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        if not self.editor_display:
            return None
        screen = self.editor_display.get_default_screen()
        if screen.is_composited() and screen.get_rgba_visual():
            output = Gdk.Screen.get_default().get_monitor_plug_name(monitor)
            for i in range(self.editor_display.get_n_monitors()):
                if screen.get_monitor_plug_name(i) == output:
                    return screen, i, self.editor_display.get_monitor(i).get_geometry()
        return None

    def start_indicator(self):
        if self.indicator is not None:
            return
        gi.require_version('AyatanaAppIndicator3', '0.1')
        from gi.repository import AyatanaAppIndicator3 as Indicator
        self.indicator = Indicator.Indicator.new(
            'screenpin', 'io.github.wzukhh.ScreenPin', Indicator.IndicatorCategory.APPLICATION_STATUS)
        menu = Gtk.Menu()
        for label, action in [('截图', self.capture), ('贴剪贴板图片', self.paste_clipboard),
                              ('贴图阴影颜色…', self.choose_shadow), ('退出 ScreenPin', self.quit)]:
            item = Gtk.MenuItem(label=label)
            item.connect('activate', lambda _, callback=action: callback())
            menu.append(item)
        menu.show_all()
        self.indicator.set_menu(menu)
        self.indicator.set_title('ScreenPin')
        self.indicator.set_status(Indicator.IndicatorStatus.ACTIVE)
        self.hold()

    def choose_shadow(self):
        if self.shadow_dialog is not None:
            self.shadow_dialog.present()
            return
        dialog = Gtk.ColorChooserDialog(title='贴图阴影颜色')
        self.shadow_dialog = dialog
        self.add_window(dialog)
        dialog.set_use_alpha(False)
        dialog.set_rgba(self.shadow_color)

        def respond(_, response):
            try:
                if response == Gtk.ResponseType.OK:
                    color = dialog.get_rgba()
                    self.shadow_path.parent.mkdir(parents=True, exist_ok=True)
                    Gio.File.new_for_path(str(self.shadow_path)).replace_contents(
                        color.to_string().encode(), None, False, Gio.FileCreateFlags.PRIVATE, None)
                    self.shadow_color = color
                    if self.pin_process is not None:
                        self.worker_message({'shadow': color.to_string()})
            except (OSError, GLib.Error) as error:
                self.error(str(error))
            finally:
                dialog.destroy()
                self.shadow_dialog = None
        dialog.connect('response', respond)
        dialog.show_all()
        dialog.present()

    def editor(self):
        if self.window is None:
            self.window = Editor(self)
            self.window.connect('destroy', self.window_destroyed)
        return self.window

    def window_destroyed(self, window):
        self.window = None

    def show_editor(self):
        self.editor().show_all()
        self.editor().present()

    def do_activate(self):
        if self.window is None or self.window.picture is None:
            self.capture()
        else:
            self.show_editor()

    def do_command_line(self, command):
        if not self.get_flags() & Gio.ApplicationFlags.NON_UNIQUE:
            self.start_indicator()
        args = command.get_arguments()[1:]
        if args == ['--capture']:
            self.capture()
        elif args == ['--paste']:
            if self.window is not None and self.window.crop is not None and self.window.get_visible():
                self.pin_current()
                return 0
            if self.selectors or self.capturing:
                return 0
            self.paste_clipboard()
        elif args == ['--tray']:
            pass
        elif args == ['--shadow-color']:
            self.choose_shadow()
        elif len(args) == 1 and not args[0].startswith('-'):
            self.load_image(command.create_file_for_arg(args[0]))
        elif not args:
            self.activate()
        else:
            return 2
        return 0

    def paste_clipboard(self):
        had_window = self.window is not None and self.window.get_visible()
        self.show_editor()
        def paste(picture):
            if self.pin(picture) and not had_window:
                self.editor().destroy()
        GLib.timeout_add(300, self.read_clipboard_once, paste)

    def error(self, text):
        self.show_editor()
        self.editor().status.set_text(text)
        self.editor().status.show()

    def read_clipboard_once(self, callback):
        self.clipboard_image(callback)
        return GLib.SOURCE_REMOVE

    def clipboard_image(self, callback):
        def received(clipboard, picture, *unused):
            if picture is None:
                self.error('剪贴板里没有可读取的图片。')
            else:
                callback(picture)
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).request_image(received, None)

    def load_image(self, file, selecting=False):
        try:
            stream = file.read(None)
            try:
                picture = GdkPixbuf.Pixbuf.new_from_stream(stream, None)
            finally:
                stream.close(None)
            if selecting:
                self.select_desktop(picture)
            else:
                editor = self.editor()
                editor.background = editor.crop = None
                editor.unfullscreen()
                editor.panel.set_valign(Gtk.Align.END)
                editor.set_picture(picture)
                self.show_editor()
            return True
        except (GLib.Error, ValueError) as error:
            self.error(str(error))
            return False

    def select_desktop(self, picture):
        display = Gdk.Display.get_default()
        geometries = [display.get_monitor(i).get_geometry() for i in range(display.get_n_monitors())]
        if not geometries:
            raise ValueError('未检测到显示器。')
        left = min(g.x for g in geometries)
        top = min(g.y for g in geometries)
        width = max(g.x + g.width for g in geometries) - left
        height = max(g.y + g.height for g in geometries) - top
        if width <= 0 or height <= 0:
            raise ValueError('无法读取显示器尺寸。')
        scale = picture.get_width() / width
        # GNOME normally returns a uniformly scaled logical desktop. For a
        # different layout, keep all pixels accessible in a single overview.
        if abs(height * scale - picture.get_height()) <= 2:
            frames = []
            output_sizes = portal.output_pixel_sizes()
            # The combined image size is rounded to whole pixels. Recover the
            # unrounded compositor scale before mapping each monitor origin.
            known_scales = [min(size[0] / g.width, size[1] / g.height)
                            for g in geometries if (size := output_sizes.get((g.x, g.y)))]
            if known_scales:
                candidate = max(known_scales)
                if (abs(width * candidate - picture.get_width()) < 1
                        and abs(height * candidate - picture.get_height()) < 1):
                    scale = candidate
            for i, g in enumerate(geometries):
                x = math.floor((g.x - left) * scale + 1e-7)
                y = math.floor((g.y - top) * scale + 1e-7)
                r = min(picture.get_width(), x + round(g.width * scale))
                b = min(picture.get_height(), y + round(g.height * scale))
                frame = picture.new_subpixbuf(x, y, r-x, b-y)
                grid = (g.width * scale, g.height * scale,
                        (g.x - left) * scale - x, (g.y - top) * scale - y)
                frames.append((i, frame, grid))
        else:
            frames = [(0, picture, None)]
        for i, frame, grid in frames:
            selector = Editor(self)
            self.selectors.append(selector)
            selector.connect('destroy', self.selection_closed)
            selector.begin_selection(frame, i, self.editor_placement(i), grid)
        self.selectors[0].present()

    def selection_closed(self, selector):
        if selector in self.selectors:
            others, self.selectors = self.selectors, []
            for other in others:
                if other != selector:
                    other.destroy()
            if self.window is not None:
                self.show_editor()

    def region_selected(self, editor):
        others, self.selectors = self.selectors, []
        for other in others:
            if other != editor:
                other.destroy()
        if self.window is not None:
            self.window.destroy()
        self.window = editor
        editor.connect('destroy', self.window_destroyed)
        if editor.transparent_editor:
            from gi.repository import GdkX11
            editor.present_with_time(GdkX11.x11_get_server_time(editor.get_window()))
        else:
            editor.present()

    def capture(self):
        if self.capturing or self.selectors:
            return
        visible = self.window is not None and self.window.get_visible()
        if visible:
            self.window.hide()
        self.capturing = True
        requested_at_ns = time.time_ns()
        self.hold()

        def complete(uri, error):
            self.capturing = False
            try:
                if error:
                    self.error(error)
                elif uri:
                    file = Gio.File.new_for_uri(uri)
                    identity = portal.capture_file_identity(file, requested_at_ns)
                    if self.load_image(file, selecting=True):
                        removed = False
                        try:
                            removed = identity is not None and portal.forget_capture(identity)
                        except FileNotFoundError:
                            removed = True
                        except OSError:
                            pass
                        if removed:
                            recent = Gtk.RecentManager.get_default()
                            if recent is not None and recent.has_item(uri):
                                try:
                                    recent.remove_item(uri)
                                except GLib.Error:
                                    pass

                elif visible:
                    self.show_editor()
            finally:
                self.release()

        try:
            bus = portal.capture_connection()
        except GLib.Error as error:
            complete(None, error.message)
            return

        def captured(uri, error):
            try:
                complete(uri, error)
            finally:
                bus.close(None, None, None)

        def start():
            try:
                portal.screenshot(bus, captured)
            except GLib.Error as error:
                captured(None, error.message)
            return GLib.SOURCE_REMOVE

        if portal.has_capture_permission(bus):
            GLib.timeout_add(180 if visible else 1, start)
            return

        # GNOME Shell compares the focused desktop ID with the portal caller
        # before it will display the system permission dialog.
        prompt = Gtk.MessageDialog(message_type=Gtk.MessageType.INFO,
                                   text='允许 ScreenPin 获取桌面画面')
        self.add_window(prompt)
        prompt.format_secondary_text('点击继续，然后在 GNOME 的截图授权提示中选择允许。')
        prompt.add_buttons('取消', Gtk.ResponseType.CANCEL, '继续', Gtk.ResponseType.OK)
        pending = False

        def authorized(uri, error):
            prompt.destroy()
            if not uri:
                captured(None, error)
                return
            # The authorization window may be in this first frame. Capture
            # again after it unmaps, so it cannot appear in the selection.
            file = Gio.File.new_for_uri(uri)
            identity = portal.capture_file_identity(file, requested_at_ns)
            if identity:
                try:
                    portal.forget_capture(identity)
                except OSError:
                    pass
            GLib.timeout_add(220, start)

        def respond(dialog, response):
            nonlocal pending
            if pending:
                return
            if response != Gtk.ResponseType.OK:
                dialog.destroy()
                captured(None, None)
                return
            pending = True
            dialog.set_response_sensitive(Gtk.ResponseType.OK, False)
            dialog.set_response_sensitive(Gtk.ResponseType.CANCEL, False)
            try:
                portal.screenshot(bus, authorized)
            except GLib.Error as error:
                authorized(None, error.message)

        prompt.connect('response', respond)
        prompt.show_all()
        prompt.present()

    def pin_current(self):
        if self.window is not None and self.window.picture is not None:
            self.window.finish_text()
            self.window.commit_preview()
            editor = self.window
            placement = None
            if editor.crop is not None:
                scale, left, top = editor.transform()
                area = editor.canvas.get_allocation()
                monitor = editor.capture_monitor
                placement = {
                    'output': editor.get_screen().get_monitor_plug_name(monitor),
                    'index': monitor,
                    'rect': [left / area.width, top / area.height,
                             editor.picture.get_width() * scale / area.width,
                             editor.picture.get_height() * scale / area.height],
                }
            if self.pin(render.flatten(editor.picture, editor.marks), placement):
                self.window.close()

    def worker_message(self, payload):
        self.pin_process.stdin.write((json.dumps(payload) + '\n').encode())
        self.pin_process.stdin.flush()

    def pin(self, picture, placement=None):
        if not os.environ.get('DISPLAY'):
            self.error('当前会话没有可用的 XWayland，无法自动置顶。')
            return False
        path = None
        try:
            if self.pin_process is None:
                self.pin_files = tempfile.TemporaryDirectory(prefix='screenpin-')
                self.pin_process = subprocess.Popen(
                    [sys.executable, '-m', 'screenpin', '--pin-worker'],
                    stdin=subprocess.PIPE, env={**os.environ, 'GDK_BACKEND': 'x11'},
                )
                self.hold()
                GLib.child_watch_add(GLib.PRIORITY_DEFAULT, self.pin_process.pid, self.pin_closed)
            with tempfile.NamedTemporaryFile(dir=self.pin_files.name, suffix='.png', delete=False) as image:
                path = Path(image.name)
            picture.savev(str(path), 'png', [], [])
            self.worker_message({'file': str(path), 'placement': placement,
                                 'shadow': self.shadow_color.to_string()})
            if self.window is not None:
                self.window.status.set_text('已贴图。右键可关闭贴图。')
            return True
        except (OSError, GLib.Error) as error:
            if path is not None:
                path.unlink(missing_ok=True)
            self.error(f'贴图失败：{error}')
            return False

    def pin_closed(self, pid, status):
        if self.pin_process is not None and self.pin_process.pid == pid:
            self.pin_process.returncode = os.waitstatus_to_exitcode(status)
            self.pin_process.stdin.close()
            self.pin_process = None
            self.pin_files.cleanup()
            self.pin_files = None
            if status:
                self.error('置顶贴图进程退出，请检查 XWayland 会话。')
        self.release()


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    return ScreenPin().run(sys.argv)
