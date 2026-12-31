# AGENTS.md — technical guide for developers and AI agents

This file is the long version. The user-facing READMEs are deliberately plain
([README.md](README.md), [README.zh-CN.md](README.zh-CN.md)).

App Grid Editor is a **local web UI + tiny Python backend** that edits the GNOME app grid
(the <kbd>Super</kbd> app menu) by writing GSettings. It is *not* a GNOME Shell extension and needs
no logout. Everything runs as the user; no network access except `127.0.0.1`.

## Repo layout

```
core.py       GSettings/dconf plumbing (no HTTP, no UI): grid_apps(), suggest_mapping(),
              validate(), normalize(), apply(), reset_grid(), _flush()
editor.py     threaded HTTP server on 127.0.0.1:8765 (+ API, icon resolver, launcher helpers)
editor.html   single-file UI: vanilla JS, pointer-event drag & drop, light/dark, zh/en strings
reorder.py    CLI wrapper around core.apply() (--check / --init / --reset)
install.sh    per-user install to ~/.local/share/appgrid-editor + .desktop launcher
uninstall.sh  removes launcher + install dir, calls core.reset_grid()
docs/         icon.svg, screenshots (generated, see "Screenshots")
```

Runtime: **/usr/bin/python3 with PyGObject (gi)** — system python, *not* a venv (venvs usually lack
`gi`). Only the standard library is allowed otherwise (no pip installs, no build step).
Target: GNOME Shell 45–51 (developed/tested on 51.2, Arch/CachyOS, Wayland).

## Where the GNOME app grid lives (the whole contract)

| what | GSettings | format |
|---|---|---|
| icon order | `org.gnome.shell` → `app-picker-layout` | `aa{sv}`: list of pages, page = `{id: {'position': <i>}}` |
| folders | `org.gnome.desktop.app-folders` → `folder-children` (`as`) | list of folder ids, in tile order |
| one folder | relocatable `/org/gnome/desktop/app-folders/folders/<id>/` | `name` (s), `translate` (b), `apps` (`as`, its **order** is the order inside the folder), `categories`, `excluded-apps` |
| dock | `org.gnome.shell` → `favorite-apps` | untouched by this tool |

`id` in `app-picker-layout` is the `.desktop` basename (e.g. `org.gnome.Nautilus.desktop`) for apps,
and the **folder id** (e.g. `office`) for folder tiles.

### gnome-shell 51 behaviour (read from `/usr/share/gnome-shell/libshell-51.so` → `ui/appDisplay.js`)

* `PageManager.getAppPosition(id)` → `[page, position]`; `BaseAppView` sorts by `(page, position)`.
  Items with **no entry** sort after positioned ones, **alphabetically** — so `apply()` must list
  every app/folder explicitly or leftovers hide at the end.
* `_loadApps()` builds the grid as: visible folders first-class (`FolderIcon`), then installed apps
  **minus dock favorites** (`!this._appFavorites.isFavorite(id)`). On GNOME ≥ 49 favorites are not in
  the grid at all; `FolderView._loadApps` also skips favorites. Hence
  `grid_apps() = showable − favorite-apps` is exactly what the menu shows.
