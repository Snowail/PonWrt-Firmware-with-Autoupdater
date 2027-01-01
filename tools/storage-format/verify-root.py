#!/usr/bin/env python3
"""Prove exact final installed storage format binaries and package ownership."""
import argparse, json, os
from pathlib import Path
from stage import LOCK,check_paths
p=argparse.ArgumentParser();p.add_argument('rootfs',type=Path);p.add_argument('manifest',type=Path);p.add_argument('staged',type=Path);a=p.parse_args()
r=a.rootfs;att=json.loads((a.staged/'attestation.json').read_text());rows=dict(x.strip().split(' - ',1) for x in a.manifest.read_text().splitlines() if ' - ' in x)
assert att['schema']==1 and all(rows.get(n)==v for n,v in att['pins'].items())
assert rows['kernel']==att['kernel_abi']
for row in LOCK['packages']:
    check_paths(r,row['paths'])
    owners=(r/'lib/apk/packages'/(row['name']+'.list')).read_text().splitlines()
    assert all('/'+path in owners for path in row['paths'])
for x in ('sfdisk','mkfs.fat','mkfs.exfat','mkfs.ext4','resize2fs'):
    f=r/'usr/sbin'/x;assert f.is_file() and os.access(f,os.X_OK),x
print('PASS final storage format providers, exact binary bytes, filesystem kmod ABI and owning package manifests')
