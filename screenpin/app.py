"""ScreenPin editor and desktop application."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('PangoCairo', '1.0')
gi.require_foreign('cairo')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from screenpin import portal, render


class Editor(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='ScreenPin')
        self.set_default_size(960, 700)
        self.app = app
        self.picture = None
        self.marks = []
        self.preview = None
        self.tool = 'arrow'
        self.status = Gtk.Label(label='选择截图，或从剪贴板打开一张图片。', xalign=0)

        header = Gtk.HeaderBar(title='ScreenPin', show_close_button=True)
        self.set_titlebar(header)
        header.pack_start(self.button('截图', app.capture))
        header.pack_start(self.button('打开图片', self.open_image))
        self.output_actions = [
            self.button('复制', self.copy),
            self.button('保存 PNG', self.save),
            self.button('贴图', app.pin_current),
        ]
        for button in reversed(self.output_actions):
            header.pack_end(button)

        toolbar = Gtk.Box(spacing=7, margin_start=12, margin_end=12,
                          margin_top=8, margin_bottom=8)
        first = None
        for tool, label in [('arrow', '箭头'), ('rect', '矩形'), ('pen', '画笔'),
                            ('text', '文字'), ('mosaic', '马赛克')]:
            radio = Gtk.RadioButton.new_with_label_from_widget(first, label)
            radio.set_mode(False)
            radio.connect('toggled', self.select_tool, tool)
            toolbar.pack_start(radio, False, False, 0)
            if first is None:
                first = radio
        self.color = Gtk.ColorButton()
        red = Gdk.RGBA()
        red.parse('#e5484d')
        self.color.set_rgba(red)
        self.color.set_tooltip_text('标注颜色')
        toolbar.pack_start(self.color, False, False, 0)
        self.width = Gtk.SpinButton.new_with_range(1, 32, 1)
        self.width.set_value(4)
        self.width.set_tooltip_text('线宽（原图像素）')
        toolbar.pack_start(self.width, False, False, 0)
        self.undo_button = self.button('撤销', self.undo)
        toolbar.pack_end(self.undo_button, False, False, 0)
        toolbar.pack_end(self.button('从剪贴板打开', self.paste_into_editor), False, False, 0)

        self.canvas = Gtk.DrawingArea()
        self.canvas.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                               Gdk.EventMask.BUTTON_RELEASE_MASK |
                               Gdk.EventMask.POINTER_MOTION_MASK)
        self.canvas.connect('draw', self.draw_canvas)
        self.canvas.connect('button-press-event', self.press)
        self.canvas.connect('motion-notify-event', self.motion)
        self.canvas.connect('button-release-event', self.release)
        self.connect('key-press-event', self.key_press)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(toolbar, False, False, 0)
        box.pack_start(self.canvas, True, True, 0)
        self.status.set_margin_start(12)
        self.status.set_margin_bottom(8)
        box.pack_start(self.status, False, False, 0)
        self.add(box)
        self.update_actions()

    @staticmethod
    def button(label, callback):
        button = Gtk.Button(label=label)
        button.connect('clicked', lambda *_: callback())
        return button

    def select_tool(self, button, tool):
        if button.get_active():
            self.tool = tool

    def update_actions(self):
        for button in self.output_actions:
            button.set_sensitive(self.picture is not None)
        self.undo_button.set_sensitive(bool(self.marks))

    def set_picture(self, picture):
        self.picture = picture
        self.marks.clear()
        self.preview = None
        self.status.set_text(f'{picture.get_width()} × {picture.get_height()} 像素')
        self.update_actions()
        self.canvas.queue_draw()

    def transform(self):
        width, height = self.picture.get_width(), self.picture.get_height()
        area = self.canvas.get_allocation()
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
        cr.set_source_rgb(0.14, 0.15, 0.17)
        cr.paint()
        if self.picture is None:
            return
        scale, left, top = self.transform()
        cr.translate(left, top)
        cr.scale(scale, scale)
        marks = [*self.marks, self.preview] if self.preview else self.marks
        render.draw(cr, self.picture, marks)

    def press(self, canvas, event):
        if event.button != 1 or self.picture is None:
            return False
        point = self.position(event)
        if point is None:
            return False
        color = self.color.get_rgba()
        mark = render.Mark(self.tool, [point], (color.red, color.green, color.blue, color.alpha),
                           self.width.get_value())
        if self.tool == 'text':
            dialog = Gtk.Dialog(title='添加文字', transient_for=self, modal=True)
            dialog.add_buttons('取消', Gtk.ResponseType.CANCEL, '添加', Gtk.ResponseType.OK)
            entry = Gtk.Entry(margin=12, activates_default=True, width_chars=32)
            dialog.get_content_area().add(entry)
            dialog.set_default_response(Gtk.ResponseType.OK)
            dialog.show_all()
            confirmed = dialog.run() == Gtk.ResponseType.OK
            mark.text = entry.get_text().strip()
            dialog.destroy()
            if confirmed and mark.text:
                self.marks.append(mark)
                self.update_actions()
        else:
            self.preview = mark
        self.canvas.queue_draw()
        return True

    def motion(self, canvas, event):
        if self.preview is None:
            return False
        point = self.position(event, clamp=True)
        if self.preview.tool == 'pen':
            self.preview.points.append(point)
        else:
            self.preview.points[1:] = [point]
        self.canvas.queue_draw()
        return True

    def release(self, canvas, event):
        if event.button != 1 or self.preview is None:
            return False
        self.motion(canvas, event)
        if self.preview.tool == 'pen' or self.preview.points[0] != self.preview.points[-1]:
            self.marks.append(self.preview)
        self.preview = None
        self.update_actions()
        self.canvas.queue_draw()
        return True

    def undo(self):
        if self.marks:
            self.marks.pop()
            self.update_actions()
            self.canvas.queue_draw()

    def key_press(self, window, event):
        if not event.state & Gdk.ModifierType.CONTROL_MASK:
            return False
        action = {
            Gdk.KEY_z: self.undo,
            Gdk.KEY_c: self.copy,
            Gdk.KEY_s: self.save,
            Gdk.KEY_t: self.app.pin_current,
            Gdk.KEY_v: self.paste_into_editor,
        }.get(Gdk.keyval_to_lower(event.keyval))
        if action:
            action()
            return True
        return False

    def copy(self):
        if self.picture:
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_image(render.flatten(self.picture, self.marks))
            clipboard.store()
            self.status.set_text('已复制到剪贴板')

    def save(self):
        if self.picture is None:
            return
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

    def open_image(self):
        dialog = Gtk.FileChooserDialog(title='打开图片', transient_for=self)
        dialog.add_buttons('取消', Gtk.ResponseType.CANCEL, '打开', Gtk.ResponseType.ACCEPT)
        images = Gtk.FileFilter(name='图片')
        images.add_pixbuf_formats()
        dialog.add_filter(images)
        path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.ACCEPT else None
        dialog.destroy()
        if path:
            self.app.load_image(Gio.File.new_for_path(path))

    def paste_into_editor(self):
        self.app.clipboard_image(self.set_picture)


class ScreenPin(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='io.github.wzukhh.ScreenPin',
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.capturing = False
        self.pin_process = None
        self.pin_files = None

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
        self.show_editor()

    def do_command_line(self, command):
        args = command.get_arguments()[1:]
        if args == ['--capture']:
            self.capture()
        elif args == ['--paste']:
            had_window = self.window is not None and self.window.get_visible()
            self.show_editor()
            def paste(picture):
                if self.pin(picture) and not had_window:
                    self.editor().destroy()
            GLib.timeout_add(300, self.read_clipboard_once, paste)
        elif len(args) == 1 and not args[0].startswith('-'):
            self.load_image(command.create_file_for_arg(args[0]))
        elif not args:
            self.activate()
        else:
            return 2
        return 0

    def error(self, text):
        self.show_editor()
        self.editor().status.set_text(text)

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

    def load_image(self, file):
        try:
            stream = file.read(None)
            try:
                picture = GdkPixbuf.Pixbuf.new_from_stream(stream, None)
            finally:
                stream.close(None)
            self.editor().set_picture(picture)
            self.show_editor()
        except GLib.Error as error:
            self.error(error.message)

    def capture(self):
        if self.capturing:
            return
        self.capturing = True
        self.hold()
        visible = self.window is not None and self.window.get_visible()
        if visible:
            self.window.hide()

        def complete(uri, error):
            self.capturing = False
            try:
                if error:
                    self.error(error)
                elif uri:
                    self.load_image(Gio.File.new_for_uri(uri))
                elif visible:
                    self.show_editor()
            finally:
                self.release()

        def start():
            try:
                portal.screenshot(complete)
            except GLib.Error as error:
                complete(None, error.message)
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(180 if visible else 1, start)

    def pin_current(self):
        if self.window is not None and self.window.picture is not None:
            self.pin(render.flatten(self.window.picture, self.window.marks))

    def pin(self, picture):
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
            self.pin_process.stdin.write((json.dumps(str(path)) + '\n').encode())
            self.pin_process.stdin.flush()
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
