#!/usr/bin/env python3
"""Exact signed lldpd config and target ARM64 libuci/jsonfilter, isolated paths."""
import argparse, json, os, shlex, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--rootfs',type=Path,required=True);ap.add_argument('--lldpd-root',type=Path);ap.add_argument('--qemu',type=Path,default=Path('/usr/bin/qemu-aarch64-static'));a=ap.parse_args()
 r=a.rootfs.resolve();pkg=(a.lldpd_root or r).resolve();stock=(pkg/'etc/config/lldpd').read_bytes()
 import hashlib
 assert hashlib.sha256(stock).hexdigest()=='eb8dddcfc3a4978836fb90615de04d82e7c65b0b6b7ba331ffe89947ffd5f719'
 native=(pkg/'etc/init.d/lldpd').read_text()
 assert "config_get_bool readonly_mode" in native and "procd_append_param command '-r'" in native
 assert 'configure system interface pattern $ifnames' in native
 for label,ports,custom,expected in [('stock',['lan1','lan2','lan2','wan','*','lanX'],False,0),('no board',['wan','*'],False,1),('custom',['lan1'],True,0)]:
  with tempfile.TemporaryDirectory() as td:
   t=Path(td);conf=t/'config';stage=t/'stage';override=t/'override';bindir=t/'bin'
   for x in [conf,stage,override,bindir]:x.mkdir()
   raw=stock+(b"\n# administrator configuration\n" if custom else b'');(conf/'lldpd').write_bytes(raw)
   board=t/'board.json';board.write_text(json.dumps({'network':{'lan':{'ports':ports}}}))
   disable=t/'disabled';fake=t/'lldpd-init';fake.write_text('#!/bin/sh\n[ "$1" = disable ] && touch '+shlex.quote(str(disable))+'\n');fake.chmod(0o755)
   uci=[str(a.qemu),'-L',str(r),str(r/'sbin/uci'),'-c',str(conf),'-C',str(override),'-t',str(stage)]
   for name,cmd in [('uci',uci),('jsonfilter',[str(a.qemu),'-L',str(r),str(r/'usr/bin/jsonfilter')])]:
    path=bindir/name;path.write_text('#!/bin/sh\nexec '+shlex.join(cmd)+' "$@"\n');path.chmod(0o755)
   script=(ROOT/'overlay/etc/uci-defaults/91-ponwrt-lldp').read_text().replace('/usr/sbin/lldpd',str(pkg/'usr/sbin/lldpd')).replace('/etc/config/lldpd',str(conf/'lldpd')).replace('/etc/board.json',str(board)).replace('/etc/init.d/lldpd',str(fake))
   f=t/'apply.sh';f.write_text(script);env={**os.environ,'PATH':str(bindir)+':'+os.environ['PATH']}
   rc=subprocess.run(['/bin/sh',str(f)],env=env).returncode;assert rc==expected,(label,rc)
   def get(v):
    return subprocess.check_output(uci+['-q','get','lldpd.config.'+v],text=True).strip()
   if label=='stock':
    assert not disable.exists()
    assert get('readonly_mode')=='1' and get('enable_lldp')=='1' and get('filter')=='0' and get('interface')=='lan1 lan2'
    for prot in ['cdp','fdp','edp','sonmp']:assert get('enable_'+prot)=='0'
   else:
    assert (conf/'lldpd').read_bytes()==raw
    assert disable.exists()==(label=='no board')
 print('PASS exact stock LLDP receive-only/multiple LAN ports, no WAN/wildcard, unknown board disables stock daemon, custom config retained; actual ARM64 UCI/jsonfilter.')
if __name__=='__main__':main()
