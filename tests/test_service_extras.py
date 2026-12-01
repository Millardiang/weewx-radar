"""weewx_radar: what is new in weewx-radar -- the page's settings in radar.json,
units from weewx.conf, station.json from LOOP packets, the web folder's
self-repair, configurable place rings.   python3 tests/test_service_extras.py"""
import json, os, sys, tempfile, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'bin'))
from user import weewx_radar as R

fails = 0
def check(c, m):
    global fails; print(('ok    ' if c else 'FAIL  ') + m); fails += 0 if c else 1

# ---- units from weewx.conf
check(R.report_units({}) == ('mph', 'mm'), 'no settings: mph, mm')
check(R.report_units({'StdConvert': {'target_unit': 'METRICWX'}}) == ('ms', 'mm'), 'METRICWX: m/s, mm')
check(R.report_units({'StdConvert': {'target_unit': 'US'}}) == ('mph', 'in'), 'US: mph, in')
cfg = {'StdConvert': {'target_unit': 'US'},
       'StdReport': {'Defaults': {'Units': {'Groups': {'group_speed': 'km_per_hour', 'group_rain': 'mm'}}}}}
check(R.report_units(cfg) == ('kmh', 'mm'), "the reports' own units win over the database's")
check(R.report_units({'StdConvert': {'target_unit': 'US'}, 'StdReport': {'Defaults': {'unit_system': 'metricwx'}}}) == ('ms', 'mm'),
      'WeeWX 5: [[Defaults]] unit_system = metricwx wins over the database')
check(R.report_units({'StdReport': {'Defaults': {'unit_system': 'metric', 'Units': {'Groups': {'group_rain': 'inch'}}}}}) == ('kmh', 'in'),
      'unit_system with a group of its own')
check(R.choose_unit('km/h', R.WIND_UNITS, 'mph') == 'kmh' and R.choose_unit('knots', R.WIND_UNITS, 'mph') == 'kt'
      and R.choose_unit('auto', R.WIND_UNITS, 'ms') == 'ms' and R.choose_unit('furlongs', R.WIND_UNITS, 'ms') == 'ms',
      'wind_unit spellings; auto and nonsense fall back')

# ---- place rings
check(R.parse_rings('100:0, 300:10000, 500:50000') == ((100, 0), (300, 10000), (10 ** 9, 50000)), 'places_rings parsed, last ring open')
check(R.parse_rings(['150:0', '350:5000']) == ((150, 0), (10 ** 9, 5000)), 'places_rings as a configobj list')
check(R.parse_rings('nonsense') == R.PLACES_RINGS and R.parse_rings('') == R.PLACES_RINGS, 'bad or empty: the default')
few = R.places_near(51.94, -0.987, km=200, rings=R.parse_rings('200:50000'))
check(few and all(p[3] >= 50000 for p in few), 'stricter rings: only the larger towns (%d)' % len(few))

# ---- the service: radar.json carries the page's settings; station.json from LOOP
# ---- the model's wind: one Open-Meteo request for the grid round the station
asked = []
def om(url, timeout):
    asked.append(url)
    from urllib.parse import urlparse, parse_qs
    q = parse_qs(urlparse(url).query)
    return json.dumps([{'current': {'time': '2026-12-01T22:45', 'wind_speed_10m': 10.0, 'wind_direction_10m': 270}}
                       for _ in q['latitude'][0].split(',')]).encode()
wd = R.wind_document(51.94, -0.987, fetcher=om, now=1000)
n = len(asked[0].split('latitude=')[1].split('&')[0].split(','))
check(len(asked) == 1 and n == 169 and 'wind_speed_unit=ms' in asked[0] and wd['n'] == 13 and len(wd['uv']) == 169,
      'wind.json: one request, 13 x 13 = 169 points (%d)' % n)
