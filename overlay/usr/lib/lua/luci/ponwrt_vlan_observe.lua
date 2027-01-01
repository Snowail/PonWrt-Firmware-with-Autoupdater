-- SPDX-License-Identifier: MIT
-- Passive Ethernet-header aggregation. No packet addresses or raw capture leave this module.
local M={limit=256,snaplen=96,dhcp_snaplen=384,seconds=5,max_rows=64}
local function u16(s,p)
 local a,b=s:byte(p,p+1);if not b then return nil end
 return a*256+b
end
local function uint(s,p,n,little)
 if p+n-1>#s then return nil end
 local x=0
 if little then for i=n-1,0,-1 do x=x*256+s:byte(p+i) end
 else for i=0,n-1 do x=x*256+s:byte(p+i) end end
 return x
end
local function ipv4(s,p)
 local v=s:byte(p)
 if not v or math.floor(v/16)~=4 or p+19>#s then return 'other' end
 local len=(v%16)*4;if len<20 or p+len-1>#s then return 'other' end
 local proto,dst=s:byte(p+9),s:byte(p+16)
 if proto==2 then return 'igmp' end
 if proto==17 then
  local fragment=u16(s,p+6)
  if fragment%8192==0 then
   local a,b=u16(s,p+len),u16(s,p+len+2)
   if a==67 and b==68 or a==68 and b==67 then return 'dhcp' end
  end
  if dst>=224 and dst<=239 then return 'multicast4' end
 end
 return 'ipv4'
end
local function ipv6(s,p)
 local v=s:byte(p)
 if not v or math.floor(v/16)~=6 or p+39>#s then return 'other' end
 local nxt,off,mcast=s:byte(p+6),p+40,s:byte(p+24)==255
 -- MLD uses Hop-by-Hop options. Walk only standard bounded extension headers.
 for _=1,4 do
  if nxt==0 or nxt==43 or nxt==60 then
   local n,l=s:byte(off,off+1);if not l then return 'ipv6' end
   off=off+(l+1)*8;nxt=n
  elseif nxt==44 then
   local n=s:byte(off);local f=u16(s,off+2);if not f or f>=8 then return 'ipv6' end
   off=off+8;nxt=n
  else break end
 end
 if nxt==58 then
  local k=s:byte(off);if k==130 or k==131 or k==132 or k==143 then return 'mld' end
 elseif nxt==17 then
  local a,b=u16(s,off),u16(s,off+2)
  if a==546 and b==547 or a==547 and b==546 then return 'dhcp6' end
  if mcast then return 'multicast6' end
 end
 return 'ipv6'
