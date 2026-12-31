#!/usr/bin/env bash
# Install App Grid Editor for the current user (no sudo, no dependencies beyond python3-gi).
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/appgrid-editor"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
PY="${PYTHON:-/usr/bin/python3}"

if ! "$PY" -c 'import gi' 2>/dev/null; then
  echo "python3-gi (PyGObject) is required. Debian/Ubuntu: sudo apt install python3-gi；Arch: sudo pacman -S python-gobject" >&2
  exit 1
fi

mkdir -p "$DEST" "$APPS"
cp "$SRC/core.py" "$SRC/editor.py" "$SRC/editor.html" "$SRC/reorder.py" "$DEST/"
icon_src="$SRC/docs/screenshots/icon.png"
[ -f "$icon_src" ] && cp "$icon_src" "$DEST/icon.png"

# NOTE: write to a temp name then rm + mv: GNOME Shell caches .desktop entries and only
# reloads its app list when the directory sees a create/delete, not an in-place overwrite.
TMPD="$APPS/.appgrid-editor.desktop.tmp"
cat > "$TMPD" <<EOF
[Desktop Entry]
Type=Application
Name=App Grid Editor
Name[zh_CN]=应用菜单排序
Comment=Drag and drop your GNOME app grid order and categories
Comment[zh_CN]=拖拽调整 GNOME 应用菜单的顺序与分类文件夹
Exec=$PY $DEST/editor.py
Icon=$DEST/icon.png
Terminal=false
Categories=Utility;Settings;
StartupNotify=false
EOF
rm -f "$APPS/appgrid-editor.desktop"
mv "$TMPD" "$APPS/appgrid-editor.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" >/dev/null 2>&1 || true

# carry over an existing mapping on re-install / upgrade
if [ -f "$SRC/mapping.json" ] && [ ! -f "$DEST/mapping.json" ]; then
  cp "$SRC/mapping.json" "$DEST/mapping.json"
fi

if [ ! -f "$DEST/mapping.json" ]; then
  echo "→ no mapping.json yet, generating a first-pass layout from .desktop Categories"
  case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in zh*) LOC_LANG=zh ;; *) LOC_LANG=en ;; esac
  "$PY" "$DEST/reorder.py" --init --lang "${LANG_CODE:-$LOC_LANG}" || true
fi

echo
echo "Installed to $DEST"
echo "Launch: application menu → App Grid Editor (应用菜单排序)"
echo "Or:     $PY $DEST/editor.py"
echo "CLI:    $PY $DEST/reorder.py --check"
echo "Remove: $SRC/uninstall.sh"