check(wd['uv'][0] == [10.0, -0.0] or wd['uv'][0] == [10.0, 0.0], 'a west wind (from 270) blows east: u = +10, v = 0: %s' % wd['uv'][0])
check(wd['S'] < 51.94 - 8 and wd['N'] > 51.94 + 8 and wd['W'] < -0.987 - 13 and wd['model_time'] == '2026-12-01T22:45',
      'the grid reaches ~900 km each way: %s' % [wd['S'], wd['N'], wd['W'], wd['E']])
try:
    R.wind_document(51.94, -0.987, fetcher=lambda u, t: b'[]'); bad = False
except ValueError:
    bad = True
check(bad, 'a short answer is an error, not a wrong grid')

# ---- a refusal: Open-Meteo's own reason, reported; a daily limit waits hours
import io, urllib.error
def refused(url, timeout):
    raise urllib.error.HTTPError(url, 429, 'Too Many Requests', {}, io.BytesIO(
        b'{"error":true,"reason":"Daily API request limit exceeded. Please try again tomorrow."}'))
try:
    R.wind_document(51.94, -0.987, fetcher=refused); why = ''
except Exception as e:
    why = R.describe_error(e, 'Open-Meteo')
check(why == 'Open-Meteo answered HTTP 429: Daily API request limit exceeded. Please try again tomorrow.', 'the refusal and its reason: %r' % why)
check(R.retry_after(why) == 3 * 3600 and R.retry_after('Open-Meteo answered HTTP 429: Hourly API request limit exceeded') == 3600
      and R.retry_after('timed out') == R.WIND_MODEL_RETRY_S, 'daily limit: 3 h; hourly: 1 h; else 15 min')

class Fake:
    def __call__(self, url, timeout):
        if 'open-meteo' in url:
            return om(url, timeout)
        if url.endswith('weather-maps.json'):
            return json.dumps({'radar': {'past': [{'time': 1000, 'path': '/p'}], 'nowcast': []}}).encode()
        import io
        from PIL import Image
        b = io.BytesIO(); Image.new('RGBA', (256, 256)).save(b, 'PNG'); return b.getvalue()

