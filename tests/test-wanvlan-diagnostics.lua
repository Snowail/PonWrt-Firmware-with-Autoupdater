-- SPDX-License-Identifier: MIT
-- Runs actual RPC entry files. Only platform boundaries are modeled; no root,
-- live network, service, disk or physical ONU is touched.
local root=(arg[0]:match('^(.*)/tests/') or '.')..'/overlay'
package.path=root..'/usr/lib/lua/?.lua;'..package.path
local P=require('luci.ponwrt_wanplan')
local function fails(code,fn) local ok,e=pcall(fn);assert(not ok and e==code,tostring(e)..' != '..code) end
local function eq(a,b) assert(a==b,tostring(a)..' ~= '..tostring(b)) end
local function rows()
 return {
 {['.type']='device',['.name']='devlan',name='br-lan',type='bridge',ports={'lan1','lan2'}},
 {['.type']='interface',['.name']='lan',device='br-lan',proto='static',ipaddr='10.0.0.1'},
 {['.type']='interface',['.name']='wan',device='pon0',proto='pppoe',username='private-user',password='private-password'},
 {['.type']='interface',['.name']='wan6',device='pon0',proto='dhcpv6'}}
end
local function plan(s,v) return P.plan(s,v or '81',function() return false end) end
local p=plan(rows());eq(p.old,'pon0');eq(p.target,'pon0.81');assert(p.create and p.change and p.wan6)
for _,s in ipairs{'0','4095','0001','-1','0x51','81.1','81;','81 ','+81','1e2'} do fails('vlan',function() plan(rows(),s) end) end
do local s=rows();s[4].device='@wan';assert(not plan(s).wan6);s[3].device='pon0.81';assert(not plan(s).change);eq(plan(s,'').target,'pon0') end
do local s=rows();s[1].ports={'lan1','pon0.81'};fails('bridge',function() plan(s) end) end
do local s=rows();s[4].device='wan_tunnel';fails('wan6',function() plan(s) end) end
do local s=rows();s[3].device='br-wan';fails('wan',function() plan(s) end) end
do local s=rows();s[2].device='pon0';fails('lan',function() plan(s) end) end
do local s=rows();s[#s+1]={['.type']='interface',['.name']='iptv',device='pon0.81'};fails('used',function() plan(s) end) end
do local s=rows();s[#s+1]={['.type']='bridge-vlan',['.name']='v',ports={'pon0:t'}};fails('bridge',function() plan(s) end) end
do local s=rows();s[#s+1]={['.type']='device',['.name']='user',name='iptv81',type='8021q',ifname='pon0',vid='81'};fails('collision',function() plan(s) end) end
do local s=rows();local d={['.type']='device',['.name']='ok',name='pon0.81',type='8021q',ifname='pon0',vid='81'};s[#s+1]=d;assert(not plan(s).create);s[#s+1]=d;fails('collision',function() plan(s) end) end
do fails('collision',function() P.plan(rows(),'81',function() return true end) end) end

local clones=function(x)local function c(v)if type(v)~='table'then return v end local r={} for k,a in pairs(v) do r[k]=c(a) end return r end return c(x) end
local s=rows();local staged,backup,now,deadline,dirty=nil,nil,1,nil,false
local getfs,files={},{};local input,output,lastJSON
local commands,execs={},{}
local state='/var/run/ponwrt-wanvlan/active'
local session=string.rep('9',32)
local token=string.rep('1',32)
local osio,osarg,rawprint=io,arg,print
local function advance(n) now=now+n;if backup and now>=deadline then s=backup;backup=nil;staged=nil end end
package.preload['luci.jsonc']=function() return {parse=function(v) if v=='STATE' then return files[state] end return input end,
 stringify=function(v) if v.sid then lastJSON=v;return 'STATE' end output=v;return 'OUTPUT' end} end
package.preload['nixio.fs']=function() return {
 stat=function(n,f)if n=='/sys/class/net/pon0' then return 'dir' end end,
 lstat=function(p)return getfs[p] end,mkdir=function(p,m)assert(m=='700');getfs[p]={uid=0,type='dir',modedec=700};return true end,
 readfile=function(p) if p=='/proc/uptime'then return now..'.00 0.00' elseif p=='/proc/sys/kernel/random/uuid' then return token elseif p==state and files[p] then return 'STATE' end end,
 unlink=function(p)assert(p==state);getfs[p]=nil;files[p]=nil;return true end,access=function()return true end} end
package.preload.uci=function()return {cursor=function()return {changes=function()return dirty and {network={}} or {} end,
 foreach=function(self,config,_,cb)eq(config,'network');for _,v in ipairs(s) do cb(v) end return true end}end}end
local reject
package.preload.ubus=function()return {connect=function()return {call=function(self,obj,m,a)
 commands[#commands+1]={obj,m,clones(a)}
 if m==reject then return nil,5 end
 if obj=='network.interface.lan' then return {up=true,l3_device='br-lan'} end
 if m=='create' then staged=clones(s);return {ubus_rpc_session=session} end
 eq(a.ubus_rpc_session,session)
 if m=='grant' then eq(a.scope,'uci');eq(#a.objects,2)
 elseif m=='changes' then return {changes={}}
 elseif m=='add' then local r=clones(a.values);r['.name']=a.name;r['.type']=a.type;staged[#staged+1]=r;return {section=a.name}
 elseif m=='set' then for _,r in ipairs(staged) do if r['.name']==a.section then for k,x in pairs(a.values) do eq(k,'device');r[k]=x end end end
 elseif m=='apply' then eq(a.timeout,90);assert(a.rollback==true);backup=clones(s);s=staged;deadline=now+90
 elseif m=='confirm' then assert(backup);backup=nil
 elseif m=='rollback' then assert(backup);s=backup;backup=nil
 elseif m~='destroy' then error('unexpected ubus method '..m) end
 -- Real ubus-lua returns no values on successful calls without reply data.
 end}end}end
package.preload['luci.ip']=function()return {IPv4=function(x)return x=='127.0.0.1' end,IPv6=function(x)return x=='::1' end}end
package.preload['luci.sys']=function()return {process={exec=function(argv,out,err)
 execs[#execs+1]=argv;out('ok');err('\n');out(string.rep('x',20000));return {code=0}
 end}} end
local function call(f,m,a)
 input=a or {};output=nil
 io={read=function()return 'JSON' end,open=function(p,mode)eq(p,state);eq(mode,'w')
  return {write=function()files[p]=lastJSON;getfs[p]={uid=0,type='reg',modedec=600,nlink=1,size=96};return true end,close=function()return true end}
 end}
 print=function(v)eq(v,'OUTPUT') end;arg={[1]=m};local ok,e=pcall(dofile,root..'/usr/libexec/ponwrt-'..f..'.lua');io=osio;print=rawprint;arg=osarg;assert(ok,e);assert(output);return output
end
local function rpc(m,a)return call('wanvlan',m,a)end
local function trial(v)
 local r=rpc('preview',{vid=v});assert(r.ok and not r.plan.password and not r.plan.username);return rpc('apply',{vid=v,expect=r.expect})
end
eq(rpc('status',{ubus_rpc_session=string.rep('a',32)}).device,'pon0');eq(#commands,1);eq(rpc('preview',{vid='81',extra='unknown'}).error,'invalid');eq(rpc('status',{ubus_rpc_session='bad'}).error,'invalid')
local prev=rpc('preview',{vid='81'});eq(#commands,2);eq(s[3].device,'pon0');assert(not files[state])
dirty=true;eq(rpc('preview',{vid='81'}).error,'pending');dirty=false
s[3].proto='dhcp';eq(rpc('apply',{vid='81',expect=prev.expect}).error,'stale');eq(s[3].device,'pon0');s[3].proto='pppoe'
reject='set';assert(not trial('81').ok);eq(s[3].device,'pon0');assert(not files[state]);reject=nil
local r=trial('81');assert(r.ok and r.token==token);eq(s[3].device,'pon0.81');eq(s[4].device,'pon0.81');eq(s[3].password,'private-password');eq(s[2].ipaddr,'10.0.0.1');assert(not r.sid)
assert(rpc('status').pending);eq(rpc('confirm',{token=string.rep('2',32)}).error,'expired');assert(backup)
assert(rpc('rollback',{token=r.token}).ok);eq(s[3].device,'pon0');eq(#s,4)
r=trial('81');assert(r.ok);advance(91);eq(s[3].device,'pon0');eq(rpc('status').device,'pon0');assert(not files[state])
r=trial('81');assert(r.ok);assert(rpc('confirm',{token=r.token}).ok);advance(100);eq(s[3].device,'pon0.81');assert(not backup)
r=trial('');assert(r.ok);eq(s[3].device,'pon0');assert(rpc('confirm',{token=r.token}).ok)
local function diag(tool,h,extra)
 local a={tool=tool,target=h,family='4',rr='A',port='5201',rate='10M',direction='up',accept=true};for k,v in pairs(extra or {}) do a[k]=v end
 return call('diagnostics','run',a)
end
assert(call('diagnostics','tools',{ubus_rpc_session=string.rep('a',32)}).tools.iperf3);eq(call('diagnostics','tools',{extra='unknown'}).error,'invalid');eq(diag('ping','router.example',{ubus_rpc_session='bad'}).error,'invalid');eq(diag('ping','router.example',{extra='unknown'}).error,'invalid')
for _,tool in ipairs{'ping','traceroute','dig','iperf3'} do
 local z=diag(tool,'router.example',{ubus_rpc_session=string.rep('a',32)});assert(z.ok and z.truncated and #z.output==12288)
 local a=execs[#execs];eq(a[1],'/usr/bin/timeout');eq(a[4],'10')
end
assert(diag('ping','::1',{family='6'}).ok);assert(diag('iperf3','127.0.0.1',{direction='down'}).ok)
local count=#execs
for _,h in ipairs{'-s','@host','some;cmd','foo/bar','foo bar','a\nb','-P10','999.999.999.999','::::','8.8.8.8 -I eth0','host:5201','foo..bar','a$b','@127.0.0.1'} do assert(not diag('ping',h).ok,h)end
for _,e in ipairs{{accept=false},{rate='0'},{direction='-s'},{port='65536'},{port='5201 -s'}} do assert(not diag('iperf3','host.example',e).ok)end
assert(not diag('dig','host.example',{rr='AXFR'}).ok);eq(#execs,count)
print('PASS planner, two-phase native UCI RPC, credential isolation, timeout/rollback/confirm, ownership, diagnostic argv and output/traffic bounds')
