-- SPDX-License-Identifier: MIT
-- Display-only graph; no network/firewall/identity operations.
local M={}
local MAX=96
local function str(s,n) return type(s)=='string' and #s<=n and not s:find('[%z\1-\31\127<>]') end
local function id(s) return type(s)=='string' and #s<=80 and s:match('^n%-[a-zA-Z0-9_-]+$') end
local function mac(s) return type(s)=='string' and s:match('^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$') and s==s:lower() end
local fields={id=true,kind=true,name=true,model=true,ssid=true,device=true,mac=true,parent=true,port=true,icon=true}
local icons={auto=true,devices=true,phone=true,watch=true,laptop=true,tablet=true,tv=true,projector=true,speaker=true,game=true,handheld=true,switch=true,ap=true,mediaplayer=true,router=true,nas=true,printer=true,camera=true,iot=true,box=true}
local kinds={switch=true,ap=true,router=true,terminal=true,other=true}
function M.validate(g,ports)
 if type(g)~='table' then return nil end
 local map,seen,arr={}, {},{}
 local n=#g;if n>MAX then return nil end
 for k in pairs(g)do if type(k)~='number' or k<1 or k>n or k%1~=0 then return nil end end
 for i=1,n do
  local v=g[i]
  if type(v)~='table' or not id(v.id) or map[v.id] or not kinds[v.kind] or not str(v.name,160) or not str(v.model,160) or not str(v.ssid,128) or not str(v.port,96) or not str(v.parent,80) or not str(v.device,64) or not str(v.mac,17) then return nil end
  for k in pairs(v)do if not fields[k] then return nil end end
  if v.icon~=nil and (type(v.icon)~='string' or not icons[v.icon]) then return nil end
  if v.device~='' or v.mac~='' then
   if not v.device:match('^[A-Za-z0-9_.:-]+$') or not mac(v.mac) or seen[v.mac] then return nil end;seen[v.mac]=true
  elseif v.kind=='terminal' then return nil end
  if v.ssid~='' and v.kind~='ap' then return nil end
  map[v.id]=v;arr[i]=v
 end
 for _,v in ipairs(arr)do
  local p=v.parent
  if p~='' and not ports[p] and (not map[p] or map[p].kind=='terminal') then return nil end
  local depth,visited=0,{[v.id]=true}
  while map[p] do
   if visited[p] then return nil end
   visited[p]=true;depth=depth+1;if depth>6 then return nil end
   p=map[p].parent
  end
 end
 return arr
end
-- Positions are display-only and independent of graph/identity. Auto nodes
-- and the reserved native local AP can be moved without being persisted as
-- a manual graph node. Integers are normalized to 0..10000.
function M.positions(p)
 if type(p)~='table' then return nil end
 local n=0
 for k,v in pairs(p) do
  n=n+1
  if n>MAX or not (k=='local-ap' or id(k)) or type(v)~='table' then return nil end
  for q in pairs(v) do if q~='x' and q~='y' then return nil end end
  for _,q in ipairs({'x','y'}) do local a=v[q];if type(a)~='number' or a%1~=0 or a<0 or a>10000 then return nil end end
 end
 return p
end
return M
