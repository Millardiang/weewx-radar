#!/usr/bin/env python3
"""Browser test of the radar page and widget, with every outside service
mocked (LibreWXR frames, radar/satellite/coverage tiles, alerts, CARTO,
OpenStreetMap, Open-Meteo). Builds a test site from this repo, checks the
pages, and saves screenshots.

    pip install playwright pillow && playwright install chromium
    python3 harness/radar_harness.py [--out /tmp/wr-shots] [--chrome /usr/bin/google-chrome]

The site: <tmp>/radar/ (skins/Radar/web) with jsondata/ written by
bin/user/weewx_radar.py's own functions (a shower arriving in 20 minutes),
plus three host pages: a generic page using embed.js, a Seasons-like page
and a Belchertown-like dark page with the widget in an iframe.
"""
import argparse, copy, io, json, math, os, re, shutil, sys, tempfile, threading, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'bin'))
from user import weewx_radar as R
from PIL import Image, ImageDraw, ImageFilter
from playwright.sync_api import sync_playwright

LAT, LON = 51.94, -0.987
now = int(time.time()); FT = now - now % 600 - 300
PAST = [{'time': FT - (6 - i) * 600, 'path': '/v2/radar/%d' % (FT - (6 - i) * 600)} for i in range(13)][-13:]
PAST = [{'time': FT - (12 - i) * 600, 'path': '/v2/radar/%d' % (FT - (12 - i) * 600)} for i in range(13)]
CAST = [{'time': FT + (i + 1) * 600, 'path': '/v2/radar/%d' % (FT + (i + 1) * 600)} for i in range(6)]
MAPS = {'version': '2.0', 'generated': now, 'host': 'https://api.librewxr.net', 'radar': {'past': PAST, 'nowcast': CAST},
        'satellite': {'infrared': [{'time': FT - (3 - i) * 3600, 'path': '/v2/satellite/%d' % (FT - (3 - i) * 3600)} for i in range(4)]}}
ORDER = {f['time']: i for i, f in enumerate(PAST + CAST)}
ALERT = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {
    'event': 'Yellow wind warning', 'severity': 'Severe', 'expires': '2026-12-02T09:00:00Z', 'senderName': 'Met Office'},
    'geometry': {'type': 'Polygon', 'coordinates': [[[-1.6, 51.6], [-0.4, 51.6], [-0.4, 52.3], [-1.6, 52.3], [-1.6, 51.6]]]}}]}
CORS = {'Access-Control-Allow-Origin': '*'}
seen = {'radar': [], 'carto': [], 'osm': 0, 'om': 0, 'alerts': 0, 'sat': 0}


def png(im):
    b = io.BytesIO(); im.save(b, 'PNG'); return b.getvalue()


def merc(lat, lon, z):
    n = 256 * 2 ** z; x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def radar_tile(route):
    m = re.search(r'/v2/radar/(\d+)/256/(\d+)/(\d+)/(\d+)/(\d+)/', route.request.url)
    t, z, tx, ty, scheme = map(int, m.groups()); seen['radar'].append((t, z, scheme, route.request.url))
    i = ORDER.get(t, 0) - 6
    im = Image.new('RGBA', (256, 256), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    clat, clon = LAT - 0.05, LON - 0.65 + 0.088 * i          # a rain band moving east ~6 km a frame
    cx, cy = merc(clat, clon, z); cx -= tx * 256; cy -= ty * 256
    kpp = 156.543 * math.cos(math.radians(LAT)) / 2 ** z
    for r, col in [(38, (60, 160, 90, 200)), (24, (230, 210, 70, 220)), (11, (238, 138, 46, 235))]:
        rx, ry = r / kpp, r * 0.55 / kpp
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=col)
    route.fulfill(body=png(im.filter(ImageFilter.GaussianBlur(3))), content_type='image/png', headers=CORS)


def sat_tile(route):
    seen['sat'] += 1
    im = Image.new('RGBA', (256, 256), (0, 0, 0, 0)); ImageDraw.Draw(im).ellipse([20, 40, 230, 160], fill=(225, 230, 240, 150))
    route.fulfill(body=png(im.filter(ImageFilter.GaussianBlur(12))), content_type='image/png', headers=CORS)


