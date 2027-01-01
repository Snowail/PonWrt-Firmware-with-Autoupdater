#!/usr/bin/lua5.1
-- Fixed root-owned dashboard configuration. No path, hostname, port, raw
-- command or user-supplied secret is accepted by RPC.
local N=require('nixio')
local F,J,U,G=require('nixio.fs'),require('luci.jsonc'),require('uci'),require('luci.ponwrt_dae_guard')
local C='/etc/dae/config.dae';local D='/var/run/ponwrt-doona';local BEGIN='# PONWRT DOONA BEGIN';local END_='# PONWRT DOONA END'
local function need(v,e) if not v then error(e,0) end return v end
local function file(p,max,mode)
 local s=F.lstat(p);need(s and s.type=='reg' and s.uid==0 and s.nlink==1 and s.size<=max and (not mode or s.modedec==mode),'files');return need(F.readfile(p),'files')
end
local function dir(p)
 local s=F.lstat(p);if not s then need(F.mkdir(p,'700'),'files');s=F.lstat(p)end
 need(s and s.type=='dir' and s.uid==0 and s.modedec==700,'files')
end
local function exec(argv,secs)
 local cmd={'/usr/bin/timeout','-k','1',tostring(secs or 5)}
 for _,v in ipairs(argv)do cmd[#cmd+1]=v end
 local out,n={},0;local r=require('luci.sys').process.exec(cmd,function(s)if n<65536 then local z=s:sub(1,65536-n);out[#out+1]=z;n=n+#z end end,function()end,false)
 return r.code,table.concat(out)
end
local function token()
 local f=need(io.open('/dev/urandom','rb'),'random');local a=f:read(32);f:close();need(a and #a==32,'random');return (a:gsub('.',function(c)return string.format('%02x',c:byte())end))
end
local function block(t)
 return BEGIN..'\napi {\n  enabled: true\n  listen: \'127.0.0.1:9527\'\n  secret: \''..t..'\'\n  allow_anonymous_loopback: false\n  allowed_hosts: \'router.lan:9528,router:9528\'\n  allow_origins: \'https://router.lan:9528\'\n  config_write: false\n  ui: \'/usr/share/doona\'\n}\n'..END_..'\n'
end
local function config()
 local c=U.cursor();need(c:get('dae','config','config_file')==C,'custom')
 local x=F.lstat('/etc/dae');need(x and x.type=='dir' and x.uid==0 and (x.modedec==700 or x.modedec==750 or x.modedec==755),'files')
 local s=F.lstat(C);need(s and (s.modedec==600 or s.modedec==640),'files')
 local raw=file(C,524288);need(not raw:find('%z'),'files')
 local i,j=raw:find(BEGIN,1,true);local t,plain
 if i then
  local b=raw:sub(i);t=b:match("secret: '([0-9a-f]+)'")
  need(t and #t==64 and b==block(t),'custom')
  plain=raw:sub(1,i-1)
 else plain=raw end
 -- Fail closed on custom API/includes. A conservative refusal is safer than
 -- allowing a second source to override loopback, secret or config_write.
 local active=plain:gsub('[^\r\n]+',function(l)return l:match('^%s*#') and '' or l end)
 need(not active:find('%f[%w_]api%f[^%w_]') and not active:find('%f[%w_]include%f[^%w_]') and not plain:find(END_,1,true),'custom')
 need(G.check(plain),'smartdns')
 return raw,plain,t
end
local function change(raw,new)
 local p=C..'.ponwrt-doona-'..token()..'.dae'
 need(not F.lstat(p),'files');need(F.writefile(p,new) and F.chmod(p,'600'),'files')
 local ok,err=pcall(function()
  need(G.check(new),'smartdns');need(exec({'/usr/bin/dae','validate','-c',p},15)==0,'validate')
  need(file(C,524288)==raw,'stale');need(F.rename(p,C),'files')
 end);if F.lstat(p)then F.unlink(p)end;if not ok then error(err,0)end
end
local function running(name)
 local b=need(require('ubus').connect(),'service');local r,e=b:call('service','list',{name=name});b:close()
 need(not e and type(r)=='table','service')
 for _,x in pairs((r[name] or {}).instances or {})do if x.running==true then return true end end
 return false
end
local function dae_running()return running('dae')end
local function enabled(v)return v=='1' or v=='on' or v=='true' or v=='yes' or v=='enabled'end
local function peer_conflict()
 return running('honk') or enabled(U.cursor():get('honk','config','enabled'))
end
local function selected()
 local path=U.cursor():get('dae','config','config_file')
 need(type(path)=='string' and path:match('^/etc/dae/[%w_/%-]+%.dae$') and not path:find('//',1,true),'custom')
 local st=F.lstat(path);need(st and (st.modedec==600 or st.modedec==640),'files')
 return path,file(path,524288)
end
-- Match immutable prior stock bytes (SHA256 d142f036… and 7a330847…).
local OLD={
[ [=[# PonWrt safe starting point. DAE stays disabled on installation.
# Add your own LAN/WAN interface selection, upstreams and nodes before enabling.
global {
  tproxy_port: 12345
  tproxy_port_protect: true
  auto_config_kernel_parameter: false
  disable_waiting_network: true
  pprof_port: 0
}
routing {
  fallback: direct
}
]=] ]=true,
[ [=[# PonWrt safe starting point. DAE stays disabled on installation.
# Add your own LAN/WAN interface selection, upstreams and nodes before enabling.
global {
  tproxy_port: 12345
  tproxy_port_protect: true
  auto_config_kernel_parameter: false
  disable_waiting_network: true
  pprof_port: 0
}
routing {
  pname(smartdns) -> must_direct
  fallback: direct
}
]=] ]=true,
}
local function old_stock(raw)return OLD[raw]==true end
local function repair()
 local path,raw=selected();need(path==C and old_stock(raw),'custom')
 need(not dae_running() and not enabled(U.cursor():get('dae','config','enabled')),'stop_dae')
 local fresh=file('/usr/share/ponwrt/dae-default.dae',524288)
 need(G.check(fresh),'smartdns')
 local backup=C..'.ponwrt-stock-backup'
 if F.lstat(backup) then need(file(backup,1024,600)==raw,'files')
 else need(F.writefile(backup,raw) and F.chmod(backup,'600'),'files') end
 change(raw,fresh);return {ok=true}
end
local function start_dae()
 need(U.cursor():get('network','pwiptvb')~='interface','iptv')
 need(not dae_running(),'already_running');need(not peer_conflict(),'peer')
 local path,raw=selected();need(G.check(raw),'smartdns')
 need(exec({'/usr/bin/dae','validate','-c',path},15)==0,'validate')
 need(file(path,524288)==raw,'stale')
 local rc=exec({'/etc/init.d/dae','start'},15)
 if rc~=0 then if dae_running() then exec({'/etc/init.d/dae','stop'},10)end;error('service',0)end
 -- Wait for procd to report a stable running instance, including startup failures.
 for i=1,12 do if dae_running() then exec({'/bin/sleep','2'},3);if dae_running()then return {ok=true,running=true}end end;exec({'/bin/sleep','1'},2)end
 exec({'/etc/init.d/dae','stop'},10);error('service',0)
end
local function stop_dae()
 if not dae_running() then return {ok=true,running=false}end
 need(exec({'/etc/init.d/dae','stop'},10)==0 and not dae_running(),'service');return {ok=true,running=false}
end
local function tls()
 -- read-only existing management trust gate: current trusted time, verified
 -- private key/cert, exact native br-lan topology and live firewall guard.
 need(exec({'/usr/libexec/ponwrt-tls-control','redirect-check'},8)==0,'https')
 local rc,raw=exec({'/usr/libexec/ponwrt-tls-control','tv-check-lan'},8)
 need(rc==0,'lan');local a=J.parse(raw);need(a and a.ok and type(a.addr)=='string' and a.addr:match('^%d+%.%d+%.%d+%.%d+$') and type(a.cidr)=='string' and a.cidr:match('^%d+%.%d+%.%d+%.%d+/%d+$'),'lan')
 local u=U.cursor();local cert=u:get('uhttpd','main','cert');local key=u:get('uhttpd','main','key')
 local g=type(cert)=='string' and cert:match('^/etc/ponwrt%-tls/(leaf%-%x+)/server%.crt$')
 need(g and #g==37 and key=='/etc/ponwrt-tls/'..g..'/server.key','https')
 return a,cert,key
end
local function port_free(want)
 for _,p in ipairs({'/proc/net/tcp','/proc/net/tcp6'})do
  local f=io.open(p,'r');if f then for l in f:lines()do local port,state=l:match('^%s*%d+:%s+%x+:(%x+)%s+%x+:%x+%s+(%x+)');if port and tonumber(port,16)==want and state=='0A'then f:close();return false end end f:close()end
 end
 return true
end
local function put(p,s)
 if F.lstat(p)then file(p,32768,600);F.unlink(p)end
 need(F.writefile(p,s)and F.chmod(p,'600'),'files')
end
local function guard(a)
 local p=D..'/guard.nft'
 local text='destroy table inet ponwrt_doona\nadd table inet ponwrt_doona\nadd chain inet ponwrt_doona input { type filter hook input priority -10; policy accept; }\nadd rule inet ponwrt_doona input tcp dport 9528 iifname != { "br-lan", "lo" } drop\nadd rule inet ponwrt_doona input tcp dport 9528 iifname "br-lan" meta nfproto ipv6 drop\nadd rule inet ponwrt_doona input tcp dport 9528 iifname "br-lan" ip saddr != '..a.cidr..' drop\n'
 put(p,text);need(exec({'/usr/sbin/nft','-f',p},4)==0,'guard')
 local rc,s=exec({'/usr/sbin/nft','-nn','list','table','inet','ponwrt_doona'},4)
 need(rc==0 and s:find('iifname',1,true) and s:find('9528',1,true) and s:find(a.cidr,1,true) and s:find('drop',1,true),'guard')
end
local function prepare()
 dir(D);local _,_,t=config();need(t and dae_running(),'disabled');local a,cert,key=tls()
 -- Verify the running exact API with a root-only curl config file, not secret argv;
 -- deny any native runtime whose effective config resource says writable.
 local p=D..'/curl.conf';put(p,'header = "Authorization: Bearer '..t..'"\n')
 local rc,s=exec({'/usr/bin/curl','--disable','--noproxy','*','-fSs','--max-time','3','--config',p,'http://127.0.0.1:9527/api/v1/capabilities'},4);F.unlink(p)
 local caps=rc==0 and J.parse(s);need(caps and caps.resources and caps.resources.config and caps.resources.config.writable==false,'api')
 guard(a)
 put(D..'/address',a.addr)
 put(D..'/stunnel.conf','foreground = yes\npid =\nsyslog = yes\ndebug = 3\nsetuid = nobody\nsetgid = nogroup\nsslVersionMin = TLSv1.2\n[doona]\nclient = no\naccept = '..a.addr..':9528\nconnect = 127.0.0.1:9527\ncert = '..cert..'\nkey = '..key..'\n')
 return true
end
local function probe()
 local a=file(D..'/address',32,600);need(a:match('^%d+%.%d+%.%d+%.%d+$'),'lan')
 local rc,s=exec({'/usr/bin/curl','--disable','--noproxy','*','-fSs','--max-time','3','--cacert','/etc/ponwrt-tls/ca/ca.crt','--resolve','router.lan:9528:'..a,'https://router.lan:9528/api'},4)
 local v=rc==0 and J.parse(s);need(v and v.name=='daeuniverse/native' and v.auth and v.auth.mode=='token','api')
 return true
end
local INIT='/etc/init.d/ponwrt-doona'
local JOB='/tmp/ponwrt-doona-job'
local function job_status()
 local ok,v=pcall(function()
  local st=F.lstat(JOB);need(st and st.type=='dir' and st.uid==0 and st.modedec==700,'files')
  return J.parse(file(JOB..'/state',2048,600))
 end)
 if ok and type(v)=='table' and type(v.id)=='string' and v.id:match('^%d+$') and type(v.time)=='number' and ({running=true,done=true,error=true})[v.state]then
  if v.state=='running' and os.time()-v.time>180 then v.state='error';v.error='timeout' end;return v
 end
end
local function job_write(id,state,e)
 dir(JOB);local tmp=JOB..'/state-'..id;need(not F.lstat(tmp),'files')
 need(F.writefile(tmp,J.stringify({id=id,state=state,error=e,time=os.time()}))and F.chmod(tmp,'600')and F.rename(tmp,JOB..'/state'),'files')
end
local function auto_enabled() local rc=exec({INIT,'enabled'},5);return rc==0 end
local function set_auto(value)
 need(exec({INIT,value and 'enable' or 'disable'},5)==0 and auto_enabled()==value,'service')
end
local function restart_dae(expected)
 local path,raw=selected();need(path==C and raw==expected,'stale')
 -- Native procd stop/start, not an unverified hot reload. Preserve UCI autostart.
 stop_dae();local path,raw=selected();need(path==C and raw==expected,'stale');start_dae()
end
local function provision(raw,plain,t)
 tls();if t then return raw,false end
 need(port_free(9527) and port_free(9528),'port_in_use')
 local new=plain..(plain:sub(-1)=='\n' and '' or '\n')..block(token())
 change(raw,new)
 return new,true
end
local function panel_change(m,raw,plain,t)
 local old_auto=auto_enabled();local old_running=running('ponwrt-doona');local was_dae=dae_running()
 -- Existing managed API can be used without a DAE restart. Initial enable
 -- provisions a private API and restarts only if a running DAE requires it.
 if m=='runtime_start' then need(was_dae,'dae_off') end
 local new,changed=raw,false
 local ok,e=pcall(function()
  new,changed=provision(raw,plain,t)
  if changed and was_dae then restart_dae(new) end
  if m=='auto_enable' then set_auto(true)
  elseif m=='runtime_start' then
   -- Supervisor obtains its own preparation lock after this RPC returns.
   need(exec({INIT,'start'},8)==0,'service');for i=1,5 do if running('ponwrt-doona')then break end;exec({'/bin/sleep','1'},2)end;need(running('ponwrt-doona'),'service')
  else error('method',0)end
 end)
 if not ok then
  local recovered=pcall(function()
   if not old_running and running('ponwrt-doona')then need(exec({INIT,'stop'},8)==0,'service')end
   if auto_enabled()~=old_auto then set_auto(old_auto)end
   if changed then
    change(new,raw)
    if was_dae then restart_dae(raw) end
   end
  end)
  error(recovered and e or 'rollback',0)
 end
 return {ok=true}
end
local function operation(m,a)
 if m=='status'then
  local ok,_,_,t=pcall(config);local installed=F.stat('/usr/share/doona/index.html','type')=='reg' and F.stat('/usr/libexec/ponwrt-doona-stunnel','type')=='reg'
  local dae_active=dae_running();local guard_ok=false;local stock=false;local chosen,path,raw=pcall(selected);if chosen then guard_ok=G.check(raw)==true;stock=path==C and old_stock(raw)end
  local panel_running=running('ponwrt-doona');local auto=auto_enabled();local https=exec({'/usr/libexec/ponwrt-tls-control','redirect-check'},8)==0
  local ready=ok and t and dae_active and panel_running and https and F.lstat(D..'/ready')~=nil
  return {ok=true,installed=installed,configured=not not(ok and t),supported=ok,ready=not not ready,url=ready and 'https://router.lan:9528/ui/' or nil,running=dae_active,panel_running=panel_running,autostart=auto,https=https,guard_ok=guard_ok,stock=stock,peer_conflict=peer_conflict(),iptv_conflict=U.cursor():get('network','pwiptvb')=='interface',job=job_status()}
 end
 need(a.accept==true,'consent')
 if m=='service_start' then return start_dae() elseif m=='service_stop' then return stop_dae() elseif m=='repair' then return repair() end
 if m=='runtime_stop' then need(exec({INIT,'stop'},8)==0 and not running('ponwrt-doona'),'service');return {ok=true} elseif m=='auto_disable' then set_auto(false);return {ok=true} end
 local raw,plain,t=config()
 if m=='runtime_start' or m=='auto_enable' then return panel_change(m,raw,plain,t)end
 if m=='token'then need(t,'disabled');return {ok=true,token=t}end
 need(not dae_running(),'stop_dae')
 if m=='enable'then
  need(not t,'enabled');tls();need(port_free(9527) and port_free(9528),'port_in_use')
  local new=plain..(plain:sub(-1)=='\n' and '' or '\n')..block(token());change(raw,new)
  local ok=exec({'/etc/init.d/ponwrt-doona','enable'},5)==0 and exec({'/etc/init.d/ponwrt-doona','start'},5)==0
  if not ok then
   exec({'/etc/init.d/ponwrt-doona','stop'},5);exec({'/etc/init.d/ponwrt-doona','disable'},5)
   change(new,raw);error('service',0)
  end
 elseif m=='disable'then
  need(t,'disabled');need(exec({'/etc/init.d/ponwrt-doona','stop'},5)==0,'service');change(raw,plain)
  exec({'/etc/init.d/ponwrt-doona','disable'},5)
  exec({'/usr/sbin/nft','delete','table','inet','ponwrt_doona'},4)
 else error('method',0)end
 return {ok=true}
end
local m=arg[1]
local panel_methods={auto_enable=true,auto_disable=true,runtime_start=true,runtime_stop=true}
local function panel_worker(method,id)
 if not panel_methods[method] or not id or not id:match('^%d+$')then os.exit(1)end
 local ok,e=pcall(function()job_write(id,'running');operation(method,{accept=true});job_write(id,'done')end)
 if not ok then pcall(job_write,id,'error',type(e)=='string' and e:match('^[a-z_]+$') and e or 'failed')end
end
if m=='panel_worker'then panel_worker(arg[2],arg[3]);return end
local function launch_panel(method)
 dir(JOB);local job=job_status();need(not job or job.state~='running','busy')
 local pid=need(N.fork(),'worker')
 if pid==0 then
  N.setsid();local null=N.open('/dev/null','r+');if not null then os.exit(1)end
  N.dup(null,N.stdin);N.dup(null,N.stdout);N.dup(null,N.stderr)
  local id=tostring(N.getpid())
  -- Wait briefly for another short-lived operation; never overlap GeoData/DAE mutation.
  N.exec('/usr/bin/flock','-w','2','-o','/var/lock/ponwrt-dae-mutate.lock','/usr/bin/flock','-w','2','-o','/var/lock/ponwrt-doona-rpc.lock','/usr/bin/lua5.1','/usr/libexec/ponwrt-doona.lua','panel_worker',method,id)
  os.exit(1)
 end
 return {ok=true,id=tostring(pid)}
end
if m=='repair_default' then local ok,path,raw=pcall(selected);if ok and path==C and old_stock(raw) and not enabled(U.cursor():get('dae','config','enabled')) then os.exit(pcall(repair) and 0 or 1)end;os.exit(0)end
if m=='prepare'then os.exit(pcall(prepare)and 0 or 1)end
if m=='probe'then os.exit(pcall(probe)and 0 or 1)end
local ok,r=pcall(function()
 local raw=io.read(4097)or '{}';need(#raw<=4096,'invalid');local a=J.parse(raw);need(type(a)=='table','invalid')
 for k,v in pairs(a)do
  if k=='ubus_rpc_session' then need(type(v)=='string' and #v==32 and v:match('^%x+$'),'invalid')
  else need(m~='status' and k=='accept' and type(v)=='boolean','invalid')end
 end
 if panel_methods[m]then need(a.accept==true,'consent');return launch_panel(m)end
 return operation(m,a)
end)
print(J.stringify(ok and r or {ok=false,error=type(r)=='string' and r:match('^[a-z_]+$') and r or 'failed'}))
