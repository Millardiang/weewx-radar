"""
##############################################################################################
# install.py version 1.0.0-beta -- installer for weewx-radar
#  Copyright (C) 2026 Ian Millard, Sean Balfour
#  GPLv3
##############################################################################################
    weectl extension install weewx-radar-1.0.0-beta.zip
    weectl extension install weewx-radar-1.0.0-beta.zip -- --no-prompt   (keep every current value)
    weectl extension uninstall weewx-radar

The installer asks for the radar's options -- LibreWXR server, colour
scheme, CARTO key, the standalone page, the generic widget, and the radar
in Seasons and Belchertown reports if there are any. Enter keeps the
current value (a fresh install's default); a stored CARTO key is never
shown. It then copies the web files to HTML_ROOT/radar, carrying on past
any file it can't write and listing those at the end; the copies get the
install time, so WeeWX's FTP upload sends them. weewxd copies them again at
start if anything is missing or out of date ([Radar] sync_web).
"""
import os
import sys

try:
    import configobj
    from weecfg.extension import ExtensionInstaller
except ImportError:          # imported by the tests without WeeWX
    configobj = None
    ExtensionInstaller = dict

VERSION = "1.0.0-beta"
NAME = "weewx-radar"


def loader():
    return RadarInstaller()


# ---------------------------------------------------------------------- what is installed

# Every file of the extension, so that 'weectl extension uninstall' can
# remove them (it reads this list from the saved copy of install.py,
# without the files beside it). tools/check_version.py checks it against
# the tree.
WEB_FILES = [
    'index.html', 'widget.html', 'embed.js',
    'js/weewx-radar.js', 'js/radar-page.js', 'js/borders.json', 'css/radar-page.css',
    'js/leaflet-1.9.4/leaflet.js', 'js/leaflet-1.9.4/leaflet.css', 'js/leaflet-1.9.4/LICENSE.txt',
    'js/leaflet-1.9.4/images/layers.png', 'js/leaflet-1.9.4/images/layers-2x.png',
    'js/leaflet-1.9.4/images/marker-icon.png', 'js/leaflet-1.9.4/images/marker-icon-2x.png',
    'js/leaflet-1.9.4/images/marker-shadow.png',
    'lang/strings.json',
]
FILES = [('bin/user', ['bin/user/weewx_radar.py', 'bin/user/weewx_radar_places.tsv.gz']),
         ('skins/Radar', ['skins/Radar/README.txt'])]     # so that uninstalling removes skins/Radar/ too
for _d in sorted({os.path.dirname(f) for f in WEB_FILES}):
    FILES.append(('skins/Radar/web' + ('/' + _d if _d else ''),
                  ['skins/Radar/web/' + f for f in WEB_FILES if os.path.dirname(f) == _d]))

# [Radar] as a fresh install writes it (strings, as weewx.conf holds them)
DEFAULTS = (
    ('enable', 'true'),
    ('server', 'https://api.librewxr.net'),
    ('poll_interval', '300'),
    ('rain_dbz', '15'),
    ('colour_scheme', '2'),
    ('carto_key', ''),
    ('map_brightness', '1'),
    ('timeout', '20'),
    ('web_folder', 'radar'),
    ('page', 'true'),
    ('widget', 'true'),
    ('sync_web', 'true'),
    ('station_wind', 'true'),
    ('wind_interval', '60'),
    ('wind_unit', 'auto'),
    ('rain_unit', 'auto'),
    ('language', 'auto'),
    ('wind_model', 'true'),
    ('wind_model_every', '3600'),
    ('wind_model_grid', '13'),
    ('wind_model_km', '900'),
    ('places_km', '700'),
    ('places_rings', '150:0, 350:5000, 700:15000'),
    ('place_names_max', '70'),
)
COMMENTS = {
    'enable': 'false: the radar service does nothing',
    'server': 'the public LibreWXR server, or your own (e.g. http://localhost:8080)',
    'poll_interval': 'seconds between checks for a new radar frame (LibreWXR adds one every 10 min)',
    'rain_dbz': 'this strong or more at the station counts as rain (15 dBZ ~ 0.3 mm/h)',
    'colour_scheme': "the radar's colours: LibreWXR scheme 0-14 (2 Universal Blue, 14 Windy)",
    'carto_key': "optional free CARTO basemaps key (carto.com/basemaps/apikey); empty: OpenStreetMap's map",
    'map_brightness': "the base map's brightness, 0.3-3",
    'web_folder': "below HTML_ROOT ('' for HTML_ROOT itself)",
    'page': 'the standalone radar page, web_folder/index.html',
    'widget': 'the generic widget for any skin, web_folder/embed.js',
    'sync_web': 'weewxd copies the web files again when their version differs',
    'station_wind': "write station.json: the station's own wind at the map's pin",
    'wind_unit': "mph, kmh, kt, ms, bf; auto: the reports' own",
    'rain_unit': "mm, in; auto: the reports' own",
    'language': 'en, de, fr, ... ; auto: the visitor\'s browser',
    'wind_model': "fetch the map's wind (Open-Meteo) here hourly, into wind.json, not in visitors' browsers",
    'wind_model_grid': "points a side: grid x grid of Open-Meteo's 10000 free calls a day per fetch",
    'places_rings': 'place names: up to km : smallest population',
    'place_names_max': 'most place names drawn at once on the page',
}
# taken over from DivumWX's own radar section, if there is one
DIVUMWX_KEYS = ('server', 'poll_interval', 'rain_dbz', 'colour_scheme', 'carto_key', 'map_brightness', 'timeout')

