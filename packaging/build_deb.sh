#!/bin/sh
# DEB パッケージを作る:  sh packaging/build_deb.sh
set -e
cd "$(dirname "$0")/.."
VER=$(python3 -c "import utsushimado; print(utsushimado.__version__)")
PKG=build/utsushimado_${VER}_all
rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/usr/lib/utsushimado" \
         "$PKG/usr/share/applications" "$PKG/usr/share/icons/hicolor/scalable/apps" \
         "$PKG/usr/share/doc/utsushimado"
cp -r utsushimado "$PKG/usr/lib/utsushimado/"
find "$PKG" -name "__pycache__" -type d -prune -exec rm -rf {} +
cat > "$PKG/usr/bin/utsushimado" <<'SH'
#!/bin/sh
export PYTHONPATH=/usr/lib/utsushimado
exec python3 -m utsushimado "$@"
SH
chmod 755 "$PKG/usr/bin/utsushimado"
cp packaging/utsushimado.desktop "$PKG/usr/share/applications/"
cp packaging/utsushimado-unzip.desktop "$PKG/usr/share/applications/"
cp utsushimado/utsushimado.svg "$PKG/usr/share/icons/hicolor/scalable/apps/"
cp LICENSE "$PKG/usr/share/doc/utsushimado/copyright"
cat > "$PKG/DEBIAN/control" <<CTRL
Package: utsushimado
Version: ${VER}
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-pyside6.qtwidgets, python3-pyside6.qtgui, python3-pyside6.qtcore, udisks2, pkexec | policykit-1, xdg-user-dirs
Suggests: pst-utils, thunderbird
Maintainer: Kenji Iida <kenjiiida-commits@users.noreply.github.com>
Homepage: https://github.com/kenjiiida-commits/UtsushiMado
Description: Windows to Ubuntu migration assistant (UtsushiMado)
 UtsushiMado finds Windows on the same PC (dual boot) or user folders
 copied from Windows to a USB stick or external disk, opens them
 read-only, and helps you move to Ubuntu:
  - copies Documents, Pictures, Music, Videos, Desktop and Downloads
    (including OneDrive folders) into the matching Ubuntu folders
  - exports Chrome / Edge / Firefox bookmarks to one HTML file
  - sets your Windows wallpaper as the Ubuntu wallpaper
  - suggests and installs Ubuntu alternatives for your Windows software
  - explains Windows vs Ubuntu differences for the first day
  - keeps a migration checklist report (HTML)
  - moves Thunderbird mail and converts Outlook .pst files
  - extracts Windows ZIP files without garbled Japanese file names
  - shows a checklist of things to do on Windows before moving
 A demo mode lets you try everything without Windows.
 Nothing on the Windows side is changed.
CTRL
dpkg-deb --root-owner-group --build "$PKG" >/dev/null
echo "作成しました: $PKG.deb"
