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
- `index.html`, the radar page (from `modalLibreRadar.html` 1.7.0), standalone or in an iframe:
  - every layer, key, timeline, warning and credit as before;
  - new Units menu (wind and rain rate), remembered like Colours and Map;
  - station name in the title; `?embed=1` drops the title line.
- `widget.html`, new, from the DivumWX card (`cardWindyRadar.js` 2.7.0):
  - `map` view: just the map, played once, credits in the hover tip, a click opens the page;
  - `strip` view: live map, timeline and credits;
  - `nowcast` view: minutes to rain or until dry, the last and next hour as bars in the radar's colours, the nearest rain.
- `embed.js`, new: `<div data-weewx-radar>` plus one script tag puts the widget in any page.
- `js/weewx-radar.js`, the map code shared by page and widget. It was copied twice in DivumWX; now the two differ only by a profile of sizes.
- Theme: `?theme=`, else the surrounding page's `body.dark` / `body.light` (Belchertown, DivumWX), else the visitor's system.
- Words: `lang/strings.json` holds DivumWX's 46 radar phrases plus 8 new ones (Dry, Peak, at, Now, Max, None, Units, Open the larger radar map) in 32 languages. The language comes from `?lang=`, then `[Radar] language`, then the browser. Credits stay in English.
- Fixed: CARTO's label tiles are no longer fetched for a moment before `places.json` arrives.
- If something is missing, the map says which file: `js/leaflet-1.9.4/leaflet.js` or `jsondata/radar.json`.

### The radar page in the skin's own look
- When the widget is clicked, the radar page now opens in the look of the skin it came from, not DivumWX's.
- **Seasons:** the installer writes a Seasons page, `radar.html` (from `radar.html.tmpl`): Seasons' title bar, "❰ Current Conditions", Open Sans, blue `#4282b4`, grey borders, square corners, and underlined choices like its day/week/month/year buttons. The Radar box's title links to it.
- **Belchertown:** the installer writes a page of Belchertown's own, `radar/` (or `radar-map/`), as Belchertown's documentation describes: its header, menu, page header and footer; Roboto, `#337ab7`, light and dark. It also adds **Radar** to Belchertown's menu (`menu.inc`, guarded so uninstalling hides it).
- Both pages are built by the skin's own report, through `[[[CheetahGenerator]]]` in weewx.conf, with `skin.conf` unchanged. Uninstalling removes them. Templates of the owner's own are never overwritten.
- `index.html` takes `?skin=seasons|belchertown|divumwx` for that skin's fonts, colours, corners and buttons, and `?embed=1` for a see-through background inside a skin's page. Without `?skin`, it has a plain look of its own, light or dark. DivumWX's look stays as `?skin=divumwx`.
- The widget takes `?page=` (the page a click opens) and `?skin=`; `embed.js` takes `data-page` and `data-skin`.
- In the dark looks, the menus and slider are dark too.

### Tests and tools
- `tests/test_service.py`, `test_places.py`: ported.
- `tests/test_service_extras.py`, `test_install.py`: new.
- `harness/radar_harness.py`: a browser test with every outside service mocked. It saves screenshots.
- `tools/check_version.py`: checks that versions agree and that `install.py` lists every web file.
- `tools/build_release.py`: builds the installable zip.
- `tools/build_places.py`, `build_borders.py`: ported.
