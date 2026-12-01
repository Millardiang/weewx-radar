"""
##############################################################################################
# weewx_radar.py version 1.0.0-beta
#  weewx-radar: a LibreWXR radar map, nowcast and widget for any WeeWX skin
#  Copyright (C) 2026 Ian Millard, Sean Balfour
#  GPLv3
##############################################################################################
Radar for WeeWX from LibreWXR: rain (or snow) at the station now and over
the next hour, plus everything the radar page and widget need, written as
small JSON files into the radar's web folder (HTML_ROOT/radar by default).

LibreWXR (https://github.com/JoshuaKimsey/LibreWXR) is a self-hostable radar
tile server by Joshua Kimsey, licensed AGPL-3.0-or-later, compatible with the
Rain Viewer v2 API. This module only calls its API (the public server
api.librewxr.net, whose data is CC BY 4.0, or your own); no LibreWXR code is
included. Radar data comes from national services and others (EUMETNET
OPERA, NOAA MRMS and RRQPE, MSC, JMA, DPC and more, depending on where the
station is); the radar page and widget credit LibreWXR and its sources.

RadarService runs on its own thread. Every poll_interval seconds it reads
LibreWXR's frame list (weather-maps.json); when there is a new radar frame it
reads small radar images centred on the station, one per frame: the last hour
of radar and LibreWXR's nowcast for the next hour. Past frames never change,
so each is read once. It uses colour scheme 0, Rain Viewer's documented raw
format: dBZ = (red & 127) - 32, the top bit marking snow, transparent = none.
Rain rate is estimated from dBZ with Marshall-Palmer (Z = 200 R^1.6).
Needs Pillow (PIL), which WeeWX itself uses for its plots.

Files written in <HTML_ROOT>/<web_folder>/jsondata/:
  radar.json    every poll_interval: the nowcast at the station, and the
                map's settings (server, colours, CARTO key, the station's
                position and name, units, language)
  places.json   once a day: the towns near the station (GeoNames,
                geonames.org, CC BY 4.0, places of 2000 people or more,
                from weewx_radar_places.tsv.gz beside this file, built by
                tools/build_places.py), drawn as the maps' place names
  station.json  about once a minute: the station's own wind, in m/s,
                from LOOP packets, for the arrow through the map's pin
                (also copied into radar.json as station_now)
  wind.json     every hour: Open-Meteo's 10 m wind on a 13 x 13 grid
                round the station (the map's wind colours and streaks), so
                that visitors' browsers make no Open-Meteo calls of their own

The web files themselves (index.html, widget.html, embed.js, js/, lang/)
are copied to the web folder by the installer. When the service starts it
checks the folder's VERSION file and copies them again if it differs from
this module's version or files are missing (sync_web), so an update, or an
install that couldn't write there, is put right by weewxd itself.

[Radar]
    enable = true                # false: the service does nothing
    server = https://api.librewxr.net   # or your own LibreWXR, e.g. http://localhost:8080
    poll_interval = 300          # seconds between checks for a new frame (LibreWXR adds one every 10 min)
    rain_dbz = 15                # this strong or more at the station counts as rain (15 dBZ ~ 0.3 mm/h)
    colour_scheme = 2            # the radar's colours: LibreWXR scheme 0-14 (2 Universal Blue, 14 Windy)
    carto_key = ""               # optional: a free CARTO basemaps key (carto.com/basemaps/apikey)
                                 # for CARTO's map; empty: OpenStreetMap's map, greyed.
                                 # The key goes to visitors' browsers in the map's tile addresses.
    map_brightness = 1           # the base map's brightness (0.3-3); the page's Map slider
                                 # overrides it in that visitor's browser
    timeout = 20                 # seconds per request
    web_folder = radar           # below HTML_ROOT ('' to use HTML_ROOT itself)
    page = true                  # the generic radar page (web_folder/index.html): set by the installer,
    widget = true                # with the generic widget (embed.js), when neither Seasons nor Belchertown is chosen
    sync_web = true              # copy the web files again when their version differs
    station_wind = true          # write station.json (the station's wind at the pin)
    wind_interval = 60           # seconds between station.json writes
    wind_unit = auto             # mph, kmh, kt, ms, bf; auto: the reports' own (weewx.conf)
    rain_unit = auto             # mm, in; auto: the reports' own
    language = auto              # en, de, fr, ... (lang/strings.json); auto: the visitor's browser
    wind_model = true            # fetch the map's model wind (Open-Meteo) here, into wind.json
    wind_model_every = 3600      # seconds between fetches (minimum 900); each costs wind_model_grid^2
    wind_model_grid = 13         #   of Open-Meteo's 10000 free calls a day: 13 -> 169, ~4000 a day
    wind_model_km = 900          # the grid reaches this far from the station each way
    places_km = 700              # place names within this distance of the station
    places_rings = 150:0, 350:5000, 700:15000   # up to km : smallest population
    place_names_max = 70         # most names drawn at once on the page (the widget draws 30)

Test without WeeWX:
    python3 weewx_radar.py --lat 51.94 --lon -0.987 [--server URL]   # prints radar.json
    python3 weewx_radar.py --lat 51.94 --lon -0.987 --places          # summary of places.json
    python3 weewx_radar.py --lat 51.94 --lon -0.987 --wind            # test the model-wind fetch (Open-Meteo)
"""
import gzip
import io
import json
import logging
import math
import os
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request

