#!/usr/bin/env python3
"""Parse and install the actual installed target guard in a NEW network namespace.
No host/global/real-router rules, no service listener, no external network.
"""
import argparse,json,os,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('rootfs',type=Path);p.add_argument('qemu',type=Path);a=p.parse_args();root=a.rootfs.resolve()
# Explicit isolation is required even for the syntax-check transaction.
assert os.stat('/proc/self/ns/net').st_ino!=os.stat('/proc/1/ns/net').st_ino,'must run inside sudo unshare --net'
env={**os.environ,'LUA_PATH':str(root/'usr/lib/lua/?.lua')+';'+str(root/'usr/lib/lua/?/init.lua')+';;','LUA_CPATH':str(root/'usr/lib/lua/?.so')+';;'}
for protocol in ('ftp','smb'):
 code="local m=require('luci.ponwrt_fileshare');io.write(m.guard_config('"+protocol+"',{device='br-lan',ip='192.0.2.1',cidr='192.0.2.0/24'}))"
 rules=subprocess.check_output([str(a.qemu.resolve()),'-L',str(root),str(root/'usr/bin/lua5.1'),'-e',code],env=env)
 table='ponwrt_share_'+protocol
 subprocess.run(['nft','--check','-f','-'],input=rules,check=True)
 subprocess.run(['nft','-f','-'],input=rules,check=True)
 try:
  tree=json.loads(subprocess.check_output(['nft','-j','list','table','inet',table]))['nftables']
  chain=[e['chain'] for e in tree if 'chain'in e];rs=[e['rule'] for e in tree if 'rule'in e]
  assert len(chain)==1 and chain[0]['hook']=='input' and chain[0]['prio']==-10 and chain[0]['policy']=='accept'
  assert len(rs)==5 and 'return' in rs[0]['expr'][-1] and all('drop' in r['expr'][-1] for r in rs[1:])
  # The early exception is only conntrack reply traffic; no accept or NAT.
  assert 'reply' in json.dumps(rs[0]) and 'established' in json.dumps(rs[0])
  assert all('accept'not in r['expr'][-1] for r in rs)
 finally:subprocess.run(['nft','delete','table','inet',table],check=True)
 print('PASS actual target-generated nft guard syntax/chain semantics in isolated namespace: '+protocol)
