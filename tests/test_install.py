"""The installer: questions (Enter keeps the current value; a stored key is
never shown), DivumWX's settings taken over, the Seasons and Belchertown
hooks, and the robust copy of the web files.

Needs WeeWX importable (configobj, weecfg):  python3 tests/test_install.py"""
import os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'bin'))
try:
    import configobj
    import install as I
except ImportError as e:
    print('skipped: needs WeeWX installed (%s)' % e)
    sys.exit(0)
from user import weewx_radar as R

fails = 0
def check(c, m):
    global fails; print(('ok    ' if c else 'FAIL  ') + m); fails += 0 if c else 1

class Printer:
    def __init__(self): self.lines = []
    def out(self, msg, level=0): self.lines.append(msg)

def answers(*replies):
    """ask() giving the replies in turn ('' = Enter: the default), recording the questions."""
    asked, it = [], iter(replies)
    def ask(question, default, options=None, hidden=False):
        asked.append((question, default, options, hidden))
        r = next(it, '')
        return r if r != '' else default
    return ask, asked

def conf(extra=''):
    return configobj.ConfigObj(('WEEWX_ROOT = /srv/weewx\n[StdReport]\n    HTML_ROOT = public_html\n' + extra).splitlines(),
                               encoding='utf-8')

SEASONS = '    [[SeasonsReport]]\n        skin = Seasons\n        enable = true\n'
BELCH = '    [[Belchertown]]\n        skin = Belchertown\n        HTML_ROOT = public_html/belchertown\n'

# ---- fresh install, Enter to everything
cfg = conf(SEASONS); ask, asked = answers()
done = I.configure_radar(cfg, Printer(), ask, True)
r = cfg['Radar']
check(r['enable'] == 'true' and r['server'] == 'https://api.librewxr.net' and r['colour_scheme'] == '2'
      and r['carto_key'] == '' and r['page'] == 'true' and r['widget'] == 'true', 'fresh, Enter: the defaults')
check([q[0].split(' (')[0].split(',')[0] for q in asked] ==
      ['LibreWXR server', 'Radar colour scheme', 'CARTO basemaps key', 'Install the standalone radar page',
       'Install the generic widget', 'Show the radar in the Seasons report [[SeasonsReport]]?'],
      'asked: server, scheme, key, page, widget, Seasons (no Belchertown report: not asked)')
check('leave blank' in asked[2][0] and asked[2][3], 'key question for a station without one, hidden')
check(done == {'page': True, 'widget': True, 'seasons': ['SeasonsReport'], 'belchertown': []}
      and cfg['StdReport']['SeasonsReport']['Extras']['weewx_radar_widget'] == 'radar/widget.html?theme=light',
      'Seasons hooked by default on a fresh install, with a relative URL')
check(all(k in r for k, _ in I.DEFAULTS), 'every [Radar] key written')

# ---- answers: own server, scheme, key, no page, no widget, no Seasons
cfg = conf(SEASONS); ask, asked = answers('http://localhost:8080/', '14', ' cb1_abc ', 'n', 'n', 'n')
done = I.configure_radar(cfg, Printer(), ask, True)
r = cfg['Radar']
check(r['server'] == 'http://localhost:8080' and r['colour_scheme'] == '14' and r['carto_key'] == 'cb1_abc'
      and r['page'] == 'false' and r['widget'] == 'false', 'answers stored (server trailing / dropped, key trimmed)')
check(done['seasons'] == [] and 'Extras' not in cfg['StdReport']['SeasonsReport'], 'Seasons declined: untouched')

# ---- re-run: Enter keeps everything, and the key is never shown
ask, asked = answers()
I.configure_radar(cfg, Printer(), ask, True)
check(cfg['Radar']['carto_key'] == 'cb1_abc' and 'already configured' in asked[2][0]
      and all('cb1_abc' not in str(q[0]) and q[1] != 'cb1_abc' for q in asked), 'key kept, never shown')
check(asked[0][1] == 'http://localhost:8080' and asked[1][1] == '14' and asked[3][1] == 'n' and asked[4][1] == 'n'
      and asked[5][1] == 'n', 'current values offered (Seasons: no, as chosen before)')

