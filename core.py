#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Shared core: read GNOME's app grid, validate a mapping, write it to GSettings.

mapping.json format:
  {"tiles": ["app.desktop", ...],                                  # icons shown on page 1, in order
   "folders": [["id", "Folder name", ["app.desktop", ...]], ...]}  # folders in order (each <= 9 apps)

How GNOME 45-51 stores the app grid (and why this tool has to touch two places):
  * org.gnome.shell  app-picker-layout (aa{sv})  -> list of pages; page = {id: {'position': i}}
    A folder tile is keyed by its folder id (no .desktop suffix).
  * org.gnome.desktop.app-folders  folder-children (as) + relocatable
    /org/gnome/desktop/app-folders/folders/<id>/  (name, translate, apps, categories, excluded-apps)
  * Apps pinned to the dock (org.gnome.shell favorite-apps) are NOT shown in the app grid,
    and folders exclude them too (gnome-shell _loadApps: !appFavorites.isFavorite(id)).
  * Changing a folder's `apps` makes gnome-shell re-save app-picker-layout from the current
    grid state, so folders MUST be written before the layout, with a short settle delay.
  * Apps missing from app-picker-layout are appended by gnome-shell in alphabetical order.
"""
import gi, json, os, time
gi.require_version('Gio', '2.0')
from gi.repository import Gio, GLib

DIR = os.path.dirname(os.path.abspath(__file__))
MAPPING = os.path.join(DIR, 'mapping.json')
BASE = '/org/gnome/desktop/app-folders/folders/'
MAX_PER_PAGE = 24     # app grid page = 6 cols x 4 rows (what 2560x1440 picks)
MAX_PER_FOLDER = 9    # folder dialog = 3 x 3

FOLDER_NAMES = {
    'zh': {'office': '办公文档', 'media': '影音图形', 'games': '游戏', 'dev': '开发工具',
           'net': '网络远程', 'system': '系统', 'utils': '工具', 'other': '其他'},
    'en': {'office': 'Office', 'media': 'Media & Graphics', 'games': 'Games', 'dev': 'Development',
           'net': 'Internet', 'system': 'System', 'utils': 'Utilities', 'other': 'Other'},
}
# first matching bucket wins; generic toolkit tags are ignored
_BUCKETS = [
    ('games', {'Game'}),
    ('office', {'Office', 'Spreadsheet', 'WordProcessor', 'Presentation', 'Calendar', 'Scanning'}),
    ('dev', {'Development', 'IDE', 'Building', 'TextEditor', 'Debugger'}),
    ('media', {'AudioVideo', 'Audio', 'Video', 'Music', 'Player', 'Graphics', 'Photography', 'TV'}),
    ('net', {'Network', 'WebBrowser', 'Email', 'InstantMessaging', 'Chat', 'RemoteAccess', 'FileTransfer'}),
    ('system', {'System', 'Settings', 'Monitor', 'Security', 'HardwareSettings', 'PackageManager',
                'Filesystem', 'Archiving', 'DesktopSettings', 'Emulator'}),
    ('utils', {'Utility', 'Calculator', 'FileTools', 'FileManager', 'Core'}),
]


def grid_apps():
    """{id: display name} of the apps that actually appear in the grid (showable - dock favorites)."""
    favs = set(Gio.Settings.new('org.gnome.shell').get_strv('favorite-apps'))
    out = {}
    for a in Gio.AppInfo.get_all():
        if not a.should_show():
            continue
        aid = a.get_id()
        if aid not in favs:
            out[aid] = a.get_name()
    return out


def suggest_mapping(lang='en', grid=None, max_per_page=MAX_PER_PAGE, max_per_folder=MAX_PER_FOLDER):
    """Build a first-pass mapping from the .desktop Categories of every grid app."""
    grid = grid if grid is not None else grid_apps()
    names = FOLDER_NAMES.get(lang, FOLDER_NAMES['en'])
    infos = {}
    for a in Gio.AppInfo.get_all():
        try:
            infos[a.get_id()] = a
        except Exception:
            pass
    buckets = {b: [] for b, _ in _BUCKETS}
    buckets['other'] = []
    for aid in sorted(grid, key=lambda k: grid[k].lower()):
        a = infos.get(aid)
        try:
            cats = {c for c in (a.get_categories() or '').split(';') if c} if a else set()
        except Exception:
            cats = set()
        for b, keys in _BUCKETS:
            if cats & keys:
                buckets[b].append(aid)
                break
        else:
            buckets['other'].append(aid)
    folders = []
    for b, _ in _BUCKETS + [('other', None)]:
        apps = buckets[b]
        # split oversized buckets into "X", "X 2", ... so every folder stays on one inner page
        n = 0
        for i in range(0, len(apps), max_per_folder):
            n += 1
            fid = b if n == 1 else f'{b}{n}'
            name = names[b] if n == 1 else f'{names[b]} {n}'
            folders.append([fid, name, apps[i:i + max_per_folder]])
    # keep the first grid page inside its capacity
    while len(folders) > max_per_page - 1:
        last = folders.pop()
        folders[-1][2] += last[2]
    return {'tiles': [], 'folders': folders}


def ascii_id(s):
    return bool(s) and all((c.isalnum() and ord(c) < 128) or c in '-_' for c in s)


def validate(mapping, grid=None):
    """Return (errors, warnings, info)."""
    grid = grid if grid is not None else grid_apps()
    errors, warns = [], []
    tiles = list(mapping.get('tiles', []))
    folders = [(f[0], f[1], list(f[2])) for f in mapping.get('folders', [])]

    assigned = tiles + [a for _, _, apps in folders for a in apps]
    seen = {}
    for a in assigned:
        seen[a] = seen.get(a, 0) + 1
    for a, n in sorted(seen.items()):
        if n > 1:
            errors.append(f"app listed {n} times: {grid.get(a, a)}")
        if a not in grid:
            errors.append(f"not in the app grid (uninstalled or pinned to dock): {a}")
    fids = [f[0] for f in folders]
    if len(set(fids)) != len(fids):
        errors.append("duplicate folder id")
    for fid, name, apps_ in folders:
        if not ascii_id(fid):
            errors.append(f"folder id must be ASCII letters/digits/-/_: {fid}")
        if not name.strip():
            errors.append(f"folder {fid} has no name")
        if not apps_:
            warns.append(f"folder '{name}' is empty and will not be shown")
        elif len(apps_) > MAX_PER_FOLDER:
            warns.append(f"folder '{name}' has {len(apps_)} apps; more than {MAX_PER_FOLDER} adds an inner page")

    unassigned = sorted(set(grid) - set(assigned))
    if unassigned:
        warns.append(f"{len(unassigned)} app(s) unassigned, they will be appended at the end: " +
                     ", ".join(grid[a] for a in unassigned[:6]) + ("…" if len(unassigned) > 6 else ""))
    tops = len(tiles) + len(folders)
    if tops > MAX_PER_PAGE:
        warns.append(f"page 1 overflows: {tops} tiles > {MAX_PER_PAGE} slots, a second page is created")
    return errors, warns, {'unassigned': unassigned, 'tops': tops}


def normalize(mapping):
    return {'tiles': list(mapping.get('tiles', [])),
            'folders': [[f[0], f[1], list(f[2])] for f in mapping.get('folders', [])]}


def _flush(*objects):
    """GSettings writes are queued in the dconf backend; without a running GLib main loop they
    must be synced explicitly or a short-lived script exits before the write reaches dconf."""
    for o in objects:
        try:
            o.sync()
        except Exception:
            pass
    ctx = GLib.MainContext.default()
    for _ in range(20):
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def apply(mapping, settle=1.5, verify=True):
    """Write the mapping to dconf. Folders first, layout last (see module docstring)."""
    mapping = normalize(mapping)
    shell = Gio.Settings.new('org.gnome.shell')
    af = Gio.Settings.new('org.gnome.desktop.app-folders')
    folder_settings = []
    for fid, name, apps_ in mapping['folders']:
        s = Gio.Settings.new_with_path('org.gnome.desktop.app-folders.folder', BASE + fid + '/')
        folder_settings.append(s)
        s.set_string('name', name)
        s.set_boolean('translate', False)
        s.set_strv('categories', [])
        s.set_strv('excluded-apps', [])
        s.set_strv('apps', apps_)
    af.set_strv('folder-children', [f[0] for f in mapping['folders']])
    _flush(af, *folder_settings)
    time.sleep(settle)   # let gnome-shell process apps-changed and re-save its layout
    order = mapping['tiles'] + [f[0] for f in mapping['folders']]
    page = {k: GLib.Variant('a{sv}', {'position': GLib.Variant('i', i)})
            for i, k in enumerate(order)}
    shell.set_value('app-picker-layout', GLib.Variant('aa{sv}', [page]))
    _flush(shell)
    if not verify:
        return {'ok': True}
    time.sleep(1.0)
    pages = shell.get_value('app-picker-layout').unpack()
    got = [k for k, _ in sorted(pages[0].items(), key=lambda kv: kv[1]['position'])] if pages else []
    ok = (len(pages) == 1 and got == order and
          af.get_strv('folder-children') == [f[0] for f in mapping['folders']])
    return {'ok': ok, 'pages': len(pages), 'order_matches': got == order,
            'folders_match': af.get_strv('folder-children') == [f[0] for f in mapping['folders']]}


def reset_grid():
    """Remove this tool's footprint: folders + custom layout (stock GNOME behaviour returns)."""
    shell = Gio.Settings.new('org.gnome.shell')
    af = Gio.Settings.new('org.gnome.desktop.app-folders')
    stale = []
    for fid in af.get_strv('folder-children'):
        s = Gio.Settings.new_with_path('org.gnome.desktop.app-folders.folder', BASE + fid + '/')
        for k in s.props.settings_schema.list_keys():
            s.reset(k)
        stale.append(s)
    _flush(*stale)
    af.reset('folder-children')
    _flush(af)
    time.sleep(0.5)
    shell.reset('app-picker-layout')
    _flush(shell)
