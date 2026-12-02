# Changelog

## 1.0.0β (1.0.0-beta), 2026-12-01

First release of weewx-radar. It is the LibreWXR radar from DivumWX-3 (3.0.0β), made into a standalone WeeWX 5 extension for any skin.

### The extension
- `weectl extension install` / `uninstall`, named `weewx-radar`. It adds `user.weewx_radar.RadarService` to `report_services`.
- Its own section, `[Radar]`, with DivumWX's keys and some new ones:
  - `web_folder`, `page`, `widget`, `sync_web`
  - `station_wind`, `wind_interval`
  - `wind_unit`, `rain_unit`, `language`
  - `places_km`, `places_rings`, `place_names_max` (the place list's rings and the number of names can now be set)

### Service (`bin/user/weewx_radar.py`, from `divumwx_librewxr.py` 1.5.0)
- Same nowcast as before: scheme-0 pixels, Marshall–Palmer, each past frame read once, the last good reading kept for 30 minutes.
- Files now go to `HTML_ROOT/radar/jsondata/`.
- `radar.json` now carries everything the page needs, so no skin files are needed: the station's position and name, units (`auto` from the reports' own units), language and the `page` flag.
- New `station.json`: the station's own wind in m/s from LOOP packets, about once a minute. It keeps the strongest gust since the last write. This replaces DivumWX's `loop.json`.
- Self-repairing web folder: at start, if `radar/VERSION` differs from the service's version or a key file is missing, the web files are copied again. weewxd's own user can often write where an installer run could not. This also covers updates.
- Place data renamed `weewx_radar_places.tsv.gz` (same GeoNames data).

### Installer (`install.py`)
- Asks for: LibreWXR server, colour scheme, CARTO key, the standalone page, the generic widget, and the radar in each Seasons and Belchertown report.
  - Enter keeps the current value.
  - A stored key is never shown: Enter keeps it, `none` removes it.
  - End of input gives the defaults; a wrong answer is asked again three times at most, so it never loops.
  - `-- --no-prompt` keeps everything.
- Takes over `[DivumWXRadar]`'s server, colours, key and brightness on a first install.
- Robust copy, as in DivumWX's installer:
  - carries on past files it can't write and lists them with the fix;
  - copies get the install time, so FTP sends them;
  - `VERSION` is written only after a complete copy.
- **Seasons:** wraps `radar.inc` in a block guarded by `$Extras.weewx_radar_widget`, keeping the original as `radar.inc.before-weewx-radar`. Uninstalling removes the key, so Seasons shows its own radar again.
- **Belchertown:** sets `radar_html` to the widget, at Belchertown's `radar_height`. A `radar_html` of your own is kept in `[Radar] belchertown_radar_html` and put back if you later say no.
- Warns when Pillow is missing.

### Web
- The radar page (from `modalLibreRadar.html` 1.7.0), now `js/radar-page.js` built into a skin's page, or `index.html` (the generic page):
  - every layer, key, timeline, warning and credit as before;
  - new Units menu (wind and rain rate), remembered like Colours and Map;
  - station name in the generic page's title.
- `widget.html`, new, from the DivumWX card (`cardWindyRadar.js` 2.7.0):
  - `map` view: just the map, played once, credits in the hover tip, a click opens the page;
  - `strip` view: live map, timeline and credits;
  - `nowcast` view: minutes to rain or until dry, the last and next hour as bars in the radar's colours, the nearest rain.
- `embed.js`, new: `<div data-weewx-radar>` plus one script tag puts the widget in any page.
- `js/weewx-radar.js`, the map code shared by page and widget. It was copied twice in DivumWX; now the two differ only by a profile of sizes.
- Theme: `?theme=`, else the page's own or surrounding page's `body.dark` / `body.light` (Belchertown), else the visitor's system; Seasons is always light.
- Words: `lang/strings.json` holds DivumWX's 46 radar phrases plus 8 new ones (Dry, Peak, at, Now, Max, None, Units, Open the larger radar map) in 32 languages. The language comes from `?lang=`, then `[Radar] language`, then the browser. Credits stay in English.
- Fixed: CARTO's label tiles are no longer fetched for a moment before `places.json` arrives.
- If something is missing, the map says which file: `js/leaflet-1.9.4/leaflet.js` or `jsondata/radar.json`.

### Installing for Seasons, Belchertown or any skin
- The installer asks: "Do you want to install in Seasons (y/n)" and "Do you want to install in Belchertown (y/n)".
  - Yes to a skin: that skin's widget and radar page.
  - No to both: the generic widget (`embed.js`) and the generic page (`index.html`).
  - These replace the earlier separate questions for the page, the widget and each report.
