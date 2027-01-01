-- SPDX-License-Identifier: Apache-2.0
-- Local M3U parser: IPv4 UDP/RTP multicast or original HTTP(S) unicast URI.
-- No media/EPG/logo fetching, client directives, URL rewriting of OTT.
local M={}
local function must(v,msg) if not v then error(msg,0) end return v end
function M.ip4(s)
 if type(s)~="string" then return nil end
 local a,b,c,d=s:match("^([0-9]+)%.([0-9]+)%.([0-9]+)%.([0-9]+)$")
 if not a then return nil end
 local n={}
 for _,x in ipairs({a,b,c,d}) do
  if #x>3 or tonumber(x)>255 or tostring(tonumber(x))~=x then return nil end
  n[#n+1]=tonumber(x)
 end
 return ((n[1]*256+n[2])*256+n[3])*256+n[4],n[1]
end
-- Strict UTF-8 (including overlong encodings and surrogate rejection);
-- reject C0/C1/control/bidi controls in names and URLs. LF/CR are handled by
-- the playlist line parser, never in a URI or exported field.
local function utf8(s,lines)
 if type(s)~="string" then return false end
 local i=1
 while i<=#s do
  local b=s:byte(i);local n,c
  if b<128 then n=1;c=b
  elseif b>=194 and b<=223 then n=2;c=b-192
  elseif b>=224 and b<=239 then n=3;c=b-224
  elseif b>=240 and b<=244 then n=4;c=b-240
  else return false end
  if i+n-1>#s then return false end
  for j=1,n-1 do local x=s:byte(i+j);if x<128 or x>191 then return false end;c=c*64+x-128 end
  if (n==2 and c<128) or (n==3 and c<2048) or (n==4 and c<65536) or c>1114111 or (c>=55296 and c<=57343) then return false end
  if (c<32 and not (lines and (c==10 or c==13))) or c==127 or c>=128 and c<=159 or c>=8234 and c<=8238 or c>=8294 and c<=8297 then return false end
  i=i+n
 end
 return true
end
local function safe(s,max)
 return type(s)=="string" and #s>0 and #s<=max and utf8(s,false) and not s:find('[<>"\\]')
end
local function port(s)
 return s==nil or (#s<=5 and s:match("^%d+$") and tonumber(s)>=1 and tonumber(s)<=65535 and tostring(tonumber(s))==s)
end
local function ipv6(s)
 if #s<2 or #s>45 or s:find("[^%x:.]") or s:find(":::",1,true) then return false end
 local embedded=s:match("([^:]+)$")
 if embedded and embedded:find(".",1,true) then
  if not M.ip4(embedded) then return false end
  s=s:sub(1,#s-#embedded).."0:0"
 end
 local first=s:find("::",1,true)
 if first and s:find("::",first+2,true) then return false end
 local function count(v)
  if v=="" then return 0 end
  if v:sub(1,1)==":" or v:sub(-1)==":" then return nil end
  local n=0
  for w in v:gmatch("[^:]+") do if #w>4 or not w:match("^%x+$") then return nil end;n=n+1 end
  return n
 end
 if first then local a,b=count(s:sub(1,first-1)),count(s:sub(first+2));return a and b and a+b<8 end
 return count(s)==8
end
-- IPv6 multicast literals must be bracketed. Canonical eight-hextet
-- spelling keeps browser/local import IDs identical across equivalent input.
local function canonical_group6(s)
 if not ipv6(s) or s:find('.',1,true) then return nil end
 local first=s:find("::",1,true)
 local a,b={},{}
 local function parts(t,v) for w in v:gmatch("[^:]+") do t[#t+1]=tonumber(w,16) end end
 if first then parts(a,s:sub(1,first-1));parts(b,s:sub(first+2));while #a+#b<8 do a[#a+1]=0 end;for _,w in ipairs(b) do a[#a+1]=w end
 else parts(a,s) end
 if #a~=8 or math.floor(a[1]/256)~=255 or a[1]%16<3 or a[1]%16>14 then return nil end
 local out={};for _,w in ipairs(a) do out[#out+1]=string.format("%x",w) end
 return table.concat(out,":")
end
function M.channel(s)
 if type(s)~="string" then return nil end
 local proto,ip,p=s:match("^(%a+)://@?([%d%.]+):(%d+)$")
 if proto then
  local _,a=M.ip4(ip)
  if not a or a<224 or a>239 then return nil end
 else
  proto,ip,p=s:match("^(%a+)://@?%[([%x:]+)%]:(%d+)$")
  if not ip then return nil end
  ip=canonical_group6(ip);if not ip then return nil end;ip="["..ip.."]"
 end
 if (proto~="udp" and proto~="rtp") or not port(p) then return nil end
 return proto.."/"..ip..":"..p
end
local function hostname(s)
 if #s==0 or #s>253 then return false end
 if s:match("^[%d%.]+$") then return M.ip4(s)~=nil end
 s=s:gsub("%.$","")
 if s=="" or s:sub(1,1)=="." or s:find("..",1,true) then return false end
 for l in s:gmatch("[^.]+") do
  if #l>63 or not l:match("^[A-Za-z0-9][A-Za-z0-9%-]*$") or l:sub(-1)=="-" then return false end
 end
 return true
end
function M.http_url(s)
 -- ASCII RFC3986 URI; non-ASCII components must already be percent encoded.
 -- Never normalize/rewrite a signed URL or reveal it in an error. No userinfo.
 if type(s)~="string" or #s<8 or #s>4096 or not utf8(s,false) or s:find("[^A-Za-z0-9%-%._~:/%?#%[%]@!$&'()*+,;=%%]") then return nil end
 local scheme,rest=s:match("^([A-Za-z]+)://(.+)$")
 scheme=scheme and scheme:lower()
 if scheme~="http" and scheme~="https" then return nil end
 local authority,suffix=rest:match("^([^/?#]+)(.*)$")
 if not authority or authority:find("@",1,true) or authority:find("%%") then return nil end
 local h,p,valid
 if authority:sub(1,1)=="[" then
  h,p=authority:match("^%[([^%]]+)%]:(%d+)$")
  if not h then h=authority:match("^%[([^%]]+)%]$") end
  valid=h and ipv6(h)
 else
  h,p=authority:match("^([^:]+):(%d+)$")
  if not h then h=authority:match("^([^:]+)$") end
  valid=h and hostname(h)
 end
 if not valid or not port(p) then return nil end
 local fragment=suffix:find("#",1,true)
 if fragment and suffix:find("#",fragment+1,true) then return nil end
 local i=1
 while true do
  i=s:find("%",i,true);if not i then break end
  local x=s:sub(i+1,i+2);if #x~=2 or not x:match("^%x%x$") then return nil end
  local v=tonumber(x,16);if v<32 or v==127 then return nil end;i=i+3
 end
 return scheme
end
local function split_extinf(l)
 -- The first comma outside quoted metadata separates the channel name.
 local quoted=false
 for i=9,#l do
  local ch=l:sub(i,i)
  if ch=='"' then quoted=not quoted
  elseif ch==',' and not quoted then return l:sub(9,i-1),l:sub(i+1) end
 end
end
function M.parse(raw)
 must(type(raw)=="string" and #raw<=262144,"M3U 最大 256 KiB")
 raw=raw:gsub("^\239\187\191",""):gsub("\r\n","\n")
 must(utf8(raw,true) and not raw:find("\r",1,true),"无效 UTF-8 或控制字符")
 local rows,pending,header={},nil,false
 for l in (raw.."\n"):gmatch("([^\n]*)\n") do
  if l~="" then
   must(#l<=8192,"M3U 行过长")
   if not header then
    -- EPG/header annotations are discarded (never fetched or exported).
    must(l=="#EXTM3U" or l:match("^#EXTM3U +[^<>\\]+$"),"需要标准 #EXTM3U 文件头");header=true
   elseif l:sub(1,8)=="#EXTINF:" then
    must(not pending,"缺少频道地址")
    local meta,name=split_extinf(l)
    local group=meta and meta:match('group%-title="([^"]*)"') or "未分组"
    if group=="" then group="未分组" end
    must(safe(name,200) and safe(group,100),"无效频道名称或分组")
    pending={name=name,group=group}
   elseif l:sub(1,1)=="#" then
    -- Existing security boundary: no HLS master/VLC/Kodi executable or
    -- HTTP-header directives. Benign metadata in EXTINF is discarded.
    must(not l:match("^#EXT") and not l:match("^#KODI"),"不支持 HLS/VLC/Kodi 指令")
   else
    local ch,kind=M.channel(l),M.http_url(l)
    must((ch or kind) and pending,"需要 #EXTINF 与合法 UDP/RTP 组播或 HTTP(S) 单播地址")
    if ch then pending.channel=ch;pending.kind="multicast"
    else pending.url=l;pending.kind=kind end
    rows[#rows+1]=pending;pending=nil
    must(#rows<=500,"每个来源最多 500 个频道")
   end
  end
 end
 must(header and not pending and #rows>0,"没有完整频道")
 return rows
end
function M.counts(rows)
 local n={multicast=0,http=0,https=0}
 for _,r in ipairs(rows) do local k=r.kind or "multicast";n[k]=(n[k] or 0)+1 end
 return n
end
function M.public_rows(rows)
 local out={}
 for _,r in ipairs(rows) do
  -- HTTP(S) URI may contain a bearer token; list/status never returns it.
  out[#out+1]={name=r.name,group=r.group,kind=r.kind or "multicast",channel=r.channel}
 end
 return out
end
function M.same_subnet(ip,base,mask)
 local x=M.ip4(ip);local y=M.ip4(base);mask=tonumber(mask)
 if not x or not y or not mask or mask<8 or mask>32 or mask%1~=0 then return false end
 local factor=2^(32-mask)
 return math.floor(x/factor)==math.floor(y/factor) and x~=y
end
function M.private4(s)
 local v,a=M.ip4(s);if not v then return false end
 local b=math.floor(v/65536)%256
 return a==10 or (a==172 and b>=16 and b<=31) or (a==192 and b==168)
end
function M.export(rows,base)
 local lines={"#EXTM3U"}
 for _,r in ipairs(rows) do
  must(safe(r.name,200) and safe(r.group,100),"无效频道名称")
  lines[#lines+1]='#EXTINF:-1 group-title="'..r.group..'",'..r.name
  if r.kind=="http" or r.kind=="https" then
   must(M.http_url(r.url)==r.kind,"无效单播地址")
   lines[#lines+1]=r.url -- untouched query/path/percent encoding, NEVER udpxy
  else
   local ch=must(type(r.channel)=="string" and M.channel(r.channel:gsub("^([^/]+)/","%1://"))==r.channel and r.channel,"无效组播频道")
   local direct=r.channel:gsub("^(udp)/","%1://@"):gsub("^(rtp)/","%1://@")
   must(M.channel(direct)==r.channel,"无效组播地址")
   lines[#lines+1]=base and base.."/"..r.channel or direct
  end
 end
 return table.concat(lines,"\n").."\n"
end
return M
