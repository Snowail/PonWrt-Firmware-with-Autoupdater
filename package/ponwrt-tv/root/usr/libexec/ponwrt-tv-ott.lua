-- SPDX-License-Identifier: Apache-2.0
-- Strict manifest parser for explicitly approved OTT sources. Shared URL
-- syntax and public WAN/DNS checks live in the native IPTV package.
local M=require("luci.ponwrt_iptv_http")
local function must(v,m) if not v then error(m or "Invalid OTT source",0) end return v end
-- Resolve only literal URI references obtained from an approved source's
-- HTTP Location or parsed manifest, never from a viewer endpoint. Validate
-- each path component before normalizing dot segments, preserve signed query
-- octets, reject credentials/ambiguous encodings, and forbid HTTPS downgrade.
function M.resolve(current,ref)
 if not current or type(ref)~="string" or #ref==0 or #ref>2048 or ref:find("[%z\1-\32\127-\255#\\]") then return nil end
 local raw
 if ref:match("^https?://") then raw=ref
 elseif ref:sub(1,2)=="//" then raw=current.scheme..":"..ref
 elseif ref:match("^[A-Za-z][A-Za-z0-9+%.%-]*:") then return nil
 elseif ref:sub(1,1)=="?" then raw=current.origin..current.path..ref
 elseif ref:sub(1,1)=="/" then raw=current.origin..ref
 else raw=current.origin..current.base..ref end
 local scheme,authority,tail=raw:match("^(https?)://([^/?]+)(.*)$")
 if not scheme or current.scheme=="https" and scheme~="https" then return nil end
 local host=M.url(scheme.."://"..authority.."/");if not host then return nil end
 if tail=="" or tail:sub(1,1)=="?" then tail="/"..tail end
 local path,query=tail:match("^([^?]+)(%?.*)$");path=path or tail
 if path:sub(1,1)~="/" or path:find("//",1,true) then return nil end
 local parts={}
 for v in path:gmatch("[^/]+") do
  if v==".." then if #parts==0 then return nil end;table.remove(parts)
  elseif v~="." then
   -- Existing shared strict grammar rejects encoded slash/dot/control, etc.
   if not M.url(host.origin.."/"..v.."/") then return nil end
   parts[#parts+1]=v
  end
 end
 local normalized="/"..table.concat(parts,"/")
 if #parts>0 and (path:sub(-1)=="/" or path:match("/%.%.?$")) then normalized=normalized.."/" end
 return M.url(host.origin..normalized..(query or ""))
end
function M.resource(_,current,ref) return M.resolve(current,ref) end
function M.label(s,max)
 return type(s)=="string" and #s>0 and #s<=max and not s:find("[%z\1-\31\127<>\"\\]")
end
function M.m3u(raw,allow_multicast,skip_unsafe)
 must(type(raw)=="string" and #raw<=262144,"M3U max 256 KiB")
 raw=raw:gsub("^\239\187\191",""):gsub("\r\n","\n")
 must(not raw:find("\r",1,true),"Invalid M3U CR")
 local rows,seen,pending,header,skipped,unsafe={}, {},nil,false,0,0
 for l in (raw.."\n"):gmatch("([^\n]*)\n") do
  if l~="" then
   if not header then must(l=="#EXTM3U","Require standard #EXTM3U");header=true
   elseif l:sub(1,8)=="#EXTINF:" then
    must(not pending,"Missing channel URI")
    local meta,name=l:match("^#EXTINF:([^,]*),(.*)$")
    local group=meta and meta:match('group%-title="([^"]*)"') or "未分组"
    must(M.label(name,200) and M.label(group,100),"Invalid channel/group")
    pending={name=name,group=group}
   elseif l:sub(1,1)=="#" then
    must(not l:match("^#EXT") and not l:match("^#KODI"),"Unsupported executable/remote M3U directive")
   else
    must(pending,"Missing EXTINF")
    local u=M.url(l)
    if u then
     if not seen[u.raw] then seen[u.raw]=true;pending.url=u.raw;pending.kind=u.kind;rows[#rows+1]=pending;must(#rows<=500,"Max 500 approved OTT channels") end
    elseif allow_multicast(l) then skipped=skipped+1
    elseif skip_unsafe and l:match("^https?://") then unsafe=unsafe+1
    else error("Invalid or unsafe HTTP(S) source",0) end
    pending=nil
   end
  end
 end
 must(header and not pending and (#rows>0 or skip_unsafe),"No complete approved HTTP(S) channels")
 return rows,skipped,unsafe
end
-- Strict clear HLS: one master/media hierarchy; exactly declared URI lines,
-- exact references delegated by this manifest (including public CDN origins),
-- no protocol downgrade, keys/DRM/byte ranges, fMP4 maps/LL-HLS or URI attributes.
function M.manifest(raw,root,current,depth)
 must(type(raw)=="string" and #raw>0 and #raw<=262144,"HLS manifest too large")
 raw=raw:gsub("^\239\187\191",""):gsub("\r\n","\n")
 must(not raw:find("[%z\1-\9\11-\31\127]"),"Invalid HLS text")
 local lines,items={},{}
 local header,pending,kind=false,nil,nil
 local n=0
 for l in (raw.."\n"):gmatch("([^\n]*)\n") do
  n=n+1;must(n<=2000 and #l<=4096,"HLS line limit")
  if l~="" then
   if not header then must(l=="#EXTM3U","Not an HLS manifest");header=true;lines[#lines+1]=l
   elseif l:sub(1,1)=="#" then
    if l:match("^#EXTINF:") then
     -- Some real carrier playlists omit the mandatory comma when the title
     -- is empty (e.g. EXTINF:10). Accept only a literal finite non-negative
     -- decimal duration, never an attribute, URL, or alternate URI form,
     -- and emit canonical RFC 8216 EXTINF:<duration>, for all clients.
     local duration=l:match("^#EXTINF:([^,]+),") or l:match("^#EXTINF:([^,]+)$")
     must(duration and (duration:match("^%d+%.?%d*$") or duration:match("^%.%d+$")) and tonumber(duration) and tonumber(duration)<math.huge,"Unsupported HLS directive")
     must(not pending and (not kind or kind=="media"),"Unexpected media URI")
     pending="segment";kind="media";lines[#lines+1]="#EXTINF:"..duration..","
    elseif l:match("^#EXT%-X%-STREAM%-INF:") then
     must(not pending and (not kind or kind=="master") and depth<2 and not l:upper():find("URI",1,true),"Unsupported master")
     pending="playlist";kind="master";lines[#lines+1]=l
    elseif l=="#EXT-X-KEY:METHOD=NONE" then lines[#lines+1]=l
    else
     if l:match("^#EXT%-X%-KEY:") or l:match("^#EXT%-X%-SESSION%-KEY:") then error("Encrypted HLS not supported",0) end
     local tag=l:match("^#(EXT%-X%-[A-Z%-]+):?")
     local allowed={["EXT-X-VERSION"]=true,["EXT-X-TARGETDURATION"]=true,["EXT-X-MEDIA-SEQUENCE"]=true,["EXT-X-DISCONTINUITY-SEQUENCE"]=true,["EXT-X-DISCONTINUITY"]=true,["EXT-X-ENDLIST"]=true,["EXT-X-PLAYLIST-TYPE"]=true,["EXT-X-INDEPENDENT-SEGMENTS"]=true,["EXT-X-PROGRAM-DATE-TIME"]=true,["EXT-X-START"]=true,["EXT-X-ALLOW-CACHE"]=true}
     if tag then must(allowed[tag] and not l:upper():find("URI",1,true) and not l:lower():find("http",1,true),"Unsupported HLS directive");lines[#lines+1]=l
     else must(not l:match("^#EXT"),"Unsupported HLS directive") end
    end
   else
    must(pending,"URI not declared by HLS manifest")
    local u=M.resource(root,current,l);must(u,"Unsafe HLS resource URL")
    -- Kind comes from the exact manifest tag, not a CDN file suffix. Every
    -- fetched body is still strictly parsed as HLS or verified MPEG-TS.
    items[#items+1]={url=u.raw,ref=l,kind=pending,depth=depth+1}
    must(#items<=120,"Too many HLS resources")
    lines[#lines+1]=#items;pending=nil
   end
  end
 end
 must(header and not pending and #items>0,"Incomplete HLS manifest")
 return lines,items
end
return M
