# ScreenPin

[简体中文](#简体中文) · [English](#english)

## 简体中文

面向 Ubuntu GNOME Wayland 的截图、标注和自动置顶贴图工具。

ScreenPin 通过 GNOME 的单次截图接口冻结桌面。你可以在任一显示器上框选，直接在原位标注，再复制、保存 PNG 或置顶贴图。首次截图时，请按 GNOME 提示授权。

### Ubuntu 26.04 从源码构建并安装

先确认已安装 Git，然后在终端运行：

```sh
git clone https://github.com/wzukhh/screenpin.git
cd screenpin
sh build-deb.sh
sudo apt install ./dist/screenpin_0.12.0~trial6_all.deb
```

从应用菜单打开 **ScreenPin**。在“设置 → 键盘 → 自定义快捷键”中，可将 `screenpin --capture` 绑定到 F1，将 `screenpin --paste` 绑定到 F3。如果按键已被占用，可以换成其他可用的键。编辑窗口中的 Ctrl+C、Ctrl+S、Ctrl+T、Ctrl+Z 分别用于复制、保存、贴图和撤销。

### 截图与贴图

1. 按 F1 获取当前桌面的一帧。GNOME 可能闪一下。即使视频继续播放，随后框选的也是按键时捕获的画面。
2. 在任一显示器上拖出选区，松手后使用浮动工具栏标注。拖动选区可移动位置，拖动边缘的控制点可调整大小。编辑时选区保持冻结，周围继续显示桌面。
3. 按回车、在选区内双击左键或点击对勾即可复制带标注的图片并关闭编辑器。按 F3 可在原位贴图，点击保存按钮可导出 PNG。Esc 退出，框选时也可右键取消。

选区尺寸按系统截图的原始像素显示，复制和 PNG 导出均保留这些像素。每次可选一块显示器内的区域。如果 GNOME 报告的布局与截图比例不符，ScreenPin 会在一块屏幕上显示完整画面供框选。

贴图以选区在桌面上的大小（100%）打开。左键拖动可移动，滚轮缩放时会显示百分比，按 0 可恢复原始大小，右键可打开菜单关闭贴图。

启动后顶栏图标提供截图、贴图、阴影颜色与退出。颜色设置会应用到已打开和以后的贴图。

### 标注与保存

- 箭头、矩形和椭圆按住左键拖动预览，松手完成。滚轮调整预览或刚完成的标注粗细。复制或贴图成功后收起编辑界面。不同工具分别记住上次使用的数值。
- 马赛克与画笔都支持按住左键涂抹，滚轮可调整笔刷大小。
- 选中文字工具，点击截图即可输入。用 Shift+Enter 换行，Ctrl+Enter 完成文字。点击已有文字可继续编辑，按住拖动可调整位置，滚轮或工具栏字号可调整大小。
- GNOME 的截图接口会生成中间 PNG。ScreenPin 读入后会清理本次临时原图，点「保存」才会保留编辑后的 PNG。

### 开发

依赖 Python 3、PyGObject、GTK 3、Cairo、Pango、GNOME 截图 Portal 和 XWayland。安装程序会配置软件包依赖。开发时也可运行：

```sh
sudo apt install python3-gi python3-cairo python3-gi-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0 xdg-desktop-portal-gnome xwayland gir1.2-ayatanaappindicator3-0.1
/usr/bin/python3 -m screenpin
sh build-deb.sh
```

截图由公开的 XDG Desktop Portal 完成。编辑器按原始像素坐标保存标注。一个随应用分发的 XWayland 子进程复用多个置顶窗口，关闭最后一张贴图时退出。GNOME Shell 扩展无需安装。置顶适用于普通应用窗口，锁屏等系统层由 GNOME 管理。

本项目使用 [MIT 许可证](LICENSE)。

## English

ScreenPin is a screenshot, annotation, and always-on-top image tool for Ubuntu GNOME on Wayland.

ScreenPin freezes the desktop using a single GNOME screenshot request. Select a region on any monitor, annotate it in place, then copy it, save a PNG, or pin it above other windows. On first use, allow capture when GNOME prompts you.

### Build and install from source on Ubuntu 26.04

Make sure Git is installed, then run:

```sh
git clone https://github.com/wzukhh/screenpin.git
cd screenpin
sh build-deb.sh
sudo apt install ./dist/screenpin_0.12.0~trial6_all.deb
```

Open **ScreenPin** from the application menu. To add shortcuts, use **Settings → Keyboard → Custom Shortcuts** and bind `screenpin --capture` to F1 and `screenpin --paste` to F3, or choose available keys. In the editor, Ctrl+C copies, Ctrl+S saves, Ctrl+T pins, and Ctrl+Z undoes the last annotation.

### Capture and pin

1. Press F1 to capture a single desktop frame. GNOME may flash briefly. If a video keeps playing, the selection still uses the frame captured when you pressed the shortcut.
2. Drag a region on either monitor and release to annotate with the floating toolbar. Drag the selection to move it or drag its handles to resize it. The selected area stays frozen while the surrounding desktop remains live during editing.
3. Press Enter, double-click inside the selection, or click the check mark to copy the annotated image and close the editor. Press F3 to pin in place or use Save to export a PNG. Esc exits, and a right click also cancels during selection.

Selection dimensions use the original pixels of the system capture. Clipboard images and PNG exports retain those pixels. Each region fits within one monitor. If the frame and monitor layout have different proportions, ScreenPin shows the entire frame on one monitor for selection.

Pins open at the selection’s desktop size (100%). Drag to move a pin, scroll to zoom with a percentage indicator, press 0 to reset, or use the right-click menu to close it.

The tray menu offers capture, clipboard pinning, shadow color, and quit. Shadow color applies to current and future pins.

### Annotation and saving

- Press and drag to draw an arrow, rectangle or ellipse, then release to finish. Scroll to change the width of the current or most recent stroke. Copying or pinning dismisses the editor. Arrow, rectangle, and freehand tools remember their widths independently.
- Drag to paint with the pen or mosaic brush. Use the wheel to adjust brush size.
- Select the text tool and click the image to type in place. Shift+Enter adds a line and Ctrl+Enter confirms text. Click existing text to edit it, drag to move it, or adjust the font size with the wheel or toolbar.
- GNOME writes an intermediate PNG. After a successful import, ScreenPin removes that capture's original. Choose **Save** to keep the edited PNG.

### Development

```sh
sudo apt install python3-gi python3-cairo python3-gi-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0 xdg-desktop-portal-gnome xwayland gir1.2-ayatanaappindicator3-0.1
/usr/bin/python3 -m screenpin
sh build-deb.sh
```

The app captures through the public XDG Desktop Portal and renders annotations in source-image coordinates. Its bundled XWayland worker shares one process across pins and exits when the last pin closes. This setup requires no GNOME Shell extension. The compositor controls the stacking of system surfaces, including the lock screen.

Licensed under the [MIT License](LICENSE).
