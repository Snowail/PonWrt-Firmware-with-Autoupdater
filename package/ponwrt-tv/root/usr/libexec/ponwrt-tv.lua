#!/usr/bin/lua5.1
-- SPDX-License-Identifier: Apache-2.0
-- Private narrow CGI and root-only setup. No management ubus HTTP handler.
local fs,json,P=require("nixio.fs"),require("luci.jsonc"),require("luci.ponwrt_iptv_playlist")
local nixio=require("nixio")
local C=require("luci.ponwrt_iptv_catalogue")
local OTT=dofile("/usr/libexec/ponwrt-tv-ott.lua")
local DIR="/etc/ponwrt-tv"
local TLS=DIR.."/tls"
local DEVICE_CA="/etc/ponwrt-tls/ca/ca.crt"
local PL="/etc/ponwrt-iptv-playlist"
local RUN="/var/run/ponwrt-tv"
local PORT=8443
local RECHECK_SECONDS=30
local OTT_MAX_MANIFEST=262144
-- HLS segments are piped in ~12KiB chunks, not cached in router RAM.
-- A 10s high-bitrate carrier MPEG-TS segment can exceed the old 8MiB
-- limit; preserve a finite transport bound with room for 4K/HD peaks.
local OTT_MAX_SEGMENT=33554432
local OTT_TOKEN_TTL=120
local OTT_PLAYLIST_MAX=7200
local function ott_now() return os.time() end
local domain_pattern="^[a-z0-9][a-z0-9%.%-]*%.lan$"
local function must(v,m) if not v then error(m or "Forbidden",0) end return v end
local function dir(p,create)
 local s,code=fs.lstat(p)
 if not s and create and code==2 then must(fs.mkdir(p,"700"),"Cannot create private directory");s=fs.lstat(p) end
 must(s and s.type=="dir" and s.uid==0 and s.modedec==700,"Unsafe private directory")
end
local function regular(p,max,mode,optional)
 local s,code=fs.lstat(p)
 if not s and optional and code==2 then return nil end
 must(s and s.type=="reg" and s.uid==0 and s.nlink==1 and (not mode or s.modedec==mode) and s.size>0 and s.size<=max,"Unsafe private file")
 return s
