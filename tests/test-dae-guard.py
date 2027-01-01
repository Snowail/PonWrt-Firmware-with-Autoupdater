#!/usr/bin/env python3
"""Native DAE parser and ARM64 strict gate against synthetic config only."""
import json,os,subprocess,tempfile,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve();q=Path(sys.argv[2]).resolve();repo=Path(__file__).resolve().parents[1]
env={**os.environ,'LUA_PATH':f'{root}/usr/lib/lua/?.lua;{repo}/overlay/usr/lib/lua/?.lua;;','LUA_CPATH':f'{root}/usr/lib/lua/?.so;;'}
arm=lambda exe,*args:[q,'-L',root,root/exe,*map(str,args)]
rpc=repo/'overlay/usr/libexec/rpcd/ponwrt.dae_guard'
base=(repo/'tools/dae-preinstall/config.dae').read_text()
good='pname(smartdns) -> must_direct'
cases={
 'canonical':(good,True),'list':('pname(curl, smartdns) -> must_direct',True),
 'quoted':('pname("smartdns", curl) -> must_direct',True),
 'comment-before':('# ignored dport(53) -> direct\n  '+good,True),
 'fallback-before':('fallback: direct\n  '+good,True),
 'missing':('dport(53) -> direct',False),'comment':('# '+good+'\n  dport(53) -> direct',False),
 'ordinary-direct':('pname(smartdns) -> direct',False),
 'only-port':('pname(smartdns) && dport(53) -> must_direct',False),
 'only-protocol':('pname(smartdns) && l4proto(udp) -> must_direct',False),
 'negated':('!pname(smartdns) -> must_direct',False),
 'preempted':('dport(53) -> direct\n  '+good,False),
 'generic-first':('ipversion(4,6) -> direct\n  '+good,False),
 'wrong-name':('pname(smartdns-helper) -> must_direct',False),
}
with tempfile.TemporaryDirectory() as d:
 t=Path(d)
 def guard(text,**extra):
  p=subprocess.run(arm('usr/bin/lua5.1',rpc,'call','draft'),env=env,input=json.dumps({'text':text,'ubus_rpc_session':'a'*32,**extra}),capture_output=True,text=True,check=True)
  return json.loads(p.stdout)
 for name,(rule,want) in cases.items():
  cfg=base.replace(good,rule)
  if name=='fallback-before':cfg=cfg.replace('\n  fallback: must_direct','')
  r=guard(cfg);assert r['ok'] is want,(name,r)
  if want:
   path=t/(name+'.dae');path.write_text(cfg);path.chmod(0o600)
   proc=subprocess.run(arm('usr/bin/dae','validate','-c',path),env=env,capture_output=True,text=True)
   assert proc.returncode==0,(name,proc.stdout,proc.stderr)
 # Root rules append included child rules regardless of textual include placement.
 child=t/'child.dae';child.write_text('routing {\n dport(53) -> direct\n}\n');child.chmod(0o600)
 cfg='include {\n child.dae\n}\n'+base
 main=t/'include.dae';main.write_text(cfg);main.chmod(0o600)
 assert guard(cfg)['ok'];assert subprocess.run(arm('usr/bin/dae','validate','-c',main),env=env,capture_output=True).returncode==0
 assert not guard('dns { routing { request { '+good+' } } }\n'+base.replace(good,'dport(53) -> direct'))['ok']
 assert not guard(base,extra='bad')['ok'];assert not guard(base,ubus_rpc_session='fake')['ok']
 assert not guard(base.replace(good,'# '+good))['ok']
 print('PASS actual signed ARM64 DAE 2.1.3 syntax and strict first effective process guard: bare/list/quoted, comments, includes, negation, preceding/port/protocol/direct negatives, RPC transport')