SCHEMES = ('Black and White', 'Rainviewer Original', 'Universal Blue', 'Titan', 'The Weather Channel',
           'Meteored', 'NEXRAD Level III', 'Rainbow @ Selex SI', 'Dark Sky', 'Datameteo Valerio', 'Viper HD',
           'MRMS CREF', '33/40 Max Storm', 'MetService NZ (Dark)', 'Windy')

# What 'weectl extension uninstall' removes from weewx.conf: [Radar]; the
# keys that switch the Seasons hook and the Belchertown menu link on (so
# Seasons shows its own radar again, and the menu loses the link); and the
# radar pages from the skins' lists of pages. Belchertown's radar_html is
# not listed: it may be the owner's own; README says how to put it back.
UNINSTALL_CONFIG = {
    'Radar': dict(DEFAULTS),
    'StdReport': {
        'SeasonsReport': {'Extras': {'weewx_radar_widget': '', 'weewx_radar_base': '', 'weewx_radar_link': ''},
                          'CheetahGenerator': {'ToDate': {'weewx_radar': {'template': ''}}}},
        'Belchertown': {'Extras': {'weewx_radar_base': '', 'weewx_radar_folder': ''},
                        'CheetahGenerator': {'ToDate': {'weewx_radar': {'template': ''}}}},
    },
}

SEASONS_BEGIN = '## weewx-radar begin'
SEASONS_END = '## weewx-radar end'
BELCHERTOWN_MARK = 'data-weewx-radar'


# ---------------------------------------------------------------------- helpers

def yes(value):
    return str(value).strip().lower() in ('1', 'true', 'yes', 'y', 'on')


def console_ask(question, default, options=None, hidden=False):
    """Asks on the console. Enter (or end of input) gives default; an answer
    not among options is asked again, three times at most. hidden: the
    default is not shown (a stored key)."""
    shown = '' if hidden or default in (None, '') else ' [%s]' % default
    for _ in range(3):
        try:
            answer = input('%s%s: ' % (question, shown)).strip()
        except EOFError:
            print()
            return default
        if not answer:
            return default
        if not options or answer in options:
            return answer
        print('    please answer one of: %s' % ', '.join(options))
    return default


def module_available(name):
    try:
        __import__(name)
        return True
    except ImportError:
        return False


def resolve(base, path):
    return path if os.path.isabs(path) else os.path.join(base, path)


def html_root(cfg, report=None):
    """The absolute HTML_ROOT of [StdReport], or of one report in it."""
    std = cfg.get('StdReport', {})
    root = resolve(cfg.get('WEEWX_ROOT', '.'), std.get('HTML_ROOT', 'public_html'))
    if report is not None and std.get(report, {}).get('HTML_ROOT'):
        root = resolve(cfg.get('WEEWX_ROOT', '.'), std[report]['HTML_ROOT'])
    return os.path.abspath(root)


def web_dir(cfg):
    folder = str(cfg.get('Radar', {}).get('web_folder', 'radar')).strip().strip('/')
    root = html_root(cfg)
    return os.path.join(root, folder) if folder else root


