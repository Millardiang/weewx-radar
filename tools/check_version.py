#!/usr/bin/env python3
"""Checks that every file carrying the version agrees, and that install.py
lists every web file (weectl uninstall removes only listed files).

    python3 tools/check_version.py          exits 1 on a mismatch
"""
import os, re, sys
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, ROOT)


def main():
    import ast
    src = open(os.path.join(ROOT, 'install.py'), encoding='utf-8').read()
    want = re.search(r'^VERSION = "([^"]+)"', src, re.M).group(1)
    shown = want.replace('-beta', 'β')
    bad = []
    checks = {
        'bin/user/weewx_radar.py': [r'^VERSION = "([^"]+)"', r'weewx_radar\.py version (\S+)'],
        'install.py': [r'install\.py version (\S+)'],
        'skins/Radar/web/index.html': [r'index\.html version (\S+)'],
        'skins/Radar/web/widget.html': [r'widget\.html version (\S+)'],
        'skins/Radar/web/embed.js': [r'embed\.js version (\S+)'],
        'skins/Radar/web/js/weewx-radar.js': [r'weewx-radar\.js version (\S+)', r"var VERSION = '([^']+)'"],
    }
    for rel, pats in checks.items():
        text = open(os.path.join(ROOT, rel), encoding='utf-8').read()
        for p in pats:
            m = re.search(p, text, re.M)
            if not m or m.group(1) != want:
                bad.append('%s: %s (want %s)' % (rel, m.group(1) if m else 'no version', want))
    log = open(os.path.join(ROOT, 'CHANGELOG.md'), encoding='utf-8').read()
    if want not in log and shown not in log:
        bad.append('CHANGELOG.md has no entry for %s' % want)
    readme = open(os.path.join(ROOT, 'README.md'), encoding='utf-8').read()
    if want not in readme and shown not in readme:
        bad.append('README.md does not name %s' % want)
    # the installer's file list against the tree
    tree = ast.parse(src)
    web = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'WEB_FILES':
            web = ast.literal_eval(node.value)
    have = sorted(os.path.relpath(os.path.join(d, n), os.path.join(ROOT, 'skins/Radar/web')).replace(os.sep, '/')
                  for d, _, fs in os.walk(os.path.join(ROOT, 'skins/Radar/web')) for n in fs)
    if sorted(web or []) != have:
        bad.append('install.py WEB_FILES differs from skins/Radar/web: missing %s, extra %s'
                   % (sorted(set(have) - set(web or [])), sorted(set(web or []) - set(have))))
    for b in bad:
        print('MISMATCH', b)
    print('version %s (%s): %s' % (want, shown, 'all agree' if not bad else '%d problem(s)' % len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
