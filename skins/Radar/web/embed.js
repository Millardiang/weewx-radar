/*
##############################################################################################
# embed.js version 1.0.0-beta -- weewx-radar: the radar widget in any page
#  Copyright (C) 2026 Ian Millard, Sean Balfour
#  GPLv3
##############################################################################################
Put the radar in any page of any skin with two lines (the script's path
from that page to the radar's web folder):

    <div data-weewx-radar style="height:300px"></div>
    <script src="radar/embed.js" async></script>

Each element with data-weewx-radar becomes an iframe of widget.html,
filling the element (300 px high if the element has no height of its own).
Options, as attributes of the element:
    data-view="map"       map (default), strip (live map, timeline,
                          credits) or nowcast (the rain at the station)
    data-height="300"     height in px, if the element has none
    data-theme="dark"     light, dark or auto (default: follows the page's
                          <body class="dark|light">, else the visitor's system)
    data-skin="seasons"   the look of the radar page a click opens: seasons,
                          belchertown or divumwx (default: a plain look)
    data-page="radar.html"  open your own page instead (from the radar
                          folder: e.g. "../radar.html")
    data-lang, data-wind, data-rain, data-zoom   as widget.html's parameters
*/
(function(){
  'use strict';
  var me = document.currentScript;
  var base = me && me.src ? me.src.replace(/embed\.js(\?.*)?$/, '') : '';
  function build(el){
    if (el.getAttribute('data-weewx-radar-done')) return;
    el.setAttribute('data-weewx-radar-done', '1');
    var q = [];
    ['view', 'theme', 'lang', 'wind', 'rain', 'zoom', 'scheme', 'skin', 'page'].forEach(function(k){
      var v = el.getAttribute('data-' + k);
      if (v) q.push(k + '=' + encodeURIComponent(v));
    });
    if (!el.style.height && !el.clientHeight) el.style.height = (parseInt(el.getAttribute('data-height'), 10) || 300) + 'px';
    if (!el.style.position) el.style.position = 'relative';
    var f = document.createElement('iframe');
    f.src = base + 'widget.html' + (q.length ? '?' + q.join('&') : '');
    f.title = el.getAttribute('data-title') || 'Radar';
    f.loading = 'lazy';
    f.setAttribute('allowtransparency', 'true');
    f.style.cssText = 'display:block;width:100%;height:100%;border:0;border-radius:inherit;background:transparent';
    el.appendChild(f);
  }
  function all(){ Array.prototype.forEach.call(document.querySelectorAll('[data-weewx-radar]'), build); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', all); else all();
})();
