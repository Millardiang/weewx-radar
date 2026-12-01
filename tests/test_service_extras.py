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
class Fake:
    def __call__(self, url, timeout):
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
