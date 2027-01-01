-- SPDX-License-Identifier: MIT
-- Real planner and RPC entry; only UCI/ubus/fs/digest device boundary is mocked.
local root=(arg[0]:match('^(.*)/tests/') or '.')..'/overlay'
package.path=root..'/usr/lib/lua/?.lua;'..package.path
local B=require('luci.ponwrt_basic_wan')
local function clone(x) if type(x)~='table' then return x end local y={} for k,v in pairs(x) do y[k]=clone(v) end return y end
local function eq(a,b) assert(a==b,tostring(a)..' ~= '..tostring(b)) end
local function fail(code,fn) local ok,e=pcall(fn);assert(not ok and e==code,tostring(e)..' != '..code) end
local function rows()
 return {{['.type']='device',['.name']='brlan',name='br-lan',type='bridge',ports={'lan1','lan2'}},
 {['.type']='interface',['.name']='lan',proto='static',device='br-lan',ipaddr='192.0.2.1',netmask='255.255.255.0'},
 {['.type']='interface',['.name']='wan',proto='dhcp',device='pon0',metric='10'},
 {['.type']='interface',['.name']='other',proto='none',device='zt0'}}
end
local function request(p)
 local a={line='pon0',vid='81',proto='pppoe',ipv6='on',account='replace',username='fixture-user',password='fixture-password'}
 for k,v in pairs(p or {})do a[k]=v end;return a
end
local function plan(s,a)return B.plan(s,a,function()return false end,'xgspon')end
local s=rows();local p=plan(s,request());eq(p.summary.old,'pon0');eq(p.summary.target,'pon0.81');eq(p.sets.wan.username,'fixture-user');eq(p.sets.wan.password,'fixture-password');eq(p.sets.wan.ipv6,'1');eq(p.adds[1].name,'pw_wan_vlan_81');eq(p.adds[2].name,'wan6');eq(p.adds[2].values.device,'@wan');assert(not p.summary.password and not p.summary.username and not p.sets.lan and not p.sets.other)
for _,x in ipairs{{line='pon1'},{proto='static'},{ipv6='bad'},{vid='4095'},{vid='081'},{username=''},{password='a\nb'},{password=string.rep('x',129)},{account='keep'}} do assert(not pcall(plan,s,request(x))) end
local a=request({proto='dhcp',account='keep',username='',password='',ipv6='keep',vid='' });assert(not plan(s,a).change)
do local t=rows();t[3].proto='pppoe';t[3].username='old';t[3].password='safe';t[3].ipv6='auto';local p=plan(t,request({proto='dhcp',account='keep',username='',password='',ipv6='keep'}));assert(p.summary.wan6_add);eq(p.sets.wan.proto,'dhcp');assert(p.sets.wan.password==nil);eq(p.adds[2].name,'wan6') end
do local t=rows();t[3].proto='pppoe';t[3].username='old';t[3].password='safe';t[5]={['.name']='wan6',['.type']='interface',proto='dhcpv6',device='pon0'};local p=plan(t,request({account='keep',username='',password='',ipv6='off'}));eq(p.sets.wan6.device,'@wan');eq(p.sets.wan6.disabled,'1');eq(p.sets.wan.ipv6,'0');assert(not p.sets.wan.password) end
do local t=rows();t[1].ports={'lan1','pon0.81'};fail('bridge',function()plan(t,request())end);t=rows();t[4].device='pon0.81';fail('used',function()plan(t,request())end);t=rows();t[3].ipaddr='192.0.2.88';fail('complex',function()plan(t,request())end);t=rows();t[5]={['.type']='interface',['.name']='wan6',proto='dhcpv6',device='other'};fail('wan6',function()plan(t,request())end)end
assert(B.snapshot(s,p,'xgspon')~=B.snapshot(s,plan(s,request({password='changed'})),'xgspon'))
-- Existing values are never returned. Blank username/password independently
-- retain the previous value, even when the other field is being changed.
do local t=rows();t[3].proto='pppoe';t[3].username='old-user';t[3].password='old-pass'
 local status=B.status(t,function()return false end,'xgspon');assert(status.has_username and status.has_password and status.has_credentials and not status.username and not status.password);assert(status.ipv6_configured==false)
 local p=plan(t,request({username='replacement-user',password='',ipv6='keep',vid=''}));eq(p.sets.wan.username,'replacement-user');assert(not p.sets.wan.password);assert(not p.summary.username and not p.summary.password and p.summary.username_changed and not p.summary.password_changed)
 local q=plan(t,request({username='',password='replacement-pass',ipv6='keep',vid=''}));eq(q.sets.wan.password,'replacement-pass');assert(not q.sets.wan.username and q.summary.password_changed and not q.summary.username_changed)
 local z=plan(t,request({username='',password='',account='keep',ipv6='keep',vid=''}));assert(not z.change and not z.summary.username_changed and not z.summary.password_changed)
 t[3].password=nil;status=B.status(t,function()return false end,'xgspon');assert(status.has_username and not status.has_password and not status.has_credentials)
 fail('credentials',function()plan(t,request({username='',password='',ipv6='keep',vid=''}))end)
 q=plan(t,request({username='',password='replacement-pass',ipv6='off',vid=''}));eq(q.sets.wan.password,'replacement-pass');assert(not q.sets.wan.username)
 t[3].password='old-pass';t[3].ipv6='0';status=B.status(t,function()return false end,'xgspon');assert(status.ipv6_configured==true and status.ipv6=='off')
 t[3].ipv6='1';status=B.status(t,function()return false end,'xgspon');assert(status.ipv6_configured and status.ipv6=='custom')
