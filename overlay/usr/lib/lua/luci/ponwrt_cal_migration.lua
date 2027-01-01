-- SPDX-License-Identifier: MIT
-- First-install receipt consumer. No RPC creates a receipt or writes board data.
-- Only an authenticated same-device migration writer can issue the root file.
local F=require("nixio.fs")
local M={}
local BOARD="nokia,xg-040g-md-ubi"
local LAYOUT="nokia-md-ubi-bosa-ri-v1"
local SIZE=262144
local LIMIT=1024
local NAMES={"bosa","ri"}

local function keys(t,allowed,n)
 if type(t)~="table" then return false end
 local count=0
 for k in pairs(t) do
  if not allowed[k] then return false end
  count=count+1
 end
 return count==n
end

local function hex(s,n)
 return type(s)=="string" and #s==n and not s:find("[^0-9a-f]")
end

-- JSONC accepts duplicate keys and trailing input, and maps JSON null to
-- Lua nil. The v1 format uses only objects, arrays, unescaped strings, and
-- nonnegative integers. Decode that bounded subset without losing fields.
local function decode(bytes)
 local pos=1
 local function ws() pos=bytes:match("^[ \t\r\n]*()",pos) end
 local function literal(c)
  if bytes:sub(pos,pos)~=c then return false end
  pos=pos+1
  return true
 end
 local function str()
  local v,last=bytes:match('^"([^"\\%c]*)"()',pos)
  if v then pos=last end
  return v
 end
 local function value(depth)
  if depth>4 then return nil end
  ws()
  local object=literal("{")
  if object or literal("[") then
   local t,n={},0
   local endc=object and "}" or "]"
   ws()
   if literal(endc) then return t end
   while true do
    local k
    if object then
     k=str();ws()
     if k==nil or t[k]~=nil or not literal(":") then return nil end
    else
     n=n+1;k=n
    end
    local v=value(depth+1)
    if v==nil then return nil end
    t[k]=v
    ws()
    if literal(endc) then return t end
    if not literal(",") then return nil end
    ws()
   end
  end
  local v=str()
  if v then return v end
  local digits,last=bytes:match("^(%d+)()",pos)
  if not digits or #digits>9 or (#digits>1 and digits:sub(1,1)=="0") then return nil end
  pos=last
  return tonumber(digits)
 end
 local r=value(1)
 ws()
 if pos==#bytes+1 then return r end
end

local function load(S)
 local dir=F.lstat(S.REG)
 if not (dir and dir.type=="dir" and dir.uid==0 and dir.gid==0 and dir.modedec==700) then return nil end
 local path=S.REG.."/migration-receipt.json"
 local st=F.lstat(path)
 if not (st and st.type=="reg" and st.uid==0 and st.gid==0 and st.nlink==1 and st.modedec==600 and st.size>0 and st.size<=LIMIT) then return nil end
 local r=decode(S.get(path,LIMIT))
 if not keys(r,{schema=true,board=true,layout=true,transaction_id=true,state=true,partitions=true,provenance=true},7)
  or r.schema~="graphite-first-install-receipt-v1" or r.board~=BOARD or r.layout~=LAYOUT
  or not hex(r.transaction_id,32) or r.state~="restored-readback" or r.provenance~="same-session-stock-export"
  or not keys(r.partitions,{[1]=true,[2]=true},2) then return nil end
 local sums={}
 for _,p in ipairs(r.partitions) do
  if not keys(p,{name=true,bytes=true,sha256=true},3)
   or (p.name~="bosa" and p.name~="ri") or p.bytes~=SIZE or not hex(p.sha256,64)
   or sums[p.name] then return nil end
  sums[p.name]=p.sha256
 end
 return sums
end

-- Hash the already double-read, geometry-bound logical bytes. This private
-- RAM file exists only during the request, never under /etc or on flash.
local function hashes(S,raw,expected)
 if not S.dir(S.TMP,true) then return false end
 local entropy=S.rnd()
 if not hex(entropy,32) then return false end
 local tmp=S.TMP.."/migration-"..entropy
 if F.lstat(tmp) or F.lstat(tmp..".next") then return false end
 local ok,matched=pcall(function()
  for _,name in ipairs(NAMES) do
   S.put(tmp,raw[name])
   if S.sha(tmp)~=expected[name] then return false end
  end
  return true
 end)
 local clean=true
 for _,path in ipairs({tmp,tmp..".next"}) do
  if F.lstat(path) and not F.unlink(path) then clean=false end
 end
 return ok and matched==true and clean
end

function M.matches(S,raw,enrolled)
 -- This module is reached only after the exact standard-MD geometry probe,
 -- no quarantine, two identical full reads, FF-tail and pair-format checks.
 local ok,result=pcall(function()
  if S.profile~="nokia_xg-040g-md-ubi" or type(raw.bosa)~="string" or #raw.bosa~=SIZE
   or type(raw.ri)~="string" or #raw.ri~=SIZE then return false end
  local expected=load(S)
  if not expected then return false end
  if enrolled and (enrolled.bosa~=expected.bosa or enrolled.ri~=expected.ri) then return false end
  return hashes(S,raw,expected)
 end)
 -- Absent, unreadable, or mismatching receipts are intentionally silent.
 return ok and result==true
end

return M
