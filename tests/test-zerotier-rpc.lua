-- Exercise the actual RPC adapter under the pinned ARM64 Lua and real JSONC.
-- Filesystem, committed UCI, ubus and native runtime replies are isolated
-- synthetic fixtures. No host/router network, files or services are changed.
local overlay,root=arg[1],arg[2]
package.path=overlay..'/usr/lib/lua/?.lua;'..root..'/usr/lib/lua/?.lua;'..root..'/usr/lib/lua/?/init.lua;'..package.path
package.cpath=root..'/usr/lib/lua/?.so;'..package.cpath
local J=require'luci.jsonc'
local P=require'luci.ponwrt_ztplan'
local id='0123456789abcdef';local name='studiozt';local dev='ztabc12345';local owner='z_'..id
local function cp(x)if type(x)~='table'then return x end local v={}for k,t in pairs(x)do v[k]=cp(t)end;return v end
local function sec(t,n,v)local r=v or {};r['.name']=n;r['.type']=t;return r end
local committed={zerotier={sec('zerotier','global',{enabled='1'}),sec('network','n',{id=id,enabled='1',allow_default='0',allow_global='0',allow_dns='0',fw_allow_input='0',fw_allow_forward='0',fw_allow_masq='0'})},ponwrt_zt={sec('globals','global',{schema='1'})},network={sec('interface','lan',{proto='static',device='br-lan'}),sec('interface','wan',{proto='dhcp',device='pon0.81'})},dhcp={sec('dnsmasq','cfg0001',{localservice='1',interface={'lan'}}),sec('dhcp','lan',{interface='lan'})},firewall={sec('zone','lan',{network={'lan'} }),sec('zone','wan',{network={'wan'}})}}
local files,dirs,events={}, {},{};local uptime,serial,version=100,0,1;local authorized=false;local ready,dnsready=false,false;local runtime_unavailable=false;local use_stock=false;local staged,rollback_base,private,delta,granted
local function get(db,c,n)for _,r in ipairs(db[c])do if r['.name']==n then return r end end end
local function record(s,...) events[#events+1]={s,...} end
local function generated()
 local v={'interface=br-lan'};if use_stock then v[#v+1]='conf-file=/etc/dnsmasq.conf';v[#v+1]='conf-dir=/tmp/dnsmasq.cfg0001.d' end;local cfg=get(committed,'dhcp','cfg0001');if dnsready then for _,k in ipairs(cfg.interface or {})do if k==name then v[#v+1]='interface='..dev end end end;return table.concat(v,'\n')..'\n'
end
local fakefs={}
function fakefs.lstat(p)
 if dirs[p]then return {uid=0,type='dir',modedec=700}end
 if files[p]then return {uid=0,type='reg',modedec=600,nlink=1,size=#files[p]}end
 if p:match('^/etc/config/') and committed[p:match('([^/]+)$')]then return {uid=0,type='reg',modedec=600,nlink=1,size=100}end
 if p=='/var/etc/dnsmasq.conf.cfg0001'then return {uid=0,type='reg',modedec=600,nlink=1,size=#generated()}end
end
function fakefs.stat(p,key)if p=='/sys/class/net/'..dev and authorized then return key=='type' and 'dir' or {type='dir'}end end
function fakefs.dir(p)local arr;if p=='/tmp/dnsmasq.cfg0001.d' then arr={'fixture.conf'}else assert(p=='/sys/class/net');arr=authorized and {'lo','br-lan','pon0.81',dev} or {'lo','br-lan','pon0.81'}end;local n=0;return function()n=n+1;return arr[n]end end
function fakefs.readfile(p)
 if p=='/proc/uptime'then return tostring(uptime)..'.00 0.00' end
 if p=='/proc/sys/kernel/random/uuid'then serial=serial+1;return string.format('%032x',serial) end
 if p=='/var/etc/dnsmasq.conf.cfg0001'then return generated()end
 return files[p]
end
function fakefs.mkdir(p,mode)assert(p=='/var/run/ponwrt-zerotier' and mode=='700');dirs[p]=true;return true end
function fakefs.unlink(p)assert(files[p]);files[p]=nil;return true end
package.loaded['nixio.fs']=fakefs
package.loaded.uci={cursor=function()return {changes=function()return {}end,foreach=function(self,c,t,fn)for _,r in ipairs(committed[c] or {})do fn(cp(r))end;return true end}end}
local ub={}
function ub:call(obj,method,args)
 args=args or {};record(obj..'.'..method,cp(args))
 if obj=='service' and method=='list'then assert(args.name=='dnsmasq');if runtime_unavailable then return nil,'fixture unavailable' end;return {dnsmasq={instances={cfg0001={running=true}}}}end
 if obj=='network.interface.'..name and method=='status'then local r=get(committed,'network',name);return r and {up=ready,proto=r.proto or 'none',device=r.device,l3_device=r.device} or {} end
 if obj=='session' and method=='create'then private=string.rep('a',32);delta={};granted={};staged=cp(committed);return {ubus_rpc_session=private}end
 if obj=='session' and method=='grant'then assert(args.ubus_rpc_session==private and args.scope=='uci');for _,pair in ipairs(args.objects)do assert(pair[1]~='firewall');granted[pair[1]]=true end;return {}end
 if obj=='session' and method=='destroy'then assert(args.ubus_rpc_session==private);return {}end
 assert(obj=='uci' and args.ubus_rpc_session==private,obj..'.'..method)
 if method=='changes'then return {changes=delta}end
 if method=='add' or method=='set' or method=='delete'then
  assert(granted[args.config] and args.config~='firewall');local r=get(staged,args.config,args.section or args.name);delta[args.config]={'changed'}
  if method=='add'then assert(not r);staged[args.config][#staged[args.config]+1]=sec(args.type,args.name,cp(args.values));return {section=args.name}
  elseif method=='set'then assert(r);for k,v in pairs(args.values)do r[k]=cp(v)end;return {}
  else assert(r);if args.options then for _,k in ipairs(args.options)do r[k]=nil end else for i,x in ipairs(staged[args.config])do if x==r then table.remove(staged[args.config],i)break end end end;return {}end
 end
 if method=='apply'then assert(args.timeout==90 and args.rollback==true);rollback_base=cp(committed);committed=cp(staged);version=version+1;return {}end
 if method=='confirm'then rollback_base=nil;return {}end
 if method=='rollback'then committed=assert(rollback_base);rollback_base=nil;version=version+1;return {}end
 error('unexpected method '..method)
end
package.loaded.ubus={connect=function()return ub end}
local orig_open,orig_popen,orig_read,orig_print=io.open,io.popen,io.read,print
io.open=function(p,mode)assert(p:match('^/var/run/ponwrt%-zerotier/') and mode=='w');return {write=function(self,s)files[p]=s;return self end,close=function()return true end}end
io.popen=function(cmd,mode)
 local out
 if cmd:find('zerotier-cli -j listnetworks',1,true)then out=J.stringify({{nwid=id,status=authorized and 'OK' or 'ACCESS_DENIED',portDeviceName=authorized and dev or ''}})
 elseif cmd:find('route show table all default dev '..dev,1,true)then out='[]'
 elseif cmd:find('address show dev '..dev,1,true)then out=J.stringify({{ifname=dev,addr_info={{family='inet',['local']='192.0.2.9',prefixlen=24,scope='global'},{family='inet6',['local']='2001:db8::9',prefixlen=64,scope='global'},{family='inet6',['local']='fe80::99',prefixlen=64,scope='link'}}}})
 elseif cmd:find('/bin/busybox sha256sum',1,true)then out='version:'..version
 else error('unexpected command '..cmd)end
 return {read=function()return out..'\nPONWRT_RC:0\n'end,close=function()return true end}
end
local function call(m,a)
 local captured;arg[1]=m;io.read=function()return J.stringify(a or {ubus_rpc_session=string.rep('b',32)})end;print=function(x)captured=J.parse(x)end
 assert(loadfile(overlay..'/usr/libexec/ponwrt-zerotier.lua'))();print=orig_print;io.read=orig_read;assert(captured);return captured
end
local function ok(r)assert(r.ok,r.error);return r end
local function txn(r)local payload=J.stringify(r);local p=ok(call('preview',{request=payload,ubus_rpc_session=string.rep('b',32)}));assert(p.change and p.expect);return ok(call('apply',{request=payload,expect=p.expect,ubus_rpc_session=string.rep('b',32)})) end
-- An unauthorized network stores explicit intent, no guessed kernel interface.
local t=txn({action='configure',id=id,interface=name,dns=true});assert(not get(committed,'network',name) and get(committed,'ponwrt_zt',owner).interface==name);assert(granted.ponwrt_zt and not granted.network and not granted.zerotier);assert(ok(call('status')).pending and ok(call('status')).ready);ok(call('confirm',{token=t.token}));assert(not ok(call('status')).networks[1].auto_ready)
local bad=call('preview',{request=J.stringify({action='bind',id=id})});assert(not bad.ok and bad.error=='not_authorized')
-- Actual joined device / alias, exact explicit list, actual netifd and generated
-- listener must be verified before keep; no WAN/firewall or ZT daemon restart.
authorized=true;assert(ok(call('status')).networks[1].auto_ready);t=txn({action='bind',id=id});assert(granted.network and granted.dhcp and granted.ponwrt_zt and not granted.zerotier and not granted.firewall)
assert(get(committed,'network',name).proto=='none' and get(committed,'network',name).device==dev);assert(table.concat(get(committed,'dhcp','cfg0001').interface,',')=='lan,'..name)
runtime_unavailable=true;local s=ok(call('status'));assert(s.pending and not s.ready);runtime_unavailable=false;s=ok(call('status'));assert(s.pending and not s.ready and s.reason=='await_interface');bad=call('confirm',{token=t.token});assert(not bad.ok and bad.error=='await_interface')
ready=true;s=ok(call('status'));assert(not s.ready and s.reason=='await_dns');dnsready=true;s=ok(call('status'));assert(s.ready);ok(call('confirm',{token=t.token}));s=ok(call('status'));assert(s.networks[1].bound and s.networks[1].ipv4[1]=='192.0.2.9/24' and #s.networks[1].ipv6==1 and s.networks[1].ipv6[1]=='2001:db8::9/64' and s.networks[1].dns_runtime=='included')
-- Native rollback restores only prior transaction snapshot; no direct commit.
t=txn({action='leave',id=id});assert(not get(committed,'network',name) and table.concat(get(committed,'dhcp','cfg0001').interface,',')=='lan');ok(call('rollback',{token=t.token}));assert(get(committed,'network',name) and table.concat(get(committed,'dhcp','cfg0001').interface,',')=='lan,'..name)
local payload=J.stringify({action='delete',id=id});local p=ok(call('preview',{request=payload}));version=version+1;bad=call('apply',{request=payload,expect=p.expect});assert(not bad.ok and bad.error=='stale')
-- Old manually configured interface (proto omitted), advanced flag, and
-- pre-existing DNS whitelist. Preview/apply must write only our own journal.
for i,r in ipairs(committed.ponwrt_zt)do if r['.name']==owner then table.remove(committed.ponwrt_zt,i);break end end
local existing=get(committed,'network',name);existing.ponwrt_zt_owner=nil;existing.proto=nil;existing.metric='12'
get(committed,'zerotier','n').fw_allow_input='1'
committed.firewall[#committed.firewall+1]=sec('zone','mesh',{network={name}})
version=version+1
s=ok(call('status'));assert(s.networks[1].native and s.networks[1].can_configure and s.networks[1].bound and s.networks[1].interface==name and not s.networks[1].safe)
t=txn({action='configure',id=id,interface=name});assert(granted.ponwrt_zt and not granted.dhcp and not granted.network and not granted.zerotier);assert(ok(call('status')).ready);ok(call('rollback',{token=t.token}))
assert(get(committed,'network',name).metric=='12' and not get(committed,'ponwrt_zt',owner) and table.concat(get(committed,'dhcp','cfg0001').interface,',')=='lan,'..name)
t=txn({action='configure',id=id,interface=name});ok(call('confirm',{token=t.token}));assert(get(committed,'ponwrt_zt',owner).adopted=='1' and not get(committed,'ponwrt_zt',owner).dns_owner)
-- The stock generated config always references standard conf-file and conf-dir.
-- Bounded inspection must check rather than just trust the visible include.
use_stock=true;files['/etc/dnsmasq.conf']='# comments only'
dirs['/tmp/dnsmasq.cfg0001.d']=true
files['/tmp/dnsmasq.cfg0001.d/fixture.conf']='server=127.0.0.1#6053'
s=ok(call('status'));assert(s.networks[1].dns_runtime=='included')
files['/tmp/dnsmasq.cfg0001.d/fixture.conf']='except-interface='..dev
s=ok(call('status'));assert(s.networks[1].dns_runtime=='excluded')
bad=call('preview',{request=J.stringify({action='configure',id=id,interface=name})});assert(not bad.ok and bad.error=='dns_excluded')
files['/tmp/dnsmasq.cfg0001.d/fixture.conf']='server=127.0.0.1#6053'
local p=ok(call('preview',{request=J.stringify({action='configure',id=id,interface=name})}));assert(not p.change)
bad=call('status',{ubus_rpc_session='bad'});assert(not bad.ok and bad.error=='invalid')
bad=call('status',{unexpected=true});assert(not bad.ok and bad.error=='invalid')
for _,e in ipairs(events)do assert(e[1]~='uci.commit');if e[1]=='uci.set' or e[1]=='uci.add' or e[1]=='uci.delete'then assert(e[2].config~='firewall')end end
io.open,io.popen,io.read,print=orig_open,orig_popen,orig_read,orig_print
print('PASS actual ARM64 RPC adapter: saved intent / authorization deferred, private UCI grant and rollback apply, actual netifd & dnsmasq confirmation gates, kernel IPv4/IPv6 link-local filtering, token/stale guard, no firewall or direct commit (synthetic transport)')
