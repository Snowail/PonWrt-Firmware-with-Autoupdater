-- ONLY launched in a disposable, isolated test root by test-wanvlan-real-rpcd.sh.
assert(io.open('/.ponwrt-wanvlan-ci','r'),'refusing to run outside ephemeral fixture')
assert(not io.open('/proc/device-tree/compatible','r'),'physical device is not a fixture')
local real=require('ubus')
local UC=require('uci')
local json=require('luci.jsonc')
package.loaded.ubus={connect=function()
 local c=assert(real.connect());return {call=function(_,o,m,a)
  if o=='network.interface.lan' then return {up=true,l3_device='br-lan'} end
  return c:call(o,m,a)
 end}
end}
local P=print
local function call(m,x)
 local oldarg,inp,pr=arg,io.read,print
 local res; arg={[1]=m};io.read=function()return json.stringify(x or {})end;print=function(s)res=assert(json.parse(s))end
 dofile('/usr/libexec/ponwrt-wanvlan.lua')
 io.read=inp;arg=oldarg;print=pr
 return res
end
local function check(x)
 if not x.ok then error('RPC FAILED '..tostring(x.error)) end;return x
end
local function current()
 local c=UC.cursor();assert(c:get('network','wan','password')=='fixture-private');assert(c:get('network','lan','ipaddr')=='192.0.2.1')
 return c:get('network','wan','device'),c:get('network','wan6','device')
end
local function trial(vid)
 local p=check(call('preview',{vid=vid}));return check(call('apply',{vid=vid,expect=p.expect}))
end
assert(check(call('status',{ubus_rpc_session=string.rep('a',32)})).device=='pon0')
assert(call('status',{unknown='field'}).error=='invalid')
-- Native Basic LAN/firewall uses the same real rpcd staging and rollback path
-- (LuCI ui.changes.apply(true)) as Professional edits. Explicit reversals
-- must restore *all* touched configs; no direct commit or kernel side effects.
local conn=assert(real.connect())
local function tx(obj,method,args)
 local r,e=conn:call(obj,method,args or {});assert(not e,obj..'.'..method..' '..tostring(e));return r or {}
end
local sid=assert(tx('session','create',{timeout=135}).ubus_rpc_session)
tx('session','grant',{ubus_rpc_session=sid,scope='uci',objects={{'network','read'},{'network','write'},{'dhcp','read'},{'dhcp','write'},{'firewall','read'},{'firewall','write'}}})
assert(not next(tx('uci','changes',{ubus_rpc_session=sid}).changes))
local lanEdits={ipaddr='192.0.2.7',ip6addr='fd12:3456:789a::42/64',ip6ifaceid='::ab'}
local dhcpEdits={start='110',limit='10',force='0',ra='disabled'}
local fwEdits={forward='DROP',flow_offloading_hw='1'}
local function set(config,section,values)
 tx('uci','set',{ubus_rpc_session=sid,config=config,section=section,values=values})
end
set('network','lan',lanEdits);set('network','globals',{ula_prefix='fd00:1234:beef::/48'});set('dhcp','lan',dhcpEdits);set('firewall','defaults',fwEdits)
assert(UC.cursor():get('network','lan','ipaddr')=='192.0.2.1')
tx('uci','apply',{ubus_rpc_session=sid,timeout=90,rollback=true})
local function section(config,name,values)
 local c=UC.cursor();for k,v in pairs(values)do assert(c:get(config,name,k)==v,config..'.'..name..'.'..k)end