def url_from(cfg, report, target):
    """The URL of target (a file in the web folder) as a page of the
    report links to it: relative, so it works wherever the site is served."""
    rel = os.path.relpath(os.path.join(web_dir(cfg), target), html_root(cfg, report))
    return rel.replace(os.sep, '/') + ('/' if target.endswith('/') else '')


def reports_with_skin(cfg, skin):
    std = cfg.get('StdReport', {})
    return [name for name in std.sections if str(std[name].get('skin', '')) == skin] if hasattr(std, 'sections') \
        else [name for name, v in std.items() if isinstance(v, dict) and str(v.get('skin', '')) == skin]


def merge_defaults(cfg):
    """[Radar] with every default the station doesn't have yet, taking
    over DivumWX's radar settings ([DivumWXRadar]) on a first install.
    Returns the keys taken from DivumWX."""
    fresh = 'Radar' not in cfg
    if fresh:
        cfg['Radar'] = {}
        if hasattr(cfg, 'comments'):
            cfg.comments['Radar'] = ['', '#' * 78, '# weewx-radar: LibreWXR radar map, nowcast and widget',
                                     '# (README.md of github.com/Millardiang/weewx-radar)', '#' * 78, '']
    section = cfg['Radar']
    taken = []
    if fresh and 'DivumWXRadar' in cfg:
        for key in DIVUMWX_KEYS:
            if str(cfg['DivumWXRadar'].get(key, '')).strip():
                section[key] = cfg['DivumWXRadar'][key]
                taken.append(key)
    for key, value in DEFAULTS:
        if key not in section:
            section[key] = value
            if key in COMMENTS and hasattr(section, 'inline_comments'):
                section.inline_comments[key] = '# ' + COMMENTS[key]
    return taken


# ---------------------------------------------------------------------- Seasons

SEASONS_BLOCK = '''## weewx-radar begin -- added by the weewx-radar installer. While this
## report's [[[Extras]]] has weewx_radar_widget (the installer sets it,
## 'weectl extension uninstall weewx-radar' removes it) the radar widget is
## shown here; otherwise the skin's own radar below, unchanged.
#if 'weewx_radar_widget' in $Extras
<div id='radar_widget' class="widget">
  <div class="widget_title">
    #if 'weewx_radar_link' in $Extras
    <a href="$Extras.weewx_radar_link">Radar</a>
    #else
    Radar
    #end if
    <a class="widget_control"
      onclick="toggle_widget('radar')">&diams;</a>
  </div>
  <div class="widget_contents">
    <iframe src="$Extras.weewx_radar_widget" title="Radar" loading="lazy"
      style="display:block;width:350px;max-width:100%;height:300px;border:1px solid var(--section-border-color);margin-top:4px"></iframe>
  </div>
</div>
#else
## weewx-radar: the skin's own radar follows
'''
SEASONS_OWN = "## weewx-radar: the skin's own radar follows\n"


def _header_len(lines):
    """Lines at the top of a .inc to keep above the block: ## comments,
    #errorCatcher, #encoding and blank lines."""
    n = 0
    for line in lines:
        s = line.strip()
        if s == '' or s.startswith('##') or s.startswith('#errorCatcher') or s.startswith('#encoding'):
            n += 1
        else:
            break
    return n


def seasons_hook(text):
    """radar.inc with the weewx-radar block wrapped round the skin's own
    radar. An older block is replaced by this version's."""
    if SEASONS_BEGIN in text:
        text = seasons_unhook(text)
    lines = text.splitlines(True)
    n = _header_len(lines)
    body = ''.join(lines[n:])
    if body and not body.endswith('\n'):
        body += '\n'
    return ''.join(lines[:n]) + SEASONS_BLOCK + body + '#end if\n' + SEASONS_END + '\n'


def seasons_unhook(text):
    """radar.inc as it was before seasons_hook."""
    if SEASONS_BEGIN not in text:
        return text
    head, rest = text.split(SEASONS_BEGIN, 1)
    body = rest.split(SEASONS_OWN, 1)[1] if SEASONS_OWN in rest else rest.split('#else\n', 1)[1]   # 1.0.0-beta's first block had no marker
    body = body.rsplit(SEASONS_END, 1)[0]
    body = body.rsplit('#end if\n', 1)[0]
    return head + body


# ---------------------------------------------------------------------- Belchertown