end

-- Fresh absent delegate uses netifd default true, without rewriting an
-- existing explicit disabled setting during unrelated changes.
do local t=rows()
 eq(B.status(t,function()return true end,'xgspon').delegate,'on')
 local a=request({proto='dhcp',account='keep',username='',password='',ipv6='on',delegate='keep',vid=''})
 local p=plan(t,a);eq(p.summary.delegate_effective,'on');eq(p.adds[1].name,'wan6');assert(p.adds[1].values.delegate==nil)
 t[5]={['.type']='interface',['.name']='wan6',proto='dhcpv6',device='@wan',delegate='0'}
 eq(B.status(t,function()return true end,'xgspon').delegate,'off')
 a.vid='81';a.ipv6='keep';p=plan(t,a);eq(p.summary.delegate_effective,'off');assert(not p.sets.wan6 or not p.sets.wan6.delegate)
end
-- Independent native delegation state: existing WAN6, inherited dynamic PPP,
-- and newly created WAN6. Preserve professional sourcefilter/reqprefix values.
do local t=rows()
 t[5]={['.type']='interface',['.name']='wan6',proto='dhcpv6',device='@wan',delegate='1',reqprefix='56',sourcefilter='0'}
 local a=request({proto='dhcp',vid='',ipv6='keep',account='keep',username='',password='',delegate='off'})
 local p=plan(t,a);eq(p.sets.wan6.delegate,'0');assert(not p.sets.wan and not p.sets.wan6.reqprefix and not p.sets.wan6.sourcefilter);eq(p.summary.delegate_effective,'off')
 local status=B.status(t,function()return true end,'xgspon');eq(status.lines[1],'pon0');eq(#status.lines,1);eq(status.delegate,'on')
 t[5].delegate='0';a.delegate='keep';assert(not plan(t,a).change)
 t[5].delegate='invalid';eq(B.status(t,function()return true end,'xgspon').delegate,'custom');a.delegate='on';fail('delegate',function()plan(t,a)end)
 t[5]=nil;t[3].delegate='0';a.ipv6='on';a.delegate='keep';p=plan(t,a);eq(p.adds[1].values.delegate,'0')
 t[3].proto='pppoe';t[3].ipv6='auto';t[3].username='old';t[3].password='old';a.proto='pppoe';a.ipv6='keep';a.delegate='on';p=plan(t,a);eq(p.sets.wan.delegate,'1')
end

-- Native WAN status, actual pinned ppp.sh codes; LASTERROR survives retry.
do local rows_=rows();local w=rows_[3];w.proto='pppoe';w.device='pon0.81';w.username='SECRET';w.password='SECRET'
 local function sample(opt)
  local s={proto='pppoe',device='pon0.81',up=false,pending=false,available=true,autostart=true}
  for k,v in pairs(opt or {}) do s[k]=v end
  return B.dial_status(rows_,s)
 end
 local old={{subsystem='pppoe',code='AUTH_TOPEER_FAILED',data={'SECRET'}}}
 local r=sample({errors=old});eq(r.state,'failed');eq(r.exit_code,19);eq(r.code,'AUTH_TOPEER_FAILED');assert(not r.errors and not r.data and not r.username and not r.password)
 r=sample({errors=old,up=true});eq(r.state,'up');assert(not r.code)
 r=sample({errors=old,pending=true});eq(r.state,'pending');assert(not r.code)
 r=sample({errors=old,proto='dhcp'});eq(r.state,'unknown');assert(not r.code)
 r=sample({errors=old,device='pon0.82'});eq(r.state,'unknown');assert(not r.code)
 r=sample({errors=old,autostart=false});eq(r.state,'failed');eq(r.exit_code,19) -- authfail can block restart
 r=sample({errors={{subsystem='pppoe',code='USER_REQUEST'}}});eq(r.state,'stopped');assert(not r.code)
 r=sample({errors={{subsystem='pppoe',code='PEER_AUTH_FAILED'}}});eq(r.state,'failed');eq(r.exit_code,11)
 r=sample({errors={{subsystem='pppoe',code='NEGOTIATION_FAILED'}}});eq(r.exit_code,10)
 r=sample({errors={{subsystem='pppoe',code='SECRET',data={'SECRET'}}}});eq(r.state,'failed');assert(not r.code and not r.data)
 r=sample({errors={{subsystem='interface',code='NO_DEVICE'}},available=false});eq(r.state,'failed');eq(r.code,'NO_DEVICE');assert(not r.exit_code)
 eq(sample({autostart=false}).state,'stopped');eq(sample({available=false}).state,'unavailable');eq(sample().state,'down')
 eq(B.dial_status(rows_,nil).state,'unknown');eq(B.dial_status(rows_,{}).state,'unknown')
 w.disabled='1';eq(sample({errors=old}).state,'stopped');w.disabled=nil
 rows_[5]={['.name']='pw_pon_bridge_meta',['.type']='ponwrt_bridge',kind='internet'};rows_[6]={['.name']='pw_pon_bridge',['.type']='interface',device='br-pw-pon',proto='none'};rows_[7]={['.name']='pw_pon_bridge_dev',['.type']='device',name='br-pw-pon',type='bridge'}
 w.disabled='1';eq(sample({errors=old}).state,'bridge');rows_[5].kind='isolated';w.disabled=nil;eq(sample({up=true}).state,'up')
 w.proto='dhcp';eq(sample({proto='dhcp',up=true}).state,'up');eq(sample({proto='dhcp',pending=true}).state,'pending')
 r=sample({proto='dhcp',errors=old});eq(r.state,'down');assert(not r.code)
 w.proto='static';eq(sample().state,'custom')
end
print('PASS native WAN status, pinned PPP exit codes, credential discard, stale retries/protocol/VLAN, explicit stop, bridge and DHCP')

-- Exact native-style private sessions in a disposable fixture. No host or
-- router writes; all raw credentials exist only in local test fixture memory.
local committed=rows();local staged,backup,deadline,now=nil,nil,nil,3
local dirty=false;local fstate,metadata={},{};local indata,outdata,last
local dir='/var/run/ponwrt-wanvlan';local af=dir..'/active';local pf=dir..'/basic-preview';local sid=string.rep('f',32);local gen=0
local osio,osarg,osprint=io,arg,print
local writes,applyCount=0,0;local rejected;local nativeWAN,gone
local function advance(n)now=now+n;if deadline and now>=deadline then committed=backup;backup=nil;deadline=nil;staged=nil end end
package.preload['luci.jsonc']=function()return {parse=function(x) return x=='IN' and indata or fstate[x] end,stringify=function(v)if v.sid or v.digest then last=clone(v);return 'STATE' else outdata=clone(v);return 'OUT' end end}end
package.preload['nixio.fs']=function()return {stat=function(p,kind)if p=='/sys/class/net/pon0'then return 'dir' end end,lstat=function(p)return metadata[p] end,mkdir=function(p,m)metadata[p]={uid=0,type='dir',modedec=700};return true end,readfile=function(p)if p=='/proc/uptime'then return now..'.0 0.0' elseif p=='/proc/sys/kernel/random/uuid'then gen=gen+1;return string.format('%032x',gen) elseif fstate[p] then return p end end,unlink=function(p)fstate[p]=nil;metadata[p]=nil;return true end}end
package.preload['luci.ponwrt_wan_digest']=function()return {sha256=function(x)local n=0;for i=1,#x do n=(n*131+x:byte(i))%2147483647 end;return string.format('%064x',n)end}end
package.preload.uci=function()return {cursor=function()return {changes=function()return dirty and {network={}} or {} end,foreach=function(self,c,t,cb)if c=='pon' then cb({device='pon0',mode='xgspon'}) else for _,v in ipairs(committed)do cb(v)end end return true end}end}end
package.preload.ubus=function()return {connect=function()return {call=function(self,o,m,a)
 if m==rejected then return nil,5 end
 if o=='network.interface.lan' then return {up=true,l3_device='br-lan'} end
 if o=='network.interface.wan' then assert(m=='status');if gone then return nil,4 end;return nativeWAN end
 if m=='create' then staged=clone(committed);return {ubus_rpc_session=sid} end
 eq(a.ubus_rpc_session,sid)
 if m=='grant'then eq(a.scope,'uci');eq(#a.objects,2)
 elseif m=='changes'then return {changes={}}
 elseif m=='add'then writes=writes+1;eq(a.config,'network');local v=clone(a.values);v['.type']=a.type;v['.name']=a.name;staged[#staged+1]=v;return {section=a.name}
 elseif m=='set'then writes=writes+1;eq(a.config,'network');assert(a.section=='wan' or a.section=='wan6');for _,v in ipairs(staged)do if v['.name']==a.section then for k,x in pairs(a.values)do v[k]=x end end end
 elseif m=='apply'then applyCount=applyCount+1;eq(a.timeout,90);assert(a.rollback);backup=committed;committed=staged;deadline=now+90
 elseif m=='confirm'then assert(backup);backup=nil;deadline=nil
 elseif m=='rollback'then assert(backup);committed=backup;backup=nil;deadline=nil
 elseif m~='destroy'then error('unexpected '..m)end
 end}end}end
local function rpc(m,a)
 indata=a or {};outdata=nil;io={read=function()return 'IN'end,open=function(p,mode)assert(p==af or p==pf);eq(mode,'w');return {write=function()fstate[p]=last;metadata[p]={uid=0,type='reg',modedec=600,nlink=1,size=100};return true end,close=function()return true end}end};arg={[1]=m};print=function()end
 local ok,e=pcall(dofile,root..'/usr/libexec/ponwrt-wanvlan.lua');io=osio;arg=osarg;print=osprint;assert(ok,e);assert(outdata);return outdata
end
local function preview(a)local r=rpc('basic_preview',a);assert(r.ok and r.expect and r.plan and not r.plan.username and not r.plan.password);assert(fstate[pf].digest and not fstate[pf].username and not fstate[pf].password);return r.expect end
nativeWAN={proto='dhcp',device='pon0',up=true,pending=false,available=true,autostart=true};eq(rpc('dial_status').state,'up');gone=true;eq(rpc('dial_status').state,'unknown');gone=false;eq(writes,0);assert(not rpc('dial_status',{bad='x'}).ok)
eq(rpc('basic_status').device,'pon0');eq(writes,0);assert(not rpc('basic_apply',request()).ok);eq(writes,0)
local token=preview(request());eq(writes,0);eq(applyCount,0);assert(rpc('basic_apply',request({expect=token,password='changed'})).error=='stale');eq(writes,0)
local a=request();a.expect=preview(a);committed[3].metric='99';eq(rpc('basic_apply',a).error,'stale');committed[3].metric='10';eq(writes,0)
a=request();a.expect=preview(a);advance(121);eq(rpc('basic_apply',a).error,'stale');eq(writes,0)
a=request();a.expect=preview(a);rejected='set';assert(not rpc('basic_apply',a).ok);rejected=nil;eq(applyCount,0);eq(committed[3].proto,'dhcp');assert(not fstate[af])
a=request();a.expect=preview(a);local r=rpc('basic_apply',a);assert(r.ok and r.token and r.seconds==90 and not r.sid);eq(committed[3].proto,'pppoe');eq(committed[3].device,'pon0.81');eq(committed[3].password,'fixture-password');eq(committed[2].ipaddr,'192.0.2.1');eq(committed[4].device,'zt0');eq(#committed,6);assert(not fstate[pf]);assert(rpc('basic_status').pending);assert(not rpc('basic_preview',a).ok);assert(not rpc('confirm',{token='bad'}).ok);assert(rpc('rollback',{token=r.token}).ok);eq(#committed,4);eq(committed[3].proto,'dhcp')
a=request();a.expect=preview(a);r=rpc('basic_apply',a);assert(r.ok);advance(91);eq(committed[3].device,'pon0');eq(#committed,4);eq(rpc('basic_status').device,'pon0')
a=request();a.expect=preview(a);r=rpc('basic_apply',a);assert(r.ok);assert(rpc('confirm',{token=r.token}).ok);advance(100);eq(committed[3].device,'pon0.81');eq(committed[3].proto,'pppoe');eq(rpc('basic_status').has_credentials,true)

local change=request({username='',password='fixture-new-pass',ipv6='keep'})
change.expect=preview(change);r=rpc('basic_apply',change);assert(r.ok);eq(committed[3].username,'fixture-user');eq(committed[3].password,'fixture-new-pass');assert(rpc('rollback',{token=r.token}).ok);eq(committed[3].password,'fixture-password')
change=request({username='fixture-new-user',password='',ipv6='keep'})
change.expect=preview(change);r=rpc('basic_apply',change);assert(r.ok);eq(committed[3].username,'fixture-new-user');eq(committed[3].password,'fixture-password');assert(rpc('confirm',{token=r.token}).ok);eq(committed[3].username,'fixture-new-user')
print('PASS exact Basic WAN planner, secret-free opaque preview, stale/expiry/replay isolation, explicit PPPoE/DHCP/IPv6/VLAN apply, isolated LAN and rollback/confirm')