# ---- 'none' removes the key; a bad server is refused
ask, _ = answers('ftp://x', '', 'none')
pr = Printer(); I.configure_radar(cfg, pr, ask, True)
check(cfg['Radar']['carto_key'] == '' and cfg['Radar']['server'] == 'http://localhost:8080'
      and any('not a web address' in l for l in pr.lines), "'none' removes the key; a non-web server is refused")

# ---- turning Seasons off again removes its key
cfg = conf(SEASONS); I.configure_radar(cfg, Printer(), answers()[0], True)
ask, _ = answers('', '', '', '', '', 'n')
I.configure_radar(cfg, Printer(), ask, True)
check('Extras' not in cfg['StdReport']['SeasonsReport'], 'Seasons switched off: weewx_radar_widget removed')

# ---- DivumWX's settings taken over on a first install
cfg = conf('[DivumWXRadar]\n    enable = true\n    carto_key = cb1_secret\n    colour_scheme = 6\n')
pr = Printer(); I.configure_radar(cfg, pr, answers()[0], True)
check(cfg['Radar']['carto_key'] == 'cb1_secret' and cfg['Radar']['colour_scheme'] == '6'
      and cfg['DivumWXRadar']['enable'] == 'true' and any('DivumWX' in l for l in pr.lines),
      "DivumWX's key and colours taken over, DivumWX's own section left alone")

# ---- Belchertown: own radar_html kept unless the owner says yes; ours recognised
cfg = conf(BELCH); ask, asked = answers()
done = I.configure_radar(cfg, Printer(), ask, True, skin_dir=lambda s: HERE)
html = cfg['StdReport']['Belchertown']['Extras']['radar_html']
check(done['belchertown'] == ['Belchertown'] and I.is_ours(html) and 'src="../radar/widget.html"' in html
      and 'height:360px' in html and ',' not in html, 'Belchertown: widget iframe, path from its own HTML_ROOT, no commas')
cfg = conf(BELCH + '        [[[Extras]]]\n            radar_html = <iframe src="mine"></iframe>\n            radar_height = 500\n')
ask, asked = answers()
I.configure_radar(cfg, Printer(), ask, True, skin_dir=lambda s: HERE)
check(asked[-1][1] == 'n' and 'replaces your own' in asked[-1][0]
      and cfg['StdReport']['Belchertown']['Extras']['radar_html'] == '<iframe src="mine"></iframe>',
      "an owner's own radar_html: default no, kept")
ask, _ = answers('', '', '', '', '', 'y')
I.configure_radar(cfg, Printer(), ask, True, skin_dir=lambda s: HERE)
ex = cfg['StdReport']['Belchertown']['Extras']
check(I.is_ours(ex['radar_html']) and 'height:500px' in ex['radar_html']
      and cfg['Radar']['belchertown_radar_html'] == '<iframe src="mine"></iframe>', 'yes: replaced, the old one kept in [Radar]')
ask, _ = answers('', '', '', '', '', 'n')
I.configure_radar(cfg, Printer(), ask, True, skin_dir=lambda s: HERE)
check(ex['radar_html'] == '<iframe src="mine"></iframe>' and 'belchertown_radar_html' not in cfg['Radar'],
      'no again: the old radar_html put back')
cfg = conf(BELCH); ask, asked = answers()
I.configure_radar(cfg, Printer(), ask, True, skin_dir=lambda s: '/nonexistent')
check(not any('Belchertown' in q[0] for q in asked), 'Belchertown report but no skin folder: not asked')
# the value survives weewx.conf being written and read back
tmp = tempfile.mkdtemp(); p = os.path.join(tmp, 'weewx.conf')
cfg = conf(BELCH); I.configure_radar(cfg, Printer(), answers()[0], True, skin_dir=lambda s: HERE)
cfg.filename = p; cfg.write()
back = configobj.ConfigObj(p, encoding='utf-8')
check(back['StdReport']['Belchertown']['Extras']['radar_html'] == cfg['StdReport']['Belchertown']['Extras']['radar_html']
      and isinstance(back['StdReport']['Belchertown']['Extras']['radar_html'], str), 'radar_html reads back as one string')

# ---- no Pillow: warned
pr = Printer(); I.configure_radar(conf(), pr, answers()[0], False)
check(any('Pillow' in l for l in pr.lines), 'no Pillow: warned')

