-- SPDX-License-Identifier: Apache-2.0
-- Shared strict public HTTP(S) URI grammar. No network activity here.
local M={}
local function must(v,m) if not v then error(m or "Invalid OTT source",0) end return v end
local function ip4(s)
 if type(s)~="string" then return end
 local a,b,c,d=s:match("^([0-9]+)%.([0-9]+)%.([0-9]+)%.([0-9]+)$")
 if not a then return end
 local r={};for _,v in ipairs({a,b,c,d}) do local n=tonumber(v);if #v>3 or not n or n>255 or tostring(n)~=v then return end;r[#r+1]=n end
 return r
end
M.ip4=ip4
function M.public4(s)
 local r=ip4(s);if not r then return false end
 local a,b,c=r[1],r[2],r[3]
 -- Deny IANA non-global/special purpose space conservatively, including
 -- all 192.0.0/24, documentation, benchmarking, multicast/reserved,
 -- carrier NAT, cloud metadata/link-local, and private/loopback ranges.
 if a==0 or a==10 or a==127 or a>=224 or (a==100 and b>=64 and b<=127) or (a==169 and b==254) or (a==172 and b>=16 and b<=31) or (a==192 and (b==168 or b==0 or (b==88 and c==99))) or (a==198 and (b==18 or b==19 or (b==51 and c==100))) or (a==203 and b==0 and c==113) then return false end
 return true
end
local function host_ok(h)
 if type(h)~="string" or #h>253 or not h:find(".",1,true) or h:find("..",1,true) or h:sub(-1)=="." then return false end
 if ip4(h) then return M.public4(h) end
 if h:match("^[0-9%.]+$") then return false end
 local numeric=true
 for x in h:gmatch("[^.]+") do
  if #x>63 or not x:match("^[A-Za-z0-9][A-Za-z0-9%-]*$") or x:sub(-1)=="-" then return false end
  if not x:match("^%d+$") and not x:match("^0[xX][0-9a-fA-F]+$") then numeric=false end
 end
 if numeric or not h:match("%.[A-Za-z][A-Za-z0-9%-]*$") then return false end
 local l=h:lower()
 for _,s in ipairs({".lan",".local",".localhost",".internal",".home.arpa",".invalid",".test",".onion"}) do if l:sub(-#s)==s then return false end end
 return true
end
M.host_ok=host_ok
local function safe_octets(s,ispath)
 if not s:match("^[A-Za-z0-9%-%._~!$&'()*+,;=:@%%/?]*$") then return false end
 local i=1
 while i<=#s do
  if s:sub(i,i)=="%" then
   local h=s:sub(i+1,i+2);if #h~=2 or not h:match("^[a-fA-F0-9]+$") then return false end
   local b=tonumber(h,16)
   if b<=32 or b==127 or b==92 or b==35 or (ispath and (b==46 or b==47 or b==63 or b==37 or b==58 or b==64)) then return false end
   i=i+3
  else i=i+1 end
 end
 return true
end
-- Explicit segment comparison, not URL normalisation (no encoded dot/slash).
local function path_ok(p)
 if type(p)~="string" or p:sub(1,1)~="/" or p:find("//",1,true) or p:find("?",1,true) or not safe_octets(p,true) then return false end
 for s in p:gmatch("[^/]+") do if s=="." or s==".." then return false end end
 return true
end
function M.url(raw)
 if type(raw)~="string" or #raw<12 or #raw>2048 or raw:find("[%z\1-\32\127-\255#\\]") then return nil end
 local scheme,authority,tail=raw:match("^(https?)://([^/]+)(/.*)$")
 if not scheme or authority:find("@",1,true) then return nil end
 local host,port=authority:match("^([^:]+):(%d+)$")
 if not host then if authority:find(":",1,true) then return nil end;host=authority end
 if not host_ok(host) then return nil end
 host=host:lower()
 local default=scheme=="https" and 443 or 80
 if port then local n=tonumber(port);if not n or tostring(n)~=port or n~=default and (n<1024 or n>65535) then return nil end;port=n else port=default end
 local path,query=tail:match("^([^?]+)%?(.*)$")
 if not path then path=tail end
 if not path_ok(path) or query and not safe_octets(query,false) then return nil end
 local origin=scheme.."://"..host..(port==default and "" or ":"..port)
 local normalized=origin..path..(query and "?"..query or "")
 return {raw=normalized,scheme=scheme,host=host,port=port,origin=origin,path=path,query=query,base=path:match("^(.*[/])") or "/",kind=path:lower():match("%.m3u8$") and "hls" or "ts"}
end
-- Resolve and pin every A answer to the actual Internet WAN. Never admit a
-- private/special address, local route, VPN or management interface.
local function q(s)return "'"..s:gsub("'","'\\''").."'" end
M.quote=q
function M.public_target(u,capture,jcap)
 local list={}
 if M.ip4(u.host) then list[1]=u.host
 else
  local ans=capture("dig +time=2 +tries=1 +short A "..q(u.host),16384)
  for v in ans:gmatch("[^\n]+") do
   if M.ip4(v) then list[#list+1]=v;must(#list<=16,"Too many DNS answers")
   else must(v:sub(-1)=="." and M.host_ok(v:sub(1,-2)),"Unsafe DNS answer") end
  end
 end
 must(#list>0,"OTT needs an IPv4 public DNS answer")
 for _,v in ipairs(list) do must(M.public4(v),"Private, CGNAT or special-use address rejected") end
 local wan=jcap("ubus call network.interface.wan status")
 local dev=wan.l3_device
 must(wan.up==true and type(dev)=="string" and #dev<=32 and dev:match("^[A-Za-z0-9_.:%-]+$") and dev~="lo" and dev~="br-lan" and not dev:match("^zt"),"Public WAN route unavailable")
 for _,v in ipairs(list) do
  local route=capture("ip -4 route get "..v,4096)
  must(not route:match("^local%s") and not route:match("^broadcast%s") and not route:match("^multicast%s") and route:match("%sdev%s+([A-Za-z0-9_.:%-]+)")==dev,"OTT route is not the public internet WAN")
 end
 return list[1],dev
end
return M