root = tempfile.mkdtemp()
skin_web = os.path.join(root, 'skins', 'Radar', 'web')
for rel in R.KEY_FILES + ('js/leaflet-1.9.4/images/layers.png',):
    p = os.path.join(skin_web, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(rel)
bound = {}
eng = types.SimpleNamespace(stn_info=types.SimpleNamespace(latitude_f=51.94, longitude_f=-0.987,
                                                           location='Steeple Claydon, UK'),
                            bind=lambda ev, fn: bound.setdefault(ev, fn))
cfg = {'WEEWX_ROOT': root, 'Station': {}, 'StdConvert': {'target_unit': 'METRIC'},
       'StdReport': {'HTML_ROOT': 'public_html', 'SKIN_ROOT': 'skins'},
       'Radar': {'enable': 'true', 'poll_interval': '120', 'wind_interval': '10', 'language': 'de',
                 'rain_unit': 'in', 'page': 'false', 'widget': 'true', 'carto_key': 'k1'}}
orig = R.Radar.__init__
def init(self, *a, **k):
    k['fetcher'] = Fake(); orig(self, *a, **k)
R.Radar.__init__ = init
orig_wd = R.wind_document
R.wind_document = lambda *a, **k: orig_wd(*a, **dict(k, fetcher=om))
s = R.RadarService(eng, cfg)
web = os.path.join(root, 'public_html', 'radar')
out = os.path.join(web, 'jsondata', 'radar.json')
for _ in range(80):
    if os.path.exists(out): break
    time.sleep(0.1)
s.shutDown()
R.Radar.__init__ = orig
doc = json.load(open(out))
check(doc['lat'] == 51.94 and doc['lon'] == -0.987 and doc['station'] == 'Steeple Claydon, UK',
      "radar.json: the station's position and name")
check(doc['units'] == {'wind': 'kmh', 'rain': 'in'} and doc['language'] == 'de' and doc['carto_key'] == 'k1'
      and doc['page'] is False and doc['station_wind'] is True,
      'radar.json: units (auto wind from METRIC, rain set), language, key, page flag')
check(os.path.isfile(os.path.join(web, 'widget.html')) and os.path.isfile(os.path.join(web, 'embed.js'))
      and not os.path.exists(os.path.join(web, 'index.html')) and open(os.path.join(web, 'VERSION')).read().strip() == R.VERSION,
      'web folder copied at start (page = false: no index.html), VERSION stamped')
check(os.path.isfile(os.path.join(web, 'jsondata', 'places.json')), 'places.json written')
for _ in range(50):
    if os.path.exists(os.path.join(web, 'jsondata', 'wind.json')): break
    time.sleep(0.1)
check(json.load(open(os.path.join(web, 'jsondata', 'wind.json')))['n'] == 13 and s.wind_next > time.time() + 3000,
      'wind.json written at start, the next fetch in an hour')
check(s.wind_status['ok'] is True and json.load(open(out)).get('wind_model', {}).get('ok') in (True, None),
      "radar.json tells the browsers the station fetches the wind")
R.wind_document = lambda *a, **k: orig_wd(*a, **dict(k, fetcher=refused))
s.wind_next = 0; s._model_wind()
check(s.wind_status['ok'] is False and 'Daily API request limit' in s.wind_status['error'] and s.wind_next > time.time() + 3 * 3600 - 60,
      'a refused fetch: status with the reason, the next try in 3 h')

import weewx
fn = bound.get(weewx.NEW_LOOP_PACKET)
check(fn is not None, 'bound to LOOP packets')
ev = lambda **p: types.SimpleNamespace(packet=dict(usUnits=weewx.METRIC, dateTime=int(time.time()), **p))
fn(ev(windSpeed=36.0, windGust=54.0, windDir=225))       # km/h
st = json.load(open(os.path.join(web, 'jsondata', 'station.json')))
check(st['speed'] == 10.0 and st['gust'] == 15.0 and st['dir'] == 225 and st['units'] == 'm/s', 'station.json in m/s: %s' % st)
check(s.station_now == st, 'the same wind kept for radar.json (station_now)')
fn(ev(windSpeed=10.0, windGust=72.0, windDir=200))        # within wind_interval: remembered, not written
fn(ev(windSpeed=7.2, windGust=None, windDir=None))
check(json.load(open(os.path.join(web, 'jsondata', 'station.json')))['speed'] == 10.0, 'not written again within wind_interval')
s._wind['at'] = 0
fn(ev(windSpeed=7.2, windGust=None, windDir=None))
st = json.load(open(os.path.join(web, 'jsondata', 'station.json')))
check(st['speed'] == 2.0 and st['gust'] == 20.0 and st['dir'] is None, 'the strongest gust since the last write is kept')
fn(types.SimpleNamespace(packet={'usUnits': 1}))          # no wind: ignored, no exception
check(True, 'a packet without wind is ignored')

# ---- self-repair: up to date = nothing; another version or a missing file = copy again
check(R.web_needs_copy(web, {'index.html'}) == '', 'up to date after the copy')
os.remove(os.path.join(web, 'js', 'borders.json'))
check('borders.json' in R.web_needs_copy(web, {'index.html'}), 'a missing key file is noticed')
open(os.path.join(web, 'VERSION'), 'w').write('0.9.0\n')
check('0.9.0' in R.web_needs_copy(web), 'another version is noticed')
os.makedirs(os.path.join(skin_web, 'jsondata')); open(os.path.join(skin_web, 'jsondata', 'radar.json'), 'w').write('stale')
copied, failed = R.copy_tree(skin_web, web)
check(not failed and 'index.html' in copied and json.load(open(out))['lat'] == 51.94,
      'copy_tree copies everything, never jsondata/')

# ---- enable = false: nothing runs
off = R.RadarService(eng, {'Radar': {'enable': 'false'}})
check(not off.enabled and not hasattr(off, '_thread'), 'enable = false: no thread')

print('%d failure(s)' % fails)
sys.exit(1 if fails else 0)
