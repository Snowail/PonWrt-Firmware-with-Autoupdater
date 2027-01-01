#!/usr/bin/lua5.1
-- SPDX-License-Identifier: Apache-2.0
local fs,json,P=require("nixio.fs"),require("luci.jsonc"),require("luci.ponwrt_iptv_playlist")
local H=require("luci.ponwrt_iptv_http")
local C=require("luci.ponwrt_iptv_catalogue")
local dir="/etc/ponwrt-iptv-playlist"
local path=dir.."/channels.json"
local preset_path=dir.."/preset-jsyd.json"
local custom_path=dir.."/subscription-custom.json"
local PRESET=C.get("jsyd").url
local MAX_STORED=614400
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
local function load_file(file)
 if not safe_dir(false) then return nil end
 local s,code=fs.lstat(file);if not s and code==2 then return nil end
 must(s and s.type=="reg" and s.uid==0 and s.nlink==1 and s.modedec==600 and s.size<=MAX_STORED,"Unsafe playlist file")
 local f=must(io.open(file,"rb"),"Cannot read playlist");local d=f:read(MAX_STORED+1);f:close()
 local after=fs.lstat(file)
 must(d and #d==s.size and after and after.type==s.type and after.uid==s.uid and after.nlink==s.nlink and after.ino==s.ino and after.dev==s.dev and after.size==s.size and after.mtime==s.mtime and after.ctime==s.ctime and after.modedec==s.modedec,"Playlist changed during read")
 local t=must(json.parse(d),"Invalid playlist")
 must(type(t)=="table" and type(t.token)=="string" and #t.token==64 and t.token:match("^[0-9a-f]+$"),"Invalid playlist")
 return t
end
local function load()
 local t=load_file(path)
 if not t then return {rows={}} end
 must(type(t.raw)=="string","Invalid playlist")
 t.rows=P.parse(t.raw);return t
end
local function load_preset()
 local t=load_file(preset_path)
 if not t then return nil end
 must(t.id=="jsyd" and type(t.auto)=="boolean" and (t.raw==nil or type(t.raw)=="string"),"Invalid preset")
 t.rows=t.raw and P.parse(t.raw) or {}
 return t
end
local function load_custom()
 local t=load_file(custom_path);if not t then return nil end
 local u=H.url(t.url)
 must(t.id=="custom" and u and u.scheme=="https" and u.raw==t.url and type(t.auto)=="boolean" and type(t.name)=="string" and #t.name>=1 and #t.name<=80 and not t.name:find('[%z\1-\31<>"\\]') and (t.raw==nil or type(t.raw)=="string"),"Invalid custom source")
 t.rows=t.raw and P.parse(t.raw) or {};return t
end
local function load_catalogue(source)
 local name=must(C.file(source),"Invalid source")
 local t=load_file(dir.."/"..name)
 if not t then return nil end
 must(t.id==source.id and type(t.auto)=="boolean" and (t.raw==nil or type(t.raw)=="string"),"Invalid catalogue source")
 t.rows=t.raw and C.stored(source,t.raw) or {}
 return t
end
local function write_file(file,t)
 safe_dir(true)
 local encoded=json.stringify(t);must(type(encoded)=="string" and #encoded<=MAX_STORED,"Playlist too large")
 local tmp=file.."."..random()
 local f=must(io.open(tmp,"wb"),"Cannot save playlist")
 local ok=f:write(encoded);local closed=f:close()
 if not ok or not closed or not fs.chmod(tmp,"600") or not fs.rename(tmp,file) then fs.unlink(tmp);error("Cannot safely save playlist",0) end
end
local function save(raw)
 local rows=P.parse(raw)
 local token=random()
 write_file(path,{raw=raw,token=token})
 return {rows=rows,token=token}
end
local function preset_save(t)
 write_file(preset_path,{id="jsyd",raw=t.raw,token=t.token,auto=t.auto,last_success=t.last_success,last_attempt=t.last_attempt,error=t.error})
end
local function custom_save(t)
 write_file(custom_path,{id="custom",name=t.name,url=t.url,raw=t.raw,token=t.token,auto=t.auto,last_success=t.last_success,last_attempt=t.last_attempt,error=t.error})
end
local function catalogue_save(source,t)
 write_file(dir.."/"..C.file(source),{id=source.id,raw=t.raw,token=t.token,auto=t.auto,last_success=t.last_success,last_attempt=t.last_attempt,error=t.error})
end
local function capture_text(cmd,max)
 max=max or 262144
 local f=must(io.popen(cmd.." 2>/dev/null; printf '\n__PONWRT_IPTV_RC__%s' $?","r"),"Cannot inspect local network")
 local s=f:read(max+64);f:close();local out,rc=(s or ""):match("^(.*)\n__PONWRT_IPTV_RC__(%d+)$")
 must(out and tonumber(rc)==0 and #out<=max,"Cannot inspect local network");return out
end
-- Read the updater's root-owned shared configuration. Never copy its value
-- into command arguments, RPC responses, or diagnostics.
local function existing_proxy()
 local p="/etc/ponwrt-update.proxy";local s=fs.lstat(p)
 if not s or s.type~="reg" or s.uid~=0 or s.nlink~=1 or type(s.size)~="number" or s.size>1024 then return nil end
 local mode=tonumber(s.modedec) or 777
 if math.floor(mode/10)%10%4>=2 or mode%10%4>=2 then return nil end
 local f=io.open(p,"rb");if not f then return nil end;local v=f:read(1025);f:close()
 local after=fs.lstat(p)
 if not after or after.ino~=s.ino or after.dev~=s.dev or after.size~=s.size or after.mtime~=s.mtime or after.type~=s.type or after.uid~=s.uid or after.nlink~=s.nlink or after.ctime~=s.ctime or after.modedec~=s.modedec then return nil end
 v=v and v:gsub("\n$",""):gsub("\r$","")
 if not v or #v>1022 or v:find('[%z\1-\32\127-\255"\\?#]') then return nil end
 local scheme,authority=v:match("^([a-z0-9]+)://([^/]+)/?$")
 local schemes={http=true,https=true,socks4=true,socks4a=true,socks5=true,socks5h=true}
 if not schemes[scheme] or not authority then return nil end
 local credentials,host=authority:match("^([^@]+)@([^@]+)$")
 if not host then host=authority end
 if credentials and not credentials:match("^[A-Za-z0-9%%._~!$&'()*+,:;=%-]+$") then return nil end
 local hostname,port=host:match("^([A-Za-z0-9.%-]+):(%d+)$")
 if not hostname then hostname,port=host:match("^(%[[%x:%.]+%]):(%d+)$") end
 if not hostname then hostname=host:match("^([A-Za-z0-9.%-]+)$") or host:match("^(%[[%x:%.]+%])$") end
 if not hostname or port and (tonumber(port)<1 or tonumber(port)>65535) then return nil end
 return v
end
local function github_raw(u)
 return u and u.scheme=="https" and u.host=="raw.githubusercontent.com" and u.port==443 and not u.query
end
local function with_proxy(proxy,fn)
 -- The directory is already root-only. The transient config stays mode 0600
 -- and is removed even when curl or the parser fails.
 local tmp=dir.."/proxy-config."..random()
 local f=must(io.open(tmp,"wb"),"Cannot prepare shared proxy")
 local ok=f:write('proxy = "'..proxy..'"\n');local closed=f:close()
 if not ok or not closed or not fs.chmod(tmp,"600") then fs.unlink(tmp);error("Cannot prepare shared proxy",0) end
 local good,r,e=pcall(fn,"--config "..H.quote(tmp).." --noproxy ''")
 fs.unlink(tmp)
 if not good then error("Subscription proxy fetch failed",0) end
 return r,e
end
local function fetch_custom(url)
 safe_dir(true)
 local u=H.url(url);must(u and u.scheme=="https","Custom subscription requires HTTPS")
 local q=H.quote;local tmp=dir.."/custom-download."..random()
 -- Arbitrary HTTPS sources retain direct WAN/A pinning. Only the exact
 -- GitHub Raw HTTPS host permits the configured proxy, without redirects.
 local function attempt(via)
 local cmd="/usr/bin/curl -q --request GET --ipv4 --http1.1 --globoff --path-as-is --proto '=https' --tlsv1.2 --fail --silent --max-redirs 0 --connect-timeout 5 --max-time 15 --max-filesize 262144 "..via.." -o "..q(tmp).." -w '%{http_code}' "..q(u.raw).." 2>/dev/null && printf OK"
 local f=io.popen(cmd,"r");if not f then return nil end
 local code=f:read(16);f:close()
 if code~="200OK" then fs.unlink(tmp);return nil,"download" end
 local good,raw=pcall(function()
  local st=must(fs.lstat(tmp),"Unsafe text download")
  must(st.type=="reg" and st.uid==0 and st.nlink==1 and st.modedec==600 and st.size>0 and st.size<=262144,"Unsafe text download")
  local ff=must(io.open(tmp,"rb"),"Cannot read text");local raw=ff:read(262145);ff:close()
  must(raw and #raw==st.size and #raw<=262144,"Unsafe text download")
  P.parse(raw);return raw
 end)
 fs.unlink(tmp);if not good then return nil,"invalid" end
 return raw
 end
 local proxy=github_raw(u) and existing_proxy()
 if proxy then
  local raw,err=with_proxy(proxy,attempt)
  if raw or err=="invalid" then return raw,err end
 end
 local ip,dev=H.public_target(u,capture_text,function(cmd)return must(json.parse(capture_text(cmd)),"Public WAN route unavailable") end)
 return attempt("--noproxy '*' --interface "..q("if!"..dev).." --resolve "..q(u.host..":"..u.port..":"..ip))
end
local function refresh_custom(t)
 local now=os.time();local ok,raw,err=pcall(fetch_custom,t.url);t.last_attempt=now
 if ok and raw then t.raw=raw;t.last_success=now;t.error=nil
 else t.error=ok and err=="invalid" and "invalid" or "download" end
 custom_save(t)
end
local function capture(cmd)
 local f=must(io.popen(cmd.." 2>/dev/null","r"),"Cannot inspect local network")
 local s=f:read(262145);f:close();must(s and #s<=262144,"Cannot inspect local network")
 return must(json.parse(s),"Cannot inspect local network")
end
-- Only this fixed approved HTTPS TEXT source is fetchable. No arbitrary URL
-- input, redirects, media probes, external EPG/logo fetching or credentials.
local function fetch_preset(url,normalize)
 url=url or PRESET
 safe_dir(true)
 local tmp=dir.."/preset-download."..random()
 local function attempt(via)
  local cmd="/usr/bin/curl -q --proto '=https' --tlsv1.2 --fail --silent --max-redirs 0 --connect-timeout 5 --max-time 12 --max-filesize 262144 "..via.." -o '"..tmp.."' -w '%{http_code}' '"..url.."' 2>/dev/null && printf OK"
  local f=io.popen(cmd,"r");if not f then return nil end
  local code=f:read(16);f:close()
  if code~="200OK" then fs.unlink(tmp);return nil end
  local s=fs.lstat(tmp)
  if not s or s.type~="reg" or s.uid~=0 or s.nlink~=1 or s.size>262144 then fs.unlink(tmp);return nil end
  local ff=io.open(tmp,"rb");local raw=ff and ff:read(262145);if ff then ff:close() end;fs.unlink(tmp)
  if not raw or #raw~=s.size or #raw>262144 then return nil end
  local ok,normalized=pcall(normalize or function(v)P.parse(v);return v end,raw);if not ok then return nil,"invalid" end
  return normalized
 end
 local proxy=github_raw(H.url(url)) and existing_proxy()
 if proxy then local raw,err=with_proxy(proxy,attempt);if raw then return raw end;if err=="invalid" then return nil,err end end
 return attempt("--noproxy '*'")
end
local function refresh_preset(t)
 local now=os.time()
 local ok,raw,err=pcall(fetch_preset)
 t.last_attempt=now
 if ok and raw then t.raw=raw;t.last_success=now;t.error=nil
 else t.error=ok and err=="invalid" and "invalid" or "download" end
 -- Keep previous valid bytes and independent subscription token on failure.
 preset_save(t)
end
local function refresh_catalogue(source,t)
 local now=os.time()
 local ok,raw,err=pcall(fetch_preset,source.url,function(v)return C.normalize(source,v) end)
 t.last_attempt=now
 if ok and raw then t.raw=raw;t.last_success=now;t.error=nil
 else t.error=ok and err=="invalid" and "invalid" or "download" end
 catalogue_save(source,t)
end
local function clock_valid(now)return type(now)=="number" and now>=1577836800 end
local function delay(t)
 local now=os.time()
 if not t or not t.auto or not clock_valid(now) then return 86400 end
 local prev=tonumber(t.last_attempt)
 if not prev or prev>now then return 86400 end
 return math.max(0,math.min(86400,86400-(now-prev)))
end
local function any_auto()
 local ok,p=pcall(load_preset);local ok2,c=pcall(load_custom)
 if (ok and p and p.auto==true) or (ok2 and c and c.auto==true) then return true end
 for _,src in ipairs(C.entries) do
  if C.file(src) then local good,t=pcall(load_catalogue,src);if good and t and t.auto then return true end end
 end
 return false
end
local function source_delay()
 local ok,p=pcall(load_preset);local ok2,c=pcall(load_custom)
 local next_delay=math.min(delay(ok and p or nil),delay(ok2 and c or nil))
 for _,src in ipairs(C.entries) do
  if C.file(src) then local good,t=pcall(load_catalogue,src);next_delay=math.min(next_delay,delay(good and t or nil)) end
 end
 return next_delay
end
local function manage_timer(auto)
 -- Static service name; no URL, secret or user argument is ever logged.
 local cmd=auto and "/etc/init.d/ponwrt-iptv-preset enable >/dev/null 2>&1 && /etc/init.d/ponwrt-iptv-preset start >/dev/null 2>&1" or "/etc/init.d/ponwrt-iptv-preset disable >/dev/null 2>&1; /etc/init.d/ponwrt-iptv-preset stop >/dev/null 2>&1"
 local rc=os.execute(cmd)
 return rc==0 or rc==true
end
local function endpoint(rows)
 must(type(rows)=="table" and #rows>0,"Import channels first")
 local has_mc=P.counts(rows).multicast>0
 local lan=capture("ubus call network.interface.lan status")
 must(lan.up==true and lan.l3_device=="br-lan","LAN is not the supported br-lan")
 if not has_mc then
  -- OTT-only playlist requires no IPTV VLAN, IGMP proxy or udpxy. Private
  -- subscription still requires one unambiguous actual router LAN IPv4.
  local addrs={}
  for _,a in ipairs(lan["ipv4-address"] or {}) do
   local m=tonumber(a.mask)
   if P.private4(a.address) and m and m>=8 and m<=32 and m%1==0 then addrs[#addrs+1]=a end
  end
  must(#addrs==1,"Private LAN IPv4 is ambiguous or unavailable")
  return addrs[1].address,nil,addrs[1].mask,"direct"
 end
 -- Existing multicast relay decision unchanged: fail closed if pending or
 -- externally changed, and only transform UDP/RTP rows when confirmed.
 local st=capture("/usr/libexec/rpcd/ponwrt.iptv call status </dev/null")
 local s=st.state or {}
 if s.mode=="bridge" and s.relay then s={mode="http",downstream="lan",listen_addr=s.relay.listen_addr,port=s.relay.port} end
 local svc=((st.services or {}).rtp2httpd or (st.services or {}).udpxy)
 must(not st.error and not st.conflict and not st.pending and s.mode=="http" and s.downstream=="lan" and P.private4(s.listen_addr) and tonumber(s.port) and tonumber(s.port)>=1024 and tonumber(s.port)<=65535 and (svc==true or type(svc)=="table" and svc.running==true),"IPTV HTTP mode is not confirmed and running on private LAN")
 for _,a in ipairs(lan["ipv4-address"] or {}) do
  if a.address==s.listen_addr then return s.listen_addr,tonumber(s.port),a.mask,"relay" end
 end
 error("IPTV listener is not assigned to LAN",0)
end
local function request(optional,keys)
 local raw=io.read(524289)
 if optional and (not raw or raw=="") then return {} end
 must(raw and #raw<=524288,"Request too large")
 local p=must(json.parse(raw),"Invalid request");must(type(p)=="table","Invalid request")
 local sid=p.ubus_rpc_session;if sid~=nil then must(type(sid)=="string" and #sid==32 and sid:match("^[a-f0-9]+$"),"Invalid request");p.ubus_rpc_session=nil end
 for k in pairs(p) do must(keys and keys[k],"Invalid request") end
 return p
end
local function source_rows(source,t,preset,custom,catalogue)
 if C.file(source) then
  local c=catalogue[source];return c and c.rows or {},c and c.token
 end
 if source=="personal" then return t.rows,t.token end
 if source=="preset" then return preset and preset.rows or {},preset and preset.token end
 if source=="custom" then return custom and custom.rows or {},custom and custom.token end
 if source=="all" then
  local rows={};for _,r in ipairs(t.rows) do rows[#rows+1]=r end
  for _,r in ipairs(preset and preset.rows or {}) do rows[#rows+1]=r end
  for _,r in ipairs(custom and custom.rows or {}) do rows[#rows+1]=r end
  for _,src in ipairs(C.entries) do for _,r in ipairs(catalogue[src.id] and catalogue[src.id].rows or {}) do rows[#rows+1]=r end end
  return rows
 end
 error("Invalid source",0)
end
local function public_status(t,preset,preset_invalid,custom,custom_invalid,catalogue,catalogue_invalid)
 local ok,addr,port,_,mode=pcall(endpoint,t.rows)
 local out={ok=true,rows=P.public_rows(t.rows),counts=P.counts(t.rows),ready=ok,addr=ok and addr or nil,port=ok and port or nil,subscription_mode=ok and mode or nil,
  personal_error=t.invalid and "storage" or nil,
  preset={available=true,id="jsyd",enabled=preset~=nil or preset_invalid==true,auto=preset and preset.auto or false,url=PRESET,error=preset_invalid and "storage" or nil}}
 if preset then
  local good,a,p,_,m=pcall(endpoint,preset.rows)
  out.preset.rows=P.public_rows(preset.rows);out.preset.counts=P.counts(preset.rows)
  out.preset.ready=good;out.preset.addr=good and a or nil;out.preset.port=good and p or nil;out.preset.subscription_mode=good and m or nil
  out.preset.last_success=preset.last_success;out.preset.last_attempt=preset.last_attempt;out.preset.error=preset.error
 end
 out.custom={id="custom",enabled=custom~=nil or custom_invalid==true,auto=custom and custom.auto or false,error=custom_invalid and "storage" or nil}
 if custom then
  local good,a,p,_,m=pcall(endpoint,custom.rows);local u=H.url(custom.url)
  out.custom.name=custom.name;out.custom.origin=u.origin;out.custom.rows=P.public_rows(custom.rows);out.custom.counts=P.counts(custom.rows)
  out.custom.ready=good;out.custom.addr=good and a or nil;out.custom.port=good and p or nil;out.custom.subscription_mode=good and m or nil
  out.custom.last_success=custom.last_success;out.custom.last_attempt=custom.last_attempt;out.custom.error=custom.error
 end
 out.catalogue={}
 for _,src in ipairs(C.entries) do
  local item=C.public(src)
  if src.id=="jsyd" then item.enabled=out.preset.enabled
  else
   local c=catalogue[src.id]
   item.enabled=c~=nil or catalogue_invalid[src.id]==true
   item.auto=c and c.auto or false
   item.error=catalogue_invalid[src.id] and "storage" or nil
   if c then
    local good,a,p,_,m=pcall(endpoint,c.rows)
    item.rows=P.public_rows(c.rows);item.counts=P.counts(c.rows)
    item.ready=good;item.addr=good and a or nil;item.port=good and p or nil;item.subscription_mode=good and m or nil
    item.last_success=c.last_success;item.last_attempt=c.last_attempt;item.error=c.error
   end
  end
  out.catalogue[#out.catalogue+1]=item
 end
 return out
end
local function rpc(action)
 if action=="list" then print('{"status":{},"save":{"m3u":"str"},"clear":{},"export":{"source":"str"},"subscription":{"source":"str"},"preset_add":{},"preset_refresh":{},"preset_remove":{},"preset_auto":{"enabled":true},"custom_set":{"name":"str","url":"str"},"custom_refresh":{},"custom_remove":{},"custom_auto":{"enabled":true},"catalogue_add":{"id":"str"},"catalogue_refresh":{"id":"str"},"catalogue_remove":{"id":"str"},"catalogue_auto":{"id":"str","enabled":true}}');return end
 if action=="auto-enabled" then os.exit(any_auto() and 0 or 1) end
 if action=="delay" then print(source_delay());return end
 if action=="scheduled" then
  local a,p=pcall(load_preset);local b,c=pcall(load_custom)
  if clock_valid(os.time()) then
   if a and p and p.auto and delay(p)==0 then refresh_preset(p) end
   if b and c and c.auto and delay(c)==0 then refresh_custom(c) end
   -- One catalogue update per timer wake; avoid long lock holds when several
   -- subscriptions become due together. Next delay is zero until all are done.
   for _,src in ipairs(C.entries) do
    if C.file(src) then local good,t=pcall(load_catalogue,src)
     if good and t and t.auto and delay(t)==0 then refresh_catalogue(src,t);break end
    end
   end
  end
  return
 end
 if action=="status" or action=="clear" or action=="preset_add" or action=="preset_refresh" or action=="preset_remove" or action=="custom_refresh" or action=="custom_remove" then request(true,{}) end
 if action=="save" then
  local p=request(false,{m3u=true});save(p.m3u)
 elseif action=="clear" then
  if safe_dir(false) and fs.lstat(path) then must(fs.unlink(path),"Cannot revoke subscription") end
 elseif action=="preset_add" then
  must(not (safe_dir(false) and fs.lstat(preset_path)),"Preset already added")
  local t={id="jsyd",token=random(),auto=false};refresh_preset(t)
 elseif action=="preset_refresh" then
  local t=must(load_preset(),"Add the preset first");refresh_preset(t)
 elseif action=="preset_remove" then
  if safe_dir(false) then
   local f,code=fs.lstat(preset_path)
   if f then must(f.type=="reg" and f.uid==0 and f.nlink==1 and f.modedec==600,"Unsafe playlist file");must(fs.unlink(preset_path),"Cannot remove preset")
   else must(code==2,"Unsafe playlist file") end
  end
  manage_timer(any_auto())
 elseif action=="preset_auto" then
  local q=request(false,{enabled=true});must(type(q.enabled)=="boolean","Invalid automation setting")
  local t=must(load_preset(),"Add the preset first")
  t.auto=q.enabled;preset_save(t)
  if not manage_timer(any_auto()) and t.auto then t.auto=false;preset_save(t);manage_timer(any_auto());error("Unable to start daily refresh",0) end
 elseif action=="custom_set" then
  local q=request(false,{name=true,url=true});local u=H.url(q.url)
  must(type(q.name)=="string" and #q.name>=1 and #q.name<=80 and not q.name:find('[%z\1-\31<>"\\]'),"Invalid source name")
  must(u and u.scheme=="https","Custom subscription requires HTTPS")
  local ok,old=pcall(load_custom);must(ok,"Unsafe playlist file")
  local good,raw,err=pcall(fetch_custom,u.raw)
  must(good and raw,err=="invalid" and "Invalid subscription text" or "Custom source download rejected")
  -- Failed replacement never changes an existing cache or its private token.
  custom_save({id="custom",name=q.name,url=u.raw,raw=raw,token=old and old.url==u.raw and old.token or random(),auto=old and old.auto==true or false,last_success=os.time(),last_attempt=os.time()})
 elseif action=="custom_refresh" then
  local t=must(load_custom(),"Add a custom source first");refresh_custom(t)
 elseif action=="custom_remove" then
  if safe_dir(false) then
   local f,code=fs.lstat(custom_path)
   if f then must(f.type=="reg" and f.uid==0 and f.nlink==1 and f.modedec==600,"Unsafe playlist file");must(fs.unlink(custom_path),"Cannot remove custom source")
   else must(code==2,"Unsafe playlist file") end
  end
  manage_timer(any_auto())
 elseif action=="custom_auto" then
  local q=request(false,{enabled=true});must(type(q.enabled)=="boolean","Invalid automation setting")
  local t=must(load_custom(),"Add a custom source first");t.auto=q.enabled;custom_save(t)
  if not manage_timer(any_auto()) and t.auto then t.auto=false;custom_save(t);manage_timer(any_auto());error("Unable to start daily refresh",0) end
 elseif action=="catalogue_add" or action=="catalogue_refresh" or action=="catalogue_remove" or action=="catalogue_auto" then
  local q=request(false,action=="catalogue_auto" and {id=true,enabled=true} or {id=true})
  local src=must(C.get(q.id),"Invalid source")
  local file=dir.."/"..must(C.file(src),"Invalid source")
  if action=="catalogue_add" then
   must(not (safe_dir(false) and fs.lstat(file)),"Preset already added")
   refresh_catalogue(src,{id=src.id,token=random(),auto=false})
  elseif action=="catalogue_refresh" then
   refresh_catalogue(src,must(load_catalogue(src),"Add the preset first"))
  elseif action=="catalogue_remove" then
   if safe_dir(false) then
    local f,code=fs.lstat(file)
    if f then must(f.type=="reg" and f.uid==0 and f.nlink==1 and f.modedec==600,"Unsafe playlist file");must(fs.unlink(file),"Cannot remove preset")
    else must(code==2,"Unsafe playlist file") end
   end
   manage_timer(any_auto())
  else
   must(type(q.enabled)=="boolean","Invalid automation setting")
   local t=must(load_catalogue(src),"Add the preset first")
   t.auto=q.enabled;catalogue_save(src,t)
   if not manage_timer(any_auto()) and t.auto then t.auto=false;catalogue_save(src,t);manage_timer(any_auto());error("Unable to start daily refresh",0) end
  end
 elseif action~="status" and action~="subscription" and action~="export" then error("Unknown method",0) end
 local personal_ok,t=pcall(load);if not personal_ok then t={rows={},invalid=true} end
 local preset_ok,preset=pcall(load_preset);if not preset_ok then preset=nil end
 local custom_ok,custom=pcall(load_custom);if not custom_ok then custom=nil end
 local catalogue,catalogue_invalid={},{}
 for _,src in ipairs(C.entries) do if C.file(src) then
  local good,v=pcall(load_catalogue,src)
  if good then catalogue[src.id]=v else catalogue_invalid[src.id]=true end
 end end
 if action=="export" then
  local q=request(false,{source=true});local rows=source_rows(q.source or "personal",t,preset,custom,catalogue)
  must(#rows>0,"Import channels first")
  print(json.stringify({ok=true,m3u=P.export(rows,nil)}));return
 elseif action=="subscription" then
  local q=request(true,{source=true});local source=q.source or "personal"
  must(source=="personal" or source=="preset" or source=="custom" or C.file(source),"Invalid subscription source")
  local rows,token=source_rows(source,t,preset,custom,catalogue)
  local ok,addr=pcall(endpoint,rows)
  must(ok and token and #rows>0,"Confirm private LAN and eligible channels first")
  print(json.stringify({ok=true,addr=addr,token=token,source=source}));return
 end
 print(json.stringify(public_status(t,preset,not preset_ok,custom,not custom_ok,catalogue,catalogue_invalid)))
end
local function cgi()
 local query=os.getenv("QUERY_STRING") or ""
 local source,token="personal",query:match("^token=([a-f0-9]+)$")
 if not token then source="preset";token=query:match("^source=preset&token=([a-f0-9]+)$") end
 if not token then source="custom";token=query:match("^source=custom&token=([a-f0-9]+)$") end
 if not token then source,token=query:match("^source=(catalog%-[a-z0-9%-]+)&token=([a-f0-9]+)$");must(C.file(source),"Forbidden") end
 must(os.getenv("REQUEST_METHOD")=="GET" and token and #token==64,"Forbidden")
 local t;if source=="preset" then t=load_preset() elseif source=="custom" then t=load_custom() elseif C.file(source) then t=load_catalogue(C.get(source)) else t=load() end
 must(t and t.token==token,"Forbidden")
 local addr,port,mask=endpoint(t.rows)
 local remote=os.getenv("REMOTE_ADDR") or ""
 local host=os.getenv("HTTP_HOST") or ""
 must(os.getenv("SERVER_ADDR")==addr and not os.getenv("HTTP_FORWARDED") and not os.getenv("HTTP_X_FORWARDED_FOR") and not os.getenv("HTTP_X_REAL_IP"),"Forbidden")
 must(P.private4(remote) and P.same_subnet(remote,addr,mask) and (host==addr or host:match("^"..addr:gsub("%.","%%.")..":%d+$") or host=="router.lan" or host:match("^router%.lan:%d+$")),"Forbidden")
 -- The peer must be routed through br-lan, not just share a private IP range.
 local r=must(io.popen("ip -4 route get "..remote.." 2>/dev/null","r"),"Forbidden")
 local route=r:read(4097);r:close()
 must(route and #route<=4096 and route:match("%sdev%s+br%-lan[%s\n]"),"Forbidden")
 local base=port and "http://"..addr..":"..port or nil
 -- Render before writing HTTP headers so errors cannot leak partial content.
 local result=P.export(t.rows,base)
 io.write("Content-Type: audio/x-mpegurl; charset=utf-8\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nReferrer-Policy: no-referrer\r\nContent-Disposition: attachment; filename=iptv.m3u\r\n\r\n",result)
end
if arg[1]=="cgi" then
 local ok=pcall(cgi);if not ok then io.write("Status: 403 Forbidden\r\nContent-Type: text/plain\r\nCache-Control: no-store\r\n\r\nForbidden\n") end
else
 local ok,err=pcall(rpc,arg[1]);if not ok then
  if arg[1]=="auto-enabled" then os.exit(1) end
  if arg[1]=="delay" then print("86400");return end
  if arg[1]=="scheduled" then return end
  -- Only parser/controller fixed diagnostics are surfaced; never raw URI,
  -- credential, shell command, proxy configuration or native curl output.
  local known={
   ["M3U 最大 256 KiB"]=true,["无效 UTF-8 或控制字符"]=true,["M3U 行过长"]=true,
   ["需要标准 #EXTM3U 文件头"]=true,["缺少频道地址"]=true,["无效频道名称或分组"]=true,
   ["不支持 HLS/VLC/Kodi 指令"]=true,["需要 #EXTINF 与合法 UDP/RTP 组播或 HTTP(S) 单播地址"]=true,
   ["每个来源最多 500 个频道"]=true,["没有完整频道"]=true,
   ["Invalid request"]=true,["Request too large"]=true,["Preset already added"]=true,
   ["Add the preset first"]=true,["Unable to start daily refresh"]=true,["Invalid source"]=true,
   ["Confirm private LAN and eligible channels first"]=true,["Import channels first"]=true,
   ["Invalid source name"]=true,["Custom subscription requires HTTPS"]=true,["Invalid subscription text"]=true,["Custom source download rejected"]=true,["Add a custom source first"]=true,
   ["Unsafe playlist directory"]=true,["Unsafe playlist file"]=true,["Cannot safely save playlist"]=true
  }
  local msg=type(err)=="string" and known[err] and err or "Playlist operation failed"
  print(json.stringify({ok=false,error=msg}))
 end
end
