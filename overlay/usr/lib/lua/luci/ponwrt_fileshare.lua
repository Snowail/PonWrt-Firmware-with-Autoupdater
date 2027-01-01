-- SPDX-License-Identifier: MIT
-- Narrow, local, read-only USB NAS controller. No shell interpolation, passwords
-- in process arguments, arbitrary paths, arbitrary UCI writes, formatting or
-- automatic removable-device mount. Native vsftpd and ksmbd own their daemons.
local J,F,N,U,B=require('luci.jsonc'),require('nixio.fs'),require('nixio'),require('uci'),require('ubus')
local M={}
local CFG='ponwrt_fileshare'
local PERSIST='/etc/ponwrt-fileshare'
local DB=PERSIST..'/smb.db'
local ACCOUNT='ponwrtshare'
local FTP_USER='ponwrtftp'
local function proto(p)return p=='smb' or p=='ftp' end
local function dir(p)return '/tmp/ponwrt-share-'..p end
local function jail_path(p)return p=='ftp' and dir(p)..'-jail' or dir(p)..'/jail' end
local function binding(p)return jail_path(p)..'/data' end
local function table_name(p)return 'ponwrt_share_'..p end
local function service(p)return p=='smb' and 'ksmbd' or 'vsftpd' end
local function safe_path(p)return type(p)=='string' and #p<=53 and p:match('^/mnt/[A-Za-z0-9][A-Za-z0-9_.-]*$')~=nil end
local function safe_uuid(v)return type(v)=='string' and #v>=4 and #v<=64 and v:match('^[A-Fa-f0-9][A-Fa-f0-9%-]*[A-Fa-f0-9]$')~=nil end
local function safe_device(v)return type(v)=='string' and #v<=15 and v:match('^[A-Za-z0-9_][A-Za-z0-9_.-]*$')~=nil end
local function valid_password(v)return type(v)=='string' and #v>=8 and #v<=64 and v:match('^[%w!@#$%%&*_+%.%-]+$')~=nil and v:match('[A-Za-z]')~=nil and v:match('%d')~=nil end
local function legacy_shares(p)return {{name=p=='smb' and 'USB' or 'data',directory='',writable=false}} end
local function safe_component(v)return type(v)=='string' and #v<=48 and v:match('^[A-Za-z0-9][A-Za-z0-9_.%-]*$')~=nil end
function M.shares(p,v)
 if not proto(p) then return nil end
 if v==nil or v=='' then return legacy_shares(p) end
 if type(v)=='string' then
  if #v>2048 then return nil end
  local ok,x=pcall(J.parse,v);if not ok then return nil end;v=x
 end
 if type(v)~='table' or #v<1 or #v>8 then return nil end
 local n=0;for k in pairs(v) do if type(k)~='number' or k<1 or k>#v or k~=math.floor(k) then return nil end;n=n+1 end
 if n~=#v then return nil end
 local out,names,dirs={},{},{}
 for _,r in ipairs(v) do
  if type(r)~='table' or not safe_component(r.name) or #r.name>32 or type(r.directory)~='string' or #r.directory>120 or type(r.writable)~='boolean' then return nil end
  for k in pairs(r) do if k~='name' and k~='directory' and k~='writable' then return nil end end
  local name=r.name:lower()
  if names[name] or name=='global' or name=='homes' or name=='printers' then return nil end
  names[name]=true
  local d=r.directory
  if d~='' then
   if d:sub(1,1)=='/' or d:sub(-1)=='/' or d:find('//',1,true) then return nil end
   for part in d:gmatch('[^/]+') do if not safe_component(part) then return nil end end
  end
  -- Do not let a parent and descendant be exported under conflicting access
  -- policies. Case-fold as a conservative rule for FAT/exFAT.
  local folded=d:lower()
  for _,x in ipairs(dirs) do if x=='' or folded=='' or x==folded or x:sub(1,#folded+1)==folded..'/' or folded:sub(1,#x+1)==x..'/' then return nil end end
  dirs[#dirs+1]=folded
  out[#out+1]={name=r.name,directory=d,writable=r.writable}
 end
 return out
end
local function any_write(shares)for _,r in ipairs(shares or {}) do if r.writable then return true end end;return false end
local function share_target(p,r)
 -- Maintain the exact old private mountpoint for the legacy root share.
 if p=='smb' and r.name=='USB' and r.directory=='' then return binding(p) end
 return jail_path(p)..'/'..r.name
end
local function volume(p)return dir(p)..'/volume' end
local function share_root(r)return r.directory=='' and '/' or '/'..r.directory end
local function request_shares(p,r)return r and M.shares(p,r.shares) or nil end
local function eq(a,b)return type(a)=='string' and type(b)=='string' and a:lower()==b:lower() end
local function rows(v)return type(v)=='table' and v or {} end
local function exists(p)return F.lstat(p)~=nil end
local function read(p,n)
 local f=io.open(p,'r');if not f then return nil end
 local s=f:read(n+1);f:close();if not s or #s>n then return nil end;return s
end
local function private(p,kind)
 local s=F.lstat(p)
 return s and s.type==kind and s.uid==0 and tonumber(s.modedec)==(kind=='dir' and 700 or 600) and (kind=='dir' or s.nlink==1)
end
local function safe_write(p,data)
 if exists(p) and not private(p,'reg') then return false end
 return F.writefile(p,data)~=nil and F.chmod(p,'600') and private(p,'reg')
end
-- The runtime parent remains 0700. The chroot directories must be
-- traversable after vsftpd drops privileges, irrespective of the strict
-- process umask. Never broaden the private parent or state files.
local function jail_dir(p)
 if not F.mkdir(p,'755') or not F.chmod(p,'755') then return false end
 local s=F.lstat(p)
 return s and s.type=='dir' and s.uid==0 and tonumber(s.modedec)==755
end
local function read_json(p)
 if not private(p,'reg') then return nil end
 local raw=read(p,4096);if not raw then return nil end
 local ok,v=pcall(J.parse,raw);return ok and type(v)=='table' and v or nil
end
local STATE='/tmp/ponwrt-share-state'
local function state_dir()
 if not exists(STATE) then F.mkdir(STATE,'700') end
 return private(STATE,'dir')
end
local function last_path(p)return STATE..'/'..p..'.last' end
local function cancel_path(p)return STATE..'/'..p..'.cancel' end
local function request(p)return private(dir(p),'dir') and read_json(dir(p)..'/request.json') or nil end
local function state(p)return (private(dir(p),'dir') and read_json(dir(p)..'/status.json')) or (private(STATE,'dir') and read_json(last_path(p))) or {} end
local function write_status(p,phase,reason,req,lan,last)
 if last and not state_dir() then return false end
 if last and phase=='failed' and reason=='preflight' then
  local previous=read_json(last_path(p))
  if previous and previous.phase=='failed' and previous.reason and req and previous.path==req.path and previous.uuid==req.uuid then reason=previous.reason end
 end
 if not last and not private(dir(p),'dir') then return false end
 safe_write(last and last_path(p) or dir(p)..'/status.json',J.stringify({phase=phase,reason=reason,path=req and req.path,
  uuid=req and req.uuid,address=lan and lan.ip,username=p=='smb' and ACCOUNT or FTP_USER}))
end
local function ipnum(s)
 if type(s)~='string' then return nil end
 local a,b,c,d=s:match('^(%d+)%.(%d+)%.(%d+)%.(%d+)$')
 if not a then return nil end
 a,b,c,d=tonumber(a),tonumber(b),tonumber(c),tonumber(d)
 if math.max(a,b,c,d)>255 or not (a==10 or a==172 and b>=16 and b<=31 or a==192 and b==168) then return nil end
 if table.concat({a,b,c,d},'.')~=s then return nil end
 return a*16777216+b*65536+c*256+d
end
local function ipstr(v)return string.format('%d.%d.%d.%d',math.floor(v/16777216)%256,math.floor(v/65536)%256,math.floor(v/256)%256,v%256) end
local function list(v)
 if type(v)=='table' then return v end
 if type(v)=='string' then local t={};for x in v:gmatch('%S+') do t[#t+1]=x end;return t end
 return {}
end
function M.lan(st,zones,ifaces)
 if type(st)~='table' or type(zones)~='table' or type(ifaces)~='table' or st.up~=true or not safe_device(st.l3_device) or st.device~=st.l3_device then return nil end
 local dev=st.l3_device
 local addr=rows(st['ipv4-address'])
 if #addr~=1 then return nil end
 local a=addr[1]; local n=ipnum(a.address);local mask=tonumber(a.mask)
 if not n or not mask or mask<8 or mask>30 or mask~=math.floor(mask) then return nil end
 local block=2^(32-mask);local net=math.floor(n/block)*block
 if n==net or n==net+block-1 then return nil end
 for _,r in ipairs(rows(st.route)) do if tonumber(r.mask)==0 or r.target=='0.0.0.0' or r.target=='::' then return nil end end
 local seen=0
 for _,z in ipairs(rows(zones)) do
  local ns=list(z.network)
  if z.name=='lan' then
   if #ns~=1 or ns[1]~='lan' or #list(z.device)>0 or #list(z.subnet)>0 then return nil end
   seen=seen+1
  else
   for _,v in ipairs(ns) do if v=='lan' then return nil end end
   for _,v in ipairs(list(z.device)) do if v==dev or v:find('%+') or v:find('%*') then return nil end end
  end
 end
 if seen~=1 then return nil end
 local lan_seen=0
 for _,v in ipairs(rows(ifaces)) do
  if v.interface=='lan' then if v.device~=dev or v.l3_device~=dev then return nil end;lan_seen=lan_seen+1
  elseif v.l3_device==dev or v.device==dev then return nil end
 end
 if lan_seen~=1 then return nil end
 return {device=dev,ip=a.address,cidr=ipstr(net)..'/'..mask}
end
-- Pure selection proof over actual native RPC data. Only one direct /mnt
-- filesystem, unique UUID, no system, nested, bind or mapped-source aliases.
-- Our own *verified read-only* private bindings may coexist for both services.
local function known_bind(m,allow)
 if type(m)~='table' or type(m.target)~='string' or not allow then return false end
 for _,p in ipairs({'ftp','smb'}) do
  local target=m.target
  local name=target:match('^'..jail_path(p):gsub('%-','%%-')..'/([A-Za-z0-9_.%-]+)$')
  if name and safe_component(name) or target==volume(p) then
   local proof=allow(target,m)
   if m.readonly==true and proof or m.readonly==false and proof=='owned-rw' then return true end
  end
 end
 return false
end
function M.select(obs,path,uuid,identity,checkpath,allow)
 if not safe_path(path) or not safe_uuid(uuid) or not obs or not obs.lan then return nil,'lan-or-path' end
 if not checkpath(path) then return nil,'path' end
 local info=obs.info
 if type(info)~='table' or info.ok~=true or info.complete~=true or info.mounts_complete~=true or type(info.devices)~='table' or type(info.targets)~='table' or type(obs.blocks)~='table' then return nil,'storage-unavailable' end
 local meta,count=nil,0
 for _,b in pairs(obs.blocks) do if type(b)=='table' and safe_uuid(b.uuid) and eq(b.uuid,uuid) then meta=b;count=count+1 end end
 -- luci.getBlockDevices occasionally returns an incomplete set. If the
 -- complete storage inventory still proves the exact earlier mounted device,
 -- classify missing metadata as a transient read, not a changed disk.
 if count==0 and identity then
  for _,v in ipairs(info.devices) do
   if v.identity==identity then
    for _,m in ipairs(rows(v.mounts)) do
     if m.target==path and m.root=='/' then
      -- A positive contradictory UUID for the same device is a change.
      for _,b in pairs(obs.blocks) do
       if type(b)=='table' and b.dev==v.dev and safe_uuid(b.uuid) and not eq(b.uuid,uuid) then return nil,'uuid' end
      end
      return nil,'uuid-unavailable'
     end
    end
   end
  end
 end
 if count~=1 or not meta or type(meta.dev)~='string' or #meta.dev>69 or not meta.dev:match('^/dev/[%w][%w_.-]*$') then return nil,'uuid' end
 local d
 for _,v in ipairs(info.devices) do if v.dev==meta.dev then if d then return nil,'device' end; d=v end end
 if not d or type(d.identity)~='string' or not d.identity:match('^%d+:%d+$') or (identity and d.identity~=identity) then return nil,'device' end
 local direct,other,readonly=0,0,false
 for _,v in ipairs(rows(d.mounts)) do
  if v.target==path and v.root=='/' then direct=direct+1;readonly=v.readonly==true
  elseif not known_bind(v,allow) then other=other+1 end
 end
 if direct~=1 or other~=0 then return nil,'mount' end
 local matched=0
 for _,v in ipairs(info.targets) do
  if type(v.target)~='string' then return nil,'mount' end
  if v.target==path then
   if v.identity~=d.identity then return nil,'mount' end
   matched=matched+1
  elseif v.target:sub(1,#path+1)==path..'/' or path:sub(1,#v.target+1)==v.target..'/' then return nil,'mount' end
 end
 if matched~=1 then return nil,'mount' end
 return {path=path,uuid=meta.uuid,identity=d.identity,dev=d.dev,size=d.size,fs=meta.type,readonly=readonly}
end
local function real_data_path(p)
 local a,b=F.lstat('/mnt'),F.lstat(p)
 local mode=a and tonumber(a.modedec) or 777
 return a and a.type=='dir' and a.uid==0 and math.floor(mode/10)%10%4<2 and mode%10%4<2 and b and b.type=='dir' and F.realpath(p)==p
end
local run
local IP=require('luci.ip')
local function safe_ipv6(address,mask)
 if type(address)~='string' or #address>39 or not address:match('^[0-9A-Fa-f:]+$') or type(mask)~='number' or mask~=math.floor(mask) or mask<3 or mask>128 then return nil end
 local ok,v=pcall(IP.IPv6,address..'/'..mask)
 if not ok or not v then return nil end
 local host=tostring(v:host()):lower()
 local network=tostring(v:network()):lower()..'/'..mask
 local kind=host:match('^[23]') and 'global' or host:match('^f[cd]') and 'global' or host:match('^fe[89ab]') and 'link' or nil
 if not kind then return nil end
 -- A LAN link-local scope has a 64-bit on-link prefix.
 if kind=='link' and mask~=64 then return nil end
 return {host=host,prefix=network,kind=kind,mask=mask}
end
function M.ipv6_lan(st,dev,actual)
 if type(st)~='table' or not safe_device(dev) or type(actual)~='table' or #actual~=1 or actual[1].ifname~=dev or type(actual[1].addr_info)~='table' then return nil end
 local declared={}
 for _,a in ipairs(rows(st['ipv6-address'])) do
  if type(a)=='table' and a.valid~=0 then local v=safe_ipv6(a.address,a.mask);if v and v.kind=='global' then declared[v.host]=v.prefix end end
 end
 for _,a in ipairs(rows(st['ipv6-prefix-assignment'])) do
  if type(a)=='table' and type(a['local-address'])=='table' and a.valid~=0 then
   local prefix=safe_ipv6(a.address,a.mask)
   local local_=safe_ipv6(a['local-address'].address,a['local-address'].mask)
   if prefix and local_ and local_.kind=='global' and prefix.host==prefix.prefix:match('^(.-)/') and local_.prefix==prefix.prefix then declared[local_.host]=local_.prefix end
  end
 end
 local addresses,prefixes,seen={}, {},{}
 for _,a in ipairs(actual[1].addr_info) do
  if type(a)=='table' and a.family=='inet6' and not a.tentative and not a.dadfailed and a.valid_life_time~=0 then
   local v=safe_ipv6(a['local'],a.prefixlen)
   if v and a.scope==v.kind and (v.kind=='link' or declared[v.host]==v.prefix) then
    if not seen[v.host] then addresses[#addresses+1]=v.host;seen[v.host]=true end
    if not seen[v.prefix] then prefixes[#prefixes+1]=v.prefix;seen[v.prefix]=true end
   end
  end
 end
 if #addresses==0 or #addresses>16 then return nil end
 table.sort(addresses);table.sort(prefixes)
 return {addresses=addresses,prefixes=prefixes}
end
-- Don't grant any privilege by localStorage or user-supplied zone names.
local function observe()
 local c=B.connect();if not c then return nil end
 local ok,o=pcall(function()
  local st=c:call('network.interface.lan','status',{})
  local interfaces=c:call('network.interface','dump',{})
  local zones={};local u=U.cursor()
  if not u:load('firewall') then return nil end
  u:foreach('firewall','zone',function(z) zones[#zones+1]=z end)
  local lan_complete=type(st)=='table' and type(interfaces)=='table' and type(interfaces.interface)=='table'
  local lan=M.lan(st,zones,interfaces and interfaces.interface)
  local ipv6_complete=false
  if lan then
   local ok6,raw=run('/sbin/ip',{'-j','-6','addr','show','dev',lan.device},nil,16384)
   if ok6 then local decoded,actual=pcall(J.parse,raw);if decoded and type(actual)=='table' and #actual==1 and actual[1].ifname==lan.device and type(actual[1].addr_info)=='table' then ipv6_complete=true;lan.ipv6=M.ipv6_lan(st,lan.device,actual) end end
  end
  local info=c:call('ponwrt.storage','inventory',{})
  local blocks=c:call('luci','getBlockDevices',{})
  return {lan=lan,info=info,blocks=blocks,lan_complete=lan_complete,ipv6_complete=ipv6_complete}
 end)
 c:close();return ok and o or nil
end
local function bind_flags(path,identity,writable,root_path)
 local f=io.open('/proc/self/mountinfo','r');if not f then return false end
 local count,ok,n=0,false,0
 for l in f:lines() do
  n=n+1;if n>2048 or #l>8192 then f:close();return false end
  local id,root,target,opts=l:match('^%d+ %d+ (%d+:%d+) (%S+) (%S+) (%S+)')
  if target==path then
   count=count+1;local flags=','..opts..','
   ok=id==identity and root==(root_path or '/') and flags:find(writable and ',rw,' or ',ro,',1,true) and flags:find(',nosuid,',1,true) and flags:find(',nodev,',1,true) and flags:find(',noexec,',1,true) and flags:find(',nosymfollow,',1,true)
  end
 end
 f:close();return count==1 and not not ok
end
local function allow_bind(target,m)
 for _,p in ipairs({'ftp','smb'}) do
  local r=request(p);local shares=request_shares(p,r)
  if shares then
   -- The temporary volume bind is allowed only while its exact original
   -- identity and expected mount flags are verified.
   if target==volume(p) and (not m or m.root=='/' and m.readonly==r.readonly) then local ok=bind_flags(target,r.identity,not r.readonly,'/');return ok and (r.readonly and true or 'owned-rw') end
   for _,row in ipairs(shares) do
    if target==share_target(p,row) and (not m or m.root==share_root(row) and m.readonly==not row.writable) then
     local ok=bind_flags(target,r.identity,row.writable,share_root(row));return ok and (row.writable and 'owned-rw' or true)
    end
   end
  end
 end
 return false
end
local function choose(obs,path,uuid,identity)return M.select(obs,path,uuid,identity,real_data_path,allow_bind) end

-- Only incomplete reads qualify for a bounded retry. A confirmed LAN policy
-- or USB identity change is immediate, even if subsequent reads might recover.
function M.observation_check(p,x,r,lan,select)
 if not x or x.lan_complete==false then return 'lan-read',true end
 if not x.lan then return 'lan-changed',false end
 if p=='smb' and x.ipv6_complete==false then return 'lan-ipv6-read',true end
 if M.guard_config(p,x.lan)~=M.guard_config(p,lan) then return 'lan-changed',false end
 local y,err=select(x,r.path,r.uuid,r.identity)
 if not y then return err or 'storage-unavailable',(err=='storage-unavailable' or err=='uuid-unavailable') end
 if y.readonly~=r.readonly then return 'disk-mode-changed',false end
end
local function candidates(obs)
 local out={}
 if not obs or not obs.info or not obs.blocks then return out end
 for _,b in pairs(obs.blocks) do
  if type(b)=='table' and safe_uuid(b.uuid) then
   for _,d in ipairs(rows(obs.info.devices)) do if d.dev==b.dev then
    for _,m in ipairs(rows(d.mounts)) do
     if safe_path(m.target) then local x=choose(obs,m.target,b.uuid);if x then out[#out+1]=x end end
    end
   end end
  end
 end
 table.sort(out,function(a,b)return a.path<b.path end);return out
end
local function account_ok()
 local p=N.getpw(ACCOUNT);local s=N.getsp and N.getsp(ACCOUNT);local g=N.getgr(ACCOUNT);local locked=s and (s.pwdp or s.passwd)
 -- Dedicated service account has no OS password or shell; its SMB database
 -- is independent of /etc/shadow. Refuse a colliding real login account.
 if not (p and s and g and p.shell=='/bin/false' and p.uid>=32768 and p.uid<65534 and p.gid==g.gid and p.gid>=32768 and p.gid<65534 and
  (locked=='x' or locked=='!' or locked=='*' or locked=='!!') and not N.getpw(FTP_USER)) then return false end
 local groups=read('/etc/group',16384);if not groups then return false end
 for line in groups:gmatch('[^\n]+') do
  local name,members=line:match('^([^:]+):[^:]*:%d+:(.*)$')
  if not name then return false end
  for member in members:gmatch('[^,]+') do
   if name==ACCOUNT and member~=ACCOUNT or name~=ACCOUNT and member==ACCOUNT then return false end
  end
 end
 local passwd=read('/etc/passwd',65536);if not passwd then return false end
 for line in passwd:gmatch('[^\n]+') do
  local name,gid=line:match('^([^:]+):[^:]*:%d+:(%d+):')
  if not name or name~=ACCOUNT and tonumber(gid)==p.gid then return false end
 end
 return true
end
-- Native vsftpd changes to the locked guest user's real home first, then
-- local_root, and does both using guest credentials for local write access.
-- Keep the secret/control parent 0700; only the separate chroot is group-rx.
function M.ftp_home(path,fs,account,create)
 if not account or account.dir~='/var/empty' then return false end
 local st=fs.lstat(path)
 if not st then
  if not create or not fs.mkdir(path,'755') or not fs.chmod(path,'755') then return false end
  st=fs.lstat(path)
 end
 local real=fs.realpath(path)
 local mode=st and tonumber(st.modedec)
 if not st or st.type~='dir' or st.uid~=0 or not mode or math.floor(mode/10)%10%4>=2 or mode%10%4>=2 or mode%2~=1 then return false end
 if path=='/var/empty' and real~='/var/empty' and real~='/tmp/empty' then return false end
 local iter=fs.dir(path);if type(iter)~='function' then return false end
 return iter()==nil
end
function M.ftp_jail(path,fs,account,create)
 if not account or type(account.gid)~='number' or account.gid<32768 or account.gid>=65534 then return false end
 if create then
  if fs.lstat(path) or not fs.mkdir(path,'750') or not fs.chown(path,0,account.gid) or not fs.chmod(path,'750') then return false end
 end
 local st=fs.lstat(path)
 return st and st.type=='dir' and st.uid==0 and st.gid==account.gid and tonumber(st.modedec)==750 and fs.realpath(path)==path or false
end
local function ftp_home_ready(create)return M.ftp_home('/var/empty',F,N.getpw(ACCOUNT),create) end
local function ftp_jail_ready(create)return M.ftp_jail(jail_path('ftp'),F,N.getpw(ACCOUNT),create) end
local function provider(p)
 if p=='ftp' then return F.access('/usr/sbin/vsftpd','x') end
 local abi=read('/proc/sys/kernel/osrelease',128)
 abi=abi and abi:match('^([%w%.%-%+]+)%s*$')
 return abi and F.access('/usr/sbin/ksmbd.mountd','x') and (F.stat('/sys/module/ksmbd') or F.access('/lib/modules/'..abi..'/ksmbd.ko') or F.access('/lib/modules/'..abi..'/ksmbd.ko.zst'))
end
local function creds()
 if not private(PERSIST,'dir') or not private(DB,'reg') then return false end
 local v=read(DB,256)
 return v and v:match('^ponwrtshare:[A-Za-z0-9+/][A-Za-z0-9+/]+==\n$') and #v==#ACCOUNT+1+24+1 or false
end
local function saved(p)
 p=p or 'smb';local u=U.cursor();if not u:load(CFG) then return {} end
 return {path=u:get(CFG,p,'path'),uuid=u:get(CFG,p,'uuid'),autostart=p=='smb' and u:get(CFG,p,'autostart')=='1',shares=M.shares(p,u:get(CFG,p,'shares'))}
end
local function save_share(p,r,auto)
 local u=U.cursor();if not u:load(CFG) then return false end
 local section=u:get(CFG,p)
 if section==nil then
  -- Native libuci cursor has no LuCI model wrapper's section() method.
  if not u:set(CFG,p,'share') or u:get(CFG,p)~='share' then return false end
 elseif section~='share' then return false end
 if r then
  if not u:set(CFG,p,'path',r.path) or not u:set(CFG,p,'uuid',r.uuid) or not u:set(CFG,p,'shares',J.stringify(r.shares)) then return false end
 end
 return (p~='smb' or u:set(CFG,p,'autostart',auto and '1' or '0')) and u:commit(CFG)
end
local function save_smb(r,auto)return save_share('smb',r,auto) end
-- Fixed executable and fixed argv. Password bytes are written only into a
-- private pipe; subprocess stdout/stderr are never logged or returned to LuCI.
run=function(path,args,input,max)
 local ir,iw,or_,ow
 if input then ir,iw=N.pipe();if not ir then return false end end
 if max then or_,ow=N.pipe();if not or_ then if ir then ir:close();iw:close() end;return false end end
 local pid=N.fork()
 if pid==0 then
  local null=N.open('/dev/null','w+');if not null then os.exit(127) end
  N.dup(ir or null,N.stdin);N.dup(ow or null,N.stdout);N.dup(null,N.stderr)
  if ir then ir:close();iw:close() end
  if or_ then or_:close();ow:close() end
  null:close();N.exec(path,unpack(args or {}));os.exit(127)
 end
 if ir then ir:close() end;if ow then ow:close() end
 if not pid then if iw then iw:close() end;if or_ then or_:close() end;return false end
 if iw then iw:writeall(input);iw:close() end
 local out=''
 if or_ then out=or_:readall(max+1) or '';or_:close() end
 local _,_,code=N.waitpid(pid)
 if code~=0 or max and #out>max then return false end
 return true,out
end
-- Resolve only through a verified private nosymfollow bind. Create one missing
-- component at a time and check actual type/identity before using it.
-- The native helper grants only an exact root-owned directory without ACLs.
-- Run against the already verified private nosymfollow staging bind.
local function grant_directory(path,account)
 if not account or type(account.gid)~='number' then return false end
 return run('/usr/libexec/ponwrt-fileshare-grant',{path,tostring(account.gid)})
end
function M.prepare_directory(base,row,account,fs,may_create,write_check,grant)
 local current=base
 for part in row.directory:gmatch('[^/]+') do
  current=current..'/'..part
  local st=fs.lstat(current)
  if not st then
   if not may_create or not fs.mkdir(current,'755') then return nil,'directory-create' end
   st=fs.lstat(current)
   if not st or st.type~='dir' or fs.realpath(current)~=current then return nil,'directory-path' end
   -- Only a directory newly created for this share may change ownership.
   if current==base..'/'..row.directory and row.writable then
    fs.chown(current,account.uid,account.gid);fs.chmod(current,'750')
   else fs.chmod(current,'755') end
  end
  if not st or st.type~='dir' or fs.realpath(current)~=current then return nil,'directory-path' end
 end
 if row.writable and not write_check(current,account) then
  if not may_create or not grant or not grant(current,account) or not write_check(current,account) then return nil,'directory-permission' end
 end
 return current
end
local function writable_as(path,account)
 local st=F.lstat(path)
 if not st or st.type~='dir' or not account or not account.uid or not account.gid then return false end
  local pid=N.fork()
 if pid==0 then
  -- chdir while root, then evaluate the directory as the real service user.
  if not N.chdir(path) or not N.setgid(account.gid) or not N.setuid(account.uid) or N.getuid()~=account.uid then os.exit(1) end
  os.exit(F.access('.','rwx') and 0 or 1)
 elseif not pid then return false end
 local _,_,code=N.waitpid(pid);return code==0
end
-- The exact ksmbd-tools 3.5.7 DB format is username:base64(MD4(UTF-16LE)).
-- This protocol-specific NT hash is sensitive; store root:root 0600 only.
function M.nt_hash(v)
 if not valid_password(v) then return nil end
 local utf=v:gsub('.',function(c)return c..'\0' end)
 local ok,raw=run('/usr/bin/openssl',{'dgst','-md4','-binary','-provider','legacy'},utf,16)
 if not ok or #raw~=16 then return nil end
 local chars='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
 local out={}
 for i=1,#raw,3 do
  local a,b,c=raw:byte(i,i+2);local n=a*65536+(b or 0)*256+(c or 0)
  local function ch(v)return chars:sub(v+1,v+1) end
  out[#out+1]=ch(math.floor(n/262144))..ch(math.floor(n/4096)%64)..(b and ch(math.floor(n/64)%64) or '=')..(c and ch(n%64) or '=')
 end
 return table.concat(out)
end
local function save_hash(password)
 local h=M.nt_hash(password);if not h then return false end
 if not exists(PERSIST) and not F.mkdir(PERSIST,'700') then return false end
 if not private(PERSIST,'dir') or exists(DB) and not private(DB,'reg') or exists(DB..'.new') then return false end
 local tmp=DB..'.new'
 if not safe_write(tmp,ACCOUNT..':'..h..'\n') then F.unlink(tmp);return false end
 if not F.rename(tmp,DB) then F.unlink(tmp);return false end
 return creds()
end
function M.ftp_config(run_dir,lan,shares)
 local writable=any_write(shares)
 return table.concat({
  'listen=YES','listen_ipv6=NO','listen_address='..lan.ip,'listen_port=21','background=NO',
  'anonymous_enable=NO','local_enable=YES','guest_enable=YES','guest_username='..ACCOUNT,'nopriv_user=nobody',
  'userlist_enable=YES','userlist_deny=NO','userlist_file='..run_dir..'/users',
  'uci_config_name='..run_dir..'/auth','local_root='..run_dir..'-jail','secure_chroot_dir='..run_dir..'/empty',
  'chroot_local_user=YES','allow_writeable_chroot=NO','check_shell=NO','virtual_use_local_privs='..(writable and 'YES' or 'NO'),
  'write_enable='..(writable and 'YES' or 'NO'),'anon_upload_enable=NO','anon_mkdir_write_enable=NO','anon_other_write_enable=NO','anon_world_readable_only=YES',
  'download_enable=YES','dirlist_enable=YES','port_enable=NO','pasv_enable=YES','pasv_promiscuous=NO','port_promiscuous=NO',
  'pasv_address='..lan.ip,'pasv_min_port=50100','pasv_max_port=50115','connect_from_port_20=NO',
  'max_clients=8','max_per_ip=3','max_login_fails=3','idle_session_timeout=300','data_connection_timeout=120',
  'dirmessage_enable=NO','ls_recurse_enable=NO','xferlog_enable=NO','syslog_enable=NO','log_ftp_protocol=NO',
  'seccomp_sandbox=NO','use_localtime=YES',''},'\n')
end
function M.smb_config(run_dir,lan,shares)
 local lines={
  '[global]','netbios name = PONWRT','server string = PonWrt USB Storage','workgroup = WORKGROUP',
  'interfaces = '..lan.device,'bind interfaces only = yes','tcp port = 445','server min protocol = SMB3_00','server max protocol = SMB3_11',
  'server signing = mandatory','smb3 encryption = mandatory','map to guest = Never','restrict anonymous = 2','guest account = nobody',
  'max active sessions = 8','max open files = 1024','ipc timeout = 20','deadtime = 10','smb2 leases = no',
  'smb2 max read = 1M','smb2 max write = 1M','smb2 max trans = 1M',
 }
 for _,r in ipairs(shares or legacy_shares('smb')) do
  local target=r.name=='USB' and r.directory=='' and 'data' or r.name
  for _,line in ipairs({'['..r.name..']','path = '..run_dir..'/jail/'..target,'read only = '..(r.writable and 'no' or 'yes'),'guest ok = no','valid users = '..ACCOUNT,
   'force user = '..ACCOUNT,'force group = '..ACCOUNT,'browseable = yes','hide dot files = yes',''}) do lines[#lines+1]=line end
 end
 return table.concat(lines,'\n')
end
function M.guard_config(p,lan)
 local ports=p=='ftp' and '{ 21, 50100-50115 }' or '445'
 -- Only our own reserved service ports: do not alter fw4 WAN/LAN policy or
 -- add accepts/port-forwarding. Drop non-LAN ingress before fw4 accepts.
 local t='inet '..table_name(p);local c=t..' input'
 return 'create table '..t..'\nadd chain '..c..' { type filter hook input priority -10; policy accept; }\n'..
  -- First preserve replies to unrelated router-originated connections
  -- (passive FTP range may overlap ephemeral ports). This returns only from
  -- the dedicated guard; subsequent fw4 rules still apply.
  'add rule '..c..' ct state { established, related } ct direction reply tcp dport '..ports..' return\n'..
  'add rule '..c..' iifname != "'..lan.device..'" tcp dport '..ports..' drop\n'..
  ((p=='smb' and lan.ipv6) and
   ('add rule '..c..' ip6 daddr != { '..table.concat(lan.ipv6.addresses,', ')..' } tcp dport '..ports..' drop\n'..
    'add rule '..c..' ip6 saddr != { '..table.concat(lan.ipv6.prefixes,', ')..' } tcp dport '..ports..' drop\n') or
   'add rule '..c..' meta nfproto ipv6 tcp dport '..ports..' drop\n')..
  'add rule '..c..' ip daddr != '..lan.ip..' tcp dport '..ports..' drop\n'..
  'add rule '..c..' ip saddr != '..lan.cidr..' tcp dport '..ports..' drop\n'
end
local function table_read(p)
 local ok,s=run('/usr/sbin/nft',{'-s','list','table','inet',table_name(p)},nil,16384);return ok and s or nil
end
local function port_conflict(p)
 for _,filename in ipairs({'/proc/net/tcp','/proc/net/tcp6'}) do
  local f=io.open(filename,'r')
  if f then
   local n=0
   for l in f:lines() do
    n=n+1;if n>65536 then f:close();return nil end
    local x,st=l:match('^%s*%d+: %x+:(%x+) %x+:%x+ (%x+)')
    local port=x and tonumber(x,16)
    if st=='0A' and port and (p=='smb' and port==445 or p=='ftp' and (port==21 or port>=50100 and port<=50115)) then f:close();return true end
   end
   f:close()
  elseif filename=='/proc/net/tcp' then return nil end
 end
 return false
end
local function listener(p,lan)
 local port=p=='ftp' and '0015' or '01BD'
 local expected=nil
 if lan then local a,b,c,d=lan.ip:match('^(%d+)%.(%d+)%.(%d+)%.(%d+)$');expected=string.format('%02X%02X%02X%02X',tonumber(d),tonumber(c),tonumber(b),tonumber(a)) end
 local hit=false
 for _,filename in ipairs({'/proc/net/tcp','/proc/net/tcp6'}) do
  local f=io.open(filename,'r');if f then
   local n=0
   for l in f:lines() do
    n=n+1;if n>65536 then f:close();return nil end
    local a,x,s=l:match('^%s*%d+: (%x+):(%x+) %x+:%x+ (%x+)')
    if x==port and s=='0A' then
     if p=='ftp' and lan and a~=expected then f:close();return false end
     -- Native ksmbd transport_tcp.c:create_socket() explicitly clears
     -- sk_ipv6only before binding in6addr_any and listening on the LAN.
     -- This is its normal IPv4/IPv6 socket, not an arbitrary IPv6 listener.
     if not lan or filename=='/proc/net/tcp' and (p=='ftp' or a==expected or a=='00000000') or
       p=='smb' and filename=='/proc/net/tcp6' and a==string.rep('0',32) then hit=true end
    end
   end
   f:close()
  elseif filename=='/proc/net/tcp' then return nil end
 end
 return hit
end
local function fresh_dir(p)
 local d=dir(p)
 if exists(d) then return false end
 return F.mkdir(d,'700') and private(d,'dir')
end
local function remove_dir(p)
 local d=dir(p);local req=request(p);local shares=request_shares(p,req) or legacy_shares(p)
 -- Never recursive-rm: the data directory may still be a mounted USB disk.
 for _,f in ipairs({'auth','users','config','guard.nft','guard.txt','daemon.json','request.json','status.json','stop.request'}) do
  local q=d..'/'..f;if private(q,'reg') then F.unlink(q) end
 end
 for _,row in ipairs(shares) do F.rmdir(share_target(p,row)) end
 F.rmdir(volume(p));F.rmdir(jail_path(p));F.rmdir(d..'/jail/data');F.rmdir(d..'/jail');F.rmdir(d..'/empty');F.rmdir(d)
end
local function proc_info(pid)
 if type(pid)~='number' or pid<2 or pid>4194304 or pid~=math.floor(pid) then return nil end
 local tail=read('/proc/'..pid..'/stat',4096)
 tail=tail and tail:match('^%d+ %b()%s+(.*)$')
 if not tail then return nil end
 local a={};for x in tail:gmatch('%S+') do a[#a+1]=x end
 if #a<20 then return nil end
 return {state=a[1],pgrp=tonumber(a[3]),session=tonumber(a[4]),stamp=a[20],exe=F.realpath('/proc/'..pid..'/exe')}
end
local function daemon_exe(p)return p=='ftp' and '/usr/sbin/vsftpd' or '/usr/libexec/ksmbd.tools' end
local function same_daemon(p,m)
 if not m then return false end
 local x=proc_info(m.pid)
 return x and x.stamp==m.stamp and x.pgrp==m.pid and x.session==m.pid and x.exe==daemon_exe(p)
end
-- Recover only known root-owned state, never a process chosen by RPC input.
-- If ownership is ambiguous, leave protection/mount intact and report cleanup.
local function recover(p)
 local d=dir(p);local req=request(p)
 if not private(d,'dir') or not req then return false end
 local marker=read_json(d..'/daemon.json')
 local guard=private(d..'/guard.txt','reg') and read(d..'/guard.txt',16384) or nil
 local current=table_read(p)
 if p=='ftp' and private(d..'/auth','reg') then F.unlink(d..'/auth') end
 local owned=same_daemon(p,marker)
 if owned then
  N.kill(-marker.pid,N.const.SIGTERM);N.nanosleep(0,500000000)
  if same_daemon(p,marker) then N.kill(-marker.pid,N.const.SIGKILL) end
 end
 if owned and p=='smb' and listener(p)~=false and F.access('/sys/class/ksmbd-control/kill_server','w') then F.writefile('/sys/class/ksmbd-control/kill_server','hard\n') end
 for _=1,20 do if port_conflict(p)==false then break end;N.nanosleep(0,100000000) end
 if port_conflict(p)~=false or current and (not guard or current~=guard) then write_status(p,'cleanup','unverified-owner',req,nil);return false end
 -- Unmount only our exact recorded readonly bind; a tampered/unknown
 -- mountpoint is never unmounted or recursively removed.
 local f=io.open('/proc/self/mountinfo','r')
 if not f then return false end
 local shares=request_shares(p,req);if not shares then f:close();return false end
 local targets={[volume(p)]={writable=not req.readonly,root='/'}}
 for _,row in ipairs(shares) do targets[share_target(p,row)]={writable=row.writable,root=share_root(row)} end
 local found={}
 for l in f:lines() do
  local target=l:match('^%d+ %d+ %d+:%d+ %S+ (%S+)')
  if target and targets[target] then found[target]=true end
 end;f:close()
 for target in pairs(found) do local x=targets[target];if not bind_flags(target,req.identity,x.writable,x.root) or not run('/bin/umount',{target}) then write_status(p,'cleanup','bind',req,nil);return false end end
 if current and not run('/usr/sbin/nft',{'delete','table','inet',table_name(p)}) then write_status(p,'cleanup','guard',req,nil);return false end
 write_status(p,'off',nil,nil,nil,true);remove_dir(p)
 return true
end
local function running_named(name)
 local c=B.connect();if not c then return nil end
 local ok,t=pcall(c.call,c,'service','list',{name=name});c:close()
 if not ok or type(t)~='table' then return nil end
 local entry=t[name]
 if entry~=nil and (type(entry)~='table' or entry.instances~=nil and type(entry.instances)~='table') then return nil end
 for _,v in pairs(rows(entry and entry.instances)) do if type(v)=='table' and v.running==true then return true end end
 return false
end
local function running(p)return running_named(service(p)) end
-- Keep a distinct native provider's lifecycle out of our status/actions.
-- A listening socket alone identifies a conflict, not its owner.
local function smb_conflict(samba,live,owned,port,installed)
 if samba==true then return 'samba-running' end
 if live==true and not owned then return 'external-ksmbd' end
 if port==true and not owned then return 'smb-port-in-use' end
 if not owned and (live==nil or port==nil or installed and samba==nil) then return 'smb-status-unknown' end
 return nil
end
local function smb_observation(live,owned)
 local samba=running_named('samba4')
 local port;if not owned then port=port_conflict('smb') end
 local installed=not not F.access('/usr/sbin/smbd','x')
 return {installed=installed,running=samba==true,known=samba~=nil,conflict=smb_conflict(samba,live,owned,port,installed)}
end
M.smb_conflict=smb_conflict
local function mark_stop(p)
 if not proto(p) or not state_dir() or not safe_write(cancel_path(p),'stop\n') then return false end
 if private(dir(p),'dir') then safe_write(dir(p)..'/stop.request','stop\n') end
 return true
end
local function start(q)
 local p=q.protocol
 if not proto(p) or not safe_path(q.path) or not safe_uuid(q.uuid) or type(q.password)~='string' or type(q.autostart)~='boolean' or type(q.ack)~='boolean' then return false,'invalid' end
 if not provider(p) or not account_ok() or not state_dir() then return false,'provider' end
 local live=running(p);local owned=exists(dir(p));local port
 if not owned then port=port_conflict(p) end
 if p=='smb' then
  local conflict=smb_conflict(running_named('samba4'),live,owned,port,F.access('/usr/sbin/smbd','x'))
  if conflict then return false,conflict end
 end
 if live~=false or owned or port~=false or table_read(p) then return false,'busy' end
 if p=='ftp' and (not q.ack or not valid_password(q.password) or q.autostart) then return false,'password-or-ack' end
 if p=='ftp' and (exists(jail_path(p)) or not ftp_home_ready(true)) then return false,'ftp-home' end
 if p=='smb' and not (q.password=='' and creds() or valid_password(q.password)) then return false,'password' end
 local shares=M.shares(p,q.shares);if not shares then return false,'share-invalid' end
 local obs=observe();local r,err=choose(obs,q.path,q.uuid)
 if not r then return false,err end
 if any_write(shares) and r.readonly then return false,'disk-readonly' end
 r.shares=shares
 if p=='smb' then
  if q.password~='' and not save_hash(q.password) then return false,'hash' end
  if not save_smb(r,q.autostart) then return false,'save-config' end
 elseif not save_share('ftp',r,false) then return false,'save-config' end
 if exists(cancel_path(p)) and (not private(cancel_path(p),'reg') or not F.unlink(cancel_path(p))) then return false,'busy' end
 if not fresh_dir(p) then return false,'busy' end
 local d=dir(p)
 if p=='ftp' and (not safe_write(d..'/auth',"config user 'local_login'\n option username '"..FTP_USER.."'\n option password '"..q.password.."'\n") or not safe_write(d..'/users',FTP_USER..'\n')) then remove_dir(p);return false,'credential' end
 if not safe_write(d..'/request.json',J.stringify(r)) then remove_dir(p);return false,'request' end
 if exists(last_path(p)) and (not private(last_path(p),'reg') or not F.unlink(last_path(p))) then remove_dir(p);return false,'cleanup' end
 write_status(p,'starting',nil,r,obs.lan)
 if not run('/etc/init.d/'..service(p),{'start'}) then remove_dir(p);return false,'start' end
 return true,'starting'
end
local function stop(q)
 local p=q.protocol;if not proto(p) then return false,'invalid' end
 if p=='smb' and running(p)==true and not private(dir(p),'dir') then return false,'external-ksmbd' end
 if p=='smb' and not save_smb(nil,false) then return false,'save-config' end
 if not mark_stop(p) then return false,'stop' end
 if not run('/etc/init.d/'..service(p),{'stop'}) then return false,'stop' end
 -- A failed preflight without any active bind, guard or listener is safe
 -- to clear; never remove a runtime directory that could hold a mount.
 if running(p)==false and exists(dir(p)) then recover(p) end
 return true,'stopping'
end
local function forget(q)
 if q.protocol~='smb' or q.ack~=true or running('smb')~=false or exists(dir('smb')) or listener('smb')~=false then return false,'busy' end
 if not save_smb(nil,false) then return false,'save-config' end
 if exists(DB) and (not private(PERSIST,'dir') or not private(DB,'reg') or not F.unlink(DB)) then return false,'credential' end
 return true,'forgotten'
end
-- Deduplicate by the verified filesystem identity and actual directory
-- inode, not protocol/share alias or a configured-but-stopped row.
function M.active_directory_identity(identity,st)
 if type(identity)~='string' or not identity:match('^%d+:%d+$') or type(st)~='table' or st.type~='dir' or type(st.ino)~='number' or st.ino<1 or st.ino>9007199254740991 or st.ino~=math.floor(st.ino) then return nil end
 return identity..':'..string.format('%.0f',st.ino)
end
function M.status()
 local obs=observe()
 local known=obs and type(obs.info)=='table' and obs.info.ok==true and obs.info.complete==true and obs.info.mounts_complete==true and type(obs.info.devices)=='table' and type(obs.info.targets)=='table' and type(obs.blocks)=='table'
 local devices=known and candidates(obs) or {}
 if known and #devices==0 then
  for _,d in ipairs(obs.info.devices) do
   for _,m in ipairs(rows(d.mounts)) do
    if safe_path(m.target) and m.root=='/' then
     local found=false
     for _,b in pairs(obs.blocks) do if type(b)=='table' and b.dev==d.dev then found=true;break end end
     if not found then known=false end
    end
   end
  end
 end
 local result={ok=true,lan=obs and obs.lan,storage_known=not not known,devices=devices,account=not not account_ok(),services={}}
 local actual_dirs,unknown={},false
 for _,p in ipairs({'ftp','smb'}) do
  local s=state(p);local live=running(p);local owned=exists(dir(p));local saved_=saved(p)
  result.services[p]={available=not not provider(p),running=live==true and s.phase=='running',busy=live==true or owned,
   phase=live==nil and 'unknown' or live==true and (s.phase or 'starting') or (owned and (s.phase=='failed' and 'failed' or 'cleanup') or (s.phase=='failed' and 'failed' or 'off')),
   reason=s.reason,path=s.path,uuid=s.uuid,address=s.address,username=p=='smb' and ACCOUNT or FTP_USER}
  local x=result.services[p];x.saved_path=saved_.path;x.saved_uuid=saved_.uuid;x.shares=saved_.shares
  local req=request(p)
  if p=='smb' then
   x.saved_password=not not creds();x.autostart=saved_.autostart
   local ext=smb_observation(live,owned);x.samba_installed=ext.installed;x.samba_running=ext.running;x.samba_known=ext.known;x.conflict=ext.conflict
   if not owned and x.conflict then x.running=false;x.busy=false;x.phase='off';x.reason=nil end
  end
  if x.running then
   x.active_shares={}
   local active=request_shares(p,req)
   if not active then unknown=true
   else
    for _,row in ipairs(active) do
     local target=share_target(p,row)
     local key=bind_flags(target,req.identity,row.writable,share_root(row)) and M.active_directory_identity(req.identity,F.lstat(target))
     if key then actual_dirs[key]=true;x.active_shares[#x.active_shares+1]=row else unknown=true end
    end
   end
  elseif owned and live==nil then unknown=true end
 end
 if not unknown then local n=0;for _ in pairs(actual_dirs)do n=n+1 end;result.shared_count=n end
 return result
end
function M.action(method,q)
 if type(q)~='table' then return {ok=false,error='invalid'} end
 if not F.mkdir('/tmp/ponwrt-share-control.lock','700') then return {ok=false,error='busy'} end
 local fn=method=='start' and start or method=='stop' and stop or method=='forget' and forget
 local ok,a,b=pcall(fn or function()return false,'invalid' end,q)
 F.rmdir('/tmp/ponwrt-share-control.lock')
 return ok and {ok=not not a,error=b} or {ok=false,error='operation-failed'}
end
-- Supervision: ensure current USB and LAN identities, own readonly+nosymfollow
-- bind and own nft drop guard throughout daemon lifetime. On any drift stop.
local function spawn(argv)
 local pid=N.fork()
 if pid==0 then
  N.setsid();local null=N.open('/dev/null','w+');if not null then os.exit(127) end
  N.dup(null,N.stdin);N.dup(null,N.stdout);N.dup(null,N.stderr);null:close();N.exec(unpack(argv));os.exit(127)
 end
 return pid
end
local function child_alive(pid)
 local stat=read('/proc/'..pid..'/stat',4096)
 local st=stat and stat:match('^%d+ %b() (%S)')
 return st~=nil and st~='Z' and st~='X'
end
local function terminate(pid)
 if not pid then return end
 -- Keep the leader unreaped until the final signal so its PID/process
 -- group cannot be reused by an unrelated process during teardown.
 N.kill(-pid,N.const.SIGTERM);N.kill(pid,N.const.SIGTERM)
 N.nanosleep(0,500000000)
 N.kill(-pid,N.const.SIGKILL);N.kill(pid,N.const.SIGKILL)
 N.waitpid(pid)
end
function M.supervise(p)
 if not proto(p) then return false end
 local d=dir(p);local r=request(p)
 -- A procd crash recovery invocation is cleanup-only, not an automatic
 -- restart of a failed or previously exposed share.
 if r and (exists(d..'/guard.txt') or exists(d..'/daemon.json')) then return recover(p) end
 if not provider(p) or not account_ok() or not state_dir() or exists(cancel_path(p)) then return false end
 if not r and p=='smb' then
  local s=saved()
  if exists(last_path(p)) or not s.autostart or not creds() or not fresh_dir(p) then return false end
  r=choose(observe(),s.path,s.uuid)
  if r then r.shares=s.shares end
  if not r or not r.shares or any_write(r.shares) and r.readonly or not safe_write(d..'/request.json',J.stringify(r)) then write_status(p,'failed','preflight',r,nil,true);remove_dir(p);return false end
 end
 if not r or not private(d,'dir') then return false end
 local shares=request_shares(p,r)
 local obs=observe();local verified,verify_error=choose(obs,r.path,r.uuid,r.identity)
 if verified and r.readonly==nil then r.readonly=verified.readonly end
 if p=='smb' and running_named('samba4')==true then
  write_status(p,'failed','samba-running',r,obs and obs.lan,true);remove_dir(p);return false
 end
 if port_conflict(p)~=false or table_read(p) then
  if p=='ftp' and private(d..'/auth','reg') then F.unlink(d..'/auth') end
  write_status(p,'cleanup','busy',r,obs and obs.lan);return false
 end
 if not verified or p=='smb' and obs.ipv6_complete==false or not shares or any_write(shares) and verified.readonly or p=='smb' and not creds() or p=='ftp' and (not private(d..'/auth','reg') or not private(d..'/users','reg')) then
  local reason=not verified and (verify_error or 'storage-unavailable') or p=='smb' and obs.ipv6_complete==false and 'lan-ipv6-read' or not shares and 'share-invalid' or any_write(shares) and verified.readonly and 'disk-readonly' or 'credential'
  write_status(p,'failed',reason,r,obs and obs.lan,true);remove_dir(p);return false
 end
 local lan=obs.lan
 local pid,guard,guard_added,mounted,started=nil,nil,false,{},false
 -- Native nixio.signal only accepts string dispositions. The procd shell
 -- wrapper traps TERM and requests cleanup through this root-owned marker.
 local function stopped()return private(cancel_path(p),'reg') or private(d..'/stop.request','reg') end
 local function cleanup(reason)
  if pid then terminate(pid) end
  if p=='ftp' and private(d..'/auth','reg') then F.unlink(d..'/auth') end
  if started and p=='smb' and listener(p)~=false and F.access('/sys/class/ksmbd-control/kill_server','w') then F.writefile('/sys/class/ksmbd-control/kill_server','hard\n') end
  -- Never remove guard or bind while our listener is still alive.
  for _=1,20 do if port_conflict(p)==false then break end;N.nanosleep(0,100000000) end
  if port_conflict(p)~=false and started then write_status(p,'cleanup','listener',r,lan);return false end
  for i=#mounted,1,-1 do if not run('/bin/umount',{mounted[i]}) then write_status(p,'cleanup','bind',r,lan);return false end end
  if guard_added and not guard then write_status(p,'cleanup','guard-unverified',r,lan);return false end
  if guard then
   local current=table_read(p)
   if current and current~=guard then write_status(p,'cleanup','guard-changed',r,lan);return false end
   if current and not run('/usr/sbin/nft',{'delete','table','inet',table_name(p)}) then write_status(p,'cleanup','guard',r,lan);return false end
  end
  -- FTP volatile secret is always removed on normal stop/failure.
  write_status(p,reason=='stopped' and 'off' or 'failed',reason~='stopped' and reason or nil,r,lan,true)
  remove_dir(p);return reason=='stopped'
 end
 local function work()
  if stopped() then return 'stopped' end
  if p=='ftp' and not ftp_home_ready(true) then return 'ftp-home' end
  if not jail_dir(d..'/empty') or not jail_dir(volume(p)) then return 'runtime-dir' end
  if p=='ftp' then if not ftp_jail_ready(true) then return 'ftp-jail' end
  elseif not jail_dir(jail_path(p)) then return 'runtime-dir' end
  if not safe_write(d..'/guard.nft',M.guard_config(p,lan)) or not run('/usr/sbin/nft',{'-c','-f',d..'/guard.nft'}) or not run('/usr/sbin/nft',{'-f',d..'/guard.nft'}) then return 'guard' end
  guard_added=true;guard=table_read(p);if not guard or not safe_write(d..'/guard.txt',guard) then return 'guard' end
  if stopped() then return 'stopped' end
  -- First bind the actual volume into a private nosymfollow staging root;
  -- no untrusted pathname is resolved until this exact bind is verified.
  local staging=volume(p)
  local function mount_one(source,target,writable,root_path)
   if not run('/bin/mount',{'-i','-o','bind',source,target}) then return false,'bind' end
   mounted[#mounted+1]=target
   local flags='remount,bind,'..(writable and 'rw' or 'ro')..',nosuid,nodev,noexec,nosymfollow'
   if not run('/bin/mount',{'-i','-o',flags,target,target}) or not bind_flags(target,r.identity,writable,root_path) then return false,'bind-flags' end
   return true
  end
  local account=N.getpw(ACCOUNT);if not account then return 'provider' end
  local ok,why=mount_one(r.path,staging,not verified.readonly,'/')
  if not ok then return why end
  for _,row in ipairs(shares) do
   if stopped() then return 'stopped' end
   if not bind_flags(staging,r.identity,not verified.readonly,'/') then return 'bind-flags' end
   local source,reason=M.prepare_directory(staging,row,account,F,not verified.readonly,writable_as,verified.fs=='ext4' and grant_directory or nil)
   if not source then return reason end
   local target=share_target(p,row)
   if not jail_dir(target) then return 'runtime-dir' end
   ok,why=mount_one(source,target,row.writable,share_root(row))
   if not ok then return why end
  end
  -- The writable staging bind is never reachable from either protocol.
  -- Drop it before starting a daemon; the exported directories have their
  -- own immutable RO/RW+nosymfollow mount policy.
  if not run('/bin/umount',{staging}) then return 'bind' end
  table.remove(mounted,1);F.rmdir(staging)
  local cur=observe()
  local reason=M.observation_check(p,cur,r,lan,choose);if reason then return reason end
  if stopped() then return 'stopped' end
  if p=='ftp' then
   if not safe_write(d..'/config',M.ftp_config(d,lan,shares)) then return 'config' end
   pid=spawn({'/usr/sbin/vsftpd',d..'/config'})
  else
   if not safe_write(d..'/config',M.smb_config(d,lan,shares)) then return 'config' end
   if not F.stat('/sys/module/ksmbd') and not run('/sbin/modprobe',{'ksmbd'}) then return 'module' end
   pid=spawn({'/usr/sbin/ksmbd.mountd','-n','-C',d..'/config','-P',DB})
  end
  if not pid then return 'daemon' end;started=true
  -- Record initial process identity immediately after fork; recovery still
  -- verifies exact expected executable/session before any signal.
  local initial=proc_info(pid)
  if not initial or not safe_write(d..'/daemon.json',J.stringify({pid=pid,stamp=initial.stamp})) then return 'daemon-owner' end
  local owned
  for _=1,20 do
   local x=proc_info(pid)
   if x and x.stamp==initial.stamp and x.pgrp==pid and x.session==pid and x.exe==daemon_exe(p) then owned=true;break end
   if not child_alive(pid) then break end;N.nanosleep(0,100000000)
  end
  if not owned then return 'daemon-owner' end
  for _=1,40 do
   if stopped() then return 'stopped' end
   if not child_alive(pid) then return 'daemon' end
   if listener(p,lan)==true then break end
   N.nanosleep(0,100000000)
  end
  if listener(p,lan)~=true then return 'listener' end
  write_status(p,'running',nil,r,lan)
  local missing=0
  while not stopped() do
   N.nanosleep(2)
   if stopped() then break end
   if not child_alive(pid) then return 'daemon' end
   if not account_ok() or p=='ftp' and (not ftp_home_ready(false) or not ftp_jail_ready(false)) or table_read(p)~=guard or listener(p,lan)~=true then return 'guard-changed' end
   for _,row in ipairs(shares) do if not bind_flags(share_target(p,row),r.identity,row.writable,share_root(row)) then return 'guard-changed' end end
   local x=observe()
   local reason,transient=M.observation_check(p,x,r,lan,choose)
   if not reason then missing=0
   elseif transient and missing<2 then missing=missing+1
   else return reason end
  end
  return 'stopped'
 end
 local ok,reason=pcall(work)
 return cleanup(ok and reason or 'operation-failed')
end
M.mark_stop=mark_stop
function M.recover(p)return proto(p) and recover(p) or false end
M.safe_path=safe_path;M.safe_uuid=safe_uuid;M.valid_password=valid_password
return M