def carto(route):
    st = route.request.url.split('rastertiles/')[1].split('/')[0]; seen['carto'].append(route.request.url)
    im = Image.new('RGBA', (256, 256), (14, 14, 14, 255)); dd = ImageDraw.Draw(im)
    dd.line([(0, 140), (256, 90)], fill=(58, 58, 58, 255), width=3)
    dd.polygon([(0, 200), (90, 256), (0, 256)], fill=(38, 38, 42, 255))
    route.fulfill(body=png(im), content_type='image/png')


def osm(route):
    seen['osm'] += 1
    im = Image.new('RGB', (256, 256), (242, 239, 233)); d = ImageDraw.Draw(im)
    d.line([(0, 120), (256, 160)], fill=(250, 200, 120), width=4); d.rectangle([150, 20, 220, 70], fill=(170, 211, 223))
    route.fulfill(body=png(im), content_type='image/png')


OM_STATUS = {'code': 200}


def om(route):
    seen['om'] += 1
    if OM_STATUS['code'] != 200:
        route.fulfill(status=OM_STATUS['code'], body='{"error":true,"reason":"Too many requests"}', content_type='application/json', headers=CORS)
        return
    route.fulfill(body=json.dumps(om_points(route.request.url)), content_type='application/json', headers=CORS)


def alerts(route):
    seen['alerts'] += 1
    route.fulfill(body=json.dumps(ALERT), content_type='application/json', headers=CORS)


def setup(pg):
    pg.route(re.compile(r'https://fonts\.(googleapis|gstatic)\.com/.*'), lambda r: r.abort())
    pg.route('https://api.librewxr.net/public/weather-maps.json',
             lambda r: r.fulfill(body=json.dumps(MAPS), content_type='application/json', headers=CORS))
    pg.route(re.compile(r'https://api\.librewxr\.net/v2/radar/.*'), radar_tile)
    pg.route(re.compile(r'https://api\.librewxr\.net/v2/satellite/.*'), sat_tile)
    pg.route(re.compile(r'https://api\.librewxr\.net/v2/coverage/.*'), sat_tile)
    pg.route(re.compile(r'https://api\.librewxr\.net/v2/alerts.*'), alerts)
    pg.route(re.compile(r'https://basemaps\.cartocdn\.com/.*'), carto)
    pg.route(re.compile(r'https://tile\.openstreetmap\.org/.*'), osm)
    pg.route(re.compile(r'https://api\.open-meteo\.com/.*'), om)


def scenario(name):
    """radar.json frames at the station for a scenario, through the service's own document builder."""
    past = {'shower': [None] * 7, 'raining': [None, None, 16, 20, 24, 27, 22], 'dry': [None] * 7}[name]
    cast = {'shower': [None, 18, 25, 33, 21, 12], 'raining': [19, 16, 9, None, None, None], 'dry': [None] * 6}[name]
    near = {'shower': {'km': 14.2, 'bearing': 262, 'dir': 'W', 'dbz': 19}, 'raining': {'km': 0.0, 'bearing': 0, 'dir': 'N', 'dbz': 22},
            'dry': {'km': 59.0, 'bearing': 225, 'dir': 'SW', 'dbz': 22}}[name]
    frames = [{'time': FT - (6 - i) * 600, 'kind': 'past', 'dbz': v, 'snow': False} for i, v in enumerate(past)]
    frames += [{'time': FT + (i + 1) * 600, 'kind': 'nowcast', 'dbz': v, 'snow': False} for i, v in enumerate(cast)]
    return frames, near


def write_radar(site, name='shower', **extra):
    frames, near = scenario(name)
    opts = {'lat': LAT, 'lon': LON, 'station': 'Steeple Claydon, UK', 'map_brightness': 1.0,
            'units': {'wind': 'mph', 'rain': 'mm'}, 'language': 'auto', 'station_wind': True, 'place_names_max': 70, 'page': True}
    opts.update(extra)
    doc = R.radar_document(frames, FT, near, 15, 'https://api.librewxr.net', generated=now,
                           carto_key=opts.pop('carto_key', ''), map_opts=opts)
    R.write_json(os.path.join(site, 'radar', 'jsondata', 'radar.json'), doc)


