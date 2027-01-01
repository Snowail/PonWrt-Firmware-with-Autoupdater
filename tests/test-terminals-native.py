#!/usr/bin/env python3
"""Native ARM64 Lua + jsonc, only fixed kernel/ubus reads replaced by fixtures."""
import argparse, json, os, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];RPC=ROOT/'overlay/usr/libexec/rpcd/ponwrt.terminals'
PRE=r"""local J=require('luci.jsonc');local source,fixture=arg[1],arg[2]
local loc=io.open(fixture,'r');local data=J.parse(loc:read('*a'));loc:close()
local raw=io.open
local seen={}
package.loaded['luci.ponwrt_neighbor_probe']={kick=function(out)assert(type(out.devices)=='table')end}
io.popen=function(cmd,mode)
 assert(mode=='r' and cmd:match('^/usr/bin/timeout 3 '),'unexpected subprocess')
 local key=cmd:match('/sbin/ip %-j %-d link') and 'links' or cmd:match('/sbin/ip %-j neigh') and 'neighbors' or cmd:match('/usr/sbin/bridge %-j fdb') and 'fdb' or cmd:match('network.interface dump') and 'interfaces' or cmd:match('iwinfo devices') and 'wifi' or cmd:match('iwinfo info') and 'wifiInfo' or cmd:match('iwinfo assoclist') and 'assoc' or cmd:match('lldpcli') and 'lldp' or cmd:match('/usr/sbin/nft %-nn list flowtables') and 'flowtables'
 assert(key and not seen[key],cmd);seen[key]=true
 return {read=function() if key=='flowtables' then return data[key] and data[key]..(data.nftFail and '' or '\n__PONWRT_FLOWTABLE_OK__\n') or nil end;if key=='lldp' then return data[key] and data[key]..'\n__PONWRT_LLDP_OK__\n' or nil end;return data[key] and J.stringify(data[key]) or nil end,close=function()end}
end
io.open=function(path,mode)
 local phy=path:match('^/sys/class/ieee80211/phy(%d+)/index$');if phy then if data.radios and data.radios[tonumber(phy)+1] then return {read=function()return phy..'\n' end,close=function()end} end;return nil end
 if path=='/etc/board.json' and mode=='r' then return {read=function()return data.board and J.stringify(data.board) or nil end,close=function()end} end
 if path=='/proc/uptime' then return {read=function()return '100.23 400.00' end,close=function()end} end
 if path=='/proc/sys/kernel/random/boot_id' then return {read=function()return '01234567-89ab-cdef-0123-456789abcdef\n' end,close=function()end} end
 if path=='/proc/sys/net/netfilter/nf_conntrack_acct' then return {read=function()return data.acct end,close=function()end} end
 assert(path=='/proc/net/nf_conntrack' and mode=='r' and not seen.ct,'unexpected open')
 seen.ct=true;if not data.ct then return nil end
 local i=0;return {read=function() i=i+1;return data.ct[i] end,close=function()end}
end
os.execute=function() error('unexpected execute')end
arg={arg[3],arg[4]};assert(loadfile(source))()
"""
M1='02:11:22:33:44:01';M2='02:11:22:33:44:02';M3='02:11:22:33:44:03'
def link(n,kind=None,master=None,**k):
 return dict(ifname=n,**({'linkinfo':{'info_kind':kind,'info_data':{}}} if kind else {}),**({'master':master} if master else {}),**k)
