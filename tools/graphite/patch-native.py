#!/usr/bin/env python3
import json,sys
from pathlib import Path
menu=Path(sys.argv[1]);pkg=Path(sys.argv[2])
d=json.loads(menu.read_text())
assert d["admin/status"]["action"]["preferred"]=="overview"
d["admin/status"]["action"]["preferred"]="ponwrt-home"
menu.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n")
s=pkg.read_text()
a="const mount = L.toArray(data[0].filter(function(m) { return m.mount === '/' || m.mount === '/overlay' }))"
assert s.count(a)==1
s=s.replace(a,"const overlay = L.toArray(data[0]).find(m=>m.mount === '/overlay');\n\t\tconst summary = document.getElementById('ponwrt-overlay-space');\n\t\tif (summary) summary.textContent = overlay && Number.isFinite(overlay.free) && overlay.size > 0 ? _('%1024mB free of %1024mB').format(overlay.free, overlay.size) : _('Unavailable');\n\t\t"+a)
a="E('label', {'id': 'disk-space-label'}, _('Disk space') + ':'),"
assert s.count(a)==1
s=s.replace(a,a+"\n\t\t\t\t\tE('div', {'class':'pg-muted'}, ['/overlay: ', E('strong',{'id':'ponwrt-overlay-space'}, _('Unknown'))]),")
pkg.write_text(s)
