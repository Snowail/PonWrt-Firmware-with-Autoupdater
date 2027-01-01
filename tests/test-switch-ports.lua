-- SPDX-License-Identifier: MIT
-- Actual switch planner + RPC entry. All device, FS, UCI and ubus state is
-- isolated in memory. Can run under unpacked target ARM64 Lua 5.1 with QEMU.
local root=(arg[0]:match('^(.*)/tests/') or '.')..'/overlay'
package.path=root..'/usr/lib/lua/?.lua;'..package.path
local M=require('luci.ponwrt_switch')
local function copy(x)if type(x)~='table'then return x end local r={}for k,v in pairs(x)do r[k]=copy(v)end return r end
local function eq(a,b)assert(a==b,tostring(a)..' != '..tostring(b))end
local function fail(code,fn)local ok,e=pcall(fn);assert(not ok and e==code,tostring(e)..' != '..code)end
local function row(n,t,v)v=copy(v);v['.name']=n;v['.type']=t;return v end
local function list_iter(a)local n=0;return function()n=n+1;return a[n]end end
local board={network={lan={ports={'lan2','lan1','lan5','wlan0','zt0','pon0.81','ethfake','ethmissing','bad/path'}},wan={device='pon0'}}}
local paths,links,types,entries={},{},{},{}
local function port(n,i,member,carrier,physical)
 local p='/sys/class/net/'..n;links[p]=physical and '../../devices/platform/test/net/'..n or '../../devices/virtual/net/'..n;types[p]='dir'
 for k,v in pairs({type='1',ifindex=tostring(i),carrier=carrier,flags='0x1003',operstate=carrier=='1' and 'up' or 'down',speed='2500',duplex='full',mtu='1500'})do paths[p..'/'..k]=v..'\n' end
 for k,v in pairs({rx_bytes='18446744073709551615',tx_bytes='9007199254740993',rx_packets='0',tx_packets='4',rx_errors='0',rx_dropped='1',tx_dropped='0'})do paths[p..'/statistics/'..k]=v..'\n' end
 if member then types['/sys/class/net/br-lan/brif/'..n]='link' end
 return p