HOSTS = {
    'generic.html': '''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Any skin</title>
<style>body{font-family:sans-serif;margin:20px;background:#f4f4f4}.box{width:420px;display:inline-block;vertical-align:top;margin-right:16px}</style></head>
<body><h2>Any skin: two lines</h2>
<div class="box"><div data-weewx-radar style="height:280px;border-radius:8px;overflow:hidden"></div></div>
<div class="box"><div data-weewx-radar data-view="nowcast" style="height:180px;border-radius:8px;overflow:hidden"></div></div>
<script src="radar/embed.js" async></script></body></html>''',
    'seasons.html': '''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Seasons-like</title>
<style>body{font-family:sans-serif;margin:20px}.widget_title{background:#ddd;padding:4px 8px;font-weight:bold;width:350px}</style></head>
<body><div id="radar_widget" class="widget"><div class="widget_title">Radar</div><div class="widget_contents">
<iframe src="radar/widget.html?theme=light&skin=seasons&page=../seasons-radar.html" title="Radar" style="display:block;width:350px;max-width:100%;height:300px;border:1px solid #aaa;margin-top:4px"></iframe>
</div></div></body></html>''',
    'belchertown.html': '''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Belchertown-like</title>
<style>body{font-family:sans-serif;margin:20px;background:#1e1e1e;color:#eee}</style></head>
<body class="dark"><h3>Radar</h3><div class="radar_image" style="width:650px">
<iframe data-weewx-radar src="radar/widget.html?skin=belchertown" title="Radar" loading="lazy" style="display:block;width:100%;height:360px;border:0"></iframe>
</div></body></html>''',
}


def om_points(url):
    q = parse_qs(urlparse(url).query); lats = q['latitude'][0].split(','); lons = q['longitude'][0].split(',')
    return [{'latitude': float(a), 'longitude': float(b), 'current': {'wind_speed_10m': max(0, round(2 + (float(a) - 47.0) * 2.2, 1)),
             'wind_direction_10m': 225 + (float(b) + 1) * 10}} for a, b in zip(lats, lons)]


def build_site(site):
    shutil.copytree(os.path.join(ROOT, 'skins', 'Radar', 'web'), os.path.join(site, 'radar'))
    # the model's wind as the service fetches it: one grid round the station (the browsers then ask Open-Meteo nothing)
    R.write_json(os.path.join(site, 'radar', 'jsondata', 'wind.json'),
                 R.wind_document(LAT, LON, fetcher=lambda u, t: json.dumps(om_points(u)).encode()))
    write_radar(site)
    R.write_json(os.path.join(site, 'radar', 'jsondata', 'places.json'), R.places_document(LAT, LON))
    R.write_json(os.path.join(site, 'radar', 'jsondata', 'station.json'),
                 {'generated': now, 'dateTime': now, 'units': 'm/s', 'speed': 4.2, 'gust': 7.9, 'dir': 240})
    for name, html in HOSTS.items():
        open(os.path.join(site, name), 'w').write(html)


