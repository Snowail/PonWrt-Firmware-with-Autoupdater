#!/usr/bin/env python3
"""Actual ARM64 Lua/jsonc + switch inventory + fw4 parser; no router/nft writes."""
import argparse,json,subprocess,tempfile,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];RPC=ROOT/'overlay/usr/libexec/rpcd/ponwrt.guest'
SHIM="""local J=require('luci.jsonc');local src,fp=arg[1],arg[2]
local f=io.open(fp,'r');local data=J.parse(f:read('*a'));f:close()
local function has(a,n)for _,x in ipairs(a or {})do if x==n then return true end end end
local F={}
local function brmembers(b)if b=='br-lan' then return data.lan elseif b=='br-pw-guest' and data.guest then return data.guest end end
F.stat=function(p,t)
 local b=p:match('^/sys/class/net/([^/]+)/bridge$')
 if b and brmembers(b) then return 'dir' end
 local n=p:match('^/sys/class/net/(lan[1-4])$');if n then return 'dir' end
 local br,n=p:match('^/sys/class/net/([^/]+)/brif/(lan[1-4])$')
 if br and has(brmembers(br),n) then return t=='type' and 'dir' or {} end
 return nil
end
F.readlink=function(p)local n=p:match('^/sys/class/net/(lan[1-4])$');if n then return '../../../devices/platform/dsa/net/'..n end end
F.readfile=function(p)
 local b=p:match('^/sys/class/net/([^/]+)/bridge/vlan_filtering$')
 if b and brmembers(b) then return b=='br-lan' and '0' or '1' end
 local n,k=p:match('^/sys/class/net/(lan[1-4])/(.+)$')
 if n then local v={type='1',ifindex=tostring(5+tonumber(n:sub(4))),flags='0x1303',carrier=n=='lan1' and '1' or '0',operstate=n=='lan1' and 'up' or 'down',duplex='full',speed='1000',mtu='1500'};return v[k] end
end
F.dir=function(p)local b=p:match('^/sys/class/net/([^/]+)/brif$');local a=brmembers(b);if not a then return nil end;local n=0;return function()n=n+1;return a[n]end end
package.preload['nixio.fs']=function()return F end
io.open=function(p,m)assert(p=='/etc/board.json' and m=='r');return {read=function()return J.stringify({network={lan={ports={'lan1','lan2','lan3','lan4'}}}})end,close=function()end}end
io.popen=function(cmd,mode)
 assert(mode=='r' and cmd:match('^/usr/bin/timeout 3 '),'unexpected command')
 local key=cmd:match('route show table all') and 'routes' or cmd:match('network.interface dump') and 'interfaces' or cmd:match('bridge %-j vlan show') and 'vlans' or cmd:match('nft %-j list table inet fw4') and 'nftRaw' or cmd:match('service list') and (cmd:match('dnsmasq') and 'dns' or 'odhcp')
 assert(key,cmd);return {read=function()local v=data[key];if type(v)=='string' then return v elseif v then return J.stringify(v)end end,close=function()end}
end
os.execute=function()error('no writes')end
arg={arg[3],arg[4]};assert(loadfile(src))()
"""
def chain(n,policy=None):return {'chain':dict(family='inet',table='fw4',name=n,**({'policy':policy} if policy else {}))}
def rule(n,*expr,comment=None):return {'rule':dict(family='inet',table='fw4',chain=n,expr=list(expr),**({'comment':comment} if comment else {}))}
def jump(n):return {'jump':{'target':n}}
def nft(wrong=False,guard=True,guard_wrong=False):
 dispatch={'match':{'op':'==','left':{'meta':{'key':'iifname'}},'right':'br-pw-guest.30'}}
 rows=[chain('input','drop'),chain('forward','drop'),chain('input_guest_pw'),chain('forward_guest_pw'),rule('input',dispatch,jump('input_guest_pw')),rule('forward',dispatch,jump('forward_guest_pw'))]
 rows +=[rule('input_guest_pw',{'accept':None},comment='!fw4: PonWrt guest '+n) for n in ['DNS','DHCPv4','DHCPv6','IPv6 neighbor discovery']]
 rows +=[rule('input_guest_pw',jump('reject_from_guest_pw')),rule('forward_guest_pw',jump('accept_to_lan' if wrong else 'accept_to_wan')),rule('forward_guest_pw',jump('reject_to_guest_pw'))]
 if guard:
  def m(k,l,r,op='=='):return {'match':{'op':op,'left':{k:l},'right':r}}
  def mt(k,r):return m('meta',{'key':k},r)
  def pl(p,k,r):return m('payload',{'protocol':p,'field':k},r)
  ii=mt('iifname','br-pw-guest.30');oi=mt('oifname','br-pw-guest.30')
  tags_input=[('DNS','accept',[ii,mt('l4proto',{'set':['tcp','udp']}),pl('th','dport',53)]),('DHCPv4','accept',[ii,mt('nfproto','ipv4'),pl('udp','sport',68),pl('udp','dport',67)]),('DHCPv6','accept',[ii,mt('nfproto','ipv6'),pl('udp','sport',546),pl('udp','dport',547)]),('NDP','accept',[ii,pl('icmpv6','type',{'set':['nd-router-solicit','nd-neighbor-solicit','nd-neighbor-advert']})]),('input boundary','drop',[ii])]
  tags_fwd=[('WAN only','jump',[ii]),('forward boundary','drop',[ii]),('trusted LAN boundary','drop',[oi,mt('iifname','br-lan')]),('ZeroTier boundary','drop',[oi,mt('iifname','zt*')]),('ingress boundary','drop',[oi,m('ct',{'key':'state'},{'set':['established','related']},'!=')])]
  for n,hook,tags in [('pw_guest_guard_input','input',tags_input),('pw_guest_guard_forward','forward',tags_fwd)]:
   rows.append({'chain':dict(family='inet',table='fw4',name=n,type='filter',hook=hook,prio=0 if guard_wrong else -5,policy='accept')})
   for label,verdict,expr in tags:
    rows.append(rule(n,*expr,jump('accept_to_wan') if verdict=='jump' else {verdict:None},comment='!ponwrt: guest '+label))
 return json.dumps({'nftables':rows})
