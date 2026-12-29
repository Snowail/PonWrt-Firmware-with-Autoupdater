-- SPDX-License-Identifier: MIT
-- Explicit destructive USB maintenance. No formatting or repartitioning on
-- detection, boot, upgrade, or a preview. One short-lived confirmed job only.
local J,F,N,U=require('luci.jsonc'),require('nixio.fs'),require('nixio'),require('uci')
local M={}
local BASE='/tmp/ponwrt-disks'
local SFDISK='/usr/sbin/sfdisk'
local TIMEOUT='/usr/bin/timeout'
local mkfs={ext4='/usr/sbin/mkfs.ext4',exfat='/usr/sbin/mkfs.exfat',fat32='/usr/sbin/mkfs.fat'}
-- OpenWrt may place mke2fs links under /sbin instead.
if not F.access(mkfs.ext4,'x') then mkfs.ext4='/sbin/mkfs.ext4' end
local function name(v)return type(v)=='string' and #v<=32 and v:match('^sd[a-z]+%d*$')~=nil end
local function int(v,min,max)return type(v)=='number' and v==math.floor(v) and v>=min and v<=max end
local function read(p,max)
 local f=io.open(p,'r');if not f then return nil end
 local v=f:read(max+1);f:close();return v and #v<=max and v or nil
end
local function text(p,max)local v=read(p,max);return v and (v:gsub('%s+$','')) end
local function num(p,max)local v=text(p,32);return v and v:match('^%d+$') and int(tonumber(v),0,max) and tonumber(v) or nil end
local function json(v)local ok,q=pcall(J.parse,v or '');return ok and type(q)=='table' and q or nil end
local function private(p,k)
 local s=F.lstat(p)
 return s and s.type==k and s.uid==0 and tonumber(s.modedec)==(k=='dir' and 700 or 600) and (k=='dir' or s.nlink==1)
end
local function base()
 if not F.lstat(BASE) then F.mkdir(BASE,'700') end
 return private(BASE,'dir')
end
local function state(p)return base() and private(BASE..'/'..p,'reg') and json(read(BASE..'/'..p,32768)) or nil end
local function write(p,v)
 if not base() or F.lstat(BASE..'/'..p) and not private(BASE..'/'..p,'reg') then return false end
 local tmp=BASE..'/'..p..'.'..tostring(N.getpid())
 if F.lstat(tmp) then return false end
 local ok=F.writefile(tmp,J.stringify(v)) and F.chmod(tmp,'600') and private(tmp,'reg') and F.rename(tmp,BASE..'/'..p)
 if not ok then F.unlink(tmp) end
 return not not ok
end
local function token()
 local f=io.open('/dev/urandom','rb');if not f then return nil end
 local v=f:read(24);f:close()
 return v and #v==24 and (v:gsub('.',function(c)return string.format('%02x',c:byte()) end))
end
local function is_token(v)return type(v)=='string' and #v==48 and v:match('^[0-9a-f]+$')~=nil end
local function devnum(s)
 if not s or s.type~='blk' or not int(s.rdev,0,9007199254740991) then return nil end
 return string.format('%d:%d',math.floor(s.rdev/256)%4096+math.floor(s.rdev/17592186044416)*4096,s.rdev%256+math.floor(s.rdev/1048576)%16777216*256)
end
local function disk_path(n)return '/sys/class/block/'..n end
local function empty(p)
 local it=F.dir(p);if not it then return false end
 for x in it do if x~='.' and x~='..' then return false end end
 return true
end
local function node(n)
 if not name(n) then return nil end
 local base_=disk_path(n);local path=F.realpath(base_)
 local id=text(base_..'/dev',32)
 if not path or not path:match('^/sys/devices/') or not path:match('/usb%d+/') or not path:match('/block/') or
    not id or not id:match('^%d+:%d+$') or devnum(F.lstat('/dev/'..n))~=id then return nil end
 local sectors=num(base_..'/size',17592186044415)
 local ro=text(base_..'/ro',8)
 if not sectors or sectors==0 or ro~='0' and ro~='1' then return nil end
 local partition=num(base_..'/partition',256)
 return {name=n,path=path,id=id,sectors=sectors,readonly=ro=='1',partition=partition,start=partition and num(base_..'/start',17592186044415) or 0}
