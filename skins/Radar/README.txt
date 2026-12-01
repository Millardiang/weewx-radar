weewx-radar -- the master copy of the radar's web files (web/).

This is not a report skin: nothing in weewx.conf uses it as one. The
installer copies web/ to HTML_ROOT/radar/, and the radar service
(bin/user/weewx_radar.py) copies it again when weewxd starts if the
served copy is missing files or is of another version ([Radar] sync_web).

To change a page, edit HTML_ROOT/radar/ (your changes stay until the next
version of weewx-radar is installed) or this copy (then delete
HTML_ROOT/radar/VERSION and restart weewxd).

https://github.com/Millardiang/weewx-radar
