-- Actual ARM64 Lua/uci/OpenSSL and uhttpd; FS, network inventory, nft and
-- service supervisor boundaries are disposable fixtures, never router state.
local R,Q,T=assert(os.getenv('TLS_ROOTFS')),assert(os.getenv('TLS_QEMU')),assert(os.getenv('TLS_FIXTURE'))
local TP,HP=assert(tonumber(os.getenv('TLS_PORT'))),assert(tonumber(os.getenv('TLS_HTTP_PORT')))
assert(T:match('/tls%-fixture%-[%w_]+$'),'fixture path required')
package.path='overlay/usr/lib/lua/?.lua;'..package.path
local M=require('luci.ponwrt_tls');local realF,realU,J=require('nixio.fs'),require('uci'),require('luci.jsonc')
local function eq(a,b)assert(a==b,tostring(a)..' != '..tostring(b))end
local function ck(x)assert(x and x.ok,tostring(x and x.error));return x end
local function quote(s)return "'"..tostring(s):gsub("'","'\\''").."'"end
local function cmd(argv)
 local a={}for _,v in ipairs(argv)do a[#a+1]=quote(v)end
 local p=assert(io.popen(table.concat(a,' ').." </dev/null 2>/dev/null; printf '\\n__FIXTURE_RC=%s\\n' $?"))
 local s=p:read('*a');p:close();local body,rc=s:match('^(.*)\n__FIXTURE_RC=(%d+)\n$');assert(rc,s);return tonumber(rc),body
end
local function map(p)
 if type(p)=='string'and(p:match('^/etc/ponwrt%-tls')or p:match('^/etc/ponwrt%-tv')or p:match('^/etc/config')or p:match('^/var/run/ponwrt%-tls'))then return T..p end
 return p
end
local function write(p,x)assert(realF.writefile(map(p),x));assert(realF.chmod(map(p),'600'))end
local function read(p)return realF.readfile(map(p))end
local function unlink(p)realF.unlink(map(p))end
local function sys(s)local rc=cmd({'/bin/sh','-c',s});assert(rc==0)end
local base=math.floor(tonumber((realF.readfile('/proc/uptime')or ''):match('^[%d.]+'))or 0)
local start=os.time();local offset=0
local function uptime()return base+os.time()-start+offset end
local function ntp()write('/var/run/ponwrt-tls-time',os.time()..' '..uptime()..' 2\n')end
local addr='10.0.0.1';local badmember=false;local v6='fd12:3456::1';local guard=nil;local invalid_guard=false
local board={network={lan={ports={'lan1','lan2'}},wan={device='pon0'}}}
local function lan()return {interface='lan',up=true,device='br-lan',l3_device='br-lan',['ipv4-address']={{address=addr,mask=24}},['ipv6-address']={{address=v6,mask=64}},route={}}end
local fw=realF;local F={}
local function members()return badmember and {'lan1','lan2','pon0'}or {'lan1','lan2','phy0-ap0'}end
local function iter(a)local n=0;return function()n=n+1;return a[n]end end
F.readfile=function(p)
 if p=='/etc/board.json'then return J.stringify(board)end
 if p=='/proc/uptime'then return tostring(uptime())..'.00 0.00'end
 if p:match('/bridge/vlan_filtering$')then return '0\n'end
 if p:match('^/sys/class/net/lan[12]/type$')or p=='/sys/class/net/pon0/type'then return '1\n'end
 return fw.readfile(map(p))
end
F.readlink=function(p)if p:match('^/sys/class/net/')then return '../../devices/platform/fixture/net/'..p:match('[^/]+$')end return fw.readlink(map(p))end
F.dir=function(p)if p=='/sys/class/net/br-lan/brif'then return iter(members())end return fw.dir(map(p))end
F.stat=function(p,k)
 if p=='/sys/class/net/br-lan/bridge'then return k=='type'and 'dir'or{}end
 if p=='/sys/class/net/phy0-ap0/phy80211'then return {}end
 if p=='/sys/class/net/pon0/xpon'and badmember then return {}end
 if p:match('^/sys/class/net/')then return nil end
 local x=fw.stat(map(p),k);if type(x)=='table'and map(p)~=p then x.uid=0 end return x
end
F.lstat=function(p,k)local x=fw.lstat(map(p),k);if type(x)=='table'and map(p)~=p then x.uid=0 end return x end
for _,n in ipairs({'mkdir','chmod','writefile','unlink','rmdir'})do F[n]=function(p,...)return fw[n](map(p),...)end end
local fail_tv_rename=false
F.rename=function(a,b)
 if fail_tv_rename and a:match('^/etc/ponwrt%-tv/tls%-new%-')and b=='/etc/ponwrt-tv/tls'then fail_tv_rename=false;return nil end
 return fw.rename(map(a),map(b))
end
local model_uid=0;local nixio=require('nixio');nixio.getuid=function()return model_uid end
package.loaded['nixio.fs']=F
package.loaded.uci={cursor=function(c,s)return realU.cursor(c and map(c)or T..'/etc/config',s and map(s)or T..'/uci-save')end}
package.loaded.ubus={connect=function()return {close=function()end,call=function(_,o,m)
 if o=='network.interface.lan'then return lan()
 elseif o=='network.interface'then return {interface={lan(),{interface='wan',device='pon0.81',l3_device='pppoe-wan'}}}
 elseif o=='network.wireless'then return {radio0={interfaces={{ifname='phy0-ap0',config={mode='ap',network={'lan'}}}}}} end error('unexpected ubus '..o)
end}end}
local rawarg,rawread,rawprint,rawexit=arg,io.read,print,os.exit
local function call(action,a,extra)
 local oldarg,oldread,oldprint,oldexit=arg,io.read,print,os.exit;local out
 arg={[1]=action,[2]=extra};io.read=function()return J.stringify(a or{})end;print=function(s)out=J.parse(s)end;os.exit=function(code)error('EXIT:'..tostring(code),0)end
 local ok,e=pcall(dofile,'overlay/usr/libexec/ponwrt-tls.lua')
 arg,io.read,print,os.exit=oldarg,oldread,oldprint,oldexit
 if not ok and type(e)=='string'and e:match('^EXIT:')then if action=='tv-check-lan'and e=='EXIT:0'then return out end;return e=='EXIT:0'end
 assert(ok,e);return out
end
local portpid=T..'/uhttpd.pid'
local function stop()
 local p=fw.readfile(portpid)
 if p and p:match('^%d+%s*$')then
  cmd({'kill',p:match('%d+')});fw.unlink(portpid)
  -- Wait for both disposable listener sockets to close under host load.
  local closed=false
  for i=1,10 do
   local a=cmd({'curl','-sS','--connect-timeout','0.3','--max-time','1','-o','/dev/null','http://127.0.0.1:'..HP..'/'})
   local b=cmd({'curl','-ksS','--connect-timeout','0.3','--max-time','1','-o','/dev/null','https://127.0.0.1:'..TP..'/'})
   if a==7 and b==7 then closed=true;break end
   cmd({'sleep','0.5'})
  end
  assert(closed,'disposable uhttpd did not close its sockets')
 end
end
local function serve()
 stop();local c=realU.cursor(T..'/etc/config',T..'/uci-save');local cfg=c:get_all('uhttpd','main');c:close()
 local a={Q,'-L',R,R..'/usr/sbin/uhttpd','-f','-h',T..'/doc','-p','127.0.0.1:'..HP}
 if cfg.ponwrt_tls_owner=='v1'and call('start-check')then
  for _,v in ipairs({'-s','127.0.0.1:'..TP,'-C',map(cfg.cert),'-K',map(cfg.key)})do a[#a+1]=v end
  if cfg.redirect_https=='1'and call('redirect-check')then a[#a+1]='-q'end
 end
 local ss={}for _,v in ipairs(a)do ss[#ss+1]=quote(v)end
 local cstr=table.concat(ss,' ')..' >'..quote(T..'/uhttpd.log')..' 2>&1 & echo $! >'..quote(portpid)
 sys(cstr)
 local ready=false
 for i=1,10 do
  local code=cmd({'curl','-sS','--connect-timeout','0.3','--max-time','1','-o','/dev/null','http://127.0.0.1:'..HP..'/'})
  if code==0 then ready=true;break end;cmd({'sleep','0.5'})
 end
 assert(ready,'disposable HTTP listener not ready: '..tostring(fw.readfile(T..'/uhttpd.log')))
 return true
end
local fail_live=false;local reloads=0;local force_tv_due=false
local fast=os.getenv('TLS_FAST_CRYPTO')=='1'
local function crypto()return fast and {'/usr/bin/openssl'}or {Q,'-L',R,R..'/usr/bin/openssl'}end
package.loaded['luci.sys']={process={exec=function(argv,out,err)
 local tool=argv[5];local a={}for i=6,#argv do a[#a+1]=argv[i]end
 local code,s=0,''
 if tool=='/usr/bin/openssl'then
  if a[1]=='s_client'and fail_live then code=1
  elseif force_tv_due and a[1]=='x509'and a[3]=='/etc/ponwrt-tv/tls/leaf.pem' and table.concat(a,' '):find('-checkend',1,true)then force_tv_due=false;code=1
  else local z=crypto()
   for i,v in ipairs(a)do if i>1 and a[i-1]=='-connect'then v='127.0.0.1:'..TP else v=map(v)end;z[#z+1]=v end
   code,s=cmd(z)
  end
 elseif tool=='/usr/sbin/nft'then
  if a[1]=='-nn'and a[2]=='list'and a[3]=='table'then if invalid_guard then s='table inet ponwrt_mgmt_tls { improper }'elseif guard then s=guard else code=1 end
  elseif a[1]=='-nn'and a[2]=='list'and a[3]=='tables'then s=guard and 'table inet ponwrt_mgmt_tls\n'or ''
  elseif a[1]=='-f'then
   assert(not invalid_guard);local g=read(a[2]);g=g:gsub('^delete table inet ponwrt_mgmt_tls\n','');assert(M.guard_parse(g),g);guard=g
  elseif a[1]=='delete'then guard=nil
  else error('unexpected nft '..table.concat(a,' '))end
 elseif tool=='/etc/init.d/uhttpd'then reloads=reloads+1;serve()
 elseif tool=='/bin/sync'then -- isolated fixture durability boundary
 else error('unexpected exec '..tostring(tool))end
 if s and #s>0 then out(s)end;return {code=code}
end}}
local baseline=read('/etc/config/uhttpd')
local function config()local c=realU.cursor(T..'/etc/config',T..'/uci-save');local v=c:get_all('uhttpd','main');c:close();return v end
local function curl_http(expected)
 local code,s
 for i=1,3 do
  code,s=cmd({'curl','-sS','--max-time','3','-o','/dev/null','-w','%{http_code}','http://127.0.0.1:'..HP..'/'})
  if code==0 then break end
  cmd({'sleep','1'})
 end
 eq(code,0);eq(s,tostring(expected))
end
local function tls_probe(ip)
 local c=crypto();for _,x in ipairs({'s_client','-connect','127.0.0.1:'..TP,'-CAfile',map('/etc/ponwrt-tls/ca/ca.crt'),'-verify_return_error','-verify_ip',ip,'-showcerts','-no_ign_eof'})do c[#c+1]=x end
 local code,s
 for n=1,3 do code,s=cmd(c);if code==0 and s:find('Verify return code: 0',1,true)then return s end;cmd({'sleep','1'})end
 error('TLS fixture listener did not verify: '..tostring(code)..' '..tostring(s)..' '..tostring(fw.readfile(T..'/uhttpd.log')),0)
end
local s=ck(call('status'));eq(s.mode,'available');assert(not s.time and s.eligible);eq(s.candidate.names[1],'router.lan');eq(s.candidate.ips[2],v6)
assert(call('enable',{accept=true}).error=='time' and not fw.lstat(T..'/etc/ponwrt-tls'))
-- TV LAN check is root-only and read-only, works before NTP, cannot issue.
local lancheck=call('tv-check-lan');assert(lancheck.ok);eq(lancheck.addr,'10.0.0.1');eq(lancheck.mask,24);eq(lancheck.cidr,'10.0.0.0/24')
local native_lan=require('luci.ponwrt_tls_lan')
local direct=native_lan.tv_lan();eq(direct.addr,lancheck.addr);eq(direct.mask,lancheck.mask);eq(direct.cidr,lancheck.cidr)
assert(not call('tv-check-lan',{},'unexpected'))

assert(not call('tv-issue')and not fw.lstat(T..'/etc/ponwrt-tv'))
badmember=true;assert(not call('tv-check-lan')and not pcall(native_lan.tv_lan));badmember=false
addr='10.0.0.0';assert(not call('tv-check-lan')and not pcall(native_lan.tv_lan));addr='10.0.0.1'
model_uid=1000;assert(not call('tv-check-lan')and not pcall(native_lan.tv_lan));model_uid=0
-- Existing custom installations, even disabled certificates, are not overwritten.
write('/etc/config/uhttpd',baseline:gsub('option cert%s+/etc/uhttpd.crt','option cert /etc/custom.crt',1))
eq(ck(call('status')).mode,'external');write('/etc/config/uhttpd',baseline)
ntp();eq(call('enable',{accept=false}).error,'consent')
-- Initial listener collision must not create any key or table.
local orig_open=io.open
io.open=function(p,m)
 if p=='/proc/net/tcp'then return {lines=function()return iter({'  sl local rem st','   0: 00000000:01BB 00000000:0000 0A 00000000:00000000'})end,close=function()end}end
 return orig_open(p,m)
end
eq(call('enable',{accept=true}).error,'port_in_use');assert(not fw.lstat(T..'/etc/ponwrt-tls'))
io.open=orig_open
assert(not call('tv-issue',{},'arbitrary.example')and not fw.lstat(T..'/etc/ponwrt-tls'))
local syscfg=read('/etc/config/system');write('/etc/config/system',"config system\n option hostname custom\n")
assert(not call('tv-issue')and not fw.lstat(T..'/etc/ponwrt-tls'));write('/etc/config/system',syscfg)
-- Explicit TV-only CA initialization: management config/listeners unchanged.
io.open=function(p,m)
 if p=='/proc/net/tcp'then return {lines=function()return iter({'   0: 00000000:20FB 00000000:0000 0A 00000000:00000000'})end,close=function()end}end
 return orig_open(p,m)
end
assert(not call('tv-issue')and not fw.lstat(T..'/etc/ponwrt-tls'));io.open=orig_open
fw.mkdir(map('/etc/ponwrt-tv'),'700');fw.mkdir(map('/etc/ponwrt-tv/tls'),'700')
write('/etc/ponwrt-tv/tls/custom.pem','fixture custom certificate')
assert(not call('tv-issue')and read('/etc/ponwrt-tv/tls/custom.pem')=='fixture custom certificate'and not fw.lstat(T..'/etc/ponwrt-tls'))
unlink('/etc/ponwrt-tv/tls/custom.pem') -- legacy empty root-only dir is safe.
local managed_raw=read('/etc/config/uhttpd');local reloaded_before=reloads
assert(call('tv-issue'));eq(read('/etc/config/uhttpd'),managed_raw);eq(reloads,reloaded_before)
local tvstatus=ck(call('status'));eq(tvstatus.mode,'available');assert(tvstatus.ca_available and tvstatus.ca)
local tvroot=tvstatus.ca.fingerprint;eq(ck(call('ca_public')).fingerprint,tvroot)
local tvcert=read('/etc/ponwrt-tv/tls/leaf.pem');local tvkey=read('/etc/ponwrt-tv/tls/key.pem')
assert(tvcert and tvkey);eq(fw.stat(map('/etc/ponwrt-tv/tls/leaf.pem'),'modedec'),644);eq(fw.stat(map('/etc/ponwrt-tv/tls/key.pem'),'modedec'),600)
assert(call('tv-issue'));eq(read('/etc/ponwrt-tv/tls/leaf.pem'),tvcert)
-- Standalone real native uhttpd uses ONLY TV leaf, not management cert.
local a={Q,'-L',R,R..'/usr/sbin/uhttpd','-f','-h',T..'/doc','-s','127.0.0.1:'..TP,'-C',map('/etc/ponwrt-tv/tls/leaf.pem'),'-K',map('/etc/ponwrt-tv/tls/key.pem')}
local sh={}for _,v in ipairs(a)do sh[#sh+1]=quote(v)end
sys(table.concat(sh,' ')..' >'..quote(T..'/tv-uhttpd.log')..' 2>&1 & echo $! >'..quote(portpid));cmd({'sleep','0.4'})
local function tv_probe(name)
 local c=crypto();for _,x in ipairs({'s_client','-connect','127.0.0.1:'..TP,'-CAfile',map('/etc/ponwrt-tls/ca/ca.crt'),'-verify_return_error','-verify_hostname',name,'-showcerts','-no_ign_eof'})do c[#c+1]=x end
 return cmd(c)
end
local rc,out=tv_probe('tv.router.lan');assert(rc==0 and out:find('Verify return code: 0',1,true));assert(tv_probe('router.lan')~=0)
stop();print('PASS TV-only CA + exact independent TV SAN/key/native TLS and negative management-name handshake')
-- Force only the current-leaf due check, then interrupt directory swap.
force_tv_due=true;fail_tv_rename=true;assert(not call('tv-issue'))
eq(read('/etc/ponwrt-tv/tls/leaf.pem'),tvcert);eq(read('/etc/ponwrt-tv/tls/key.pem'),tvkey)
assert(not fw.lstat(map('/etc/ponwrt-tv/tls-pending.json')))
force_tv_due=true;assert(call('tv-issue'));force_tv_due=false
assert(read('/etc/ponwrt-tv/tls/leaf.pem')~=tvcert);eq(ck(call('status')).ca.fingerprint,tvroot)
eq(read('/etc/config/uhttpd'),managed_raw);eq(reloads,reloaded_before)
tvcert=read('/etc/ponwrt-tv/tls/leaf.pem')
print('PASS TV leaf due renewal, failed pair swap rollback, same-root continuity and no management reload')
ck(call('enable',{accept=true}));s=ck(call('status'));eq(s.ca.fingerprint,tvroot);assert(read(config().cert)~=tvcert);eq(s.mode,'managed');assert(s.guard and s.time and not s.redirect and s.ca_renewable)
local ca=s.ca.fingerprint;local leaf=s.leaf.fingerprint;local old=config();assert(old.cert:find('/etc/ponwrt-tls/leaf-',1,true));eq(old.listen_https[1],addr..':443');eq(old.listen_https[2],'['..v6..']:443')
local pub=ck(call('ca_public'));eq(pub.fingerprint,ca);assert(pub.pem:find('BEGIN CERTIFICATE',1,true)and not pub.pem:find('PRIVATE KEY',1,true))
eq(fw.stat(map('/etc/ponwrt-tls/ca/ca.key'),'modedec'),600);eq(fw.stat(map('/etc/ponwrt-tls'),'modedec'),700)
tls_probe(addr);tls_probe(v6);curl_http(200);print('PASS initial isolated issuance, actual TLS on IPv4/IPv6 SAN and HTTP fallback',fast and 'host OpenSSL same-version' or 'exact target OpenSSL')
-- Corrupt nonempty leaf key is rejected before starting TLS; HTTP survives.
local key=read(old.key);write(old.key,'not a private key');assert(not call('start-check'));serve();curl_http(200)
write(old.key,key);serve();tls_probe(addr)

ck(call('renew',{accept=true}));s=ck(call('status'));eq(s.ca.fingerprint,ca);assert(s.leaf.fingerprint~=leaf);leaf=s.leaf.fingerprint;print('PASS same-root leaf renewal')
-- Verified failed live listener rolls back the actual saved UCI and old cert.
old=config();fail_live=true;local failure=call('renew',{accept=true});assert(not failure.ok and failure.error=='listener',tostring(failure.error));fail_live=false
eq(config().cert,old.cert);eq(ck(call('status')).leaf.fingerprint,leaf);assert(not fw.lstat(map('/etc/ponwrt-tls/pending')));tls_probe(addr);curl_http(200);print('PASS failed renewal actual saved-config rollback and old TLS listener')
-- Independent guard malformed or absent: fail closed. A PON bridged into LAN
-- also blocks the native startup even though the addresses remain unchanged.
invalid_guard=true;assert(not call('start-check'));call('tick');curl_http(200);invalid_guard=false;call('tick')
badmember=true;assert(not call('start-check'));call('tick');curl_http(200);badmember=false;call('tick');tls_probe(addr);print('PASS guard and PON/WAN topology gating')
-- Current address changes: stop old HTTPS, issue new leaf only under same CA.
addr='10.0.0.2';offset=offset+1000;ntp();assert(not call('start-check'));call('tick')
s=ck(call('status'));eq(s.ca.fingerprint,ca);eq(s.profile.ips[1],addr);assert(s.leaf.fingerprint~=leaf and not s.changed)
tls_probe(addr);curl_http(200)
ck(call('redirect',{enable=true,accept=true}));eq(config().redirect_https,'1');curl_http(307) -- native uhttpd redirects with 307
unlink('/var/run/ponwrt-tls-time');ck(call('redirect',{enable=false,accept=true}));eq(config().redirect_https,'0');curl_http(200);tls_probe(addr)
-- Simulate interrupted candidate config: boot restores precise previous bytes.
local prev=read('/etc/config/uhttpd');local next_=prev:gsub("option redirect_https '0'","option redirect_https '1'")
assert(next_~=prev);fw.mkdir(map('/etc/ponwrt-tls/pending'),'700');write('/etc/ponwrt-tls/pending/previous',prev);write('/etc/ponwrt-tls/pending/next',next_);write('/etc/config/uhttpd',next_)
assert(call('boot'));eq(read('/etc/config/uhttpd'),prev);assert(not fw.lstat(map('/etc/ponwrt-tls/pending')))
stop();print((fast and 'PASS actual ARM64 Lua/libuci/uhttpd with same-version host OpenSSL' or 'PASS actual ARM64 Lua/libuci/OpenSSL/uhttpd')..': TLS issuing, SAN, permissions, CA retention, rollback, topology/guard rejection, address change, redirect/fallback and boot recovery (nft and netifd fixtures only)')
