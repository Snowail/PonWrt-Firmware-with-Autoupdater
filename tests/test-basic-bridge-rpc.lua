-- Real rpcd Lua entrypoint; mocked device/ubus/files only, no real writes.
local root=(arg[0]:match('^(.*)/tests/') or '.')..'/overlay'
package.path=root..'/usr/lib/lua/?.lua;'..package.path
local function clone(x) if type(x)~='table' then return x end local y={} for k,v in pairs(x) do y[k]=clone(v) end return y end
local function row(n,t,v)v=clone(v);v['.name']=n;v['.type']=t;return v end
local function find(rows,n)for i,r in ipairs(rows)do if r['.name']==n then return r,i end end end
local function eq(a,b)assert(a==b,tostring(a)..' ~= '..tostring(b))end
local original={row('lan','interface',{device='br-lan',proto='static',ipaddr='192.0.2.1'}),row('br','device',{name='br-lan',type='bridge',ports={'lan1','lan2','lan3'}}),row('wan','interface',{device='pon0.81',proto='pppoe',username='fixture-private',password='fixture-secret'}),row('wan6','interface',{device='@wan',proto='dhcpv6'}),row('vlan81','device',{name='pon0.81',type='8021q',ifname='pon0',vid='81'})}
local committed=clone(original);local fw={row('defs','defaults',{input='REJECT',output='ACCEPT',forward='REJECT'}),row('wan','zone',{network={'wan','wan6'}})}
local carriers={lan1=true,lan2=true,lan3=false};local board={network={lan={ports={'lan1','lan2','lan3'}}}}
local now,gen,writes,applyCount=3,0,0,0;local staged,backup,deadline,dirty,rejected
local state,metadata={},{};local indata,outdata,last;local dir='/var/run/ponwrt-wanvlan';local af=dir..'/active';local pf=dir..'/basic-preview';local sid=string.rep('f',32)
local osio,osarg,osprint=io,arg,print
local function member(n)for _,p in ipairs(find(committed,'br').ports)do if p==n then return true end end return false end
local function advance(n)now=now+n;if deadline and now>=deadline then committed=backup;backup=nil;deadline=nil;staged=nil end end
package.preload['luci.jsonc']=function()return {parse=function(x)if x=='IN'then return indata elseif x=='BOARD'then return board else return state[x]end end,stringify=function(v)if v.sid or v.digest then last=clone(v);return 'STATE'else outdata=clone(v);return'OUT'end end}end
package.preload['nixio.fs']=function()return {
 stat=function(p,k)
  local n=p:match('^/sys/class/net/br%-lan/brif/(lan%d)$');if n then return member(n) and 'dir' or nil end
  n=p:match('^/sys/class/net/(.+)$');if n=='pon0'or n=='pon0.81'or carriers[n]~=nil or n=='br-pw-pon'and find(committed,'pw_pon_bridge_dev')then return'dir'end
 end,
 readlink=function(p)if p:match('^/sys/class/net/lan%d$')then return '../../devices/platform/ethernet/net/'..p:match('lan%d$')end end,
 dir=function(p)eq(p,'/sys/class/net');local a={'pon0','pon0.81','lan1','lan2','lan3'};local i=0;return function()i=i+1;return a[i]end end,
 lstat=function(p)return metadata[p]end,
 mkdir=function(p,m)metadata[p]={uid=0,type='dir',modedec=700};return true end,
 readfile=function(p)if p=='/proc/uptime'then return now..'.0 0.0'elseif p=='/proc/sys/kernel/random/uuid'then gen=gen+1;return string.format('%032x',gen)elseif p=='/etc/board.json'then return'BOARD'elseif p:match('/lan%d/type$')then return'1\n'elseif p:match('/lan%d/carrier$')then return carriers[p:match('(lan%d)/carrier$')] and'1\n'or'0\n'elseif state[p]then return p end end,
 unlink=function(p)state[p]=nil;metadata[p]=nil;return true end
}end
package.preload['luci.ponwrt_wan_digest']=function()return {sha256=function(x)local n=0;for i=1,#x do n=(n*131+x:byte(i))%2147483647 end;return string.format('%064x',n)end}end
package.preload.uci=function()return {cursor=function()return {changes=function(_,c)return dirty==c and {bad={}} or {}end,foreach=function(self,c,t,cb)if c=='pon'then cb({device='pon0',mode='xgspon'})else for _,v in ipairs(c=='firewall'and fw or committed)do cb(v)end end;return true end}end}end
package.preload.ubus=function()return {connect=function()return{call=function(self,o,m,a)
 if m==rejected then return nil,5 end
 if o=='network.interface.lan'then return {up=true,l3_device='br-lan'}end
 if m=='create'then staged=clone(committed);return{ubus_rpc_session=sid}end
 eq(a.ubus_rpc_session,sid)
 if m=='grant'then eq(a.scope,'uci');eq(#a.objects,2)
 elseif m=='changes'then return {changes={}}
 elseif m=='add'then writes=writes+1;eq(a.config,'network');staged[#staged+1]=row(a.name,a.type,a.values);return {section=a.name}
 elseif m=='set'then writes=writes+1;eq(a.config,'network');for k,v in pairs(a.values)do assert(find(staged,a.section))[k]=v end
 elseif m=='delete'then writes=writes+1;eq(a.config,'network');local r,i=find(staged,a.section);assert(r);if a.options then for _,k in ipairs(a.options)do r[k]=nil end else table.remove(staged,i)end
 elseif m=='apply'then applyCount=applyCount+1;eq(a.timeout,90);assert(a.rollback);backup=committed;committed=staged;deadline=now+90
 elseif m=='confirm'then assert(backup);backup=nil;deadline=nil
 elseif m=='rollback'then assert(backup);committed=backup;backup=nil;deadline=nil
 elseif m~='destroy'then error('unexpected '..m)end
 end}end}end
local function rpc(m,a)
 indata=a or{};outdata=nil;io={read=function()return'IN'end,open=function(p,mode)assert(p==af or p==pf);eq(mode,'w');return{write=function()state[p]=last;metadata[p]={uid=0,type='reg',modedec=600,nlink=1,size=100};return true end,close=function()return true end}end};arg={[1]=m};print=function()end
 local ok,e=pcall(dofile,root..'/usr/libexec/ponwrt-wanvlan.lua');io=osio;arg=osarg;print=osprint;assert(ok,e);assert(outdata);return outdata
end
local function req(kind,port,vid)return {kind=kind,port=port,vid=vid}end
local function preview(a)local r=rpc('bridge_preview',a);assert(r.ok,r.error);assert(r.expect and r.plan and not r.plan.username and not r.plan.password);assert(state[pf].digest and not state[pf].password);a.expect=r.expect;return a end
local status=rpc('bridge_status');eq(status.mode,'routed');eq(#status.ports,3);eq(writes,0)
assert(not rpc('bridge_apply',req('internet','lan2','81')).ok);eq(writes,0)
local a=preview(req('internet','lan2','81'));eq(writes,0);a.port='lan3';eq(rpc('bridge_apply',a).error,'stale')
a=preview(req('internet','lan2','81'));fw[1].forward='DROP';eq(rpc('bridge_apply',a).error,'stale');fw[1].forward='REJECT';eq(writes,0)
a=preview(req('internet','lan2','81'));carriers.lan1=false;eq(rpc('bridge_apply',a).error,'bridge_management');carriers.lan1=true
a=preview(req('internet','lan2','81'));advance(121);eq(rpc('bridge_apply',a).error,'stale')
a=preview(req('internet','lan2','81'));rejected='set';assert(not rpc('bridge_apply',a).ok);rejected=nil;eq(applyCount,0);assert(not find(committed,'wan').disabled)
a=preview(req('internet','lan2','81'));local r=rpc('bridge_apply',a);assert(r.ok,r.error);eq(find(committed,'wan').disabled,'1');eq(find(committed,'wan6').disabled,'1');eq(find(committed,'wan').password,'fixture-secret');assert(not member('lan2') and member('lan1'));eq(find(committed,'lan').ipaddr,'192.0.2.1');assert(rpc('bridge_status').pending);assert(not rpc('bridge_preview',req('restore','','')).ok);assert(not rpc('confirm',{token='bad'}).ok)
assert(rpc('rollback',{token=r.token}).ok);assert(member('lan2') and not find(committed,'wan').disabled)
a=preview(req('internet','lan2','81'));r=rpc('bridge_apply',a);assert(r.ok);advance(91);eq(rpc('bridge_status').mode,'routed');assert(member('lan2'))
a=preview(req('internet','lan2','81'));r=rpc('bridge_apply',a);assert(r.ok);assert(rpc('confirm',{token=r.token}).ok);eq(rpc('bridge_status').mode,'bridge')
a=preview(req('restore','',''));r=rpc('bridge_apply',a);assert(r.ok,r.error);assert(member('lan2') and not find(committed,'wan').disabled and not find(committed,'wan6').disabled);assert(not find(committed,'pw_pon_bridge_meta'));eq(find(committed,'wan').password,'fixture-secret');assert(rpc('confirm',{token=r.token}).ok)
a=preview(req('isolated','lan2','91'));r=rpc('bridge_apply',a);assert(r.ok,r.error);assert(not find(committed,'wan').disabled and find(committed,'pw_bridge_vlan_91'));assert(rpc('confirm',{token=r.token}).ok)
a=preview(req('restore','',''));r=rpc('bridge_apply',a);assert(r.ok,r.error);assert(not find(committed,'pw_bridge_vlan_91'));assert(rpc('confirm',{token=r.token}).ok);eq(#committed,#original)
print('PASS actual bridge rpcd entry, private preview, stale topology/firewall/port/expiry, no writes before apply, rollback/confirm/expiry/restore, isolated tagged VLAN and credentials')
