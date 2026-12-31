#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""App Grid Editor — tiny local web UI to drag-and-drop your GNOME app grid.

    /usr/bin/python3 editor.py          # starts a local server and opens the browser
    /usr/bin/python3 editor.py --no-open

Everything stays on 127.0.0.1. "Save & apply" writes mapping.json next to this file and
writes the result straight into GSettings (org.gnome.shell app-picker-layout +
org.gnome.desktop.app-folders), so the change is visible the next time you open the menu.
"""
import json, os, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
import gi
gi.require_version('Gio', '2.0')
from gi.repository import Gio

HOST, PORT = '127.0.0.1', 8765
HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(HERE, 'editor.html')
BAK = os.path.join(HERE, 'mapping.bak.json')

# ---------- icon lookup: find an icon file for an app id and serve it as-is ----------
_icon_index = None
_icon_cache = {}
_appinfo = None
_init_lock = threading.Lock()


def _score(path):
    s = 0
    for i, part in enumerate(('128x128', '64x64', '48x48', '256x256', 'scalable', '512x512', '32x32', '24x24', '16x16')):
        if '/' + part + '/' in path:
            s += 100 - i * 8
            break
    if path.endswith('.png'):
        s += 20
    if 'symbolic' in os.path.basename(path):
        s -= 50
    return s


def icon_index():
    global _icon_index
    if _icon_index is not None:
        return _icon_index
    with _init_lock:
        if _icon_index is not None:
            return _icon_index
        idx = {}
        roots = ['/usr/share/icons', '/usr/local/share/icons', os.path.expanduser('~/.local/share/icons'),
                 '/usr/share/pixmaps', '/opt', '/var/lib/flatpak/exports/share/icons',
                 os.path.expanduser('~/.local/share/flatpak/exports/share/icons')]
        skip = {'node_modules', '.git', 'locale', 'locales', 'translations', 'i18n', 'doc', 'docs'}
        for root in roots:
            if not os.path.isdir(root):
                continue
            for dp, dns, fns in os.walk(root):
                dns[:] = [d for d in dns if d not in skip]
                for fn in fns:
                    if fn.lower().endswith(('.png', '.svg', '.xpm')):
                        stem = fn.rsplit('.', 1)[0]
                        p = os.path.join(dp, fn)
                        sc = _score(p)
                        cur = idx.get(stem)
                        if cur is None or sc > cur[0]:
                            idx[stem] = (sc, p)
        _icon_index = {k: v[1] for k, v in idx.items()}
    return _icon_index


def appinfo_by_id():
    global _appinfo
    if _appinfo is not None:
        return _appinfo
    with _init_lock:
        if _appinfo is None:
            tmp = {}
            for a in Gio.AppInfo.get_all():
                try:
                    tmp[a.get_id()] = a
                except Exception:
                    pass
            _appinfo = tmp      # only publish the dict once it is complete (requests are threaded)
    return _appinfo


def icon_file(aid):
    cached = _icon_cache.get(aid)
    if cached:
        return cached
    path = None
    info = appinfo_by_id().get(aid)
    if info is not None:
        ic = info.get_icon()
        if isinstance(ic, Gio.FileIcon):
            path = ic.get_file().get_path()
        elif isinstance(ic, Gio.ThemedIcon):
            idx = icon_index()
            cands = list(ic.get_names())
            stem = aid[:-len('.desktop')] if aid.endswith('.desktop') else aid
            cands += [stem, stem.lower()]
            for n in cands:
                if n in idx:
                    path = idx[n]
                    break
    if path and not os.path.isfile(path):
        path = None
    if path:
        _icon_cache[aid] = path      # never cache a miss: the index may still be warming up
    return path


def build_state(lang='en'):
    grid = core.grid_apps()
    try:
        m = json.load(open(core.MAPPING, encoding='utf-8'))
    except Exception:
        m = None
    if m is None:
        # first run: suggest a category layout from the .desktop Categories, do not write it yet
        m = core.suggest_mapping(lang, grid)
    tiles = [{'id': a, 'name': grid.get(a, a)} for a in m.get('tiles', []) if a in grid]
    folders = []
    for f in m.get('folders', []):
        folders.append({'id': f[0], 'name': f[1],
                        'apps': [{'id': a, 'name': grid.get(a, a)} for a in f[2] if a in grid]})
    used = {t['id'] for t in tiles} | {a['id'] for f in folders for a in f['apps']}
    unassigned = sorted(({'id': k, 'name': v} for k, v in grid.items() if k not in used),
                        key=lambda x: x['name'].lower())
    favs = len(Gio.Settings.new('org.gnome.shell').get_strv('favorite-apps'))
    return {'tiles': tiles, 'folders': folders, 'unassigned': unassigned,
            'total': len(grid), 'fav_count': favs,
            'max_page': core.MAX_PER_PAGE, 'max_folder': core.MAX_PER_FOLDER,
            'has_mapping': os.path.exists(core.MAPPING)}


def do_save(body):
    grid = core.grid_apps()
    tiles = [a for a in body.get('tiles', []) if isinstance(a, str)]
    folders = [[str(f.get('id', '')), str(f.get('name', '')), [a for a in f.get('apps', []) if isinstance(a, str)]]
               for f in body.get('folders', [])]
    mapping = {'tiles': tiles, 'folders': folders}
    errors, warns, _ = core.validate(mapping, grid)
    if errors:
        return 400, {'ok': False, 'errors': errors, 'warnings': warns}
    if os.path.exists(core.MAPPING):
        try:
            json.dump(json.load(open(core.MAPPING, encoding='utf-8')),
                      open(BAK, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        except Exception:
            pass
    with open(core.MAPPING, 'w', encoding='utf-8') as fh:
        json.dump(mapping, fh, ensure_ascii=False, indent=1)
    res = core.apply(mapping)
    msg = 'Saved mapping.json and applied it to the GNOME menu' if res['ok'] else \
          'Saved, but the read-back did not match: ' + json.dumps(res)
    return 200, {'ok': True, 'applied': res, 'warnings': warns, 'message': msg}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, data, ctype='application/json; charset=utf-8'):
        raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(raw)

    def _query(self):
        q = {}
        if '?' in self.path:
            for kv in self.path.split('?', 1)[1].split('&'):
                if '=' in kv:
                    k, v = kv.split('=', 1)
                    q[unquote(k)] = unquote(v)
        return q

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path in ('/', '/index.html'):
            self._send(200, open(HTML, 'rb').read(), 'text/html; charset=utf-8')
        elif path == '/api/state':
            lang = self._query().get('lang', 'en')
            self._send(200, build_state('zh' if lang.startswith('zh') else 'en'))
        elif path == '/api/ping':
            self._send(200, {'ok': True})
        elif path.startswith('/icon/'):
            aid = unquote(path[len('/icon/'):])
            p = icon_file(aid)
            if not p:
                return self._send(404, {'error': 'no icon'})
            ext = p.rsplit('.', 1)[-1].lower()
            ctype = {'png': 'image/png', 'svg': 'image/svg+xml',
                     'xpm': 'image/x-xpm', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg'}.get(ext, 'application/octet-stream')
            self._send(200, open(p, 'rb').read(), ctype)
        else:
            self._send(404, {'error': 'not found'})

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        try:
            body = json.loads(self.rfile.read(n).decode('utf-8') or '{}')
        except Exception as e:
            return self._send(400, {'ok': False, 'errors': [f'request is not valid JSON: {e}']})
        path = self.path.split('?', 1)[0]
        if path == '/api/save':
            try:
                code, res = do_save(body)
            except Exception as e:
                code, res = 500, {'ok': False, 'errors': [f'save failed: {e!r}']}
            self._send(code, res)
        elif path == '/api/suggest':
            lang = body.get('lang', 'en')
            m = core.suggest_mapping('zh' if str(lang).startswith('zh') else 'en')
            grid = core.grid_apps()
            self._send(200, {
                'tiles': [{'id': a, 'name': grid.get(a, a)} for a in m['tiles'] if a in grid],
                'folders': [{'id': f[0], 'name': f[1],
                             'apps': [{'id': a, 'name': grid.get(a, a)} for a in f[2] if a in grid]}
                            for f in m['folders']],
            })
        else:
            self._send(404, {'error': 'not found'})


def main():
    srv = None
    for attempt in range(2):
        try:
            ThreadingHTTPServer.allow_reuse_address = True
            srv = ThreadingHTTPServer((HOST, PORT), Handler)
            break
        except OSError:
            if attempt == 0:
                # already running: just open the page
                webbrowser.open(f'http://{HOST}:{PORT}/')
                return 0
            print('port is busy, giving up', file=sys.stderr)
            return 1
    url = f'http://{HOST}:{PORT}/'
    print(f'App Grid Editor running at {url}  (Ctrl+C to quit)')
    if '--no-open' not in sys.argv:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
