#!/usr/bin/lua5.1
-- SPDX-License-Identifier: Apache-2.0
local fs,n,json,P=require("nixio.fs"),require("nixio"),require("luci.jsonc"),require("luci.ponwrt_iptv_playlist")
local dir="/etc/ponwrt-iptv-playlist"
local path=dir.."/channels.json"
local function must(v,msg) if not v then error(msg,0) end return v end
local function random()
 local f=must(io.open("/dev/urandom","rb"),"random unavailable")
 local s=f:read(32);f:close();must(s and #s==32,"random unavailable")
 return (s:gsub(".",function(c)return string.format("%02x",c:byte()) end))
end
local function safe_dir(create)
 local s,code=fs.lstat(dir)
 if not s then
  must(code==2,"Unsafe playlist directory")
  if not create then return false end
  must(fs.mkdir(dir,"700"),"Cannot create playlist directory")
  s=fs.lstat(dir)
 end
 must(s and s.type=="dir" and s.uid==0 and s.modedec==700,"Unsafe playlist directory")
 return true
end
local function load()
 if not safe_dir(false) then return {rows={}} end
 local s,code=fs.lstat(path);if not s and code==2 then return {rows={}} end
 must(s and s.type=="reg" and s.uid==0 and s.nlink==1 and s.modedec==600 and s.size<=524288,"Unsafe playlist file")
 local f=must(io.open(path,"rb"),"Cannot read playlist");local d=f:read(524289);f:close()
 must(d and #d==s.size,"Playlist changed during read")
 local t=must(json.parse(d),"Invalid playlist")
 must(type(t.raw)=="string" and type(t.token)=="string" and #t.token==64 and t.token:match("^[0-9a-f]+$"),"Invalid playlist")
 t.rows=P.parse(t.raw);return t
end
local function save(raw)
 local rows=P.parse(raw);safe_dir(true)
 local token=random();local tmp=path.."."..random()
 local f=must(io.open(tmp,"wb"),"Cannot save playlist")
 local ok=f:write(json.stringify({raw=raw,token=token}));local closed=f:close()
 if not ok or not closed or not fs.chmod(tmp,"600") or not fs.rename(tmp,path) then fs.unlink(tmp);error("Cannot safely save playlist",0) end
 return {rows=rows,token=token}
end
local function capture(cmd)
 local f=must(io.popen(cmd.." 2>/dev/null","r"),"Cannot inspect local network")
 local s=f:read(262145);f:close();must(s and #s<=262144,"Cannot inspect local network")
 return must(json.parse(s),"Cannot inspect local network")
end
local function endpoint()
 -- Reuse authoritative transaction status; fail closed during a pending
 -- transaction or when managed state/service has been changed outside LuCI.
 local st=capture("/usr/libexec/rpcd/ponwrt.iptv call status")
 local s=st.state or {}
 local svc=(st.services or {}).udpxy
 must(not st.error and not st.conflict and not st.pending and s.mode=="http" and s.downstream=="lan" and P.private4(s.listen_addr) and tonumber(s.port) and tonumber(s.port)>=1024 and tonumber(s.port)<=65535 and (svc==true or type(svc)=="table" and svc.running==true),"IPTV HTTP mode is not confirmed and running on private LAN")
 local lan=capture("ubus call network.interface.lan status")
 must(lan.up==true and lan.l3_device=="br-lan","LAN is not the supported br-lan")
 for _,a in ipairs(lan["ipv4-address"] or {}) do
  if a.address==s.listen_addr then return s.listen_addr,tonumber(s.port),a.mask end
 end
 error("IPTV listener is not assigned to LAN",0)
end
local function rpc(action)
 if action=="list" then print('{"status":{},"save":{"m3u":"str"},"clear":{}}');return end
 if action=="save" then
  local raw=io.read(524289);must(raw and #raw<=524288,"Request too large")
  local p=must(json.parse(raw),"Invalid request")
  save(p.m3u)
 elseif action=="clear" then
  if safe_dir(false) then fs.unlink(path) end
 elseif action~="status" then error("Unknown method",0) end
 local t=load()
 local ok,addr,port=pcall(endpoint)
 t.raw=nil;t.ready=ok;t.addr=ok and addr or nil;t.port=ok and port or nil;t.ok=true
 print(json.stringify(t))
end
local function cgi()
 local query=os.getenv("QUERY_STRING") or ""
 local token,stream=query:match("^token=([a-f0-9]+)&channel=(%d+)$")
 if not token then token=query:match("^token=([a-f0-9]+)$") end
 must(os.getenv("REQUEST_METHOD")=="GET" and token and #token==64,"Forbidden")
 local t=load();must(t.token==token,"Forbidden")
 local addr,port,mask=endpoint()
 local remote=os.getenv("REMOTE_ADDR") or ""
 local host=os.getenv("HTTP_HOST") or ""
 must(P.private4(remote) and P.same_subnet(remote,addr,mask) and (host==addr or host:match("^"..addr:gsub("%.","%%.")..":%d+$")),"Forbidden")
 -- The peer must be routed through br-lan, not just share a private IP range.
 local r=must(io.popen("ip -4 route get "..remote.." 2>/dev/null","r"),"Forbidden")
 local route=r:read(4097);r:close()
 must(route and #route<=4096 and route:match("%sdev%s+br%-lan[%s\n]"),"Forbidden")
 local base="http://"..addr..":"..port
 if stream then
  local row=t.rows[tonumber(stream)];must(row,"Forbidden")
  -- The only target possible is the confirmed local udpxy endpoint with a
  -- validated multicast path. No arbitrary URL, DNS lookup, redirect or proxy.
  io.write("Content-Type: video/mp2t\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nReferrer-Policy: no-referrer\r\n\r\n");io.flush()
  n.exec("/usr/bin/curl","--silent","--show-error","--fail","--no-buffer","--noproxy","*","--proto","=http","--connect-timeout","3","--max-time","600",base.."/"..row.channel)
  return
 end
 io.write("Content-Type: audio/x-mpegurl; charset=utf-8\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nReferrer-Policy: no-referrer\r\nContent-Disposition: attachment; filename=iptv.m3u\r\n\r\n",P.export(t.rows,base))
end
if arg[1]=="cgi" then
 local ok=pcall(cgi);if not ok then io.write("Status: 403 Forbidden\r\nContent-Type: text/plain\r\nCache-Control: no-store\r\n\r\nForbidden\n") end
else
 local ok,err=pcall(rpc,arg[1]);if not ok then print(json.stringify({ok=false,error=tostring(err):sub(1,160)})) end
end