end
-- Command argv is entirely fixed apart from a verified USB name or an inherited
-- descriptor magic link, validated sector numbers and enumerated filesystem.
-- Timeout bounds native tool execution; no shell, no -I/--force/--no-reread.
local function run(path,args,input,max,seconds)
 if not F.access(TIMEOUT,'x') or not F.access(path,'x') then return nil,'tool' end
 local ir,iw,orr,ow
 if input then ir,iw=N.pipe();if not ir then return nil,'pipe' end end
 orr,ow=N.pipe();if not orr then if ir then ir:close();iw:close() end;return nil,'pipe' end
 local pid=N.fork()
 if pid==0 then
  local null=N.open('/dev/null','w+');if not null then os.exit(127) end
  N.dup(ir or null,N.stdin);N.dup(ow,N.stdout);N.dup(ow,N.stderr)
  if ir then ir:close();iw:close() end
  orr:close();ow:close();null:close();N.setenv('LC_ALL','C');N.setenv('LANG','C')
  N.exec(TIMEOUT,'-k','2s',tostring(seconds or 15)..'s',path,unpack(args));os.exit(127)
 end
 if ir then ir:close() end;ow:close()
 if not pid then if iw then iw:close() end;orr:close();return nil,'fork' end
 if iw then iw:writeall(input);iw:close() end
 local out=orr:readall((max or 32768)+1) or '';orr:close()
 local _,_,code=N.waitpid(pid)
 if #out>(max or 32768) then return nil,'output' end
 return code,out