def belchertown_html(url, height):
    try:
        h = max(200, int(float(height)))
    except (TypeError, ValueError):
        h = 360
    # no commas: weewx.conf would read the value as a list
    return ('<iframe %s src="%s" title="Radar" loading="lazy" '
            'style="display:block;width:100%%;height:%dpx;border:0"></iframe>' % (BELCHERTOWN_MARK, url, h))


def is_ours(html):
    return BELCHERTOWN_MARK in str(html or '')


# ---------------------------------------------------------------------- the skins' own radar pages

SEASONS_PAGE = 'radar.html'          # in the Seasons report's folder, beside index.html
PAGE_MARK = '## weewx-radar page'    # first line of the page templates the installer writes
SKIN_KEYS = ('weewx_radar_widget', 'weewx_radar_base', 'weewx_radar_link', 'weewx_radar_folder',
             'weewx_radar_page')    # the last: an earlier 1.0.0-beta build's, removed when found


def page_from_web(cfg, report, target):
    """The URL of target (a file in the report's folder) from the radar's
    web folder: where the widget's click goes."""
    rel = os.path.relpath(os.path.join(html_root(cfg, report), target), web_dir(cfg))
    return rel.replace(os.sep, '/') + ('/' if target.endswith('/') else '')


def belchertown_folder(cfg, report):
    """Belchertown's radar page goes in radar/, or radar-map/ where radar/
    would be the radar's own web folder."""
    if os.path.normpath(os.path.join(html_root(cfg, report), 'radar')) == os.path.normpath(web_dir(cfg)):
        return 'radar-map'
    return 'radar'


def set_page_generator(section, template):
    """Has the report build the radar page: [[[CheetahGenerator]]]
    [[[[ToDate]]]] [[[[[weewx_radar]]]]] template = ... in weewx.conf,
    which WeeWX adds to the skin's own list of pages (skin.conf unchanged)."""
    gen = section.setdefault('CheetahGenerator', {})
    todate = gen.setdefault('ToDate', {})
    todate['weewx_radar'] = {'template': template}


def unset_skin_keys(section):
    """Removes what the Seasons and Belchertown hooks put in a report's section."""
    ex = section.get('Extras')
    if ex is not None:
        for k in SKIN_KEYS:
            ex.pop(k, None)
        if not ex:
            del section['Extras']
    gen = section.get('CheetahGenerator')
    if gen is not None and 'ToDate' in gen:
        gen['ToDate'].pop('weewx_radar', None)
        if not gen['ToDate']:
            del gen['ToDate']
        if not gen:
            del section['CheetahGenerator']


SEASONS_TEMPLATE = PAGE_MARK + """ -- the radar page of the Seasons skin. Written by the
## weewx-radar installer, which rewrites it: to change the page, copy it under
## another name and point [[[CheetahGenerator]]] in weewx.conf at your copy.
## A Seasons page: its title bar, styles and buttons; the radar is built in
## it by $Extras.weewx_radar_base/js/radar-page.js.
#errorCatcher Echo
#encoding UTF-8
<!DOCTYPE html>
<html lang="$lang">
  <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>$station.location Radar</title>
    <link rel="icon" type="image/png" href="favicon.ico" />
    <link rel="stylesheet" type="text/css" href="seasons.css"/>
    <link rel="stylesheet" type="text/css" href="$Extras.weewx_radar_base/js/leaflet-1.9.4/leaflet.css"/>
    <link rel="stylesheet" type="text/css" href="$Extras.weewx_radar_base/css/radar-page.css"/>
    #if $station.station_url
    <link rel="canonical" href="$station.station_url/$filename" />
    #end if
    <script src="seasons.js"></script>
    <style>
#radar_widget .widget_contents {
  margin-top: 8px;
}
#radar_widget .wr-root {
  --wr-accent: var(--highlight-color);
  --wr-line: var(--section-border-color);
  --wr-radius: 0;
}
#radar_widget .wr-tabs .button,
#radar_widget .wr-tabs .button_selected {
  display: inline-block;
}
    </style>
  </head>

  <body>
    #include "titlebar.inc"

    <div id="contents">
      <p><a href="index.html">&#10096; $gettext("Current Conditions")</a></p>

      <div id="radar_widget" class="widget">
        <div class="widget_title">Radar</div>
        <div class="widget_contents">
          <div data-weewx-radar-page data-button-tag="a" data-button-class="button"
               data-button-on-class="button_selected" data-theme-fixed="light"
               #if $current.windSpeed.has_data
               data-station-wind="$current.windSpeed.meter_per_second.raw,$current.windGust.meter_per_second.raw,$current.windDir.raw,$current.dateTime.raw"
               #end if
               ></div>
        </div>
      </div>

      #include "identifier.inc"
    </div>

    <script src="$Extras.weewx_radar_base/js/leaflet-1.9.4/leaflet.js"></script>
    <script src="$Extras.weewx_radar_base/js/weewx-radar.js"></script>
    <script src="$Extras.weewx_radar_base/js/radar-page.js"></script>
  </body>
</html>
"""

