#!/usr/bin/env python3
"""Builds the installable extension: dist/weewx-radar-<version>.zip, one
folder holding install.py, bin/, skins/ and the docs -- what
'weectl extension install' needs (tests, tools and harness left out).

    python3 tools/build_release.py
"""
import os, re, sys, zipfile
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PARTS = ['install.py', 'README.md', 'CHANGELOG.md', 'LICENSE', 'bin', 'skins']


def main():
    version = re.search(r'^VERSION = "([^"]+)"', open(os.path.join(ROOT, 'install.py')).read(), re.M).group(1)
    name = 'weewx-radar-%s' % version
    os.makedirs(os.path.join(ROOT, 'dist'), exist_ok=True)
    out = os.path.join(ROOT, 'dist', name + '.zip')
    n = 0
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for part in PARTS:
            p = os.path.join(ROOT, part)
            files = [p] if os.path.isfile(p) else sorted(os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs)
            for f in files:
                if '__pycache__' in f or f.endswith('.pyc'):
                    continue
                z.write(f, os.path.join(name, os.path.relpath(f, ROOT)))
                n += 1
    print(out, n, 'files', os.path.getsize(out), 'bytes')
    return out


if __name__ == '__main__':
    main()
