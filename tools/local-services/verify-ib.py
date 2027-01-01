#!/usr/bin/env python3
"""Audit actual Image Builder APKs for local utilities; no package operations."""
import json, re, subprocess, sys
from pathlib import Path

root=Path(sys.argv[1])
required=set(Path(__file__).with_name('packages.txt').read_text().split())
metadata=(root/'.packageinfo').read_text()
known=set(re.findall(r'^Package:\s*(\S+)',metadata,re.M))
apk=root/'staging_dir/host/bin/apk'
details={}
for path in (root/'packages').glob('*.apk'):
    if not any(path.name.startswith(name+'-') for name in required|{'kernel'}):
        continue
    info=json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(path)]))['info']
    if info['name'] in details:
        raise SystemExit(f"Multiple APKs for {info['name']}")
    details[info['name']]=info
missing=required-set(details)
missing_meta=required-known
if missing or missing_meta:
    raise SystemExit(f"Missing exact Image Builder APKs: {sorted(missing)}; missing package metadata: {sorted(missing_meta)}. Rebuild both selected SoC bases rather than mixing kmods.")
kernel=details['kernel']['version']
for name in sorted(required):
    if name.startswith('kmod-') and 'kernel='+kernel not in details[name]['depends']:
        raise SystemExit(f"{name}: ABI does not match {kernel}")
print("PASS selected local utilities exist with exact kernel ABI",kernel)
