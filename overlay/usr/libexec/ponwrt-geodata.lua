#!/usr/bin/lua5.1
-- Administrator-only, manual, digest-verified MetaCubeX pair update.
local N,F,J,U=require('nixio'),require('nixio.fs'),require('luci.jsonc'),require('uci')
local D='/etc/ponwrt-geodata'
local P='/usr/local/share/dae'
local T='/tmp/ponwrt-geodata'
local base='/usr/share/v2ray/'
local meta='/usr/share/ponwrt/geodata/'
local official='https://github.com/MetaCubeX/meta-rules-dat/releases/download/latest/'
local rawbase='https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/'
local commits='https://github.com/MetaCubeX/meta-rules-dat/commits/release.atom'
local kinds={'geoip','geosite'}
local max=32*1024*1024
local function need(v,e)if not v then error(e,0)end return v end
local function nonwritable(mode)
 return mode%10%4<2 and math.floor(mode/10)%10%4<2
end
local function safe_dir(path,create,private)
 local p=''
 for part in path:gmatch('[^/]+')do
  p=p..'/'..part
  local s=F.lstat(p)
  if not s and create then need(F.mkdir(p,private and p==path and '700' or '755'),'storage');s=F.lstat(p)end
  need(s and s.type=='dir' and s.uid==0 and (p=='/tmp' or nonwritable(s.modedec)),'storage')
 end
 if private then need(F.lstat(path).modedec==700,'storage')end
end
local function regular(path,limit)
 local s=F.lstat(path);return s and s.type=='reg' and s.uid==0 and s.nlink==1 and s.size>0 and s.size<=limit and nonwritable(s.modedec) and s or nil
end
local function readjson(p)
 if not regular(p,4096)then return nil end
 local ok,x=pcall(J.parse,F.readfile(p));return ok and type(x)=='table' and x or nil
end
local function writejson(p,value,id)
 local tmp=p..'.next-'..id;need(not F.lstat(tmp),'storage')
 local ok=F.writefile(tmp,J.stringify(value)) and F.chmod(tmp,'600') and F.rename(tmp,p)
 if not ok then F.unlink(tmp)end
 need(ok,'storage')
