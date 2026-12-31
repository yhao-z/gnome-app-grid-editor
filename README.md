# App Grid Editor · 应用菜单排序

A drag-and-drop editor for the GNOME **App Grid** (the menu that opens with <kbd>Super</kbd>).
Reorder icons, group apps into category folders, choose what sits on page 1 — then hit **Save & apply**
and the GNOME menu changes instantly. No GNOME Shell extension, no logout, no `dconf-editor` surgery.

GNOME 的 **应用菜单（App Grid）** 拖拽式编辑工具：改图标顺序、分好类文件夹、把常用放第 1 页，点一下“保存并生效”立刻生效。
不需要装 GNOME Shell 扩展，也不用登出或手动改 dconf。

![App Grid Editor, light theme (Chinese UI)](docs/screenshots/editor-light-zh.png)

<details>
<summary>More screenshots (dragging · dark theme) 更多截图</summary>

![Dragging an app into page 1](docs/screenshots/dragging-zh.png)

![Dark theme, English UI](docs/screenshots/editor-dark-en.png)
</details>

---

## Why this exists · 为什么做这个

Reordering GNOME's app grid by hand is slow: you have to press-and-hold a single icon for
`DRAG_PAGE_SWITCH_INITIAL_TIMEOUT` before it starts dragging, can only move one icon at a time, and
pushing it to another page means hovering at the screen edge and waiting for the page to flip.
Many people ask for an easier way and the answers are "drag harder" or "install an extension that
sorts alphabetically".

Under the hood the grid is just three GSettings keys — so an editor does not have to fight the
drag-and-drop interaction at all:

| what | GSettings schema / key | content |
|---|---|---|
| icon order | `org.gnome.shell` → `app-picker-layout` (`aa{sv}`) | one dict per page: `{app_id: {'position': i}}`; a folder tile is keyed by its folder id |
| folders | `org.gnome.desktop.app-folders` → `folder-children` + relocatable `/org/gnome/desktop/app-folders/folders/<id>/` | `name`, `translate`, `apps` (its order is the order inside the folder), `categories`, `excluded-apps` |
| dock | `org.gnome.shell` → `favorite-apps` | **these apps do not appear in the grid at all** (gnome-shell ≥ 49 `_loadApps` filters them out); folders exclude them too |

Two gotchas the tool handles for you:

* Editing a folder's `apps` makes gnome-shell re-save `app-picker-layout` from its current state,
  so folders must be written **before** the layout (with a short settle delay) or the ordering is lost.
* Apps not listed in `app-picker-layout` are appended by gnome-shell in alphabetical order, so the
  editor always writes every app explicitly.

## Features · 功能

* **Drag anything anywhere** — reorder page-1 icons, move apps in/out of folders, drag from the
  "unassigned" tray; browser drag & drop, no long-press, works one-handed.
* **Real folder management** — create, rename, reorder, delete folders; icons from the actual
  desktop files of your installed apps.
* **Live limits** — warns when page 1 would overflow (24 slots: 6×4) or a folder would need an
  inner page (9 slots: 3×3).
* **One-click auto-categorize** — builds a starting layout from the `.desktop` `Categories`
  (Office / Media / Games / Development / Internet / System / Utilities), handy for a fresh machine.
* **`mapping.json` is the source of truth** — human editable, diff-able, backed up on every save
  (`mapping.bak.json`); a CLI (`reorder.py`) applies it headlessly.
* **Local only** — the server listens on `127.0.0.1:8765`, nothing leaves your machine.
* UI in **中文 or English** (follows the browser language, or `?lang=zh` / `?lang=en`).

## Requirements · 环境要求

* GNOME Shell **45 – 51** (developed and tested on GNOME 51.2, Arch/CachyOS, Wayland).
* `/usr/bin/python3` with PyGObject (`import gi`) — preinstalled on GNOME desktops.
  * Debian/Ubuntu: `sudo apt install python3-gi`
  * Arch/CachyOS: `sudo pacman -S python-gobject`
  * Fedora: `sudo dnf install python3-gobject`
* Any browser for the UI.

## Install · 安装

```bash
git clone https://github.com/yhao-z/gnome-app-grid-editor.git
cd gnome-app-grid-editor
./install.sh
```

`install.sh` copies the app to `~/.local/share/appgrid-editor/`, adds an **App Grid Editor /
应用菜单排序** launcher to your application menu, and — if you have no `mapping.json` yet —
generates a first-pass category layout from the `.desktop` files and applies it
(so your menu is already tidy before you touch anything).

Then open the menu, find **App Grid Editor** (it may be inside a folder it just created), or run:

```bash
/usr/bin/python3 ~/.local/share/appgrid-editor/editor.py
```

On a fresh machine the UI just shows everything as "unassigned"; you can also press
**Auto-categorize** any time to regenerate a category layout without touching GNOME until you save.

