#!/usr/bin/env python3
"""Actual ARM64 fw4 parser from verified rootfs; no firewall/kernel action."""
import argparse,json,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('rootfs',type=Path);p.add_argument('qemu',type=Path);a=p.parse_args();root=a.rootfs.resolve()
with tempfile.TemporaryDirectory() as tmp:
 f=Path(tmp)/'fixture.json';subprocess.run(['node','tests/test-basic-firewall-model.js',str(f)],check=True)
 fixture=json.loads(f.read_text());program='''
let fw=require("fw4");
let fixture=json(fs.readfile(ARGV[0]));
fw.state={zones:[{name:"wan",dflags:{},masq:true},{name:"lan",dflags:{}}],ipsets:[],redirects:[],rules:[]};
fw.cursor={get_all:(conf,sid)=>filter(fixture.rows,r=>r[".name"]==sid)[0]};
for (let r in fixture.rows) fw.parse_redirect(r);
printf("%J",fw.state.redirects);
'''.replace('let fixture=json(fs.readfile(ARGV[0]));','let fs=require("fs");let fixture=json(fs.readfile('+json.dumps(str(f))+'));')
 out=subprocess.check_output([str(a.qemu.resolve()),'-L',str(root),str(root/'usr/bin/ucode'),'-L',str(root/'usr/lib/ucode'),'-L',str(root/'usr/share/ucode'),'-e',program],text=True)
 r=json.loads(out);assert r[0]['name']=='Existing explicit forward' and r[0]['chain']=='dstnat_wan' and r[0]['raddr']['addr']=='192.0.2.10'
 dmz=r[1:];assert len(dmz)==2*(len(fixture['rows'])-1);assert all(x['family']==4 and x['chain']=='dstnat_wan' and x['target']=='dnat' and x['raddr']['addr']=='192.0.2.20' and x['rport'] is None and not x['reflection'] for x in dmz)
 for proto in ('tcp','udp'):
  allports=set()
  for x in dmz:
   if x['proto']['name']!=proto:continue
   p=x['src_dport'];assert not p['invert'];allports.update(range(p['min'],p['max']+1))
  assert allports==set(range(1,65536))-set(fixture['ports'])
 print('PASS exact ARM64 native fw4 parser, original explicit DNAT first, all remaining IPv4 TCP/UDP ports except reserved admins, destination port preserved, no IPv6 or reflection')
