# ScreenPin

[简体中文](#简体中文) · [English](#english)

## 简体中文

面向 Ubuntu GNOME Wayland 的截图、标注和自动置顶贴图工具。

打开 **ScreenPin** 后，GNOME 授权读取桌面画面后，在目标屏幕上拖动框选，松开后直接在选区内编辑，可以添加箭头、矩形、画笔、文字和马赛克，完成后复制、保存 PNG 或贴图。贴图有柔和阴影，支持用左键拖动、滚轮缩放和右键关闭。

## Ubuntu 26.04 从源码构建并安装

先确认已安装 Git，然后在终端运行：

```sh
git clone https://github.com/wzukhh/screenpin.git
cd screenpin
sh build-deb.sh
sudo apt install ./dist/screenpin_0.11.0_all.deb
```

从应用菜单打开 **ScreenPin**。在“设置 → 键盘 → 自定义快捷键”中，可将 `screenpin --capture` 绑定到 F1，将 `screenpin --paste` 绑定到 F3。如果按键已被占用，可以换成其他可用的键。编辑窗口中的 Ctrl+C、Ctrl+S、Ctrl+T、Ctrl+Z 分别用于复制、保存、贴图和撤销。

每次可在一块显示器内框选。若整张桌面截图的比例与 GNOME 报告的布局不符，ScreenPin 会在一块屏幕上显示完整桌面供框选。

框选时会显示像素尺寸。松开后，浮动工具栏贴在选区下方，空间不足时移到上方。拖动选区内部可以移动选区，拖动八个控制点可以调整大小。选择标注工具后即可绘制。点击对勾完成并复制。工具栏直接显示标注颜色和像素线宽，支持矩形和椭圆。GNOME 以统一缩放率合成桌面时，ScreenPin 根据显示器的实际输出尺寸校准画面，再按选区像素导出 PNG。选区贴图保留原位及选区在桌面上的大小，以此为 100%；滚轮缩放时显示当前百分比。按 0 或使用右键菜单恢复原始大小。GNOME 在单次取图时可能闪屏。

选区内 Esc 退出，F2 或 Enter 复制，F3 贴图。马赛克可先用滚轮或线宽控件设置笔刷直径，然后按住左键沿目标涂抹。

启动后顶栏图标提供截图、贴图、阴影颜色与退出。颜色设置会应用到已打开和以后的贴图。

### 标注与保存

- 箭头、矩形和椭圆按住左键拖动预览，松手完成。滚轮调整预览或刚完成的标注粗细。复制或贴图成功后收起编辑界面。不同工具分别记住上次使用的数值。
- 选中文字工具，点击截图即可输入。用 Shift+Enter 换行，Ctrl+Enter 完成文字。点击已有文字可继续编辑，按住拖动可调整位置，滚轮或工具栏字号可调整大小。
- GNOME 的截图接口会生成中间 PNG。ScreenPin 读入后会清理本次临时原图，点「保存」才会保留编辑后的 PNG。

## 开发

依赖 Python 3、PyGObject、GTK 3、Cairo、Pango、GNOME 截图 Portal 和 XWayland。安装程序会配置软件包依赖。开发时也可运行：

```sh
sudo apt install python3-gi python3-cairo python3-gi-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0 xdg-desktop-portal-gnome xwayland wl-clipboard gir1.2-ayatanaappindicator3-0.1
/usr/bin/python3 -m screenpin
sh build-deb.sh
```

截图由公开的 XDG Desktop Portal 完成。编辑器按原始像素坐标保存标注。一个随应用分发的 XWayland 子进程复用多个置顶窗口，关闭最后一张贴图时退出。GNOME Shell 扩展无需安装。置顶适用于普通应用窗口，锁屏等系统层由 GNOME 管理。

本项目使用 [MIT 许可证](LICENSE)。

## English

ScreenPin is a screenshot, annotation, and always-on-top image tool for Ubuntu GNOME on Wayland.

Open **ScreenPin** to request a desktop frame. Drag on the target monitor and release to annotate in place. The editor offers arrows, rectangles, freehand drawing, text, and pixelation. Copy the result, save it as a PNG, or pin it above ordinary application windows. Pins have a soft shadow. Drag a pin to move it, scroll to zoom, or right-click to close it.

### Build and install from source on Ubuntu 26.04

Make sure Git is installed, then run:

```sh
git clone https://github.com/wzukhh/screenpin.git
cd screenpin
sh build-deb.sh
sudo apt install ./dist/screenpin_0.11.0_all.deb
```

Open **ScreenPin** from the application menu. To add shortcuts, use **Settings → Keyboard → Custom Shortcuts** and bind `screenpin --capture` to F1 and `screenpin --paste` to F3, or choose available keys. In the editor, Ctrl+C copies, Ctrl+S saves, Ctrl+T pins, and Ctrl+Z undoes the last annotation.

Select within one monitor per capture. If the desktop frame and monitor layout have different proportions, ScreenPin shows the whole frame on one monitor for selection.

The selection shows its size in pixels. Release to reveal the floating toolbar below the selection, or above it near the screen edge. Drag inside with the move tool to reposition the selection, or drag one of eight handles to resize it. Choose a drawing tool to annotate. The check mark finishes and copies the result. The toolbar shows the annotation color and pixel width and offers rectangles and ellipses. When GNOME composes the desktop at a common scale, ScreenPin uses each monitor’s active output resolution to calibrate its frame and exports the resulting crop in pixels. Pins from a selection open at its desktop position and size (100%). Scrolling briefly shows the zoom percentage; press 0 or use the context menu to reset zoom. GNOME can flash during the single screenshot request.

After selecting a region, Esc exits, F2 or Enter copies, and F3 pins. Set the mosaic brush diameter with the wheel or width control, then drag to paint.

The tray menu offers capture, clipboard pinning, shadow color, and quit. Shadow color applies to current and future pins.

### Annotation and saving

- Press and drag to draw an arrow, rectangle or ellipse, then release to finish. Scroll to change the width of the current or most recent stroke. Copying or pinning dismisses the editor. Arrow, rectangle, and freehand tools remember their widths independently.
- Select the text tool and click the image to type in place. Shift+Enter adds a line and Ctrl+Enter confirms text. Click existing text to edit it, drag to move it, or adjust the font size with the wheel or toolbar.
- GNOME writes an intermediate PNG. After a successful import, ScreenPin removes that capture's original. Choose **Save** to keep the edited PNG.

### Development

```sh
sudo apt install python3-gi python3-cairo python3-gi-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0 xdg-desktop-portal-gnome xwayland wl-clipboard gir1.2-ayatanaappindicator3-0.1
/usr/bin/python3 -m screenpin
sh build-deb.sh
```

The app captures through the public XDG Desktop Portal and renders annotations in source-image coordinates. Its bundled XWayland worker shares one process across pins and exits when the last pin closes. This setup requires no GNOME Shell extension. The compositor controls the stacking of system surfaces, including the lock screen.

Licensed under the [MIT License](LICENSE).