BELCHERTOWN_TEMPLATE = PAGE_MARK + """ -- the radar page of the Belchertown skin. Written by
## the weewx-radar installer, which rewrites it: to change the page, copy it to
## a folder of your own and point [[[CheetahGenerator]]] in weewx.conf at it.
## A Belchertown page ("A page of your own"): its header, menu, page header,
## footer, buttons and light/dark; the radar is built in it by radar-page.js.
#errorCatcher Echo
#encoding UTF-8
#set global $page = "radar"
#set global $page_header = "Radar"

    #include "header.html.tmpl"

    <link rel="stylesheet" href="$relative_url/$Extras.weewx_radar_base/js/leaflet-1.9.4/leaflet.css" type="text/css" media="all" />
    <link rel="stylesheet" href="$relative_url/$Extras.weewx_radar_base/css/radar-page.css" type="text/css" media="all" />
    <style>
.radar-page .wr-root { --wr-accent: #337ab7; --wr-line: #D7D7D7; --wr-radius: 4px; }
.dark .radar-page .wr-root { --wr-line: #464545; }
.radar-page .wr-tabs .btn { margin: 0; padding: 6px 12px; font-size: 14px; }
.radar-page .wr-tabs .btn:not(.btn-primary) { background: transparent; color: #337ab7; border-color: #337ab7; }
.dark .radar-page .wr-tabs .btn:not(.btn-primary) { color: #ddd; border-color: #555; }
.radar-page .wr-opts select { width: auto; padding-right: 32px; }
    </style>

    <div class="site-inner">
        <main class="content">
            <article class="weewx about radar-page">

                    #include "page-header.inc"

                    <div data-weewx-radar-page data-button-class="btn" data-button-on-class="btn btn-primary"
                         #if $current.windSpeed.has_data
                         data-station-wind="$current.windSpeed.meter_per_second.raw,$current.windGust.meter_per_second.raw,$current.windDir.raw,$current.dateTime.raw"
                         #end if
                         ></div>

            </article>
        </main>
    </div>

    <script src="$relative_url/$Extras.weewx_radar_base/js/leaflet-1.9.4/leaflet.js"></script>
    <script src="$relative_url/$Extras.weewx_radar_base/js/weewx-radar.js"></script>
    <script src="$relative_url/$Extras.weewx_radar_base/js/radar-page.js"></script>

    #include "footer.html.tmpl"
"""

MENU_BEGIN = '## weewx-radar begin'
MENU_END = '## weewx-radar end'


def menu_block(folder):
    """Belchertown's menu link to the radar page; shown only while the
    report has weewx_radar_base (uninstalling removes it)."""
    return ("%s -- the radar page in the menu, while weewx-radar is installed\n"
            "#if 'weewx_radar_base' in $Extras\n"
            '<li class="menu-item menu-item-radar"><a href="$relative_url/%s/" itemprop="url">'
            '<span itemprop="name">Radar</span></a></li>\n'
            "#end if\n%s\n" % (MENU_BEGIN, folder, MENU_END))


def menu_without(text):
    if MENU_BEGIN not in text:
        return text
    head, rest = text.split(MENU_BEGIN, 1)
    tail = rest.split(MENU_END, 1)[1] if MENU_END in rest else ''
    return head + tail.lstrip('\n')


def write_page(path, text, printer):
    """Writes one of the radar page templates; never over a file of the
    owner's own (one not starting with PAGE_MARK). True if the file is ours."""
    try:
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                have = fh.read()
            if not have.startswith(PAGE_MARK):
                printer.out("WARNING: %s is not weewx-radar's; left as it is" % path, level=1)
                return False
            if have == text:
                return True
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)
        printer.out('Wrote the radar page template %s' % path, level=1)
        return True
    except OSError as e:
        printer.out("WARNING: cannot write %s (%s): the skin's radar page is missing; re-run with sudo" % (path, e),
                    level=1)
        return False


