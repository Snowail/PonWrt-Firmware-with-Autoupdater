-- SPDX-License-Identifier: MIT
-- Resolve exactly one running native OpenWrt dnsmasq instance and the
-- per-instance directory actually included by its generated configuration.
-- No directory creation, UCI write, arbitrary include path, or process mutation.
local M={}
M.legacy='/tmp/dnsmasq.d'
M.scoped='/var/run/ponwrt-fwupdate-dnsmasq.conf'
local function must(v,msg)if not v then error(msg,0)end return v end
local function nonwritable(mode)
 return type(mode)=='number' and mode%10%4<2 and math.floor(mode/10)%10%4<2
end
local function id(s)
 return type(s)=='string' and #s>0 and #s<=64 and s:match('^[A-Za-z0-9_%-]+$') and s or nil
end
function M.valid_dir(path)
 if path==M.legacy then return path end
 if type(path)=='string' and id(path:match('^/tmp/dnsmasq%.([^/]+)%.d$'))then return path end
end
function M.safe_dir(F,path,absent)
 must(M.valid_dir(path),'不支持的 dnsmasq 配置目录')
 local s=F.lstat(path)
 if not s and absent then return false end
 must(s and s.type=='dir' and s.uid==0 and nonwritable(s.modedec),'dnsmasq 实例配置目录缺失、为链接或可被非 root 写入')
 return true
end
local function safe_parent(F)
 local tmp=F.lstat('/tmp')
 must(tmp and tmp.type=='dir' and tmp.uid==0 and (nonwritable(tmp.modedec) or tmp.modestr and tmp.modestr:match('[tT]$')),'系统临时目录不可用')
 local v=F.lstat('/var')
 must(v and v.uid==0 and (v.type=='dir' and nonwritable(v.modedec) or v.type=='lnk' and (F.readlink('/var')=='tmp' or F.readlink('/var')=='/tmp')),'系统 dnsmasq 运行目录不可用')
 local etc=F.lstat('/var/etc')
 must(etc and etc.type=='dir' and etc.uid==0 and nonwritable(etc.modedec),'系统 dnsmasq 配置目录不可用')
end
local function safe_config(F,path)
 local s=F.lstat(path)
 must(s and s.type=='reg' and s.uid==0 and s.nlink==1 and s.size>0 and s.size<=262144 and nonwritable(s.modedec),'dnsmasq 生成配置不可安全读取')
 local content=F.readfile(path)
 return must(type(content)=='string' and #content==s.size and not content:find('\0',1,true) and content,'dnsmasq 生成配置不可读取')
end
local function argv(raw)
 must(type(raw)=='string' and #raw>0 and #raw<=16384,'dnsmasq 进程参数不可读取')
 local args={}
 for a in raw:gmatch('[^%z]+')do args[#args+1]=a end
 return args
end
function M.discover(F,pids)
 safe_parent(F)
 must(type(pids)=='string' and #pids<=512 and pids:match('^[%d%s]+$'),'dnsmasq 未运行')
 local paths,seen={},{};local count=0
 for pid in pids:gmatch('%d+')do
  must(#pid<=10,'dnsmasq PID 无效')
  count=count+1;must(count<=32,'dnsmasq 进程过多')
  local args=argv(F.readfile('/proc/'..pid..'/cmdline'))
  local first=1
  local function is_dnsmasq(a)return a=='/usr/sbin/dnsmasq' or a=='/usr/bin/dnsmasq' or a=='dnsmasq'end
  if not is_dnsmasq(args[1])then
   -- procd ujail uses its own -C <seccomp JSON> before the -- separator.
   -- Only parse the actual DNS argv after that boundary.
   must(args[1]=='/sbin/ujail' or args[1]=='/usr/sbin/ujail' or args[1]=='ujail','无法确认 dnsmasq 进程身份')
   first=nil
   for i,a in ipairs(args)do if a=='--' and is_dnsmasq(args[i+1])then first=i+1;break end end
   must(first,'无法确认 dnsmasq jail 实例')
  end
  local found,scoped={},false
  for i=first+1,#args do local a=args[i]
   local p
   if a=='-C' or a=='--conf-file'then p=args[i+1]
   elseif a:match('^--conf%-file=')then p=a:sub(13)
   elseif a:match('^-C/')then p=a:sub(3)end
   if p then
    local name=p:match('^/var/etc/dnsmasq%.conf%.([^/]+)$')
    if id(name)then found[p]=name
    elseif p==M.scoped then scoped=true
    else error('存在无法确认的 dnsmasq 实例配置',0)end
   end
  end
  if scoped then
   -- Skip only our exact private scoped daemon, not a foreign service.
   local s=F.lstat(M.scoped)
   local f=F.lstat('/var/run/ponwrt-fwupdate-dnsmasq.pid')
   local owner=f and f.type=='reg' and f.uid==0 and f.nlink==1 and nonwritable(f.modedec) and type(f.size)=='number' and f.size<=32 and F.readfile('/var/run/ponwrt-fwupdate-dnsmasq.pid')
   must(not next(found) and first==1 and is_dnsmasq(args[1]) and args[2]=='--conf-file='..M.scoped and s and s.type=='reg' and s.uid==0 and s.nlink==1 and s.modedec==600 and f and f.type=='reg' and f.uid==0 and f.nlink==1 and nonwritable(f.modedec) and type(owner)=='string' and owner:match('^(%d+)%s*$')==pid,'专用 DNS 进程身份无法确认')
  else
   local path,name=next(found)
   must(path and not next(found,path),'dnsmasq 进程未使用唯一原生实例配置')
   if not seen[path]then seen[path]=true;paths[#paths+1]={path=path,id=name}end
  end
 end
 must(count>0 and #paths==1,'存在多个或无法确认的原生 dnsmasq 实例')
 local item=paths[1];local raw=safe_config(F,item.path)
 local includes,local_service,lan={},false,false
 for line in raw:gmatch('[^\n]+')do
  line=line:gsub('\r$','')
  local path=line:match('^conf%-dir=(.+)$')
  if path then includes[#includes+1]=path end
  if line=='local-service' or line=='local-service=net'then local_service=true end
  if line=='interface=br-lan'then lan=true end
 end
 must(#includes==1,'当前 dnsmasq 未明确使用唯一的配置目录')
 local dir=includes[1]
 -- Native init uses /tmp/dnsmasq.<UCI section>.d. Explicitly configured
 -- legacy /tmp/dnsmasq.d is also supported; arbitrary UCI dirs/filters are not.
 must(dir=='/tmp/dnsmasq.'..item.id..'.d' or dir==M.legacy,'当前 dnsmasq 使用自定义或非原生配置目录')
 M.safe_dir(F,dir)
 return {dir=dir,config=item.path,local_only=local_service or lan}
end
function M.same(a,b)return a and b and a.dir==b.dir and a.config==b.config end
-- procd restart may briefly have no worker, or both old/new jailed PIDs.
-- Wait only for the exact same native instance; never accept a different one.
function M.wait_same(expect,discover,sleep)
 for attempt=1,10 do
  local ok,actual=pcall(discover)
  if ok then return M.same(expect,actual)end
  if attempt<10 then sleep()end
 end
 return false
end
return M