end
local function exec(argv,secs)
 local cmd={'/usr/bin/timeout','-k','1',tostring(secs)}
 for _,v in ipairs(argv)do cmd[#cmd+1]=v end
 local out,n={},0
 local r=require('luci.sys').process.exec(cmd,function(s)if n<4096 then local z=s:sub(1,4096-n);out[#out+1]=z;n=n+#z end end,function()end,false)
 return r.code,table.concat(out)
end
local function digest(p)
 local rc,out=exec({'/usr/bin/sha256sum',p},15)
 local h=out:match('^([0-9a-f]+)%s')
 return rc==0 and h and #h==64 and h or nil
end
local function config()
 local p=U.cursor():get('dae','config','config_file') or '/etc/dae/config.dae'
 need(type(p)=='string' and #p<=256 and p:match('^/etc/dae/[%w_/%-]+%.dae$'),'config')
 local d=p:match('^(.+)/[^/]+$');safe_dir(d,false)
 need(regular(p,524288),'config')
 return p,d
end
local function pointer()
 local s=F.lstat(P)
 if not s then return nil end
 if not pcall(safe_dir,'/usr/local/share',false) then return false end
 if s.type~='lnk' or s.uid~=0 then return false end
 local p=F.readlink(P)
 if type(p)~='string' or not p:match('^/etc/ponwrt%-geodata/gen%-%w+$')then return false end
 local ok=pcall(safe_dir,p,false,true);return ok and p or false
end
local function installed(kind,checkhash)
 local f=kind..'.dat';local p,d=config()
 -- Native search order: configured file directory, XDG data home, then
 -- /usr/local/share/dae and /usr/share/dae. Do not overwrite custom files.
 for _,path in ipairs({d..'/'..f,'/root/.local/share/dae/'..f})do
  if F.lstat(path)then local s=F.lstat(path);return {source='custom',date=s.mtime,updatable=false}end
 end
 local gen=pointer()
 if gen==false then
  local s=F.stat(P..'/'..f)
  return {source='custom',date=s and s.mtime or nil,updatable=false}
 end
 local path=gen and gen..'/'..f or base..f
 local s=regular(path,max)
 if not s then return {source='missing',updatable=not gen} end
 local m=readjson(gen and gen..'/'..kind..'.json' or meta..kind..'.json')
 local trusted=m and m.source=='MetaCubeX' and (type(m.date)=='number' or type(m.date)=='string') and m.size==s.size and type(m.sha256)=='string' and #m.sha256==64 and m.sha256:match('^[0-9a-f]+$')~=nil
 if trusted and checkhash then trusted=digest(path)==m.sha256 end
 return {source=trusted and 'MetaCubeX' or ((gen or m) and 'custom' or 'system'),date=trusted and m.date or s.mtime,updatable=(not gen and not m) or trusted==true,sha256=trusted and m.sha256 or nil}
end
local function status()
 local ok,a=pcall(installed,'geoip',false);local ok2,b=pcall(installed,'geosite',false)
 local job=pcall(safe_dir,T,false,true) and readjson(T..'/job.json') or nil
 if job and (type(job.id)~='string' or not job.id:match('^%d+$') or not ({running=true,done=true,unchanged=true,error=true})[job.state] or type(job.time)~='number')then job=nil end
 if job and job.state=='running' and type(job.time)=='number' and os.time()-job.time>600 then job.state='error';job.error='timeout' end
 return {ok=ok and ok2,geoip=ok and a or nil,geosite=ok2 and b or nil,job=job}
end
local function release_data(s)
 -- Official, bounded GitHub release-branch Atom response. Only a fixed
 -- 40-hex commit and RFC3339 date are accepted; no remote URL is executed.
 if type(s)~='string' or not s:find('<id>tag:github.com,2008:/MetaCubeX/meta%-rules%-dat/commits/release</id>')then return nil end
 local entry=s:match('<entry>(.-)</entry>')
 if not entry then return nil end
 local commit=entry:match('<id>tag:github.com,2008:Grit::Commit/([0-9a-f]+)</id>')
 local date=entry:match('<updated>(%d%d%d%d%-%d%d%-%d%dT%d%d:%d%d:%d%dZ)</updated>')
 if commit and #commit==40 and date then return commit,date end
end
local function running(conf)
 local b=need(require('ubus').connect(),'service');local r,e=b:call('service','list',{name='dae'});b:close()
 need(not e and type(r)=='table','service')
 local pid
 for _,x in pairs((r.dae or {}).instances or {}) do
  if x.running==true then
   local c=x.command or {};need(not pid and type(x.pid)=='number' and x.pid>1 and #c==4 and c[1]=='/usr/bin/dae' and c[2]=='run' and c[3]=='--config' and c[4]==conf,'service')
   pid=x.pid
  end
 end
 return pid
end
local function restart(conf,confsha)
 need(config()==conf and digest(conf)==confsha,'stale')
 need(exec({'/etc/init.d/dae','stop'},15)==0,'service')
 for i=1,5 do if not running(conf)then break end;exec({'/bin/sleep','1'},2)end
 need(not running(conf),'service');need(config()==conf and digest(conf)==confsha,'stale')
 need(exec({'/etc/init.d/dae','start'},45)==0,'service')
 for i=1,12 do
  local pid=running(conf)
  if pid then exec({'/bin/sleep','2'},3);if running(conf)==pid then return end end
  exec({'/bin/sleep','1'},2)
 end
 error('service',0)
end
local function worker(id)
 local temp,activated,link
 local function job(state,error_,restarted)
  writejson(T..'/job.json',{id=id,state=state,error=error_,restarted=restarted,time=os.time()},id)
 end
 local ok,e=pcall(function()
  safe_dir(T,false,true);job('running')
  local conf=config();local old={geoip=installed('geoip',true),geosite=installed('geosite',true)}
  need(old.geoip.updatable and old.geosite.updatable,'custom')
  local confsha=need(digest(conf),'config');local previous_pid=running(conf)
  safe_dir(D,true,true);safe_dir('/usr/local/share',true)
  local previous=pointer();need(previous~=false,'custom')
  local rc,out=exec({'/bin/mktemp','-d',D..'/gen-XXXXXX'},5)
  temp=out:match('^(/etc/ponwrt%-geodata/gen%-%w+)%s*$');need(rc==0 and temp,'storage')
  safe_dir(temp,false,true)
  local function download(url,path,limit,time)
   local code=exec({'/usr/bin/curl','--disable','--proto','=https','--proto-redir','=https','--max-redirs','4','--fail','--silent','--show-error','--location','--connect-timeout','8','--max-time',tostring(time),'--max-filesize',tostring(limit),'--output',path,url},time+2)
   need(code==0 and regular(path,limit),'download')
  end
  local feed=temp..'/release.atom';download(commits,feed,262144,20)
  local commit,date=release_data(F.readfile(feed));need(commit and date,'release')
  local hashes={}
  for _,kind in ipairs(kinds)do
   local checksum=temp..'/'..kind..'.sha256sum';local filename=kind..'.dat'
   download(official..filename..'.sha256sum',checksum,1024,20)
   local h=F.readfile(checksum):match('^([0-9a-f]+)%s+'..kind..'%.dat%s*$')
   need(h and #h==64,'checksum');hashes[kind]=h
  end
  if old.geoip.sha256==hashes.geoip and old.geosite.sha256==hashes.geosite then job('unchanged');return end
  for _,kind in ipairs(kinds)do
   local filename=kind..'.dat';local asset=temp..'/'..filename
   -- Both assets MUST originate from the same immutable branch commit.
   -- During an upstream latest-release publication race, fail on mismatch.
   download(rawbase..commit..'/'..filename,asset,max,70)
   need(digest(asset)==hashes[kind],'checksum')
   need(F.chmod(asset,'644'),'storage')
   local s=need(regular(asset,max),'storage')
   need(F.writefile(temp..'/'..kind..'.json',J.stringify({source='MetaCubeX',date=date,commit=commit,size=s.size,sha256=hashes[kind]})) and F.chmod(temp..'/'..kind..'.json','600'),'storage')
  end
  local probe=temp..'/probe.dae'
  need(F.writefile(probe,'global {\n log_level: info\n}\nrouting {\n dip(geoip:private,geoip:cn,geoip:us,geoip:cloudflare,geoip:google,geoip:telegram) -> direct\n domain(geosite:private,geosite:cn,geosite:geolocation-!cn,geosite:google,geosite:openai) -> direct\n fallback: must_direct\n}\n') and F.chmod(probe,'600'),'storage')
  local function validate(path)
   -- Official validator reuses runtime routing/DNS parsing and lowering.
   -- Never launch DAE or expose raw parser errors (may contain user data).
   local rc=exec({'/usr/bin/env','DAE_LOCATION_ASSET='..temp,'/usr/bin/dae','validate','-c',path},45)
   need(rc==0,'validate')
  end
  validate(probe);validate(conf)
  -- Narrow pre-activation check: current configuration has not changed,
  -- and no customized dataset or changed generation appeared during download.
  need(config()==conf and digest(conf)==confsha and pointer()==previous,'stale')
  for _,kind in ipairs(kinds)do local fresh=installed(kind,true);need(fresh.updatable and fresh.sha256==old[kind].sha256,'stale')end
  for _,f in ipairs({'release.atom','geoip.sha256sum','geosite.sha256sum','probe.dae'})do F.unlink(temp..'/'..f)end
  -- One atomic symlink rename activates BOTH new files. No in-place write,
  -- no pair of separate renames, no changes to package-owned data files.
  need(exec({'/bin/sync'},20)==0,'storage')
  link=P..'.next-'..id;need(not F.lstat(link) and F.symlink(temp,link),'storage')
  need(pointer()==previous and running(conf)==previous_pid,'stale');need(F.rename(link,P),'storage');activated=true;link=nil
  if previous_pid then
   local restarted=pcall(restart,conf,confsha)
   if not restarted then
    -- Restore the complete old generation before restarting with old data.
    -- Never retire either pair if rollback of the pointer itself fails.
    local restored=pcall(function()
     need(pointer()==temp,'stale')
     if previous then
      local rollback=P..'.rollback-'..id;need(not F.lstat(rollback) and F.symlink(previous,rollback),'storage');need(F.rename(rollback,P),'storage')
     else need(F.unlink(P),'storage') end
     activated=false;need(exec({'/bin/sync'},20)==0,'storage')
     restart(conf,confsha)
    end)
    error(restored and 'service' or 'rollback',0)
   end
  end
  local durable=exec({'/bin/sync'},20)==0
  -- Retire only our previous generation's known files after activation;
  -- an unexpected other file is never deleted.
  if previous and durable then
   for _,k in ipairs(kinds)do F.unlink(previous..'/'..k..'.dat');F.unlink(previous..'/'..k..'.json')end
   F.rmdir(previous)
  end
  job('done',nil,previous_pid~=nil)
 end)
 if link then F.unlink(link)end
 if temp and not activated then
  for _,f in ipairs({'release.atom','geoip.sha256sum','geosite.sha256sum','geoip.dat','geosite.dat','geoip.json','geosite.json','probe.dae'})do F.unlink(temp..'/'..f)end
  F.rmdir(temp)
 end
 if not ok then
  local allowed={storage=true,custom=true,config=true,download=true,checksum=true,validate=true,release=true,stale=true,service=true,rollback=true}
  pcall(job,'error',allowed[e] and e or 'update')
 end
end
if arg[1]=='worker'then
 local id=arg[2];if not id or not id:match('^%d+$')then os.exit(1)end
 worker(id);return
end
if arg[1]=='list'then print('{"status":{},"update":{"accept":true}}');return end
if arg[1]~='call'then os.exit(1)end
local method=arg[2]
if method=='status'then print(J.stringify(status()));return end
if method~='update'then os.exit(1)end
local ok,res=pcall(function()
 local raw=need(io.read(1025),'invalid');need(#raw<=1024,'invalid')
 local a=J.parse(raw);need(type(a)=='table' and a.accept==true,'invalid')
 for k,v in pairs(a)do need(k=='accept' or (k=='ubus_rpc_session' and type(v)=='string' and #v==32 and v:match('^%x+$')),'invalid')end
 need(installed('geoip',true).updatable and installed('geosite',true).updatable,'custom')
 safe_dir(T,true,true)
 local job=status().job;need(not job or job.state~='running','busy')
 local pid=need(N.fork(),'worker')
 if pid==0 then
  N.setsid()
  local null=N.open('/dev/null','r+');if not null then os.exit(1)end
  N.dup(null,N.stdin);N.dup(null,N.stdout);N.dup(null,N.stderr)
  local id=tostring(N.getpid())
  N.exec('/usr/bin/flock','-n','-o','/var/lock/ponwrt-geodata.lock','/usr/bin/flock','-n','-o','/var/lock/ponwrt-dae-mutate.lock','/usr/bin/lua5.1','/usr/libexec/ponwrt-geodata.lua','worker',id)
  os.exit(1)
 end
 return {ok=true,id=tostring(pid)}
end)
print(J.stringify(ok and res or {ok=false,error=({custom='custom',config='config',storage='storage',invalid='invalid',busy='busy'})[res] or 'update'}))
