-- SPDX-License-Identifier: Apache-2.0
-- M3U import deliberately accepts only IPv4 UDP/RTP multicast channel URLs.
-- No remote fetch, M3U directives, credentials or unicast endpoints.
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
function M.channel(s)
 if type(s)~="string" then return nil end
 local proto,ip,port=s:match("^(%a+)://@?([%d%.]+):(%d+)$")
 local _,a=M.ip4(ip)
 if (proto~="udp" and proto~="rtp") or not a or a<224 or a>239 or #port>5 or tonumber(port)<1 or tonumber(port)>65535 or tostring(tonumber(port))~=port then return nil end
 return proto.."/"..ip..":"..port
end
local function safe(s,max)
 return type(s)=="string" and #s>0 and #s<=max and not s:find("[%z\1-\31\127<>\"\\]")
end
function M.parse(raw)
 must(type(raw)=="string" and #raw<=262144,"M3U 最大 256 KiB")
 raw=raw:gsub("^\239\187\191",""):gsub("\r\n","\n")
 must(not raw:find("\r",1,true),"不允许单独 CR")
 local rows,pending,header={},nil,false
 for l in (raw.."\n"):gmatch("([^\n]*)\n") do
  if l~="" then
   if not header then must(l=="#EXTM3U","需要标准 #EXTM3U 文件头");header=true
   elseif l:sub(1,8)=="#EXTINF:" then
    must(not pending,"缺少频道地址")
    local meta,name=l:match("^#EXTINF:([^,]*),(.*)$")
    local group=meta and meta:match('group%-title="([^"]*)"') or "未分组"
    must(safe(name,200) and safe(group,100),"无效频道名称或分组")
    pending={name=name,group=group}
   elseif l:sub(1,1)=="#" then
    -- Ignore non-executable metadata/comments, reject URI-bearing HLS or VLC directives.
    must(not l:match("^#EXT") and not l:match("^#KODI"),"不支持 HLS/VLC/Kodi 指令或远程资源")
   else
    local ch=M.channel(l)
    must(ch and pending,"只支持带 #EXTINF 的合法 IPv4 udp:// 或 rtp:// 组播频道")
    pending.channel=ch;rows[#rows+1]=pending;pending=nil
    must(#rows<=500,"最多 500 个频道")
   end
  end
 end
 must(header and not pending and #rows>0,"没有完整频道")
 return rows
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
  lines[#lines+1]='#EXTINF:-1 group-title="'..r.group..'",'..r.name
  lines[#lines+1]=base.."/"..r.channel
 end
 return table.concat(lines,"\n").."\n"
end
return M
