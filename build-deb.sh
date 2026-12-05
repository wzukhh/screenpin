#!/bin/sh
set -eu
cd "$(dirname "$0")"
output_dir=${1:-dist}
mkdir -p "$output_dir"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT HUP INT TERM
mkdir -p "$stage/DEBIAN" "$stage/usr/bin" "$stage/usr/share/screenpin/screenpin" \
  "$stage/usr/share/applications" "$stage/usr/share/icons/hicolor/scalable/apps" \
  "$stage/usr/share/doc/screenpin"
cat > "$stage/DEBIAN/control" <<'CONTROL'
Package: screenpin
Version: 0.12.0~trial6
Section: graphics
Priority: optional
Architecture: all
Maintainer: ScreenPin contributors <140227866+wzukhh@users.noreply.github.com>
Depends: python3, python3-gi, python3-cairo, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-pango-1.0, xdg-desktop-portal-gnome, xwayland, gir1.2-ayatanaappindicator3-0.1
Description: Screenshot editor and floating image tool for GNOME
 Capture through the GNOME portal, annotate screenshots, and pin images
 over normal desktop windows.
CONTROL
cat > "$stage/usr/bin/screenpin" <<'LAUNCHER'
#!/bin/sh
if [ "${GDK_BACKEND:-}" = wayland ]; then export GDK_BACKEND=wayland,x11; fi
export PYTHONPATH=/usr/share/screenpin
exec /usr/bin/python3 -m screenpin "$@"
LAUNCHER
chmod 755 "$stage/usr/bin/screenpin"
cp screenpin/*.py "$stage/usr/share/screenpin/screenpin/"
cp data/*.desktop "$stage/usr/share/applications/"
cp data/*.svg "$stage/usr/share/icons/hicolor/scalable/apps/"
cp LICENSE "$stage/usr/share/doc/screenpin/copyright"
installed_size=$(du -sk "$stage/usr" | cut -f1)
printf 'Installed-Size: %s\n' "$installed_size" >> "$stage/DEBIAN/control"
dpkg-deb --root-owner-group --build "$stage" "$output_dir/screenpin_0.12.0~trial6_all.deb"
