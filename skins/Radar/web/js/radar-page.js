/*
##############################################################################################
# radar-page.js version 1.0.0-beta -- weewx-radar: the radar page, in any skin's own page
#  Copyright (C) 2026 Ian Millard, Sean Balfour
#  GPLv3
##############################################################################################
Builds the radar page -- layer buttons, Colours, Map and Units, the map with
its keys, warning and timeline, and the credits -- inside an element of the
page it is in:

  <link rel="stylesheet" href="radar/js/leaflet-1.9.4/leaflet.css">
  <link rel="stylesheet" href="radar/css/radar-page.css">
  <div data-weewx-radar-page data-button-class="button" data-button-on-class="button_selected"></div>
  <script src="radar/js/leaflet-1.9.4/leaflet.js"></script>
  <script src="radar/js/weewx-radar.js"></script>
  <script src="radar/js/radar-page.js"></script>

So it is a page of the skin: the skin's fonts, colours and buttons. The
installer writes such a page for Seasons (radar.html) and for Belchertown
(radar/); index.html is the plain page for any other skin.

Attributes of the element:
  data-button-class     the skin's class for a button (default wr-btn)
  data-button-on-class  ... for a chosen one (default "wr-btn wr-btn-on")
  data-button-tag       a or button (default button)
  data-theme-fixed      light or dark for a skin with one look (Seasons);
                        else the page's <body class="dark|light">, else the system
                        (the radar sets data-theme on the element to the one in use)
  data-height           px, or fill (default): down to the bottom of the window
  data-own              true on weewx-radar's own page: the radar sets its language
  data-station-wind     "speed,gust,dir,time" (m/s, degrees, Unix seconds): the
                        station's wind from the skin's report, used when
                        jsondata/station.json is missing or older
*/
(function(){
  'use strict';
  var R = window.WeewxRadar;
  var REFRESH_MS = 2 * 60 * 1000, CFG_POLL_MS = 60 * 1000, FRAME_MS = 500;
  var LAYERS = [['radar', 'Radar', true], ['satellite', 'Satellite', false], ['wind', 'Wind', false], ['arrows', 'Motion', false],
                ['cells', 'Storm cells', false], ['lightning', 'Lightning', false], ['alerts', 'Warnings', true], ['coverage', 'Coverage', false]];

  function el(tag, attrs, html){
    var e = document.createElement(tag);
    for (var k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (html !== undefined) e.innerHTML = html;
    return e;
  }

  function mount(root){
    if (root.getAttribute('data-wr-done')) return;
    root.setAttribute('data-wr-done', '1');
    root.classList.add('wr-root');
    if (!R) { root.textContent = 'Radar unavailable (js/weewx-radar.js)'; return; }
    var T = R.T, esc = R.esc;
    var btnTag = root.getAttribute('data-button-tag') === 'a' ? 'a' : 'button';
    var btnClass = root.getAttribute('data-button-class') || 'wr-btn';
    var btnOn = root.getAttribute('data-button-on-class') || 'wr-btn wr-btn-on';

    // ---- the page's parts
    var bar = el('div', { 'class': 'wr-bar' });
    var tabs = el('div', { 'class': 'wr-tabs', role: 'group', 'data-i18n-attr': 'aria-label:Map layers', 'aria-label': 'Map layers' });
    var buttons = {};
    LAYERS.forEach(function(l){
      var b = el(btnTag, { 'data-layer': l[0], 'data-i18n': l[1], role: 'button', tabindex: '0' }, esc(l[1]));
      if (btnTag === 'button') b.type = 'button';
      buttons[l[0]] = b;
      tabs.appendChild(b);
    });
    var opts = el('div', { 'class': 'wr-opts' });
    var scheme = el('select', { 'aria-label': 'Colours' });
    var bright = el('input', { type: 'range', min: '0.4', max: '2', step: '0.05', value: '1', 'aria-label': 'Map brightness', 'data-i18n-attr': 'aria-label:Map brightness' });
    var windU = el('select', { 'aria-label': 'Wind' }), rainU = el('select', { 'aria-label': 'Rain rate' });
    R.SCHEMES.forEach(function(n, i){ scheme.appendChild(el('option', { value: String(i) }, esc(n))); });
    ['mph', 'kmh', 'kt', 'ms', 'bf'].forEach(function(u){ windU.appendChild(el('option', { value: u }, R.WIND_NAME[u])); });
    [['mm', 'mm/h'], ['in', 'in/h']].forEach(function(u){ rainU.appendChild(el('option', { value: u[0] }, u[1])); });
    function labelled(word, a, b){ var l = el('label'); l.appendChild(el('span', { 'data-i18n': word }, word)); l.appendChild(a); if (b) l.appendChild(b); return l; }
    opts.appendChild(labelled('Colours', scheme));
    opts.appendChild(labelled('Map', bright));
    opts.appendChild(labelled('Units', windU, rainU));
    bar.appendChild(tabs); bar.appendChild(opts);

    var stage = el('div', { 'class': 'wr-stage' });
    var mapEl = el('div', { 'class': 'wr-map' });
    var status = el('div', { 'class': 'wr-status' }, '<span class="wr-dot"></span><span data-i18n="Loading…">Loading…</span>');
    var alertEl = el('div', { 'class': 'wr-alert' });
    var keys = el('div', { 'class': 'wr-keys' });
    var radarKey = el('div', { 'class': 'wr-key' }), windKey = el('div', { 'class': 'wr-key' });
    keys.appendChild(radarKey); keys.appendChild(windKey);
    var timeline = el('div', { 'class': 'wr-timeline' });
    var play = el('button', { 'class': 'wr-play', type: 'button' });
    var steps = el('div', { 'class': 'wr-steps' });
    var when = el('div', { 'class': 'wr-when' }, '<b>&nbsp;</b><span>&nbsp;</span>');
    timeline.appendChild(play); timeline.appendChild(steps); timeline.appendChild(when);
    [mapEl, status, alertEl, keys, timeline].forEach(function(x){ stage.appendChild(x); });
    var footer = el('div', { 'class': 'wr-footer' }, '<span class="wr-credits"></span> <span data-i18n="Drag to pan, scroll or pinch to zoom; the amber pin marks the weather station.">Drag to pan, scroll or pinch to zoom; the amber pin marks the weather station.</span>');
    root.appendChild(bar); root.appendChild(stage); root.appendChild(footer);

    var rm = null, cfg = null;
    function setStatus(cls, text){ status.firstChild.className = 'wr-dot' + (cls ? ' ' + cls : ''); status.lastChild.textContent = text; }
    function setButton(k){
      var on = rm.on[k], off = !rm.on.radar && (k === 'arrows' || k === 'cells' || k === 'lightning');
      buttons[k].className = (on ? btnOn : btnClass) + (off ? ' wr-off' : '');
      buttons[k].setAttribute('aria-pressed', on ? 'true' : 'false');
      buttons[k].title = off ? T('Drawn on the radar: turn Radar on') : '';
    }
    function setButtons(){ LAYERS.forEach(function(l){ setButton(l[0]); }); }
    function playIcon(playing){
      play.innerHTML = playing
        ? '<svg width="11" height="11" viewBox="0 0 12 12" aria-hidden="true"><rect x="2" y="1" width="3" height="10" fill="currentColor"/><rect x="7" y="1" width="3" height="10" fill="currentColor"/></svg>'
        : '<svg width="11" height="11" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 1 L11 6 L2.5 11 Z" fill="currentColor"/></svg>';
      play.setAttribute('aria-label', playing ? T('Pause the radar') : T('Play the radar'));
    }
    function drawSteps(frames){
      steps.innerHTML = '';
      frames.forEach(function(f, i){
        var b = el('button', { type: 'button', 'class': 'wr-step' + (f.kind === 'nowcast' ? ' nowcast' : ''), 'aria-label': rm.label(i).join(', ') });
        b.addEventListener('click', function(){ rm.stop(); rm.show(i); });
        steps.appendChild(b);
      });
    }
    function onShow(idx){
      Array.prototype.forEach.call(steps.children, function(b, k){ b.classList.toggle('on', k === idx); b.classList.toggle('seen', k <= idx); });
      var lb = rm.label(idx);
      when.innerHTML = '<b>' + esc(lb[0]) + '</b><span>' + esc(lb[1]) + '</span>';
      when.classList.toggle('nowcast', rm.radarFrames[idx].kind === 'nowcast');
    }
    function setRadarKey(){
      radarKey.style.display = rm && rm.on.radar ? 'block' : 'none';
      if (rm && rm.on.radar) radarKey.innerHTML = R.radarKeyHtml(rm.scheme);
    }
    // the wind key: the model's wind at the station beside the station's own (or a dash: none recent)
    function setWindKey(){
      if (!rm) return;
      windKey.style.display = rm.on.wind ? 'block' : 'none';
      if (!rm.on.wind) return;
      var model = rm.modelHere(), parts = [];
      if (model !== null) parts.push(esc(T('Model at the station')) + ' ' + R.windText(model));
      if (rm.cfg.station_wind !== false)
        parts.push(esc(T('station')) + ' ' + (rm.ownData ? R.windText(rm.ownData.speed) : '\u2014'));
      var line = parts.length ? '<div style="margin-top:3px">' + parts.join(' \u00B7 ') + '</div>' : '';
      if (rm.wind.failed && !rm.wind.grid)
        windKey.innerHTML = esc(T('Wind unavailable (Open-Meteo)')) + ' \u00B7 ' + esc(rm.wind.failed) + line;
      else
        windKey.innerHTML = R.windKeyHtml(line);
    }
    function credits(){ if (rm) footer.querySelector('.wr-credits').innerHTML = rm.credits(true); }
    function onAlertHere(here){
      if (!here.length) { alertEl.style.display = 'none'; return; }
      var p = here[0].properties || {};
      alertEl.innerHTML = '<b>' + esc(T('Warning at the station')) + '</b>' + esc(R.alertTitle(p)) +
        (here.length > 1 ? ' (+' + (here.length - 1) + ' ' + esc(T('more')) + ')' : '');
      alertEl.style.borderLeftColor = R.alertColour(p);
      alertEl.style.display = 'block';
    }
    // the map reaches down to the bottom of the window (data-height="fill")
    function fit(){
      var h = root.getAttribute('data-height') || 'fill';
      if (h === 'fill') {
        var top = stage.getBoundingClientRect().top + window.pageYOffset;
        h = Math.max(420, window.innerHeight - Math.min(top, window.innerHeight * 0.4) - footer.offsetHeight - 24);
      }
      stage.style.height = parseInt(h, 10) + 'px';
      if (rm) rm.resize();
    }
    function watchRadarJson(){
      if (document.hidden) return;
      R.jsonData('radar.json').then(function(j){
        var seen = cfg && cfg.frame_time;
        rm.setConfig(j); cfg = j; credits();
        if (j.frame_time && j.frame_time !== seen) rm.loadFrames();
      }).catch(function(){});
    }

    playIcon(false);
    fit();
    window.addEventListener('resize', function(){ clearTimeout(fit.t); fit.t = setTimeout(fit, 150); });

    R.start({ own: root.getAttribute('data-own') === 'true', root: root }).then(function(c){
      cfg = c;
      rm = new R.RadarMap(mapEl, cfg, 'page', {
        onFrames: drawSteps, onShow: onShow, onPlay: playIcon, onStatus: setStatus, onAlertHere: onAlertHere, onWind: setWindKey,
        onUnits: function(){ windU.value = R.windUnit(); rainU.value = R.rainUnit(); setWindKey(); setRadarKey(); },
        onScheme: function(n){ scheme.value = String(n); setRadarKey(); },
        onBase: function(b){ bright.value = String(b); credits(); }
      });
      R.watchTheme(function(t){ if (rm) rm.setTheme(t); }, root, root.getAttribute('data-theme-fixed'));
      // the station's wind as the skin's report saw it (a second source beside station.json)
      if (root.getAttribute('data-station-wind')) { rm.setPageWind(root.getAttribute('data-station-wind')); rm.readOwn(); }
      rm.on.alerts = true;
      scheme.value = String(rm.scheme); windU.value = R.windUnit(); rainU.value = R.rainUnit();
      setButtons(); setRadarKey(); setWindKey(); credits();
      // wind starts off (Open-Meteo's usage limits); turned on, it lasts only while the page is open
      rm.loadFrames(0);          // plays once through, then rests on the latest radar
      rm.loadAlerts();
      rm.map.on('moveend', function(){ if (rm.on.alerts) rm.loadAlerts(); });
      setInterval(function(){ if (!document.hidden) { rm.loadFrames(); if (rm.on.alerts) rm.loadAlerts(); } }, REFRESH_MS);
      setInterval(watchRadarJson, CFG_POLL_MS);
      setInterval(function(){ if (!document.hidden) rm.readOwn(); }, 60 * 1000);
      setInterval(function(){ if (rm.on.wind && !document.hidden) rm.refreshWind(); }, 15 * 60 * 1000);
      document.addEventListener('visibilitychange', function(){ if (!document.hidden) { rm.loadFrames(); rm.readOwn(); } });
      fit();
    }).catch(function(e){
      R.watchTheme(function(){}, root, root.getAttribute('data-theme-fixed'));
      setStatus('error', T('Radar unavailable') + ' (' + (e.leaflet ? e.message : e.status === 404 ? 'jsondata/radar.json' : e.message) + ')');
      console.warn('weewx-radar:', e.message);
    });

    function toggle(k){
      if (!rm || (!rm.on.radar && (k === 'arrows' || k === 'cells' || k === 'lightning'))) return;
      rm.on[k] = !rm.on[k];
      setButtons();
      if (k === 'satellite') rm.buildSatellite();
      else if (k === 'wind') rm.setWind(rm.on.wind);
      else if (k === 'coverage') rm.buildCoverage();
      else if (k === 'alerts') rm.loadAlerts();
      else rm.buildRadar();        // radar, arrows, cells, lightning are all in the radar tiles
      setRadarKey(); credits();
      rm.show(rm.idx < 0 ? rm.nowIdx : rm.idx);
    }
    tabs.addEventListener('click', function(e){
      var b = e.target.closest('[data-layer]');
      if (b) { e.preventDefault(); toggle(b.getAttribute('data-layer')); }
    });
    tabs.addEventListener('keydown', function(e){
      var b = e.target.closest('[data-layer]');
      if (b && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); toggle(b.getAttribute('data-layer')); }
    });
    // a page brought back by the Back button opens with wind off too, as a fresh one does
    window.addEventListener('pageshow', function(e){
      if (e.persisted && rm && rm.on.wind) { rm.on.wind = false; rm.setWind(false); setButtons(); setWindKey(); credits(); }
    });
    play.addEventListener('click', function(){ if (!rm) return; if (rm.timer) rm.stop(); else rm.play(FRAME_MS); });
    // Colours, Map and Units are remembered in this browser; the widgets on the site follow them.
    scheme.addEventListener('change', function(){ R.store('radarColourScheme', scheme.value); if (rm) rm.setScheme(+scheme.value); });
    bright.addEventListener('input', function(){ R.store('radarMapBrightness', bright.value); if (rm) rm.setBase(); });
    windU.addEventListener('change', function(){ R.store('radarWindUnit', windU.value); if (rm) rm.refreshOwn(); setWindKey(); });
    rainU.addEventListener('change', function(){ R.store('radarRainUnit', rainU.value); setRadarKey(); });
  }

  function all(){ Array.prototype.forEach.call(document.querySelectorAll('[data-weewx-radar-page]'), mount); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', all); else all();
  window.WeewxRadarPage = { mount: mount };
})();