# ---- Seasons radar.inc: wrapped once, unwrapped exactly
orig = open(os.path.join(os.path.dirname(I.__file__), 'tests', 'data', 'seasons_radar.inc')).read() \
    if os.path.exists(os.path.join(HERE, 'data', 'seasons_radar.inc')) else None
if orig is None:
    import weewx_data
    orig = open(os.path.join(os.path.dirname(weewx_data.__file__), 'skins', 'Seasons', 'radar.inc')).read()
hooked = I.seasons_hook(orig)
check(hooked.startswith('## radar module') and I.SEASONS_BEGIN in hooked and hooked.count('#if') == orig.count('#if') + 1
      and hooked.count('#end if') == orig.count('#end if') + 1, 'radar.inc wrapped after its header, #if/#end if balanced')
check(I.seasons_hook(hooked) == hooked, 'wrapping twice changes nothing')
check(I.seasons_unhook(hooked) == orig, 'unwrapping gives the original back')
inc = os.path.join(tmp, 'radar.inc'); open(inc, 'w').write(orig)
pr = Printer()
check(I.apply_seasons_hook(inc, pr) and open(inc).read() == hooked and open(inc + '.before-weewx-radar').read() == orig,
      'apply_seasons_hook writes it and keeps the original')
check(I.apply_seasons_hook(os.path.join(tmp, 'none.inc'), pr) is False and any('cannot read' in l for l in pr.lines),
      'missing radar.inc: a warning, no crash')

# ---- the robust copy (the service's copy_tree, used by the installer)
src, dst = os.path.join(tmp, 'src'), os.path.join(tmp, 'dst')
for rel in I.WEB_FILES:
    p = os.path.join(src, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(rel)
old = 1_000_000_000
for d, _, fs in os.walk(src):
    for n in fs: os.utime(os.path.join(d, n), (old, old))
pr = Printer()
check(I.copy_web(R, src, dst, set(), pr) and os.path.isfile(os.path.join(dst, 'js/leaflet-1.9.4/images/marker-icon.png'))
      and open(os.path.join(dst, 'VERSION')).read().strip() == R.VERSION, 'all copied, VERSION stamped')
check(os.path.getmtime(os.path.join(dst, 'js/borders.json')) > old + 1e8, 'copies carry the install time (FTP sends them)')
shutil.rmtree(dst)
real_makedirs, real_copy = os.makedirs, shutil.copy
def makedirs(path, exist_ok=False):
    if path.endswith('leaflet-1.9.4'): raise PermissionError(13, 'Permission denied', path)
    return real_makedirs(path, exist_ok=exist_ok)
def copy(a, b):
    if b.endswith('embed.js'): raise PermissionError(13, 'Permission denied', b)
    return real_copy(a, b)
R.os.makedirs, R.shutil.copy = makedirs, copy
pr = Printer()
ok = I.copy_web(R, src, dst, {'index.html'}, pr)
R.os.makedirs, R.shutil.copy = real_makedirs, real_copy
text = '\n'.join(pr.lines)
check(not ok and os.path.isfile(os.path.join(dst, 'js/borders.json')) and os.path.isfile(os.path.join(dst, 'widget.html'))
      and not os.path.exists(os.path.join(dst, 'index.html')), 'failures skipped, the rest copied, the page left out')
check('js/leaflet-1.9.4/' in text and 'embed.js' in text and 'sudo' in text and 'sync_web' in text
      and not os.path.exists(os.path.join(dst, 'VERSION')), 'failures listed with the fix; no VERSION (weewxd will retry)')

# ---- the file list matches the tree
tree = sorted(os.path.relpath(os.path.join(d, n), os.path.join(ROOT, 'skins/Radar/web')).replace(os.sep, '/')
              for d, _, fs in os.walk(os.path.join(ROOT, 'skins/Radar/web')) for n in fs)
listed = sorted(f for _, fs in I.FILES for f in fs if f.startswith('skins/Radar/web/'))
check(sorted('skins/Radar/web/' + t for t in tree) == listed, 'install.py lists every web file (%d)' % len(listed))
check(I.VERSION == R.VERSION, 'installer and service versions agree')

shutil.rmtree(tmp)
print('%d failure(s)' % fails)
sys.exit(1 if fails else 0)