end
local function members(d)
 local list={d};local it=F.dir('/sys/class/block');if not it then return nil end
 local count=0
 for n in it do
  count=count+1;if count>256 then return nil end
  if name(n) and n~=d.name then
   local path=F.realpath(disk_path(n))
   if path and path:sub(1,#d.path+1)==d.path..'/' then
    local child=node(n)
    if not child or not child.partition or not child.start or #list>=33 then return nil end
    list[#list+1]=child
   end
  end
 end
 table.sort(list,function(a,b)return a.name<b.name end);return list
end
local function parent(n)
 local d=node(n);if not d then return nil end
 if d.partition then
  local pn=d.path:match('/block/(sd[a-z]+)/[^/]+$')
  d=pn and node(pn) or nil
 end
 if not d or d.partition then return nil end
 local size=num(disk_path(d.name)..'/queue/logical_block_size',65536)
 local seq=text(disk_path(d.name)..'/diskseq',32)
 if not size or (size~=512 and size~=4096) or not seq or not seq:match('^%d+$') or d.sectors*512%size~=0 then return nil end
 d.logical=size;d.diskseq=seq;d.bytes=d.sectors*512
 local model=text(disk_path(d.name)..'/device/model',128) or ''
 local vendor=text(disk_path(d.name)..'/device/vendor',128) or ''
 d.model=(vendor..' '..model):gsub('^%s+',''):gsub('%s+$','')
 local port
 for x in d.path:gmatch('[^/]+') do if x:match('^%d+%-%d+[%.%d]*$') then port=x end end
 d.port=port or ''
 d.serial=port and text('/sys/bus/usb/devices/'..port..'/serial',160) or ''
 return d
end
-- Native sfdisk's structural proof must agree with sysfs partition geometry.
-- No recognized partition table is safe only when there truly are no children.
local function tableinfo(d,rows)
 local code,out=run(SFDISK,{'--json','/dev/'..d.name},nil,32768,5)
 if code~=0 then
  if code==1 and #rows==1 and out and out:find('does not contain a recognized partition table',1,true) then
   return {label='none',id='',partitions={}}
  end
  return nil
 end
 local r=json(out);local p=r and r.partitiontable
 if type(p)~='table' or p.unit~='sectors' or p.label~='gpt' and p.label~='dos' or
    tonumber(p.sectorsize)~=d.logical or p.partitions~=nil and type(p.partitions)~='table' then return nil end
 p.partitions=p.partitions or {}
 local ret={label=p.label,id=tostring(p.id or ''),first=tostring(p.firstlba or ''),last=tostring(p.lastlba or ''),partitions={}}
 if #ret.id>64 or #p.partitions~=#rows-1 then return nil end
 local seen={}
 for _,v in ipairs(p.partitions) do
  local dn=type(v.node)=='string' and v.node:match('^/dev/(sd[a-z]+%d+)$')
  if not dn or seen[dn] or not int(v.start,1,17592186044415) or not int(v.size,1,17592186044415) then return nil end
  seen[dn]=true
  local r_
  for _,x in ipairs(rows) do if x.name==dn then r_=x end end
  if not r_ or not r_.partition or v.start*d.logical~=r_.start*512 or v.size*d.logical~=r_.sectors*512 then return nil end
  local typ=tostring(v.type or '');local uuid=tostring(v.uuid or '')
  if #typ>64 or #uuid>64 then return nil end
  local label,attrs=tostring(v.name or ''),tostring(v.attrs or '')
  if #label>256 or #attrs>256 then return nil end
  ret.partitions[#ret.partitions+1]={name=dn,start=v.start,size=v.size,type=typ,uuid=uuid,label=label,attrs=attrs,bootable=v.bootable==true}
 end
 table.sort(ret.partitions,function(a,b)return a.start<b.start end)
 local end_=0
 for _,v in ipairs(ret.partitions) do
  if v.start<end_ or (v.start+v.size)*d.logical>d.bytes then return nil end
  end_=v.start+v.size
 end
 return ret
end
local function metadata()
 local B=require('ubus');local c=B.connect();if not c then return nil end
 local ok,v=pcall(c.call,c,'luci','getBlockDevices',{});c:close()
 if not ok or type(v)~='table' then return nil end
 local map={}
 for _,x in pairs(v) do
  if type(x)=='table' and type(x.dev)=='string' then
   local dn=x.dev:match('^/dev/(sd[a-z]+%d*)$')
   if dn then
    if map[dn] then return nil end
    local m={uuid=tostring(x.uuid or ''),label=tostring(x.label or ''),type=tostring(x.type or '')}
    if #m.uuid>160 or #m.label>512 or #m.type>64 then return nil end
    map[dn]=m
   end
  end
 end
 return map
end
local function fingerprint(d,rows,t,meta)
 -- Stable, unambiguous length-prefixed fields; table node geometry and fs
 -- identities included. No client-supplied fingerprint comparison alone.
 local s={}
 local function add(v)v=tostring(v or '');s[#s+1]=#v..':'..v end
 for _,v in ipairs({d.name,d.path,d.id,d.bytes,d.logical,d.diskseq,d.port,d.serial,d.model,t.label,t.id,t.first,t.last}) do add(v) end
 for _,r in ipairs(rows) do
  add(r.name);add(r.id);add(r.path);add(r.sectors);add(r.start);add(r.readonly)
  local m=meta[r.name] or {};add(m.uuid);add(m.type);add(m.label)
 end
 for _,p in ipairs(t.partitions) do add(p.name);add(p.start);add(p.size);add(p.type);add(p.uuid);add(p.label);add(p.attrs);add(p.bootable) end
 return table.concat(s,'|')
end
local function blocked(rows,meta)
 local ids,paths={},{}
 for _,r in ipairs(rows) do
  if r.readonly or not empty(disk_path(r.name)..'/holders') then return 'busy-or-readonly' end
  ids[r.id]=true;paths['/dev/'..r.name]=true
 end
 -- Refuse an active or pending guarded NAS session, even on another drive,
 -- rather than racing an asynchronous private bind.
 if F.lstat('/tmp/ponwrt-share-smb') or F.lstat('/tmp/ponwrt-share-ftp') or F.lstat('/tmp/ponwrt-share-control.lock') then return 'sharing' end
 for _,mp in ipairs({'/proc/self/mountinfo','/proc/1/mountinfo'}) do
  local src=read(mp,524288);if not src then return 'mount-info' end
  for l in src:gmatch('[^\n]+') do
   local id=l:match('^%d+ %d+ (%d+:%d+) ')
   local source=l:match(' %- %S+ (%S+) %S+$') or l:match(' %- %S+ (%S+) %S+')
   if not id or not source then return 'mount-info' end
   if ids[id] or paths[source] or ids[devnum(F.stat(source))] then return 'mounted' end
  end
 end
 local swaps=read('/proc/swaps',32768);if not swaps then return 'swap-info' end
 local header=true
 for l in swaps:gmatch('[^\n]+') do
  if header then header=false
  else
   local p=l:match('^(%S+)');if not p then return 'swap-info' end
   if paths[p] or ids[devnum(F.stat(p))] then return 'swap-active' end
  end
 end
 local u=U.cursor()
 if u:load('ponwrt_fileshare') and u:get('ponwrt_fileshare','smb','autostart')=='1' then
  local uuid=u:get('ponwrt_fileshare','smb','uuid')
  for _,r in ipairs(rows) do
   local m=meta[r.name] or {}
   if uuid and m.uuid and uuid:lower()==m.uuid:lower() then return 'sharing' end
  end
 end
 if not u:load('fstab') then
  if F.lstat('/etc/config/fstab') then return 'fstab-info' end
 else
  local risk=false
  u:foreach('fstab','global',function(z)if z.anon_mount=='1' or z.anon_swap=='1' then risk=true end end)
  if risk then return 'anonymous-automount' end
  local function check(z)
   if z.enabled=='0' then return end
   if z.device and (paths[z.device] or ids[devnum(F.stat(z.device))]) then risk=true end
   for _,r in ipairs(rows) do local m=meta[r.name] or {}
    if z.uuid and m.uuid and z.uuid:lower()==m.uuid:lower() or z.label and m.label and z.label==m.label then risk=true end
   end
  end
  u:foreach('fstab','mount',check);u:foreach('fstab','swap',check)
  if risk then return 'fstab-enabled' end
 end
 return nil
end
local function proof(n)
 local d=parent(n);if not d then return nil,'not-verified-usb' end
 local rows=members(d);if not rows then return nil,'geometry-unavailable' end
 local t=tableinfo(d,rows);if not t then return nil,'table-unavailable' end
 local meta=metadata();if not meta then return nil,'metadata-unavailable' end
 local wanted
 for _,r in ipairs(rows) do if r.name==n then wanted=r end end
 if not wanted then return nil,'device-changed' end
 return {disk=d,rows=rows,table=t,meta=meta,wanted=wanted,reason=blocked(rows,meta),fingerprint=fingerprint(d,rows,t,meta)}
end
-- Entire layout is deliberately destructive. Explicit MiB sizes with 1 MiB
-- alignment; no data migration, no filesystem resizing, no extended MBR.
local types={gpt={ext4='0FC63DAF-8483-4772-8E79-3D69D8477DE4',exfat='EBD0A0A2-B9E5-4433-87C0-68B6B72699C7',fat32='EBD0A0A2-B9E5-4433-87C0-68B6B72699C7'},dos={ext4='83',exfat='07',fat32='0c'}}
function M.layout(d,kind,layout)
 if not types[kind] or type(layout)~='string' or #layout>512 then return nil end
 local align=1048576/d.logical;local max=math.floor(d.bytes/d.logical)-align
 if kind=='dos' and max>4294967295 then return nil end
 local pos=align;local rows={}
 for x in (layout~='' and (layout..',') or ''):gmatch('(.-),') do
  local size,fs=x:match('^(%d+):([a-z%d]+)$');local n=size and tonumber(size)
  if not n or not int(n,fs=='fat32' and 64 or 16,17179869183) or not types[kind][fs] or #rows>=(kind=='dos' and 4 or 16) then return nil end
  local sectors=n*align
  if pos+sectors>max then return nil end
  rows[#rows+1]={start=pos,size=sectors,bytes=sectors*d.logical,filesystem=fs,type=types[kind][fs]}
  pos=pos+sectors
 end
 local input='label: '..kind..'\nunit: sectors\n\n'
 for _,r in ipairs(rows) do input=input..string.format('start=%d,size=%d,type=%s\n',r.start,r.size,r.type) end
 return rows,input
end
local function inspect()
 local list={};local it=F.dir('/sys/class/block');if not it then return {ok=false,error='sysfs-unavailable'} end
 local n=0
 for x in it do
  n=n+1;if n>256 then return {ok=false,error='inventory-limit'} end
  if type(x)=='string' and x:match('^sd[a-z]+$') then
   local d=parent(x)
   if d then
    if #list>=4 then return {ok=false,error='inventory-limit'} end
    local p,err=proof(x)
    if p then
     local parts={}
     for _,r in ipairs(p.rows) do if r.partition then
      local m=p.meta[r.name] or {}
      parts[#parts+1]={name=r.name,device='/dev/'..r.name,start=r.start*512,size=r.sectors*512,filesystem=m.type or '',label=m.label or ''}
     end end
     list[#list+1]={device='/dev/'..x,model=d.model,port=d.port,bytes=d.bytes,logical=d.logical,scheme=p.table.label,
      partitions=parts,blocked=p.reason or '',formats={ext4=not not F.access(mkfs.ext4,'x'),exfat=not not F.access(mkfs.exfat,'x'),fat32=not not F.access(mkfs.fat32,'x')}}
    else
     list[#list+1]={device='/dev/'..x,model=d.model,port=d.port,bytes=d.bytes,logical=d.logical,blocked=err,partitions={}}
    end
   end
  end
 end
 return {ok=true,disks=list}
end
local function preview(q)
 if not base() or F.lstat(BASE..'/lock') then return {ok=false,error='busy'} end
 local n=type(q.device)=='string' and q.device:match('^/dev/(sd[a-z]+%d*)$')
 if not name(n) then return {ok=false,error='not-verified-usb'} end
 local p,e=proof(n);if not p then return {ok=false,error=e} end
 if p.reason then return {ok=false,error=p.reason} end
 local layout,input
 if q.action=='layout' and not p.wanted.partition then
  layout,input=M.layout(p.disk,q.scheme,q.layout)
  if not input then return {ok=false,error='invalid-layout'} end
  if not F.access(SFDISK,'x') then return {ok=false,error='tool'} end
 elseif q.action=='format' and p.wanted.partition then
  if not mkfs[q.filesystem] or not F.access(mkfs[q.filesystem],'x') then return {ok=false,error='tool'} end
  if q.filesystem=='fat32' and p.wanted.sectors*512<67108864 then return {ok=false,error='too-small'} end
  if q.filesystem=='ext4' and p.wanted.sectors*512<16777216 then return {ok=false,error='too-small'} end
 else return {ok=false,error='invalid-action'} end
 local t=token();if not t then return {ok=false,error='random'} end
 local plan={token=t,expires=os.time()+120,target=n,action=q.action,filesystem=q.filesystem,scheme=q.scheme,
  layout=q.layout,fingerprint=p.fingerprint,confirm='ERASE /dev/'..n}
 if not write('preview',plan) then return {ok=false,error='state'} end
 return {ok=true,token=t,expires=plan.expires,confirm=plan.confirm,device='/dev/'..n,model=p.disk.model,port=p.disk.port,
  size=p.wanted.sectors*512,identity=p.wanted.id,scheme=p.table.label,new_scheme=q.scheme,new_layout=layout,new_filesystem=q.filesystem}
end
local function result(j,phase,reason)
 j.phase=phase;j.reason=reason or '';j.updated=os.time()
 local ok=write('job',j)
 if ok and type(N.syslog)=='function' then
  -- No raw tool output, credentials, tokens or USB serial in logs.
  pcall(N.openlog,'ponwrt-disks','pid','daemon')
  pcall(N.syslog,phase=='failed' and 'warning' or 'notice',j.action..' '..j.device..' '..phase..(j.reason~='' and (' ('..j.reason..')') or ''))
  pcall(N.closelog)
 end
 return ok
end
local function apply(q)
 if not is_token(q.token) or not base() or not F.mkdir(BASE..'/lock','700') then return {ok=false,error='busy'} end
 local function fail(e)F.rmdir(BASE..'/lock');return {ok=false,error=e} end
 local p=state('preview')
 if not p or p.token~=q.token or p.confirm~=q.confirm or not int(p.expires,os.time(),os.time()+120) then return fail('expired-or-confirmation') end
 local now,e=proof(p.target)
 if not now or now.reason or now.fingerprint~=p.fingerprint then return fail(now and now.reason or e or 'device-changed') end
 if not F.unlink(BASE..'/preview') or not write('pending',p) then return fail('state') end
 local j={id=p.token,device='/dev/'..p.target,action=p.action,started=os.time()}
 if not result(j,'queued') then return fail('state') end
 local pid=N.fork()
 if pid==0 then
  N.setsid()
  local null=N.open('/dev/null','w+');if not null then os.exit(127) end
  N.dup(null,N.stdin);N.dup(null,N.stdout);N.dup(null,N.stderr);null:close()
  N.exec('/usr/bin/flock','-n','-x','/var/lock/ponwrt-disks-worker.lock','/usr/bin/lua5.1','/usr/libexec/ponwrt-disks-worker.lua',p.token);os.exit(127)
 end
 if not pid then result(j,'failed','fork');return fail('fork') end
 return {ok=true,job=j.id}
end
local function same_disk(a,b)
 return a.name==b.name and a.path==b.path and a.id==b.id and a.diskseq==b.diskseq and a.bytes==b.bytes and a.logical==b.logical
end
local function execute(plan)
 local before,e=proof(plan.target)
 if not before or before.reason or before.fingerprint~=plan.fingerprint then return false,before and before.reason or e or 'device-changed' end
 -- Hold a proven descriptor for the original inode for the entire operation,
 -- so a path replacement cannot silently retarget an opened device. Recheck
 -- disk sequence and complete observation after opening, before any write.
 local flags=N.open_flags('rdwr','nonblock')
 local fd=flags and N.open('/dev/'..plan.target,flags)
 if not fd then return false,'open-device' end
 local function done(ok,why)fd:close();return ok,why end
 if devnum(fd:stat())~=before.wanted.id then return done(false,'device-changed') end
 local path='/proc/'..tostring(N.getpid())..'/fd/'..tostring(fd:fileno())
 local current=proof(plan.target)
 if not current or current.reason or current.fingerprint~=before.fingerprint or devnum(F.stat(path))~=before.wanted.id then return done(false,'device-changed') end
 local code
 if plan.action=='layout' then
  local rows,input=M.layout(before.disk,plan.scheme,plan.layout);if not input then return done(false,'invalid-layout') end
  code=run(SFDISK,{'--lock=nonblock','--wipe','always','--wipe-partitions','always',path},input,65536,120)
  if code~=0 then return done(false,'native-command-failed') end
  local after=proof(plan.target)
  if not after or not same_disk(before.disk,after.disk) or after.table.label~=plan.scheme or #after.table.partitions~=#rows then return done(false,'readback-failed') end
  for i,r in ipairs(rows) do local x=after.table.partitions[i];if r.start~=x.start or r.size~=x.size or r.type:lower()~=x.type:lower() and r.type:gsub('^0',''):lower()~=x.type:gsub('^0',''):lower() then return done(false,'readback-failed') end end
 elseif plan.action=='format' then
  local fs=plan.filesystem
  local args=fs=='ext4' and {'-F','-E','nodiscard,lazy_itable_init=1,lazy_journal_init=1',path} or
   fs=='exfat' and {'-P','none','-K',path} or fs=='fat32' and {'-F','32',path} or nil
  if not args or not mkfs[fs] then return done(false,'invalid-action') end
  code=run(mkfs[fs],args,nil,65536,120)
  if code~=0 then return done(false,'native-command-failed') end
  local after=proof(plan.target)
  local meta=after and after.meta[plan.target]
  local expected=fs=='fat32' and 'vfat' or fs
  if not after or not same_disk(before.disk,after.disk) or after.wanted.id~=before.wanted.id or after.wanted.start~=before.wanted.start or after.wanted.sectors~=before.wanted.sectors or not meta or meta.type~=expected or meta.uuid=='' then return done(false,'readback-failed') end
 else return done(false,'invalid-action') end
 return done(true)
end
function M.worker(id)
 if not is_token(id) or not base() or not private(BASE..'/lock','dir') then return false end
 local plan,j=state('pending'),state('job')
 if not plan or not j or plan.token~=id or j.id~=id or j.phase~='queued' then return false end
 if os.time()>j.started+30 or os.time()<j.started then
  result(j,'failed','worker-timeout');F.unlink(BASE..'/pending');F.rmdir(BASE..'/lock');return false
 end
 if not result(j,'working') then return false end
 local ok,success,why=pcall(execute,plan)
 result(j,ok and success and 'succeeded' or 'failed',ok and (why or '') or 'worker-failed')
 F.unlink(BASE..'/pending');F.rmdir(BASE..'/lock')
 return ok and success
end
function M.call(method,q)
 if method=='inspect' then return inspect() end
 if method=='preview' then return preview(q) end
 if method=='apply' then return apply(q) end
 if method=='status' then
  -- A pristine boot has no state yet. Status is read-only; only preview
  -- creates the private directory. Invalid/corrupt state must fail closed.
  if not F.lstat(BASE) then return {ok=true,phase='none'} end
  if not private(BASE,'dir') then return {ok=false,error='state'} end
  local j=state('job')
  if not j then
   local uncertain=F.lstat(BASE..'/lock') or F.lstat(BASE..'/job') or F.lstat(BASE..'/pending')
   return {ok=true,phase=uncertain and 'unknown' or 'none',reason=uncertain and 'worker-timeout' or nil}
  end
  if not is_token(j.id) or not int(j.started,0,9007199254740991) or not ({queued=true,working=true,succeeded=true,failed=true})[j.phase] then return {ok=true,phase='unknown',reason='worker-timeout'} end
  if (j.phase=='queued' or j.phase=='working') and os.time()-j.started>240 or (j.phase=='succeeded' or j.phase=='failed') and F.lstat(BASE..'/lock') then j.phase='unknown';j.reason='worker-timeout' end
  return {ok=true,id=j.id,phase=j.phase,device=j.device,action=j.action,reason=j.reason}
 end
 return {ok=false,error='invalid'}
end
return M
