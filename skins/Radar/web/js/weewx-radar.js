/*
##############################################################################################
# weewx-radar.js version 1.0.0-beta
#  weewx-radar: the radar map shared by the radar page (index.html) and the
#  widget (widget.html)
#  Copyright (C) 2026 Ian Millard, Sean Balfour
#  GPLv3
##############################################################################################

Radar from LibreWXR (https://github.com/JoshuaKimsey/LibreWXR, by Joshua
Kimsey, AGPL-3.0-or-later; public server api.librewxr.net, data CC BY 4.0):
the browser reads LibreWXR's frame list and tiles itself; only its HTTP API
is used, no LibreWXR code. The station's position, the server, colours,
CARTO key, units and language come from jsondata/radar.json, written by
bin/user/weewx_radar.py.

The look follows Windy, in both themes: a slate ground (#626a78) with
CARTO's dark map over it (with a CARTO key; CARTO's raster tiles need one
since 25 September 2026) or OpenStreetMap greyed and inverted; white
coastlines and borders (Natural Earth 1:10m, public domain, js/borders.json
from tools/build_borders.py) above the radar; white place names in Arial
(GeoNames, CC BY 4.0, jsondata/places.json) as CARTO's label images are
blurry and too bold; wind from Open-Meteo (open-meteo.com, CC BY 4.0;
LibreWXR has none) as a wash of Windy's speed colours under the radar with
white streaks; the station's own wind as an arrow through the amber pin
(jsondata/station.json). Each layer has its own colours and a key with the
values written on it.

Map library: Leaflet 1.9.4 (BSD-2), js/leaflet-1.9.4/.

Wind is off when a page or widget opens; a visitor can turn it on for as long
as the page is open, but that is never remembered.
Visitor settings, remembered in the browser (localStorage) and followed by
every radar page and widget of the site: radarColourScheme,
radarMapBrightness, radarWindUnit, radarRainUnit. URL parameters win:
?lang= ?wind= (mph kmh kt ms bf) ?rain= (mm in) ?theme= (light dark auto).
The page around the map gives it its fonts and colours (the Seasons page,
the Belchertown page, or index.html); the map's look is the same in every skin.
*/
(function(){
  'use strict';
  if (window.WeewxRadar) return;

  var VERSION = '1.0.0-beta';
  var script = document.currentScript;
  // The web folder (where radar.json, lang/ and js/ are), from this script's own address.
  var BASE = script && script.src ? script.src.replace(/js\/weewx-radar\.js(\?.*)?$/, '') : './';
  var Q = new URLSearchParams(location.search);

  function stored(k){ try { return localStorage.getItem(k); } catch (e) { return null; } }
  function store(k, v){ try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {} }
  function esc(s){ return String(s).replace(/[&<>"']/g, function(c){ return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function pad2(n){ return (n < 10 ? '0' : '') + n; }
  function hhmm(sec){ var d = new Date(sec * 1000); return pad2(d.getHours()) + ':' + pad2(d.getMinutes()); }
  function getJSON(url){
    return fetch(url + (url.indexOf('?') < 0 ? '?' : '&') + '_=' + Date.now(), { cache: 'no-store' })
      .then(function(r){ if (!r.ok) { var e = new Error(url.replace(BASE, '') + ' HTTP ' + r.status); e.status = r.status; throw e; } return r.json(); });
  }
  function jsonData(name){ return getJSON(BASE + 'jsondata/' + name); }

  // ---------------------------------------------------------------- words
  // lang/strings.json: { code: { "English phrase": "translation" } }, the
  // codes of the 32 languages. The language: ?lang=, else
  // [Radar] language in radar.json, else the visitor's browser.
  var strings = null, lang = 'en';
  var LANG_ALIAS = { zh: 'cn', cs: 'cz', el: 'gr', nb: 'no', nn: 'no', ja: 'ja', 'en-us': 'en_US' };
  function pickLang(pref, have){
    var want = [];
    if (Q.get('lang')) want.push(Q.get('lang'));
    if (pref && pref !== 'auto') want.push(pref);
    (navigator.languages || [navigator.language || 'en']).forEach(function(l){ want.push(l); });
    for (var i = 0; i < want.length; i++) {
      var w = String(want[i]).replace('_', '-').toLowerCase();
      var cands = [LANG_ALIAS[w], w.replace('-', '_'), LANG_ALIAS[w.split('-')[0]], w.split('-')[0]];
      for (var k = 0; k < cands.length; k++) {
        var c = cands[k];
        if (!c) continue;
        for (var code in have) if (code.toLowerCase() === c.toLowerCase()) return code;
      }
    }
    return 'en';
  }
  function T(k){ var s = strings && strings[k]; return s || k; }
  function translatePage(root){
    (root || document).querySelectorAll('[data-i18n]').forEach(function(el){
      var k = el.getAttribute('data-i18n');
      if (!el.hasAttribute('data-i18n-key')) el.setAttribute('data-i18n-key', k || el.textContent.trim());
      el.textContent = T(el.getAttribute('data-i18n-key'));
    });
    (root || document).querySelectorAll('[data-i18n-attr]').forEach(function(el){
      el.getAttribute('data-i18n-attr').split(';').forEach(function(pair){
        var p = pair.split(':');
        if (p.length === 2) el.setAttribute(p[0].trim(), T(p[1].trim()));
      });
    });
  }
  // own: the page is weewx-radar's (index.html, widget.html), so its lang and
  // dir are set; in a skin's page they are the skin's, and only the radar's
  // own words (data-i18n) are translated.
  function loadWords(pref, own, root){
    return getJSON(BASE + 'lang/strings.json')
      .then(function(all){
        lang = pickLang(pref, all);
        strings = all[lang] || {};
        if (own) {
          document.documentElement.lang = lang.replace('_', '-').replace(/^cn$/, 'zh').replace(/^cz$/, 'cs').replace(/^gr$/, 'el');
          if (/^(ar|ur)$/.test(lang)) document.documentElement.dir = 'rtl';
        }
      })
      .catch(function(e){ console.warn('weewx-radar: words --', e.message); })
      .then(function(){ translatePage(root); });
  }

  // ---------------------------------------------------------------- units
  var WIND_NAME = { mph: 'mph', kmh: 'km/h', kt: 'kt', ms: 'm/s', bf: 'Bft' };
  var WIND_PER_MS = { mph: 2.236936, kmh: 3.6, kt: 1.943844, ms: 1 };
  var BFT = [0.3,1.5,3.3,5.4,7.9,10.7,13.8,17.1,20.7,24.4,28.4,32.6];
  var cfgUnits = { wind: 'mph', rain: 'mm' };
  function windUnit(){
    var u = Q.get('wind') || stored('radarWindUnit') || cfgUnits.wind;
    return WIND_NAME[u] ? u : 'mph';
  }
  function rainUnit(){
    var u = Q.get('rain') || stored('radarRainUnit') || cfgUnits.rain;
    return u === 'in' ? 'in' : 'mm';
  }
  function windText(ms){
    var u = windUnit();
    if (u === 'bf') { var b = 0; while (b < BFT.length && ms >= BFT[b]) b++; return b + ' Bft'; }
    return Math.round(ms * WIND_PER_MS[u]) + ' ' + WIND_NAME[u];
  }
  function rateText(mmh){
    if (rainUnit() === 'in') { var i = mmh / 25.4; return (i < 0.1 ? i.toFixed(2) : i.toFixed(1)) + ' in/h'; }
    return (mmh < 10 ? mmh.toFixed(1) : Math.round(mmh)) + ' mm/h';
  }
  // Windy's wind colours: m/s, then red, green, blue; blended between.
  var WIND_PAL = [[0,98,113,183],[1,57,97,159],[3,74,148,169],[5,77,141,123],[7,83,165,83],[9,53,159,53],
                  [11,167,157,81],[13,159,127,58],[15,161,108,92],[17,129,58,78],[19,175,80,136],[21,117,74,147],
                  [24,109,97,163],[27,68,105,141],[29,92,144,152],[36,125,68,165],[46,231,215,215],[51,219,212,135],
                  [77,205,202,112],[104,128,128,128]];
  function windRgb(ms){
    var P = WIND_PAL;
    if (!(ms > 0)) return [P[0][1], P[0][2], P[0][3]];
    for (var i = 1; i < P.length; i++) if (ms <= P[i][0]) {
      var a = P[i - 1], b = P[i], t = (ms - a[0]) / (b[0] - a[0]);
      return [a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t];
    }
    var z = P[P.length - 1]; return [z[1], z[2], z[3]];
  }
  function windColour(ms){ var c = windRgb(ms); return 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')'; }

  // ---------------------------------------------------------------- theme
  // ?theme=, else the page around this one (same site: its <body> class
  // dark/light, as Belchertown sets), else the visitor's system.
  function bodyTheme(b){
    return b && (b.classList.contains('dark') || b.classList.contains('light')) ? (b.classList.contains('dark') ? 'dark' : 'light') : null;
  }
  function parentBody(){ try { return window.parent !== window && window.parent.document && window.parent.document.body; } catch (e) { return null; } }
  // fixed: 'light' or 'dark' for a skin with one look (Seasons); else ?theme=,
  // else the page's own <body class="dark|light"> (Belchertown), else the
  // page around this one (an iframe on the same site), else the visitor's system
  function resolveTheme(fixed){
    var q = Q.get('theme');
    if (q === 'dark' || q === 'light') return q;
    if (fixed === 'dark' || fixed === 'light') return fixed;
    return bodyTheme(document.body) || bodyTheme(parentBody()) ||
      (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  }
  // Sets data-theme on el (default: the whole page) now and whenever it changes.
  function watchTheme(cb, el, fixed){
    el = el || document.documentElement;
    function apply(){ var t = resolveTheme(fixed); el.setAttribute('data-theme', t); cb(t); }
    apply();
    if (window.matchMedia) window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', apply);
    [document.body, parentBody()].forEach(function(b){
      try { if (b) new MutationObserver(apply).observe(b, { attributes: true, attributeFilter: ['class'] }); } catch (e) {}
    });
  }

  // ---------------------------------------------------------------- keys
  // Radar key: the chosen colours (LibreWXR's built-in colour table, dBZ 4
  // to 74 in steps of 2, one row per scheme -- colour values only, copied
  // so the key matches the tiles), with rain rates on it (Marshall-Palmer,
  // Z = 200 R^1.6). A server with its own colour table may differ.
  var SCHEMES = ['Black and White', 'Rainviewer Original', 'Universal Blue', 'Titan', 'The Weather Channel', 'Meteored',
                 'NEXRAD Level III', 'Rainbow @ Selex SI', 'Dark Sky', 'Datameteo Valerio', 'Viper HD', 'MRMS CREF',
                 '33/40 Max Storm', 'MetService NZ (Dark)', 'Windy'];
  var RADAR_KEY = ["242424,262626,282828,2a2a2a,2c2c2c,2e2e2e,303030,323232,343434,363636,383838,3a3a3a,3c3c3c,3e3e3e,404040,424242,444444,464646,484848,4a4a4a,4c4c4c,4e4e4e,505050,525252,545454,565656,585858,5a5a5a,5c5c5c,5e5e5e,606060,626262,646464,666666,686868",",,,dfdfdf,dfdfdf,dfdfdf,9bea8f,9bea8f,58ff42,58ff42,58ff42,47c278,47c278,4793f9,4793f9,4793f9,0c59ff,0c59ff,6153c1,6153c1,6153c1,ff93a3,ff93a3,ff3f35,ff3f35,ff3f35,c20511,c20511,ffeb0a,ffeb0a,ffeb0a,ff9811,ff9811,a84c06,a84c06","928871,cec087,cec087,88ddee,88ddee,88ddee,0099cc,0099cc,0077aa,0077aa,0077aa,005588,005588,ffee00,ffee00,ffee00,ffaa00,ffaa00,ff7700,ff7700,ff7700,ff4400,ff4400,ee0000,ee0000,ee0000,990000,990000,ffaaff,ffaaff,ffaaff,ff77ff,ff77ff,ff44ff,ff44ff","005a00,007e00,007e00,087fdb,087fdb,087fdb,1c47e8,1c47e8,6e0dc6,6e0dc6,6e0dc6,c80f86,c80f86,c06487,c06487,c06487,d2883b,d2883b,fac431,fac431,fac431,fefb02,fefb02,fe9a58,fe9a58,fe9a58,fe5f05,fe5f05,fd341c,fd341c,fd341c,bebebe,bebebe,d3d3d3,d3d3d3",",,,01b714,01b414,049f14,088815,098116,11651a,106218,0b5310,074407,3b6707,ffee07,feea07,fbd307,f7ba08,f6b008,f38b08,f28908,f17d08,ef7008,ee6c08,ea5e09,e95b09,e44a09,de360a,dc2e0a,d3100c,d10f0b,c90e0a,bf0c08,be0c08,b80c08,b80c08",",,,3ffefc,3ffefc,3ffefc,1790f9,1790f9,0000f3,0000f3,0000f3,41ff50,41ff50,32c23d,32c23d,32c23d,4b8339,4b8339,ffff50,ffff50,ffff50,fdbb3c,fdbb3c,df5e0b,df5e0b,df5e0b,fd8788,fd8788,e90000,e90000,e90000,a80000,a80000,ef5bee,ef5bee","04e9e7,00efe7,00efe7,009cf7,009cf7,009cf7,0000f7,0000f7,00ff00,00ff00,00ff00,03b703,03b703,087305,087305,087305,ffff00,ffff00,ecce00,ecce00,ecce00,fe9300,fe9300,ff0000,ff0000,ff0000,bd0000,bd0000,bd0000,bd0000,bd0000,fe00fe,fe00fe,9c52c6,9c52c6",",,,009f9f,009d99,009573,008c4a,009b40,00d319,02d519,10e81d,22fd21,50fd20,fffd1b,fffa19,ffe80d,ffd300,ffcb00,ffab00,ffa700,ff8b00,fe6d00,fb5900,f01002,ed0f04,df0a12,d00424,d40341,e400b1,e503b5,f11ad8,ff33ff,ff3eff,ff66ff,ff69ff","005eb6,005eb6,005eb6,005eb6,005eb6,005eb6,005eb6,005eb6,005eb6,0e5bb3,1c59b0,3955ab,6350a3,8e4b9b,ba4e89,e65178,fc676f,fd8f6e,ffb76e,ffd344,ffef19,fffd05,fffd05,fffd05,fffd05,fffd05,fffd05,fffd05,fffd05,fffd05,fffd05,fffd05,fffd05,fffd05,fffd05",",,,23ded8,23ded8,23ded8,1cb5b0,1cb5b0,5b42b3,5b42b3,5b42b3,402f7d,402f7d,008080,008080,008080,00a000,00a000,00ff00,00ff00,00ff00,ffff00,ffff00,ff8100,ff8100,ff8100,ff0000,ff0000,ad2a10,ad2a10,ad2a10,ffc0b6,ffc0b6,ff7fff,ff7fff","1193b7,1572a3,117eb6,0c89c9,0895dc,15bfb4,22d673,1ec866,1abb5a,17ae4d,13a041,0f9335,0c8528,08781b,046b0f,80af13,ffe712,ffc700,ff9d00,ff5700,ff1100,ef0000,d90000,c30000,af0000,9a0000,c61dc3,df44d8,f76ced,c05db8,6f3d6b,1d1e1d,2d2e2d,3d3e3d,4d4e4d","a9a77f,777777,777777,3aeeec,3aeeec,3aeeec,1ea3f3,1ea3f3,0021f2,0021f2,0021f2,45ff39,45ff39,34c82b,34c82b,34c82b,23901c,23901c,fffd39,fffd39,fffd39,e6be28,e6be28,fb8c1b,fb8c1b,fb8c1b,f90000,f90000,d70000,d70000,d70000,bc0000,bc0000,f800fa,f800fa",",,,45b742,45b742,45b742,389b3e,389b3e,1f6f24,1f6f24,1f6f24,0f560c,0f560c,013600,013600,013600,fff802,fff802,ff8a02,ff8a02,ff8a02,ff1d03,ff1d03,7c0303,7c0303,7c0303,a4049c,a4049c,ff5aff,ff5aff,ff5aff,ff52ff,ff52ff,ff7aff,ff7aff",",,,78a028,b4c81e,f0e600,ffbe00,ff8214,1e46be,1e46be,2878f0,2878f0,3cb4fa,3cb4fa,14d2d2,14d2d2,e6281e,e6281e,ff500a,ff500a,ff500a,aa32dc,f5f5ff,f5f5ff,64eb46,64eb46,ff46dc,ff46dc,ff46dc,ff46dc,ff46dc,ff46dc,ff46dc,ff46dc,ff46dc","757185,696389,5e558d,4b5d8f,386591,266d93,1f7892,188391,128e90,0e9989,0aa483,07b07d,2bba71,50c565,75d059,a8d63b,dcdc1e,e8d313,f4ca08,f4b910,f5a818,f0952b,ec823f,dc6645,cd4b4b,c13c57,b62d64,a91e68,9c106d,8c086c,7d006c,6c0068,5c0064,5b0063,5a0163"];
  function dbzOf(mmh){ return 10 * Math.log10(200 * Math.pow(mmh, 1.6)); }
  // the colour LibreWXR draws a rain rate in, for a scheme (for the nowcast's bars)
  function schemeColour(scheme, mmh){
    var row = RADAR_KEY[scheme] || RADAR_KEY[2], cols = row.split(',');
    var i = Math.max(0, Math.min(cols.length - 1, Math.floor((dbzOf(Math.max(mmh, 0.05)) - 4) / 2)));
    while (i < cols.length - 1 && !cols[i]) i++;
    return '#' + (cols[i] || '4793f9');
  }
  function radarKeyHtml(scheme){
    var row = RADAR_KEY[scheme];
    if (!row) return '';
    var cols = row.split(','), stops = [], n = cols.length;
    cols.forEach(function(c, i){
      var col = c ? '#' + c : 'transparent';
      stops.push(col + ' ' + (i / n * 100).toFixed(2) + '%', col + ' ' + ((i + 1) / n * 100).toFixed(2) + '%');
    });
    var us = rainUnit() === 'in';
    var rates = us ? [[0.01, '.01'], [0.05, '.05'], [0.2, '.2'], [1, '1'], [4, '4']] : [[0.2, '0.2'], [1, '1'], [5, '5'], [25, '25'], [100, '100']];
    var ticks = rates.map(function(r){
      var at = (dbzOf(us ? r[0] * 25.4 : r[0]) - 4) / 70 * 100;
      return at > 4 && at < 96 ? '<span style="left:' + at.toFixed(1) + '%">' + r[1] + '</span>' : '';
    }).join('');
    return esc(T('Rain rate')) + ' · ' + esc(SCHEMES[scheme] || ('#' + scheme)) +
      '<div class="row"><span class="unit">' + (us ? 'in/h' : 'mm/h') + '</span>' +
      '<div class="grad" style="background:#3a404a linear-gradient(to right,' + stops.join(',') + ')">' + ticks + '</div></div>';
  }
  var WIND_KEY_MAX = 30;   // m/s across the bar
  var WIND_TICKS = { mph: [10, 20, 30, 40, 50, 60], kmh: [20, 40, 60, 80, 100], kt: [10, 20, 30, 40, 50],
                     ms: [5, 10, 15, 20, 25], bf: [2, 4, 6, 8, 10] };
  function windKeyHtml(extra){
    var u = windUnit(), stops = [];
    for (var v = 0; v <= WIND_KEY_MAX; v += 1) stops.push(windColour(v) + ' ' + (v / WIND_KEY_MAX * 100).toFixed(1) + '%');
    var ticks = WIND_TICKS[u].map(function(t){
      var ms = u === 'bf' ? BFT[t - 1] : t / WIND_PER_MS[u];
      return ms < WIND_KEY_MAX * 0.97 ? '<span style="left:' + (ms / WIND_KEY_MAX * 100).toFixed(1) + '%">' + t + '</span>' : '';
    }).join('');
    return esc(T('Wind 10 m')) + ' · ' + esc(T('now')) + ' · Open-Meteo<div class="row"><span class="unit">' + WIND_NAME[u] +
      '</span><div class="grad" style="background:linear-gradient(to right,' + stops.join(',') + ')">' + ticks + '</div></div>' + (extra || '');
  }

  // ---------------------------------------------------------------- warnings
  // Coloured by the warning's own level where it names one (Met Office and
  // MeteoAlarm warnings are yellow / amber or orange / red; MeteoAlarm also
  // sends awareness_level "2; yellow; Moderate"), else from the CAP
  // severity as MeteoAlarm maps it: Moderate yellow, Severe orange,
  // Extreme red, Minor green.
  var LEVEL = { red: '#d8342b', amber: '#f39c12', orange: '#f08a24', yellow: '#f2d22e', green: '#5bbb6a' };
  var SEV = { extreme: LEVEL.red, severe: LEVEL.orange, moderate: LEVEL.yellow, minor: LEVEL.green };
  function alertColour(p){
    var text = [p.awareness_level, p.awarenessLevel, p.level, p.colour, p.color, p.event, p.headline, p.title, p.name]
      .filter(function(v){ return typeof v === 'string'; }).join(' ').toLowerCase();
    var m = /\b(red|amber|orange|yellow|green)\b/.exec(text);
    if (m) return LEVEL[m[1]];
    return SEV[String(p.severity || '').toLowerCase()] || LEVEL.yellow;
  }
  function alertTitle(p){ return p.event || p.headline || p.title || p.name || 'Warning'; }

  // ---------------------------------------------------------------- the map
  var PIN = '<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 20 28" aria-hidden="true"><path d="M10 27C10 27 1.5 16.6 1.5 10.2A8.5 8.5 0 0 1 18.5 10.2C18.5 16.6 10 27 10 27Z" fill="#F59E0B" stroke="#fff" stroke-width="2" stroke-linejoin="round"/><circle cx="10" cy="10" r="3.2" fill="#fff"/></svg>';
  var CARTO_URL = 'https://basemaps.cartocdn.com/rastertiles/{style}/{z}/{x}/{y}.png?key={key}';
  var OSM_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  var OM_URL = 'https://api.open-meteo.com/v1/forecast';
  var MAP_GROUND = '#626a78';
  var LABEL_FILTER = 'brightness(2) contrast(1.3)';   // CARTO's labels (no places.json): lifted to white
  var WIND_REFRESH_MS = 15 * 60 * 1000, SPEED = 0.1;   // streaks: px per frame per m/s (0.35 was "too fast")
  var SAT_NATIVE_ZOOM = 5;   // NOAA GMGSI's 0.072 degree grid: fetched at its own size, enlarged smoothly
  // The page's map and the widget's smaller one differ only in these.
  var PROFILES = {
    page:   { zoom: 8, maxZoom: 14, placeMax: 70, font: [12, 13], gap: 14, pad: [8, 6], pinClear: [40, 30],
              coast: 1, border: 1.4, dash: '4 3', native: 10, particles: 1800, line: 1.3, cell: 16, windPad: 0.3,
              own: 64, ownStroke: 4, pin: [24, 34] },
    widget: { zoom: 7, maxZoom: 12, placeMax: 30, font: [11, 12], gap: 10, pad: [6, 5], pinClear: [34, 26],
              coast: 0.9, border: 1.3, dash: '3 3', native: 8, particles: 500, line: 1.1, cell: 12, windPad: 0.4,
              own: 48, ownStroke: 3, pin: [20, 28] }
  };
  function placeZoom(pop){ return pop >= 1e6 ? 4 : pop >= 4e5 ? 5 : pop >= 1.5e5 ? 6 : pop >= 7e4 ? 7 : pop >= 3e4 ? 8 : pop >= 1.2e4 ? 9 : pop >= 5e3 ? 10 : 11; }

  function decodeBorders(d){
    var q = d.q || 100;
    function dec(list){
      return (list || []).map(function(f){
        var x = f[0], y = f[1], w = x, e = x, so = y, no = y, pts = [[y / q, x / q]];
        for (var i = 2; i < f.length; i += 2) {
          x += f[i]; y += f[i + 1];
          if (x < w) w = x; if (x > e) e = x; if (y < so) so = y; if (y > no) no = y;
          pts.push([y / q, x / q]);
        }
        return { pts: pts, w: w / q, e: e / q, s: so / q, n: no / q };
      });
    }
    return { coast: dec(d.coast), border: dec(d.border), unit: dec(d.unit) };
  }
  var bordersData = null, bordersPromise = null;
  function loadBorders(){
    if (!bordersPromise) bordersPromise = getJSON(BASE + 'js/borders.json').then(function(d){ bordersData = decodeBorders(d); return bordersData; });
    return bordersPromise;
  }

  // RadarMap(el, cfg, profile, hooks): one Leaflet map with every layer.
  // hooks: onFrames(frames, nowIdx), onShow(idx), onPlay(playing),
  // onStatus(cls, text), onWind(), onAlertHere(features).
  function RadarMap(el, cfg, profileName, hooks){
    var P = Object.assign({}, PROFILES[profileName] || PROFILES.page);
    if (profileName === 'page' && cfg.place_names_max >= 0) P.placeMax = cfg.place_names_max;
    hooks = hooks || {};
    var L = window.L, self = this;
    var lat = +cfg.lat, lon = +cfg.lon;
    var server = String(cfg.server || 'https://api.librewxr.net').replace(/\/+$/, '');
    this.cfg = cfg; this.lat = lat; this.lon = lon; this.server = server; this.P = P;
    // Wind starts off, and a visitor's "on" is never remembered: it lasts only
    // while the page is open (fewer Open-Meteo calls; see loadWind).
    this.on = { radar: true, satellite: false, wind: false, arrows: false, cells: false, lightning: false, alerts: false, coverage: false };
    this.theme = document.documentElement.getAttribute('data-theme') || 'dark';
    var map = this.map = L.map(el, { zoomControl: profileName === 'page', attributionControl: false, fadeAnimation: profileName === 'page',
                                     zoomSnap: 0.5, minZoom: 3, maxZoom: P.maxZoom }).setView([lat, lon], +Q.get('zoom') || P.zoom);
    // Stacking: base map < wind colour wash < radar and satellite < wind
    // streaks < coastlines and borders < place names < markers.
    [['windfill', 250], ['radar', 300], ['windlines', 420], ['borders', 440], ['labels', 450]].forEach(function(p){
      map.createPane(p[0]).style.zIndex = p[1];
      map.getPane(p[0]).style.pointerEvents = 'none';
    });
    L.marker([lat, lon], { interactive: false, keyboard: false, zIndexOffset: 1000,
      icon: L.divIcon({ className: 'wr-station', html: PIN.replace('{w}', P.pin[0]).replace('{h}', P.pin[1]),
                        iconSize: P.pin, iconAnchor: [P.pin[0] / 2, P.pin[1] - 1] }) }).addTo(map);
    this.hooks = hooks;
    this.el = el;
    this.base = null; this.labels = null; this.baseKind = '';
    this.places = { list: null, layer: null, measure: null };
    this.borders = { box: null, group: null, renderer: null };
    this.radarFrames = []; this.satFrames = []; this.radarLayers = []; this.satLayers = [];
    this.nowIdx = -1; this.idx = -1; this.timer = null; this.mapsKey = ''; this.host = server;
    this.wind = { grid: null, box: null, at: 0, busy: false, fill: null, canvas: null, ctx: null, raf: 0 };
    this.windStatus = JSON.stringify(cfg.wind_model || null);
    this.own = null; this.ownData = null; this.pageWind = null; this.coverage = null; this.alertsLayer = null;
    this.scheme = this.schemeFromSettings();

    this.setBase();
    this.drawBorders();
    map.on('moveend', function(){ self.drawBorders(); });
    map.on('zoomend moveend', function(){ self.drawPlaces(); });
    map.on('movestart zoomstart', function(){ self.windStop(); });
    map.on('zoomstart', function(){ if (self.wind.fill) self.wind.fill.style.display = 'none'; });
    map.on('moveend zoomend', function(){ if (self.on.wind) self.loadWind(); });
    this.loadPlaces();
    this.readOwn();
    document.addEventListener('visibilitychange', function(){
      if (!document.hidden && self.on.wind && self.wind.grid && !self.wind.raf) self.windDraw();
    });
    // the visitor's settings changed in another page or widget of the site
    window.addEventListener('storage', function(e){
      if (e.key === 'radarMapBrightness') self.setBase();
      else if (e.key === 'radarColourScheme') self.setScheme(self.schemeFromSettings());
      else if (e.key === 'radarWindUnit' || e.key === 'radarRainUnit') { self.refreshOwn(); if (hooks.onUnits) hooks.onUnits(); }
    });
  }
  var RM = RadarMap.prototype;

  RM.schemeFromSettings = function(){
    var v = parseInt(Q.get('scheme') || stored('radarColourScheme'), 10);
    if (v >= 0 && v <= 255) return v;
    return typeof this.cfg.colour_scheme === 'number' ? this.cfg.colour_scheme : 2;
  };
  RM.brightness = function(){
    var v = parseFloat(stored('radarMapBrightness'));
    if (!(v > 0) && typeof this.cfg.map_brightness === 'number') v = this.cfg.map_brightness;
    return v > 0 ? Math.max(0.3, Math.min(3, v)) : 1;
  };
  RM.cartoKey = function(){ return typeof this.cfg.carto_key === 'string' ? this.cfg.carto_key.trim() : ''; };
  RM.setConfig = function(cfg){
    var rebase = cfg.carto_key !== this.cfg.carto_key || cfg.map_brightness !== this.cfg.map_brightness;
    var windNews = JSON.stringify(cfg.station_now || null) !== JSON.stringify(this.cfg.station_now || null);
    this.cfg = cfg;
    if (windNews) this.readOwn();
    // the station's model-wind fetch changed (e.g. it worked after a refusal): read wind.json again
    if (JSON.stringify(cfg.wind_model || null) !== this.windStatus) {
      this.windStatus = JSON.stringify(cfg.wind_model || null);
      if (this.wind.failed && this.on.wind) this.refreshWind();
    }
    if (rebase) { this.baseKind = ''; this.setBase(); }
  };

  // ---- base map: CARTO with carto_key, else OpenStreetMap (both on the slate ground)
  RM.setBase = function(){
    var L = window.L, map = this.map;
    var key = this.cartoKey(), b = this.brightness();
    // our own place names, else CARTO's labels; none while places.json is still loading
    var own = this.places.list === null || !!this.places.list.length;
    var kind = (key ? 'carto:' + key : 'osm') + ':' + b + ':' + own;
    if (kind === this.baseKind) return;
    this.baseKind = kind;
    if (this.base) map.removeLayer(this.base);
    if (this.labels) { map.removeLayer(this.labels); this.labels = null; }
    this.el.style.background = MAP_GROUND;
    // CARTO and OSM both need to know the site asking: a key limited to
    // the site's hosts is refused without a Referer.
    var opts = { maxZoom: 19, referrerPolicy: 'strict-origin-when-cross-origin' };
    if (key) {
      this.base = L.tileLayer(CARTO_URL, Object.assign({ style: 'dark_nolabels', key: encodeURIComponent(key),
        opacity: Math.min(1, 0.45 / b) }, opts));       // brighter = more of the slate ground through CARTO's near-black map
      if (!own) this.labels = L.tileLayer(CARTO_URL, Object.assign({ style: 'dark_only_labels', key: encodeURIComponent(key), pane: 'labels' }, opts));
    } else {
      this.base = L.tileLayer(OSM_URL, opts);
    }
    this.base.addTo(map);
    if (this.labels) { this.labels.addTo(map); this.labels.getContainer().style.filter = LABEL_FILTER; }
    this.base.getContainer().style.filter = key
      ? 'brightness(1.6)'
      : 'grayscale(1) invert(1) brightness(' + (0.78 * b).toFixed(2) + ') contrast(0.85)';
    this.drawPlaces();
    if (this.hooks.onBase) this.hooks.onBase(b);
  };

  // ---- place names in Arial, as on Windy (only on CARTO's map: OSM's has its own)
  RM.loadPlaces = function(){
    var self = this;
    jsonData('places.json')
      .then(function(d){ self.places.list = (d && d.places) || []; })
      .catch(function(){ self.places.list = []; })
      .then(function(){ self.baseKind = ''; self.setBase(); });
  };
  RM.drawPlaces = function(){
    var L = window.L, map = this.map, P = this.P, pl = this.places;
    if (pl.layer) { map.removeLayer(pl.layer); pl.layer = null; }
    if (!this.cartoKey() || !pl.list || !pl.list.length) return;
    var z = map.getZoom(), view = map.getBounds().pad(0.05), taken = [], marks = [];
    var ctx = pl.measure || (pl.measure = document.createElement('canvas').getContext('2d'));
    var home = map.latLngToContainerPoint([this.lat, this.lon]);
    for (var i = 0; i < pl.list.length && marks.length < P.placeMax; i++) {
      var p = pl.list[i];
      if (placeZoom(p[3]) > z || !view.contains([p[1], p[2]])) continue;
      var pt = map.latLngToContainerPoint([p[1], p[2]]);
      if (Math.abs(pt.x - home.x) < P.pinClear[0] && Math.abs(pt.y - home.y) < P.pinClear[1]) continue;   // the pin and its wind label
      var big = p[3] >= 1e5, size = P.font[big ? 1 : 0];
      ctx.font = size + 'px Arial, Helvetica, sans-serif';
      var w = Math.ceil(ctx.measureText(p[0]).width) + P.pad[0], h = size + P.pad[1];
      var box = [pt.x - w / 2 - P.gap, pt.y - h / 2 - P.gap / 2, pt.x + w / 2 + P.gap, pt.y + h / 2 + P.gap / 2];
      if (taken.some(function(t){ return box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1]; })) continue;
      taken.push(box);
      marks.push(L.marker([p[1], p[2]], { pane: 'labels', interactive: false, keyboard: false,
        icon: L.divIcon({ className: 'wr-place', iconSize: [w, h], iconAnchor: [w / 2, h / 2],
          html: '<div style="font-size:' + size + 'px;line-height:' + h + 'px">' + esc(p[0]) + '</div>' }) }));
    }
    pl.layer = L.layerGroup(marks).addTo(map);
  };

  // ---- white coastlines and borders above the radar (only those near the view)
  RM.drawBorders = function(){
    var L = window.L, map = this.map, P = this.P, bd = this.borders, self = this;
    if (!bordersData) { loadBorders().then(function(){ self.drawBorders(); }).catch(function(e){ console.warn('weewx-radar: borders --', e.message); }); return; }
    var view = map.getBounds();
    if (bd.group && bd.box && bd.box.contains(view)) return;
    var box = view.pad(0.6), S = box.getSouth(), N = box.getNorth(), W = box.getWest(), E = box.getEast();
    function near(list){ return list.filter(function(l){ return !(l.n < S || l.s > N || l.e < W || l.w > E); }).map(function(l){ return l.pts; }); }
    if (!bd.renderer) bd.renderer = L.canvas({ pane: 'borders', padding: 0.5 });
    var o = { pane: 'borders', renderer: bd.renderer, interactive: false, color: '#ffffff', lineCap: 'round', lineJoin: 'round' };
    if (bd.group) map.removeLayer(bd.group);
    bd.group = L.layerGroup([
      L.polyline(near(bordersData.coast), Object.assign({ weight: P.coast, opacity: 0.6 }, o)),
      L.polyline(near(bordersData.unit), Object.assign({ weight: P.coast, opacity: 0.7, dashArray: P.dash }, o)),
      L.polyline(near(bordersData.border), Object.assign({ weight: P.border, opacity: 0.9 }, o))
    ]).addTo(map);
    bd.box = box;
  };

  // ---- radar and satellite frames
  RM.radarUrl = function(path){
    var q = [], dark = this.theme === 'light' ? 'dark' : 'light';
    if (this.on.arrows) q.push('arrows=' + dark);
    if (this.on.cells) q.push('cells=' + dark);
    if (this.on.lightning) q.push('lightning=bolts');
    return this.host + path + '/256/{z}/{x}/{y}/' + this.scheme + '/1_1.png' + (q.length ? '?' + q.join('&') : '');
  };
  RM.buildRadar = function(){
    var L = window.L, self = this;
    this.radarLayers.forEach(function(l){ self.map.removeLayer(l); });
    this.radarLayers = this.on.radar ? this.radarFrames.map(function(f, i){
      return L.tileLayer(self.radarUrl(f.path), { pane: 'radar', opacity: 0, maxNativeZoom: self.P.native, maxZoom: self.P.maxZoom, zIndex: 20 + i }).addTo(self.map);
    }) : [];
    if (this.idx >= 0) this.show(this.idx);
  };
  RM.buildSatellite = function(){
    var L = window.L, self = this;
    this.satLayers.forEach(function(l){ self.map.removeLayer(l); });
    this.satLayers = this.on.satellite ? this.satFrames.map(function(f, i){
      return L.tileLayer(self.host + f.path + '/256/{z}/{x}/{y}/0/0_0.png',
        { pane: 'radar', opacity: 0, maxNativeZoom: SAT_NATIVE_ZOOM, maxZoom: self.P.maxZoom, zIndex: 5 + i, className: 'wr-sat' }).addTo(self.map);
    }) : [];
    if (this.idx >= 0) this.show(this.idx);
  };
  RM.buildCoverage = function(){
    if (this.coverage) { this.map.removeLayer(this.coverage); this.coverage = null; }
    if (this.on.coverage) this.coverage = window.L.tileLayer(this.host + '/v2/coverage/0/256/{z}/{x}/{y}/0/0_0.png',
      { pane: 'radar', opacity: 0.6, maxNativeZoom: 8, maxZoom: this.P.maxZoom, zIndex: 15 }).addTo(this.map);
  };
  RM.setScheme = function(n){ if (n === this.scheme) return; this.scheme = n; this.buildRadar(); if (this.hooks.onScheme) this.hooks.onScheme(n); };
  RM.setTheme = function(t){ if (t === this.theme) return; this.theme = t; if (this.on.arrows || this.on.cells) this.buildRadar(); };
  // pastShown: how many past frames to play (the widget plays the last hour)
  RM.loadFrames = function(pastShown, playIt){
    var self = this, h = this.hooks;
    return fetch(this.server + '/public/weather-maps.json', { cache: 'no-store' })
      .then(function(r){ if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function(m){
        self.host = String(m.host || self.server).replace(/\/+$/, '');
        var rd = m.radar || {};
        var past = rd.past || [], ahead = rd.nowcast || [];
        if (pastShown) past = past.slice(-pastShown);
        if (!past.length) throw new Error('no radar frames');
        self.satFrames = ((m.satellite || {}).infrared || []).slice();
        var key = past.concat(ahead).map(function(f){ return f.time; }).join(',');
        if (key === self.mapsKey) return false;
        self.mapsKey = key;
        self.radarFrames = past.map(function(f){ return { time: f.time, path: f.path, kind: 'past' }; })
          .concat(ahead.map(function(f){ return { time: f.time, path: f.path, kind: 'nowcast' }; }));
        self.nowIdx = past.length - 1;
        self.stop();
        self.idx = -1;
        self.buildRadar(); self.buildSatellite(); self.buildCoverage();
        if (h.onFrames) h.onFrames(self.radarFrames, self.nowIdx);
        if (h.onStatus) h.onStatus('live', T('Radar') + ' ' + hhmm(self.radarFrames[self.nowIdx].time));
        if (playIt === false) self.show(self.nowIdx); else self.play();
        return true;
      })
      .catch(function(e){
        if (h.onStatus) h.onStatus('error', T('LibreWXR isn’t responding'));
        console.warn('weewx-radar: LibreWXR frames --', e.message);
      });
  };
  RM.label = function(i){
    var f = this.radarFrames[i], now = this.radarFrames[this.nowIdx];
    if (!f || !now) return ['', ''];
    var mins = Math.round((f.time - now.time) / 60);
    return [hhmm(f.time), mins === 0 ? T('Latest radar') : mins < 0 ? mins + ' ' + T('min, radar') : '+' + mins + ' ' + T('min, nowcast')];
  };
  RM.show = function(i){
    if (!this.radarFrames.length) return;
    var idx = this.idx = Math.max(0, Math.min(this.radarFrames.length - 1, i));
    this.radarLayers.forEach(function(l, k){ l.setOpacity(k === idx ? 0.8 : 0); });
    // the satellite image at or before this time
    var t = this.radarFrames[idx].time, s = -1;
    this.satFrames.forEach(function(f, k){ if (f.time <= t) s = k; });
    if (s < 0 && this.satFrames.length) s = 0;
    this.satLayers.forEach(function(l, k){ l.setOpacity(k === s ? 0.75 : 0); });
    if (this.hooks.onShow) this.hooks.onShow(idx);
  };
  // Plays once through, then rests on the latest radar.
  RM.play = function(frameMs){
    var self = this, i = 0;
    this.stop();
    this.show(0);
    this.timer = setInterval(function(){
      i++;
      if (i >= self.radarFrames.length) { self.stop(); setTimeout(function(){ if (!self.timer) self.show(self.nowIdx); }, 1200); return; }
      self.show(i);
    }, frameMs || 500);
    if (this.hooks.onPlay) this.hooks.onPlay(true);
  };
  RM.stop = function(){
    clearInterval(this.timer); this.timer = null;
    if (this.hooks.onPlay) this.hooks.onPlay(false);
  };

  // ---- warnings (CAP alerts in view)
  RM.loadAlerts = function(){
    var self = this, L = window.L, map = this.map;
    if (this.alertsLayer) { map.removeLayer(this.alertsLayer); this.alertsLayer = null; }
    if (this.hooks.onAlertHere) this.hooks.onAlertHere([]);
    if (!this.on.alerts) return;
    var b = map.getBounds();
    var bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(function(v){ return v.toFixed(3); }).join(',');
    fetch(this.server + '/v2/alerts?bbox=' + bbox, { cache: 'no-store' })
      .then(function(r){ if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function(gj){
        if (!self.on.alerts || !gj || !gj.features) return;
        if (self.alertsLayer) map.removeLayer(self.alertsLayer);
        self.alertsLayer = L.geoJSON(gj, {
          style: function(f){ var c = alertColour(f.properties || {}); return { color: c, weight: 2, dashArray: '6 4', fillColor: c, fillOpacity: 0.12 }; },
          onEachFeature: function(f, l){
            var p = f.properties || {};
            var until = p.expires || p.ends || p.end;
            l.bindPopup('<b>' + esc(alertTitle(p)) + '</b>' + (p.headline && p.headline !== alertTitle(p) ? '<br>' + esc(p.headline) : '') +
              (until ? '<br>Until ' + esc(String(until).replace('T', ' ').slice(0, 16)) : '') +
              (p.senderName || p.sender ? '<br><small>' + esc(p.senderName || p.sender) + '</small>' : ''));
          }
        }).addTo(map);
        var here = gj.features.filter(function(f){
          var hit = false;
          try { L.geoJSON(f).eachLayer(function(l){ if (l.getBounds && l.getBounds().contains([self.lat, self.lon])) hit = true; }); } catch (e) {}
          return hit;
        });
        if (self.hooks.onAlertHere) self.hooks.onAlertHere(here);
      })
      .catch(function(e){ console.warn('weewx-radar: alerts --', e.message); });
  };

  // ---- the station's own wind: an arrow through the pin, where the wind blows to
  RM.ownIcon = function(d){
    var P = this.P, s = P.own, half = s / 2, k = s / 64;
    var calm = !(d.speed > 0.2) || d.dir === null || d.dir === undefined;
    var to = ((d.dir || 0) + 180) % 360, c = windColour(d.speed);
    var label = !(d.speed > 0.2) ? T('Calm') : windText(d.speed) + (d.gust > d.speed + 0.5 ? ' · G ' + windText(d.gust) : '');
    return window.L.divIcon({ className: 'wr-own', iconSize: [s, s], iconAnchor: [half, half], html:
      '<svg width="' + s + '" height="' + s + '" viewBox="' + (-half) + ' ' + (-half) + ' ' + s + ' ' + s + '" aria-hidden="true" style="position:absolute;left:0;top:0;overflow:visible">' +
      (calm ? '' : '<g transform="rotate(' + to + ')"><line x1="0" y1="' + (24 * k) + '" x2="0" y2="' + (-20 * k) + '" stroke="' + c + '" stroke-width="' + P.ownStroke + '" stroke-linecap="round"/>' +
      '<path d="M0 ' + (-29 * k) + ' L' + (-8 * k) + ' ' + (-15 * k) + ' L' + (8 * k) + ' ' + (-15 * k) + ' Z" fill="' + c + '"/></g>') + '</svg>' +
      '<span class="lbl" style="font-size:' + (P.own >= 64 ? 11 : 9) + 'px">' + esc(label) + '</span>' });
  };
  RM.refreshOwn = function(){ if (this.own && this.ownData) this.own.setIcon(this.ownIcon(this.ownData)); if (this.hooks.onWind) this.hooks.onWind(); };
  // The station's own wind, from the freshest of three sources:
  //   station.json  written by the service from LOOP packets, every minute
  //   the page      the skin's report puts WeeWX's $current wind on the radar
  //                 page when it builds it (Seasons, Belchertown: data-station-wind)
  //   radar.json    the service's copy, every poll (station_now)
  // Older than OWN_MAX_AGE: none (the key then says so).
  var OWN_MAX_AGE = 45 * 60;
  function ownFrom(j, src){
    if (!j) return null;
    var sp = parseFloat(j.speed), dir = parseFloat(j.dir), g = parseFloat(j.gust);
    var t = parseFloat(j.dateTime || j.generated);
    if (!isFinite(sp) || !isFinite(t)) return null;
    return { speed: sp, dir: isFinite(dir) ? dir : null, gust: isFinite(g) ? g : sp, time: t, src: src };
  }
  RM.setPageWind = function(text){
    // "speed,gust,dir,time" in m/s, degrees and Unix seconds, from the skin's report
    var p = String(text || '').split(',');
    this.pageWind = p.length === 4 ? ownFrom({ speed: p[0], gust: p[1], dir: p[2], dateTime: p[3] }, 'report') : null;
  };
  RM.readOwn = function(){
    var self = this;
    if (this.cfg.station_wind === false) return;
    var found = [this.pageWind, ownFrom(this.cfg.station_now, 'radar.json')];
    jsonData('station.json')
      .then(function(j){ found.push(ownFrom(j, 'station.json')); },
            function(e){ if (e.status !== 404) console.warn('weewx-radar: station.json --', e.message); })
      .then(function(){
        var now = Date.now() / 1000, best = null;
        found.forEach(function(w){ if (w && now - w.time < OWN_MAX_AGE && (!best || w.time > best.time)) best = w; });
        self.ownData = best;
        if (!best) {
          if (self.own) { self.map.removeLayer(self.own); self.own = null; }
          var ages = found.filter(Boolean).map(function(w){ return w.src + ' ' + Math.round((now - w.time) / 60) + ' min old'; });
          console.warn('weewx-radar: no recent station wind' + (ages.length ? ' (' + ages.join(', ') + ')' : ' (no station.json yet)') +
                       ': is weewxd running, and are jsondata/ files uploaded?');
        } else if (!self.own) {
          self.own = window.L.marker([self.lat, self.lon], { icon: self.ownIcon(best), interactive: false, keyboard: false, zIndexOffset: 900 }).addTo(self.map);
        } else {
          self.own.setIcon(self.ownIcon(best));
        }
        if (self.hooks.onWind) self.hooks.onWind();
      });
  };

  // ---- wind from Open-Meteo: a wash of Windy's colours under the radar, white streaks over it
  RM.setWind = function(v){
    this.on.wind = v;
    if (v) this.loadWind();
    else {
      this.windStop();
      if (this.wind.fill) this.wind.fill.style.display = 'none';
    }
    if (this.hooks.onWind) this.hooks.onWind();
  };
  RM.windStop = function(){
    var w = this.wind;
    cancelAnimationFrame(w.raf); w.raf = 0;
    if (w.ctx) w.ctx.clearRect(0, 0, w.canvas.width, w.canvas.height);
  };
  RM.visible = function(){ return !document.hidden && this.el.offsetWidth > 0; };
  // The model's wind (Open-Meteo), from jsondata/wind.json: the station
  // fetches one grid round itself every hour ([Radar] wind_model), so the
  // visitors' browsers make no Open-Meteo calls of their own. Only without
  // a recent wind.json (an older service, or before its first fetch) does
  // the browser ask Open-Meteo for the view itself; after an HTTP 429 (the
  // free limit: each grid point counts as a call) it waits 30 minutes.
  var WIND_FILE_MAX_AGE = 3 * 3600, OM_WAIT_MS = 30 * 60 * 1000;
  function uvOf(speed, deg){ var d = deg * Math.PI / 180; return [-speed * Math.sin(d), -speed * Math.cos(d)]; }   // u east, v north
  RM.loadWind = function(){
    var self = this, w = this.wind;
    if (!this.on.wind) return;
    if (w.grid && Date.now() - w.at < WIND_REFRESH_MS && (w.fromFile || (w.box && w.box.contains(this.map.getBounds())))) { this.windDraw(); return; }
    if (w.busy || !this.visible()) return;
    w.busy = true;
    jsonData('wind.json')
      .then(function(d){
        if (!d || !d.uv || d.uv.length !== d.n * d.n || Date.now() / 1000 - d.generated > WIND_FILE_MAX_AGE)
          throw new Error('wind.json ' + (d && d.generated ? Math.round((Date.now() / 1000 - d.generated) / 60) + ' min old' : 'unreadable'));
        w.grid = d.uv; w.n = d.n; w.S = d.S; w.N = d.N; w.W = d.W; w.E = d.E; w.box = null;
        w.at = Date.now(); w.fromFile = true; w.failed = false;
        self.windDraw();
        if (self.hooks.onWind) self.hooks.onWind();
      })
      .catch(function(e){
        w.fromFile = false;
        // The station fetches the model's wind ([Radar] wind_model, shown in radar.json):
        // wait for its wind.json, never ask Open-Meteo here -- this browser often shares
        // the station's internet address, and so its Open-Meteo allowance.
        var st = self.cfg.wind_model;
        if (st) {
          w.failed = st.ok === false
            ? T('station') + ': ' + st.error + (st.next ? ' \u00B7 ' + hhmm(st.next) : '')
            : st.ok ? 'jsondata/wind.json ' + (e.status === 404 ? 'HTTP 404' : e.message)
                    : T('Loading…');
          console.warn('weewx-radar: model wind -- ' + w.failed);
          if (self.hooks.onWind) self.hooks.onWind();
          return;
        }
        if (e.status !== 404) console.warn('weewx-radar: ' + e.message + '; asking Open-Meteo directly');
        return self.loadWindDirect();
      })
      .then(function(){ w.busy = false; });
  };
  RM.loadWindDirect = function(){
    var self = this, w = this.wind, b = this.map.getBounds(), N9 = 9;
    var wait = parseInt(stored('radarOpenMeteoWait'), 10);
    if (wait > Date.now()) {
      w.failed = 'HTTP 429, ' + Math.ceil((wait - Date.now()) / 60000) + ' min';
      if (self.hooks.onWind) self.hooks.onWind();
      return Promise.resolve();
    }
    var box = b.pad(this.P.windPad), S = box.getSouth(), N = box.getNorth(), W = box.getWest(), E = box.getEast(), lats = [], lons = [];
    for (var j = 0; j < N9; j++) for (var i = 0; i < N9; i++) {
      lats.push((S + (N - S) * j / (N9 - 1)).toFixed(3));
      lons.push((W + (E - W) * i / (N9 - 1)).toFixed(3));
    }
    return fetch(OM_URL + '?latitude=' + lats.join(',') + '&longitude=' + lons.join(',') +
                 '&current=wind_speed_10m,wind_direction_10m&wind_speed_unit=ms', { cache: 'no-store' })
      .then(function(r){
        if (r.ok) return r.json();
        // Open-Meteo's own reason, e.g. "Daily API request limit exceeded..."
        return r.json().catch(function(){ return {}; }).then(function(j){
          var why = 'HTTP ' + r.status + (j && j.reason ? ': ' + j.reason : '');
          if (r.status === 429) store('radarOpenMeteoWait', String(Date.now() + (/daily/i.test(why) ? 3 * 3600 * 1000 : OM_WAIT_MS)));
          throw new Error(why);
        });
      })
      .then(function(j){
        var arr = Array.isArray(j) ? j : [j];
        if (arr.length !== N9 * N9) throw new Error('expected ' + N9 * N9 + ' points, got ' + arr.length);
        w.grid = arr.map(function(p){ var c = p.current || {}; return uvOf(+c.wind_speed_10m || 0, +c.wind_direction_10m || 0); });
        w.n = N9; w.box = box; w.at = Date.now(); w.S = S; w.N = N; w.W = W; w.E = E; w.failed = false;
        self.windDraw();
        if (self.hooks.onWind) self.hooks.onWind();
      })
      .catch(function(e){
        console.warn('weewx-radar: Open-Meteo wind --', e.message); w.failed = e.message; if (self.hooks.onWind) self.hooks.onWind();
      });
  };
  RM.refreshWind = function(){ this.wind.at = 0; this.loadWind(); };
  // the grid's (u, v) at a lat/lon, bilinear
  RM.uvAt = function(la, lo){
    var w = this.wind, n = w.n || 9;
    if (!w.grid) return null;
    var fx = (lo - w.W) / (w.E - w.W) * (n - 1), fy = (la - w.S) / (w.N - w.S) * (n - 1);
    if (!(fx >= 0 && fy >= 0 && fx <= n - 1 && fy <= n - 1)) return null;
    var x0 = Math.min(n - 2, Math.floor(fx)), y0 = Math.min(n - 2, Math.floor(fy)), ax = fx - x0, ay = fy - y0;
    function g(x, y){ return w.grid[y * n + x]; }
    var a = g(x0, y0), b = g(x0 + 1, y0), c = g(x0, y0 + 1), d = g(x0 + 1, y0 + 1);
    return [a[0] * (1 - ax) * (1 - ay) + b[0] * ax * (1 - ay) + c[0] * (1 - ax) * ay + d[0] * ax * ay,
            a[1] * (1 - ax) * (1 - ay) + b[1] * ax * (1 - ay) + c[1] * (1 - ax) * ay + d[1] * ax * ay];
  };
  // the model's wind at the station (m/s), to set beside the sensor's
  RM.modelHere = function(){
    var uv = this.uvAt(this.lat, this.lon);
    return uv ? Math.sqrt(uv[0] * uv[0] + uv[1] * uv[1]) : null;
  };
  RM.windDraw = function(){
    var L = window.L, map = this.map, w = this.wind, P = this.P, self = this;
    if (!this.on.wind || !w.grid) return;
    var size = map.getSize();
    if (!size.x || !size.y) return;
    // the colour wash, a quarter size and smoothed up, in a pane under the radar
    if (!w.fill) {
      w.fill = document.createElement('canvas');
      w.fill.style.cssText = 'position:absolute;pointer-events:none';
      map.getPane('windfill').appendChild(w.fill);
    }
    var STEP = 4, fw = Math.ceil(size.x / STEP), fh = Math.ceil(size.y / STEP), fc = w.fill, fx = fc.getContext('2d');
    fc.width = fw; fc.height = fh; fc.style.width = fw * STEP + 'px'; fc.style.height = fh * STEP + 'px';
    var img = fx.createImageData(fw, fh), px = img.data;
    for (var y = 0; y < fh; y++) for (var x = 0; x < fw; x++) {
      var ll = map.containerPointToLatLng([x * STEP + STEP / 2, y * STEP + STEP / 2]), uv = this.uvAt(ll.lat, ll.lng), o = (y * fw + x) * 4;
      if (!uv) continue;
      var c = windRgb(Math.sqrt(uv[0] * uv[0] + uv[1] * uv[1]));
      px[o] = c[0]; px[o + 1] = c[1]; px[o + 2] = c[2]; px[o + 3] = 184;     // alpha 0.72
    }
    fx.putImageData(img, 0, 0);
    L.DomUtil.setPosition(fc, map.containerPointToLayerPoint([0, 0]));
    fc.style.display = 'block';
    // the white streaks, above the radar, under the borders and names
    if (!w.canvas) {
      w.canvas = document.createElement('canvas');
      w.canvas.style.cssText = 'position:absolute;pointer-events:none';
      map.getPane('windlines').appendChild(w.canvas);
      w.ctx = w.canvas.getContext('2d');
    }
    this.windStop();
    var cv = w.canvas, ctx = w.ctx, dpr = window.devicePixelRatio || 1;
    cv.width = size.x * dpr; cv.height = size.y * dpr; cv.style.width = size.x + 'px'; cv.style.height = size.y + 'px';
    L.DomUtil.setPosition(cv, map.containerPointToLayerPoint([0, 0]));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    // the field in screen space, every CELL px (cheap per-particle lookups)
    var CELL = P.cell, cols = Math.ceil(size.x / CELL) + 1, rows = Math.ceil(size.y / CELL) + 1, field = new Array(cols * rows);
    for (var r = 0; r < rows; r++) for (var k = 0; k < cols; k++) {
      var q = map.containerPointToLatLng([k * CELL, r * CELL]); field[r * cols + k] = this.uvAt(q.lat, q.lng);
    }
    function at(x, y){ var k = Math.round(x / CELL), r = Math.round(y / CELL); return k < 0 || r < 0 || k >= cols || r >= rows ? null : field[r * cols + k]; }
    var n = Math.min(P.particles, Math.round(size.x * size.y / 420)), parts = [];
    function spawn(p){ p.x = Math.random() * size.x; p.y = Math.random() * size.y; p.age = Math.floor(Math.random() * 90); return p; }
    for (var m = 0; m < n; m++) parts.push(spawn({}));
    ctx.lineWidth = P.line; ctx.lineCap = 'round'; ctx.strokeStyle = 'rgba(255,255,255,0.85)';
    ctx.clearRect(0, 0, size.x, size.y);
    function frame(){
      if (!self.on.wind || !self.visible()) { w.raf = 0; return; }
      ctx.globalCompositeOperation = 'destination-in';          // fade the trails
      ctx.fillStyle = 'rgba(0,0,0,0.9)'; ctx.fillRect(0, 0, size.x, size.y);
      ctx.globalCompositeOperation = 'source-over';
      ctx.beginPath();
      for (var i = 0; i < parts.length; i++) {
        var p = parts[i], uv = at(p.x, p.y);
        if (!uv || ++p.age > 100) { spawn(p); p.age = 0; continue; }
        var nx = p.x + uv[0] * SPEED, ny = p.y - uv[1] * SPEED;
        ctx.moveTo(p.x, p.y); ctx.lineTo(nx, ny); p.x = nx; p.y = ny;
      }
      ctx.stroke();
      w.raf = requestAnimationFrame(frame);
    }
    w.raf = requestAnimationFrame(frame);
  };
  RM.resize = function(){ this.map.invalidateSize(); this.drawPlaces(); if (this.on.wind) this.loadWind(); };
  RM.interactive = function(on){
    var map = this.map;
    ['dragging', 'touchZoom', 'scrollWheelZoom', 'doubleClickZoom', 'boxZoom', 'keyboard'].forEach(function(h){
      if (map[h]) map[h][on ? 'enable' : 'disable']();
    });
  };

  // ---- credits (every source, linked)
  function a(href, text){ return '<a href="' + href + '" target="_blank" rel="noopener">' + text + '</a>'; }
  RM.credits = function(full){
    var key = this.cartoKey(), places = this.places.list && this.places.list.length, on = this.on;
    if (!full) {
      return 'Radar ' + a('https://github.com/JoshuaKimsey/LibreWXR', 'LibreWXR') +
        (on.wind ? ' · Wind ' + a('https://open-meteo.com/', 'Open-Meteo') : '') +
        ' · © ' + a('https://www.openstreetmap.org/copyright', 'OpenStreetMap') + ' contributors' +
        (key ? ' © ' + a('https://carto.com/attributions', 'CARTO') : '') +
        ' · ' + a('https://www.naturalearthdata.com/', 'Natural Earth') +
        (places ? ' · ' + a('https://www.geonames.org/', 'GeoNames') : '');
    }
    var t = 'Radar ' + a('https://github.com/JoshuaKimsey/LibreWXR', 'LibreWXR') + ' by Joshua Kimsey ' +
      '(AGPL-3.0; public server ' + esc(this.server.replace(/^https?:\/\//, '')) + ', CC BY 4.0), from national radar services and ' +
      'NOAA Enterprise Rain Rate (RRQPE) where no radar reaches; nowcast blends radar extrapolation with weather models ' +
      '(including ECMWF IFS, data provided by Open-Meteo.com, CC BY 4.0).';
    if (on.satellite) t += ' Satellite NOAA GMGSI.';
    if (on.wind) t += ' Wind ' + a('https://open-meteo.com/', 'Open-Meteo.com') + ' (CC BY 4.0), 10 m, now.';
    if (on.lightning) t += ' Lightning NOAA GOES GLM (the Americas and Atlantic).';
    if (on.alerts) t += ' Warnings from national CAP feeds.';
    t += ' Map &copy; ' + a('https://www.openstreetmap.org/copyright', 'OpenStreetMap') + ' contributors' +
      ', coastlines and borders ' + a('https://www.naturalearthdata.com/', 'Natural Earth') +
      (places ? ', place names ' + a('https://www.geonames.org/', 'GeoNames') + ' (CC BY 4.0)' : '') +
      (key ? ' &copy; ' + a('https://carto.com/attributions', 'CARTO') : '') + '.' +
      ' Map library ' + a('https://leafletjs.com/', 'Leaflet') + ' (BSD-2).';
    return t;
  };

  // ---------------------------------------------------------------- map styles
  // The map's own marks, the same on the page and in the widget.
  (function(){
    var css = '.wr-place div{font-family:Arial,Helvetica,sans-serif;font-weight:400;color:#fff;white-space:nowrap;text-align:center;' +
      'pointer-events:none;text-shadow:0 0 2px #000,0 0 2px #000,0 0 1px #000}' +
      '.wr-station svg{filter:drop-shadow(0 1px 2px rgba(0,0,0,.7))}' +
      '.wr-own{pointer-events:none}.wr-own svg{filter:drop-shadow(0 0 1.5px rgba(0,0,0,.95))}' +
      '.wr-own .lbl{position:absolute;left:50%;top:100%;transform:translate(-50%,2px);white-space:nowrap;font-weight:600;' +
      'font-family:inherit;padding:0 5px;border-radius:3px;background:rgba(0,0,0,.6);color:#fff}' +
      '.leaflet-container .wr-sat img.leaflet-tile{image-rendering:auto}';   // smooth enlargement (Leaflet sets Safari to sharp)
    var st = document.createElement('style');
    st.textContent = css;
    (document.head || document.documentElement).appendChild(st);
  })();

  // ---------------------------------------------------------------- start
  // Loads radar.json (the station, server, settings) and the words; then
  // Leaflet. Resolves with radar.json. If Leaflet is missing from the site,
  // says so (the usual cause of a blank map: js/leaflet-1.9.4/ not copied).
  // opts.own: false in a skin's page (see loadWords); opts.root: where the radar's words are
  function start(opts){
    opts = opts || {};
    var own = opts.own !== false;
    return jsonData('radar.json').then(function(cfg){
      if (cfg.units) cfgUnits = { wind: cfg.units.wind || 'mph', rain: cfg.units.rain || 'mm' };
      if (!isFinite(parseFloat(cfg.lat)) || !isFinite(parseFloat(cfg.lon))) throw new Error('no station latitude/longitude in radar.json');
      return loadWords(cfg.language, own, opts.root).then(function(){
        if (!window.L || !window.L.map) { var e = new Error('js/leaflet-1.9.4/leaflet.js'); e.leaflet = true; throw e; }
        return cfg;
      });
    }, function(e){
      return loadWords('auto', own, opts.root).then(function(){ throw e; });
    });
  }
  // radar.json is fresh: the service is running and LibreWXR answers
  function fresh(cfg){
    return !!(cfg && cfg.frames && cfg.frames.length && cfg.frame_time && Date.now() - cfg.frame_time * 1000 < 45 * 60 * 1000);
  }

  window.WeewxRadar = {
    version: VERSION, base: BASE, query: Q, T: T, esc: esc, hhmm: hhmm, stored: stored, store: store,
    start: start, fresh: fresh, jsonData: jsonData, translatePage: translatePage, watchTheme: watchTheme,
    windUnit: windUnit, rainUnit: rainUnit, windText: windText, rateText: rateText, WIND_NAME: WIND_NAME,
    radarKeyHtml: radarKeyHtml, windKeyHtml: windKeyHtml, schemeColour: schemeColour, SCHEMES: SCHEMES,
    alertColour: alertColour, alertTitle: alertTitle, RadarMap: RadarMap, lang: function(){ return lang; }
  };
})();
