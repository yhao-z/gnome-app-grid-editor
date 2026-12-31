#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Command line front-end. Daily use: run editor.py (the drag & drop UI) instead.

    reorder.py                  apply mapping.json to the GNOME app grid
    reorder.py --check          validate mapping.json, write nothing
    reorder.py --init [--lang zh|en] [--force]
                                build a first-pass mapping from .desktop Categories and apply it
    reorder.py --reset          remove folders + custom order (back to stock GNOME behaviour)

Use /usr/bin/python3 (it is the interpreter that has PyGObject / gi).
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core


def write_mapping(m):
    m = core.normalize(m)
    errors, _, _ = core.validate(m)
    if errors:
        raise SystemExit('invalid mapping:\n  ' + '\n  '.join(errors))
    with open(core.MAPPING, 'w', encoding='utf-8') as fh:
        json.dump(m, fh, ensure_ascii=False, indent=1)
    return m


def main(argv):
    args = argv[1:]
    lang = 'zh' if any(a == '--lang=zh' or a == 'zh' for a in args) else 'en'
    if '--reset' in args:
        core.reset_grid()
        print('reset: folders removed, app-picker-layout reset to GNOME defaults')
        return 0
    if '--init' in args:
        if os.path.exists(core.MAPPING) and '--force' not in args:
            print('mapping.json already exists; use --force to overwrite, or edit it in editor.py')
            return 1
        m = write_mapping(core.suggest_mapping(lang))
        res = core.apply(m)
        print(f"init: {len(m['folders'])} folders, {sum(len(f[2]) for f in m['folders'])} apps -> {res}")
        return 0 if res['ok'] else 1

    try:
        m = json.load(open(core.MAPPING, encoding='utf-8'))
    except FileNotFoundError:
        print('no mapping.json yet; run with --init to create one')
        return 1
    m = core.normalize(m)
    errors, warns, info = core.validate(m)
    for w in warns:
        print('note:', w)
    if errors:
        for e in errors:
            print('error:', e)
        return 1
    print(f"page-1 tiles: {info['tops']} (cap {core.MAX_PER_PAGE})")
    if '--check' in args:
        return 0
    res = core.apply(m)
    print('applied:', res)
    return 0 if res['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
