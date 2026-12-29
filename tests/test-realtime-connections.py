#!/usr/bin/env python3
"""Exercise production RPC with its actual ARM64 Lua + JSON library; redirect only the fixed proc source.
Usage: python3 tests/test-realtime-connections.py --qemu /path/to/qemu-aarch64 --rootfs /path/to/rootfs
Or run with native OpenWrt lua5.1 + luci.jsonc via --lua. No router or real connection data is read.
"""
import argparse,json,os,pathlib,subprocess,tempfile,time
BASE=pathlib.Path(__file__).resolve().parents[1]
RPC=BASE/'overlay/usr/libexec/rpcd/ponwrt.connections'
JS=BASE/'overlay/www/luci-static/resources/view/ponwrt/connections.js'
PRE="""local src=arg[1];local fixture=arg[2];local fixed=os.getenv('TEST_EARLY_LIMIT')
local raw_open=io.open;local opened=0
io.open=function(path,mode)
 if path=='/proc/sys/net/netfilter/nf_conntrack_count' then return {read=function() return '33000' end,close=function()end} end
 assert(path=='/proc/net/nf_conntrack' and mode=='r','unexpected file path or mode');opened=opened+1;assert(opened==1)
 if fixture=='MISSING' then return nil,'missing' end
 return raw_open(fixture,'r')
end
io.popen=function() error('no subprocess permitted') end; os.execute=io.popen
if fixed then local t=0;os.clock=function()t=t+1;return t end end
arg={arg[3],arg[4]};assert(loadfile(src))()
"""
V4="ipv4     2 tcp      6 120 ESTABLISHED src=192.168.1.9 dst=198.51.100.5 sport=49150 dport=443 packets=1 bytes=84 src=198.51.100.5 dst=203.0.113.7 sport=443 dport=33333 packets=2 bytes=100 [ASSURED] mark=0 use=1"
HW="ipv4     2 tcp      6 ESTABLISHED src=192.168.1.4 dst=198.51.100.5 sport=40222 dport=22 src=198.51.100.5 dst=192.168.1.4 sport=22 dport=40222 [HW_OFFLOAD] mark=0 use=3"
TW="ipv4     2 tcp      6 30 TIME_WAIT src=192.168.1.10 dst=192.168.1.15 sport=44800 dport=80 src=192.168.1.15 dst=192.168.1.10 sport=80 dport=44800 [ASSURED] use=1"
UDP6="ipv6 10 udp 17 22 src=2001:0db8:0000:0000:0000:0000:0000:0001 dst=2001:0db8:0000:0000:0000:0000:0000:0002 sport=50000 dport=53 [UNREPLIED] src=2001:0db8:0000:0000:0000:0000:0000:0002 dst=2001:0db8:0000:0000:0000:0000:0000:0001 sport=53 dport=50000 mark=0 use=1"
ICMP="ipv6 10 icmpv6 58 11 src=::1 dst=2001:db8::2 type=128 code=0 id=3 src=2001:db8::2 dst=::1 type=129 code=0 id=3 use=1"
SW="ipv4 2 udp 17 src=203.0.113.9 dst=203.0.113.7 sport=9999 dport=1000 src=192.168.1.8 dst=203.0.113.9 sport=2000 dport=9999 [OFFLOAD] use=1"
OTHER="ipv4 2 unknown 254 30 src=192.168.1.8 dst=192.168.1.4 src=192.168.1.4 dst=192.168.1.8 use=1"
def main():
 p=argparse.ArgumentParser(__doc__);p.add_argument('--qemu');p.add_argument('--rootfs',type=pathlib.Path);p.add_argument('--lua',default='lua5.1');a=p.parse_args()
 env=dict(os.environ);cmd=[a.lua]
 if a.qemu and a.rootfs:
  r=a.rootfs.resolve();cmd=[a.qemu,'-L',str(r),str(r/'usr/bin/lua5.1')]
  env['LUA_CPATH']=str(r/'usr/lib/lua/?.so');env['LUA_PATH']=str(BASE/'overlay/usr/lib/lua/?.lua')+';'+str(r/'usr/lib/lua/?.lua')
 acl=json.loads((BASE/'overlay/usr/share/rpcd/acl.d/luci-app-ponwrt-connections.json').read_text())
 assert list(acl)==['luci-app-ponwrt-connections'] and acl['luci-app-ponwrt-connections']['read']=={'ubus':{'ponwrt.connections':['snapshot'],'luci-rpc':['getHostHints']}}
 assert 'write' not in acl['luci-app-ponwrt-connections']
 menu=json.loads((BASE/'overlay/usr/share/luci/menu.d/luci-app-ponwrt-connections.json').read_text())['admin/pon/connections']
 assert menu['depends']['acl']==list(acl) and menu['action']=={'type':'view','path':'ponwrt/connections'}
 assert os.access(RPC,os.X_OK) and '[HW_OFFLOAD]' in RPC.read_text() and 'io.popen' not in RPC.read_text()
 if a.rootfs:
  original=(a.rootfs/'usr/share/ucode/luci/sys.uc').read_text();assert "index(tuples, 'TIME_WAIT')" in original and '/proc/net/nf_conntrack' in original
 with tempfile.TemporaryDirectory() as d:
  d=pathlib.Path(d);shim=d/'shim.lua';shim.write_text(PRE);fixture=d/'flows';base=[*cmd,str(shim),str(RPC)]
  def run(args=None,typ='call',missing=False,early=False,raw=None):
   proc=subprocess.run([*base,'MISSING' if missing else str(fixture),typ,'snapshot'],input=raw if raw is not None else json.dumps(args or {}),text=True,capture_output=True,timeout=10,env={**env,**({'TEST_EARLY_LIMIT':'1'} if early else {})},check=True)
   return json.loads(proc.stdout)
  assert list(run(typ='list'))==['snapshot']
  assert run(missing=True)=={'ok':False,'error':'unavailable'}
  for q in [{'protocol':'12;id'},{'family':'ipv40'},{'offset':-1},{'offset':0.2},{'limit':51},{'devices':'::1,/etc/passwd'},{'devices':'abcde'},{'devices':','.join(['::1']*17)},{'query':'8.8.8.8\nX'},{'query':'65536'},{'state':'<img>'}]: assert run(q)['error']=='invalid',q
  assert run(raw='x'*4097)['error']=='invalid' and run(raw='not JSON')['error']=='invalid'
  fixture.write_text('');x=run();assert x['ok'] and x['totals']['total']==0 and x['rows']==[] and not x['partial']
  fixture.write_text('\n'.join([V4,HW,TW,UDP6,ICMP,SW,OTHER,'not a kernel tuple'])+'\n')
  x=run(); t=x['totals'];rows=x['rows'];assert x['ok'] and x['matched']==7 and x['skipped']==1 and not x['partial']
  assert (t['total'],t['ipv4'],t['ipv6'],t['hw'],t['sw'])==(7,5,2,1,1)
  assert t['states']['TIME_WAIT']==1 and t['states']['UNREPLIED']==1 and {p['id']:p['count'] for p in t['protocols']}=={6:3,17:2,58:1,254:1}
  assert rows[0]['snat'] and not rows[0]['dnat'] and rows[0]['reply']['dport']==33333
  assert rows[1]['offload']=='HW_OFFLOAD' and rows[1]['state']=='ESTABLISHED' and 'timeout' not in rows[1]
  assert rows[2]['state']=='TIME_WAIT' and rows[2]['timeout']==30 and 'offload' not in rows[2]
  assert rows[3]['original']['src']=='2001:db8::1' and rows[3]['status']=='UNREPLIED' and rows[4]['original']['type']==128
  assert rows[5]['dnat'] and not rows[5]['snat'] and rows[5]['offload']=='OFFLOAD';assert rows[6]['protocol']=='IP 254'
  assert run({'offset':5,'limit':1})['rows']==[rows[5]]
  assert run({'state':'TIME_WAIT'})['rows']==[rows[2]]
  assert run({'family':'ipv6','devices':'2001:db8::1','protocol':'17','query':'53'})['rows']==[rows[3]]
  assert run({'query':'db8::2'})['matched']==2 and run({'query':'33333'})['matched']==1
  assert run({'query':'::1'})['matched']==2 and run({'query':'11111'})['matched']==0 and run({'query':'203.0.113.7'})['matched']==2
  fixture.write_text((V4+'\n')*33000);start=time.monotonic();large=run({'offset':25000,'limit':50});elapsed=time.monotonic()-start
  assert len(json.dumps(large).encode())<50000 and len(large['rows'])<=50
  if not large['partial']:assert large['totals']['total']==33000 and len(large['rows'])==50
  else:assert large['totals']['total']>=1 and large['matched']<=33000
  clipped=run(early=True);assert clipped['partial'] and 0<clipped['totals']['total']<33000 and clipped['nextStart']==clipped['scanned']
  tail=run({'start':32998});assert tail['matched']==2 and tail['kernelCount']==33000 and not tail['partial']
  if large['partial']:
   after=run({'start':large['nextStart'],'limit':1});assert after['start']==large['scanned'] and len(after['rows'])==1
  print(f"PASS actual native RPC schema + missing vs empty + 13 invalid inputs + flags/state/family/other/NAT/filters and ACL; 33,000-row fixture: {large['matched']} sampled in {elapsed:.2f}s; partial={large['partial']}, reply {len(json.dumps(large).encode())} bytes.")
if __name__=='__main__':main()
