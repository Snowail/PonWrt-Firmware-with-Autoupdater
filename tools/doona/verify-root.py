#!/usr/bin/env python3
import hashlib,json,sys
from pathlib import Path
root,manifest,work=map(Path,sys.argv[1:])
installed={line.split(' - ',1)[0]:line.split(' - ',1)[1] for line in manifest.read_text().splitlines() if ' - ' in line}
for pin in (work/'pin.txt').read_text().splitlines():
 n,v=pin.split('=',1);assert installed.get(n)==v,(n,installed.get(n),v)
for n in ('doona-fonts','doona-precompressed','stunnel'):assert n not in installed,n
for rel,row in json.loads((work/'attestation.json').read_text()).items():
 p=root/rel;assert p.is_file() and not p.is_symlink(),rel
 assert hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==row['sha256'],rel
 assert oct(p.stat().st_mode&0o777)==row['mode'],rel
assert not list((root/'etc/rc.d').glob('S*ponwrt-doona')),'default service enabled'
cfg=root/'etc/dae/config.dae';assert cfg.is_file() and 'PONWRT DOONA BEGIN' not in cfg.read_text(),'default API enabled'
print('PASS final Doona/APK runtime assets, licenses, no duplicated font/precompression, default off')
