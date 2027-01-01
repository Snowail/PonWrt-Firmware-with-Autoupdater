-- Real ARM64 Lua + native luci.ip. Run with the real rootfs path argument.
local root=assert(arg[1]);package.path='overlay/usr/lib/lua/?.lua;'..package.path
package.cpath=root..'/usr/lib/lua/?.so;'..package.cpath
local M=require('luci.ponwrt_gameblock_matrix');local IP=require('luci.ip')
local function failed(f,...)assert(not pcall(f,...))end
local idle=M.compile(M.defaults(),IP);assert(#idle.builtin==2 and #idle.allow==13 and idle.dns=='');assert(idle.builtin[1].profile=='PlayStation' and idle.builtin[2].profile=='Switch')
local x=M.defaults();assert(#x.rows==5 and #x.rows[1].domains==50 and #x.rows[2].domains==1 and #x.rows[3].domains==0 and #x.rows[4].domains==0 and #x.rows[5].domains==0)
for _,r in ipairs(x.rows)do assert(not r.enabled and r.level=='firmware')end
for _,d in ipairs(x.rows[1].domains)do assert(d:match('^f%a%a01%.ps[%w]+%.update%.playstation%.net$'))end
assert(#M.presets.PlayStation.expanded==56 and #M.presets.Switch.expanded==1)
x.rows[1].enabled=true;x.rows[2].enabled=true;x.scope='devices';x.devices={'02:00:00:00:00:11','192.0.2.22','2001:db8:1::22'}
local p=M.compile(x,IP);assert(p.count==2 and #p.domains==51)
assert(p.nft:find('iifname "br-lan" fib daddr type local ether saddr 02:00:00:00:00:11 meta l4proto { tcp, udp } th dport 53 redirect to :53553',1,true))
assert(p.nft:find('ip saddr 192.0.2.22',1,true) and p.nft:find('ip6 saddr 2001:db8:1::22',1,true))
assert(not p.nft:find('ip daddr',1,true) and not p.nft:find('flush',1,true))
local new=M.defaults();new.rows[1].domains={'playstation.com','playstation.net'};new.rows[1].level='platform';new.rows[1].enabled=true;new.rows[2].domains={'nintendo.net','sun.hac.lp1.d4c.nintendo.net'};new.rows[2].level='platform';new.rows[2].enabled=true;new.allow={'playstation.net','other.nintendo.net'}
local q=M.compile(new,IP);assert(q.count==2 and not q.dns:find('address=/playstation.net/',1,true))
assert(q.dns:find('server=/status.playstation.com/#',1,true) and q.dns:find('server=/ctest.cdn.nintendo.net/#',1,true) and q.dns:find('server=/other.nintendo.net/#',1,true))
local broad=M.suggest('PlayStation','platform',function()return {domains={'playstation.net','playstation.com'}}end)
assert(#broad==2)
for _,bad in ipairs({'192.0.2.1/24','; drop','0.0.0.0','127.0.0.1','::','::1','ff02::1','01:aa:bb:cc:dd:ee'})do local y=M.defaults();y.devices={bad};failed(M.compile,y,IP)end
local y=M.defaults();y.rows[3].enabled=true;failed(M.compile,y,IP)
y=M.defaults();y.rows[1].enabled=true;y.scope='devices';failed(M.compile,y,IP)
y=M.defaults();y.rows[1].enabled=true;y.allow={'playstation.net'};failed(M.compile,y,IP)
y=M.defaults();y.rows[1].domains={'https://evil.test'};failed(M.compile,y,IP)
y=M.defaults();y.rows[1].ip='192.0.2.2';failed(M.compile,y,IP)
print('PASS native ARM64 detection-only defaults, strength separation, 5 independent platforms, exact MAC/IP v4/v6 selector, allowlist precedence, no CIDR injection')
-- Test the actual runtime transaction as native ARM64 Lua with isolated
-- synthetic filesystem and command adapter. No real system command is run.
local files,objects,commands={}, {},{}
local ids=0;local nft,proc,loaded='',false,nil
local failures={}
local F={}
local native='/tmp/dnsmasq.cfg01411c.d';local generated='/var/etc/dnsmasq.conf.cfg01411c'
local function nativeconfig()return 'bind-dynamic\nlocal-service\ninterface=br-lan\nconf-dir='..native..'\n'end
local olddirs={['/tmp/dnsmasq.cfg01411c.d']=true,['/tmp/dnsmasq.cfgOther.d']=true,['/tmp/dnsmasq.d']=true}
function F.lstat(path)
 if olddirs[path] or path=='/var/etc'then return {type='dir',uid=0,modedec=755}end
 if path=='/tmp'then return {type='dir',uid=0,modedec=1777,modestr='rwxrwxrwt'}end
 if path=='/var'then return {type='lnk',uid=0}end
 if path==generated then return {type='reg',uid=0,nlink=1,modedec=644,size=#nativeconfig()}end
 local v=files[path];if not v then return nil end
 return {type=v.type or 'reg',uid=0,nlink=1,modedec=v.mode or 600,size=#v.data}
end
function F.chmod(path,m)files[path].mode=tonumber(m);return true end
function F.rename(a,b)files[b]=files[a];files[a]=nil;return true end
function F.unlink(p)files[p]=nil;return true end
function F.readlink(p)if p=='/var'then return 'tmp'end end
function F.readfile(p)
 if p==generated then return nativeconfig()end
 if p=='/proc/8917/cmdline'then return '/usr/sbin/dnsmasq\0-C\0'..generated..'\0-k\0'end
 if p=='/proc/8888/cmdline'then return '/sbin/ujail\0-C\0/usr/share/ujail/dnsmasq.json\0--\0/usr/sbin/dnsmasq\0-C\0'..generated..'\0-k\0'end
 if p=='/proc/123/cmdline' and proc then return '/usr/sbin/dnsmasq\0--conf-file=/var/run/ponwrt-fwupdate-dnsmasq.conf\0'end
 return files[p]and files[p].data
end
local function deepcopy(v)if type(v)~='table'then return v end;local t={};for k,z in pairs(v)do t[k]=deepcopy(z)end;return t end
local function encode(v)ids=ids+1;objects[tostring(ids)]=deepcopy(v);return tostring(ids)end
package.preload['nixio.fs']=function()return F end
package.preload['nixio']=function()return {kill=function()proc=false;files['/var/run/ponwrt-fwupdate-dnsmasq.pid']=nil;return true end,nanosleep=function()end}end
package.preload['luci.jsonc']=function()return {parse=function(v)return deepcopy(objects[v])end,stringify=encode}end
local orig=io.open
io.open=function(path,mode)
 if path:match('^/proc/net/')then return {lines=function()return function()end end,close=function()return true end}end
 if mode=='wb'then files[path]={data='',mode=600};return {write=function(_,s)files[path].data=s;return true end,close=function()return true end}end
 if files[path]then return {read=function()return files[path].data end,close=function()return true end}end
end
local drop=native..'/ponwrt-fwupdate.conf'
local conf='/var/run/ponwrt-fwupdate-dnsmasq.conf'
local pref='/etc/ponwrt-gameblock.json'
local state='/var/run/ponwrt-fwupdate.json'
local txn='/var/run/ponwrt-fwupdate-txn.json'
local pid='/var/run/ponwrt-fwupdate-dnsmasq.pid'
local function response(a)
 local c,act=a[1],a[2];commands[#commands+1]=table.concat(a,' ')
 local full=table.concat(a,' ')
 if failures[full]then failures[full]=nil;return 1,'failed' end
 if c=='/usr/sbin/nft' then
  if act=='list' and a[3]=='ruleset'then return 0,'table inet fw4 {}\n'..nft end
  if act=='list' and a[3]=='chain'then return 0,'chain input_lan { jump accept_from_lan; }'end
  if act=='list' and a[3]=='table'then return nft~=''and 0 or 1,nft end
  if act=='-c'then return 0,'' end
  if act=='-f'then nft=assert(files[a[3]].data);return 0,''end
  if act=='delete'then nft='';return 0,''end
 elseif c=='/usr/sbin/conntrack' then
  assert(full:find('--orig-port-dst 53 --reply-port-src 53553',1,true))
  if act=='-D'then return 1,'0 flow entries have been deleted.'else return 0,'0 flow entries have been shown.'end
 elseif c=='/usr/sbin/dnsmasq' then
  if act=='--test'then return 0,''end
  if act=='--conf-file='..conf then proc=true;files[pid]={data='123\n',mode=644};return 0,''end
 elseif c=='/etc/init.d/dnsmasq' then loaded=files[native..'/ponwrt-fwupdate.conf']and files[native..'/ponwrt-fwupdate.conf'].data;return 0,''
 elseif c=='/bin/pidof'then return 0,'1'
 elseif c=='/sbin/uci'then return 0,'dae.config.enabled=\'0\''
 elseif c=='/usr/bin/dig'then
  local port,d,typ=a[4],a[8],a[9]
  if d=='localhost'then return 0,'127.0.0.1\n'end
  local txt=port=='53553'and proc and files[conf].data or loaded
  if txt and txt:find('address=/'..d..'/#',1,true)then return 0,typ=='A'and '0.0.0.0\n'or '::\n'end
  return 0,typ=='A'and '192.0.2.123\n'or '2001:db8::123\n'
 end
 error('unexpected command '..full)
end
package.preload['luci.sys']=function()return {process={exec=function(args,stdout,stderr)
 local a={};for i=5,#args do a[#a+1]=args[i]end
 local rc,s=response(a);stdout(s);return {code=rc}
end}}end
local R=require('luci.ponwrt_gameblock_runtime')
local legacy,dae=false,false
local D=require('luci.ponwrt_gameblock_dns')
local ctx={native_dns=function()return D.discover(F,proc and '123 8917 8888' or '8917 8888')end,legacy=function()return legacy end,devices=function()return {['02:00:00:00:00:11']='192.0.2.11'}end,safety=function()assert(not dae,'DAE running')end,catalog=function()return {domains={'playstation.net'}}end}
local function call(a,v)return R.call(a,v or {},ctx)end
local function status()return call('matrix_status')end
local function apply(c)
 local args={request=encode({config=c,confirmed=true})}
 return call('matrix_apply',args)
end
local st=status();assert(st.ok and not st.active and not st.recovery and st.count==0)
local cfg=deepcopy(st.config);cfg.rows[1].enabled=true;cfg.rows[2].enabled=true
local prev=call('matrix_preview',{request=encode({config=cfg})});assert(prev.count==2 and #prev.domains==51 and not files[drop])
assert(apply(cfg).ok);st=status();assert(st.active and st.count==2 and files[drop] and not files[conf] and nft=='')
assert(not pcall(apply,cfg),'stale revision accepted')
local bound=deepcopy(st.config);bound.scope='devices';bound.devices={'02:00:00:00:00:11','2001:db8::22'}
assert(apply(bound).ok);st=status();assert(st.active and st.count==2 and not files[drop] and files[conf] and proc and nft:find('ether saddr',1,true))
local saved=deepcopy(st.config);local exact=files[conf].data
local next=deepcopy(saved);next.rows[1].enabled=false
failures['/usr/sbin/dnsmasq --test --conf-file='..conf]=true
assert(not pcall(apply,next));st=status();assert(st.active and st.config.revision==saved.revision and st.count==2 and not files[txn] and files[conf].data==exact)
-- Both platforms kept through scoped failure; changing one slider rebuilds
-- only the owned resolver and table, not global DNS.
assert(apply(next).ok);st=status();assert(st.active and st.count==1 and not files[drop] and not files[conf].data:find('ps5.update.playstation.net',1,true))
local disable=deepcopy(st.config);disable.rows[2].enabled=false;assert(apply(disable).ok);st=status();assert(st.count==0 and not st.active and not files[conf] and not proc and nft=='')
local a=deepcopy(st.config);a.rows[1].enabled=true;legacy=true;assert(not pcall(apply,a));legacy=false
dae=true;assert(not pcall(apply,a));dae=false
assert(apply(a).ok);st=status();assert(st.active and st.count==1 and not files[txn])
-- Simulate a real reboot: only persisted profile preferences survive.
files[conf],files[pid],files[state],files[txn],files[drop]=nil,nil,nil,nil,nil;proc=false;nft='';loaded=nil
assert(status().count==1 and not status().active and not status().recovery)
assert(call('matrix_boot').ok and status().active and files[pref])
local raw=files[conf].data;files[conf].data='foreign config'
assert(not pcall(call,'matrix_recover'));assert(files[conf].data=='foreign config')
files[conf].data=raw;assert(call('matrix_recover').ok);assert(not status().active and status().count==1 and not proc and nft=='')
print('PASS native runtime global+scoped multi-platform transaction, stale revision, rollback after resolver failure, independent switches, DAE/legacy refusal, persistent boot restore, tamper-safe recovery')

-- A new native instance cannot inherit the old policy automatically. Recover
-- removes only the exact journaled old file, no write/restart to new instance.
local g=deepcopy(status().config);g.scope='global';g.allow={'private-allow.example.com'};assert(apply(g).ok)
assert(files[drop] and status().active)
native='/tmp/dnsmasq.cfgOther.d';generated='/var/etc/dnsmasq.conf.cfgOther'
assert(status().recovery and files[drop])
local prior=#commands;assert(call('matrix_recover').ok and not files[drop])
for i=prior+1,#commands do assert(not commands[i]:find('/etc/init.d/dnsmasq restart',1,true))end
assert(status().config.allow[1]=='private-allow.example.com' and status().config.scope=='global')
-- Old V0.9 runtime persisted raw config and v1 built-ins; preserve exact
-- ownership, then explicit reapply installs firmware-maintained v2 allowlist.
native='/tmp/dnsmasq.d';generated='/var/etc/dnsmasq.conf.cfg01411c'
local prev=deepcopy(status().config);prev.rows[1].enabled=true;prev.rows[1].level='platform';prev.rows[1].domains={'playstation.net','playstation.com'}
local legacyplan=M.compile(prev,IP,1)
local olddrop=native..'/ponwrt-fwupdate.conf';files[olddrop]={data=legacyplan.dns};loaded=legacyplan.dns
files[state]={data=encode(prev)};files[pref]={data=encode(prev)}
assert(status().active and status().rules_need_refresh)
assert(apply(deepcopy(status().config)).ok);assert(status().active and not status().rules_need_refresh)
assert(files[olddrop].data:find('server=/get.net.playstation.net/#',1,true))
assert(status().config.allow[1]=='private-allow.example.com')
assert(call('matrix_recover').ok and not files[olddrop])
-- Preference file alone is never ownership proof for a foreign include.
files[olddrop]={data='foreign include'};assert(status().recovery)
assert(not pcall(call,'matrix_recover') and files[olddrop].data=='foreign include')
print('PASS active native directory change, legacy v1 raw state upgrade, built-in v2 allowlist, persistent extras retained and foreign include preserved')
