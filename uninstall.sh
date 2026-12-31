#!/usr/bin/env bash
# Remove App Grid Editor and undo what it wrote to the GNOME app grid.
set -euo pipefail
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/appgrid-editor"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
PY="${PYTHON:-/usr/bin/python3}"

ls -l "$DEST" >/dev/null 2>&1 && "$PY" -c "
import sys; sys.path.insert(0, '$DEST'); import core; core.reset_grid(); print('app grid reset to GNOME defaults')
" || echo "nothing to reset"

rm -f "$APPS/appgrid-editor.desktop"
rm -rf "$DEST"
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" >/dev/null 2>&1 || true
echo "uninstalled"