end
local function read(p,max,mode,optional)
 local s=regular(p,max,mode,optional);if not s then return nil end
 local f=must(io.open(p,"rb"));local v=f:read(max+1);f:close()
 local after=fs.lstat(p)
 must(v and #v==s.size and after and after.type==s.type and after.uid==s.uid and after.nlink==s.nlink and after.ino==s.ino and after.dev==s.dev and after.size==s.size and after.mtime==s.mtime and after.ctime==s.ctime and after.modedec==s.modedec,"File changed during read")
 return v
end
local function random()
 local f=must(io.open("/dev/urandom","rb"));local v=f:read(32);f:close();must(v and #v==32)
 return (v:gsub(".",function(c)return string.format("%02x",c:byte()) end))
end
local function atomic(p,v,mode)
 local tmp=p.."."..random()
 local f=must(io.open(tmp,"wb"));local ok=f:write(v);local closed=f:close()
 if not(ok and closed and fs.chmod(tmp,tostring(mode or 600)) and fs.rename(tmp,p)) then fs.unlink(tmp);error("Cannot save private file",0) end
end
local function capture(cmd,max)
 max=max or 262144
 local f=must(io.popen(cmd.." 2>/dev/null; printf '\n__PONWRT_TV_RC__%s' $?","r"));local s=f:read(max+64);f:close()
 local out,rc=(s or ""):match("^(.*)\n__PONWRT_TV_RC__(%d+)$")
 must(out and tonumber(rc)==0 and #out<=max,"Cannot inspect local service")
 return out
end
local function jcap(cmd)
 local t=json.parse(capture(cmd));must(type(t)=="table","Cannot inspect local service");return t
end
-- New system UI installs this exact shared module. A legacy system package
-- may legitimately lack it; only ENOENT permits the old root-only CLI.
-- Existing, malformed, unloadable or rejecting native validators fail closed.
local TLS_LAN_MODULE="/usr/lib/lua/luci/ponwrt_tls_lan.lua"
local tls_lan_helper
local function lan()
 local st,code=fs.lstat(TLS_LAN_MODULE)
 local t
 if not st and code==2 then
  t=jcap("/usr/libexec/ponwrt-tls-control tv-check-lan")
 else
  must(st and st.type=="reg" and st.uid==0 and st.nlink==1 and st.modedec==644,"Unsafe native LAN validator")
  if not tls_lan_helper then tls_lan_helper=must(dofile(TLS_LAN_MODULE),"Native LAN validator missing") end
  must(type(tls_lan_helper)=="table" and type(tls_lan_helper.tv_lan)=="function","Invalid native LAN validator")
  t=tls_lan_helper.tv_lan()
 end
 local mask=tonumber(t.mask)
 must(t.ok==true and P.private4(t.addr) and mask and mask>=8 and mask<=30 and mask%1==0,"Unsupported current safe LAN topology")
 return t.addr,mask
end
local function netcidr(addr,mask)
 local num=P.ip4(addr);local f=2^(32-mask);num=math.floor(num/f)*f
 local a=math.floor(num/16777216);local b=math.floor(num/65536)%256;local c=math.floor(num/256)%256;local d=num%256
 return string.format("%d.%d.%d.%d/%d",a,b,c,d,mask)
end
local function host_valid(h)
 if type(h)~="string" or #h>63 or not h:match(domain_pattern) or h:find("..",1,true) then return false end
 for l in h:gmatch("[^.]+") do if not l:match("^[a-z0-9][a-z0-9%-]*$") or l:sub(-1)=="-" then return false end end
 return true
end
local function requested_enabled()
 return capture("uci -q get ponwrt_tv.main.enabled",8):match("^1\n$")~=nil
end
local function access_mode()
 local ok,v=pcall(capture,"uci -q get ponwrt_tv.main.access",16)
 return ok and v:match("^([^\n]+)\n$") or nil
end
local function enabled() return access_mode()=="lan" and requested_enabled() end
local function dns_entries(addr,rr)
 local raw=capture("dig @"..addr.." +time=2 +tries=1 +short "..rr.." tv.router.lan",8192)
 local arr={};for line in raw:gmatch("[^\n]+") do arr[#arr+1]=line end
 return arr
end
local function dns_match(addr)
 local a=dns_entries(addr,"A");local aaaa=dns_entries(addr,"AAAA")
 return #a==1 and a[1]==addr and #aaaa==0
end
local function filehash(p)
 local v=capture("sha256sum "..p,1024):match("^([0-9a-f]+) ")
 must(v and #v==64,"Cannot hash private TV certificate material")
 return v
end
local function prepare()
 must(enabled(),"TV is explicitly disabled")
 local h=capture("uci -q get ponwrt_tv.main.hostname",80):match("^([^\n]+)\n$")
 must(h=="tv.router.lan" and host_valid(h),"Invalid fixed TV hostname")
 local addr,mask=lan();must(dns_match(addr),"TV DNS name is not the exact current LAN address")
 dir(TLS,false);must(not fs.lstat(DIR.."/tls-pending.json"),"TV certificate transaction pending")
 regular(TLS.."/leaf.pem",65536,644);regular(TLS.."/key.pem",16384,600)
 -- Require currently valid matching leaf hostname and private key. The browser must trust its CA.
 local cert=TLS.."/leaf.pem"
 regular(DEVICE_CA,32768,600)
 local san=capture("openssl x509 -in "..cert.." -noout -ext subjectAltName",65536)
 local match=false
 for v in san:gmatch("DNS:([^,%s]+)") do if v==h then match=true end end
 must(match,"Leaf certificate must contain the exact private DNS SAN")
 local hostcheck=os.execute("openssl verify -CAfile "..DEVICE_CA.." -purpose sslserver -verify_hostname "..h.." "..cert.." >/dev/null 2>&1")
 must(hostcheck==0,"Invalid/not-yet-valid/expired TLS certificate or hostname mismatch")
 local certkey=capture("openssl x509 -in "..TLS.."/leaf.pem -pubkey -noout",8192)
 local pkey=capture("openssl pkey -in "..TLS.."/key.pem -passin pass: -pubout",8192)
 must(#certkey>0 and certkey==pkey,"TLS private key mismatch")
 -- No existing listener on the dedicated port (even wildcard or IPv6).
 for _,path in ipairs({"/proc/net/tcp","/proc/net/tcp6"}) do
  local f=io.open(path,"r")
  if f then for l in f:lines() do
   local p,state=l:match("^%s*%d+:%s+[0-9A-F]+:([0-9A-F]+)%s+[0-9A-F]+:[0-9A-F]+%s+([0-9A-F]+)")
   must(not(p and tonumber(p,16)==PORT and state=="0A"),"Port 8443 is already listening")
  end;f:close() end
 end
 dir(RUN,true)
 atomic(RUN.."/listener.json",json.stringify({addr=addr,mask=mask,host=h,port=PORT,cert=filehash(TLS.."/leaf.pem"),key=filehash(TLS.."/key.pem"),ca=filehash(DEVICE_CA)}))
 print(addr.." "..netcidr(addr,mask))
end
local function guard_ok()
 if not pcall(dir,RUN,false) then return false end
 local ok,want=pcall(read,RUN.."/guard.sha",80,600)
 if not ok or not want or not want:match("^[0-9a-f]+\n$") or #want~=65 then return false end
 local valid,raw=pcall(capture,"nft -j list table inet ponwrt_tv | sha256sum",128)
 return valid and raw:match("^([0-9a-f]+) ")==want:sub(1,64)
end
local function check_runtime()
 must(enabled() and not fs.lstat(DIR.."/tls-pending.json") and guard_ok(),"TV input guard or certificate state changed")
 dir(RUN,false)
 local c=must(json.parse(read(RUN.."/listener.json",1024,600)))
 local addr,mask=lan()
 must(c.addr==addr and c.mask==mask and c.host=="tv.router.lan" and c.port==PORT and dns_match(addr),"TV safe LAN or DNS changed")
 regular(TLS.."/leaf.pem",65536,644);regular(TLS.."/key.pem",16384,600);regular(DEVICE_CA,32768,600)
 must(c.cert==filehash(TLS.."/leaf.pem") and c.key==filehash(TLS.."/key.pem") and c.ca==filehash(DEVICE_CA),"TV certificate material changed")
 must(os.execute("openssl x509 -in "..TLS.."/leaf.pem -noout -checkend 0 >/dev/null 2>&1")==0,"TV TLS leaf expired")
end
local function request_guard()
 must(enabled() and not fs.lstat(DIR.."/tls-pending.json") and guard_ok())
 dir(RUN,false)
 local c=must(json.parse(read(RUN.."/listener.json",1024,600)))
 local addr,mask=lan()
 must(c.addr==addr and c.mask==mask and c.host=="tv.router.lan" and host_valid(c.host) and c.port==PORT)
 local host=c.host..":"..PORT
 local peer=os.getenv("REMOTE_ADDR") or ""
 must(os.getenv("HTTPS")=="on" and os.getenv("SERVER_ADDR")==addr and os.getenv("HTTP_HOST")==host)
 must(P.private4(peer) and P.same_subnet(peer,addr,mask))
 must(not os.getenv("HTTP_FORWARDED") and not os.getenv("HTTP_X_FORWARDED_FOR") and not os.getenv("HTTP_X_REAL_IP"))
 local route=capture("ip -4 route get "..peer,4096)
 must(route:match("%sdev%s+br%-lan[%s\n]"))
 local origin=os.getenv("HTTP_ORIGIN");must(not origin or origin=="https://"..host)
 local site=os.getenv("HTTP_SEC_FETCH_SITE");must(not site or site=="same-origin" or site=="none")
 must(os.getenv("REQUEST_METHOD")=="GET")
 return c
end
local function rows()
 local st,code=fs.lstat(PL)
 if not st and code==2 then return {},{} end
 dir(PL,false)
 local out,lookup={},{}
 local sources={{"channels.json"},{"preset-jsyd.json","jsyd"},{"subscription-custom.json","custom"}}
 for _,s in ipairs(C.entries) do if C.file(s) then sources[#sources+1]={C.file(s),s.id,s} end end
 for _,file in ipairs(sources) do
  local function read_rows()
   local raw=read(PL.."/"..file[1],524288,600,true)
   if not raw then return {} end
   local data=must(json.parse(raw));must(not file[2] or data.id==file[2],"Invalid private source")
   if data.raw==nil then return {} end
   must(type(data.raw)=="string")
   return file[3] and C.stored(file[3],data.raw) or P.parse(data.raw)
  end
  local ok,all=pcall(read_rows)
  -- A corrupt optional catalogue source should not hide working personal,
  -- legacy preset or custom channels. The management page reports its error.
  must(ok or file[3],"Invalid private source")
  for _,r in ipairs(ok and all or {}) do
   if type(r.channel)=="string" and P.channel(r.channel:gsub("^([^/]+)/","%1://"))==r.channel then
    local id=r.channel:gsub("[^a-z0-9]","-")
    if not lookup[id] then lookup[id]=r.channel;out[#out+1]={id=id,name=r.name,group=r.group,kind="ts"} end
   end
  end
 end
 return out,lookup
end
local function ott_path()
 dir(DIR,false)
 return DIR.."/ott-approved.json"
end
local function library_text(owner)
 must(owner=="personal" or owner=="jsyd" or owner=="custom","Unknown channel source")
 local st,code=fs.lstat(PL);if not st and code==2 then return nil end
 dir(PL,false)
 local n=owner=="personal" and "channels.json" or owner=="jsyd" and "preset-jsyd.json" or "subscription-custom.json"
 return read(PL.."/"..n,524288,600,true)
end
local function library_data(owner,text)
 if not text then return nil end
 local data=must(json.parse(text),"Invalid private IPTV source")
 if owner~="personal" then must(data.id==owner,"Unexpected subscription source") end
 if data.raw==nil then return nil end
 must(type(data.raw)=="string" and type(data.token)=="string" and #data.token==64 and data.token:match("^[a-f0-9]+$"),"Invalid private IPTV source")
 return data.raw,data.token
end
local function library_raw(owner) return library_data(owner,library_text(owner)) end
local function parse_ott(raw,skip_unsafe)
 local entries,seen,skipped,unsafe={},{},0,0
 for _,r in ipairs(P.parse(raw)) do
  if r.kind=="multicast" or r.channel then skipped=skipped+1
  else
   local u=OTT.url(r.url)
   if not u then must(skip_unsafe,"Invalid or unsafe HTTP(S) source");unsafe=unsafe+1
   elseif not seen[u.raw] then
    must(OTT.label(r.name,200) and OTT.label(r.group,100),"Invalid OTT channel/group")
    seen[u.raw]=true;entries[#entries+1]={url=u.raw,kind=u.kind,name=r.name,group=r.group}
   end
  end
 end
 return entries,skipped,unsafe
end
-- SHA256 only for an administrator-approved exact normalized URL, computed at
-- approval/migration, not via a shell argument or a viewer-side URL endpoint.
local function fingerprint(data)
 local a,b=nixio.pipe();local c,d=nixio.pipe();must(a and b and c and d,"SHA256 unavailable")
 local pid=nixio.fork();must(pid,"SHA256 fork failed")
 if pid==0 then
  b:close();c:close()
  if not nixio.dup(a,nixio.stdin) or not nixio.dup(d,nixio.stdout) then os.exit(1) end
  a:close();d:close();nixio.exec("/usr/bin/sha256sum");os.exit(127)
 end
 a:close();d:close();local written=0
 while written<#data do local n=b:write(data:sub(written+1));if not n or n<=0 then break end;written=written+n end
 b:close();local pieces={} local length=0
 while length<96 do local x=c:read(96-length);if not x or #x==0 then break end;pieces[#pieces+1]=x;length=length+#x end
 c:close();local _,why,code=nixio.waitpid(pid)
 local h=table.concat(pieces):match("^([0-9a-f]+)%s+%-")
 must(written==#data and why=="exited" and code==0 and h and #h==64,"SHA256 unavailable")
 return h
end
local function valid_fingerprint(v)return type(v)=="string" and #v==64 and v:match("^[0-9a-f]+$") end
-- Revalidate EXACT original bytes and original file integrity on every lookup.
-- Keep a bounded root-private, volatile index of the eligible row IDs. The
-- index contains no substitute URL authority: on a hit we rebuild rows from
-- the actual current approved JSON and normalize the selected URL on use.
-- No expiry interval, unverified mtime shortcut, or cross-request guard cache.
-- A concurrent owner edit (even with the same owner token), chmod, rename,
-- or approval revision invalidates the snapshot. Parser changes must bump
-- this schema; the private RUN directory is also lost at reboot.
local OTT_INDEX_SCHEMA="ott-eligible-v1-r11"
local OTT_INDEX_MAX=2097152
local ott_cache
local function snapshot_matches(snapshot,raw)
 if snapshot.raw~=raw or type(snapshot.owners)~="table" then return false end
 for owner,text in pairs(snapshot.owners) do
  if owner~="personal" and owner~="jsyd" and owner~="custom" or text~=false and type(text)~="string" then return false end
  local ok,current=pcall(library_text,owner)
  if not ok or (current or false)~=text then return false end
 end
 return true
end
local function approved_data(raw)
 local t=must(json.parse(raw));must(type(t.rev)=="string" and #t.rev==64 and t.rev:match("^[0-9a-f]+$") and type(t.rows)=="table" and #t.rows<=500)
 return t
end
local function rows_from_index(idx,raw)
 if type(idx)~="table" or idx.schema~=OTT_INDEX_SCHEMA or type(idx.eligible)~="table" or not snapshot_matches(idx,raw) then return nil end
 local t=approved_data(raw)
 if idx.rev~=t.rev then return nil end
 local map,visible,seen={}, {}, {}
 local needed,found={},0
 for _,r in ipairs(t.rows) do
  local owner=r.owner or "manual"
  if owner~="manual" then
   if idx.owners[owner]==nil then return nil end
   needed[owner]=true
  end
  if idx.eligible[r.id]==true then
   -- All fields are from the live approved JSON, never from cached derived
   -- URLs. Exact approved bytes attest that these rows were validated.
   if map[r.id] then return nil end
   map[r.id]={id=r.id,url={raw=r.url,kind=r.kind},name=r.name,group=r.group,owner=owner,ownerToken=r.ownerToken,fingerprint=valid_fingerprint(r.fingerprint) and r.fingerprint or nil}
   found=found+1
   if not seen[r.url] then
    seen[r.url]=true;visible[#visible+1]={id=r.id,name=r.name,group=r.group,kind="ott-"..r.kind,fingerprint=valid_fingerprint(r.fingerprint) and r.fingerprint or nil}
   end
  end
 end
 -- Reject malformed/extra owner and ID entries, even in a private cache.
 for owner in pairs(idx.owners) do if not needed[owner] then return nil end end
 local count=0
 for id,v in pairs(idx.eligible) do
  if v~=true or not map[id] then return nil end
  count=count+1
 end
 if count~=found then return nil end
 return {raw=raw,owners=idx.owners,visible=visible,map=map,rev=t.rev}
end
local function load_index(raw)
 local ok,entry=pcall(function()
  dir(RUN,false)
  local text=read(RUN.."/ott-eligible.json",OTT_INDEX_MAX,600,true)
  if text then return rows_from_index(json.parse(text),raw) end
 end)
 return ok and entry or nil
end
local function save_index(entry)
 -- Only CGI, normal (non-legacy) validation results may populate the cache.
 -- Best effort: atomic publication, bounded size, concurrent readers either
 -- see a complete validated snapshot or recompute. No authorization depends
 -- on cache existence or writes succeeding.
 pcall(function()
  dir(RUN,false)
  -- Bound allocation before JSON escaping as well as final file size.
  local bytes=#entry.raw
  for _,text in pairs(entry.owners) do if type(text)=="string" then bytes=bytes+#text end end
  if bytes>524288 then return end
  local eligible={}
  for id in pairs(entry.map) do eligible[id]=true end
  local text=json.stringify({schema=OTT_INDEX_SCHEMA,raw=entry.raw,owners=entry.owners,rev=entry.rev,eligible=eligible})
  if type(text)=="string" and #text<=OTT_INDEX_MAX then atomic(RUN.."/ott-eligible.json",text) end
 end)
end
local function ott_load(allow_legacy)
 local raw=read(ott_path(),1600000,600,true)
 if not raw then ott_cache=nil;return {},{},nil end
 if ott_cache and ott_cache.legacy==allow_legacy and snapshot_matches(ott_cache,raw) then
  return ott_cache.visible,ott_cache.map,ott_cache.rev
 end
 ott_cache=nil
 local use_index=arg[1]=="cgi" and not allow_legacy
 if use_index then
  ott_cache=load_index(raw)
  if ott_cache then return ott_cache.visible,ott_cache.map,ott_cache.rev end
 end
 local t=approved_data(raw)
 local visible,map,allowed,seen={},{},{},{}
 local snapshots,cacheable={},true
 for _,r in ipairs(t.rows) do
  local u=OTT.url(r.url);local owner=r.owner or "manual"
  must((owner=="manual" or owner=="personal" or owner=="jsyd" or owner=="custom") and u and u.raw==r.url and u.kind==r.kind and OTT.label(r.name,200) and OTT.label(r.group,100) and type(r.id)=="string" and #r.id==28 and r.id:match("^ott%-[0-9a-f]+$"),"Unsafe approved OTT store")
  if owner~="manual" and allowed[owner]==nil then
   allowed[owner]={urls={}}
   local ok,rows,token=pcall(function()
    local text=library_text(owner);snapshots[owner]=text or false
    local source,token=library_data(owner,text)
    if not source then return {},nil end
    return (parse_ott(source,true)),token
   end)
   if not ok then cacheable=false end
   if ok then allowed[owner].token=token;for _,x in ipairs(rows) do allowed[owner].urls[x.url]=true end end
  end
  -- A preset refresh can only remove/revoke old approved exact URLs; it
  -- cannot grant approval to any new/mutated URL or trigger fetching.
  if owner=="manual" or allowed[owner].urls[r.url] and (r.ownerToken==allowed[owner].token or allow_legacy and not r.ownerToken) then
   must(not map[r.id],"Duplicate approval ID")
   map[r.id]={id=r.id,url=u,name=r.name,group=r.group,owner=owner,ownerToken=owner~="manual" and allowed[owner].token or nil,fingerprint=valid_fingerprint(r.fingerprint) and r.fingerprint or nil}
   if not seen[r.url] then seen[r.url]=true;visible[#visible+1]={id=r.id,name=r.name,group=r.group,kind="ott-"..u.kind,fingerprint=valid_fingerprint(r.fingerprint) and r.fingerprint or nil} end
  end
 end
 if cacheable then
  ott_cache={raw=raw,legacy=allow_legacy,owners=snapshots,visible=visible,map=map,rev=t.rev}
  if use_index then save_index(ott_cache) end
 end
 return visible,map,t.rev
end
local function ott_preview(raw,owner,ownerToken)
 local entries,skipped,unsafe=parse_ott(raw,owner~="manual")
 must(#entries>0,"No safe HTTP(S) channels in this source")
 local token=random();atomic(DIR.."/ott-preview.json",json.stringify({token=token,expires=os.time()+300,raw=raw,owner=owner,ownerToken=ownerToken}))
 local hosts={}
 for _,r in ipairs(entries) do
  local u=OTT.url(r.url);local v=hosts[u.origin] or {hls=0,ts=0}
  v[u.kind]=v[u.kind]+1;hosts[u.origin]=v
 end
 return {ok=true,approvedCount=#entries,skippedMulticast=skipped,skippedUnsupported=unsafe,origins=hosts,approvalToken=token,expiresSeconds=300,source=owner}
end
local function ott_admin(action,param)
 dir(DIR,true)
 local p=DIR.."/ott-preview.json"
 if action=="ott-preview" then
  must(type(param)=="string" and param:match("^/tmp/[A-Za-z0-9_.%-]+%.m3u8?$"),"Upload a private root-owned M3U file under /tmp (mode 600)")
  return ott_preview(read(param,262144,600),"manual")
 elseif action=="ott-preview-library" then
  local raw,token=library_raw(param);must(raw and token,"No current private source")
  return ott_preview(raw,param,token)
 elseif action=="ott-commit" then
  local t=must(json.parse(read(p,524288,600)))
  must(type(param)=="string" and #param==64 and param==t.token and type(t.expires)=="number" and t.expires>=os.time(),"Invalid/expired approval token")
  local owner=t.owner or "manual";must(owner=="manual" or owner=="personal" or owner=="jsyd" or owner=="custom")
  if owner~="manual" then local raw,token=library_raw(owner);must(raw==t.raw and token==t.ownerToken,"Source changed; preview its current contents again") end
  local entries=parse_ott(t.raw,owner~="manual")
  local _,old=ott_load();local previous,merged={},{}
  for _,r in pairs(old) do
   if r.owner==owner then previous[r.url.raw]=r
   else merged[#merged+1]={id=r.id,url=r.url.raw,kind=r.url.kind,name=r.name,group=r.group,owner=r.owner,ownerToken=r.ownerToken,fingerprint=r.fingerprint} end
  end
  for _,r in ipairs(entries) do local old=previous[r.url];r.id=old and old.id or "ott-"..random():sub(1,24);r.fingerprint=old and old.fingerprint or fingerprint(r.url);r.owner=owner;r.ownerToken=t.ownerToken;merged[#merged+1]=r end
  must(#merged<=500,"Maximum 500 total approved OTT channels")
  atomic(ott_path(),json.stringify({rev=random(),rows=merged}));must(fs.unlink(p))
  return {ok=true,count=#entries}
 elseif action=="ott-clear" then
  must(param=="" or param==nil or param=="manual" or param=="personal" or param=="jsyd" or param=="custom" or param=="all")
  local target=ott_path()
  if param=="" or not param or param=="all" then
   if fs.lstat(target) then regular(target,1600000,600);must(fs.unlink(target)) end
  else
   local _,old=ott_load();local retained={}
   for _,r in pairs(old) do if r.owner~=param then retained[#retained+1]={id=r.id,url=r.url.raw,kind=r.url.kind,name=r.name,group=r.group,owner=r.owner,ownerToken=r.ownerToken,fingerprint=r.fingerprint} end end
   atomic(target,json.stringify({rev=random(),rows=retained}))
  end
  if fs.lstat(p) then regular(p,524288,600);must(fs.unlink(p)) end
  return {ok=true}
 else error("unknown OTT administration action",0) end
end

local function relay_endpoint(c)
 local st=jcap("/usr/libexec/rpcd/ponwrt.iptv call status </dev/null")
 local s=st.state or {};if s.mode=="bridge" and s.relay then s={mode="http",downstream="lan",listen_addr=s.relay.listen_addr,port=s.relay.port} end;local relay=((st.services or {}).rtp2httpd or (st.services or {}).udpxy)
 local port=tonumber(s.port)
 must(not st.error and not st.conflict and not st.pending and s.mode=="http" and s.downstream=="lan" and s.listen_addr==c.addr and port and port>=1024 and port<=65535 and port%1==0 and port~=PORT and (relay==true or type(relay)=="table" and relay.running==true),"IPTV HTTP relay is not confirmed and running")
 return c.addr,port
end
local sent=false
local function headers(status,ctype,extra)
 sent=true
 io.write("Status: ",status,"\r\nContent-Type: ",ctype,"\r\nCache-Control: no-store, no-cache, private\r\nX-Content-Type-Options: nosniff\r\nReferrer-Policy: no-referrer\r\nX-Frame-Options: DENY\r\n",extra or "","\r\n")
end
local function reply(status,t,extra)
 headers(status,"application/json; charset=utf-8",extra);io.write(json.stringify(t))
end
local function q(s)return "'"..s:gsub("'","'\\''").."'" end
local function public_address(u)return OTT.public_target(u,capture,jcap) end
local function bounded_line(f,limit)
 local t={}
 for i=1,limit do
  local b=f:read(1);if not b then return nil end
  if b=="\n" then return table.concat(t):gsub("\r$","") end
  t[#t+1]=b
 end
 return nil
end
local function upstream(u,kind,deadline)
 local ip,dev=public_address(u)
 local limit=kind=="manifest" and OTT_MAX_MANIFEST or kind=="segment" and OTT_MAX_SEGMENT or nil
 local seconds=kind=="manifest" and 12 or kind=="segment" and 30 or 7200
 seconds=math.min(seconds,deadline-os.time());must(seconds>0,"OTT upstream timeout")
 local cmd="curl -q --request GET --ipv4 --http1.1 --globoff --path-as-is --fail --silent --no-buffer --noproxy '*' --proto '=http,https' --connect-timeout 3 --speed-limit 1024 --speed-time 10 --max-time "..seconds.." --max-redirs 0 --include"
 if limit then cmd=cmd.." --max-filesize "..limit end
 cmd=cmd.." --interface "..q("if!"..dev).." --resolve "..q(u.host..":"..u.port..":"..ip).." "..q(u.raw).." 2>/dev/null"
 local started=os.time()
 local f=must(io.popen(cmd,"r"))
 local status=bounded_line(f,512)
 local code=status and tonumber(status:match("^HTTP/1%.[01] (%d%d%d)%s") or status:match("^HTTP/1%.[01] (%d%d%d)$"))
 if not code then f:close();error((os.time()>=deadline or os.time()-started>=9) and "OTT upstream timeout" or "OTT upstream unavailable",0) end
 local redirected=code==301 or code==302 or code==303 or code==307 or code==308
 if code~=200 and not redirected then f:close();error("OTT upstream HTTP error",0) end
 local length,location=nil,nil;local bytes=#status
 while true do
  local l=bounded_line(f,4096)
  if l==nil then f:close();error("Invalid upstream headers",0) end
  bytes=bytes+#l+2
  if bytes>8192 then f:close();error("Upstream headers too large",0) end
  if l=="" then break end
  local k,v=l:match("^([A-Za-z0-9%-]+):%s*(.-)%s*$")
  if not k then f:close();error("Invalid upstream header",0) end
  k=k:lower()
  if k=="location" then
   if location or #v>2048 then f:close();error("Invalid OTT redirect",0) end
   location=v
  elseif k=="content-length" and not redirected then
   local n=tonumber(v);if not v:match("^%d+$") or not n or n<0 or (length and length~=n) then f:close();error("Upstream response too large or invalid",0) end
   if limit and n>limit then f:close();error(kind=="segment" and "OTT segment exceeds size limit" or "Upstream response too large or invalid",0) end
   length=n
  elseif k=="content-encoding" and not redirected and v:lower()~="identity" then f:close();error("Encoded upstream response unsupported",0) end
 end
 if redirected then
  f:close()
  must(location,"Invalid OTT redirect")
  return nil,nil,location
 end
 return f,length
end
local function ott_lookup(id)
 local _,map,rev=ott_load();local source=must(map[id],"Unapproved OTT channel")
 if not source.url.scheme then
  local u=OTT.url(source.url.raw)
  must(u and u.raw==source.url.raw and u.kind==source.url.kind,"Unsafe approved OTT store")
  source.url=u
 end
 return source,rev
end
local function ott_still(id,revision,url)
 local c=request_guard();must(c)
 local source,current=ott_lookup(id)
 must(current==revision and source.url.raw==url,"OTT approval changed")
end
local OTT_REDIRECT_MAX=5
local function upstream_chain(source,rev,requested,kind)
 local seen,chain={},{}
 local seconds=kind=="manifest" and 12 or kind=="segment" and 30 or 7200
 local deadline=os.time()+seconds
 local current=requested
 for hop=0,OTT_REDIRECT_MAX do
  -- Recheck the immutable original channel on every hop, including a
  -- delegated child. Destination DNS and actual WAN pin run independently.
  ott_still(source.id,rev,source.url.raw)
  must(os.time()<deadline,"OTT upstream timeout")
  must(not seen[current.raw],"OTT redirect loop")
  seen[current.raw]=true;chain[#chain+1]=current.raw
  local f,length,loc=upstream(current,kind,deadline)
  if f then return f,length,current,chain end
  must(hop<OTT_REDIRECT_MAX,"OTT redirect limit")
  current=must(OTT.resolve(current,loc),"Invalid OTT redirect")
 end
 error("OTT redirect limit",0)
end
local function ott_resource_dir()
 dir(RUN,false);local p=RUN.."/ott-manifests-v2";dir(p,true);return p
end
-- One short private lock serializes record creation, reads, renewal and cleanup.
-- Never hold it during DNS, upstream HTTP, or streaming I/O. A stable separate
-- lock file is essential because atomic rename replaces a manifest file inode.
local function with_registry(fn)
 local p=ott_resource_dir();local lock=RUN.."/ott-registry-v2.lock"
 local before=fs.lstat(lock)
 if before then must(before.type=="reg" and before.uid==0 and before.nlink==1 and before.modedec==600 and before.size==0,"Unsafe registry lock") end
 local fd=must(nixio.open(lock,"a","600"),"Cannot open private registry lock")
 local st=fs.lstat(lock)
 if not(st and st.type=="reg" and st.uid==0 and st.nlink==1 and st.modedec==600 and st.size==0) then fd:close();error("Unsafe registry lock",0) end
 if not fd:lock("lock",0) then fd:close();error("Cannot lock registry",0) end
 local result={pcall(fn,p)}
 fd:lock("ulock",0);fd:close()
 if not result[1] then error(result[2],0) end
 return unpack(result,2)
end
local function token_record(p,key)
 must(type(key)=="string" and #key==64 and key:match("^[0-9a-f]+$"))
 local path=p.."/"..key..".json"
 local t=must(json.parse(read(path,300000,600)))
 must(type(t.issued)=="number" and t.issued%1==0 and type(t.expires)=="number" and type(t.channel)=="string" and type(t.rev)=="string" and type(t.items)=="table" and #t.items>=1 and #t.items<=120,"Invalid manifest token")
 must(t.schema==2 and type(t.root)=="string" and OTT.url(t.root) and type(t.chain)=="table" and #t.chain>=1 and #t.chain<=6 and type(t.requested)=="string" and t.chain[1]==t.requested and type(t.manifest)=="string" and t.chain[#t.chain]==t.manifest,"Invalid manifest authority")
 local current,seen=nil,{}
 for _,raw in ipairs(t.chain) do
  local u=OTT.url(raw);must(u and u.raw==raw and not seen[raw] and (not current or current.scheme~="https" or u.scheme=="https"),"Invalid manifest chain")
  seen[raw]=true;current=u
 end
 for _,x in ipairs(t.items) do
  local u=OTT.resource(current,current,x.ref)
  must(u and u.raw==x.url and type(x.depth)=="number" and x.depth%1==0 and x.depth>=1 and x.depth<=3,"Invalid resource authority")
 end
 local greatest=0
 for _,x in ipairs(t.items) do
  must((x.kind=="playlist" or x.kind=="segment") and type(x.expires)=="number" and x.expires%1==0 and x.expires>=t.issued and x.expires<=t.issued+(x.kind=="playlist" and OTT_PLAYLIST_MAX or OTT_TOKEN_TTL),"Invalid resource lifetime")
  if x.kind=="segment" then must(x.expires==t.issued+OTT_TOKEN_TTL,"Invalid segment lifetime") end
  greatest=math.max(greatest,x.expires)
 end
 must(t.expires==greatest,"Invalid manifest lifetime")
 return t,path
end
local function live_item(t,index,now)
 local item=must(t.items[index],"Invalid resource selector")
 must(now>=t.issued and now<item.expires,"Manifest resource expired")
 return item
end
local function mint_manifest(source,rev,items,requested,current,chain)
 return with_registry(function(p)
  local now=ott_now();local count,total=0,0
  local paths=must(fs.dir(p))
  for n in paths do
   if n:match("^[0-9a-f]+%.json$") and #n==69 then
    local target=p.."/"..n;local st=fs.lstat(target)
    if st and st.type=="reg" and st.uid==0 and st.nlink==1 and st.modedec==600 then
     -- Fast metadata rejection of fresh tokens, then inspect actual per-index
     -- expiry before deleting a whole record. The registry lock bars renewal
     -- racing this cleanup. Never delete malformed/unknown owner files.
     local expired=false
     if st.mtime+OTT_TOKEN_TTL+10<now then
      local ok,t=pcall(token_record,p,n:sub(1,64));expired=ok and t.expires<=now
     end
     if expired then must(fs.unlink(target))
     else total=total+st.size;count=count+1 end
    end
   end
   must(count<256 and total<8388608,"OTT manifest registry at capacity")
  end
  for _,item in ipairs(items) do
   must(item.kind=="playlist" or item.kind=="segment")
   item.expires=now+OTT_TOKEN_TTL
  end
  local id=random();local raw=json.stringify({channel=source.id,rev=rev,issued=now,expires=now+OTT_TOKEN_TTL,items=items,schema=2,root=source.url.raw,requested=requested.raw,manifest=current.raw,chain=chain})
  must(#raw<=300000 and total+#raw<=8388608)
  atomic(p.."/"..id..".json",raw)
  return id
 end)
end
local function read_manifest_token(key,index)
 return with_registry(function(p)
  local t=token_record(p,key);local item=live_item(t,index,ott_now())
  local source,rev=ott_lookup(t.channel);must(rev==t.rev and source.url.raw==t.root,"OTT approval changed")
  local u=OTT.url(item.url);must(u and u.raw==item.url and (item.kind=="playlist" or item.kind=="segment"),"Invalid manifest resource")
  return source,rev,item,u
 end)
end
local function renew_playlist_token(key,index,source,rev,url,depth)
 with_registry(function(p)
  local t,path=token_record(p,key)
  local now=ott_now();local item=live_item(t,index,now)
  must(t.channel==source.id and t.rev==rev and t.root==source.url.raw and item.kind=="playlist" and item.url==url and item.depth==depth,"Playlist token scope changed")
  local active,current=ott_lookup(source.id)
  must(current==rev and active.url.raw==source.url.raw,"OTT approval changed")
  -- Only the exact successfully refreshed playlist index is renewed. Segment
  -- and sibling variant expirations remain unchanged; no URL or owner grows.
  local expiry=math.min(t.issued+OTT_PLAYLIST_MAX,now+OTT_TOKEN_TTL)
  if expiry>item.expires then
   item.expires=expiry;t.expires=0
   for _,x in ipairs(t.items) do t.expires=math.max(t.expires,x.expires) end
   atomic(path,json.stringify(t))
  end
 end)
end
local function ott_manifest(source,rev,requested,depth,parent_key,parent_index)
 must(source.url.kind=="hls" and depth<=2)
 local f,length,current,chain=upstream_chain(source,rev,requested,"manifest")
 local raw=f:read(OTT_MAX_MANIFEST+1);f:close()
 must(raw and #raw<=OTT_MAX_MANIFEST and (not length or #raw==length),"Incomplete OTT manifest")
 local lines,items=OTT.manifest(raw,current,current,depth)
 ott_still(source.id,rev,source.url.raw)
 local key=mint_manifest(source,rev,items,requested,current,chain)
 -- Extend only after the exact approved origin successfully returned and
 -- parsed a new manifest. The locked second lookup cannot resurrect expiry.
 if parent_key then renew_playlist_token(parent_key,parent_index,source,rev,requested.raw,depth) end
 for i,l in ipairs(lines) do if type(l)=="number" then lines[i]="/cgi-bin/tv-api/ott-resource?key="..key.."&n="..l end end
 headers("200 OK","application/vnd.apple.mpegurl; charset=utf-8")
 io.write(table.concat(lines,"\n"),"\n")
end
local function ott_bytes(source,rev,u,kind)
 local f,length=upstream_chain(source,rev,u,kind)
 local data=f:read(188*16);local off=nil
 if data then for i=1,188 do if data:byte(i)==71 and data:byte(i+188)==71 and data:byte(i+376)==71 then off=i;break end end end
 if not off then f:close();error("Source is not supported MPEG-TS",0) end
 local ok=pcall(ott_still,source.id,rev,source.url.raw);if not ok then f:close();error("OTT approval changed",0) end
 io.stdout:setvbuf("no");headers("200 OK","video/mp2t","Accept-Ranges: none\r\n")
 local total=#data;local recheck=os.time()+RECHECK_SECONDS
 if not io.write(data:sub(off)) then f:close();return end
 while true do
  if os.time()>=recheck then
   if not pcall(ott_still,source.id,rev,source.url.raw) then break end
   recheck=os.time()+RECHECK_SECONDS
  end
  local chunk=f:read(188*64);if not chunk or #chunk==0 then break end
  total=total+#chunk
  if kind=="segment" and total>OTT_MAX_SEGMENT then break end
  if not io.write(chunk) then break end
 end
 f:close()
end

local function stream(c,id)
 local _,map=rows();local ch=map and map[id]
 must(ch and P.channel(ch:gsub("^([^/]+)/","%1://"))==ch)
 local addr,port=relay_endpoint(c)
 -- Every byte of the command is either literal or canonical numeric/local
 -- address + checked multicast whitelist. Never forward client headers/URL.
 local cmd="curl -q --globoff --fail --silent --no-buffer --noproxy '*' --proto '=http' --connect-timeout 3 --speed-limit 1024 --speed-time 10 --max-time 7200 --max-redirs 0 'http://"..addr..":"..port.."/"..ch.."' 2>/dev/null"
 local f=must(io.popen(cmd,"r"));local data=f:read(188*16)
 local offset=nil
 if data then
  for i=1,188 do if data:byte(i)==71 and data:byte(i+188)==71 and data:byte(i+376)==71 then offset=i;break end end
 end
 if not offset then f:close();error("No MPEG-TS packets received from local relay",0) end
 io.stdout:setvbuf("no")
 headers("200 OK","video/mp2t","Accept-Ranges: none\r\n")
 if not io.write(data:sub(offset)) then f:close();return end
 -- Revocation/changed managed IPTV state also terminates existing viewers,
 -- rather than merely rejecting their next channel switch.
 local recheck=os.time()+RECHECK_SECONDS
 while true do
  if os.time()>=recheck then
   local valid=pcall(function()
    local current=request_guard()
    local _,allowed=rows()
    must(allowed and allowed[id]==ch)
    local a,p=relay_endpoint(current)
    must(a==addr and p==port)
   end)
   if not valid then break end
   recheck=os.time()+RECHECK_SECONDS
  end
  local chunk=f:read(188*64)
  if not chunk or #chunk==0 or not io.write(chunk) then break end
 end
 f:close()
end
local diagnostic=false
local function cgi()
 local c=request_guard()
 local path=os.getenv("PATH_INFO") or ""
 local method=os.getenv("REQUEST_METHOD") or ""
 local query=os.getenv("QUERY_STRING") or ""
 if path=="/channels" and method=="GET" and query=="" then
  local channels=rows();local approved=ott_load();local ready=pcall(relay_endpoint,c)
  for _,row in ipairs(approved) do channels[#channels+1]=row end
  reply("200 OK",{ok=true,channels=channels,relayReady=ready,ottCount=#approved})
 elseif path=="/stream" and method=="GET" then
  local id=query:match("^id=([a-z0-9%-]+)$")
  must(id and #id<=40)
  stream(c,id)
 elseif (path=="/ott-stream" or path=="/ott-manifest") and method=="GET" then
  local id=query:match("^id=(ott%-[0-9a-f]+)$");must(id and #id==28)
  local source,rev=ott_lookup(id);diagnostic=true
  if path=="/ott-manifest" then ott_manifest(source,rev,source.url,0)
  else must(source.url.kind=="ts");ott_bytes(source,rev,source.url,"stream") end
 elseif path=="/ott-resource" and method=="GET" then
  local key,n=query:match("^key=([0-9a-f]+)&n=([0-9]+)$");n=tonumber(n)
  must(key and n and n>=1 and n<=120 and n%1==0)
  local source,rev,item,u=read_manifest_token(key,n);diagnostic=true
  if item.kind=="playlist" then ott_manifest(source,rev,u,item.depth,key,n)
  else ott_bytes(source,rev,u,"segment") end
 else reply("404 Not Found",{ok=false,error="unknown route"}) end
end

-- V5 management controls: exact owned DNS record + fixed private TV app.
-- No mutable user-supplied host, certificate path, address, port or UCI namespace.
local DHCP="/etc/config/dhcp"
local CONF="/etc/config/ponwrt_tv"
local CERTCA=DEVICE_CA
local INIT="/etc/init.d/ponwrt-tv"
local function cmd(c,msg)
 must(os.execute(c.." >/dev/null 2>&1")==0,msg or "Operation failed")
end
local function clean_uci(names)
 for _,name in ipairs(names or {"dhcp","ponwrt_tv"}) do must(capture("uci -q changes "..name,65536):match("^%s*$"),"Save or revert pending DHCP/TV settings first") end
end
local function configfile(path)
 local st=regular(path,1048576,nil)
 must(st.modedec==600 or st.modedec==640 or st.modedec==644,"Unsafe configuration mode")
 return read(path,1048576,st.modedec),st.modedec
end
local function exact_replace(path,before,after,mode)
 clean_uci({path==DHCP and "dhcp" or "ponwrt_tv"});local live,m=configfile(path)
 must(live==before and m==mode,"Configuration changed; refresh before proceeding")
 atomic(path,after,mode)
end
local function own_block(ip)
 return "\nconfig domain 'ponwrt_tv_host'\n\toption name 'tv.router.lan'\n\toption ip '"..ip.."'\n\toption ponwrt_tv_owner 'v1'\n"
end
local function own_record(raw)
 local c=require("uci").cursor()
 local s=c:get_all("dhcp","ponwrt_tv_host")
 if not s then return nil end
 must(s[".type"]=="domain" and s.name=="tv.router.lan" and s.ponwrt_tv_owner=="v1" and P.private4(s.ip),"TV DNS section is not ours")
 for k in pairs(s) do must(k:sub(1,1)=="." or k=="name" or k=="ip" or k=="ponwrt_tv_owner","TV DNS section changed outside App") end
 local block=own_block(s.ip)
 local i,j=raw:find(block,1,true)
 must(i and not raw:find(block,j+1,true),"TV DNS section bytes have changed; preserve manual config")
 return {ip=s.ip,i=i,j=j}
end
local function dns_plan(make,addr)
 clean_uci({"dhcp"})
 local before,mode=configfile(DHCP)
 local own=own_record(before)
 local after=before
 if make then
  if own then
   if own.ip~=addr then after=before:sub(1,own.i-1)..own_block(addr)..before:sub(own.j+1) end
  else
   local a=dns_entries(addr,"A");local aaaa=dns_entries(addr,"AAAA")
   if #a==1 and a[1]==addr and #aaaa==0 then
    return {before=before,after=after,mode=mode,external=true}
   end
   must(#a==0 and #aaaa==0 and not before:lower():find("tv.router.lan",1,true),"Existing DNS record conflicts; not overwritten")
   after=before..own_block(addr)
  end
 elseif own then after=before:sub(1,own.i-1)..before:sub(own.j+1) end
 return {before=before,after=after,mode=mode}
end
local function dns_apply(plan,addr,make)
 if plan.before~=plan.after then
  exact_replace(DHCP,plan.before,plan.after,plan.mode)
  cmd("/etc/init.d/dnsmasq reload","Cannot reload local DNS")
 elseif make and not dns_match(addr) then cmd("/etc/init.d/dnsmasq reload","Cannot reload local DNS") end
 if make then
  local matched=false
  for _=1,4 do if dns_match(addr) then matched=true;break end;os.execute("sleep 1") end
  must(matched,"DNS did not resolve exact TV LAN address")
 end
end
local function dns_revert(plan)
 if plan and plan.before~=plan.after then
  exact_replace(DHCP,plan.after,plan.before,plan.mode)
  cmd("/etc/init.d/dnsmasq reload","Cannot restore local DNS")
 end
end
local function change_enabled(value)
 clean_uci({"ponwrt_tv"});local before,mode=configfile(CONF)
 local after,count=before:gsub("(\n%s*option%s+enabled%s+)'[01]'",function(prefix)return prefix.."'"..(value and "1" or "0").."'" end)
 must(count==1,"Unexpected TV configuration; not overwritten")
 if after~=before then exact_replace(CONF,before,after,mode) end
 must(requested_enabled()==value,"TV configuration verification failed")
end
local function service_running()
 local ok,t=pcall(jcap,"ubus call service list '{\"name\":\"ponwrt-tv\"}'")
 if not ok then return false end
 for _,x in pairs(((t["ponwrt-tv"] or {}).instances or {})) do if x.running==true then return true end end
 return false
end
local function healthy(addr)
 if not service_running() or not fs.lstat(RUN.."/listener.json") or not guard_ok() then return false end
 -- Probe only our exact same-device DNS name, signed by this device root.
 if not fs.lstat(CERTCA) then return false end
 local ok,body=pcall(capture,"curl -q --noproxy '*' --proto '=https' --fail --silent --connect-timeout 1 --max-time 2 --cacert "..CERTCA.." --resolve tv.router.lan:8443:"..addr.." https://tv.router.lan:8443/",32768)
 return ok and body:find("PonWrt TV",1,true)~=nil
end
local function stop_tv()
 if not service_running() then return end
 cmd(INIT.." stop","Could not stop own TV service")
 for _=1,10 do if not service_running() then return end;os.execute("sleep 1") end
 error("TV process still running",0)
end
-- Upgrading from viewer-key mode never silently broadens the enabled
-- audience. Retain CA, DNS and exact approved sources; disable once and
-- require the administrator's explicit LAN-only enable. Unrecognized config
-- or key material is not overwritten or deleted.
local function remove_legacy_key()
 if not fs.lstat(DIR) then return end
 local ok=pcall(function()
  dir(DIR,false);local key=DIR.."/viewer.key"
  local raw=read(key,65,600,true)
  if raw and #raw==65 and raw:match("^[0-9a-f]+\n$") then must(fs.unlink(key),"Cannot remove old TV key") end
 end)
 return ok
end
local function backfill_legacy_fingerprints()
 if not fs.lstat(DIR) then return end
 pcall(function()
  local path=ott_path();local raw=read(path,1600000,600,true);if not raw then return end
  local t=must(json.parse(raw));local _,allowed=ott_load(true);local changed=false
  for _,r in ipairs(t.rows) do
   local row=allowed[r.id]
   if row then
    if not valid_fingerprint(r.fingerprint) then r.fingerprint=fingerprint(row.url.raw);changed=true end
    if row.owner~="manual" and not r.ownerToken then r.ownerToken=row.ownerToken;changed=true end
   end
  end
  if changed then atomic(path,json.stringify(t)) end
 end)
end
local function migrate_access()
 local mode=access_mode()
 if mode=="lan" then remove_legacy_key();backfill_legacy_fingerprints();return end
 must(mode==nil,"Unrecognized TV access mode; not changed")
 clean_uci({"ponwrt_tv"})
 local before,perms=configfile(CONF)
 local c=require("uci").cursor();local main=c:get_all("ponwrt_tv","main")
 must(main and main[".type"]=="tv" and (main.enabled=="0" or main.enabled=="1") and main.hostname=="tv.router.lan" and main.access==nil,"Unexpected legacy TV config")
 if service_running() then stop_tv() end
 cmd(INIT.." disable","Cannot disable legacy TV startup")
 local after,count=before:gsub("(\n%s*option%s+enabled%s+)'[01]'",function(prefix)return prefix.."'0'\n\toption access 'lan'" end)
 must(count==1,"Unexpected legacy TV config")
 exact_replace(CONF,before,after,perms)
 must(access_mode()=="lan" and not requested_enabled(),"Legacy TV migration not confirmed")
 remove_legacy_key();backfill_legacy_fingerprints()
end
local function enable_tv()
 migrate_access()
 local addr=lan()
 must(capture("uci -q get ponwrt_tv.main.hostname",80):match("^tv%.router%.lan\n$"),"Unexpected TV name")
 if enabled() and healthy(addr) and dns_match(addr) then return {ok=true} end
 -- Check every shared configuration conflict before DNS or TLS issuance.
 clean_uci()
 local plan=dns_plan(true,addr)
 if service_running() then stop_tv() end
 dir(DIR,true)
 -- Internal fixed TV issuance from same device CA. No management key/config.
 local dns_changed=false
 local ok,err=pcall(function()
  cmd("/usr/libexec/ponwrt-tls-control tv-issue","Device CA/TV leaf issuance failed: check safe LAN and trusted NTP")
  dns_changed=true;dns_apply(plan,addr,true)
  change_enabled(true);cmd(INIT.." enable","TV autostart setup failed")
  cmd(INIT.." start","TV start failed")
  local live=false
  for _=1,10 do if healthy(addr) then live=true;break end;os.execute("sleep 1") end
  must(live,"TV HTTPS listener did not pass verified local CA health check")
 end)
 if not ok then
  pcall(stop_tv);pcall(change_enabled,false);pcall(cmd,INIT.." disable")
  if dns_changed then pcall(dns_revert,plan) end
  error(err,0)
 end
 return {ok=true}
end
local function disable_tv()
 -- UI switch is allowed to stop our service even when LAN/TLS is no longer safe.
 change_enabled(false);stop_tv();cmd(INIT.." disable","TV autostart stop failed")
 local ok,err=pcall(function()local plan=dns_plan(false);dns_apply(plan,nil,false) end)
 if not ok then return {ok=true,warning="TV stopped. DNS record not changed: "..tostring(err):sub(1,100)} end
 return {ok=true}
end
local function dashboard()
 local on=enabled();local ok,addr=pcall(lan)
 local running=on and ok and healthy(addr) or false
 local sa,personal=pcall(library_raw,"personal");local sp,preset=pcall(library_raw,"jsyd")
 local approved,approvedSources=0,{}
 local success,visible,known=pcall(function()if not fs.lstat(DIR) then return {},{} end;return ott_load() end)
 if success then approved=#visible;for _,r in pairs(known) do approvedSources[r.owner]=(approvedSources[r.owner] or 0)+1 end end
 local sc,custom=pcall(library_raw,"custom")
 return {ok=true,enabled=on,running=running,lanSafe=ok,url="https://tv.router.lan:8443/",approvedCount=approved,approvedSources=approvedSources,custom=sc and type(custom)=="string",personal=sa and type(personal)=="string",jsyd=sp and type(preset)=="string",caReady=fs.lstat(CERTCA)~=nil}
end
local function rpc_params(keys,optional)
 local raw=io.read(16385);if optional and (not raw or raw=="") then return {} end
 must(raw and #raw<=16384,"Request size")
 local t=must(json.parse(raw),"Invalid request");must(type(t)=="table","Invalid request")
 local sid=t.ubus_rpc_session;if sid~=nil then must(type(sid)=="string" and #sid==32 and sid:match("^[0-9a-f]+$"),"Invalid request metadata");t.ubus_rpc_session=nil end
 for k in pairs(t) do must(keys[k],"Unexpected request field") end
 return t
end
local function rpc(action)
 if action=="list" then
  print('{"status":{},"enable":{},"disable":{},"ott_preview":{"source":"str"},"ott_commit":{"token":"str"},"ott_clear":{"source":"str"}}');return
 end
 local function call()
  if action=="status" then rpc_params({},true);return dashboard()
  elseif action=="enable" then rpc_params({},true);return enable_tv()
  elseif action=="disable" then rpc_params({},true);return disable_tv()
  elseif action=="ott_preview" or action=="ott_commit" or action=="ott_clear" then
   local t=rpc_params(action=="ott_commit" and {token=true} or {source=true},false)
   if action=="ott_commit" then return ott_admin("ott-commit",t.token) end
   must(t.source=="personal" or t.source=="jsyd" or t.source=="custom" or action=="ott_clear" and t.source=="all","Unknown approved source")
   return ott_admin(action=="ott_preview" and "ott-preview-library" or "ott-clear",t.source)
  end
  error("Unknown TV action",0)
 end
 local ok,result=pcall(call)
 print(json.stringify(ok and result or {ok=false,error=tostring(result):sub(1,160)}))
end

local action=arg[1]
if action=="cgi" then
 local ok,err=pcall(cgi)
 if not ok and not sent then
  -- Fixed reason codes only after a current approved channel/resource lookup.
  -- Never return arbitrary exceptions, source URLs, Location or query tokens.
  local reason=diagnostic and ({
   ["Invalid OTT redirect"]="redirect_scope",
   ["OTT redirect limit"]="redirect_limit",
   ["OTT redirect loop"]="redirect_limit",
   ["OTT upstream timeout"]="upstream_timeout",
   ["OTT upstream unavailable"]="upstream_unavailable",
   ["OTT upstream HTTP error"]="upstream_http",
   ["Invalid upstream headers"]="upstream_format",
   ["Invalid upstream header"]="upstream_format",
   ["Upstream headers too large"]="upstream_format",
   ["Upstream response too large or invalid"]="upstream_format",
   ["Encoded upstream response unsupported"]="upstream_format",
   ["Private, CGNAT or special-use address rejected"]="network_policy",
   ["OTT route is not the public internet WAN"]="network_policy",
   ["OTT needs an IPv4 public DNS answer"]="network_policy",
   ["Unsafe DNS answer"]="network_policy",
   ["Too many DNS answers"]="network_policy",
   ["Public WAN route unavailable"]="network_policy",
   ["Encrypted HLS not supported"]="encrypted",
   ["Unsafe HLS resource URL"]="manifest_scope",
   ["Unsupported HLS directive"]="manifest_feature",
   ["Unsupported HLS resource kind"]="manifest_feature",
   ["Unsupported master"]="manifest_feature",
   ["Not an HLS manifest"]="manifest_format",
   ["Incomplete HLS manifest"]="manifest_format",
   ["HLS manifest too large"]="manifest_format",
   ["Invalid HLS text"]="manifest_format",
   ["HLS line limit"]="manifest_format",
   ["Too many HLS resources"]="manifest_format",
   ["URI not declared by HLS manifest"]="manifest_format",
   ["Unexpected media URI"]="manifest_format",
   ["Incomplete OTT manifest"]="manifest_format",
   ["OTT segment exceeds size limit"]="segment_size",
   ["Source is not supported MPEG-TS"]="codec"
  })[tostring(err)]
  reply("403 Forbidden",{ok=false,error="request rejected or relay unavailable",reason=reason or nil},reason and ("X-PonWrt-TV-Reason: "..reason.."\r\n") or nil)
 end
elseif action=="check-runtime" then
 local ok=pcall(check_runtime);if not ok then os.exit(1) end
elseif action=="rpc" then rpc(arg[2])
elseif action=="ott-preview" or action=="ott-commit" or action=="ott-clear" then
 local ok,r=pcall(ott_admin,action,arg[2]);if not ok then io.stderr:write("PonWrt TV OTT: ",tostring(r):sub(1,160),"\n");os.exit(1) end;print(json.stringify(r))
elseif action=="prepare" or action=="migrate-access" then
 local ok,err=pcall(action=="prepare" and prepare or migrate_access)
 if not ok then io.stderr:write("PonWrt TV: ",tostring(err):sub(1,180),"\n");os.exit(1) end
else os.exit(2) end
