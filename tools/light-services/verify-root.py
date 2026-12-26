#!/usr/bin/env python3
import hashlib,json,stat,sys,re
from pathlib import Path
HERE=Path(__file__).resolve().parent;L=json.loads((HERE/'inputs.json').read_text())
root,manifest=map(Path,sys.argv[1:]);rows=dict(l.split(' - ',1) for l in manifest.read_text().splitlines())
for p in L['packages']:assert rows.get(p['name'])==p['version'],p['name']
assert not any(n=='lucky' or n.startswith(('luci-app-lucky','luci-i18n-lucky-')) for n in rows)
for rel in ('usr/bin/lucky','etc/init.d/lucky','usr/libexec/lucky-watchdog','usr/lib/lua/luci/lucky_core.lua'):assert not (root/rel).exists(),rel
remote_menus=json.loads((HERE.parent/'remote-access/inputs.json').read_text())['menu_sha256']
for rel,h in (L['hardened_payload_sha256']|L['public_payload_sha256']).items():
    # Only three separately locked menu files may be relocated after staging.
    if rel in remote_menus:h=remote_menus[rel]
    p=root/rel;assert p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==h,rel
    m=0o600 if rel.startswith('etc/config/') else 0o755 if rel in ('etc/init.d/xfrpc','usr/bin/ddns') else 0o644
    assert stat.S_IMODE(p.stat().st_mode)==m,rel
assert hashlib.sha256((root/'etc/apk/keys/immortalwrt-snapshots.pem').read_bytes()).hexdigest()==L['public_key_sha256']
assert (root/'etc/apk/keys/ponwrt-lucky-v1.pem').is_file()
assert (root/'etc/apk/repositories.d/ponwrt-lucky.list').is_file()
print('PASS 14 approved lightweight packages, neutral configs, optional Lucky source/key and no Lucky runtime')
