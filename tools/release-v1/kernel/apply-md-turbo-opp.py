#!/usr/bin/env python3
"""Verify or apply the standard MD-only r11 DT derivative; never builds/flashes."""
import argparse,hashlib,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--openwrt',type=Path,required=True);p.add_argument('--apply',action='store_true');a=p.parse_args()
base=a.openwrt.resolve();repo=Path(__file__).resolve().parents[3]
assert subprocess.check_output(['git','-C',str(base),'rev-parse','HEAD'],text=True).strip()=='c2dec6dfb81255ba739eec13f186573318316fb8'
rel='target/linux/airoha/dts/an7581-nokia_xg-040g-md-ubi.dts';target=base/rel;assert target.is_file() and not target.is_symlink()
patch=repo/'tools/release-v1/kernel/optional/graphite-md-turbo-opp.patch'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(patch)=='a5425b61700df46a1e167112dea252615c6414296778cd64676951f5193ed7c6'
old='448f6181721f4579c3e5ba42836813b5a844ad612e9af846bc90651235c8ebfb';new='1a099fabff2a6e5b310637df0b62e4a8aa1d3711f54ff01e801bb8163341f2d2'
if sha(target)==new:print('PASS already applied exact standard MD DT derivative');raise SystemExit(0)
assert sha(target)==old,'Prepare exact r11 standard MD DTS first; no generic board changes.'
with tempfile.TemporaryDirectory() as d:
 t=Path(d)/rel;t.parent.mkdir(parents=True);t.write_bytes(target.read_bytes());subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(patch)],cwd=d,check=True);assert sha(t)==new
 if a.apply:target.write_bytes(t.read_bytes());assert sha(target)==new
print('PASS exact standard MD DT derivative, '+('applied' if a.apply else 'read-only'))
