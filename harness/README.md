# Browser test harness

`radar_harness.py` builds a test site from this repo: `radar/` holds the web files, with `jsondata/` written by the service's own functions. It adds three host pages: a generic page using `embed.js`, a Seasons-like page and a Belchertown-like dark page. Then it opens them in Chromium with every outside service mocked: LibreWXR's frame list and tiles, alerts, CARTO, OpenStreetMap and Open-Meteo. It checks:

- the page: timeline, keys, units menu, colours menu, warnings, wind, the station's arrow, credits, CARTO key and own place names, German words, the dark theme
- the widget's three views, and Belchertown's theme switch
- the messages shown when Leaflet or `radar.json` is missing

It saves screenshots along the way.

```sh
pip install playwright pillow && playwright install chromium
python3 harness/radar_harness.py --out /tmp/wr-shots            # or --chrome /usr/bin/google-chrome
```

The mocks draw a rain band moving east past the station (Steeple Claydon, 51.94 N, 0.987 W), and a Yellow wind warning over it. Real-service looks can only be judged on a live site.