def apply_belchertown(skin_path, folder, printer):
    """Belchertown's radar page, and its link in the menu (menu.inc)."""
    write_page(os.path.join(skin_path, folder, 'index.html.tmpl'), BELCHERTOWN_TEMPLATE, printer)
    menu = os.path.join(skin_path, 'menu.inc')
    try:
        text = ''
        if os.path.exists(menu):
            with open(menu, encoding='utf-8') as fh:
                text = fh.read()
        new = menu_without(text)
        if new and not new.endswith('\n'):
            new += '\n'
        new += menu_block(folder)
        if new != text:
            with open(menu, 'w', encoding='utf-8') as fh:
                fh.write(new)
            printer.out("Added Radar to Belchertown's menu (%s)" % menu, level=1)
    except OSError as e:
        printer.out('WARNING: cannot write %s (%s): add the Radar link to the menu yourself' % (menu, e), level=1)


def remove_belchertown_menu(skin_path, printer):
    menu = os.path.join(skin_path, 'menu.inc')
    try:
        if os.path.exists(menu):
            with open(menu, encoding='utf-8') as fh:
                text = fh.read()
            new = menu_without(text)
            if new != text:
                with open(menu, 'w', encoding='utf-8') as fh:
                    fh.write(new)
                printer.out("Removed Radar from Belchertown's menu", level=1)
    except OSError:
        pass


# ---------------------------------------------------------------------- configuration