end
section('network','lan',lanEdits);section('network','globals',{ula_prefix='fd00:1234:beef::/48'});section('dhcp','lan',dhcpEdits);section('firewall','defaults',fwEdits)
section('network','lan',{ip6assign='60'});section('dhcp','lan',{dhcpv6='disabled',ra_slaac='1'});section('firewall','wan',{masq='1'})
tx('uci','rollback',{ubus_rpc_session=sid})
section('network','lan',{ipaddr='192.0.2.1',ip6ifaceid='::1'});section('network','globals',{ula_prefix='fd12:3456:789a::/48'});section('dhcp','lan',{start='100',limit='150',force='1',ra='server'});section('firewall','defaults',{forward='REJECT'})
assert(UC.cursor():get('network','lan','ip6addr')==nil and UC.cursor():get('firewall','defaults','flow_offloading_hw')==nil)
tx('session','destroy',{ubus_rpc_session=sid})
print('PASS real ARM64 rpcd isolated LAN/DHCP/IPv6/firewall multi-config staging, scope, apply and complete explicit rollback')
-- Independently retaining blank masked PPPoE fields on the real private
-- rpcd transaction, with no credentials in public status/preview replies.
local bs=check(call('basic_status',{ubus_rpc_session=string.rep('a',32)}))
assert(bs.has_username and bs.has_password and bs.has_credentials and bs.username==nil and bs.password==nil)
assert(not json.stringify(bs):find('fixture-user',1,true) and not json.stringify(bs):find('fixture-private',1,true))
local function trial_secret(u,p)
 local args={line='pon0',vid='',proto='pppoe',ipv6='keep',account='replace',username=u,password=p}
 local v=check(call('basic_preview',args));assert(v.expect and v.plan and v.plan.username==nil and v.plan.password==nil)
 local raw=json.stringify(v);assert(not raw:find('fixture-user',1,true) and not raw:find('fixture-private',1,true) and not raw:find('fixture-replacement-',1,true))
 local cur=UC.cursor();assert(cur:get('network','wan','username')=='fixture-user' and cur:get('network','wan','password')=='fixture-private')
 args.expect=v.expect;return check(call('basic_apply',args))
end
local t1=trial_secret('fixture-replacement-user','')
section('network','wan',{username='fixture-replacement-user',password='fixture-private'});check(call('rollback',{token=t1.token}))
section('network','wan',{username='fixture-user',password='fixture-private'})
local t2=trial_secret('','fixture-replacement-pass')
section('network','wan',{username='fixture-user',password='fixture-replacement-pass'});check(call('rollback',{token=t2.token}))
section('network','wan',{username='fixture-user',password='fixture-private'})
print('PASS real ARM64 rpcd username-only and password-only writes retain other PPPoE credential, secret-free replies, rollback')

-- Actual native transaction for independently disabling downstream prefix
-- delegation, without changing WAN IPv6 state or professional DHCPv6 knobs.
local ds=check(call('basic_status'));assert(ds.delegate=='on' and #ds.lines==1 and ds.lines[1]=='pon0')
local da={line='pon0',vid='',proto='pppoe',ipv6='keep',delegate='off',account='keep',username='',password=''}
local dv=check(call('basic_preview',da));assert(dv.plan.delegate_effective=='off');da.expect=dv.expect
local dt=check(call('basic_apply',da));section('network','wan6',{delegate='0',reqprefix='56',sourcefilter='0',proto='dhcpv6',device='pon0'})
assert(UC.cursor():get('network','wan','ipv6')==nil)
check(call('rollback',{token=dt.token}));section('network','wan6',{delegate='1',reqprefix='56',sourcefilter='0',device='pon0'})
print('PASS real native DHCPv6 delegation independent apply/rollback, preserving upstream request length, source routing and WAN IPv6')

local t=trial('81');assert(t.token and #t.token==32);assert(check(call('status')).pending)
local a,b=current();assert(a=='pon0.81' and b=='pon0.81')
local c=UC.cursor();assert(c:get('network','pw_wan_vlan_81','type')=='8021q');assert(c:get('network','pw_wan_vlan_81','ifname')=='pon0')
assert(not call('confirm',{token=string.rep('0',32)}).ok)
check(call('rollback',{token=t.token}));a,b=current();assert(a=='pon0' and b=='pon0')
t=trial('81');check(call('confirm',{token=t.token}));a,b=current();assert(a=='pon0.81' and b=='pon0.81')
t=trial('');assert(current()=='pon0')
print('PASS real target-architecture ubus/rpcd session grant, private UCI staging/union, apply, confirm, explicit rollback and retained credentials. Waiting for native 90s automatic rollback…')
require('nixio').nanosleep(93)
a,b=current();assert(a=='pon0.81' and b=='pon0.81');assert(check(call('status')).device=='pon0.81')
print('PASS real rpcd timeout restored the last confirmed VLAN without an active browser.')