end
local function classify(s)
 local typ=u16(s,13);if not typ then return nil end
 local tags,off={},15
 while typ==0x8100 or typ==0x88a8 do
  if #tags==2 then return nil end
  local tci,nexttype=u16(s,off),u16(s,off+2)
  if not nexttype then return nil end
  local vid=tci%4096;if vid==4095 then return nil end
  tags[#tags+1]=vid;typ=nexttype;off=off+4
 end
 local k='other'
 if typ==0x8863 then
  -- Valid version/type and discovery code only. A PADO/PADS is not evidence
  -- that the observer's subscriber is authorized to connect.
  local v,c=s:byte(off,off+1)
  if v==0x11 then
   k=c==0x09 and 'padi' or c==0x07 and 'pado' or c==0x19 and 'padr' or c==0x65 and 'pads' or c==0xa7 and 'padt' or 'pppoe'
  else k='pppoe' end
 elseif typ==0x8864 then k='pppoe_session'
 elseif typ==0x0800 then k=ipv4(s,off)
 elseif typ==0x86dd then k=ipv6(s,off)
 end
 local outer=tags[1];local inner=tags[2]
 local id=outer and (inner and (outer..'.'..inner) or tostring(outer)) or 'untagged'
 return id,outer,inner,k
end
-- Prediction is stricter than broad diagnostic classification: a single
-- ordinary 802.1Q tag, local PON MAC, protocol-specific reply/session
-- evidence. Never infer a VLAN from our own PADI, multicast or generic IP.
M.common={35,41,81,100,400,401}
function M.common_vid(v)
 for _,n in ipairs(M.common) do if n==v then return true end end
 return false
end
function M.context(proto,mac,configured)
 if proto~='pppoe' and proto~='dhcp' or type(mac)~='string' or not mac:match('^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$') then return nil end
 local raw=mac:gsub('(%x%x):?',function(x)return string.char(tonumber(x,16))end)
 if #raw~=6 or raw==string.rep('\0',6) or raw:byte(1)%2~=0 then return nil end
 return {proto=proto,mac=raw,configured=configured,snaplen=proto=='dhcp' and M.dhcp_snaplen or M.snaplen}
end
local function prediction(s,wire,c)
 if not c or u16(s,13)~=0x8100 then return nil end
 local tci,typ=u16(s,15),u16(s,17)
 if not tci or not typ then return nil end
 local vid=tci%4096;if vid<1 or vid>4094 then return nil end
 local dst,src=s:sub(1,6),s:sub(7,12)
 local remote=#src==6 and src~=c.mac and src~=string.rep('\0',6) and src:byte(1)%2==0
 local off=19
 if c.proto=='pppoe' and (typ==0x8863 or typ==0x8864) then
  local ver,code=s:byte(off,off+1);local sid,len=u16(s,off+2),u16(s,off+4)
  if ver~=0x11 or not sid or not len or off+5+len>wire then return nil end
  if typ==0x8863 and code==0x07 and sid==0 and dst==c.mac and remote and off+5+len<=#s then
   -- A complete PADO has AC-Name and Service-Name tags; reject malformed tags,
   -- truncated discovery responses and offers addressed to someone else.
   local p,stop,ac,service=off+6,off+6+len,false,false
   while p<stop do
    local tag,n=u16(s,p),u16(s,p+2)
    if not tag or not n or p+4+n>stop then return nil end
    if tag==0x0101 then service=true elseif tag==0x0102 then ac=n>0 end
    p=p+4+n
   end
   if p==stop and ac and service then return vid end
  elseif typ==0x8864 and code==0 and sid~=0 and len>=2 and #s>=off+7 and vid==c.configured then
   -- Session frames are only proof for the existing configured internet
   -- VLAN, not a guess about another service using the same optical port.
   local pp=u16(s,off+6)
   if not ({[0x0021]=true,[0x0057]=true,[0xc021]=true,[0x8021]=true,[0x8057]=true,[0xc023]=true,[0xc223]=true})[pp] then return nil end
   if (dst==c.mac and remote) or (src==c.mac and #dst==6 and dst:byte(1)%2==0 and dst~=c.mac and dst~=string.rep('\0',6)) then return vid end
  end
 elseif c.proto=='dhcp' and typ==0x0800 and vid==c.configured and remote and (dst==c.mac or dst==string.rep('\255',6)) then
  -- DHCP response on the current configured Internet VLAN. BOOTP client
  -- hardware address must be our MAC; never treat IPTV DHCP as Internet.
  local v=s:byte(off);local ihl=v and (v%16)*4 or 0
  if not v or math.floor(v/16)~=4 or ihl<20 or s:byte(off+9)~=17 then return nil end
  local iplen,frag=u16(s,off+2),u16(s,off+6)
  if not iplen or not frag or frag%16384~=0 or off+iplen-1>wire then return nil end
  local u=off+ihl;local a,b,l=u16(s,u),u16(s,u+2),u16(s,u+4)
  if a~=67 or b~=68 or not l or l<248 or l>iplen-ihl then return nil end
  local boot=u+8
  if #s<boot+33 or s:byte(boot)~=2 or s:byte(boot+1)~=1 or s:byte(boot+2)~=6 then return nil end
  if s:sub(boot+4,boot+7)==string.rep('\0',4) or s:sub(boot+28,boot+33)~=c.mac then return nil end
  -- DHCP magic cookie and server OFFER/ACK option, not arbitrary BOOTP.
  if s:sub(boot+236,boot+239)~=string.char(99,130,83,99) then return nil end
  local p,stop=boot+240,math.min(boot+l-8,#s+1)
  while p<stop do
   local option=s:byte(p)
   if option==255 then return nil
   elseif option==0 then p=p+1
   else
    local n=s:byte(p+1);if not n or p+2+n>stop then return nil end
    if option==53 then
     local kind=s:byte(p+2)
     if n==1 and (kind==2 or kind==5) then return vid end
     return nil
    end
    p=p+2+n
   end
  end
 end
end
-- tcpdump -w - produces classic pcap; the only allowed link type is Ethernet.
-- A timeout may close the final record, so retain complete records only.
function M.parse(data,ctx)
 local snaplen=ctx and ctx.snaplen or M.snaplen
 if snaplen~=M.snaplen and snaplen~=M.dhcp_snaplen then return nil end
 if type(data)~='string' or #data<24 or #data>24+M.limit*(16+snaplen) then return nil end
 local magic=data:sub(1,4)
 local little=magic=='\212\195\178\161' or magic=='\077\060\178\161'
 if not little and magic~='\161\178\195\212' and magic~='\161\178\060\077' then return nil end
 if uint(data,5,2,little)~=2 or uint(data,7,2,little)~=4 or uint(data,21,4,little)~=1
  or uint(data,17,4,little)~=snaplen then return nil end
 local p,total,omitted,rows,index=25,0,0,{},{}
 local partial=false;local candidates={}
 while p<=#data do
  if #data-p+1<16 then partial=true;break end
  local len,wire=uint(data,p+8,4,little),uint(data,p+12,4,little)
  if len>snaplen or len>wire or total>=M.limit then return nil end
  if p+15+len>#data then partial=true;break end
  total=total+1
  local frame=data:sub(p+16,p+15+len)
  local id,outer,inner,kind=classify(frame)
  if ctx then local v=prediction(frame,wire,ctx);if v then candidates[v]=true end end
  if id then
   local row=index[id]
   if not row and #rows<M.max_rows then
    row={id=id,outer=outer,inner=inner,frames=0,protocols={}}
    index[id]=row;rows[#rows+1]=row
   end
   if row then row.frames=row.frames+1;row.protocols[kind]=(row.protocols[kind] or 0)+1 else omitted=omitted+1 end
  else omitted=omitted+1 end
  p=p+16+len
 end
 table.sort(rows,function(a,b)
  if a.outer~=b.outer then return (a.outer or -1)<(b.outer or -1) end
  return (a.inner or -1)<(b.inner or -1)
 end)
 local out={frames=total,omitted=omitted,partial=partial,limit=M.limit,seconds=M.seconds,rows=rows}
 if ctx then out.candidates={};for v in pairs(candidates) do out.candidates[#out.candidates+1]=v end;table.sort(out.candidates) end
 return out
end
function M.inventory(text)
 local rows={}
 if type(text)~='string' then return rows end
 local seen={}
 for line in text:gmatch('[^\n]+') do
  local vid,lower=line:match('^%s*[%w_.%-]+%s*|%s*(%d+)%s*|%s*([%w_.%-]+)%s*$')
  local v=tonumber(vid)
  if lower=='pon0' and v and v>=0 and v<=4094 and not seen[v] and #rows<M.max_rows then
   seen[v]=true;rows[#rows+1]=v
  end
 end
 table.sort(rows)
 return rows
end
return M
