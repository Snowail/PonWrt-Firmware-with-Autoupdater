#!/usr/bin/env python3
"""Verify/copy only the exact audited Graphite 1.0 native patch selection."""
import argparse,hashlib,json,subprocess
from pathlib import Path
R=Path(__file__).resolve().parents[3]
def sha(b):return hashlib.sha256(b).hexdigest()
p=argparse.ArgumentParser();p.add_argument('--openwrt',type=Path,required=True);p.add_argument('--apply',action='store_true');a=p.parse_args()
base=a.openwrt.resolve();dest=base/'target/linux/airoha/patches-6.18';assert dest.is_dir() and not dest.is_symlink()
assert subprocess.check_output(['git','-C',str(base),'rev-parse','HEAD'],text=True).strip()=='c2dec6dfb81255ba739eec13f186573318316fb8'
selection=(R/'docs/build/kernel-patch-selection-r11.json').read_bytes();assert sha(selection)=='fa880488599ad753744e99c81cc23b2115a2e29f76da94220358586c757603f6'
s=json.loads(selection);assert len(s['ordered_patches'])==15 and s['kernel_source']=='b5c78c2e7d8ea401ebf9bebfd1ffe10cc222ca1c'
planned={}
for x in s['ordered_patches']:
 source=R/x['repository_path'];assert source.is_file() and not source.is_symlink();raw=source.read_bytes();assert sha(raw)==x['source_sha256']
 data=raw
 if x['transform']:
  assert x['transform']['method']=='context-only-single-anchor-rebase'
  old=x['transform']['old_context'].encode();new=x['transform']['after_context'].encode();assert raw.count(old)==1;data=raw.replace(old,new,1)
  assert [l for l in raw.splitlines()if l.startswith((b'+',b'-'))]==[l for l in data.splitlines()if l.startswith((b'+',b'-'))]
 assert sha(data)==x['staged_sha256'];target=dest/x['staged_name'];assert target.parent==dest and target not in planned and not target.is_symlink()
 assert not target.exists() or target.read_bytes()==data,('existing patch differs',target.name)
 planned[target]=data
unknown=set(dest.glob('999-z*.patch'))-set(planned);assert not unknown,('unexpected Graphite patch selection',sorted(x.name for x in unknown))
for target,data in planned.items():
 if a.apply and not target.exists():target.write_bytes(data)
 if a.apply:assert sha(target.read_bytes())==sha(data)
 print('verified',target.name,sha(data))
print('PASS exact 15-patch r11 selection; '+('copied verified patches only' if a.apply else 'read-only check'))