def configure_radar(cfg, printer, ask=console_ask, pillow_available=None, skin_dir=None):
    """Asks the questions and sets weewx.conf. Enter keeps the current value.
    Returns {'page', 'widget', 'seasons': [reports], 'belchertown': [reports]}.

    ask(question, default, options, hidden) -> answer (default on Enter).
    skin_dir(skin) -> the folder of that skin (to check Belchertown is there)."""
    if pillow_available is None:
        pillow_available = module_available('PIL')
    fresh = 'Radar' not in cfg          # first install: yes to the skins; later, what was chosen
    taken = merge_defaults(cfg)
    r = cfg['Radar']
    if taken:
        printer.out("Took over DivumWX's radar settings ([DivumWXRadar]): %s" % ', '.join(taken), level=1)

    printer.out('weewx-radar options (Enter keeps the value in brackets):', level=1)
    server = ask('LibreWXR server', str(r.get('server') or 'https://api.librewxr.net'), None, False)
    if server.startswith('http://') or server.startswith('https://'):
        r['server'] = server.rstrip('/')
    else:
        printer.out('    not a web address; kept %s' % r['server'], level=1)

    printer.out('Radar colour schemes: ' + ', '.join('%d %s' % (i, n) for i, n in enumerate(SCHEMES)), level=1)
    current = str(r.get('colour_scheme', '2'))
    r['colour_scheme'] = ask('Radar colour scheme (0-14)', current if current.isdigit() else '2',
                             [str(i) for i in range(len(SCHEMES))], False)

    # The key is never shown: Enter keeps it, 'none' removes it.
    have = str(r.get('carto_key', '') or '').strip()
    if have:
        q = "CARTO basemaps key: one is already configured (Enter keeps it, 'none' removes it)"
    else:
        q = ("CARTO basemaps key, for CARTO's map (free at carto.com/basemaps/apikey; "
             "leave blank for OpenStreetMap's map)")
    key = ask(q, '', None, True).strip()
    if key.lower() == 'none':
        r['carto_key'] = ''
    elif key:
        r['carto_key'] = key

    # The skins. Yes: that skin's widget and that skin's own radar page.
    # Both no: the generic widget (embed.js) and the generic page (index.html).
    yn = ['y', 'n', 'yes', 'no']
    std = cfg.setdefault('StdReport', {})
    done = {'page': False, 'widget': False, 'seasons': [], 'belchertown': []}

    seasons = reports_with_skin(cfg, 'Seasons')
    hooked = any('weewx_radar_widget' in std[x].get('Extras', {}) for x in seasons)
    want = yes(ask('Do you want to install in Seasons (y/n)',
                   'y' if hooked or (fresh and seasons) else 'n', yn, False))
    if want and not seasons:
        printer.out('    no report in weewx.conf uses the Seasons skin: nothing to add it to', level=1)
    for rep in seasons:
        if want:
            # the radar box on the front page, and a radar page in Seasons' own look
            ex = std[rep].setdefault('Extras', {})
            for k in SKIN_KEYS:
                ex.pop(k, None)
            ex['weewx_radar_widget'] = url_from(cfg, rep, 'widget.html?theme=light&skin=seasons&font=' +
                                                page_from_web(cfg, rep, 'font/OpenSans.woff2') +
                                                '&page=' + page_from_web(cfg, rep, SEASONS_PAGE))
            ex['weewx_radar_base'] = url_from(cfg, rep, '.')
            ex['weewx_radar_link'] = SEASONS_PAGE
            set_page_generator(std[rep], SEASONS_PAGE + '.tmpl')
            done['seasons'].append(rep)
        else:
            unset_skin_keys(std[rep])

    belch = reports_with_skin(cfg, 'Belchertown')
    if skin_dir and belch and not os.path.isdir(skin_dir('Belchertown')):
        belch = []
    hooked = any(is_ours(std[x].get('Extras', {}).get('radar_html', '')) for x in belch)
    want = yes(ask('Do you want to install in Belchertown (y/n)',
                   'y' if hooked or (fresh and belch) else 'n', yn, False))
    if want and not belch:
        printer.out('    Belchertown is not installed (no report uses it): nothing to add it to', level=1)
    for rep in belch:
        extras = std[rep].get('Extras', {})
        old = extras.get('radar_html', '')
        theirs = str(old or '').strip() and not is_ours(old)
        if want:
            ex = std[rep].setdefault('Extras', {})
            if theirs:
                r['belchertown_radar_html'] = old
                printer.out('    your own radar_html of [[%s]] is kept in [Radar] belchertown_radar_html' % rep, level=1)
            for k in SKIN_KEYS:
                ex.pop(k, None)
            # the widget as the home page's radar, and a radar page of Belchertown's own
            folder = belchertown_folder(cfg, rep)
            ex['radar_html'] = belchertown_html(url_from(cfg, rep, 'widget.html?skin=belchertown&page=' +
                                                         page_from_web(cfg, rep, folder + '/')),
                                                ex.get('radar_height', 360))
            ex['weewx_radar_base'] = url_from(cfg, rep, '.')
            ex['weewx_radar_folder'] = folder
            set_page_generator(std[rep], folder + '/index.html.tmpl')
            done['belchertown'].append(rep)
        else:
            if is_ours(old):
                std[rep]['Extras']['radar_html'] = r.pop('belchertown_radar_html', '')
            unset_skin_keys(std[rep])

    if not done['seasons'] and not done['belchertown']:
        done['page'] = done['widget'] = True
    r['page'] = 'true' if done['page'] else 'false'
    r['widget'] = 'true' if done['widget'] else 'false'

    if not pillow_available:
        printer.out('WARNING: Pillow (the Python imaging library) is not installed. The radar map will work, '
                    'but the nowcast at the station needs it: pip install Pillow (in the Python that runs weewxd).',
                    level=1)
    return done


def apply_seasons_hook(path, printer):
    """Wraps the skin's radar.inc (once). A copy of the original is kept
    beside it. Returns True if radar.inc has the block."""
    try:
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
    except OSError as e:
        printer.out('WARNING: cannot read %s (%s): the Seasons radar is not added' % (path, e), level=1)
        return False
    new = seasons_hook(text)
    if new == text:
        return True
    try:
        backup = path + '.before-weewx-radar'
        if not os.path.exists(backup):
            with open(backup, 'w', encoding='utf-8') as fh:
                fh.write(seasons_unhook(text))
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(new)
        printer.out('Added the radar to %s (the original kept as %s)' % (path, os.path.basename(backup)), level=1)
        return True
    except OSError as e:
        printer.out('WARNING: cannot write %s (%s): the Seasons radar is not added; re-run with sudo' % (path, e),
                    level=1)
        return False


