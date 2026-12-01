"""The installer: questions (Enter keeps the current value; a stored key is
never shown), the two skin questions (yes: that skin's widget and page;
both no: the generic widget and page), and the robust copy of the web files.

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

# Questions: server, colour scheme, CARTO key, then Seasons and Belchertown.
# Yes: that skin's widget and radar page. Both no: the generic widget and page.
SKINQ = ['Do you want to install in Seasons (y/n)', 'Do you want to install in Belchertown (y/n)']
def qnames(asked): return [q[0].split(' (0-14)')[0].split(',')[0].split(':')[0] for q in asked]

# ---- fresh install with Seasons, Enter to everything
cfg = conf(SEASONS); ask, asked = answers()
done = I.configure_radar(cfg, Printer(), ask, True, skin_dir=lambda s: HERE)
r = cfg['Radar']
check(qnames(asked) == ['LibreWXR server', 'Radar colour scheme', 'CARTO basemaps key'] + SKINQ,
      'asked: server, scheme, key, then exactly the two skin questions')
check(asked[3][1] == 'y' and asked[4][1] == 'n', 'defaults: Seasons yes (a Seasons report exists), Belchertown no (none)')
check(r['enable'] == 'true' and r['server'] == 'https://api.librewxr.net' and r['colour_scheme'] == '2' and r['carto_key'] == '',
      'fresh, Enter: the defaults')
check('leave blank' in asked[2][0] and asked[2][3], 'key question for a station without one, hidden')
ex = cfg['StdReport']['SeasonsReport']['Extras']
check(done == {'page': False, 'widget': False, 'seasons': ['SeasonsReport'], 'belchertown': []}
      and r['page'] == 'false' and r['widget'] == 'false', 'Seasons yes: no generic page or widget')
check(ex['weewx_radar_widget'] == 'radar/widget.html?theme=light&skin=seasons&font=../font/OpenSans.woff2&page=../radar.html'
      and ex['weewx_radar_base'] == 'radar' and ex['weewx_radar_link'] == 'radar.html'
      and cfg['StdReport']['SeasonsReport']['CheetahGenerator']['ToDate']['weewx_radar']['template'] == 'radar.html.tmpl',
      'Seasons: its widget, opening its own radar page built by the report')
check(all(k in r for k, _ in I.DEFAULTS), 'every [Radar] key written')

# ---- both no: the generic widget and page
cfg = conf(SEASONS + BELCH); ask, asked = answers('http://localhost:8080/', '14', ' cb1_abc ', 'n', 'n')
done = I.configure_radar(cfg, Printer(), ask, True, skin_dir=lambda s: HERE)
r = cfg['Radar']
check(r['server'] == 'http://localhost:8080' and r['colour_scheme'] == '14' and r['carto_key'] == 'cb1_abc',
      'answers stored (server trailing / dropped, key trimmed)')
check(done == {'page': True, 'widget': True, 'seasons': [], 'belchertown': []} and r['page'] == 'true' and r['widget'] == 'true'
      and 'Extras' not in cfg['StdReport']['SeasonsReport'] and 'CheetahGenerator' not in cfg['StdReport']['SeasonsReport']
      and 'radar_html' not in cfg['StdReport']['Belchertown'].get('Extras', {}), 'both no: generic page and widget, the skins untouched')

# ---- re-run: Enter keeps everything, and the key is never shown
ask, asked = answers()
done = I.configure_radar(cfg, Printer(), ask, True, skin_dir=lambda s: HERE)
check(cfg['Radar']['carto_key'] == 'cb1_abc' and 'already configured' in asked[2][0]
      and all('cb1_abc' not in str(q[0]) and q[1] != 'cb1_abc' for q in asked), 'key kept, never shown')
check(asked[0][1] == 'http://localhost:8080' and asked[1][1] == '14' and asked[3][1] == 'n' and asked[4][1] == 'n'
      and done['page'], 'current values offered (both skins: no, as chosen before)')

# ---- 'none' removes the key; a bad server is refused
ask, _ = answers('ftp://x', '', 'none')
pr = Printer(); I.configure_radar(cfg, pr, ask, True, skin_dir=lambda s: HERE)
check(cfg['Radar']['carto_key'] == '' and cfg['Radar']['server'] == 'http://localhost:8080'
      and any('not a web address' in l for l in pr.lines), "'none' removes the key; a non-web server is refused")

# ---- Seasons yes, then no again: its keys and page removed, generic instead
cfg = conf(SEASONS); I.configure_radar(cfg, Printer(), answers()[0], True)
ask, asked = answers('', '', '', 'n')
done = I.configure_radar(cfg, Printer(), ask, True)
check(asked[3][1] == 'y' and 'Extras' not in cfg['StdReport']['SeasonsReport'] and 'CheetahGenerator' not in cfg['StdReport']['SeasonsReport']
      and done['page'] and done['widget'], 'Seasons switched off: its keys and page removed, the generic page and widget instead')

# ---- yes to a skin that isn't there: said so, and the generic ones
cfg = conf(); pr = Printer(); ask, asked = answers('', '', '', 'y', 'y')
done = I.configure_radar(cfg, pr, ask, True, skin_dir=lambda s: '/nonexistent')
check(asked[3][1] == 'n' and asked[4][1] == 'n' and done['page'] and done['widget']
      and any('Seasons skin' in l for l in pr.lines) and any('Belchertown is not installed' in l for l in pr.lines),
      'no Seasons or Belchertown report: default no; yes is answered with a note, and the generic page and widget')

# ---- DivumWX's settings taken over on a first install
cfg = conf('[DivumWXRadar]\n    enable = true\n    carto_key = cb1_secret\n    colour_scheme = 6\n')
pr = Printer(); I.configure_radar(cfg, pr, answers()[0], True)
check(cfg['Radar']['carto_key'] == 'cb1_secret' and cfg['Radar']['colour_scheme'] == '6'
      and cfg['DivumWXRadar']['enable'] == 'true', "an existing [DivumWXRadar]'s key and colours taken over, left alone")

# ---- Belchertown: its widget and page; an own radar_html kept aside and put back
cfg = conf(BELCH); ask, asked = answers()
done = I.configure_radar(cfg, Printer(), ask, True, skin_dir=lambda s: HERE)
bx = cfg['StdReport']['Belchertown']; html = bx['Extras']['radar_html']
check(asked[3][1] == 'n' and asked[4][1] == 'y' and done['belchertown'] == ['Belchertown'] and not done['page'],
      'defaults: Seasons no (none), Belchertown yes')
check(I.is_ours(html) and 'src="../radar/widget.html?skin=belchertown&page=../belchertown/radar/"' in html
      and 'height:360px' in html and ',' not in html, 'Belchertown widget: from its own HTML_ROOT, opening its own page; no commas')
check(bx['Extras']['weewx_radar_base'] == '../radar' and bx['Extras']['weewx_radar_folder'] == 'radar'
      and bx['CheetahGenerator']['ToDate']['weewx_radar']['template'] == 'radar/index.html.tmpl', 'Belchertown: its own radar page')
cfg2 = conf(BELCH.replace('public_html/belchertown', 'public_html'))
I.configure_radar(cfg2, Printer(), answers()[0], True, skin_dir=lambda s: HERE)
check(cfg2['StdReport']['Belchertown']['Extras']['weewx_radar_folder'] == 'radar-map',
      'Belchertown at the site root: its page goes in radar-map/, not the radar web folder')
cfg = conf(BELCH + '        [[[Extras]]]\n            radar_html = <iframe src="mine"></iframe>\n            radar_height = 500\n')
pr = Printer(); I.configure_radar(cfg, pr, answers('', '', '', '', 'y')[0], True, skin_dir=lambda s: HERE)
ex = cfg['StdReport']['Belchertown']['Extras']
check(I.is_ours(ex['radar_html']) and 'height:500px' in ex['radar_html']
      and cfg['Radar']['belchertown_radar_html'] == '<iframe src="mine"></iframe>' and any('kept in [Radar]' in l for l in pr.lines),
      "yes: an owner's own radar_html replaced, kept in [Radar] (and said so)")
done = I.configure_radar(cfg, Printer(), answers('', '', '', '', 'n')[0], True, skin_dir=lambda s: HERE)
check(ex['radar_html'] == '<iframe src="mine"></iframe>' and 'belchertown_radar_html' not in cfg['Radar']
      and 'weewx_radar_base' not in ex and 'CheetahGenerator' not in cfg['StdReport']['Belchertown'] and done['page'],
      'no again: the old radar_html put back, the radar page removed, the generic ones instead')
# the value survives weewx.conf being written and read back
tmp = tempfile.mkdtemp(); p = os.path.join(tmp, 'weewx.conf')
cfg = conf(BELCH); I.configure_radar(cfg, Printer(), answers()[0], True, skin_dir=lambda s: HERE)
cfg.filename = p; cfg.write()
back = configobj.ConfigObj(p, encoding='utf-8')
check(back['StdReport']['Belchertown']['Extras']['radar_html'] == cfg['StdReport']['Belchertown']['Extras']['radar_html']
      and isinstance(back['StdReport']['Belchertown']['Extras']['radar_html'], str), 'radar_html reads back as one string')

# ---- both skins: both get theirs
cfg = conf(SEASONS + BELCH); done = I.configure_radar(cfg, Printer(), answers('', '', '', 'y', 'y')[0], True, skin_dir=lambda s: HERE)
check(done['seasons'] == ['SeasonsReport'] and done['belchertown'] == ['Belchertown'] and not done['page'], 'both yes: both skins')

# ---- no DivumWX look anywhere in the pages the installer writes or the web files
looks = ('Lexend', 'divumwx', 'DivumWX', 'B45309', 'D3A94C', '1D2C4E', 'IBM Plex')
web = os.path.join(ROOT, 'skins', 'Radar', 'web')
texts = [I.SEASONS_TEMPLATE, I.BELCHERTOWN_TEMPLATE, I.SEASONS_BLOCK] + [
    open(os.path.join(d, n), encoding='utf-8').read() for d, _, fs in os.walk(web) for n in fs
    if n.endswith(('.html', '.js', '.css')) and 'leaflet' not in d]
check(not any(l in t for l in looks for t in texts), 'no DivumWX fonts, colours or names in the pages and web files')
check('data-button-class="button"' in I.SEASONS_TEMPLATE and 'titlebar.inc' in I.SEASONS_TEMPLATE and '<iframe' not in I.SEASONS_TEMPLATE
      and 'data-button-on-class="btn btn-primary"' in I.BELCHERTOWN_TEMPLATE and 'header.html.tmpl' in I.BELCHERTOWN_TEMPLATE
      and '<iframe' not in I.BELCHERTOWN_TEMPLATE, "the skins' pages are the skins' own (their buttons, no iframe)")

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
check(hooked.startswith('## radar module') and I.SEASONS_BEGIN in hooked and hooked.count('#if') == orig.count('#if') + 2
      and hooked.count('#end if') == orig.count('#end if') + 2, 'radar.inc wrapped after its header, #if/#end if balanced')
old_block = hooked.replace(I.SEASONS_OWN, '').replace(   # as 1.0.0-beta's first build wrote it
    "    #if 'weewx_radar_link' in $Extras\n    <a href=\"$Extras.weewx_radar_link\">Radar</a>\n    #else\n    Radar\n    #end if\n", '    Radar\n')
check(I.seasons_unhook(old_block) == orig and I.seasons_hook(old_block) == hooked, 'an older block is replaced')
check(I.seasons_hook(hooked) == hooked, 'wrapping twice changes nothing')
check(I.seasons_unhook(hooked) == orig, 'unwrapping gives the original back')
inc = os.path.join(tmp, 'radar.inc'); open(inc, 'w').write(orig)
pr = Printer()
check(I.apply_seasons_hook(inc, pr) and open(inc).read() == hooked and open(inc + '.before-weewx-radar').read() == orig,
      'apply_seasons_hook writes it and keeps the original')
check(I.apply_seasons_hook(os.path.join(tmp, 'none.inc'), pr) is False and any('cannot read' in l for l in pr.lines),
      'missing radar.inc: a warning, no crash')

# ---- the skins' radar pages and Belchertown's menu
pr = Printer()
sk = os.path.join(tmp, 'Belchertown'); os.makedirs(sk)
open(os.path.join(sk, 'menu.inc'), 'w').write('<li class="menu-item"><a href="$relative_url/webcam/">Webcam</a></li>')
I.apply_belchertown(sk, 'radar', pr)
menu = open(os.path.join(sk, 'menu.inc')).read()
check(menu.startswith('<li class="menu-item"><a href="$relative_url/webcam/">Webcam</a></li>\n' + I.MENU_BEGIN)
      and "#if 'weewx_radar_base' in $Extras" in menu and '$relative_url/radar/' in menu
      and open(os.path.join(sk, 'radar', 'index.html.tmpl')).read() == I.BELCHERTOWN_TEMPLATE, 'Belchertown: page template, menu link after the owner\'s own')
I.apply_belchertown(sk, 'radar', pr)
check(open(os.path.join(sk, 'menu.inc')).read() == menu, 'menu link added once')
I.remove_belchertown_menu(sk, pr)
check(open(os.path.join(sk, 'menu.inc')).read() == '<li class="menu-item"><a href="$relative_url/webcam/">Webcam</a></li>\n',
      "menu link removed, the owner's own kept")
mine = os.path.join(tmp, 'mine.html.tmpl'); open(mine, 'w').write('my own page')
check(not I.write_page(mine, I.SEASONS_TEMPLATE, pr) and open(mine).read() == 'my own page', "an owner's own template is never overwritten")
check(I.write_page(os.path.join(tmp, 'radar.html.tmpl'), I.SEASONS_TEMPLATE, pr), 'Seasons page template written')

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