### Run it in place (without installing)

```bash
/usr/bin/python3 editor.py          # opens http://127.0.0.1:8765
```

### Uninstall · 卸载

```bash
./uninstall.sh          # removes the launcher + installed files, resets folders & grid layout
```

(That resets `folder-children` and `app-picker-layout` to stock GNOME behaviour; `favorite-apps`
is never touched.)

## Usage · 使用

| area | what you can do |
|---|---|
| **Page 1 · Hot icons** (第 1 页 · 常用) | icons shown directly, in this order; drag to reorder, drop an app here to pin it to page 1 |
| **Category folders** (分类文件夹) | each card is a folder: rename it, `‹ ›` to move the folder earlier/later, `✕` to delete it (its apps go back to unassigned), drag icons between folders |
| **Unassigned** (未分类) | apps that are in neither page 1 nor a folder — gnome-shell appends them at the end alphabetically; drag them where you want |
| **✕ on an icon** | move it to *Unassigned* |
| **Save & apply** (保存并生效) | writes `mapping.json` (previous one kept as `mapping.bak.json`) and applies it to GSettings immediately |

Icons pinned to the dock are **not** part of the grid (GNOME hides them there); the header tells you
how many there are. Pin/unpin them via the usual right-click → *Pin to Dash*.

### `mapping.json`

```json
{
  "tiles": ["org.gnome.Nautilus.desktop", "org.gnome.Console.desktop"],
  "folders": [
    ["office", "Office", ["libreoffice-writer.desktop", "org.gnome.Evince.desktop"]],
    ["dev", "Development", ["code.desktop", "org.gnome.Meld.desktop"]]
  ]
}
```

Folder ids must be ASCII (`[A-Za-z0-9_-]`), the display name can be anything (set with
`translate=false`, so no gettext lookup is attempted). Apps listed twice, unknown ids, or an empty
folder name are rejected by `validate()` before anything is written.

### CLI

```bash
/usr/bin/python3 ~/.local/share/appgrid-editor/reorder.py            # apply mapping.json
/usr/bin/python3 ~/.local/share/appgrid-editor/reorder.py --check    # validate only
/usr/bin/python3 ~/.local/share/appgrid-editor/reorder.py --init --lang zh   # build from Categories
/usr/bin/python3 ~/.local/share/appgrid-editor/reorder.py --reset    # back to stock GNOME grid
```

## Files · 文件

```
core.py       GSettings/dconf plumbing: grid_apps(), suggest_mapping(), validate(), apply(), reset_grid()
editor.py     local HTTP server (127.0.0.1:8765) + JSON API + icon resolver
editor.html   the UI (vanilla JS, pointer-event drag & drop, light/dark, zh/en)
reorder.py    CLI wrapper around core.py
install.sh    user-level installer (launcher + optional --init), uninstall.sh reverses it
docs/         icon.svg + screenshots
```

## Troubleshooting · 疑难

* **Clicking the menu entry does nothing.** Check `~/.local/share/appgrid-editor/editor.log`
  (every start, bind failure and crash is appended there). If the install directory was moved or
  the launcher still has an old `Exec=` line, run `./install.sh` again — GNOME Shell caches
  `.desktop` files and only re-reads them on a create/delete in `~/.local/share/applications`
  (the installer writes the file via temp + `rm` + `mv` for that reason). Logging out and back in
  always clears the cache.
* **The browser tab is blank / connection refused.** The server is per-user on `127.0.0.1:8765`;
  check the log, and make sure nothing else owns that port (the editor then moves to 8766+).
* A second click while the editor is already running just opens the page again.
* **旧路径的启动器点了没反应**：看 `~/.local/share/appgrid-editor/editor.log`；如果装完挪过目录，
  再跑一次 `./install.sh`（GNOME Shell 会缓存 .desktop，必须删了重建才会重读），或者注销重登。

## Compatibility notes · 兼容性说明

* Page capacity is read as 24 (6×4, the mode GNOME picks on 16:9 screens) and the folder dialog as
  9 (3×3, hard-coded in gnome-shell). On unusual aspect ratios GNOME may choose 8×3 / 4×6 / 3×8 —
  all hold 24 tiles, except very narrow windows.
* GNOME 49+ hides dock favorites from the grid; on GNOME 45–48 they were shown. The editor always
  mirrors whatever gnome-shell reports as the grid content.
* The tool writes the same keys the shell writes when you drag icons by hand, so it is exactly as
  reversible: `--reset` / `uninstall.sh`, or restore a `dconf dump` backup.
* Tested on GNOME Shell 51.2 (Wayland). The layout format (`aa{sv}` with `position`) has been stable
  since GNOME 40; older shells (3.38–44) also use `app-picker-layout` but that is untested.

## License

MIT — see [LICENSE](LICENSE).