def load_service_module(path):
    """bin/user/weewx_radar.py as just installed (for copy_tree)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('weewx_radar_for_install', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def copy_web(mod, source, dest, exclude, printer):
    """The web files to the web folder; carries on past failures, lists them."""
    copied, failed = mod.copy_tree(source, dest, exclude=exclude)
    printer.out('Copied %d radar web files to %s' % (len(copied), dest), level=1)
    if not failed:
        return True
    printer.out('WARNING: %d file(s) or folder(s) could NOT be written to %s, so parts of the radar '
                'will be missing or out of date:' % (len(failed), dest), level=1)
    for rel, e in failed[:15]:
        printer.out('    %s  (%s)' % (rel, getattr(e, 'strerror', None) or e), level=1)
    if len(failed) > 15:
        printer.out('    ... and %d more' % (len(failed) - 15), level=1)
    printer.out('Usually these belong to another user (e.g. root from an earlier sudo install). Either\n'
                '    (a) re-run this install with sudo, or\n'
                '    (b) sudo chown -R $(whoami) %s and re-run it, or\n'
                '    (c) leave it to weewxd: it copies missing or out-of-date files when it starts\n'
                '        ([Radar] sync_web), if its own user can write there.' % dest, level=1)
    return False


def summary(cfg, done, printer):
    web = web_dir(cfg)
    printer.out('', level=1)
    printer.out('weewx-radar is set up. Restart weewxd; radar.json appears within a minute in %s/jsondata/.' % web,
                level=1)
    for rep in done['seasons']:
        printer.out('  Seasons [[%s]]: the Seasons radar widget in its Radar box, and the Seasons radar page %s'
                    % (rep, SEASONS_PAGE), level=1)
    for rep in done['belchertown']:
        printer.out("  Belchertown [[%s]]: the Belchertown radar widget on its home page, and the Belchertown radar "
                    "page %s/ (also in its menu)" % (rep, cfg['StdReport'][rep]['Extras']['weewx_radar_folder']),
                    level=1)
    if done['page']:
        folder = cfg['Radar']['web_folder']
        printer.out('  Generic radar page:  <your site>/%s/index.html' % folder, level=1)
        printer.out('  Generic widget: put these two lines in any page of your skin where the radar should be\n'
                    '  (the path from that page to %s/; data-view="nowcast" for the rain at the station):\n'
                    '      <div data-weewx-radar style="height:300px"></div>\n'
                    '      <script src="%s/embed.js" async></script>' % (folder, folder or '.'), level=1)


class RadarInstaller(ExtensionInstaller):
    def __init__(self):
        super().__init__(
            version=VERSION,
            name=NAME,
            description='LibreWXR radar for any skin: a radar page, a widget, and the rain nowcast at the station',
            author='Ian Millard, Sean Balfour',
            author_email='',
            report_services='user.weewx_radar.RadarService',
            config=UNINSTALL_CONFIG,
            files=FILES,
        )
        self.prompt = True

    def process_args(self, args):
        if args and '--no-prompt' in args:
            self.prompt = False

    def configure(self, engine):
        cfg, printer = engine.config_dict, engine.printer
        skin_root = engine.root_dict.get('SKIN_DIR') or resolve(cfg.get('WEEWX_ROOT', '.'), 'skins')
        ask = console_ask if self.prompt else (lambda q, d, o=None, h=False: d)
        done = configure_radar(cfg, printer, ask, skin_dir=lambda s: os.path.join(skin_root, s))
        # weewx.conf is set here; nothing for weectl to merge in ('config'
        # stays in the saved install.py for uninstalling)
        self.pop('config', None)
        if getattr(engine, 'dry_run', False):
            printer.out('Dry run: no web files copied, no skin changed', level=1)
            return True
        std = cfg['StdReport']
        for rep in done['seasons']:
            skin = os.path.join(skin_root, str(std[rep].get('skin', 'Seasons')))
            apply_seasons_hook(os.path.join(skin, 'radar.inc'), printer)
            write_page(os.path.join(skin, SEASONS_PAGE + '.tmpl'), SEASONS_TEMPLATE, printer)
        bt = os.path.join(skin_root, 'Belchertown')
        if done['belchertown']:
            apply_belchertown(bt, std[done['belchertown'][0]]['Extras']['weewx_radar_folder'], printer)
        elif reports_with_skin(cfg, 'Belchertown') and os.path.isdir(bt):
            remove_belchertown_menu(bt, printer)
        mod = load_service_module(os.path.join(engine.root_dict['USER_DIR'], 'weewx_radar.py'))
        copy_web(mod, os.path.join(skin_root, 'Radar', 'web'), web_dir(cfg),
                 mod.web_files_excluded(done['page'], done['widget']), printer)
        summary(cfg, done, printer)
        return True