def serve(site):
    srv = ThreadingHTTPServer(('127.0.0.1', 0), partial(type('Quiet', (SimpleHTTPRequestHandler,),
                                                              {'log_message': lambda *a: None}), directory=site))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'http://127.0.0.1:%d/' % srv.server_address[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='/tmp/wr-shots')
    ap.add_argument('--chrome', default=shutil.which('google-chrome') or None)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    site = tempfile.mkdtemp(prefix='wr-site-')
    build_site(site)
    srv, url = serve(site)
    fails, errs = [], []

    def check(c, m):
        print(('ok    ' if c else 'FAIL  ') + m)
        if not c: fails.append(m)

    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=a.chrome) if a.chrome else p.chromium.launch()

        def wind_on(pg):
            pg.click('[data-layer=wind]'); pg.wait_for_timeout(3000)

        def page(path, w=1400, h=900, **ctx):
            c = br.new_context(viewport={'width': w, 'height': h}, **ctx)
            pg = c.new_page(); setup(pg)
            pg.on('pageerror', lambda e: errs.append(path + ': ' + str(e)))
            pg.on('console', lambda m: errs.append(path + ' console: ' + m.text) if m.type == 'error' else None)
            pg.goto(url + path); return pg

        # 1. the radar page, no CARTO key: OpenStreetMap greyed, all layers' keys
        pg = page('radar/index.html')
        pg.wait_for_timeout(14000)
        check(pg.locator('.wr-step').count() == len(PAST) + len(CAST), 'page: timeline has every frame (%d)' % pg.locator('.wr-step').count())
        check('Latest radar' in pg.inner_text('.wr-when'), 'page: rests on the latest radar after playing: %r' % pg.inner_text('.wr-when'))
        check(seen['osm'] > 0 and not seen['carto'], 'page: no key: OpenStreetMap, no CARTO request')
        check('Steeple Claydon' in pg.inner_text('#station') and 'Steeple Claydon' in pg.title(), 'page: station name in the title')
        check(pg.get_attribute('[data-layer=wind]', 'aria-pressed') == 'false' and not pg.locator('.wr-key >> nth=1').is_visible()
              and not pg.evaluate("!!document.querySelector('.leaflet-windfill-pane canvas')") and 'Wind Open-Meteo' not in pg.inner_text('.wr-credits'),
              'page: wind off by default (no wash, no key, no wind credit)')
        check(pg.locator('.wr-own .lbl').count() == 1, "page: the station's own wind at the pin even with wind off")
        wind_on(pg)
        cred = pg.inner_text('.wr-credits')
        check(all(s in cred for s in ('LibreWXR', 'Joshua Kimsey', 'CC BY 4.0', 'Wind Open-Meteo', 'OpenStreetMap', 'Natural Earth', 'Leaflet', 'CAP')),
              'page: full credits')
        check(pg.locator('.wr-key >> nth=0').is_visible() and 'mm/h' in pg.inner_text('.wr-key >> nth=0'), 'page: radar key in mm/h')
        wk = pg.inner_text('.wr-key >> nth=1')
        check('mph' in wk and 'Model at the station' in wk and 'station' in wk, 'page: wind key, model vs station: %r' % wk.replace('\n', ' '))
        check(pg.locator('.wr-alert').is_visible() and 'Yellow wind warning' in pg.inner_text('.wr-alert'), 'page: warning at the station shown')
        col = pg.evaluate("getComputedStyle(document.querySelector('.wr-alert')).borderLeftColor")
        check(col.startswith('rgb(242, 210, 46)'), 'page: "Yellow" warning drawn yellow (severity Severe ignored): %s' % col)
        check(pg.evaluate("!!document.querySelector('.leaflet-pane.leaflet-windfill-pane canvas') && !!document.querySelector('.leaflet-windlines-pane canvas')"),
              'page: wind wash and streaks drawn')
        check(pg.evaluate("document.querySelectorAll('.leaflet-borders-pane canvas').length") > 0, 'page: borders canvas')
        check(pg.locator('.wr-own .lbl').count() == 1 and '9 mph' in pg.inner_text('.wr-own .lbl'), "page: station's wind at the pin: %r"
              % (pg.inner_text('.wr-own .lbl') if pg.locator('.wr-own .lbl').count() else None))
        check(seen['radar'] and all(s == 2 for _, _, s, _ in seen['radar']), 'page: colour scheme 2 from radar.json')
        check('Lexend' not in pg.evaluate("getComputedStyle(document.body).fontFamily") and pg.evaluate("document.body.className") == 'light',
              'page: the generic page, plain (system font), light with the system')
        check(pg.evaluate("document.querySelector('[data-layer=radar]').className") == 'wr-btn wr-btn-on', "page: the generic page's own buttons")
        check(seen['om'] == 0, "page: the model's wind from the station's wind.json, no Open-Meteo calls from the browser (%d)" % seen['om'])
        pg.screenshot(path=os.path.join(a.out, '01-page-osm.png'))
        pg.select_option('.wr-opts select >> nth=1', 'kmh'); pg.wait_for_timeout(400)
        check('km/h' in pg.inner_text('.wr-own .lbl') and 'km/h' in pg.inner_text('.wr-key >> nth=1'), 'page: Units menu switches the wind to km/h')
        seen['radar'].clear(); pg.select_option('.wr-opts select >> nth=0', '14'); pg.wait_for_timeout(1500)
        check(seen['radar'] and all(s == 14 for _, _, s, _ in seen['radar']) and 'Windy' in pg.inner_text('.wr-key >> nth=0'), 'page: Colours menu: scheme 14')
        pg.click('[data-layer="satellite"]'); pg.click('[data-layer="cells"]'); pg.wait_for_timeout(2500)
        check(seen['sat'] > 0 and any('cells=' in u for *_, u in seen['radar']), 'page: satellite and storm cells requested')
        pg.reload(); pg.wait_for_timeout(3000)
        check(pg.get_attribute('[data-layer=wind]', 'aria-pressed') == 'false' and not pg.evaluate("!!document.querySelector('.leaflet-windfill-pane canvas')")
              and pg.locator('.wr-opts select >> nth=0').input_value() == '14',
              'page reopened: wind off again (not remembered), while Colours is remembered')
        pg.close()

        # no wind.json (an older service): the browser asks Open-Meteo; a 429 is shown and waited out
        wj = os.path.join(site, 'radar', 'jsondata', 'wind.json'); os.rename(wj, wj + '.bak')
        seen['om'] = 0
        pg = page('radar/index.html'); pg.wait_for_timeout(3000)
        check(seen['om'] == 0, 'no wind.json, wind off: no Open-Meteo request at all')
        wind_on(pg)
        check(seen['om'] == 1 and 'Model at the station' in pg.inner_text('.wr-key >> nth=1'), 'no wind.json: one direct Open-Meteo request')
        pg.close()
        OM_STATUS['code'] = 429; seen['om'] = 0
        c = br.new_context(viewport={'width': 1400, 'height': 900}); pg = c.new_page(); setup(pg)
        pg.goto(url + 'radar/index.html'); pg.wait_for_timeout(3000); wind_on(pg)
        wk = ' '.join(pg.inner_text('.wr-key >> nth=1').split())
        check(seen['om'] == 1 and 'HTTP 429' in wk, 'Open-Meteo 429: the key says so: %r' % wk)
        pg.reload(); pg.wait_for_timeout(3000); wind_on(pg)
        wk = ' '.join(pg.inner_text('.wr-key >> nth=1').split())
        check(seen['om'] == 1 and 'HTTP 429, 30 min' in wk, 'after a 429 the browser waits 30 min, no new requests: %r' % wk)
        c.close()
        OM_STATUS['code'] = 200; os.rename(wj + '.bak', wj); seen['om'] = 0

        # the station fetches the wind (radar.json says so) but was refused: the key gives its reason,
        # and the browser asks Open-Meteo nothing; when the station's next fetch works, the map catches up
        os.rename(wj, wj + '.bak'); seen['om'] = 0
        write_radar(site, wind_model={'ok': False, 'error': 'Open-Meteo answered HTTP 429: Daily API request limit exceeded. Please try again tomorrow.',
                                      'at': now, 'next': now + 10800})
        pg = page('radar/index.html'); pg.wait_for_timeout(3000); wind_on(pg)
        wk = ' '.join(pg.inner_text('.wr-key >> nth=1').split())
        check(seen['om'] == 0 and 'station: Open-Meteo answered HTTP 429: Daily API request limit exceeded' in wk,
              "station refused: its reason in the key, no browser calls: %r" % wk)
        os.rename(wj + '.bak', wj)
        write_radar(site, wind_model={'ok': True, 'at': now, 'next': now + 3600})
        pg.evaluate("WeewxRadar.jsonData('radar.json')")   # the page's own minute poll, done now:
        pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        pg.wait_for_timeout(500)
        pg.close()
        pg = page('radar/index.html'); pg.wait_for_timeout(3000); wind_on(pg)
        check(seen['om'] == 0 and 'Model at the station' in pg.inner_text('.wr-key >> nth=1'), 'the station fetched: wind from wind.json')
        pg.close()
        write_radar(site)

        # station wind: stale station.json -> a dash in the key, no arrow; a fresh copy in radar.json -> used
        sj = os.path.join(site, 'radar', 'jsondata', 'station.json')
        R.write_json(sj, {'generated': now - 3 * 3600, 'dateTime': now - 3 * 3600, 'units': 'm/s', 'speed': 4.2, 'gust': 7.9, 'dir': 240})
        pg = page('radar/index.html'); pg.wait_for_timeout(4000); wind_on(pg)
        wk = pg.inner_text('.wr-key >> nth=1')
        check(pg.locator('.wr-own').count() == 0 and 'station \u2014' in wk, 'stale station.json: no arrow, the key says station \u2014: %r' % wk.replace('\n', ' '))
        pg.close()
        write_radar(site, station_now={'generated': now - 60, 'dateTime': now - 60, 'units': 'm/s', 'speed': 6.0, 'gust': 9.0, 'dir': 200})
        pg = page('radar/index.html'); pg.wait_for_timeout(6000)
        check(pg.locator('.wr-own .lbl').count() == 1 and '13 mph' in pg.inner_text('.wr-own .lbl'),
              "radar.json's station_now used when station.json is stale: %r" % (pg.inner_text('.wr-own .lbl') if pg.locator('.wr-own .lbl').count() else None))
        pg.close()
        # the skin report's own wind (data-station-wind), when the files have none
        os.remove(sj); write_radar(site)
        open(os.path.join(site, 'skinpage.html'), 'w').write('''<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="radar/js/leaflet-1.9.4/leaflet.css"><link rel="stylesheet" href="radar/css/radar-page.css"></head><body>
<div data-weewx-radar-page data-station-wind="3.1,5.5,90,%d"></div>
<script src="radar/js/leaflet-1.9.4/leaflet.js"></script><script src="radar/js/weewx-radar.js"></script><script src="radar/js/radar-page.js"></script>
</body></html>''' % (now - 300))
        pg = page('skinpage.html'); pg.wait_for_timeout(4000); wind_on(pg)
        check(pg.locator('.wr-own .lbl').count() == 1 and '7 mph' in pg.inner_text('.wr-own .lbl') and 'station 7 mph' in pg.inner_text('.wr-key >> nth=1'),
              "no station.json: the skin report's wind used")
        pg.close()
        R.write_json(sj, {'generated': now, 'dateTime': now, 'units': 'm/s', 'speed': 4.2, 'gust': 7.9, 'dir': 240})

        # 2. with a CARTO key: CARTO's dark map, our own place names, German
        write_radar(site, carto_key='cb1_test', language='de', units={'wind': 'kmh', 'rain': 'mm'})
        pg = page('radar/index.html', locale='de-DE')
        pg.wait_for_timeout(8000)
        names = pg.locator('.wr-place').count()
        check(seen['carto'] and all('key=cb1_test' in u for u in seen['carto']) and not any('dark_only_labels' in u for u in seen['carto']),
              'page+key: CARTO dark_nolabels with the key, no label tiles (own names)')
        check(10 <= names <= 70, 'page+key: %d place names (max 70)' % names)
        check(pg.inner_text('[data-layer="satellite"]') == 'Satellit' and 'Regenrate' in pg.inner_text('.wr-key >> nth=0') or
              pg.inner_text('[data-layer="satellite"]') != 'Satellite', 'page+key: German words (%r)' % pg.inner_text('[data-layer="satellite"]'))
        check('CARTO' in pg.inner_text('.wr-credits') and 'GeoNames' in pg.inner_text('.wr-credits'), 'page+key: CARTO and GeoNames credited')
        pg.screenshot(path=os.path.join(a.out, '02-page-carto-de.png'))
        # dark theme follows the system
        pg.close()
        pg = page('radar/index.html', color_scheme='dark'); pg.wait_for_timeout(7000)
        check(pg.evaluate("[document.body.className, document.querySelector('.wr-root').dataset.theme].join()") == 'dark,dark', 'page: dark with the system')
        pg.screenshot(path=os.path.join(a.out, '03-page-carto-dark.png')); pg.close()

        # 3. the widget: map, strip, nowcast; in hosts
        write_radar(site, carto_key='cb1_test')
        pg = page('generic.html', w=900, h=360); pg.wait_for_timeout(9000)
        frames = [f for f in pg.frames if 'widget.html' in f.url]
        check(len(frames) == 2, 'embed.js: two widgets made (%d)' % len(frames))
        wm = next(f for f in frames if 'view=' not in f.url); wn = next(f for f in frames if 'view=nowcast' in f.url)
        check(wm.locator('.wr-place').count() <= 30 and wm.locator('#segs span').count() == 7 + len(CAST), 'widget: last hour + nowcast (%d frames), <= 30 names'
              % wm.locator('#segs span').count())
        check(not wm.locator('#bar').is_visible() and not wm.locator('#credit').is_visible(), 'widget map: no timeline, no credits bar')
        check(not wm.evaluate("!!document.querySelector('.leaflet-windfill-pane canvas')") and wm.locator('.wr-own').count() == 1,
              "widget: no model wind (off), the station's own wind at the pin")
        tip = wm.get_attribute('#link', 'title') or ''
        check('LibreWXR' in tip and 'OpenStreetMap' in tip and 'Open the larger radar map' in tip, 'widget map: credits are the tip\'s last line')
        check(wm.get_attribute('#link', 'href') == 'index.html' and wm.get_attribute('#link', 'target') == '_top', 'widget map: click opens the page')
        hero = wn.inner_text('#nHero'); unit = wn.inner_text('#nUnit')
        check(hero.isdigit() and 'min to rain' in unit, 'nowcast: "%s %s"' % (hero, unit))
        check(wn.locator('#nBars rect').count() == 13 and 'nearest rain' in wn.inner_text('#nFacts').lower(), 'nowcast: 13 bars, facts')
        pg.screenshot(path=os.path.join(a.out, '04-generic-embed.png')); pg.close()

        pg = page('seasons.html', w=420, h=380); pg.wait_for_timeout(8000)
        wf = next(f for f in pg.frames if 'widget.html' in f.url)
        check(wf.get_attribute('#link', 'href') == '../seasons-radar.html', "Seasons: a click opens the skin's own radar page")
        pg.screenshot(path=os.path.join(a.out, '05-seasons.png')); pg.close()
        pg = page('belchertown.html', w=720, h=440); pg.wait_for_timeout(8000)
        wf = next(f for f in pg.frames if 'widget.html' in f.url)
        check(wf.get_attribute('#link', 'href') == 'index.html', 'without page=: the generic page')
        check(wf.evaluate("document.documentElement.getAttribute('data-theme')") == 'dark', 'Belchertown: widget follows body.dark')
        pg.evaluate("document.body.className = 'light'"); pg.wait_for_timeout(300)
        check(wf.evaluate("document.documentElement.getAttribute('data-theme')") == 'light', 'Belchertown: and its switch to light')
        pg.evaluate("document.body.className = 'dark'"); pg.wait_for_timeout(300)
        pg.screenshot(path=os.path.join(a.out, '06-belchertown-dark.png')); pg.close()

        pg = page('radar/widget.html?view=strip', w=1100, h=300); pg.wait_for_timeout(9000)
        check(pg.locator('#bar').is_visible() and pg.locator('#credit').is_visible() and 'LibreWXR' in pg.inner_text('#credit'), 'strip: timeline and credits')
        check(pg.evaluate("WeewxRadar && document.querySelector('.leaflet-control-zoom') !== null"), 'strip: live map with zoom')
        pg.screenshot(path=os.path.join(a.out, '07-strip.png')); pg.close()

        for name in ('raining', 'dry'):
            write_radar(site, name, units={'wind': 'mph', 'rain': 'in'})
            pg = page('radar/widget.html?view=nowcast', w=420, h=180); pg.wait_for_timeout(2500)
            txt = pg.inner_text('#now')
            check(('min until dry' in txt and 'in/h' in txt) if name == 'raining' else ('Dry' in txt and 'next hour' in txt and '59 km SW' in txt),
                  'nowcast %s: %r' % (name, ' '.join(txt.split())[:80]))
            pg.screenshot(path=os.path.join(a.out, '08-nowcast-%s.png' % name)); pg.close()

        # 4. failures say what is missing
        os.rename(os.path.join(site, 'radar', 'js', 'leaflet-1.9.4'), os.path.join(site, 'radar', 'js', 'leaflet-x'))
        pg = page('radar/index.html'); pg.wait_for_timeout(2500)
        check('leaflet-1.9.4/leaflet.js' in pg.inner_text('.wr-status'), 'no Leaflet: the page names it: %r' % pg.inner_text('.wr-status'))
        pg.close()
        pg = page('radar/widget.html'); pg.wait_for_timeout(2500)
        check('leaflet-1.9.4/leaflet.js' in pg.inner_text('#msg'), 'no Leaflet: the widget names it'); pg.close()
        os.rename(os.path.join(site, 'radar', 'js', 'leaflet-x'), os.path.join(site, 'radar', 'js', 'leaflet-1.9.4'))
        os.remove(os.path.join(site, 'radar', 'jsondata', 'radar.json'))
        pg = page('radar/widget.html'); pg.wait_for_timeout(2500)
        check('jsondata/radar.json' in pg.inner_text('#msg'), 'no radar.json: the widget names it'); pg.close()
        br.close()
    srv.shutdown()
    real = [e for e in errs if 'net::ERR' not in e and 'Failed to load resource' not in e]
    check(not real, 'no script errors' + ('' if not real else ': ' + '; '.join(real[:5])))
    print('screenshots in', a.out)
    print('%d failure(s)' % len(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
