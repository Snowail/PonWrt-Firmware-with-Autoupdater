#!/usr/bin/env python3
"""Native ARM64 Lua/libuci and jsonc controller regression; all net operations stubbed."""
import tempfile, subprocess, json, os, sys, time
from pathlib import Path
root=Path(sys.argv[1]).resolve();qemu=Path(sys.argv[2]).resolve()
repo=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
 t=Path(tmp);conf=t/'config';conf.mkdir();saved=t/'uci';saved.mkdir()
 (conf/'ponwrt_multiwan').write_text((repo/'overlay/etc/config/ponwrt_multiwan').read_text())
 (conf/'network').write_text("config interface 'wan'\n option proto 'pppoe'\nconfig interface 'ponwrt_cellular'\n option proto 'dhcp'\n option graphite_managed '1'\n option auto '0'\n option defaultroute '0'\n option peerdns '0'\n")
 (conf/'firewall').write_text("config defaults\n option flow_offloading '0'\nconfig zone\n option name 'wan'\n option masq '1'\n list network 'wan'\n list network 'ponwrt_cellular'\n list network 'wan_lan2'\nconfig zone\n option name 'lan'\n list network 'lan'\nconfig forwarding\n option src 'lan'\n option dest 'wan'\n")
 (conf/'dae').write_text("config dae 'config'\n option enabled '0'\n")
 dump={"interface":[{"interface":"lan","l3_device":"br-lan"},{"interface":"wan","proto":"pppoe","l3_device":"pppoe-wan","up":True,"route":[{"target":"0.0.0.0","mask":0}]},{"interface":"ponwrt_cellular","proto":"dhcp","l3_device":"eth1","up":True,"route":[{"target":"0.0.0.0","mask":0,"nexthop":"172.20.10.1"}]}]}
 # use actual libuci and file ownership; only shell/route/health substituted
 src=(repo/'overlay/usr/libexec/ponwrt-multiwan-engine').read_text()
 src=src.replace("require'luci.ponwrt_mwan_managed_store'.new()", "require'luci.ponwrt_mwan_managed_store'.new("+json.dumps(str(t/'journal'))+","+json.dumps(str(conf))+","+json.dumps(str(t/'managed-uci'))+",require'nixio'.getuid())")
 for x,y in [('/var/run/ponwrt-multiwan-managed-candidate',str(t/'managed-gate')),('/var/run/ponwrt-multiwan-managed-hold',str(t/'managed-hold')),('/var/run/ponwrt-multiwan-managed-event-hold',str(t/'managed-event-hold')),('/var/run/ponwrt-multiwan-ppe-lab',str(t/'lab-arm')),('/var/run/ponwrt-multiwan-ppe-ethernet-lab',str(t/'ethernet-arm')),('/etc/config',str(conf)),('/tmp/ponwrt-multiwan',str(t/'mwan')),('/var/lock/ponwrt-multiwan.lock',str(t/'lock')),('/usr/share/ponwrt/multiwan',str(repo/'overlay/usr/share/ponwrt/multiwan'))]:src=src.replace(x,y)
 mock=t/'mock.lua';mock.write_text("""local real=require('luci.jsonc')
local fs=require('nixio.fs');local oldstat=fs.stat;fs.stat=function(p,...) if p=='/sys/class/net/br-lan/brif/lan1' then return {} end return oldstat(p,...) end
local bp=require('luci.ponwrt_board_ports');local original=bp.profile;bp.profile=function() return {board='nokia,xg-040g-md-ubi',variant='standard',management_port='lan1',ports={{device='lan2',wan2_candidate=true},{device='lan3',wan2_candidate=true},{device='lan4',wan2_candidate=true}}} end
local data=%s
local work=%s
local function load(n)
 local f=io.open(work..'/'..n,'r');if not f then return '' end
 local v=f:read('*a');f:close();return v
end
local function put(n,v)
 local f=assert(io.open(work..'/'..n,'w'));f:write(v);f:close()
end
local realread=fs.readfile;local reallstat=fs.lstat
fs.lstat=function(p,...)
 local st=reallstat(p,...)
 if (p==work..'/managed-gate' or p==work..'/ethernet-arm' or p==work..'/mwan-ppe-ethernet-route' or p==work..'/mwan-ppe-ethernet-route.tmp') and st then st.uid=0 end
 if load('eth-lab')~='' and p=='/sys/class/net/lan1/master' then return {type='lnk'} end
 return st
end
fs.readfile=function(p,...)
 if load('eth-lab')~='' then
  local n,k=p:match('^/sys/class/net/([%%w.-]+)/([%%w_]+)$')
  local idx={['br-lan']=10,lan1=4,lan2=5,eth0=2,pon0=3,['pon0.81']=7,['pppoe-wan']=8}
  if k=='ifindex' and idx[n] then return idx[n]..'\\n' end
  if k=='iflink' and n=='lan2' then return '2\\n' end
  if k=='iflink' and idx[n] then return idx[n]..'\\n' end
  if k=='carrier' and idx[n] then return '1\\n' end
  if k=='address' and idx[n] then return '02:00:00:00:00:'..string.format('%%02x',idx[n])..'\\n' end
  if n=='lan2' and k=='uevent' then return 'DEVTYPE=dsa\\n' end
  if p=='/sys/mock-switch/of_node/compatible' then return 'airoha,en7581-switch\\0' end
  if p=='/sys/class/net/br-lan/bridge/vlan_filtering' then return '0\\n' end
 end
 if p=='/sys/module/nf_tables/parameters/graphite_mwan_sync' then return 'Y\\n' end
 if p=='/sys/kernel/debug/ppe/config' then return 'npu_attached: 0\\n' end
 if p=='/sys/kernel/debug/ppe/mwan_idle' then return load('ppe-idle') end
 if p=='/proc/net/pppoe' then return '00000011 aa:bb:cc:dd:ee:ff pon0.81\\n' end
 if p:match('^/sys/class/net/.+/ifindex$') then return '12\\n' end
 if p:match('^/sys/class/net/.+/carrier$') then return '1\\n' end
 return realread(p,...)
end
fs.stat=function(p,...) if p=='/sys/kernel/debug/ppe/mwan_idle' or p=='/sys/class/net/br-lan/brif/lan1' then return {} end return oldstat(p,...) end
local realpath,realdir=fs.realpath,fs.dir
fs.realpath=function(p,...)
 if load('eth-lab')~='' then
  if p=='/sys/class/net/lan2/device' then return '/sys/mock-switch' end
  if p=='/sys/class/net/lan1/master' then return '/sys/mock/br-lan' end
  if p:match('^/sys/class/net/.+/master$') then return nil end
 end
 return realpath(p,...)
end
fs.dir=function(p,...)
 if load('eth-lab')~='' then
  if p=='/sys/class/net/br-lan/brif' then return ipairs({'lan1','lan3','lan4'}) end
  if p=='/sys/class/net' then
   local i=0;local names={'lan1','lan2','eth0','pon0','br-lan','pppoe-wan','pon0.81'}
   return function() i=i+1;return names[i] end
  end
 end
 return realdir(p,...)
end
-- nixio.dir returns names, not index/name pairs.
local wrapdir=fs.dir
fs.dir=function(p,...)
 if load('eth-lab')~='' and p=='/sys/class/net/br-lan/brif' then
  local i=0;local names={'lan1','lan3','lan4'};return function() i=i+1;return names[i] end
 end
 return wrapdir(p,...)
end
local oldprofile=bp.profile
bp.profile=function()
 if load('eth-lab')~='' then return {board='nokia,xg-040g-md-ubi',variant='standard',soc='an7581',management_port='lan1',wan2_max=1,
  ports={{device='lan2',wan2_candidate=true,management=false,domain='integrated-dsa',mac='GMAC1/GSW',dsa_index=2}}} end
 return oldprofile()
end
local function record(s)
 local f=assert(io.open(work..'/commands','a'));f:write(s..'\\n');f:close()
end
package.loaded['luci.sys']={
call=function(s)
 record(s)
 if s:find('/sbin/fw4 reload',1,true) and load('guard-delay')~='' then require'nixio'.nanosleep(2,0) end
 if load('eth-lab')~='' then
  local prefix,tableid=s:match('ip %%-4 route add ([%%d./]+) dev br%%-lan scope link proto 242 table (%%d+)')
  if prefix then local rows=real.parse(load('route-'..tableid))
   rows[#rows+1]={dst=prefix,dev='br-lan',scope='link',protocol='242'}
   put('route-'..tableid,real.stringify(rows));return 0
  end
  prefix,tableid=s:match('ip %%-4 route del ([%%d./]+) dev br%%-lan scope link proto 242 table (%%d+)')
  if prefix then local rows=real.parse(load('route-'..tableid));local out={}
   for _,r in ipairs(rows) do if r.dst~=prefix then out[#out+1]=r end end
   put('route-'..tableid,real.stringify(out));return 0
  end
  if s:find('nft list table inet ponwrt_mwan_ppe',1,true) then return load('ppe-table')~='' and 0 or 1 end
  if s:find('nft delete table inet ponwrt_mwan_ppe',1,true) then fs.unlink(work..'/ppe-table');return 0 end
  if s:find('nft -c -f '..work..'/mwan-ppe.nft',1,true) and load('ppe-install-fail')~='' then return 1 end
  if s:find('nft -f '..work..'/mwan-ppe.nft',1,true) then put('ppe-table',load('mwan-ppe.nft'));return 0 end
 end
 local route,n=s:match('ip %%-4 route replace (.-) table (%%d+)')
 if route then
  local obj={dst='default'}
  if route=='blackhole default' then obj.type='blackhole'
  else obj.dev=route:match('dev ([%%w_.-]+)');obj.gateway=route:match('via ([%%d.]+)')
   if obj.gateway then obj.flags={'onlink'} end
  end
  put('route-'..n,real.stringify({obj}));return 0
 end
 n=s:match('ip %%-4 route del default table (%%d+)');if n then put('route-'..n,'[]');return 0 end
 if s:find('nft list table inet ponwrt_mwan_ppe',1,true) then return load('ppe-table')~='' and 0 or 1 end
 if s:find('nft delete table inet ponwrt_mwan_ppe',1,true) then fs.unlink(work..'/ppe-table');return 0 end
 if s:find('pidof') or s:find('nft list table') then return 1 end
 if s:find('/etc/init.d/firewall reload',1,true) then
  if load('fw-fail')~='' then put('fw-fail','');return 1 end
  put('fw-live',load('fw-desired'))
  local f=load('config/firewall');if f:find("flow_offloading '0'",1,true) then put('native-ft','') else put('native-ft','yes') end
  return 0
 end
 if s:find('network.interface.wan_lan2 up',1,true) then
  local f=io.open(%s,'r');if f then f:close();return 1 end
 end
 return 0
end,
exec=function(s)
 if s:find('ubus call network.interface dump',1,true) then local d=load('dump');return d~='' and d or data end
 if s:find('nft list ruleset',1,true) then return (load('native-ft')~='' or load('ppe-table')~='') and 'flowtable ft' or '' end
 if load('eth-lab')~='' then
  if s:find('nft -nn list table inet ponwrt_mwan_ppe',1,true) then return load('ppe-table') end
  if s:find('nft -s -nn list table inet fw4',1,true) then return 'table inet fw4 stable' end
  if s:find('tc -j filter show dev ',1,true) then return '[]' end
  if s:find('ip -4 -j address show dev br-lan',1,true) then return '[{"ifname":"br-lan","addr_info":[{"family":"inet","local":"10.0.0.1","prefixlen":24}]}]' end
  if s:find('ip -4 -j address show dev lan2',1,true) then return '[{"ifname":"lan2","addr_info":[{"family":"inet","local":"192.168.250.100","prefixlen":24}]}]' end
  if s:find('ip -4 -j neigh show dev lan2',1,true) then
   -- Real iproute2 drops dev for a filtered neighbor dump.
   local rows=real.parse(load('gateway-neigh'));for _,r in ipairs(rows) do r.dev=nil end
   return real.stringify(rows)
  end
  if s:find('ip -4 -j neigh show',1,true) then return load('gateway-neigh') end
  if s:find('ip -4 -j route show table main',1,true) then
   return '[{"dst":"default","dev":"pppoe-wan"},{"dst":"default","dev":"lan2","gateway":"192.168.250.1","metric":620},{"dst":"10.0.0.0/24","dev":"br-lan","scope":"link","prefsrc":"10.0.0.1"},{"dst":"192.168.250.0/24","dev":"lan2","scope":"link","protocol":"static","metric":620}]'
  end
 end
 if s:find('nft -j list ruleset',1,true) then
  local x={nftables={{chain={family='inet',table='fw4',name='forward',hook='forward',prio=0,type='filter',policy='drop'}}}}
  if load('ppe-table')~='' then x.nftables[#x.nftables+1]={flowtable={family='inet',table='ponwrt_mwan_ppe',name='ft'}} end
  if load('native-ft')~='' then x.nftables[#x.nftables+1]={flowtable={family='inet',table='fw4',name='ft'}} end
  return real.stringify(x)
 end
 if s:find('fw4 graphite-mwan-guard-version',1,true) then return load('fwguard')~='' and 'graphite-fw4-mwan-guard-v1\\n' or '' end
 if s:find('sha256sum ',1,true) then return string.rep('a',64)..'  policy\\n' end
 if s:find('fw4 print',1,true) then
  local d=load('fw-desired');if d=='' then d='["pon0","eth1"]' end
  local out={};for _,v in ipairs(real.parse(d)) do out[#out+1]='"'..v..'"' end
  return 'define wan_devices = { '..table.concat(out,', ')..' }'
 end
 local chain=s:match('nft %%-j list chain inet fw4 ([%%w_]+)')
 if chain then
  local d=load('fw-live');if d=='' then d='["pon0"]' end
  local right={set=real.parse(d)}
  local key=(chain=='input' or chain=='forward') and 'iifname' or 'oifname'
  local match={match={op='==',left={meta={key=key}},right=right}}
  local target=chain=='accept_to_wan' and {accept=true} or {jump={target=chain..'_wan'}}
  local rule={chain=chain,expr={match,target}}
  local raw=real.stringify({nftables={{chain={name=chain}},{rule=rule}}})
  return raw:gsub('"accept":true','"accept":null')
 end
 if s:find('ip -4 rule show',1,true) then return '0:\\tfrom all lookup local\\n32766:\\tfrom all lookup main\\n32767:\\tfrom all lookup default\\n' end
 local n=s:match('ip %%-4 %%-j route show table (%%d+)')
 if n then return load('route-'..n) end
 if s:find('ip -4 -j route',1,true) then return '[]' end
 if s:find('route get',1,true) then return 'dev '..s:match('oif ([%%w%%-]+)')..' src 192.0.2.2' end
 if s:find(' ping ',1,true) then return 'time=15.0 ms' end
 return ''
end}
""" % ('[==['+json.dumps(dump)+']==]',json.dumps(str(t)),json.dumps(str(t/'force-fail'))))
 script=t/'engine.lua';script.write_text("dofile("+json.dumps(str(mock))+")\n"+src.split('\n',1)[1])
 env={**os.environ,'LUA_PATH':f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;;','LUA_CPATH':f'{root}/usr/lib/lua/?.so;;'}
 def run_guard(op):
  return subprocess.run([str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1'),str(script),'fw4-mutate',op,'',''],text=True,capture_output=True,env=env)
 def run(method,body=None):
  p=subprocess.run([str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1'),str(script),method],input=json.dumps(body or {}),text=True,capture_output=True,env=env)
  assert p.returncode==0,p.stderr
  return json.loads(p.stdout)
 assert run('status')['enabled']==False
 assert any(x['interface']=='ponwrt_cellular' for x in run('status')['available'])
 links=[{"interface":"wan","weight":3,"priority":1,"carrier":"mobile"},{"interface":"ponwrt_cellular","weight":1,"priority":2,"carrier":"unicom"}]
 q={"enabled":True,"mode":"weighted","links":links,"rules":[],"carrier_preference":True}
 (t/'fw-desired').write_text('["pon0","eth1"]')
 (t/'fw-live').write_text('["pon0"]')
 (t/'fw-fail').write_text('once')
 nr=(conf/'network').read_bytes();pr=(conf/'ponwrt_multiwan').read_bytes()
 r=run('save',q);assert not r['ok'] and r['error']=='firewall-sync',r
 assert (conf/'network').read_bytes()==nr and (conf/'ponwrt_multiwan').read_bytes()==pr
 (t/'commands').write_text('');(t/'fw-live').write_text('["pon0"]')
 r=run('save',q);assert r['ok'] and r['enabled'],r
 assert (t/'commands').read_text().count('/etc/init.d/firewall reload')==1
 assert json.loads((t/'fw-live').read_text())==['pon0','eth1']
 assert "option auto '1'" in (conf/'network').read_text()
 r=run('tick');assert r['state']=='active',r
 ids={x['interface']:x['slot'] for x in r['links']}
 def reset_commands(): (t/'commands').write_text('')
 def commands(): return (t/'commands').read_text()
 reset_commands();r=run('tick');assert r['state']=='active',r
 assert 'route replace' not in commands() and 'conntrack -D' not in commands() and '/etc/init.d/firewall reload' not in commands(),commands()
 q['links'][0]['weight']=5
 r=run('save',q);assert r['ok'],r
 reset_commands();r=run('tick');assert r['state']=='active',r
 assert 'route replace' not in commands() and 'conntrack -D' not in commands() and '/etc/init.d/firewall reload' not in commands(),commands()
 # Same device/gateway but changed IPv4 address means old NAT identity invalid.
 dump['interface'][2]['ipv4-address']=[{'address':'172.20.10.9','mask':28}]
 (t/'dump').write_text(json.dumps(dump))
 reset_commands();r=run('tick');assert r['state']=='active',r
 assert 'route replace' not in commands(),commands()
 assert commands().count('conntrack -D')==1 and ('conntrack -D --mark 0x%x/0xff0000'%(ids['ponwrt_cellular']*65536)) in commands(),commands()
 # Kernel drift is corrected only for the affected table.
 n=18100+ids['wan']
 (t/f'route-{n}').write_text('[{"type":"blackhole","dst":"default"}]')
 reset_commands();r=run('tick');assert r['state']=='active',r
 assert commands().count('route replace')==1 and f'table {n}' in commands(),commands()
 assert commands().count('conntrack -D')==1,commands()
 q['links'].reverse();r=run('save',q);assert r['ok'],r
 r=run('tick');assert {x['interface']:x['slot'] for x in r['links']}==ids,r
 # Refuse partial active drafts without modifying saved configuration.
 partial={**q,'links':q['links'][:1]}
 r=run('save',partial);assert not r['ok'] and r['error']=='dual-wan-members',r
 assert {x['interface']:x['slot'] for x in run('tick')['links']}==ids
 # Native active LAN and USB cannot coexist, even if manually configured.
 network=(conf/'network').read_text()
 (conf/'network').write_text(network+"config interface 'wan_lan2'\n option proto 'dhcp'\n")
 r=run('save',q);assert not r['ok'] and r['error']=='wan2-conflict',r
 r=run('tick');assert r['state']=='blocked' and r['error']=='wan2-conflict',r
 (conf/'network').write_text(network)
 # Legacy disabled drafts can be preserved and reduced without losing slot IDs.
 q['enabled']=False
 q['links']+=[{'interface':'wan_lan2','weight':1,'priority':3,'carrier':'other'}]
 r=run('save',q);assert r['ok'] and len(r['links'])==3,r
 legacy={**q,'enabled':True}
 r=run('save',legacy);assert not r['ok'] and r['error']=='dual-wan-members',r
 # Simulate old release leaving enabled legacy UCI. Tick blocks, no blind delete.
 old=(conf/'ponwrt_multiwan').read_text().replace("option enabled '0'","option enabled '1'")
 (conf/'ponwrt_multiwan').write_text(old)
 r=run('status');assert r['state']=='blocked' and len(r['links'])==3,r
 r=run('tick');assert r['state']=='blocked' and len(r['links'])==3,r
 r=run('save',q);assert r['ok'] and len(r['links'])==3,r
 q['links']=q['links'][:2];q['enabled']=True
 r=run('save',q);assert r['ok'],r
 assert {x['interface']:x['slot'] for x in run('tick')['links']}==ids
 wired="config device 'br_lan'\n option type 'bridge'\n option name 'br-lan'\n list ports 'lan1'\nconfig interface 'wan_lan2'\n option proto 'dhcp'\n option graphite_port 'lan2'\n option graphite_bridge 'br_lan'\n option auto '0'\n option defaultroute '0'\n option peerdns '0'\n"
 with (conf/'network').open('a') as f:f.write(wired)
 assert any(x['interface']=='wan_lan2' and not x['up'] for x in run('status')['available'])
 switch={**q,'links':[dict(q['links'][1]),{'interface':'wan_lan2','weight':2,'priority':2,'carrier':'telecom'}]}
 nr=(conf/'network').read_bytes();pr=(conf/'ponwrt_multiwan').read_bytes()
 (t/'force-fail').touch()
 r=run('save',switch);assert not r['ok'] and r['error']=='wan2-reload',r
 assert (conf/'network').read_bytes()==nr and (conf/'ponwrt_multiwan').read_bytes()==pr
 (t/'force-fail').unlink()
 r=run('save',switch);assert r['ok'],r
 assert "option auto '0'" in (conf/'network').read_text().split("config interface 'ponwrt_cellular'")[1].split("config interface 'wan_lan2'")[0]
 assert "option auto '1'" in (conf/'network').read_text().split("config interface 'wan_lan2'")[1]
 q['enabled']=False;reset_commands();assert run('save',q)['ok'];assert run('tick')['state']=='disabled'
 assert '/etc/init.d/firewall reload' not in commands(),commands()
 # Generated zone drops a previously known device (e.g. detach/remove).
 (t/'fw-desired').write_text('["pon0"]')
 # force an effective signature change via native profile removal
 p=conf/'network';data=p.read_text();start=data.index("config interface 'ponwrt_cellular'")
 end=data.index("config interface 'wan_lan2'",start)
 p.write_text(data[:start]+data[end:])
 # Actual still contains eth1 and differs from generated desired. An explicit
 # next tick must reconcile, not perpetually reload for retained OFF settings.
 (t/'dump').write_text(json.dumps({'interface':dump['interface'][:2]}))
 reset_commands();r=run('tick');assert r['state']=='disabled',r
 assert commands().count('/etc/init.d/firewall reload')==1,commands()
 reset_commands();r=run('tick');assert r['state']=='disabled',r
 assert '/etc/init.d/firewall reload' not in commands(),commands()
 assert "option auto '0'" in (conf/'network').read_text()
 assert "option defaultroute '0'" in (conf/'network').read_text()
 assert "option peerdns '0'" in (conf/'network').read_text()
 (conf/'firewall').write_text((conf/'firewall').read_text().replace("flow_offloading '0'","flow_offloading '1'"))
 q['enabled']=True;r=run('save',q);assert not r['ok'] and r['error']=='flow-offload',r
 assert run('status')['enabled']==False
 print('PASS native ARM64 UCI save, tick, dual WAN, legacy preservation, stable reorder/removal, WAN2 conflict and refusal with existing flow offload')

 # Managed lifecycle: actual native libuci and durable journal; no network I/O.
 # Clear only mock role state, then prepare std MD + USB fixture.
 (conf/'network').write_text("config interface 'wan'\n option proto 'pppoe'\nconfig interface 'ponwrt_cellular'\n option proto 'dhcp'\n option graphite_managed '1'\n option auto '0'\n option defaultroute '0'\n option peerdns '0'\n")
 (conf/'firewall').write_text((conf/'firewall').read_text().replace("option flow_offloading '1'","option flow_offloading '1'\n option flow_offloading_hw '1'"))
 dump['interface'][1]['device']='pon0.81';dump['interface'][1]['ipv4-address']=[{'address':'198.18.0.1','mask':32}]
 (t/'dump').write_text(json.dumps(dump));(t/'native-ft').write_text('yes');(t/'fwguard').write_text('1\n')
 (t/'ppe-idle').write_text('graphite-mwan-idle-v1 -16\n')
 (t/'fw-live').write_text('["pon0"]');(t/'fw-desired').write_text('["pon0","eth1"]')
 (t/'fwguard').unlink();r=run('status');assert not r['managed_capable'],r
 (t/'fwguard').write_text('1\n')
 r=run('status');assert r['managed_capable'] and r['managed_sources']==['ponwrt_cellular'],r
 req={**q,'enabled':True}
 r=run('save',req);assert r['ok'] and r['managed']['phase']=='prepared',r
 reset_commands();r=run('tick');assert r['managed']['phase']=='waiting-idle' and not r['enabled'],r
 assert 'route replace' not in commands() and 'conntrack -D' not in commands(),commands()
 assert "option flow_offloading '0'" in (conf/'firewall').read_text()
 # Reboot reconciles the pending journal before firewall startup.
 assert run('managed-boot')['ok']
 (t/'ppe-idle').write_text('graphite-mwan-idle-v1 0\n')
 r=run('tick');assert r['ok'] and r['managed']['phase']=='active' and r['enabled'],r
 assert "option flow_offloading '0'" in (conf/'firewall').read_text()
 # Guard rejects exit/flush while policy owns routes, and synchronously
 # drains the scope before a supported native reload.
 reset_commands();assert run_guard('flush').returncode!=0 and '/sbin/fw4 flush' not in commands()
 (t/'mwan-ppe-owned').write_text('1\n');(t/'ppe-table').write_text('on')
 (t/'ppe-idle').write_text('graphite-mwan-idle-v1 -16\n')
 reset_commands();assert run_guard('reload').returncode!=0 and '/sbin/fw4 reload' not in commands(),commands()
 assert (t/'mwan-ppe-owned').exists()
 (t/'ppe-idle').write_text('graphite-mwan-idle-v1 0\n')
 (t/'ppe-table').write_text('on')
 reset_commands();g=run_guard('reload');assert g.returncode==0,g.stderr
 assert commands().index('nft delete table inet ponwrt_mwan_ppe')<commands().index('/sbin/fw4 reload') and not (t/'mwan-ppe-owned').exists(),commands()
 # Actual native nixio lock serializes controller tick during inner fw4.
 (t/'guard-delay').write_text('1');reset_commands()
 child=subprocess.Popen([str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1'),str(script),'fw4-mutate','reload','',''],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 deadline=time.monotonic()+5
 while '/sbin/fw4 reload' not in commands() and time.monotonic()<deadline:time.sleep(.02)
 assert '/sbin/fw4 reload' in commands()
 r=run('tick');assert not r['ok'] and r['error']=='busy',r
 assert child.wait(timeout=6)==0
 (t/'guard-delay').unlink()
 # Pro-mode writes native preference while active; do not apply it.
 original=(conf/'firewall').read_text();(conf/'firewall').write_text(original.replace("option flow_offloading '0'","option flow_offloading '1'"))
 reset_commands();assert run_guard('reload').returncode!=0 and '/sbin/fw4 reload' not in commands()
 (conf/'firewall').write_text(original)
 (t/'ppe-idle').write_text('graphite-mwan-idle-v1 -16\n')
 reset_commands();r=run('save',{'enabled':False,'mode':'failover','links':[],'rules':[]})
 assert r['ok'] and r['managed']['phase']=='restore-pending',r
 assert 'conntrack -D' not in commands() and "option flow_offloading '0'" in (conf/'firewall').read_text(),commands()
 (t/'ppe-idle').write_text('graphite-mwan-idle-v1 0\n')
 r=run('tick');assert r['ok'] and r['state']=='disabled' and 'managed' not in r,r
 assert "option flow_offloading '1'" in (conf/'firewall').read_text() and "option flow_offloading_hw '1'" in (conf/'firewall').read_text()
 assert not (t/'journal/offload-transaction.json').exists()
 print('PASS managed candidate native lifecycle pending idle, boot, activation, fenced restore and exact UCI options')

 # Separate root-only Ethernet opt-in. Actual ARM64 Lua, libuci, nixio,
 # JSON parsing and controller execution; all kernel I/O is represented.
 (t/'eth-lab').touch();(t/'eth-lab').write_text('1')
 (conf/'network').write_text("config interface 'wan'\n option proto 'pppoe'\nconfig interface 'lan'\n option proto 'static'\n option device 'br-lan'\nconfig device\n option type 'bridge'\n option name 'br-lan'\n list ports 'lan1'\n list ports 'lan3'\n list ports 'lan4'\nconfig interface 'wan_lan2'\n option proto 'dhcp'\n option graphite_port 'lan2'\n option graphite_bridge '@device[0]'\n option graphite_vlan ''\n option device 'lan2'\n option metric '620'\n option auto '0'\n option defaultroute '0'\n option peerdns '0'\n")
 (conf/'firewall').write_text((conf/'firewall').read_text().replace("flow_offloading '1'","flow_offloading '0'").replace("flow_offloading_hw '1'","flow_offloading_hw '0'"))
 dump['interface'][2]={'interface':'wan_lan2','proto':'dhcp','device':'lan2','l3_device':'lan2','up':True,'ipv4-address':[{'address':'192.168.250.100','mask':24}],'route':[{'target':'0.0.0.0','mask':0,'nexthop':'192.168.250.1'}]}
 (t/'dump').write_text(json.dumps(dump))
 def neigh(mac):
  (t/'gateway-neigh').write_text(json.dumps([{'dst':'192.168.250.1','dev':'lan2','lladdr':mac,'state':['STALE']},{'dst':'192.168.250.123','dev':'lan2','state':['FAILED']}]))
 neigh('02:47:52:41:46:32')
 (t/'native-ft').write_text('');(t/'fw-live').write_text('["pppoe-wan","lan2"]');(t/'fw-desired').write_text('["pppoe-wan","lan2"]')
 (t/'ppe-idle').write_text('graphite-mwan-idle-v1 0\n')
 req={'enabled':True,'mode':'weighted','links':[{'interface':'wan','weight':1,'priority':1,'carrier':'other'},{'interface':'wan_lan2','weight':1,'priority':2,'carrier':'other'}],'rules':[]}
 validnetwork=(conf/'network').read_text()
 for alias in ('@device[-1]','@device[01]','@interface[0]','@device[1]','unknown'):
  (conf/'network').write_text(validnetwork.replace('@device[0]',alias))
  assert not any(x['interface']=='wan_lan2' for x in run('status')['available']),alias
 (conf/'network').write_text(validnetwork)
 assert run('save',req)['ok']
 r=run('tick');assert r['state']=='active' and not (t/'ppe-table').exists(),r
 arm=t/'ethernet-arm';arm.write_text('1\n');arm.chmod(0o644)
 r=run('tick');assert r['state']=='active' and not (t/'mwan-ppe-ethernet-route').exists(),r
 arm.chmod(0o600)
 # Unfiltered observation must reject any duplicate gateway on another dev.
 goodneigh=(t/'gateway-neigh').read_text()
 duplicate=json.loads(goodneigh)+[{'dst':'192.168.250.1','dev':'lan3','lladdr':'02:47:52:41:46:33','state':['REACHABLE']}]
 (t/'gateway-neigh').write_text(json.dumps(duplicate))
 r=run('tick');assert r['state']=='active' and r['ppe']['reason']=='ethernet-neighbor' and not (t/'mwan-ppe-ethernet-route').exists(),r
 (t/'gateway-neigh').write_text(goodneigh)
 reset_commands();r=run('tick');assert r['state']=='active' and r.get('ppe',{}).get('wan2')=='candidate', (r,commands())
 spec=json.loads((t/'mwan-ppe-ethernet-route').read_text());n=spec['table'];rows=t/f'route-{n}'
 assert len(json.loads(rows.read_text()))==2
 assert 'ct direction reply' in (t/'ppe-table').read_text() and 'ct direction original' in (t/'ppe-table').read_text()
 assert commands().index('route add 10.0.0.0/24')<commands().index('nft -f '+str(t/'mwan-ppe.nft'))
 reset_commands();r=run('tick');assert r.get('ppe',{}).get('wan2')=='candidate',r
 assert 'route add' not in commands() and 'route del' not in commands() and 'nft delete table inet' not in commands(),commands()
 neigh('02:47:52:41:46:33')
 reset_commands();r=run('tick');assert r.get('ppe',{}).get('wan2')=='candidate',r
 assert commands().index('nft delete table inet')<commands().index('route del 10.0.0.0/24')<commands().index('route add 10.0.0.0/24'),commands()
 # Strict native idle fence failure retains ownership and blocks FIB writes.
 (t/'ppe-idle').write_text('graphite-mwan-idle-v1 -16\n')
 neigh('02:47:52:41:46:34')
 reset_commands();r=run('tick');assert r['state']=='blocked' and r['error']=='ppe-drain',r
 assert (t/'mwan-ppe-ethernet-route').exists() and 'route del 10.0.0.0/24' not in commands() and 'route replace' not in commands(),commands()
 assert not arm.exists()
 (t/'ppe-idle').write_text('graphite-mwan-idle-v1 0\n')
 assert run('ppe-stop')['ok']
 arm.write_text('1\n');arm.chmod(0o600);r=run('tick');assert r.get('ppe',{}).get('wan2')=='candidate',r
 # Reject foreign prefix: table retirement occurs; no deletion/route rewrite.
 oldrows=json.loads(rows.read_text());foreign=[dict(x,protocol='99') if x['dst']=='10.0.0.0/24' else x for x in oldrows];rows.write_text(json.dumps(foreign))
 reset_commands();r=run('tick');assert r['state']=='blocked' and r['error']=='ppe-drain',r
 assert 'nft delete table inet' in commands() and 'route del 10.0.0.0/24' not in commands() and 'route replace' not in commands() and 'conntrack -D' not in commands(),commands()
 assert (t/'mwan-ppe-ethernet-route').exists() and json.loads(rows.read_text())==foreign
 # Simulate manual repair under independent owner verification. Explicit stop
 # retires only matching protocol/prefix route; other routes stay untouched.
 rows.write_text(json.dumps(oldrows));reset_commands();assert run('ppe-stop')['ok']
 assert not (t/'mwan-ppe-ethernet-route').exists() and len(json.loads(rows.read_text()))==1
 arm.write_text('1\n');arm.chmod(0o600);(t/'ppe-install-fail').write_text('1')
 reset_commands();r=run('tick');assert r['state']=='active' and r['ppe']['reason']=='ppe-install',r
 assert not (t/'mwan-ppe-ethernet-route').exists() and len(json.loads(rows.read_text()))==1
 assert 'route add 10.0.0.0/24' in commands() and 'route del 10.0.0.0/24' in commands()
 print('PASS native ARM64 Ethernet opt-in, native identity collector, route journal, dual rule, stable tick, gateway drift, foreign FIB refusal, install rollback')

 # Managed Ethernet workflow (no lab arm), qualified existing runtime scope.
 arm.unlink(missing_ok=True);(t/'ppe-install-fail').unlink(missing_ok=True)
 assert run('save',{**req,'enabled':False})['ok']
 (conf/'firewall').write_text((conf/'firewall').read_text().replace("flow_offloading '0'","flow_offloading '1'").replace("flow_offloading_hw '0'","flow_offloading_hw '1'"))
 (t/'native-ft').write_text('yes');(t/'ppe-idle').write_text('graphite-mwan-idle-v1 0\n')
 r=run('status');assert r['managed_sources']==['wan_lan2'],r
 r=run('save',{**req,'managed_offload':True});assert r['ok'] and r['managed']['source']=='wan_lan2',r
 r=run('tick');assert r['ok'] and r['managed']['phase']=='active',r
 r=run('tick');assert r.get('ppe',{}).get('wan2')=='candidate' and not arm.exists(),r
 assert (t/'mwan-ppe-ethernet-route').exists()
 reset_commands();g=run_guard('reload');assert g.returncode==0,g.stderr
 assert commands().index('nft delete table inet')<commands().index('route del 10.0.0.0/24')<commands().index('/sbin/fw4 reload'),commands()
 assert not (t/'mwan-ppe-ethernet-route').exists()
 r=run('save',{'enabled':False,'mode':'failover','links':[],'rules':[]});assert r['ok'] and not r.get('managed'),r
 assert "option flow_offloading '1'" in (conf/'firewall').read_text()
 print('PASS managed Ethernet no lab marker, actual dual scope drain before fw4, restore normal flags')
