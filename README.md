# weewx-radar

**Version 1.0.0β** (1.0.0-beta) · WeeWX 5 extension · GPLv3

A live rain radar for any WeeWX site, with a Windy-like look:

- **A radar page** (`radar/index.html`). It has radar for the last two hours plus LibreWXR's 60-minute nowcast, satellite, motion arrows, storm cells, lightning, warnings, radar coverage and animated wind. It also has a colour-scheme menu, a map brightness slider and a units menu.
- **A widget** for any skin: two lines of HTML. It has three views:
  - map, the default: plays once, then rests on the latest radar; a click opens the page
  - strip: a live map with the timeline and credits
  - nowcast: minutes to rain or until dry, the last and next hour as bars, and the nearest rain
- **Hooks for Seasons and Belchertown**, set up by the installer when you say yes. The widget goes on the skin's front page. A click opens a radar page built by the skin itself, with its own header, menu, footer, fonts and colours.
- **The radar page takes the look of the skin it is opened from.** It has a Seasons look, a Belchertown look (light and dark) and a DivumWX look; standalone, it has a plain look of its own. The map is the same in every skin.
- **A service** that reads the radar at your station every 5 minutes. It writes the nowcast and the map's settings as small JSON files beside the page.

The radar comes from [LibreWXR](https://github.com/JoshuaKimsey/LibreWXR) by Joshua Kimsey: national radar services worldwide, served free and with open CORS. Visitors' browsers fetch the tiles directly. Your station only reads a few small images.

It grew out of the radar built for the DivumWX-3 skin. It has the same look, the same credits and the same lessons learned.

## Requirements

- WeeWX 5.0 or later (Python 3.7+)
- Pillow, the Python imaging library, which WeeWX already uses for its plots. Only the nowcast at the station needs it; the maps work without it.
- Optional: a free [CARTO basemaps key](https://carto.com/basemaps/apikey), for CARTO's map and the extension's own place names. Without one, the map is OpenStreetMap's, greyed to match.

## Install

```sh
weectl extension install https://github.com/Millardiang/weewx-radar/releases/download/v1.0.0-beta/weewx-radar-1.0.0-beta.zip
# or a downloaded zip:   weectl extension install weewx-radar-1.0.0-beta.zip
sudo systemctl restart weewx
```

(Use `sudo weectl ...` for a package install, where `/etc/weewx` belongs to root.)

The installer asks a few questions. **Enter keeps the value in brackets**: the default on a first install, your current value later.

| Question | Default |
|---|---|
| LibreWXR server | `https://api.librewxr.net` (or your own LibreWXR) |
| Radar colour scheme, 0–14 (the list is printed) | 2, Universal Blue |
| CARTO basemaps key | blank = OpenStreetMap. A stored key is **never shown**: Enter keeps it, `none` removes it. |
| Install the standalone radar page? | y |
| Install the generic widget (embed.js)? | y |
| Show the radar in the Seasons report `[[...]]`? | y (asked for each report using Seasons) |
| Use the radar widget as the radar of the Belchertown report `[[...]]`? | y, or n if you have your own `radar_html` (asked for each report using Belchertown) |

To keep every current value without questions:

```sh
weectl extension install weewx-radar-1.0.0-beta.zip -- --no-prompt
```

If you used DivumWX-3's own radar (`[DivumWXRadar]`), the first install takes over its server, colours, CARTO key and map brightness.

### What goes where

| What | Where |
|---|---|
| Service | `bin/user/weewx_radar.py` (`user.weewx_radar.RadarService`, added to `report_services`) |
| Place names | `bin/user/weewx_radar_places.tsv.gz` (GeoNames towns of 2000+ people) |
| Web files, master copy | `skins/Radar/web/` |
| Web files, served | `HTML_ROOT/radar/`: `index.html`, `widget.html`, `embed.js`, `js/`, `lang/`, `VERSION` |
| Written by the service | `HTML_ROOT/radar/jsondata/`: `radar.json` (every 5 min), `places.json` (daily), `station.json` (every minute) |

The installer copies the web files and **carries on past any file it can't write**, then lists those with the fix. The copies get the install time, so WeeWX's FTP upload sends them; it skips files older than its last run. When weewxd starts, the service checks `radar/VERSION` and copies the files again if the version differs or a key file is missing (`sync_web`). So an update, or an install that couldn't write there, is put right by weewxd itself.

If your site is uploaded by FTP or rsync, `HTML_ROOT/radar/` goes with the rest of `HTML_ROOT`, and the JSON files go on each report cycle.

## Using it

### The radar page
`<your site>/radar/index.html`, in a plain look of its own, light or dark with the visitor's system. It fills the window, also inside an iframe.

Two parameters put it inside another skin:
- `?skin=seasons`, `belchertown` or `divumwx` gives it that skin's fonts, colours, corners and buttons.
- `?embed=1` drops its title line and makes its background see-through, for an iframe in a skin's page.

The installer uses both for the Seasons and Belchertown pages.

### Any skin: the generic widget

```html
<div data-weewx-radar style="height:300px"></div>
<script src="radar/embed.js" async></script>
```

The `src` is the path from your page to the radar folder. Options are attributes of the element:

| Attribute | Values |
|---|---|
| `data-view` | `map` (default), `strip`, `nowcast` |
| `data-height` | px, if the element has no height of its own (300) |
| `data-theme` | `light`, `dark`, `auto`. By default the widget follows the page's `<body class="dark/light">`, else the visitor's system. |
| `data-page` | the page a click opens, from the radar folder (e.g. `../radar.html`): a radar page of your skin's own (see below). Default: `index.html` |
| `data-skin` | `seasons`, `belchertown`, `divumwx`: the look of `index.html` when it opens without `data-page` |
| `data-lang`, `data-wind`, `data-rain`, `data-zoom` | as the URL parameters below |

Or use an iframe directly: `<iframe src="radar/widget.html?view=nowcast" style="width:100%;height:180px;border:0"></iframe>`.

### A radar page of your skin's own (any skin)
To have the radar open inside your skin's own layout:
1. Make a page in your skin with an iframe of `radar/index.html?embed=1` (add `&skin=...` if one of the looks fits).
2. Give the widget `data-page="../yourpage.html"`.

The Seasons and Belchertown pages below are examples of this.

### Seasons
- **The Radar box:** the installer wraps the skin's `radar.inc` in a guarded block, keeping a copy of the original as `radar.inc.before-weewx-radar`. The block shows the widget in the Radar box, and makes the box's title a link to the radar page.
- **The radar page:** it writes `radar.html.tmpl` into the Seasons skin, for `radar.html`. This is a Seasons page: the title bar, "❰ Current Conditions" and the station's identifier at the foot, with the radar in Seasons' Open Sans, blue and grey. A click on the widget opens it.
- **weewx.conf:** both are switched on there; `skin.conf` is unchanged.

```ini
[StdReport]
    [[SeasonsReport]]
        [[[Extras]]]
            weewx_radar_widget = radar/widget.html?theme=light&skin=seasons&page=../radar.html
            weewx_radar_page = radar/index.html?embed=1&skin=seasons&font=../font/OpenSans.woff2
            weewx_radar_link = radar.html
        [[[CheetahGenerator]]]
            [[[[ToDate]]]]
                [[[[[weewx_radar]]]]]
                    template = radar.html.tmpl
```

Other reports using Seasons show their own radar as before. A WeeWX upgrade that replaces the Seasons skin removes the block and the page template; run the installer again to put them back. The installer never overwrites a `radar.html.tmpl` of your own: it only rewrites files whose first line is `## weewx-radar page`.

### Belchertown
- **The home page's radar:** the installer sets Belchertown's `radar_html` to the widget, at Belchertown's `radar_height`. If you had your own `radar_html` and said yes, yours is kept in `[Radar] belchertown_radar_html`, and saying no later puts it back.
- **The radar page:** it makes a Belchertown page of its own, as Belchertown's documentation describes ("A page of your own"). The template is `radar/index.html.tmpl` in the skin, built through `[[[CheetahGenerator]]]` in weewx.conf. If Belchertown's site is the radar's own folder's parent, the page goes in `radar-map/` instead. It has the skin's header, menu, page header and footer, with the radar in Roboto and Belchertown's blue, following its light/dark switch.
- **The menu:** it adds **Radar** to Belchertown's menu in `menu.inc`, after any links of your own. The link is guarded, so it goes when weewx-radar is uninstalled.
- A click on the widget opens the radar page.

### URL parameters (page and widget)
`?lang=de` · `?wind=mph|kmh|kt|ms|bf` · `?rain=mm|in` · `?theme=light|dark|auto` · `?zoom=8` · `?scheme=14` · `?skin=seasons|belchertown|divumwx` · page only: `?embed=1` · widget only: `?view=map|strip|nowcast`, `?page=URL`

### Visitor settings
The page's Colours menu, Map brightness slider and Units menu are remembered in the visitor's browser (`localStorage`). Every widget on the same site follows them at once.

## Settings: `[Radar]` in weewx.conf

| Key | Default | Meaning |
|---|---|---|
| `enable` | true | false: the service does nothing |
| `server` | https://api.librewxr.net | the public LibreWXR server, or your own |
| `poll_interval` | 300 | seconds between checks for a new frame (minimum 120; LibreWXR adds one every 10 min) |
| `rain_dbz` | 15 | this strong or more at the station counts as rain (15 dBZ ≈ 0.3 mm/h) |
| `colour_scheme` | 2 | LibreWXR's colour scheme 0–14 (2 Universal Blue, 14 Windy) |
| `carto_key` | (empty) | CARTO basemaps key. It goes to visitors' browsers in the tile addresses, so restrict it to your site's host in CARTO's dashboard. |
| `map_brightness` | 1 | the base map's brightness, 0.3–3 |
| `timeout` | 20 | seconds per request |
| `web_folder` | radar | below HTML_ROOT ('' for HTML_ROOT itself) |
| `page` | true | install the standalone page |
| `widget` | true | install embed.js (widget.html is always there, for the hooks) |
| `sync_web` | true | weewxd copies the web files again when their version differs |
| `station_wind` | true | write station.json: your station's wind, as an arrow through the map's pin |
| `wind_interval` | 60 | seconds between station.json writes (the strongest gust in between is kept) |
| `wind_unit` | auto | mph, kmh, kt, ms, bf; auto: your reports' own units |
| `rain_unit` | auto | mm, in; auto: your reports' own units |
| `language` | auto | en, de, fr, … (32 languages); auto: the visitor's browser |
| `places_km` | 700 | place names within this distance |
| `places_rings` | 150:0, 350:5000, 700:15000 | up to km : smallest population (all towns near, larger ones farther out) |
| `place_names_max` | 70 | most names drawn at once on the page (the widget draws 30) |

### Try it without WeeWX

```sh
python3 bin/user/weewx_radar.py --lat 51.94 --lon -0.987      # prints radar.json
python3 bin/user/weewx_radar.py --lat 51.94 --lon -0.987 --places
```

## The look

These choices come from many rounds on a live site, so please keep them:

- **One Windy-like look in both themes.** It is a slate ground (`#626a78`) with CARTO's dark map at opacity `min(1, 0.45 / brightness)` and `brightness(1.6)`. Without a key, OpenStreetMap is used with `grayscale(1) invert(1) brightness(0.78 × b) contrast(0.85)`.
- **White coastlines and borders** above the radar (Natural Earth 1:10m). UK map units are drawn dashed.
- **Place names in Arial, weight 400, white with a thin dark outline**, about as dense as Windy's. CARTO's own labels are blurry and too bold.
- **Each layer in its own colours, with a key that has the values written on it.** The radar key uses LibreWXR's own colour table with mm/h or in/h; the wind key is in the visitor's units.
- **Wind as on Windy, on by default.** Windy's speed colours are a wash under the radar, with white streaks at 0.1 px per frame per m/s. The key shows the model's wind at the station beside the station's own.
- **Warnings coloured by their own level** (yellow, amber/orange, red, MeteoAlarm's awareness level), else by CAP severity.
- **The widget's map view is just the map**: no timeline, no credits bar. The credits are the hover tip's last line. The strip view and the page show the full credits.
- **New radar arrives by itself.** The frame list is checked every 2 minutes while the map can be seen, at once when `radar.json` reports a newer frame, and when the page comes back into view.

## Data sources, licences and credits

Every map credits its sources; the page and the strip show them in full.

| Source | Used for | Terms |
|---|---|---|
| [LibreWXR](https://github.com/JoshuaKimsey/LibreWXR) by Joshua Kimsey | radar, nowcast, satellite, alerts, coverage, storm cells, lightning, motion arrows | server AGPL-3.0-or-later; public server's data CC BY 4.0. Only its HTTP API is called; no LibreWXR code is included. The radar key copies the colour values of LibreWXR's `color_table.csv` so it matches the tiles. |
| national radar services, NOAA RRQPE, ECMWF IFS (via LibreWXR) | the radar data and nowcast | as LibreWXR credits them |
| [Open-Meteo](https://open-meteo.com) | 10 m wind (LibreWXR has none) | CC BY 4.0; the free API is for non-commercial use |
| [CARTO basemaps](https://carto.com/attributions) | base map, with a key | CARTO's terms; a key is needed since 25 September 2026 |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | base map without a key | ODbL, © OpenStreetMap contributors |
| [Natural Earth](https://www.naturalearthdata.com) | coastlines and borders | public domain |
| [GeoNames](https://www.geonames.org) | place names | CC BY 4.0 |
| NOAA GMGSI (via LibreWXR) | satellite | US government |
| NOAA GOES GLM (via LibreWXR) | lightning (the Americas and Atlantic) | US government |
| [Leaflet](https://leafletjs.com) 1.9.4 | map library, included | BSD-2 |

## Updating

Install the new zip the same way. Your settings are kept, and the questions offer your current values. The service re-copies the web files when it next starts, and the installer does too.

## Uninstalling

```sh
weectl extension uninstall weewx-radar
```

This removes the service, its files and `[Radar]`. It also removes the Seasons and Belchertown keys and radar pages from `[[SeasonsReport]]` and `[[Belchertown]]`. Seasons shows its own radar again, and Belchertown's menu loses the Radar link. The guarded blocks in `radar.inc` and `menu.inc` stay and do nothing, and so do the page templates. Three things are left for you:

- `HTML_ROOT/radar/`: delete it if you like.
- Belchertown's `radar_html`: set it back yourself. Your old one, if any, is in the backup of weewx.conf the uninstaller saves.
- A Seasons or Belchertown report with another name: delete its `weewx_radar_...` keys and its `[[[[[weewx_radar]]]]]` page.

## Troubleshooting

- **The map is blank or says "Radar unavailable (js/leaflet-1.9.4/leaflet.js)".** The web files did not reach the web server. Check that `radar/js/leaflet-1.9.4/` and `radar/js/borders.json` are there, and on the remote host if you upload by FTP. Restarting weewxd copies missing files (`sync_web`).
- **"Radar unavailable (jsondata/radar.json)".** The service has not written yet, or isn't running. Check the log for `radar 1.0.0-beta: LibreWXR ...`.
- **The nowcast says "Pillow (PIL) is not installed".** Install Pillow in the Python that runs weewxd.
- **The installer listed files it could not write.** Usually they belong to another user from an earlier `sudo` install. Re-run with sudo, or `sudo chown -R` the folder. Or leave it: weewxd copies them at start if its user can write there.
- **CARTO tiles are refused.** Check the key, and that its allowed hosts include your site.

## Development

```sh
for t in tests/test_*.py; do python3 $t || break; done     # test_install.py needs WeeWX importable
python3 harness/radar_harness.py --out /tmp/wr-shots       # browser test with mocks; needs playwright + pillow
python3 tools/check_version.py                             # versions agree, install.py lists every web file
python3 tools/build_release.py                             # dist/weewx-radar-<version>.zip
```

`tools/build_places.py` and `tools/build_borders.py` rebuild the place names (GeoNames) and the borders (Natural Earth).

The translations (`skins/Radar/web/lang/strings.json`, 32 languages) were written by Claude and are worth a native speaker's check, especially br, gd, ta and ur.

## Authors

Ian Millard, Sean Balfour. Licensed under the GNU GPL v3 (LICENSE).
