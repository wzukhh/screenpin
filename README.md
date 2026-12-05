# ScreenPin

[简体中文](#简体中文) · [English](#english)

## 简体中文

面向 Ubuntu GNOME Wayland 的截图、标注和自动置顶贴图工具。

打开 **ScreenPin** 后，由 GNOME 提供框选界面。截图进入编辑器，可以添加箭头、矩形、画笔、文字和马赛克，完成后复制、保存 PNG 或贴图。贴图有柔和阴影，支持用左键拖动、滚轮缩放和右键关闭。

## Ubuntu 26.04 从源码构建并安装

先确认已安装 Git，然后在终端运行：

```sh
git clone https://github.com/wzukhh/screenpin.git
cd screenpin
sh build-deb.sh
sudo apt install ./dist/screenpin_0.3.0_all.deb
```

从应用菜单打开 **ScreenPin**。在“设置 → 键盘 → 自定义快捷键”中，可将 `screenpin --capture` 绑定到 F1，将 `screenpin --paste` 绑定到 F3。如果按键已被占用，可以换成其他可用的键。编辑窗口中的 Ctrl+C、Ctrl+S、Ctrl+T、Ctrl+Z 分别用于复制、保存、贴图和撤销。

### 标注与保存

- 选中箭头、矩形或画笔，把鼠标放在画布上滚动即可调整粗细。不同工具分别记住上次使用的数值。
- 选中文字工具，点击截图即可输入。用 Enter 换行，Ctrl+Enter 完成，Esc 取消。点击已有的文字可继续编辑。
- GNOME 的截图接口会生成中间 PNG。ScreenPin 读入后会清理本次临时原图，点「保存」才会保留编辑后的 PNG。

## 开发

依赖 Python 3、PyGObject、GTK 3、Cairo、Pango、GNOME 截图 Portal 和 XWayland。安装程序会配置软件包依赖。开发时也可运行：

```sh
sudo apt install python3-gi python3-cairo python3-gi-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0 xdg-desktop-portal-gnome xwayland
/usr/bin/python3 -m screenpin
sh build-deb.sh
```

截图由公开的 XDG Desktop Portal 完成。编辑器按原始像素坐标保存标注。一个随应用分发的 XWayland 子进程复用多个置顶窗口，关闭最后一张贴图时退出。GNOME Shell 扩展无需安装。置顶适用于普通应用窗口，锁屏等系统层由 GNOME 管理。

本项目使用 [MIT 许可证](LICENSE)。

## English

ScreenPin is a screenshot, annotation, and always-on-top image tool for Ubuntu GNOME on Wayland.

Open **ScreenPin** to select an area with GNOME's screenshot interface. The editor offers arrows, rectangles, freehand drawing, text, and pixelation. Copy the result, save it as a PNG, or pin it above ordinary application windows. Pins have a soft shadow. Drag a pin to move it, scroll to zoom, or right-click to close it.

### Build and install from source on Ubuntu 26.04

Make sure Git is installed, then run:

```sh
git clone https://github.com/wzukhh/screenpin.git
cd screenpin
sh build-deb.sh
sudo apt install ./dist/screenpin_0.3.0_all.deb
```

Open **ScreenPin** from the application menu. To add shortcuts, use **Settings → Keyboard → Custom Shortcuts** and bind `screenpin --capture` to F1 and `screenpin --paste` to F3, or choose available keys. In the editor, Ctrl+C copies, Ctrl+S saves, Ctrl+T pins, and Ctrl+Z undoes the last annotation.

### Annotation and saving

- Scroll over the canvas to set the stroke width or use the controls below the image. Arrow, rectangle, and freehand tools remember their widths independently.
- Select the text tool and click the image to type in place. Enter adds a line, Ctrl+Enter confirms, and Esc cancels. Click existing text to edit it.
- GNOME writes an intermediate PNG. After a successful import, ScreenPin removes that capture's original. Choose **Save** to keep the edited PNG.

### Development

```sh
sudo apt install python3-gi python3-cairo python3-gi-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0 xdg-desktop-portal-gnome xwayland
/usr/bin/python3 -m screenpin
sh build-deb.sh
```

The app captures through the public XDG Desktop Portal and renders annotations in source-image coordinates. Its bundled XWayland worker shares one process across pins and exits when the last pin closes. This setup requires no GNOME Shell extension. The compositor controls the stacking of system surfaces, including the lock screen.

Licensed under the [MIT License](LICENSE).