* `_savePages()` writes `app-picker-layout` back from the live grid; it is triggered by
  `apps-changed` (emitted whenever a folder's settings change). **Therefore: write folders first,
  sleep ~1.5 s, then write the layout** — otherwise the shell overwrites your layout.
* Folder dialog grid is 3×3 → 9 apps per inner page. App grid modes are 8×3 / 6×4 / 4×6 / 3×8
  (picked by aspect ratio) → 24 tiles per page; the UI hard-codes `MAX_PER_PAGE = 24`,
  `MAX_PER_FOLDER = 9`.
* Folder display name: `name` + `translate=false` (so gettext is skipped and the literal, e.g. 中文,
  is used). Empty folders have `visible=false` and are destroyed by the shell.

### GSettings writes are queued (bug fixed in 57deeae)

In a process without a GLib main loop (a short CLI run, `uninstall.sh`), `set_value()/reset()` can
still be sitting in the dconf backend when the process exits and the write is **lost**.
`core._flush(*settings)` calls `Settings.sync()` and pumps `GLib.MainContext.default()`; call it
after the folder writes and after the layout write (already done in `apply()` / `reset_grid()`).

### Validation (`core.validate`)

Errors (save is refused): an app listed twice, an id not in the current grid (uninstalled or dock
favorite), duplicate folder id, folder id not matching `[A-Za-z0-9_-]+`, empty folder name.
Warnings (allowed): empty folder, folder > 9 apps, unassigned apps (they go to the end
alphabetically), page 1 > 24 tiles (a second page appears).

## mapping.json (the only persistent state)

```json
{"tiles": ["org.gnome.Nautilus.desktop", "..."],
 "folders": [["office", "办公文档", ["wps-office-wps.desktop", "..."]], ...]}
```

* Order of `tiles` = page-1 order; order of `folders` = folder tile order; order inside a folder =
  order inside the folder dialog.
* Written by the UI's **Save & apply**; the previous file is copied to `mapping.bak.json`.
* Never committed (`.gitignore`); uninstall deletes it, `--init` can recreate it from `.desktop`
  `Categories` (`core.suggest_mapping(lang)` → buckets office/media/games/dev/net/system/utils/other,
  splits oversized buckets into "X 2", "X 3", merges if > 23 folders).

## HTTP API (`editor.py`)

Threaded `http.server`; nothing binds outside 127.0.0.1; `Cache-Control: no-store` everywhere.

| route | effect |
|---|---|
| `GET /` → `editor.html` | the UI |
| `GET /api/state?lang=zh|en` | `{tiles:[{id,name}], folders:[{id,name,apps:[{id,name}]}], unassigned, total, fav_count, max_page, max_folder, has_mapping}`; if `mapping.json` is missing it returns the **suggested** mapping (nothing written) |
| `GET /api/ping` | `{ok:true}` — used to detect an already-running instance |
| `GET /icon/<app id>` | icon file bytes (`png/svg/xpm`), 404 → the UI shows a letter tile |
| `POST /api/save` | body `{tiles:[id], folders:[{id,name,apps:[id]}]}` → validate → backup → write `mapping.json` → `core.apply()` → `{ok, applied:{ok,pages,order_matches,folders_match}, warnings, message}`; 400 `{ok:false, errors, warnings}` on validation errors |
| `POST /api/suggest` | body `{lang}` → `{tiles, folders}` with names (no write) |

Startup logic (`main()`): for ports 8765..8772, if `/api/ping` answers (proxy bypassed!) just
open the browser and exit 0; else bind the first free port; `xdg-open` → `gio open` → `webbrowser`;
every start/bind failure/crash is appended to `editor.log` next to the code (menu launches are silent,
this is the only symptom source). `--no-open` skips the browser.

### Icons

`icon_file(app_id)`: `AppInfo.get_icon()` → `FileIcon` path, or `ThemedIcon` names matched against an
index built once by walking `/usr/share/icons`, `~/.local/share/icons`, `/usr/share/pixmaps`, `/opt`
+ flatpak exports (filename stem → best path by size/symbolic score); fallback candidates: desktop id
stem. Rules: index is built into a temp dict then published, guarded by `threading.Lock`; **never
cache a `None` result** (a partially built cache caused permanently missing icons once).
The UI replaces a broken `<img>` with the first character of the app name.

## Frontend (`editor.html`)

* State: `model = {tiles:[id], folders:[{id,name,apps:[id]}], unassigned:[id]}`; `render()` rebuilds
  the DOM; drag ends call `syncFromDom()` then `render()`. `nameCache` maps id → display name.
* Drag & drop is pointer-event based (not HTML5 DnD, no long-press): `pointerdown` → move > 7 px →
  `beginDrag()` puts a sized placeholder in the flow and the real node becomes `position:fixed`
  (`.float`); `moveDrag()` positions it and inserts the placeholder into the zone under the cursor
  via `document.elementFromPoint().closest('[data-zone]')`; `indexInZone()` picks the nearest tile
  centre and inserts before/after by `dy`/`dx`; `endDrag()` swaps the placeholder back.
  Zones: `[data-zone="hot"]`, `[data-zone="folder:<fid>"]`, `[data-zone="tray"]`. Drop outside any
  zone restores the original slot.
* i18n: all strings live in the `LANGS = {zh:{...}, en:{...}}` dict. Language resolution
  (`detectLang()`): `?lang=zh*|en*` → else any entry of `navigator.languages` starting with `zh`
  → zh, **anything else → en** (only these two locales are supported on purpose). `title`, headers
  and `<html lang>` are set from `T` at the bottom of the script. Add new strings to **both** dicts.
  `install.sh --init` picks zh folder names when `${LC_ALL:-${LC_MESSAGES:-$LANG}}` starts with `zh`
  (override with `LANG_CODE=zh|en`).
* Footer `✕` on a tile = move to *unassigned*. Folder header: rename (input), `‹ ›` reorder, `✕`
  delete (apps → unassigned). "Auto-categorize" replaces the model in memory (unsaved, Reload reverts).
* After a successful save the code `await load()`s **before** setting the ✓ message
  (`load()` re-renders and calls `updateMsg()`; setting it earlier gets overwritten).
* Fixed bottom bar + sticky header: when taking full-page screenshots grow the viewport to
  `document.documentElement.scrollHeight` instead of using `captureBeyondViewport` (clip moves fixed
  elements to mid-page).

## install.sh / uninstall.sh

* Install dir: `${XDG_DATA_HOME:-~/.local/share}/appgrid-editor` (files copied; `icon.png` copied to
  the dir); launcher: `${XDG_DATA_HOME:-~/.local/share}/applications/appgrid-editor.desktop`.
* **Launcher is written via temp file + `rm` + `mv`** — GNOME Shell caches `.desktop` entries and
  only reloads the app list on create/delete in the applications dir; an in-place overwrite leaves
  the shell executing the old `Exec=` line (this produced "click does nothing" after we moved the
  install path; the shell log shows `can't open file ...: No such file or directory`).
* If `$SRC/mapping.json` exists and the install dir has none, it is carried over; otherwise
  `reorder.py --init` builds a first-pass layout and applies it.
* `uninstall.sh`: `core.reset_grid()` (resets each folder's keys, resets `folder-children` and
  `app-picker-layout`; `favorite-apps` never touched), removes launcher + install dir.

## Testing (how to verify without clicking)

1. `python3 editor.py --no-open` then hit the API:
   `GET /api/state`, `GET /api/ping`, `GET /icon/<id>` for every id in the state (expect ~all 200).
2. **Drag logic** is verified headlessly with CDP against Edge/Chromium:
   `/opt/microsoft/msedge/msedge --headless=new --no-sandbox --remote-debugging-port=NNNN
   --user-data-dir=/tmp/x about:blank`, then from Python connect to
   `http://127.0.0.1:NNNN/json/list` → `webSocketDebuggerUrl` (needs a WebSocket client, e.g. the
   `websockets` package in Hermes' venv python) and send `Input.dispatchMouseEvent`
   (`mousePressed`, several `mouseMoved` with `button/buttons`, `mouseReleased`) plus
   `Runtime.evaluate` to read `[...document.querySelectorAll('#hot .app')].map(e=>e.dataset.id)`.
   Checklist used before releases: reorder inside page 1 ✓, folder → page 1 ✓, page 1 → folder ✓,
   ✕ to tray ✓, new/rename/delete folder ✓, save → `mapping.json` changed and
   `app-picker-layout`/`folder-children` readback identical ✓, ✓ message shown ✓.
3. GSettings readback: `gsettings get org.gnome.shell app-picker-layout`,
   `gsettings get org.gnome.desktop.app-folders folder-children`,
   `dconf dump /org/gnome/desktop/app-folders/`. **`dconf read` right after a write from a script
   may be stale** — see the queued-writes note above.
4. After changing anything under `install.sh` / the launcher: reinstall, then
   `gio launch ~/.local/share/applications/appgrid-editor.desktop` and check
   `~/.local/share/appgrid-editor/editor.log` shows `started pid=... url=...`.
5. There is no automated test suite in the repo; keep changes conservative and re-run the checklist.

## Conventions

* Keep `core.py` free of HTTP/UI code and `editor.html` free of build steps/bundlers (it must work
  from `file`-less plain HTTP, no CDN, no fonts/images from the network).
* User-visible text: zh + en parity in `LANGS`; simple wording in READMEs (the README is written for
  a five-year-old on purpose — do not re-add internals there, put them here).
* Errors from `/api/save` are `{ok:false, errors:[...]}`; UI shows them in the footer message.
* Don't add dependencies (no Flask, no npm). Standard library + `gi` only.
* If you change the UI layout, regenerate `docs/screenshots/{editor-light-zh,editor-dark-en,dragging-zh}.png`
  (1400 css px wide, deviceScaleFactor 2, light zh full page, dark en full page, and a mid-drag shot).

## Known limitations / ideas

* Single page only: `apply()` writes exactly one page dict; > 24 top-level tiles spill to a second
  page created by gnome-shell in alphabetical order of the leftovers.
* `MAX_PER_PAGE = 24` assumes a 16:9-ish screen; very narrow windows let GNOME pick 3×8 or 4×6
  (still 24) but exotic setups could differ.
* GNOME 45–48 showed dock favorites in the grid; this tool mirrors `should_show() − favorites` which
  matches 49+ (the tested line). Supporting both means reading the shell version.
* No drag auto-scroll / touch support; no undo beyond `mapping.bak.json` and `--reset`.
* `suggest_mapping()` is a naive category bucket; some buckets split awkwardly ("Office 2", 2 apps).