- **Seasons:**
  - The **widget** goes in Seasons' Radar box (`radar.inc`, guarded), in its font and colours, and the box's title links to the page.
  - The **radar page** `radar.html` is a real Seasons page: title bar, "❰ Current Conditions", a Seasons widget titled Radar, and Seasons' own underlined buttons (`button` / `button_selected`), highlight and border colours.
- **Belchertown:**
  - The **widget** is the home page's radar (`radar_html`), in Roboto and Belchertown's colours, light or dark.
  - The **radar page** (`radar/`, or `radar-map/`) is a page of Belchertown's own: header, menu, page header, footer, Belchertown's buttons (`btn` / `btn btn-primary`) and its light/dark switch.
  - **Radar** is added to its menu (`menu.inc`, guarded).
- **The skins' pages are no longer frames around a page of the radar's own.** The radar is built directly in the skin's page by the new `js/radar-page.js` with `css/radar-page.css` (layout only), so it takes the skin's fonts, colours and buttons. Both pages are built by the skin's own report through `[[[CheetahGenerator]]]` in weewx.conf, with `skin.conf` unchanged. Uninstalling, or answering n, removes them. Templates of the owner's own are never overwritten.
- **No DivumWX look anywhere:** its fonts (Lexend, IBM Plex Mono), colours, pill buttons, uppercase amber labels and navy wind label are gone, and `?skin=divumwx` is no more. The generic page and widget have a plain look of their own, light or dark. The map keeps its Windy-like look in every skin.

### Wind
- The map's wind has two kinds of source, both named in the key:
  - the model's wind: Open-Meteo, the colours and streaks;
  - the station's own wind: the arrow at the pin.
- **The station's own wind now has three sources, and the freshest is used:**
  - `station.json` (LOOP packets, every minute);
  - WeeWX's `$current` wind, put on the Seasons and Belchertown radar pages by their reports (`data-station-wind`);
  - a copy in `radar.json` (`station_now`).
- With none under 45 minutes old, the key shows "station —" instead of leaving it out, and the browser console names the sources and their age. Before, a stale or missing `station.json` made the station's wind vanish without a word.
- **Wind is off by default**, on the page and in the widget, to keep well within Open-Meteo's limits. A visitor can turn it on with the page's Wind button. That is never remembered: the page opens with wind off again next time, also when brought back with the Back button. With wind off, browsers make no Open-Meteo requests at all. The station's own wind (the arrow at the pin) always shows; it does not come from Open-Meteo.
- **The model's wind is now fetched by the station, not by every visitor.**
  - Before, each page and widget asked Open-Meteo for a 9 × 9 grid on every load and every pan to a new area. Open-Meteo counts each point as a call, so 81 calls a time soon hit its free limit (600 a minute, 5,000 an hour, 10,000 a day per IP), and the map showed "Wind unavailable (Open-Meteo) · HTTP 429".
  - Now the service fetches a 13 × 13 grid over ±900 km round the station once an hour (169 calls, about 4,000 a day) into `jsondata/wind.json`. Every page and widget draws from that file, with no Open-Meteo calls of their own.
  - New settings: `[Radar] wind_model`, `wind_model_every`, `wind_model_grid`, `wind_model_km`.
  - A failed fetch is retried after 15 minutes.
- Without a recent `wind.json` (before the first fetch, or an older service), the browser still asks Open-Meteo for its view. After an HTTP 429 it waits 30 minutes, remembered across reloads, instead of asking again on every load.
- **While the station fetches the wind, browsers never ask Open-Meteo themselves.** Open-Meteo counts its allowance per internet address, so a browser on the same connection as the station was using up the station's share. `radar.json` now carries the station's fetch status (`wind_model`), and the pages wait for `wind.json`.
- When the model's wind is unavailable, the key gives Open-Meteo's own reason (e.g. `station: Open-Meteo answered HTTP 429: Daily API request limit exceeded…`) and the time of the station's next try. When that try works, open pages pick the wind up within a minute.
- After a refusal the station waits as long as the limit lasts: 3 hours for the daily limit, 1 hour for the hourly, otherwise 15 minutes.
- `weewx_radar.py --wind` tests the fetch from the station and prints Open-Meteo's answer or its reason.
- Fixed: every HTTP error was reported as "LibreWXR answered…", including Open-Meteo's.

### Tests and tools
- `tests/test_service.py`, `test_places.py`: ported.
- `tests/test_service_extras.py`, `test_install.py`: new.
- `harness/radar_harness.py`: a browser test with every outside service mocked. It saves screenshots.
- `tools/check_version.py`: checks that versions agree and that `install.py` lists every web file.
- `tools/build_release.py`: builds the installable zip.
- `tools/build_places.py`, `build_borders.py`: ported.
