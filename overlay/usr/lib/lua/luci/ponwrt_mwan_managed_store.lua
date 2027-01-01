-- SPDX-License-Identifier: MIT
-- Native durable storage/CAS adapter for managed offload candidate.
local nx=require'nixio'
local fs=require'nixio.fs'
local j=require'luci.jsonc'
local uci=require'uci'
local model=require'luci.ponwrt_mwan_managed'
local M={}
local names={'flow_offloading','flow_offloading_hw'}
local function sync(path)
 local f=nx.open(path,'r');if not f then return false end
 local ok=f:sync();f:close();return ok
end
function M.new(dir,conf,savedir,uid)
 dir=dir or '/etc/ponwrt-multiwan'
 conf=conf or '/etc/config'
 savedir=savedir or '/tmp/ponwrt-multiwan-managed-uci'
 uid=uid or 0
 local parent=dir:match('^(.*)/[^/]+$')
 local path=dir..'/offload-transaction.json'
 local tmp=path..'.tmp'
 local function safe(p,kind,mode)
  local s=fs.lstat(p)
  return s and s.uid==uid and s.type==kind and s.modedec==mode and (kind~='reg' or s.nlink==1)
 end
 local function ready(create)
  if not fs.lstat(dir) then
   if not create or not fs.mkdir(dir,'700') or not sync(parent) then return false end
  end
  return safe(dir,'dir',700)
 end
 local function get()
  if not fs.lstat(dir) then return nil end
  if not ready(false) then return nil,'journal-unsafe' end
  if not fs.lstat(path) then return nil end
  if not safe(path,'reg',600) then return nil,'journal-unsafe' end
  local st=fs.lstat(path)
  if st.size>16385 then return nil,'journal-invalid' end
  local ok,t=pcall(j.parse,fs.readfile(path) or '')
  if not ok or not model.valid(t) then return nil,'journal-invalid' end
  return t
 end
 local function put(t)
  if not model.valid(t) or not ready(true) then return false end
  if fs.lstat(path) and not safe(path,'reg',600) then return false end
  if fs.lstat(tmp) and (not safe(tmp,'reg',600) or not fs.unlink(tmp)) then return false end
  local f=nx.open(tmp,'w','600');if not f then return false end
  local raw=j.stringify(t)
  local ok=raw and f:writeall(raw) and f:sync();f:close()
  if not ok or not safe(tmp,'reg',600) or not fs.rename(tmp,path) then return false end
  return sync(dir)
 end
 local function remove()
  if not ready(false) then return false end
  if fs.lstat(path) and (not safe(path,'reg',600) or not fs.unlink(path)) then return false end
  return sync(dir)
 end
 local function fields(c,section)
  local found,count=nil,0
  c:foreach('firewall','defaults',function(d) count=count+1;found=d end)
  if count~=1 or type(found['.name'])~='string' or section and found['.name']~=section then return nil end
  local out={}
  for _,k in ipairs(names) do
   local v=found[k]
   if v~=nil and v~='0' and v~='1' then return nil end
   out[k]={present=v~=nil,value=v}
  end
  return out,found['.name']
 end
 local function cursor()
  if not fs.lstat(savedir) and not fs.mkdir(savedir,'700') then return nil end
  if not safe(savedir,'dir',700) then return nil end
  return uci.cursor(conf,savedir)
 end
 local function inspect(section)
  local c=cursor();if not c then return nil end
  return fields(c,section)
 end
 local function cas(section,old,new)
  local c=cursor();if not c then return false end
  -- Discard only this adapter's own uncommitted firewall changes after crash.
  c:revert('firewall')
  if not model.equal(fields(c,section),old) then return false end
  for _,k in ipairs(names) do
   local ok
   if new[k].present then ok=c:set('firewall',section,k,new[k].value)
   elseif c:get('firewall',section,k)~=nil then ok=c:delete('firewall',section,k)
   else ok=true end
   if not ok then c:revert('firewall');return false end
  end
  if not c:save('firewall') or not c:commit('firewall') or not sync(conf..'/firewall') or not sync(conf) then return false end
  return model.equal(inspect(section),new)
 end
 local function generation()
  local f=nx.open('/dev/urandom','r');if not f then return nil end
  local raw=f:read(16);f:close()
  if not raw or #raw~=16 then return nil end
  return (raw:gsub('.',function(v)return string.format('%02x',v:byte())end))
 end
 return {get=get,put=put,remove=remove,fields=inspect,cas=cas,generation=generation}
end
return M
