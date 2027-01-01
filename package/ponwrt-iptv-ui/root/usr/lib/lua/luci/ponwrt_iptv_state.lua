-- SPDX-License-Identifier: Apache-2.0
-- Native luci.jsonc.stringify treats repeated table identities as cycles,
-- emitting null at the second occurrence. IPTV preview/pending/managed state
-- deliberately shares file snapshots and service records in memory. Detach
-- every occurrence (not just each distinct identity) before serialization,
-- and prove that the decoded value preserves every field and byte.
local M={}
local function detach(value,ancestors,depth)
 local kind=type(value)
 if kind~="table" then
  assert(kind=="string" or kind=="number" or kind=="boolean","Invalid IPTV state value")
  return value
 end
 assert(depth<=48,"IPTV state too deeply nested")
 assert(not ancestors[value],"Cyclic IPTV state")
 ancestors[value]=true
 local fresh={}
 for k,v in pairs(value) do
  assert(type(k)=="string" or type(k)=="number" and k>=1 and k%1==0,"Invalid IPTV state key")
  fresh[k]=detach(v,ancestors,depth+1)
 end
 ancestors[value]=nil
 return fresh
end
local function equal(a,b)
 if type(a)~=type(b) then return false end
 if type(a)~="table" then return a==b end
 for k,v in pairs(a) do if not equal(v,b[k]) then return false end end
 for k in pairs(b) do if a[k]==nil then return false end end
 return true
end
function M.encode(value,json,limit)
 assert(type(value)=="table","Invalid IPTV state")
 local data=json.stringify(detach(value,{},0))
 assert(type(data)=="string","Cannot encode IPTV state")
 assert(#data<=(limit or 24*1024*1024),"IPTV state too large")
 assert(equal(value,json.parse(data)),"IPTV state serialization lost fields or bytes")
 return data
end
return M
