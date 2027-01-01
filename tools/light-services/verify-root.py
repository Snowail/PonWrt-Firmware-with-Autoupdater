#!/usr/bin/env python3
import hashlib,json,stat,sys,re
from pathlib import Path
HERE=Path(__file__).resolve().parent;L=json.loads((HERE/'inputs.json').read_text())
root,manifest=map(Path,sys.argv[1:]);rows=dict(l.split(' - ',1) for l in manifest.read_text().splitlines())
first_party=rows.get('ponwrt-ui-services')=='2.0.0-r1'
migration=json.loads((root/'usr/share/ponwrt/service-ui.json').read_text()) if first_party else None
for p in L['packages']:
    name=p['name']
    if first_party and name in migration['packages']:
        assert name not in rows and migration['packages'][name]['version']==p['version'], name
    else: assert rows.get(name)==p['version'],name
assert not any(n=='lucky' or n.startswith(('luci-app-lucky','luci-i18n-lucky-')) for n in rows)
for rel in ('usr/bin/lucky','etc/init.d/lucky','usr/libexec/lucky-watchdog','usr/lib/lua/luci/lucky_core.lua'):assert not (root/rel).exists(),rel
remote_menus=json.loads((HERE.parent/'remote-access/inputs.json').read_text())['menu_sha256']
for rel,h in (L['hardened_payload_sha256']|L['public_payload_sha256']).items():
    # Only three separately locked menu files may be relocated after staging.
    if rel in remote_menus and rows.get('ponwrt-ui-services') not in ('3.0.0-r1','3.1.0-r1','3.2.0-r11'):h=remote_menus[rel]
    if first_party and rel in ('www/luci-static/resources/view/xfrpc.js','www/luci-static/resources/view/natmap.js','www/luci-static/resources/view/ddns/overview.js'):
        h=migration['ownership'][rel]['installed_sha256']
    p=root/rel;assert p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==h,rel
    m=0o600 if rel.startswith('etc/config/') else 0o755 if rel in ('etc/init.d/xfrpc','usr/bin/ddns') else 0o644
    assert stat.S_IMODE(p.stat().st_mode)==m,rel
assert hashlib.sha256((root/'etc/apk/keys/immortalwrt-snapshots.pem').read_bytes()).hexdigest()==L['public_key_sha256']
assert (root/'etc/apk/keys/ponwrt-lucky-v1.pem').is_file()
assert (root/'etc/apk/repositories.d/ponwrt-lucky.list').is_file()
for rel,digest in L['lldp_binary_sha256'].items():
    p=root/rel;assert p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==digest,rel
for rel,target in L['lldp_runtime_symlinks'].items():
    p=root/rel;assert p.is_symlink() and str(p.readlink())==target,rel
print('PASS 16 approved lightweight packages, neutral configs, optional Lucky source/key and no Lucky runtime')
print('PASS exact signed LLDP 1.0.22-r2/libcap 2.78-r1 actual runtime bytes and symlinks')
