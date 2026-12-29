#!/usr/bin/lua5.1
-- SPDX-License-Identifier: MIT
-- Local-only certificate management. No supplied path, CN, SAN, private key,
-- filename, raw command, port or listener argument is accepted from RPC.
local F,J,U,M=require('nixio.fs'),require('luci.jsonc'),require('uci'),require('luci.ponwrt_tls')
local D='/etc/ponwrt-tls';local CONFIG='/etc/config/uhttpd';local CA=D..'/ca/ca.crt';local CAKEY=D..'/ca/ca.key'
local MARK='/var/run/ponwrt-tls-time';local LAST='/var/run/ponwrt-tls-last';local FAULT='/var/run/ponwrt-tls-fault'
local PENDING=D..'/pending';local LISTENER='/var/run/ponwrt-tls-listener'
local function need(v,e)if not v then error(e,0)end return v end
local function stat(p,t,mode,max)
 local s=F.lstat(p)
 return s and s.uid==0 and s.type==t and (not mode or s.modedec==mode)and (t~='reg'or s.nlink==1 and s.size<=max and (s.modedec==600 or s.modedec==644))and s or nil
end
local function file(p,max,mode)local s=need(stat(p,'reg',mode,max),'files');return need(F.readfile(p),'files')end
local function private(p,max)return file(p,max,600)end
local function dir(p)return stat(p,'dir',700)~=nil end
local function ensure_dir(p)if not F.lstat(p)then need(F.mkdir(p,'700'),'files')end need(dir(p),'files')end
local function id()local s=(F.readfile('/proc/sys/kernel/random/uuid')or ''):gsub('[%s%-]','');need(#s==32 and s:match('^%x+$'),'random');return s:lower()end
local function write(p,v)
 need(not F.lstat(p),'files');need(F.writefile(p,v)and F.chmod(p,'600')and stat(p,'reg',600,131072),'files')
end
local function replace(p,v)
 local t=p..'.ponwrt-'..id();write(t,v)
 if not F.rename(t,p)then F.unlink(t);error('files',0)end
end
local function erase(p)if F.lstat(p)then need(stat(p,'reg',600,131072),'files');need(F.unlink(p),'files')end end
local luci_exec
local function sync()need(luci_exec({'/bin/sync'},4)==0,'sync')end -- defined below
local function uptime()return math.floor(tonumber((F.readfile('/proc/uptime')or ''):match('^[%d.]+'))or 0)end
local function trusted()return stat(MARK,'reg',600,128)and M.time_valid(F.readfile(MARK),os.time(),uptime())or false end
local function exec(argv,seconds)
 local cmd={'/usr/bin/timeout','-k','1',tostring(seconds or 6)}
 for _,v in ipairs(argv)do cmd[#cmd+1]=v end
 local out,total={},0;local function add(s)if total<131072 then local x=s:sub(1,131072-total);out[#out+1]=x;total=total+#x end end
 local r=require('luci.sys').process.exec(cmd,add,function()end,false);return r.code,table.concat(out)
end
-- fixed argv, all command output private except specifically selected cert metadata
luci_exec=exec
local function openssl(args,seconds)
 local cmd={'/usr/bin/openssl'}for _,v in ipairs(args)do cmd[#cmd+1]=v end return exec(cmd,seconds)
end
local function ossl(args,seconds,err)local code,out=openssl(args,seconds);need(code==0,err or 'openssl');return out end
local function conf()
 local raw=file(CONFIG,65536);local c=U.cursor();local changes=c:changes('uhttpd')
 local a,other
 need(c:foreach('uhttpd','uhttpd',function(s)if s['.name']=='main'then a=s else other=true end end),'config')
 return a,raw,c,other or type(changes)~='table'or next(changes)~=nil
end
local function candidate()
 local c=U.cursor();local lan=c:get_all('network','lan');local host,hosts,dns,ds= nil,0,nil,0
 c:foreach('system','system',function(s)hosts=hosts+1;host=s.hostname end)
 c:foreach('dhcp','dnsmasq',function(s)ds=ds+1;dns={domain=s.domain,local_=s['local'],expandhosts=s.expandhosts,add_local_hostname=s.add_local_hostname}end)
 if hosts~=1 then host=nil end;if ds~=1 then dns=nil end
 local b=need(require('ubus').connect(),'lan');local r,e=b:call('network.interface.lan','status',{});need(not e,'lan')
 local dump,de=b:call('network.interface','dump',{});need(not de and type(dump)=='table'and type(dump.interface)=='table','topology')
 local wireless=b:call('network.wireless','status',{}) or {};b:close()
 local aps={}
 for _,radio in pairs(wireless)do if type(radio)=='table'then for _,i in ipairs(radio.interfaces or{})do
  local q=i.config;local net=q and q.network;if q and q.mode=='ap'and (net=='lan'or type(net)=='table'and#net==1 and net[1]=='lan')and type(i.ifname)=='string'then aps[i.ifname]=true end
 end end end
 local board=F.readfile('/etc/board.json')or '';need(#board>0 and #board<=65536,'topology')
 local zones,rows,members={},{},{}
 need(c:foreach('firewall','zone',function(x)zones[#zones+1]=x end)and c:foreach('network',nil,function(x)rows[#rows+1]=x end),'topology')
 local root='/sys/class/net/br-lan';need(F.stat(root..'/bridge','type')=='dir','topology')
 local entries=need(F.dir(root..'/brif'),'topology')
 for n in entries do
  need(type(n)=='string'and#n<=15 and n:match('^[A-Za-z0-9_-]+$')and#members<24,'topology')
  local x='/sys/class/net/'..n;local link=F.readlink(x)
  local wifi=F.stat(x..'/phy80211')~=nil or F.stat(x..'/wireless')~=nil
  local eth=not wifi and n~='pon0'and not F.stat(x..'/xpon')and type(link)=='string'and link:find('/devices/',1,true)and not link:find('/virtual/',1,true)and (F.readfile(x..'/type')or ''):match('^1%s*$')
  members[#members+1]={name=n,wifi=wifi,ap=aps[n]==true,ethernet=not not eth}
 end
 M.topology({board=J.parse(board),network=rows,zones=zones,ifaces=dump.interface,members=members,vlan=(F.readfile(root..'/bridge/vlan_filtering')or ''):match('^(%d+)%s*$')})
 local p=M.spec(r,lan,host,dns)
 local prefix
 for _,a in ipairs(r['ipv4-address']or{})do
  if a.address==p.ips[1]then
   local m=tonumber(a.mask);if prefix and prefix~=m then prefix=nil;break end;prefix=m
  end
 end
 return p,prefix
end
local function genname(cfg)
 if type(cfg)~='table'or cfg.ponwrt_tls_owner~='v1' then return nil end
 local gen=type(cfg.cert)=='string'and cfg.cert:match('^/etc/ponwrt%-tls/(leaf%-%x+)/server%.crt$')or nil
 if not gen or#gen~=37 or cfg.key~=D..'/'..gen..'/server.key'then return nil end
 return gen
end
local function metadata(g)
 need(dir(D)and dir(D..'/'..g)and dir(D..'/ca'),'files')
 local m=J.parse(private(D..'/'..g..'/profile.json',4096));need(M.validate(m),'profile')
 local function valid(path,max)local z=stat(path,'reg',600,max);return z and z.size>0 end
 need(valid(CA,32768)and valid(CAKEY,8192)and valid(D..'/'..g..'/server.crt',32768)and valid(D..'/'..g..'/server.key',8192),'files')
 return m
end
local function profile()
 local c,raw,_,dirty=conf()
 if not c then return {mode='external',reason='config'}end
 if dirty then
  return {mode=c.ponwrt_tls_owner=='v1'and 'broken'or 'external',reason='config',config=c,raw=raw}
 end
 local g=genname(c)
 if g then
  local ok,p=pcall(metadata,g)
  if ok and M.listeners(c,p)and M.http(c,p)and(c.redirect_https==nil or c.redirect_https=='0'or c.redirect_https=='1')then return {mode='managed',config=c,raw=raw,gen=g,spec=p}end
  return {mode='broken',reason='files',config=c,raw=raw,gen=g}
 end
 if c.ponwrt_tls_owner then return {mode='broken',reason='config'}end
 if c.listen_https and(type(c.listen_https)~='table'or next(c.listen_https))or c.redirect_https and c.redirect_https~='0'or c.cert and c.cert~='/etc/uhttpd.crt'or c.key and c.key~='/etc/uhttpd.key'or F.lstat('/etc/uhttpd.crt')or F.lstat('/etc/uhttpd.key') then return {mode='external',reason='custom'}end
 return {mode='available',config=c,raw=raw}
end
-- Never displace an existing web/reverse-proxy listener on initial enable.
-- This is bounded and read-only; managed renewal uses the exact live-certificate
-- proof in commit() instead of treating its existing 443 socket as a conflict.
local function freeport(want)
 for _,path in ipairs({'/proc/net/tcp','/proc/net/tcp6'})do
  local f=io.open(path,'r')
  if not f then if path=='/proc/net/tcp'then return false end
  else
   local n=0
   for line in f:lines()do
    n=n+1;if n>65536 then f:close();return false end
    local port,state=line:match('^%s*%d+:%s+%x+:(%x+)%s+%x+:%x+%s+(%x+)')
    if port and tonumber(port,16)==want and state=='0A'then f:close();return false end
   end
   f:close()
  end
 end
 return true
end
local function guard_current()
 local code,raw=exec({'/usr/sbin/nft','-nn','list','table','inet','ponwrt_mgmt_tls'},3)
 if code==0 then return M.guard_parse(raw),true end
 local c,s=exec({'/usr/sbin/nft','-nn','list','tables'},3);need(c==0,'guard')
 return nil,s:find('table inet ponwrt_mgmt_tls',1,true)~=nil
end
local function guard_ensure(ips)
 local old,present=guard_current()
 if present then need(old,'guard');if M.cover(old,ips)and M.cover(ips,old)then return true end end
 ensure_dir(D);local p=D..'/guard-'..id()..'.nft';write(p,M.guard_text(ips,present))
 local c=exec({'/usr/sbin/nft','-f',p},4);erase(p);need(c==0,'guard')
 local got,exists=guard_current();need(exists and M.cover(got,ips)and M.cover(ips,got),'guard')
 return true
end
local function guard_clear()
 local old,present=guard_current();if present then need(old,'guard');need(exec({'/usr/sbin/nft','delete','table','inet','ponwrt_mgmt_tls'},3)==0,'guard')end
end
local function safe_ca(minseconds,ignore_time)
 need(dir(D)and dir(D..'/ca'),'files')
 local cert=private(CA,32768);need(stat(CAKEY,'reg',600,8192),'files')
 local ca=ossl({'x509','-in',CA,'-noout','-text'},5,'ca_invalid');need(ca:find('CA:TRUE, pathlen:0',1,true)and ca:find('Certificate Sign, CRL Sign',1,true),'ca_invalid')
 need(ossl({'x509','-in',CA,'-pubkey','-noout'},5,'ca_invalid')==ossl({'pkey','-in',CAKEY,'-pubout'},5,'ca_invalid'),'ca_invalid')
 local verify={'verify','-CAfile',CA};if ignore_time then verify[#verify+1]='-no_check_time'end;verify[#verify+1]=CA
 ossl(verify,5,'ca_invalid')
 if not ignore_time then ossl({'x509','-in',CA,'-checkend',tostring(minseconds or 0),'-noout'},5,'ca_expiry')end
 return cert
end
local function create_ca()
 need(trusted(),'time');ensure_dir(D)
 if F.lstat(D..'/ca')then safe_ca(366*86400);return end
 local p=D..'/ca-new-'..id();ensure_dir(p)
 -- Root secret is created on the target only; never in build/staged payloads.
 ossl({'req','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes','-sha256','-days','3650','-set_serial','0x'..id(),'-subj','/CN=PonWrt management CA '..id():sub(1,12),'-addext','basicConstraints=critical,CA:TRUE,pathlen:0','-addext','keyUsage=critical,keyCertSign,cRLSign','-addext','subjectKeyIdentifier=hash','-keyout',p..'/ca.key','-out',p..'/ca.crt'},8)
 need(F.chmod(p..'/ca.key','600')and F.chmod(p..'/ca.crt','600')and stat(p..'/ca.key','reg',600,8192)and stat(p..'/ca.crt','reg',600,32768)and trusted(),'time')
 need(not F.lstat(D..'/ca')and F.rename(p,D..'/ca'),'files');sync();safe_ca(366*86400)
end
local function cert_meta(path)
 local s=ossl({'x509','-in',path,'-noout','-sha256','-fingerprint','-enddate'},5,'cert_invalid')
 local f=s:match('[Ff]ingerprint=([%x:]+)');local e=s:match('notAfter=([^\r\n]+)')
 need(f and#f==95 and e and #e<=64,'cert_invalid');return {fingerprint=f:upper(),expires=e}
end
local function leaf_check(g,p,days,ignoreTime)
 local path=D..'/'..g
 local verify={'verify','-CAfile',CA,'-purpose','sslserver'}
 if ignoreTime then verify[#verify+1]='-no_check_time'end
 verify[#verify+1]=path..'/server.crt';ossl(verify,5,'cert_invalid')
 need(ossl({'x509','-in',path..'/server.crt','-pubkey','-noout'},5,'cert_invalid')==ossl({'pkey','-in',path..'/server.key','-pubout'},5,'cert_invalid'),'cert_invalid')
 local s=ossl({'x509','-in',path..'/server.crt','-noout','-text'},5,'cert_invalid')
 need(s:find('CA:FALSE',1,true)and s:find('TLS Web Server Authentication',1,true),'cert_invalid')
 -- Verify every issued profile IP/name, not just the first connection.
 for _,ip in ipairs(p.ips)do ossl({'x509','-in',path..'/server.crt','-noout','-checkip',ip},5,'cert_invalid')end
 for _,name in ipairs(p.names)do ossl({'x509','-in',path..'/server.crt','-noout','-checkhost',name},5,'cert_invalid')end
 if days then ossl({'x509','-in',path..'/server.crt','-noout','-checkend',tostring(days*86400)},5,'leaf_expiry')end
end
local function create_leaf(p)
 need(trusted(),'time');safe_ca(366*86400)
 local g='leaf-'..id();local path=D..'/'..g;ensure_dir(path)
 write(path..'/extensions.cnf',M.extension(p));write(path..'/profile.json',J.stringify(p))
 ossl({'req','-new','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes','-sha256','-subj','/CN='..(p.names[1]or p.ips[1]),'-keyout',path..'/server.key','-out',path..'/server.csr'},8)
 ossl({'x509','-req','-in',path..'/server.csr','-CA',CA,'-CAkey',CAKEY,'-set_serial','0x'..id(),'-sha256','-days','365','-extfile',path..'/extensions.cnf','-extensions','server','-out',path..'/server.crt'},8)
 need(F.chmod(path..'/server.key','600')and F.chmod(path..'/server.crt','600')and trusted(),'time')
 metadata(g);leaf_check(g,p,30);for _,n in ipairs({'server.csr','extensions.cnf'})do erase(path..'/'..n)end;sync();return g
end
local function remove_leaf(g)
 if not g or not g:match('^leaf%-%x+$')or#g~=37 then return end
 local p=D..'/'..g;if not dir(p)then return end
 for _,n in ipairs({'server.crt','server.key','profile.json','server.csr','extensions.cnf'})do pcall(erase,p..'/'..n)end
 F.rmdir(p)
end
local function journal(old,new)
 need(not F.lstat(PENDING),'pending')
 local p=D..'/journal-'..id();ensure_dir(p);write(p..'/previous',old);write(p..'/next',new);need(F.rename(p,PENDING),'files');sync()
end
local function clear_journal()
 if not F.lstat(PENDING)then return end;need(dir(PENDING),'pending')
 erase(PENDING..'/previous');erase(PENDING..'/next');need(F.rmdir(PENDING),'pending');sync()
end
local function restore()
 if not F.lstat(PENDING)then return false end
 need(dir(PENDING),'pending');local a,b=private(PENDING..'/previous',65536),private(PENDING..'/next',65536);local c=file(CONFIG,65536)
 need(c==a or c==b,'configuration_changed');if c==b then replace(CONFIG,a);sync()end
 return true
end
local function new_config(old,g,p,redirect,disabled)
 local d=D..'/config-'..id();ensure_dir(d);ensure_dir(d..'/save');write(d..'/uhttpd',old)
 local c=U.cursor(d,d..'/save');need(c:load('uhttpd'),'config')
 if not disabled then
  need(c:set('uhttpd','main','ponwrt_tls_owner','v1')and c:set('uhttpd','main','cert',D..'/'..g..'/server.crt')and c:set('uhttpd','main','key',D..'/'..g..'/server.key')and c:set('uhttpd','main','listen_https',p.listeners),'config')
 end
 need(c:set('uhttpd','main','redirect_https',redirect and '1'or '0')and c:commit('uhttpd'),'config')
 c:close();local data=file(d..'/uhttpd',65536)
 -- The temporary cursor writes only its private config and savedir.
 F.unlink(d..'/uhttpd');F.rmdir(d..'/save');F.rmdir(d);return data
end
local function reload()return exec({'/etc/init.d/uhttpd','reload'},8)==0 end
local function live(g,p)
 local pem=private(D..'/'..g..'/server.crt',32768):gsub('%s','')
 local function check(ip)
  local addr=M.ip4(ip)and ip..':443'or '['..ip..']:443'
  local args={'s_client','-connect',addr,'-CAfile',CA,'-verify_return_error','-verify_ip',ip,'-showcerts','-no_ign_eof'}
  local code,out=openssl(args,3)
  if code~=0 then return false end
  local s=out:match('(%-%-%-%-%-BEGIN CERTIFICATE%-%-%-%-%-.-%-%-%-%-%-END CERTIFICATE%-%-%-%-%-)')
  return s and s:gsub('%s','')==pem
 end
 for _,ip in ipairs(p.ips)do if not check(ip)then require('nixio').nanosleep(1);if not check(ip)then return false end end end
 return true
end
local function commit(current,g,p,redirect)
 need(trusted()and not F.lstat(PENDING),'time')
 need(M.http(current.config,p),'http')
 need(M.same(candidate(),p),'stale');local actual=profile()
 need(actual.mode==current.mode and actual.raw==current.raw and actual.gen==current.gen,'stale')
 local next_=new_config(current.raw,g,p,redirect)
 local armed=false
 local stage,why=pcall(function()
  guard_ensure(M.union(current.spec and current.spec.ips,p.ips));armed=true
  need(file(CONFIG,65536)==current.raw,'stale')
  journal(current.raw,next_)
 end)
 if not stage then
  if armed and not F.lstat(PENDING)then
   if current.spec then pcall(guard_ensure,current.spec.ips)else pcall(guard_clear)end
  end
  error(why,0)
 end
 replace(CONFIG,next_);sync()
 local ok,res=pcall(function()need(reload(),'reload');need(live(g,p),'listener');need(M.same(candidate(),p),'stale');need(M.cover(guard_current(),p.ips),'guard')end)
 if not ok then
  local back=pcall(function()restore();need(reload(),'rollback_failed');if current.mode=='managed'then guard_ensure(current.spec.ips)else guard_clear()end;clear_journal()end)
  if not back then error('rollback_failed',0)end
  error(type(res)=='string'and res or 'listener',0)
 end
 clear_journal();pcall(guard_ensure,p.ips);if current.gen and current.gen~=g then remove_leaf(current.gen)end
end
-- Dedicated TV leaf: exactly one non-RPC, root-only issuance purpose.
-- The TV listener must already be stopped; neither its service nor LuCI is
-- started, reloaded or modified by this signer. No user-supplied argument.
local TV='/etc/ponwrt-tv';local TVDIR=TV..'/tls';local TVJ=TV..'/tls-pending.json'
local TVHOST='tv.router.lan'
local function tvbase()
 if not F.lstat(TV)then need(F.mkdir(TV,'700'),'files')end
 need(stat(TV,'dir',700)or stat(TV,'dir',755),'files')
end
local function tvowner(p)
 need(dir(p),'tv_files')
 local m=J.parse(private(p..'/profile.json',1024))
 need(m and m.purpose=='ponwrt-tv-v1'and m.name==TVHOST and type(m.generation)=='string'and #m.generation==32 and m.generation:match('^[a-f0-9]+$'),'tv_files')
 need(stat(p..'/leaf.pem','reg',644,32768)and stat(p..'/key.pem','reg',600,8192),'tv_files')
 local entries=need(F.dir(p),'tv_files');local n=0
 for f in entries do need(f=='leaf.pem'or f=='key.pem'or f=='profile.json','tv_files');n=n+1 end
 need(n==3,'tv_files');return m
end
local function tvcheck(p,min_days)
 tvowner(p)
 ossl({'verify','-CAfile',CA,'-purpose','sslserver',p..'/leaf.pem'},5,'tv_cert')
 need(ossl({'x509','-in',p..'/leaf.pem','-pubkey','-noout'},5,'tv_cert')==ossl({'pkey','-in',p..'/key.pem','-pubout'},5,'tv_cert'),'tv_cert')
 local x=ossl({'x509','-in',p..'/leaf.pem','-noout','-ext','subjectAltName'},5,'tv_cert')
 local san=x:match('X509v3 Subject Alternative Name:%s*(.-)%s*$')
 need(san=='DNS:'..TVHOST,'tv_cert')
 ossl({'x509','-in',p..'/leaf.pem','-noout','-checkhost',TVHOST},5,'tv_cert')
 local text=ossl({'x509','-in',p..'/leaf.pem','-noout','-text'},5,'tv_cert')
 need(text:find('CA:FALSE',1,true)and text:find('TLS Web Server Authentication',1,true),'tv_cert')
 ossl({'x509','-in',p..'/leaf.pem','-noout','-checkend',tostring(min_days*86400)},5,'tv_expiry')
end
local function tvremove(p,stage)
 if not F.lstat(p)then return end
 if stage then need(dir(p),'tv_files')else tvowner(p)end
 -- Known generation-only data, never arbitrary recursive removal.
 for _,n in ipairs({'profile.json','key.pem','leaf.pem','extensions.cnf','server.csr'})do
  local f=p..'/'..n
  if F.lstat(f)then
   local mode=n=='leaf.pem'and 644 or 600
   if stage and n=='leaf.pem'then mode=nil end
   need(stat(f,'reg',mode,32768),'tv_files');need(F.unlink(f),'tv_files')
  end
 end
 need(F.rmdir(p),'tv_files')
end
local function tvrecover()
 if not F.lstat(TVJ)then return end
 local j=J.parse(private(TVJ,1024))
 need(j and type(j.old)=='boolean'and type(j.id)=='string'and #j.id==32 and j.id:match('^[a-f0-9]+$'),'tv_pending')
 local old,new=TV..'/tls-old-'..j.id,TV..'/tls-new-'..j.id
 if j.old then
  if F.lstat(old)then
   tvowner(old)
   if F.lstat(TVDIR)then need(tvowner(TVDIR).generation==j.id,'tv_pending');tvremove(TVDIR,false)end
   need(F.rename(old,TVDIR),'tv_pending')
  else
   need(F.lstat(TVDIR)and tvowner(TVDIR).generation~=j.id,'tv_pending')
  end
 else
  need(not F.lstat(old),'tv_pending')
  if F.lstat(TVDIR)then need(tvowner(TVDIR).generation==j.id,'tv_pending');tvremove(TVDIR,false)end
 end
 if F.lstat(new)then tvremove(new,true)end
 erase(TVJ);sync()
end
local function tv_lan()
 need(arg[2]==nil and require('nixio').getuid()==0,'permission')
 local p,mask=candidate();need(p.names[1]=='router.lan'and p.names[2]=='router','tv_name')
 need(mask and mask>=8 and mask<=30 and mask==math.floor(mask),'lan')
 local a,b,c,d=p.ips[1]:match('^(%d+)%.(%d+)%.(%d+)%.(%d+)$')
 a,b,c,d=tonumber(a),tonumber(b),tonumber(c),tonumber(d)
 local address=a*16777216+b*65536+c*256+d;local block=2^(32-mask)
 local n=math.floor(address/block)*block
 need(address~=n and address~=n+block-1,'lan')
 local cidr=string.format('%d.%d.%d.%d/%d',math.floor(n/16777216)%256,math.floor(n/65536)%256,math.floor(n/256)%256,n%256,mask)
 return {ok=true,addr=p.ips[1],mask=mask,cidr=cidr},p
end
local function tv_issue()
 need(arg[2]==nil and require('nixio').getuid()==0,'permission')
 need(trusted(),'time');need(freeport(8443),'port_in_use')
 local lan,p=tv_lan()
 tvbase();tvrecover();need(not F.lstat(PENDING),'pending')
 if dir(TVDIR)then
  local entries=need(F.dir(TVDIR),'tv_files')
  if not entries()then need(F.rmdir(TVDIR),'tv_files')end -- exact empty legacy dir only
 end
 local old_exists=F.lstat(TVDIR)~=nil
 if old_exists then tvowner(TVDIR)end -- refuse custom/unowned leaf/key
 create_ca() -- authorized by explicit TV enable; never touches uhttpd.
 if old_exists and pcall(tvcheck,TVDIR,30)then return true end
 local gen=id();local new=TV..'/tls-new-'..gen;local old=TV..'/tls-old-'..gen;ensure_dir(new)
 local ok,e=pcall(function()
  write(new..'/profile.json',J.stringify({purpose='ponwrt-tv-v1',name=TVHOST,generation=gen}))
  write(new..'/extensions.cnf','[server]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\nsubjectAltName=DNS:tv.router.lan\n')
  ossl({'req','-new','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes','-sha256','-subj','/CN='..TVHOST,'-keyout',new..'/key.pem','-out',new..'/server.csr'},8)
  ossl({'x509','-req','-in',new..'/server.csr','-CA',CA,'-CAkey',CAKEY,'-set_serial','0x'..id(),'-sha256','-days','365','-extfile',new..'/extensions.cnf','-extensions','server','-out',new..'/leaf.pem'},8)
  need(F.chmod(new..'/key.pem','600')and F.chmod(new..'/leaf.pem','644'),'files')
  erase(new..'/server.csr');erase(new..'/extensions.cnf');tvcheck(new,30)
  local actual,spec=tv_lan()
  need(trusted()and M.same(spec,p)and actual.cidr==lan.cidr and freeport(8443),'stale')
  write(TVJ,J.stringify({old=old_exists,id=gen}));sync()
  if old_exists then need(not F.lstat(old)and F.rename(TVDIR,old),'tv_pending')end
  need(not F.lstat(TVDIR)and F.rename(new,TVDIR),'tv_pending');sync();tvcheck(TVDIR,30)
  erase(TVJ);sync()
  if old_exists then pcall(tvremove,old,false)end
 end)
 if not ok then
  if F.lstat(TVJ)then pcall(tvrecover)elseif F.lstat(new)then pcall(tvremove,new,true)end
  error(e,0)
 end
 return true
end
local function operation(action,a)
 if action=='ca_public'then
  local p=safe_ca(nil,true)
  need(p:match('^%-%-%-%-%-BEGIN CERTIFICATE%-%-%-%-%-\n')and not p:find('PRIVATE KEY',1,true),'files')
  return {ok=true,pem=p,fingerprint=cert_meta(CA).fingerprint}
 end
 local current=profile()
 if action=='status'then
  local ok,p=pcall(candidate);local out={ok=true,mode=current.mode,reason=current.reason,time=trusted(),pending=F.lstat(PENDING)~=nil,clock=os.date('!%Y-%m-%d %H:%M:%S UTC')}
  if ok then out.candidate=p;out.eligible=M.http(current.config or{},p)else out.candidate_error=type(p)=='string'and p:match('^[a-z_]+$')and p or 'topology'end
  local ca_ok=pcall(safe_ca,nil,true)
  if ca_ok then
   local meta_ok,m=pcall(cert_meta,CA);if meta_ok then out.ca=m;out.ca_available=true end
   if trusted()then out.ca_renewable=openssl({'x509','-in',CA,'-checkend',tostring(366*86400),'-noout'})==0 end
  end
  if current.mode=='managed'then
   out.fault=stat(FAULT,'reg',600,128)and true or false
   out.profile=current.spec;out.changed=not(ok and M.same(current.spec,p));out.redirect=current.config.redirect_https=='1'
   local c,m=pcall(cert_meta,D..'/'..current.gen..'/server.crt');if c then out.leaf=m end
   c,m=pcall(guard_current);out.guard=c and M.cover(m,current.spec.ips)or false
   out.listener_ready=out.guard and not out.changed and stat(LISTENER,'reg',600,128)and F.readfile(LISTENER)==current.gen or false
   if trusted()then out.ca_renewable=openssl({'x509','-in',CA,'-checkend',tostring(366*86400),'-noout'})==0;out.leaf_due=openssl({'x509','-in',D..'/'..current.gen..'/server.crt','-checkend',tostring(30*86400),'-noout'})~=0 end
  end
  return out
 elseif action=='enable'or action=='renew'then
  need(a.accept==true,'consent');need(not F.lstat(PENDING),'pending');need(trusted(),'time')
  need((action=='enable'and current.mode=='available')or(action=='renew'and current.mode=='managed'),'custom')
  local p=candidate();need(M.http(current.config,p),'http')
  if action=='enable'then need(freeport(443),'port_in_use');create_ca()end
  local g=create_leaf(p)
  local ok,e=pcall(commit,current,g,p,current.mode=='managed'and M.same(current.spec,p)and current.config.redirect_https=='1')
  if not ok then if not F.lstat(PENDING)then remove_leaf(g)end;error(e,0)end
  pcall(erase,FAULT);return {ok=true}
 elseif action=='redirect'then
  need(a.accept==true and type(a.enable)=='boolean','consent');need(current.mode=='managed'and not F.lstat(PENDING),'custom')
  if not a.enable then
   -- Removing redirect never needs a correct clock or live HTTPS. Keep the
   -- exact HTTP listener and owned cert paths, with recovery journal.
   local n=new_config(current.raw,current.gen,current.spec,false,true)
   need(file(CONFIG,65536)==current.raw,'stale')
   journal(current.raw,n);replace(CONFIG,n);sync()
   if not reload()then pcall(restore);pcall(reload);error('rollback_failed',0)end
   clear_journal();return {ok=true}
  end
  need(trusted(),'time');local p=candidate();need(M.same(current.spec,p),'stale')
  leaf_check(current.gen,p,1);need(live(current.gen,p),'listener')
  pcall(erase,FAULT);commit(current,current.gen,p,true);return {ok=true}
 end
 error('method',0)
end
local function gate(redirect)
 local c=profile();need(c.mode=='managed','custom')
 need(M.cover(guard_current(),c.spec.ips),'guard')
 need(M.same(candidate(),c.spec),'topology')
 if redirect then need(trusted(),'time')end
 -- Validate the actual pair before adding -C/-K. A corrupted or empty
 -- managed leaf must never prevent the HTTP-only native instance starting.
 leaf_check(c.gen,c.spec,redirect and 0 or nil,not trusted())
 return true
end
local function boot()
 if F.lstat(D)then
  need(dir(D),'files');if restore()then clear_journal()end
  local c=profile();if c.mode=='managed'then guard_ensure(c.spec.ips)end
 end;return true
end
local function tick()
 if F.lstat(PENDING) then
  pcall(function()
   restore();local restored=profile()
   if restored.mode=='managed'then guard_ensure(restored.spec.ips)end
   need(reload(),'rollback_failed')
   if restored.mode=='available'then guard_clear()end
   clear_journal()
  end)
  return
 end
 local function flag(v)
  -- Failure to withdraw a listener must not suppress future attempts.
  -- If native reload fails, use the native restart path (same safe gate)
  -- and mark a retry if it also fails. The guardian tries again next tick.
  if F.readfile(FAULT)~=v then
   pcall(replace,FAULT,v)
   local ok=reload()
   if not ok then ok=exec({'/etc/init.d/uhttpd','restart'},8)==0 end
   if not ok then pcall(replace,FAULT,v..'_retry')end
  end
 end
 local c=profile()
 if c.mode~='managed'then
  if c.mode=='broken'then flag('broken')end
  return
 end
 local guard=pcall(guard_ensure,c.spec.ips)
 if not guard then flag('guard');return end
 local ok,p=pcall(candidate)
 if not ok then flag('topology');return end
 local changed=not M.same(c.spec,p)
 if changed then flag('topology')end
 local fault=stat(FAULT,'reg',600,128)and F.readfile(FAULT)
 if fault then fault=fault:gsub('_retry$','')end
 if not changed and (fault=='guard'or fault=='broken'or fault=='topology')then pcall(erase,FAULT);fault=nil end
 if not changed and (not stat(LISTENER,'reg',600,128)or F.readfile(LISTENER)~=c.gen)then pcall(reload)end
 if not trusted()then
  if c.config.redirect_https=='1'and not changed and fault~='renewal'then flag('time')end
  return
 end
 if fault=='time'and not changed then pcall(erase,FAULT);fault=nil;pcall(reload)end
 local last=F.readfile(LAST)or '';local n=tonumber(last)
 if n and uptime()>=n and uptime()-n<(changed and 900 or 21600) then return end
 pcall(replace,LAST,tostring(uptime()))
 local due=openssl({'x509','-in',D..'/'..c.gen..'/server.crt','-checkend',tostring(30*86400),'-noout'})~=0
 if changed or due then
  local g
  local success=pcall(function()g=create_leaf(p);commit(c,g,p,not changed and c.config.redirect_https=='1' and not fault)end)
  if not success then if g and not F.lstat(PENDING)then remove_leaf(g)end;flag('renewal')
  else pcall(erase,FAULT)end
 elseif c.config.redirect_https=='1' and not fault then pcall(reload)end
end
local action=arg[1]
if action=='start-check'or action=='redirect-check'then
 local ok=pcall(function()
  need(not(action=='redirect-check'and F.lstat(FAULT)),'fault');gate(action=='redirect-check')
  if action=='start-check'then local c=profile();replace(LISTENER,c.gen)end
 end)
 if not ok and action=='start-check'then pcall(erase,LISTENER)end
 os.exit(ok and 0 or 1)
elseif action=='tv-check-lan'then
 local ok,result=pcall(tv_lan)
 if ok then print(J.stringify(result))end
 os.exit(ok and 0 or 1)
elseif action=='tv-issue'then
 local ok,e=pcall(tv_issue)
 if not ok then io.stderr:write('TV certificate issuance blocked: '..(type(e)=='string'and e:match('^[a-z_]+$')and e or 'internal')..'\n')end
 os.exit(ok and 0 or 1)
elseif action=='boot'or action=='tick'then
 local ok=pcall(action=='boot'and boot or tick);os.exit(ok and 0 or 1)
end
local rpc_spec={status={},ca_public={},enable={accept=true},renew={accept=true},redirect={enable=true,accept=true}}
local ok,r=pcall(function()local s=io.read(1025)or'{}';need(#s<=1024,'invalid');local a=J.parse(s);need(require('luci.ponwrt_rpc').clean(a,rpc_spec[action]),'invalid');return operation(action,a)end)
local e=not ok and tostring(r)or ''
print(J.stringify(ok and r or {ok=false,error=e:match('^[a-z_]+$')and e or 'internal'}))