try:
    import weewx
    from weewx.engine import StdService
except ImportError:  # running standalone
    weewx = None
    StdService = object

log = logging.getLogger(__name__)

VERSION = "1.0.0-beta"
USER_AGENT = "weewx-radar/%s (WeeWX weather station; https://github.com/Millardiang/weewx-radar)" % VERSION
DEFAULT_SERVER = "https://api.librewxr.net"
SECTION = "Radar"
ZOOM = 7                 # station-centred images ~190 km across at mid latitudes
SIZE = 256
STATION_BOX = 1          # station value: strongest echo within +-1 px (~2 km at z7, 52 deg N)
PAST_FRAMES = 7          # the last hour of radar: the latest frame and six before it
MAX_STALE_S = 1800       # keep showing the last good reading for this long if LibreWXR can't be reached

CREDITS = [
    {"name": "LibreWXR", "by": "Joshua Kimsey", "url": "https://github.com/JoshuaKimsey/LibreWXR",
     "licence": "AGPL-3.0-or-later; public server api.librewxr.net CC BY 4.0"},
]

WIND_UNITS = ("mph", "kmh", "kt", "ms", "bf")
RAIN_UNITS = ("mm", "in")


# ----------------------------------------------------------------------------- decoding

def pixel_dbz(r, a):
    """(dBZ, snow) for one scheme-0 pixel, or (None, False) where there is no echo."""
    if not a or not (r & 127):
        return None, False
    return (r & 127) - 32, bool(r & 128)


def rain_rate(dbz):
    """Rain rate in mm/h from reflectivity, Marshall-Palmer (Z = 200 R^1.6).
    For snow it is a rough liquid-equivalent only."""
    if dbz is None:
        return 0.0
    return (10 ** (dbz / 10.0) / 200.0) ** (1 / 1.6)


def km_per_px(lat, zoom=ZOOM):
    return 156543.03392 * math.cos(math.radians(lat)) / (2 ** zoom) / 1000.0


COMPASS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
           "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")


def read_image(png):
    """RGBA bytes of a PNG, as (width, height, bytes)."""
    from PIL import Image          # imported here so the module loads without Pillow
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    return im.width, im.height, im.tobytes()


def station_value(img):
    """{dbz, snow} at the image centre (the station): the strongest echo in the box."""
    w, h, d = img
    cx, cy = w // 2, h // 2
    best, snow = None, False
    for y in range(cy - STATION_BOX, cy + STATION_BOX + 1):
        for x in range(cx - STATION_BOX, cx + STATION_BOX + 1):
            i = (y * w + x) * 4
            dbz, s = pixel_dbz(d[i], d[i + 3])
            if dbz is not None and (best is None or dbz > best):
                best, snow = dbz, s
    return {"dbz": best, "snow": snow}


