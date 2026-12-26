#!/usr/bin/env python3
"""Verify final menus, ACL/view bytes and exact ZeroTier UI package."""
import json,sys,stat
from pathlib import Path
from routes import *
def verify(root,manifest):
    lock=json.loads(LOCK.read_text())
    rows=dict(l.split(' - ',1) for l in manifest.read_text().splitlines())
    zp=lock['zerotier_package'];check(rows.get(zp['name'])==zp['version'],'wrong ZeroTier UI version')
    expected=lock['menu_sha256']|{p:h for p,h in zp['original_payload_sha256'].items() if p!=menu_path('zerotier')}|{p:h for p,h in lock['light_original_sha256'].items() if p.startswith(ACL)}
    for rel,h in expected.items():
        p=root/rel;check(p.is_file() and not p.is_symlink() and sha(p)==h and stat.S_IMODE(p.stat().st_mode)==0o644,'remote access root payload mismatch '+rel)
    # Independently check there are no duplicate route registrations in
    # all JSON menu files (including old package menu names).
    seen={}
    keys=set()
    for filename in lock['menu_sha256']:
        keys.update(json.loads((root/filename).read_text()))
    for p in (root/MENU).glob('*.json'):
        for k in json.loads(p.read_text()):
            if k in keys:
                check(k not in seen,'duplicate remote-access route '+k)
                seen[k]=p.name
    check(set(seen)==keys,'missing remote-access route')
    print('PASS four independent native remote access tabs + ZeroTier nested tabs and untitled original URLs')
if __name__=='__main__':verify(*map(Path,sys.argv[1:]))