baseline={'lan':['lan1','lan2','lan3','lan4'],'routes':[{'dst':'10.0.0.0/24'},{'dst':'default','gateway':'fixture-private'}],'interfaces':{'interface':[{'interface':'lan','l3_device':'br-lan','up':True,'ipv4-address':[{'address':'10.0.0.1','mask':24}]},{'interface':'wan','l3_device':'pppoe-wan','up':True,'username':'fixture-secret'}]},'vlans':[]}
ready={**baseline,'lan':['lan1','lan3','lan4'],'guest':['lan2'],'vlans':[{'ifname':'lan2','vlans':[{'vlan':30,'flags':['PVID','Egress Untagged']}]}],'nftRaw':nft(),'dns':{'dnsmasq':{'instances':{'cfg':{'running':True}}}},'odhcp':{'odhcpd':{'instances':{'main':{'running':True}}}},'interfaces':{'interface':baseline['interfaces']['interface']+[{'interface':'guest_pw','l3_device':'br-pw-guest.30','up':True,'ipv4-address':[{'address':'192.168.30.1','mask':24}]}]}}
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--nft-json',type=Path);a=p.parse_args();r=a.rootfs
 env={**os.environ,'LUA_PATH':str(ROOT/'overlay/usr/lib/lua/?.lua')+';'+str(r/'usr/lib/lua/?.lua'),'LUA_CPATH':str(r/'usr/lib/lua/?.so')}
 cmd=['/usr/bin/qemu-aarch64-static','-L',str(r)]
 with tempfile.TemporaryDirectory() as tmp:
  t=Path(tmp);f=t/'fixture.json';shim=t/'shim.lua';shim.write_text(SHIM)
  def call(data,request='{}',method='call'):
   f.write_text(json.dumps(data));p=subprocess.run([*cmd,str(r/'usr/bin/lua5.1'),str(shim),str(RPC),str(f),method,'status'],input=request,text=True,capture_output=True,env=env,timeout=30,check=True)
   assert 'fixture-secret' not in p.stdout and 'fixture-private' not in p.stdout
   return json.loads(p.stdout)
  assert call(baseline,method='list')=={'status':{}}
  assert call(baseline,'{"extra":1}')=={'ok':False,'error':'invalid'}
  x=call(baseline);assert x['ok'] and x['complete'] and len(x['ports'])==4 and not x['guest']['present'],x
  assert [p['carrier'] for p in x['ports']]==['1','0','0','0']
  x=call(ready);assert x['ok'] and x['complete'] and x['firewall'] and x['dns'] and x['dhcp6'] and x['access']['lan2'],x
  y=call({**ready,'nftRaw':nft(True)});assert not y['firewall']
  y=call({**ready,'nftRaw':nft(guard=False)});assert y['firewallLegacy'] and not y['firewall']
  y=call({**ready,'nftRaw':nft(guard_wrong=True)});assert y['firewallLegacy'] and not y['firewall']
  assert x['legacyIncludesAbsent']
  wrong=json.loads(nft());next(x for x in wrong['nftables'] if x.get('rule',{}).get('comment')=='!ponwrt: guest DNS')['rule']['expr'][2]['match']['right']=9993
  assert not call({**ready,'nftRaw':json.dumps(wrong)})['firewall']
  if a.nft_json:
   real=json.loads(a.nft_json.read_text());merged=json.loads(nft(guard=False))
   merged['nftables'].extend(x for x in real['nftables'] if (x.get('chain',{}).get('name','') or x.get('rule',{}).get('chain','')).startswith('pw_guest_guard_'))
   assert call({**ready,'nftRaw':json.dumps(merged)})['firewall'],'actual nft-generated JSON did not match native validation'
  y=call({**ready,'vlans':[{'ifname':'lan2','vlans':[{'vlan':30,'flags':['PVID']}]}]});assert not y['access']['lan2']
  y=call({**ready,'dns':{'dnsmasq':{'instances':{'cfg':{'running':False}}}}});assert not y['dns']
  data=t/'plan.json';subprocess.run(['node','tests/test-guest-model.js',str(data)],cwd=ROOT,check=True)
  plan=json.loads(data.read_text())['plan'];rows=[{'.name':o['name'],**o['values']} for o in plan if o['config']=='firewall' and o['type'] in ('rule','forwarding')]
  prg='let fw=require("fw4");let rows='+json.dumps(rows)+';fw.state={zones:[{name:"wan",dflags:{},masq:true},{name:"guest_pw",dflags:{}}],ipsets:[],redirects:[],rules:[]};fw.cursor={get_all:(c,sid)=>filter(rows,r=>r[".name"]==sid)[0]};for(let r in rows){if(r[".name"]=="pw_guest_wan")fw.parse_forwarding(r);else fw.parse_rule(r);}printf("%J",fw.state.rules);'
  native=json.loads(subprocess.check_output([*cmd,str(r/'usr/bin/ucode'),'-L',str(r/'usr/lib/ucode'),'-L',str(r/'usr/share/ucode'),'-e',prg],text=True))
  assert all(x.get('chain') in ['input_guest_pw','forward_guest_pw'] for x in native) and [x.get('jump_chain') for x in native if x.get('chain')=='forward_guest_pw']==['accept_to_wan']
  assert len(native)==7
  include=next(o for o in plan if o['config']=='firewall' and o.get('type')=='include')
  assert include['name']=='pw_guest_guard' and include['values']=={'path':'/usr/share/ponwrt/guest-guard.nft','type':'nftables','position':'table-pre'}
  # Native fs.access sees the existing source copy in this host-mounted
  # fixture. On a device the exact packaged absolute path is used.
  row={'.name':include['name'],**include['values'],'path':str(ROOT/'overlay/usr/share/ponwrt/guest-guard.nft')}
  iprg='let fw=require("fw4");fw.state={};fw.parse_include('+json.dumps(row)+');printf("%J",fw.state.includes);'
  inc=json.loads(subprocess.check_output([*cmd,str(r/'usr/bin/ucode'),'-L',str(r/'usr/lib/ucode'),'-L',str(r/'usr/share/ucode'),'-e',iprg],text=True))
  assert len(inc)==1 and inc[0]['type']=='nftables' and inc[0]['position']=='table-prepend', inc
 print('PASS native ARM64 guest RPC: board/sysfs inventory, live untagged PVID and fw4/DHCP evidence, reject wrong WAN/lan jump or PVID or absent DHCP; generated actual ARM64 fw4 parser rules.')
if __name__=='__main__':main()