fixture={
'links':[link('br-lan','bridge'),link('lan1',master='br-lan'),link('lan2',master='br-lan'),link('br-guest','bridge'),link('lan3',master='br-guest'),link('phy0-ap0',master='br-lan',flags=['UP','LOWER_UP']),link('wan')],
'interfaces':{'interface':[{'interface':'lan','l3_device':'br-lan','up':True,'ipv6-prefix-assignment':[{'local-address':{'address':'fd12:3456:789a::1','mask':60}},{'local-address':{'address':'2001:db8::1','mask':64}},{'local-address':{'address':'fe80::1','mask':64}}],'ipv4-address':[{'address':'10.0.0.1'}]},{'interface':'guest','l3_device':'br-guest'},{'interface':'wan','l3_device':'wan'}]},
'board':{'network':{'lan':{'ports':['lan1','lan2','lan3','lan4']}}},
'fdb':[{'mac':M1,'ifname':'lan1','master':'br-lan','flags':['offload'],'state':''},{'mac':M1,'dev':'lan1','flags':['self']},{'mac':M2,'dev':'phy0-ap0','master':'br-lan'},{'mac':M3,'dev':'lan3','master':'br-guest'},{'mac':'02:11:22:33:44:99','dev':'wan'},{'mac':'ff:ff:ff:ff:ff:ff','dev':'lan2'}],
'neighbors':[{'dst':'10.0.0.20','dev':'br-lan','lladdr':M1,'state':['REACHABLE']},{'dst':'2001:0db8:0000:0000:0000:0000:0000:0002','dev':'br-lan','lladdr':M1,'state':['STALE']},{'dst':'10.0.0.21','dev':'br-lan','lladdr':M2,'state':['STALE']},{'dst':'10.1.0.2','dev':'br-guest','lladdr':M3,'state':['REACHABLE']},{'dst':'10.0.0.1','dev':'br-lan','lladdr':M3,'state':['STALE']},{'dst':'203.0.113.1','dev':'wan','lladdr':M3,'state':['REACHABLE']}],
'radios':[True],'wifi':{'devices':['phy0-ap0']},'wifiInfo':{'mode':'Master','ssid':'Private name','key':'must-not-leak'},'assoc':{'results':[{'mac':M2}]},
'ct':[
'ipv4 2 tcp 6 120 ESTABLISHED src=10.0.0.20 dst=198.51.100.5 sport=49150 dport=443 packets=1 bytes=84 src=198.51.100.5 dst=203.0.113.7 sport=443 dport=33333 packets=2 bytes=100 [ASSURED] mark=0 use=1',
'ipv4 2 udp 17 20 src=198.51.100.5 dst=203.0.113.7 sport=4422 dport=4444 packets=2 bytes=200 src=10.0.0.20 dst=198.51.100.5 sport=1234 dport=4422 packets=1 bytes=88 [ASSURED]',
'ipv6 10 tcp 6 ESTABLISHED src=2001:db8::2 dst=2001:db8::5 sport=2000 dport=443 src=2001:db8::5 dst=2001:db8::2 sport=443 dport=2000 [HW_OFFLOAD]',
'ipv4 2 tcp 6 120 ESTABLISHED src=10.0.0.21 dst=198.51.100.5 sport=49150 dport=443 src=198.51.100.5 dst=10.0.0.21 sport=443 dport=49150 [ASSURED]',
]}
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);a=p.parse_args();r=a.rootfs
 env={**os.environ,'LUA_PATH':str(ROOT/'overlay/usr/lib/lua/?.lua')+';'+str(r/'usr/lib/lua/?.lua'),'LUA_CPATH':str(r/'usr/lib/lua/?.so')}
 with tempfile.TemporaryDirectory() as t:
  td=Path(t);shim=td/'shim.lua';shim.write_text(PRE);f=td/'fixture.json'
  def call(data=fixture,q='{}',method='call'):
   f.write_text(json.dumps(data));proc=subprocess.run(['/usr/bin/qemu-aarch64-static','-L',str(r),str(r/'usr/bin/lua5.1'),str(shim),str(RPC),str(f),method,'snapshot'],input=q,text=True,capture_output=True,check=True,timeout=20,env=env)
   return json.loads(proc.stdout)
  assert call(method='list')=={'snapshot':{}}
  assert call(q='{"bad":"fixture"}')=={'ok':False,'error':'invalid'}
  x=call();assert x['ok'] and x['complete'] and x['flowComplete'],x
  assert len(x['devices'])==3,x
  assert x['lan6']==['fd12:3456:789a::1','2001:db8::1']
  d={v['mac']:v for v in x['devices']}
  assert d[M1]['ports']==['lan1'] and d[M1]['ips']==['10.0.0.20','2001:db8::2'] and d[M1]['count']==3 and d[M1]['unmeasured']==1
  assert d[M2]['state']=='associated' and d[M2]['wifi']=='phy0-ap0' and d[M2]['count']==1 and d[M2]['unmeasured']==1
  assert d[M3]['separate'] and not d[M1]['separate']
  assert d[M1]['routerPort']=='lan1' and not d[M1]['sharedUplink'] and not d[M1]['uplinkKnown'] and 'routerPort' not in d[M2] and x['topology']['lldp']=='unavailable'
  assert x['topology']['localAp']=={'state':'up','radios':1,'interfaces':['phy0-ap0']}
  assert 'must-not-leak' not in json.dumps(x) and 'Private name' not in json.dumps(x)
  disabled=call({**fixture,'wifi':{'devices':[]}})
  assert disabled['topology']['localAp']['state']=='down' and all('wifi' not in z for z in disabled['devices'])
  nokia=call({**fixture,'radios':[]})
  assert 'localAp' not in nokia['topology'] and all('wifi' not in z for z in nokia['devices'])
  sta=call({**fixture,'wifiInfo':{'mode':'Client'}})
  assert sta['topology']['localAp']['state']=='down' and all('wifi' not in z for z in sta['devices'])
  offline=call({**fixture,'wifi':None})
  assert offline['topology']['localAp']['state']=='unknown' and all('wifi' not in z for z in offline['devices'])
  assert len(x['flows'])==2 and [(z['up'],z['down']) for z in x['flows']]==[(84,100),(88,200)],x
  assert [(z['up_bytes'],z['down_bytes']) for z in x['flows']]==[('84','100'),('88','200')],x
  assert x['sampled']==100.23 and x['boot_id']=='01234567-89ab-cdef-0123-456789abcdef',x
  sw4='ipv4 2 tcp 6 ESTABLISHED src=10.0.0.20 dst=198.51.100.5 sport=49151 dport=443 packets=5 bytes=500 src=198.51.100.5 dst=203.0.113.7 sport=443 dport=33334 packets=10 bytes=1000 [OFFLOAD]'
  sw6='ipv6 10 tcp 6 ESTABLISHED src=2001:db8::5 dst=2001:db8::2 sport=443 dport=2001 packets=4 bytes=400 src=2001:db8::2 dst=2001:db8::5 sport=2001 dport=443 packets=1 bytes=100 [OFFLOAD]'
  hw4=sw4.replace('49151','49152').replace('[OFFLOAD]','[HW_OFFLOAD]').replace('bytes=500','bytes=99999').replace('bytes=1000','bytes=999999')
  nft='table inet fw4 {\n\tflowtable ft {\n\t\thook ingress priority filter\n\t\tdevices = { "lan1", "pon0" }\n\t\tflags offload\n\t\tcounter\n\t}\n}\ntable inet unrelated {\n}\n'
  base={**fixture,'ct':[sw4,sw6,hw4],'acct':'1\n','flowtables':nft}
  sample=call(base);assert sample['accounting']=={'software':'tracked','hardware':'unqualified'},sample
  rd=next(d for d in sample['devices'] if d['mac']==M1);assert rd['count']==3 and rd['unmeasured']==1,rd
  assert [(z['up'],z['down']) for z in sample['flows']]==[(500,1000),(100,400)],sample
  good=call({**base,'ct':[sw4,sw6]})
  assert next(d for d in good['devices'] if d['mac']==M1)['flowCoverage'],good
  for bad in [{'acct':'0\n'},{'acct':None},{'flowtables':nft.replace('\t\tcounter\n','')},{'flowtables':nft+'table inet alt {\n\tflowtable ft2 {\n\t}\n}\n'},{'flowtables':nft+'table inet unfinished {\n'},{'flowtables':''},{'flowtables':None},{'nftFail':True},{'flowtables':nft+' '*65536}]:
   result=call({**base,**bad});assert result['accounting']['software']=='unavailable',result
   assert not result['flows'],result
  print('PASS software flowtable counter gate: IPv4/IPv6 direction, hardware excluded, no counter/failed or incomplete lookup excluded.')
  missing=call({**fixture,'ct':None});assert not missing['flowComplete'] and all('count' not in z for z in missing['devices'])
  conflict=call({**fixture,'neighbors':[ *fixture['neighbors'],{'dst':'10.0.0.20','dev':'br-guest','lladdr':M3,'state':['REACHABLE']}]})
  assert all('count' not in z for z in conflict['devices'] if z['mac'] in [M1,M3])
  unknown=call({**fixture,'neighbors':[]});assert all('count' not in z for z in unknown['devices'])
  partial=call({**fixture,'fdb':None});assert not partial['complete']
  sw='02:11:22:33:44:a0'
  lldp='\n'.join(['lldp.lan1.via=LLDP','lldp.lan1.rid=2','lldp.lan1.chassis.mac='+sw,'lldp.lan1.chassis.name=Fixture Switch','lldp.lan1.chassis.Bridge.enabled=on','lldp.lan1.port.ifname=Port 6','lldp.wan.via=LLDP','lldp.wan.rid=9','lldp.wan.chassis.name=DO NOT SHOW','lldp.wan.chassis.Bridge.enabled=on'])
  ff=[*fixture['fdb'],{'mac':sw,'ifname':'lan1','master':'br-lan','flags':['offload'],'state':''}]
  snap=call({**fixture,'lldp':lldp,'fdb':ff});rd={d['mac']:d for d in snap['devices']}
  assert snap['topology']['lldp']=='ready' and rd[M1]['sharedUplink'] and rd[M1]['uplinkKnown'] and rd[M1]['uplink']['name']=='Fixture Switch' and rd[M1]['uplink']['peerPort']=='Port 6' and not rd[M1]['infrastructure']
  assert snap['topology']['localAp']['state']=='up' and rd[M2]['wifi']=='phy0-ap0' and 'routerPort' not in rd[M2]
  assert rd[sw]['infrastructure'] and 'DO NOT SHOW' not in json.dumps(snap)
  ambiguous=call({**fixture,'lldp':lldp+'\nlldp.lan1.via=LLDP\nlldp.lan1.rid=3'})
  asw=next(d for d in ambiguous['devices'] if d['mac']==M1);assert asw['sharedUplink'] and not asw['uplinkKnown'] and 'uplink' not in asw
  ap=call({**fixture,'lldp':lldp.replace('chassis.Bridge.enabled','chassis.Wlan.enabled')})
  assert next(d for d in ap['devices'] if d['mac']==M1)['uplink']['kind']=='ap'
  conflict=call({**fixture,'fdb':[{'mac':M1,'ifname':'lan1','dev':'lan2','master':'br-lan'}]})
  assert not next(d for d in conflict['devices'] if d['mac']==M1)['ports']
  assert all('routerPort' not in d for d in call({**fixture,'board':None})['devices'])
  missing=call({**fixture,'ct':None,'lldp':lldp,'fdb':ff})
  assert missing['topology']['lldp']=='ready' and next(d for d in missing['devices'] if d['mac']==M1)['uplinkKnown']
  print('PASS native current ifname + legacy dev FDB schema, verified board physical port, shared / LLDP switch/AP / ambiguous / unavailable / no conntrack.')
 print('PASS Native ARM64 inventory: WAN/local exclusion, DSA dedup, WiFi associations, IPv6 canonicalization, NAT directions, missing/ambiguous counters.')
if __name__=='__main__':main()