end
local p1=port('lan1',11,true,'1',true);local p2=port('lan2',12,true,'0',true);local p5=port('lan5',15,false,'1',true)
port('zt0',20,false,'1',false);port('wlan0',21,false,'1',true);types['/sys/class/net/wlan0/phy80211']='link';port('ethfake',22,false,'1',false)
port('pon0.81',31,false,'1',false)
local pon=port('pon0',30,false,'1',true);paths[pon..'/speed']='-1\n';paths[pon..'/duplex']='unknown\n'
links[pon..'/xpon']='../../controller';types[pon..'/xpon']='dir'
local b='/sys/class/net/br-lan';types[b..'/bridge']='dir';entries[b..'/brif']={'lan1','lan2'}
paths[b..'/bridge/multicast_snooping']='0';paths[b..'/bridge/multicast_querier']='0';paths[b..'/bridge/stp_state']='0';paths[b..'/bridge/vlan_filtering']='0'
local F={readfile=function(p)return paths[p]end,readlink=function(p)return links[p]end,stat=function(p,k)if k=='type'then return types[p]end return types[p] and {} or nil end,dir=function(p)return entries[p] and list_iter(entries[p])end}
local a,known=M.inventory(board,F);assert(known and #a==4);eq(a[1].name,'lan2');eq(a[2].name,'lan1');eq(a[3].name,'lan5');eq(a[4].role,'pon')
assert(a[1].speed==nil and a[1].duplex==nil and a[2].speed==2500 and a[2].duplex=='full')
eq(a[2].stats.rx_bytes,'18446744073709551615');eq(a[2].stats.tx_bytes,'9007199254740993');assert(not a[2].stats.tx_errors and a[4].speed==nil)
paths[p1..'/statistics/rx_bytes']='18446744073709551616';assert(M.inventory(board,F)[2].stats.rx_bytes==nil);paths[p1..'/statistics/rx_bytes']='18446744073709551615'
types[pon..'/xpon']=nil;eq(#M.inventory(board,F),3);types[pon..'/xpon']='dir'
eq(#M.inventory({network={lan={device='lan1'}}},F),2);eq(#M.inventory({},F),0)
-- Actual native schema fields only, including registered vs configured.
local function optical(mode,state,signal,lifecycle)
 return {schema_version=1,line={active_mode=mode,configured_mode=mode,optical_signal=signal,lifecycle=lifecycle or 'operational',private_serial='DO NOT RETURN'},registration={onu_state=state,private_auth='DO NOT RETURN'}}
end
for _,mode in ipairs({'gpon','xgpon','xgspon'}) do local v=M.optical(optical(mode,'O5',true));eq(v.state,'registered');eq(v.active_mode,mode);assert(not v.private_serial and not v.private_auth) end
eq(M.optical(optical('xgpon','O4',true,'protocol-activating')).state,'registering')
eq(M.optical(optical('xgpon','O5',false)).state,'no-signal')
local stopped=optical('none','O1',true,'stopped');stopped.line.configured_mode='xgspon';local v=M.optical(stopped);eq(v.state,'inactive');eq(v.configured_mode,'xgspon');assert(not v.active_mode)
eq(M.optical({schema_version=9}).state,'unknown')
local invalid=optical('unrecognized','O5',true);assert(not M.optical(invalid).active_mode and M.optical(invalid).state=='unknown')
local epon=optical('epon-10g-1g','O1',true);epon.registration.mpcp_state='registered';eq(M.optical(epon).state,'registered')
local br=M.runtime(F);eq(#br.members,2);eq(br.stp,'0');eq(br.igmp,'0');eq(br.querier,'0');eq(br.stp_engine,'disabled')
paths[b..'/bridge/stp_state']='2';local u=M.runtime(F);eq(u.stp,'1');eq(u.stp_engine,'userspace')
paths[b..'/bridge/stp_state']='1';local k=M.runtime(F);eq(k.stp,'1');eq(k.stp_engine,'kernel')
paths[b..'/bridge/stp_state']='255';assert(not M.runtime(F).stp);paths[b..'/bridge/stp_state']='0'
for n,v in pairs({lan1='4',lan2='0'})do paths[b..'/brif/'..n..'/state']=v end
local stp_ports=M.inventory(board,F);local by={};for _,v in ipairs(stp_ports)do by[v.name]=v end
eq(by.lan1.stp_port_state,'blocking');eq(by.lan2.stp_port_state,'disabled');assert(not by.pon0.stp_port_state and not by.lan5.stp_port_state)
local rows={row('devlan','device',{name='br-lan',type='bridge',ports={'lan1','lan2'},multicast_querier='1'}),
 row('lan','interface',{proto='static',device='br-lan',ipaddr='192.0.2.1'}),row('wan','interface',{proto='pppoe',device='pon0.81',username='private-user',password='private-pass'}),
 row('wan6','interface',{device='@wan',proto='dhcpv6'}),row('iptvdev','device',{type='bridge',name='br-iptv',ports={'lan5','pon0.85'},stp='0',igmp_snooping='1'}),row('iptv','interface',{device='br-iptv',proto='none'})}
local req={igmp='1',stp='keep'}
local p=M.plan(rows,a,br,true,false,req);eq(p.section,'devlan');eq(p.values.igmp_snooping,'1');assert(not p.values.stp and p.change and p.summary.stp.target=='default')
assert(M.status(rows,a,br,true,false).editable);assert(not M.plan(rows,a,br,true,false,{igmp='keep',stp='keep'}).change)
fail('switch_value',function()M.plan(rows,a,br,true,false,{igmp='1; reboot',stp='0'})end)
fail('switch_management',function()M.plan(rows,a,br,false,false,req)end)
fail('pending',function()M.plan(rows,a,br,true,true,req)end)
local r=copy(rows);r[1].ports={'lan1','wlan0'};fail('switch_custom',function()M.plan(r,a,br,true,false,req)end)
r=copy(rows);r[1].vlan_filtering='1';fail('switch_custom',function()M.plan(r,a,br,true,false,req)end)
r=copy(rows);r[5].ports={'lan1','pon0.85'};fail('switch_custom',function()M.plan(r,a,br,true,false,req)end)
r=copy(rows);r[#r+1]=row('unsafealias','interface',{proto='dhcp',device='@lan'});fail('switch_custom',function()M.plan(r,a,br,true,false,req)end)
r=copy(rows);r[#r+1]=row('vlan','bridge-vlan',{device='br-lan',ports={'lan2:t'},vlan='81'});fail('switch_custom',function()M.plan(r,a,br,true,false,req)end)
local detached=copy(br);detached.members={'lan1','wlan0'};fail('switch_custom',function()M.plan(rows,a,detached,true,false,req)end)
local nosens=copy(br);nosens.stp=nil;local unavailable=M.status(rows,a,nosens,true,false);assert(not unavailable.editable and unavailable.reason=='switch_runtime');fail('switch_runtime',function()M.plan(rows,a,nosens,true,false,req)end)
local down=copy(a);down[2].carrier='0';fail('switch_management',function()M.plan(rows,down,br,true,false,req)end)
assert(M.snapshot(rows,p,br,a)~=M.snapshot(rows,p,br,down) or M.status(rows,down,br,true,false).editable==false)
-- RPC transaction fixture using the exact production entry and native
-- session-style APIs, isolated commit/stage/rollback simulation.
local committed=copy(rows);local staged,backup,deadline;local now,seq,writes,applies=1,0,0,0
local active,dirty=true,false;local reject,mutate
local d='/var/run/ponwrt-wanvlan';local af=d..'/active';local pf=d..'/basic-preview';local fstate,meta={},{}
local indata,outdata,last;local ponData=optical('xgpon','O5',true);local opticalReads=0
local sid=string.rep('c',32)
local osio,osarg,osprint=io,arg,print
local function advance(n)now=now+n;if deadline and now>=deadline then committed=backup;backup=nil;deadline=nil;staged=nil;paths[b..'/bridge/multicast_snooping']='0';paths[b..'/bridge/stp_state']='0' end end
local origread=F.readfile
F.readfile=function(x)if x=='/proc/uptime'then return now..'.0 0.0' elseif x=='/proc/sys/kernel/random/uuid'then seq=seq+1;return string.format('%032x',seq) elseif x=='/etc/board.json'then return 'BOARD' elseif fstate[x]then return x else return origread(x)end end
F.lstat=function(x)return meta[x]end;F.mkdir=function(x,m)eq(m,'700');meta[x]={uid=0,type='dir',modedec=700};return true end;F.unlink=function(x)fstate[x]=nil;meta[x]=nil;return true end
package.preload['nixio.fs']=function()return F end
package.preload['luci.jsonc']=function()return {parse=function(x)return x=='BOARD' and board or x=='IN' and indata or x=='PON_JSON' and ponData or fstate[x]end,stringify=function(v)if v.sid or v.digest then last=copy(v);return 'STATE' else outdata=copy(v);return 'OUT'end end}end
-- Snapshot collision fixture implements deterministic hash only; production
-- uses fixed BusyBox SHA256 helper, separately exercised by existing WAN QA.
package.preload['luci.ponwrt_wan_digest']=function()return {sha256=function(x)local n=0;for i=1,#x do n=(n*131+x:byte(i))%2147483647 end;return string.format('%064x',n)end}end
package.preload.uci=function()return {cursor=function()return {changes=function()return dirty and {network={}} or {} end,foreach=function(self,c,t,cb)if c=='network'then for _,v in ipairs(committed)do cb(v)end else return false end return true end}end}end
package.preload.ubus=function()return {connect=function()return {call=function(self,obj,method,args)
 if method==reject then return nil,5 end
 if obj=='network.interface.lan'then if not active then return nil,4 end return {up=true,l3_device='br-lan'}end
 if method=='create'then staged=copy(committed);return {ubus_rpc_session=sid}end
 eq(args.ubus_rpc_session,sid)
 if method=='grant'then eq(args.scope,'uci');eq(#args.objects,2)
 elseif method=='changes'then return {changes={}}
 elseif method=='set'then eq(args.config,'network');eq(args.section,'devlan');writes=writes+1;for k,v in pairs(args.values)do assert(k=='igmp_snooping' or k=='stp');staged[1][k]=v end;if mutate then committed[3].metric='20' end
 elseif method=='apply'then eq(args.timeout,90);assert(args.rollback);applies=applies+1;backup=committed;committed=staged;deadline=now+90;paths[b..'/bridge/multicast_snooping']=committed[1].igmp_snooping or '0';paths[b..'/bridge/stp_state']=committed[1].stp or '0'
 elseif method=='confirm'then assert(backup);backup=nil;deadline=nil
 elseif method=='rollback'then assert(backup);committed=backup;backup=nil;deadline=nil;paths[b..'/bridge/multicast_snooping']=committed[1].igmp_snooping or '0';paths[b..'/bridge/stp_state']=committed[1].stp or '0'
 elseif method~='destroy'then error('unexpected '..method)end
 end}end}end
local function rpc(m,req)indata=req or {};outdata=nil;io={read=function()return 'IN'end,popen=function(cmd,mode)eq(cmd,'/usr/bin/timeout 2 /usr/sbin/ponctl --device pon0 status --json 2>/dev/null');eq(mode,'r');opticalReads=opticalReads+1;return {read=function(_,n)eq(n,32769);return 'PON_JSON'end,close=function()end}end,open=function(p,mode)assert(p==af or p==pf);eq(mode,'w');return {write=function()fstate[p]=last;meta[p]={uid=0,type='reg',modedec=600,nlink=1,size=100};return true end,close=function()return true end}end};arg={[1]=m};print=function()end
 local ok,e=pcall(dofile,root..'/usr/libexec/ponwrt-wanvlan.lua');io=osio;arg=osarg;print=osprint;assert(ok,e);assert(outdata);return outdata end
local function preview(a)local r=rpc('switch_preview',{igmp=a.igmp,stp=a.stp,ubus_rpc_session=string.rep('a',32)});assert(r.ok and r.expect and r.plan and not r.plan.password and not r.plan.username);return r.expect end
assert(rpc('switch_status',{ubus_rpc_session=string.rep('a',32)}).ok);eq(rpc('switch_status',{extra='unknown'}).error,'invalid');eq(rpc('switch_status',{ubus_rpc_session='bad'}).error,'invalid');eq(rpc('switch_preview',{igmp='1',stp='keep',extra='unknown'}).error,'invalid');
local s=rpc('switch_status');assert(s.ok and #s.ports==4 and s.config.editable);eq(writes,0);eq(opticalReads,0);assert(not s.ports[4].optical)
paths[b..'/bridge/stp_state']='2';s=rpc('switch_status');assert(s.ok and s.config.editable);eq(s.config.runtime.stp,'1');eq(s.config.runtime.stp_engine,'userspace');assert(preview({igmp='keep',stp='0'}));paths[b..'/bridge/stp_state']='0'
s=rpc('switch_status',{include_optical='1'});eq(opticalReads,1);eq(s.ports[4].optical.active_mode,'xgpon');eq(s.ports[4].optical.state,'registered');assert(not s.ports[2].optical)
eq(rpc('switch_status',{include_optical='bad'}).error,'invalid');eq(opticalReads,1)
ponData={schema_version=0};s=rpc('switch_status',{include_optical='1'});eq(s.ports[4].optical.state,'unknown');eq(opticalReads,2)
ponData=optical('xgpon','O5',true)
active=false;s=rpc('switch_status');assert(s.ok and #s.ports==4 and not s.config.editable);active=true
assert(not rpc('switch_apply',req).ok);eq(writes,0)
dirty=true;eq(rpc('switch_preview',req).error,'pending');dirty=false
local a={igmp='1',stp='keep'};a.expect=preview(a);eq(writes,0);eq(applies,0)
a.stp='1';eq(rpc('switch_apply',a).error,'stale');a.stp='keep';a.expect=preview(a)
committed[5].stp='1';eq(rpc('switch_apply',a).error,'stale');committed[5].stp='0';a.expect=preview(a)
advance(121);eq(rpc('switch_apply',a).error,'stale');a.expect=preview(a)
mutate=true;eq(rpc('switch_apply',a).error,'stale');eq(applies,0);mutate=false;committed[3].metric=nil
a.expect=preview(a);reject='set';assert(not rpc('switch_apply',a).ok);reject=nil;eq(applies,0);assert(not fstate[af])
a.expect=preview(a);local t=rpc('switch_apply',a);assert(t.ok and t.token and t.seconds==90 and not t.sid);eq(committed[1].igmp_snooping,'1');eq(committed[1].stp,nil);eq(committed[1].multicast_querier,'1');eq(committed[5].igmp_snooping,'1');eq(committed[3].password,'private-pass')
assert(rpc('switch_status').pending and not rpc('switch_status').config.editable)
eq(rpc('switch_preview',{igmp=a.igmp,stp=a.stp}).error,'pending');eq(rpc('bridge_preview',{}).error,'pending');assert(not rpc('confirm',{token='bad'}).ok)
assert(rpc('rollback',{token=t.token}).ok);assert(committed[1].igmp_snooping==nil);eq(committed[5].ports[1],'lan5')
a.expect=preview(a);t=rpc('switch_apply',a);assert(t.ok);advance(91);assert(committed[1].igmp_snooping==nil and not rpc('switch_status').pending)
a={igmp='1',stp='1'};a.expect=preview(a);t=rpc('switch_apply',a);assert(t.ok and rpc('confirm',{token=t.token}).ok);advance(100);eq(committed[1].igmp_snooping,'1');eq(committed[1].stp,'1');assert(not rpc('switch_apply',a).ok and not fstate[af])
print('PASS exact switch inventory/planner/RPC entry: variable board ports, PON controller bind, virtual exclusions, unknown/counter precision, absent netifd read-only, complex layout rejection, isolated IGMP/STP preview/stale/expiry/shared transaction, scoped write, retain IPTV, explicit and timed rollback/confirm.')