def nearest_echo(img, lat, min_dbz):
    """The nearest echo of min_dbz or more in a station-centred image:
    {km, bearing, dir, dbz}, or None."""
    w, h, d = img
    cx, cy = w // 2, h // 2
    kpp = km_per_px(lat)
    best = None
    for y in range(h):
        row = y * w * 4
        for x in range(w):
            i = row + x * 4
            dbz, _ = pixel_dbz(d[i], d[i + 3])
            if dbz is None or dbz < min_dbz:
                continue
            r2 = (x - cx) ** 2 + (y - cy) ** 2
            if best is None or r2 < best[0]:
                best = (r2, x, y, dbz)
    if best is None:
        return None
    _, x, y, dbz = best
    dx, dy = (x - cx) * kpp, (cy - y) * kpp
    bearing = (math.degrees(math.atan2(dx, dy)) + 360) % 360
    return {"km": round(math.hypot(dx, dy), 1), "bearing": round(bearing),
            "dir": COMPASS[int((bearing + 11.25) // 22.5) % 16], "dbz": dbz}


# ----------------------------------------------------------------------------- the document

def summarise(frames, rain_dbz, now_frame_time):
    """What the nowcast shows, from [{time, kind, dbz, snow}] (oldest first;
    kind 'past' or 'nowcast'). Times are Unix seconds.
      raining: the latest radar frame has rain_dbz or more at the station
      start:   if dry now, the first nowcast frame with rain {time, snow}
      end:     if raining now, the first nowcast frame without {time}
      peak:    the strongest frame from now on {time, dbz, rate, snow}"""
    now = [f for f in frames if f["kind"] == "past" and f["time"] == now_frame_time]
    ahead = [f for f in frames if f["kind"] == "nowcast" and f["time"] > now_frame_time]
    wet = lambda f: f["dbz"] is not None and f["dbz"] >= rain_dbz
    raining = bool(now) and wet(now[0])
    start = end = None
    if raining:
        end = next(({"time": f["time"]} for f in ahead if not wet(f)), None)
    else:
        start = next(({"time": f["time"], "snow": f["snow"]} for f in ahead if wet(f)), None)
    peak = None
    for f in now + ahead:
        if wet(f) and (peak is None or f["dbz"] > peak["dbz"]):
            peak = {"time": f["time"], "dbz": f["dbz"], "rate": round(rain_rate(f["dbz"]), 1), "snow": f["snow"]}
    return {"raining": raining, "start": start, "end": end, "peak": peak}


def radar_document(frames, now_frame_time, nearest, rain_dbz, server, error=None, generated=None, colour_scheme=2,
                   carto_key="", map_opts=None):
    """radar.json. map_opts adds the page's settings (lat, lon, station,
    units, language, map_brightness, ...)."""
    for f in frames:
        f["rate"] = round(rain_rate(f["dbz"]), 2) if f["dbz"] is not None else 0
    doc = {
        "version": VERSION,
        "generated": int(generated if generated is not None else time.time()),
        "server": server,
        "colour_scheme": colour_scheme,     # for the radar map in the browser
        "carto_key": carto_key,             # base map: CARTO with this key, else OpenStreetMap
        "error": error,
        "threshold_dbz": rain_dbz,
        "frame_time": now_frame_time,
        "frames": frames,
        "nearest": nearest,
        "credits": CREDITS,
    }
    doc.update(map_opts or {})
    doc.update(summarise(frames, rain_dbz, now_frame_time) if frames else
               {"raining": False, "start": None, "end": None, "peak": None})
    return doc


# ----------------------------------------------------------------------------- downloading

def fetch(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


class Radar:
    """Reads LibreWXR for one station and keeps the past frames it has read."""

    def __init__(self, server, lat, lon, rain_dbz=15, timeout=20, fetcher=fetch, colour_scheme=2, carto_key="",
                 map_opts=None):
        self.server = server.rstrip("/")
        self.map_opts = map_opts or {}
        self.colour_scheme = colour_scheme
        self.carto_key = carto_key
        self.lat, self.lon = float(lat), float(lon)
        self.rain_dbz = rain_dbz
        self.timeout = timeout
        self.fetch = fetcher
        self.past = {}            # frame time -> {dbz, snow}
        self.last_frame = None    # newest past frame time read
        self.last_doc = None
        self.last_good = 0

    def tile_url(self, host, path):
        return "%s%s/%d/%d/%.4f/%.4f/0/0_1.png" % (host, path, SIZE, ZOOM, self.lat, self.lon)

    def _doc(self, frames, newest, nearest, now, error=None):
        return radar_document(frames, newest, nearest, self.rain_dbz, self.server, error=error, generated=now,
                              colour_scheme=self.colour_scheme, carto_key=self.carto_key, map_opts=self.map_opts)

    def update(self, now=None):
        """Read any new frames; returns the radar.json document."""
        now = time.time() if now is None else now
        try:
            maps = json.loads(self.fetch(self.server + "/public/weather-maps.json", self.timeout))
            host = (maps.get("host") or self.server).rstrip("/")
            radar = maps.get("radar") or {}
            past = sorted(radar.get("past") or [], key=lambda f: f["time"])[-PAST_FRAMES:]
            nowcast = sorted(radar.get("nowcast") or [], key=lambda f: f["time"])
            if not past:
                raise ValueError("no radar frames in weather-maps.json")
            newest = past[-1]["time"]
            if newest == self.last_frame and self.last_doc is not None:
                return self.last_doc                    # nothing new: no images read
            frames, nearest = [], None
            for f in past:
                if f["time"] not in self.past or f["time"] == newest:
                    img = read_image(self.fetch(self.tile_url(host, f["path"]), self.timeout))
                    self.past[f["time"]] = station_value(img)
                    if f["time"] == newest:
                        nearest = nearest_echo(img, self.lat, self.rain_dbz)
                frames.append(dict(time=f["time"], kind="past", **self.past[f["time"]]))
            for t in list(self.past):
                if t < past[0]["time"]:
                    del self.past[t]
            for f in nowcast:
                img = read_image(self.fetch(self.tile_url(host, f["path"]), self.timeout))
                frames.append(dict(time=f["time"], kind="nowcast", **station_value(img)))
            self.last_frame = newest
            self.last_good = now
            self.last_doc = self._doc(frames, newest, nearest, now)
            return self.last_doc
        except Exception as e:
            why = describe_error(e)
            log.warning("radar: LibreWXR update failed: %s", why)
            if self.last_doc is not None and now - self.last_good < MAX_STALE_S:
                return dict(self.last_doc, error=why)    # last good reading, still recent
            return self._doc([], None, None, now, error=why)


def describe_error(e, who="LibreWXR"):
    """A failure in a few words: "<who> answered HTTP 429: Daily API request
    limit exceeded..." (the server's own reason, from its JSON reply), a
    network reason, or the exception's text."""
    if isinstance(e, ImportError):
        return "Pillow (PIL) is not installed: pip install Pillow"
    code = getattr(e, "code", None)
    if code:
        why = ""
        try:
            body = e.read().decode("utf-8", "replace")
            try:
                why = str(json.loads(body).get("reason") or "")
            except ValueError:
                why = body.strip()[:160]
        except Exception:
            pass
        return "%s answered HTTP %s%s" % (who, code, ": " + why if why else "")
    reason = getattr(e, "reason", None)
    return str(reason if reason is not None else e)


def retry_after(why):
    """Seconds to wait after a failed Open-Meteo fetch: its daily limit
    lasts the day, its hourly limit the hour; anything else a quarter hour."""
    w = why.lower()
    if "daily" in w:
        return 3 * 3600
    if "hourly" in w:
        return 3600
    return WIND_MODEL_RETRY_S


# ----------------------------------------------------------------------------- place names

PLACES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weewx_radar_places.tsv.gz")
PLACES_KM = 700           # towns this near the station
PLACES_MAX = 6000         # the largest first
# (up to km from the station, smallest population): every town near the
# station, only the larger ones farther out, where the maps are zoomed out
PLACES_RINGS = ((150, 0), (350, 5000), (10 ** 9, 15000))
PLACES_EVERY_S = 86400
PLACES_CREDIT = "GeoNames (geonames.org), CC BY 4.0"


def parse_rings(value):
    """places_rings ('150:0, 350:5000, 700:15000', or a configobj list) ->
    ((km, min_pop), ...) sorted by km, the last ring reaching any distance.
    Returns the default rings when the value can't be read."""
    if value is None or value == "":
        return PLACES_RINGS
    items = value if isinstance(value, (list, tuple)) else str(value).split(",")
    try:
        rings = sorted((float(a), int(b)) for a, b in (str(i).strip().split(":") for i in items if str(i).strip()))
    except ValueError:
        log.warning("radar: places_rings %r not understood; using the default", value)
        return PLACES_RINGS
    if not rings:
        return PLACES_RINGS
    rings[-1] = (10 ** 9, rings[-1][1])
    return tuple(rings)


def places_near(lat, lon, km=PLACES_KM, path=PLACES_FILE, limit=PLACES_MAX, rings=PLACES_RINGS):
    """[[name, lat, lon, population], ...] within km of lat/lon, largest first:
    by default all of them within 150 km, 5000+ people to 350 km, 15000+ beyond."""
    dlat = km / 111.2
    dlon = km / (111.2 * max(0.15, math.cos(math.radians(lat))))
    out = []
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#"):
                continue
            f = line.rstrip("\n").split("\t")
            if len(f) != 4:
                continue
            la, lo = float(f[1]), float(f[2])
            if abs(la - lat) > dlat or abs((lo - lon + 540) % 360 - 180) > dlon:
                continue
            pop = int(f[3])
            # everything near the station, only the larger towns farther out
            dx = math.radians((lo - lon + 540) % 360 - 180) * math.cos(math.radians((la + lat) / 2))
            d_km = 6371 * math.hypot(dx, math.radians(la - lat))
            if d_km > km or pop < next(p for r, p in rings if d_km <= r):
                continue
            out.append([f[0], la, lo, pop])
            if len(out) >= limit:
                break
    return out


def places_document(lat, lon, path=PLACES_FILE, now=None, km=PLACES_KM, rings=PLACES_RINGS):
    return {"generated": int(now if now is not None else time.time()), "lat": round(lat, 3), "lon": round(lon, 3),
            "km": km, "credit": PLACES_CREDIT, "places": places_near(lat, lon, km=km, path=path, rings=rings)}


# ----------------------------------------------------------------------------- the model's wind

OM_URL = "https://api.open-meteo.com/v1/forecast"
WIND_MODEL_EVERY_S = 3600     # Open-Meteo suggests hourly; its model updates about that often
WIND_MODEL_RETRY_S = 900      # after a failure (e.g. HTTP 429)
WIND_GRID = 13                # points a side: 169 calls a fetch, ~4000 a day (free limit 10000)
WIND_KM = 900                 # the grid reaches this far from the station each way
OM_CREDIT = "Open-Meteo (open-meteo.com), CC BY 4.0"


def wind_box(lat, lon, km=WIND_KM):
    """(S, N, W, E) of the grid round the station."""
    dlat = km / 111.2
    dlon = km / (111.2 * max(0.2, math.cos(math.radians(lat))))
    return (max(-85.0, lat - dlat), min(85.0, lat + dlat), lon - dlon, lon + dlon)


def wind_document(lat, lon, km=WIND_KM, n=WIND_GRID, timeout=20, fetcher=fetch, now=None):
    """wind.json: Open-Meteo's 10 m wind on an n x n grid round the station,
    as [u, v] in m/s (u east, v north), rows south to north, west to east.
    One request; Open-Meteo counts each point as a call."""
    S, N, W, E = wind_box(lat, lon, km)
    lats, lons = [], []
    for j in range(n):
        for i in range(n):
            lats.append("%.3f" % (S + (N - S) * j / (n - 1)))
            lons.append("%.3f" % (W + (E - W) * i / (n - 1)))
    url = "%s?latitude=%s&longitude=%s&current=wind_speed_10m,wind_direction_10m&wind_speed_unit=ms" % (
        OM_URL, ",".join(lats), ",".join(lons))
    data = json.loads(fetcher(url, timeout))
    pts = data if isinstance(data, list) else [data]
    if len(pts) != n * n:
        raise ValueError("Open-Meteo gave %d points, not %d" % (len(pts), n * n))
    uv, when = [], None
    for p in pts:
        c = p.get("current") or {}
        sp, d = float(c.get("wind_speed_10m") or 0), math.radians(float(c.get("wind_direction_10m") or 0))
        uv.append([round(-sp * math.sin(d), 2), round(-sp * math.cos(d), 2)])
        when = when or c.get("time")
    return {"generated": int(now if now is not None else time.time()), "model_time": when, "source": OM_CREDIT,
            "S": round(S, 3), "N": round(N, 3), "W": round(W, 3), "E": round(E, 3), "n": n, "uv": uv}


# ----------------------------------------------------------------------------- units

# weewx unit names -> the page's
_WIND = {"mile_per_hour": "mph", "mile_per_hour2": "mph", "km_per_hour": "kmh", "km_per_hour2": "kmh",
         "knot": "kt", "knot2": "kt", "meter_per_second": "ms", "meter_per_second2": "ms", "beaufort": "bf"}
_RAIN = {"inch": "in", "mm": "mm", "cm": "mm"}
_SYSTEM = {"US": ("mph", "in"), "METRIC": ("kmh", "mm"), "METRICWX": ("ms", "mm")}


def report_units(config_dict):
    """(wind, rain) in the page's names, as the station's reports show them:
    [StdReport][[Defaults]][[[Units]]][[[[Groups]]]] group_speed / group_rain,
    else [StdReport][[Defaults]] unit_system (WeeWX 5), else the database's
    unit system ([StdConvert] target_unit), else mph and mm."""
    wind = rain = None
    defaults = {}
    try:
        defaults = config_dict["StdReport"]["Defaults"]
        groups = defaults["Units"]["Groups"]
        wind = _WIND.get(str(groups.get("group_speed", "")))
        rain = _RAIN.get(str(groups.get("group_rain", "")))
    except (KeyError, TypeError, AttributeError):
        pass
    system = str(getattr(defaults, "get", lambda k, d=None: d)("unit_system", "") or "").upper()
    if system not in _SYSTEM:
        system = str(config_dict.get("StdConvert", {}).get("target_unit", "")).upper()
    w, r = _SYSTEM.get(system, ("mph", "mm"))
    return wind or w, rain or r


def choose_unit(value, allowed, auto):
    v = str(value or "auto").strip().lower().replace("/", "").replace(" ", "")
    v = {"kph": "kmh", "kts": "kt", "knots": "kt", "mps": "ms", "beaufort": "bf", "inch": "in"}.get(v, v)
    return v if v in allowed else auto


def to_ms(value, us_units):
    """A LOOP packet's wind speed in m/s (None stays None)."""
    if value is None:
        return None
    if weewx is None:
        return float(value)
    from weewx import units          # not 'import weewx.units': that would make weewx local here
    unit, group = units.getStandardUnitType(us_units, "windSpeed")
    return units.convert(units.ValueTuple(float(value), unit, group), "meter_per_second")[0]


# ----------------------------------------------------------------------------- the web folder

def web_files_excluded(page=True, widget=True):
    """The web files left out by the installer's choices: the generic page
    (index.html) and the generic widget's embed script (embed.js), not
    needed when the radar is in Seasons or Belchertown. widget.html and the
    page's scripts are always copied: the skins' own pages use them."""
    out = set()
    if not page:
        out.add("index.html")
    if not widget:
        out.add("embed.js")
    return out


def copy_tree(source_dir, dest_dir, say=None, exclude=()):
    """Copies the web files from source_dir to dest_dir, robustly.

    A file or folder that can't be written (permissions, a full disk) does
    not stop the copy: every other file is still copied, and the ones that
    failed are returned. Copied files get the time of the copy, not the
    release's dates (shutil.copy, not copy2), so WeeWX's FTP upload -- which
    sends only files changed since its last run -- sends them on. Symlinks
    are skipped. jsondata/ (the service's own output) is never touched.
    exclude: top-level file names not to copy (see web_files_excluded).
    A file already in dest_dir is never deleted.

    Returns (copied, failed): relative paths ('/'-separated), and
    [(relative path, OSError)]."""
    copied, failed = [], []
    for root, dirs, files in os.walk(source_dir):
        dirs[:] = sorted(d for d in dirs if d != "jsondata")
        rel_root = os.path.relpath(root, source_dir)
        dest_root = os.path.join(dest_dir, rel_root) if rel_root != "." else dest_dir
        try:
            os.makedirs(dest_root, exist_ok=True)
        except OSError as e:
            failed.append(("" if rel_root == "." else rel_root.replace(os.sep, "/") + "/", e))
            dirs[:] = []          # nothing below it can be written either
            continue
        for name in sorted(files):
            src = os.path.join(root, name)
            if os.path.islink(src) or name == "VERSION" or (rel_root == "." and name in exclude):
                continue
            rel = (name if rel_root == "." else os.path.join(rel_root, name)).replace(os.sep, "/")
            try:
                shutil.copy(src, os.path.join(dest_root, name))
            except OSError as e:
                failed.append((rel, e))
                continue
            copied.append(rel)
    if not failed:
        # the stamp the service compares with its own VERSION; written last,
        # so a copy that failed part-way is tried again next time
        try:
            with open(os.path.join(dest_dir, "VERSION"), "w") as fh:
                fh.write(VERSION + "\n")
        except OSError as e:
            failed.append(("VERSION", e))
    if say:
        say("copied %d radar web files to %s" % (len(copied), dest_dir))
        for rel, e in failed[:15]:
            say("  could not write %s (%s)" % (rel, getattr(e, "strerror", None) or e))
        if len(failed) > 15:
            say("  ... and %d more" % (len(failed) - 15))
    return copied, failed


# the files without which the page can't work: checked as well as VERSION
KEY_FILES = ("index.html", "widget.html", "embed.js", "js/weewx-radar.js", "js/radar-page.js", "css/radar-page.css",
             "js/leaflet-1.9.4/leaflet.js", "js/borders.json", "lang/strings.json")


def web_needs_copy(dest_dir, exclude=()):
    """Why the web folder should be copied again, or '' if it is up to date."""
    try:
        with open(os.path.join(dest_dir, "VERSION")) as fh:
            have = fh.read().strip()
    except OSError:
        return "no VERSION file"
    if have != VERSION:
        return "version %s, this is %s" % (have, VERSION)
    missing = [f for f in KEY_FILES if f not in exclude and not os.path.isfile(os.path.join(dest_dir, f))]
    return ("missing " + ", ".join(missing)) if missing else ""


def resolve_paths(config_dict, own):
    """(web folder, web master copy) as absolute paths."""
    weewx_root = config_dict.get("WEEWX_ROOT", ".")
    std = config_dict.get("StdReport", {})
    html_root = std.get("HTML_ROOT", "public_html")
    if not os.path.isabs(html_root):
        html_root = os.path.join(weewx_root, html_root)
    folder = str(own.get("web_folder", "radar")).strip().strip("/")
    web = os.path.join(html_root, folder) if folder else html_root
    skin_root = std.get("SKIN_ROOT", "skins")
    if not os.path.isabs(skin_root):
        skin_root = os.path.join(weewx_root, skin_root)
    return os.path.abspath(web), os.path.abspath(os.path.join(skin_root, "Radar", "web"))


# ----------------------------------------------------------------------------- the service

def to_bool(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on", "y")


def write_json(path, doc):
    """Writes doc atomically (a temporary file renamed into place), readable
    by the web server. Returns True on success."""
    try:
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".radar-", suffix=".tmp", dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
        return True
    except OSError as e:
        log.error("radar: cannot write %s: %s", path, e)
        return False


class RadarService(StdService):
    """Writes the radar's JSON files (radar.json, places.json, station.json)."""

    def __init__(self, engine, config_dict):
        super().__init__(engine, config_dict)
        own = config_dict.get(SECTION, {})
        self.enabled = to_bool(own.get("enable", True))
        self._stop = threading.Event()
        if not self.enabled:
            log.info("radar: [%s] enable is not true; not running", SECTION)
            return

        def num(key, default, lo, hi=None):
            try:
                v = max(lo, type(default)(own.get(key, default)))
            except (TypeError, ValueError):
                v = default
            return min(hi, v) if hi is not None else v

        self.web_dir, self.web_source = resolve_paths(config_dict, own)
        self.sync_web = to_bool(own.get("sync_web", True))
        self.page = to_bool(own.get("page", True))
        self.exclude = web_files_excluded(self.page, to_bool(own.get("widget", True)))
        jsondata = os.path.join(self.web_dir, "jsondata")
        self.json_file = os.path.join(jsondata, "radar.json")
        self.places_file = os.path.join(jsondata, "places.json")
        self.station_file = os.path.join(jsondata, "station.json")
        self.places_at = 0
        self.places_km = num("places_km", 700.0, 50.0, 3000.0)
        self.places_rings = parse_rings(own.get("places_rings"))
        self.poll_interval = num("poll_interval", 300, 120)

        lat, lon = engine.stn_info.latitude_f, engine.stn_info.longitude_f
        auto_wind, auto_rain = report_units(config_dict)
        station = getattr(engine.stn_info, "location", None) or config_dict.get("Station", {}).get("location", "")
        if isinstance(station, (list, tuple)):          # configobj splits a location with a comma
            station = ", ".join(station)
        self.station_wind = to_bool(own.get("station_wind", True))
        self.wind_interval = num("wind_interval", 60, 10)
        map_opts = {
            "lat": round(float(lat), 4), "lon": round(float(lon), 4), "station": str(station or ""),
            "map_brightness": num("map_brightness", 1.0, 0.3, 3.0),
            "units": {"wind": choose_unit(own.get("wind_unit"), WIND_UNITS, auto_wind),
                      "rain": choose_unit(own.get("rain_unit"), RAIN_UNITS, auto_rain)},
            "language": str(own.get("language", "auto") or "auto").strip(),
            "station_wind": self.station_wind,
            "place_names_max": num("place_names_max", 70, 0, 300),
            "page": self.page,                  # the widget links to the standalone page
        }
        self.radar = Radar(str(own.get("server", DEFAULT_SERVER)).strip() or DEFAULT_SERVER, lat, lon,
                           rain_dbz=num("rain_dbz", 15, 0), timeout=num("timeout", 20, 5),
                           colour_scheme=num("colour_scheme", 2, 0, 255),
                           carto_key=str(own.get("carto_key", "") or "").strip(), map_opts=map_opts)
        self._wind = {"at": 0, "gust": None}
        self.station_now = None        # the last station.json, also put in radar.json
        self.wind_file = os.path.join(jsondata, "wind.json")
        self.wind_model = to_bool(own.get("wind_model", True))
        self.wind_every = num("wind_model_every", WIND_MODEL_EVERY_S, 900)
        self.wind_km = num("wind_model_km", float(WIND_KM), 200.0, 3000.0)
        self.wind_grid = int(num("wind_model_grid", WIND_GRID, 5, 25))
        self.wind_next = 0
        self.wind_status = None        # the last fetch: in radar.json, shown in the map's wind key
        if self.station_wind:
            self.bind(weewx.NEW_LOOP_PACKET, self.new_loop_packet)
        self._thread = threading.Thread(target=self._run, name="weewx-radar", daemon=True)
        self._thread.start()
        log.info("radar %s: LibreWXR %s, writing %s, checking every %ss",
                 VERSION, self.radar.server, os.path.dirname(self.json_file), self.poll_interval)

    def shutDown(self):
        self._stop.set()

    # -- the station's own wind, for the arrow through the pin
    def new_loop_packet(self, event):
        try:
            p = event.packet
            units = p.get("usUnits")
            speed = to_ms(p.get("windSpeed"), units)
            gust = to_ms(p.get("windGust"), units)
            w = self._wind
            # the strongest gust since the last write, so a short gust isn't missed
            for g in (gust, speed):
                if g is not None and (w["gust"] is None or g > w["gust"]):
                    w["gust"] = g
            now = time.time()
            if speed is None or now - w["at"] < self.wind_interval:
                return
            d = p.get("windDir")
            doc = {"generated": int(now), "dateTime": int(p.get("dateTime") or now), "units": "m/s",
                   "speed": round(speed, 2), "gust": round(max(w["gust"] or speed, speed), 2),
                   "dir": round(float(d)) if d is not None else None}
            w["at"], w["gust"] = now, None
            self.station_now = doc
            write_json(self.station_file, doc)
        except Exception as e:        # never take WeeWX down
            if not self._wind.get("warned"):
                self._wind["warned"] = True
                log.warning("radar: station wind not written: %s", e)

    def _run(self):
        self._sync_web()
        while not self._stop.is_set():
            self._places()
            self._model_wind()
            try:
                doc = dict(self.radar.update())
                if self.station_now:
                    doc["station_now"] = self.station_now      # a second way to the station's wind
                if self.wind_model:
                    # the station fetches the model's wind: browsers wait for wind.json, never ask
                    # Open-Meteo themselves (they would share, and use up, the station's allowance)
                    doc["wind_model"] = self.wind_status or {"ok": None}
                write_json(self.json_file, doc)
            except Exception as e:  # never take WeeWX down
                log.exception("radar: update failed: %s", e)
            self._stop.wait(self.poll_interval)

    def _sync_web(self):
        """Copies the web files again if the web folder is out of date."""
        if not self.sync_web:
            return
        try:
            if not os.path.isdir(self.web_source):
                log.debug("radar: no web master copy at %s; web folder not checked", self.web_source)
                return
            why = web_needs_copy(self.web_dir, self.exclude)
            if not why:
                return
            log.info("radar: web folder %s needs the files (%s): copying", self.web_dir, why)
            _, failed = copy_tree(self.web_source, self.web_dir, say=log.info, exclude=self.exclude)
            if failed:
                log.error("radar: %d web file(s) could not be written to %s; "
                          "check that weewxd's user owns it (chown -R)", len(failed), self.web_dir)
        except Exception as e:
            log.exception("radar: web folder check failed: %s", e)

    def _model_wind(self):
        """wind.json, every wind_model_every seconds (and at start)."""
        now = time.time()
        if not self.wind_model or now < self.wind_next:
            return
        try:
            doc = wind_document(self.radar.lat, self.radar.lon, km=self.wind_km, n=self.wind_grid,
                                timeout=self.radar.timeout, now=now)
            write_json(self.wind_file, doc)
            self.wind_next = now + self.wind_every
            self.wind_status = {"ok": True, "at": int(now), "next": int(self.wind_next)}
        except Exception as e:
            why = describe_error(e, "Open-Meteo")
            self.wind_next = now + retry_after(why)
            self.wind_status = {"ok": False, "error": why, "at": int(now), "next": int(self.wind_next)}
            log.warning("radar: model wind from Open-Meteo not read (%s); trying again in %d min",
                        why, (self.wind_next - now) // 60)

    def _places(self):
        """places.json, once a day (and at start)."""
        now = time.time()
        if now - self.places_at < PLACES_EVERY_S:
            return
        self.places_at = now
        try:
            write_json(self.places_file, places_document(self.radar.lat, self.radar.lon, now=now,
                                                         km=self.places_km, rings=self.places_rings))
        except Exception as e:
            log.warning("radar: place names not written (%s): the maps use CARTO's labels", e)


# ----------------------------------------------------------------------------- command line

def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Print the radar.json document weewx-radar would write.")
    p.add_argument("--lat", type=float, required=True)
    p.add_argument("--lon", type=float, required=True)
    p.add_argument("--server", default=DEFAULT_SERVER)
    p.add_argument("--rain-dbz", type=float, default=15)
    p.add_argument("--places", action="store_true", help="print a summary of places.json instead")
    p.add_argument("--wind", action="store_true", help="fetch the model wind from Open-Meteo, as the service does")
    p.add_argument("--version", action="version", version=VERSION)
    args = p.parse_args(argv)
    if args.wind:
        try:
            d = wind_document(args.lat, args.lon)
            sp = [math.hypot(u, v) for u, v in d["uv"]]
            print("Open-Meteo answered: %d points, model time %s, wind %.1f to %.1f m/s"
                  % (len(sp), d["model_time"], min(sp), max(sp)))
        except Exception as e:
            print("Open-Meteo did not answer: %s" % describe_error(e, "Open-Meteo"))
            raise SystemExit(1)
        return
    if args.places:
        d = places_document(args.lat, args.lon)
        print(len(d["places"]), "places;", ", ".join(x[0] for x in d["places"][:12]))
        return
    logging.basicConfig(level=logging.INFO)
    doc = Radar(args.server, args.lat, args.lon, rain_dbz=args.rain_dbz,
                map_opts={"lat": args.lat, "lon": args.lon}).update()
    print(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main()
