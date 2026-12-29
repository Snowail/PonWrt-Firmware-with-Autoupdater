-- Exercise the actual RPC backend with isolated files/commands, not host DNS.
local backend='overlay/usr/libexec/ponwrt-gameblock.lua'
local actual=arg[1]
local realopen=io.open
local geosite='/usr/share/v2ray/geosite.dat';local geoMeta='/usr/share/ponwrt/geodata/geosite.json';local pointer='/usr/local/share/dae';local generation='/etc/ponwrt-geodata/gen-Fixture'
local hash=string.rep('a',64);local geoSource='base';local hashGood=true
package.path='overlay/usr/lib/lua/?.lua;'..package.path
local files,objects,id,commands={}, {},0,{}
local native='/tmp/dnsmasq.cfg01411c.d';local config='/var/etc/dnsmasq.conf.cfg01411c';local generated='bind-dynamic\nlocal-service\ninterface=br-lan\nconf-dir='..native..'\n'
local state='/var/run/ponwrt-gameblock.json';local preset='/var/run/ponwrt-gameblock-preset.json';local drop=native..'/ponwrt-gameblock.conf'
local function encode(v) id=id+1;local k='json'..id;objects[k]=v;return k end
package.preload['luci.jsonc']=function()return {parse=function(v)return objects[v]end,stringify=encode}end
package.preload['nixio']=function()return {}end
package.preload['nixio.fs']=function()return {lstat=function(p)
 if actual then
  if p==pointer and geoSource~='base' then return {type='lnk',uid=0} end
  if p==geosite or p==generation..'/geosite.dat' then return {type='reg',uid=0,nlink=1,modedec=644,size=4399553} end
  if p==geoMeta or p==generation..'/geosite.json' then return {type='reg',uid=0,nlink=1,modedec=644,size=180} end
  if ({['/usr']=true,['/usr/share']=true,['/usr/share/v2ray']=true,['/usr/share/ponwrt']=true,['/usr/share/ponwrt/geodata']=true,['/usr/local']=true,['/usr/local/share']=true,['/etc']=true,['/etc/ponwrt-geodata']=true,[generation]=true})[p] then return {type='dir',uid=0,modedec=755} end
 end
 if p==native or p=='/var/etc' then return {type='dir',uid=0,modedec=755,modestr='rwxr-xr-x'}end
 if p=='/tmp' then return {type='dir',uid=0,modedec=1777,modestr='rwxrwxrwt'}end
 if p=='/var' then return {type='lnk',uid=0}end
 if p==config then return {type='reg',uid=0,nlink=1,modedec=644,size=#generated}end
 local f=files[p];if f then return {type=f.type or 'reg',uid=0,nlink=1,modedec=600,size=#f.data}end end,
 readfile=function(p)if p==config then return generated end;if p=='/proc/8917/cmdline' then return '/usr/sbin/dnsmasq\0-C\0'..config..'\0-k\0'end;if p=='/proc/8888/cmdline'then return '/sbin/ujail\0-C\0/usr/share/ujail/dnsmasq.json\0--\0/usr/sbin/dnsmasq\0-C\0'..config..'\0-k\0'end end,
 readlink=function(p)if p=='/var'then return 'tmp'end;return geoSource=='updated' and generation or '/etc/dae/custom' end,chmod=function(p,m)return files[p]~=nil end,unlink=function(p)files[p]=nil;return true end,rename=function(a,b)files[b]=files[a];files[a]=nil;return true end}end
local read,printed,dae,failRestart='',nil,false,false
io.open=function(p,mode)
 if actual and (p==geosite or p==generation..'/geosite.dat') then return realopen(actual,'rb') end
 if actual and (p==geoMeta or p==generation..'/geosite.json') then return {read=function()return encode({source='MetaCubeX',size=4399553,sha256=hash,date=1798517992})end,close=function()return true end}end
 if mode=='wb' then files[p]={data=''};return {write=function(_,d)files[p].data=d;return true end,close=function()return true end} end
 if files[p] then return {read=function()return files[p].data end,close=function()return true end}end
end
io.popen=function(cmd)
 local result; if cmd:find('/usr/bin/sha256sum ',1,true) then result=(hashGood and hash or string.rep('b',64))..'  geosite.dat\n'
 elseif cmd:find('ubus call network.interface.lan status',1,true) then result=encode({up=true,l3_device='br-lan'})
 elseif cmd:find('nft list ruleset',1,true) then result='table inet fw4 {}\nflowtable ft {}'
 elseif cmd:find('pidof dnsmasq',1,true)then result='8917 8888\n'
 elseif cmd:find('ip neigh show dev br-lan',1,true) then result='' else error('unexpected read command '..cmd) end
 return {read=function()return result end,close=function()return true end}
end
os.execute=function(cmd)
 commands[#commands+1]=cmd
 if cmd:find('pidof dae',1,true) then return dae and 0 or 1 end
 if cmd:find('pidof dnsmasq',1,true) then return 0 end
 if cmd:find('dnsmasq --test --conf-file=',1,true) then return 0 end
 if cmd:find('/etc/init.d/dnsmasq restart',1,true) then if failRestart then failRestart=false;return 1 end;return 0 end
 error('unexpected mutation '..cmd)
end
io.read=function()return read end
local realprint=print;print=function(s) printed=objects[s] end
local function invoke(action,p)
 read=encode((action=="preview" or action=="apply") and {request=encode(p),ubus_rpc_session=string.rep("0",32)} or action=='catalog' and {profile=p,ubus_rpc_session=string.rep("0",32)} or {ubus_rpc_session=string.rep("0",32)});arg={action};printed=nil;dofile(backend);assert(printed,'missing result');return printed end
local p={profile='Steam',mode='update',strategy='dns',whole_lan=true,macs={},domains={'steamcontent.com'}}
assert(invoke('preview',p).ok and not files[state] and not files[preset]);assert(not invoke('resume').ok)
assert(not invoke('apply',p).ok and not files[drop]);p.confirmed=true
assert(invoke('apply',p).ok and files[state] and files[preset] and files[drop]);local saved=files[preset].data;local s=invoke('status');assert(s.active and s.pending and s.compatible and s.preset.domains[1]=='steamcontent.com')
assert(not invoke('resume').ok and files[preset].data==saved);assert(invoke('rollback').ok and not files[state] and not files[drop] and files[preset].data==saved)
dae=true;assert(not invoke('resume').ok and not files[state] and not files[drop]);dae=false
failRestart=true;assert(not invoke('resume').ok and not files[state] and not files[drop] and files[preset].data==saved)
assert(invoke('resume').ok);files[drop].data='foreign change';assert(not invoke('rollback').ok and files[drop].data=='foreign change')
files[drop].data='local=/steamcontent.com/\naddress=/steamcontent.com/#\n';assert(invoke('rollback').ok)
files[preset].type='lnk';s=invoke('status');assert(s.ok and s.preset_error and not s.preset);assert(not invoke('resume').ok and not files[drop]);files[preset].type=nil
assert(invoke('resume').ok);dae=true;assert(invoke('rollback').ok and not files[drop]);dae=false
realprint('PASS actual Lua RPC confirmed preset, one-click resume/disable, DAE rejection, failed DNS restart rollback, tamper refusal, unsafe preset, PPE retained')

if actual then
 local prior=#commands
 for _,s in ipairs({'base','updated'})do
  geoSource=s;local c=invoke('catalog','PlayStation')
  assert(c.ok and c.source=='MetaCubeX' and c.category=='PLAYSTATION' and #c.domains==4)
 end
 hashGood=false;assert(not invoke('catalog','PlayStation').ok);hashGood=true
 geoSource='custom';assert(not invoke('catalog','PlayStation').ok)
 geoSource='base';assert(not invoke('catalog','Custom').ok)
 assert(#commands==prior and not files[state] and not files[drop])
 realprint('PASS actual RPC catalog trusts packaged and atomic updated generations; hash/custom/profile rejection; no mutation')
end
