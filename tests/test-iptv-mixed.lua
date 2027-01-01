-- Native IPTV channel RPC/CGI and preset timer tests, using memory-only IO.
-- No live URLs, network requests, credentials or device/config writes.
local root=arg[1] or "."
local installed=arg[2]=="installed"
local tree=installed and root or root.."/package/ponwrt-iptv-ui/root"
package.path=tree.."/usr/lib/lua/?.lua;"..package.path
local C=require("luci.ponwrt_iptv_catalogue")
local dir="/etc/ponwrt-iptv-playlist"
local personal=dir.."/channels.json"
local preset=dir.."/preset-jsyd.json"
local custom=dir.."/subscription-custom.json"
local custom_url="https://feeds.example.net/private/list.m3u?secret=QA_TEXT_ONLY"
local wan={up=true,l3_device="pppoe-wan"}
local custom_dns="93.184.216.34\n"
local custom_route="93.184.216.34 dev pppoe-wan src 93.184.216.40\n"
local proxy="/etc/ponwrt-update.proxy"
local source="https://raw.githubusercontent.com/cicivi/jsyd-iptv/main/m3u/iptv.m3u8"
local token=string.rep("a",64)
local url="https://media.example.test/live?token=private-fixture%20x"
local mc="#EXTM3U\n#EXTINF:-1,MC\nudp://239.4.5.6:1234\n"
local ott="#EXTM3U\n#EXTINF:-1,OTT\n"..url.."\n"
local mixed=mc.."#EXTINF:-1,OTT\n"..url.."\n"
local st={state={mode="off",downstream="lan",listen_addr="10.0.0.1",port=4022},services={udpxy=true}}
local lan={up=true,l3_device="br-lan",["ipv4-address"]={{address="10.0.0.1",mask=24}}}
local vars={REQUEST_METHOD="GET",HTTP_HOST="10.0.0.1",SERVER_ADDR="10.0.0.1",REMOTE_ADDR="10.0.0.20",QUERY_STRING="token="..token}
local fs,files,objects,cmds={},{},{},{}
local serial,rand,now,request,output,response=0,0,1800000000,nil,{},nil
local fetch_result,fetch_body,route="200OK",ott,"10.0.0.20 dev br-lan src 10.0.0.1\n"
local function clone(t)
 if type(t)~="table" then return t end
 local u={};for k,v in pairs(t) do u[k]=clone(v) end;return u
end
local function encode(t)
 serial=serial+1;local key="data"..serial;objects[key]=clone(t);return key
end
local function store(p,v)files[p]={data=type(v)=="table" and encode(v) or v,mode=600}end
local function load(p)return files[p] and clone(objects[files[p].data])end
store(personal,{raw=ott,token=token})
function fs.lstat(p)
 if p==dir then return {type="dir",uid=0,modedec=700} end
 local f=files[p];if not f then return nil,2 end
 return {type="reg",uid=0,nlink=1,modedec=f.mode,size=#f.data}
end
function fs.unlink(p)files[p]=nil;return true end
function fs.chmod(p,mode)assert(files[p]);files[p].mode=tonumber(mode);return true end
function fs.rename(a,b)assert(files[a]);files[b]=files[a];files[a]=nil;return true end
package.preload["nixio.fs"]=function()return fs end
package.preload["luci.jsonc"]=function()
 return {parse=function(s)
  if s=="status" then return st elseif s=="lan" then return lan elseif s=="wan" then return wan elseif s=="request" then return clone(request) end
  return clone(objects[s])
 end,stringify=function(t)response=clone(t);return encode(t) end}
end
function os.getenv(k)return vars[k]end
function os.time()return now end
function os.execute(cmd)
 assert(cmd:match("^/etc/init.d/ponwrt%-iptv%-preset ") and not cmd:find(url,1,true))
 cmds[#cmds+1]=cmd;return 0
end
function io.read()return request and "request" or nil end
local function stream(s)return {read=function()return s end,close=function()return true end}end
function io.open(p,mode)
 if p=="/dev/urandom" then rand=rand+1;return stream(string.rep(string.char(rand%250+1),32)) end
 if mode=="rb" then assert(files[p],p);return stream(files[p].data) end
 assert(mode=="wb" and p:find(dir.."/",1,true) and p:match("%.[a-f0-9]+$"),p)
 return {write=function(_,s)store(p,s);return true end,close=function()return true end}
end
function io.popen(cmd)
 if cmd:find("__PONWRT_IPTV_RC__",1,true) then
  local ending="\n__PONWRT_IPTV_RC__0"
  if cmd:match("^dig ") then return stream(custom_dns..ending) end
  if cmd:match("^ubus call network%.interface%.wan status") then return stream("wan"..ending) end
  if cmd:match("^ip %-4 route get ") then return stream(custom_route..ending) end
  error("Unexpected custom network inspection")
 end
 if cmd:match("^/usr/libexec/rpcd/ponwrt%.iptv call status")then return stream("status")end
 if cmd:match("^ubus call network%.interface%.lan status")then return stream("lan")end
 if cmd:match("^ip %-4 route get ")then return stream(route)end
 assert(cmd:match("^/usr/bin/curl %-q "),cmd)
 assert(cmd:find("--proto '=https'",1,true) and cmd:find("--max-filesize 262144",1,true))
 assert(not cmd:find("--insecure",1,true) and not cmd:find(" -L ",1,true) and not cmd:find("--location",1,true) and not cmd:find(url,1,true))
 local tmp=assert(cmd:match("-o '([^']+)'"))
 local config=cmd:match("--config '([^']+)'")
 if config then assert(files[config] and files[config].mode==600 and files[config].data:match('^proxy = "') and not cmd:find("fixture-secret",1,true));assert(cmd:find("--noproxy ''",1,true)) end
 if tmp:find(dir.."/custom-download.",1,true) then
  if custom_url:find("raw.githubusercontent.com",1,true) and config then assert(cmd:find(custom_url,1,true) and not cmd:find("--interface",1,true)) else
  assert(cmd:find(custom_url,1,true) and cmd:find("--interface 'if!pppoe-wan'",1,true) and cmd:find("--resolve 'feeds.example.net:443:93.184.216.34'",1,true) and cmd:find("--noproxy '*'",1,true) and not cmd:find("--proxy ",1,true) and cmd:find("--max-time 15",1,true)) end
 else
  local found=cmd:find(source,1,true)
  for _,src in ipairs(C.entries) do if cmd:find(src.url,1,true) then found=true end end
  assert(found and tmp:find(dir.."/preset-download.",1,true) and cmd:find("--max-time 12",1,true))
 end
 store(tmp,fetch_body);cmds[#cmds+1]=cmd;return stream(fetch_result)
end
local oldprint=print
function print(s)output[#output+1]=s end
function io.write(...)for _,s in ipairs({...})do output[#output+1]=s end end
local function run(method,p)
 arg={method};request=p;response=nil;output={}
 dofile(tree.."/usr/libexec/ponwrt-iptv-playlist.lua")
 return response,table.concat(output)
end
local function check(t)assert(t and t.ok);return t end
local function cgi()local _,body=run("cgi");return body end
local function contains(a,b)return a:find(b,1,true)~=nil end
local function blocked()assert(cgi():match("^Status: 403 Forbidden")) end
local function curl_count()
 local n=0;for _,c in ipairs(cmds)do if c:match("^/usr/bin/curl ")then n=n+1 end end;return n
end
assert(not run("status",{ponwrt_unknown_field=true}).ok)
local s=check(run("status",{ubus_rpc_session=string.rep("a",32)}))
assert(s.ready and s.subscription_mode=="direct" and not s.port and s.counts.https==1)
assert(s.rows[1].kind=="https" and not s.rows[1].url and not s.rows[1].channel and not s.raw and not s.token)
assert(not s.preset.enabled and #cmds==0)
assert(check(run("subscription",{source="personal"})).token==token)
assert(contains(cgi(),url))
for _,v in ipairs({"POST","PUT"})do vars.REQUEST_METHOD=v;blocked()end;vars.REQUEST_METHOD="GET"
vars.HTTP_X_FORWARDED_FOR="10.0.0.20";blocked();vars.HTTP_X_FORWARDED_FOR=nil
route="10.0.0.20 dev wan src 10.0.0.1\n";blocked();route="10.0.0.20 dev br-lan src 10.0.0.1\n"
vars.REMOTE_ADDR="10.1.1.1";blocked();vars.REMOTE_ADDR="10.0.0.20"
lan["ipv4-address"][2]={address="192.168.1.1",mask=24};blocked();lan["ipv4-address"][2]=nil
vars.QUERY_STRING="source=preset&token="..token;blocked();vars.QUERY_STRING="token="..token
store(personal,{raw=mixed,token=token})
s=check(run("status"));assert(not s.ready and s.counts.multicast==1 and s.counts.https==1);blocked()
assert(contains(check(run("export",{source="personal"})).m3u,url))
st.state.mode="http";s=check(run("status"));assert(s.ready and s.subscription_mode=="relay")
local doc=cgi();assert(contains(doc,url) and contains(doc,"http://10.0.0.1:4022/udp/239.4.5.6:1234"))
assert(contains(check(run("export",{source="personal"})).m3u,"udp://@239.4.5.6:1234"))
-- URL input does not change the fixed provider; no fetch on mere status.
assert(curl_count()==0)
assert(not run("preset_add",{url="http://forbidden.example.test"}).ok and curl_count()==0)
check(run("preset_add",{ubus_rpc_session=string.rep("b",32)}))
assert(curl_count()==1 and load(personal).token==token)
local p=load(preset);assert(p.raw==ott and p.auto==false and p.token~=token)
local saved_token,saved_raw=p.token,p.raw
s=check(run("status"));assert(s.preset.enabled and s.preset.ready and s.preset.counts.https==1 and not s.preset.rows[1].url and not s.preset.token)
assert(not run("preset_add").ok)
vars.QUERY_STRING="source=preset&token="..saved_token;assert(contains(cgi(),url))
vars.QUERY_STRING="source=preset&token="..token;blocked()
-- Invalid M3U or a non-200 response does not destroy the working cache.
fetch_body="#EXTM3U\n#EXT-X-STREAM-INF:invalid\n"..url
now=now+10;s=check(run("preset_refresh"));assert(s.preset.error=="invalid" and load(preset).token==saved_token and load(preset).raw==saved_raw)
fetch_result="302OK";fetch_body=ott;now=now+10
s=check(run("preset_refresh"));assert(s.preset.error=="download" and load(preset).raw==saved_raw)
-- Shared proxy configuration is accepted, credentials never enter argv.
store(proxy,"http://192.168.1.2:8080\n");files[proxy].mode=644
fetch_result="200OK";check(run("preset_refresh"))
assert(cmds[#cmds]:find("--config ",1,true) and not cmds[#cmds]:find("192.168.1.2:8080",1,true))
store(proxy,"http://proxyuser:fixture-secret@192.168.1.2:8080\n");files[proxy].mode=600
check(run("preset_refresh"));assert(cmds[#cmds]:find("--config ",1,true) and not cmds[#cmds]:find("fixture-secret",1,true))
for p in pairs(files)do assert(not p:find("/proxy-config.",1,true),"temporary proxy config leaked")end
store(proxy,"http://example.test:8080';bad");check(run("preset_refresh"))
assert(cmds[#cmds]:find("--noproxy '*'",1,true))
-- No scheduled fetch until explicit opt-in and one day elapsed.
local n=curl_count();run("scheduled");assert(curl_count()==n)
check(run("preset_auto",{enabled=true}));assert(load(preset).auto and cmds[#cmds]:find(" enable ",1,true))
run("scheduled");assert(curl_count()==n)
now=now+86400;run("scheduled");assert(curl_count()==n+1)
run("scheduled");assert(curl_count()==n+1)
check(run("preset_auto",{enabled=false}));now=now+86400;run("scheduled");assert(curl_count()==n+1)
check(run("preset_remove"));assert(not files[preset] and load(personal).token==token)
vars.QUERY_STRING="source=preset&token="..saved_token;blocked()
vars.QUERY_STRING="token="..token;assert(contains(cgi(),url))
-- Corrupt preset metadata does not hide or overwrite existing personal rows.
store(preset,{id="bad",token=saved_token,auto=false})
s=check(run("status"));assert(s.preset.error=="storage" and #s.rows==2)
check(run("preset_remove"));assert(not files[preset])
-- One independent explicit administrator-defined HTTPS text source;
-- actual route/pin flags, no redirect or private DNS, never media.
local n=curl_count()
assert(not run("custom_set",{name="qa",url="http://feeds.example.net/list.m3u"}).ok and curl_count()==n)
assert(not run("custom_set",{name="qa",url="https://127.0.0.1/list.m3u"}).ok and curl_count()==n)
assert(not run("custom_set",{name="qa",url=custom_url,ubus_rpc_session="bogus"}).ok and curl_count()==n)
custom_dns="93.184.216.34\n169.254.169.254\n";assert(not run("custom_set",{name="qa",url=custom_url}).ok and curl_count()==n)
custom_dns="93.184.216.34\n";custom_route="93.184.216.34 dev br-lan src 10.0.0.1\n";assert(not run("custom_set",{name="qa",url=custom_url}).ok and curl_count()==n)
custom_route="93.184.216.34 dev pppoe-wan src 93.184.216.40\n"
fetch_result="200OK";fetch_body=ott
local c=check(run("custom_set",{name="QA 自定义",url=custom_url,ubus_rpc_session=string.rep("b",32)}));assert(c.custom.enabled and c.custom.ready and c.custom.origin=="https://feeds.example.net" and not c.custom.url and not c.custom.token and not c.custom.rows[1].url)
assert(curl_count()==n+1 and load(custom).raw==ott)
local ct=load(custom).token;assert(check(run("subscription",{source="custom"})).token==ct)
vars.HTTP_HOST="router.lan";vars.QUERY_STRING="source=custom&token="..ct;assert(contains(cgi(),url))
vars.HTTP_HOST="10.0.0.1";vars.QUERY_STRING="source=custom&token="..token;blocked()
fetch_result="302OK";check(run("custom_refresh"));assert(load(custom).raw==ott and load(custom).token==ct and load(custom).error=="download")
assert(not run("custom_set",{name="changed",url=custom_url}).ok and load(custom).raw==ott and load(custom).token==ct)
fetch_result="200OK";fetch_body="#EXTM3U\n#EXT-X-STREAM-INF:invalid\n"..url;check(run("custom_refresh"));assert(load(custom).raw==ott and load(custom).error=="invalid")
fetch_body=ott;check(run("custom_refresh"));assert(load(custom).raw==ott and load(custom).error==nil)
local p0=curl_count();check(run("custom_auto",{enabled=true}));now=now+86400;run("scheduled");assert(curl_count()==p0+1)
check(run("custom_remove"));assert(not files[custom] and load(personal).token==token)
vars.QUERY_STRING="source=custom&token="..ct;blocked()
-- Manual exact GitHub Raw source can use the trusted shared proxy;
-- ordinary custom origins remain pinned/direct even with a configured proxy.
store(proxy,"http://user:fixture-secret@10.0.0.8:8080\n");files[proxy].mode=600
check(run("custom_set",{name="custom",url=custom_url}));assert(not cmds[#cmds]:find("--config ",1,true))
check(run("custom_remove"))
custom_url="https://raw.githubusercontent.com/test/repo/main/list.m3u"
check(run("custom_set",{name="GitHub",url=custom_url}));assert(cmds[#cmds]:find("--config ",1,true) and not cmds[#cmds]:find("fixture-secret",1,true))
check(run("custom_remove"));files[proxy]=nil
custom_url="https://feeds.example.net/private/list.m3u?secret=QA_TEXT_ONLY"
oldprint("PASS native mixed M3U RPC/CGI; OTT-only VLAN-off; redaction, fixed HTTPS text preset, independent tokens, failure retention, daily opt-in, proxy constraints and revocation; custom HTTPS source/pinned WAN/DNS, private reject, atomic retention/auto/source isolation")

-- Region catalogue selection and source isolation. No media/network I/O.
local function item(st,id)
 for _,v in ipairs(st.catalogue) do if v.id==id then return v end end
end
local s=check(run("status"))
assert(#s.catalogue==64 and item(s,"jsyd") and not item(s,"jsyd").enabled)
local n=curl_count()
assert(not run("catalogue_add",{id="jsyd"}).ok and not run("catalogue_add",{id="../../etc/passwd"}).ok and not run("catalogue_add",{id="catalog-bj-cu",url=custom_url}).ok)
assert(not run("subscription",{source={id="x"}}).ok and curl_count()==n)
local ids={}
for _,src in ipairs(C.entries) do
 assert(src.url:match("^https://raw%.githubusercontent%.com/") and src.reference:match("^https://github%.com/") and #src.source_commit==40 and src.license and not ids[src.id]);ids[src.id]=true
 if src.id~="jsyd" then
  assert(not C.public(src).verified and not C.public(src).line_test_pending and not C.public(src).source_updated)
  local raw=src.format=="genre_txt" and "LAN,#genre#\r\nMC,udp://239.4.5.6:1234\r\n" or src.format=="dual_m3u_header" and "#EXTM3U name=\"fixture\"\n#EXTM3U x-tvg-url=\"https://example.test/epg.xml\"\n#EXTINF:-1,MC\nudp://239.4.5.6:1234\n" or src.relay_prefix and "#EXTM3U\n#EXTINF:-1,MC\n"..src.relay_prefix.."udp/239.4.5.6:1234\n" or mc
  local canonical,rows=C.normalize(src,raw);assert(#rows==1 and rows[1].kind=="multicast" and canonical:find("udp://@239.4.5.6:1234",1,true))
  assert(not pcall(C.normalize,src,ott))
  assert(not pcall(C.normalize,src,"#EXTM3U\n#EXTINF:-1,MC\nhttp://192.168.222.1:4022/udp/239.4.5.6:1234\n"))
 end
end
local dualSrc=C.get("catalog-xy-gz-cu")
local dual='#EXTM3U name="fixture"\n#EXTM3U x-tvg-url="https://example.test/epg.xml"\n'
local dualRaw=dual..mc:sub(9)
assert(#select(2,C.normalize(dualSrc,dualRaw))==1)
assert(not pcall(C.normalize,dualSrc,dual..ott:sub(9)))
assert(not pcall(C.normalize,dualSrc,dual.."#EXTVLCOPT:http-referrer=bad\n"..mc:sub(9)))
assert(not pcall(C.normalize,dualSrc,dual.."#EXTM3U\n"..mc:sub(9)))
assert(not pcall(C.normalize,{id=dualSrc.id,repo=dualSrc.repo,format=dualSrc.format},dualRaw))
assert(not pcall(C.normalize,C.get("catalog-bj-ct"),dualRaw))
local txtSrc=C.get("catalog-sc-cd-ct")
local txt="本地,#genre#\r\nMC,rtp://239.4.5.7:1234\r\n其他,#genre#\nMC2,udp://@239.4.5.8:1234\n"
local canon,txtRows=C.normalize(txtSrc,"\239\187\191"..txt)
assert(#txtRows==2 and txtRows[1].group=="本地" and txtRows[2].group=="其他" and #C.stored(txtSrc,canon)==2)
for _,bad in ipairs({"MC,rtp://239.4.5.6:1234", "LAN,#genre#\nMC,https://example.test/live", "LAN,#genre#\nMC,rtp://192.168.1.1:1234", "LAN,#genre#\nMC,rtp://239.4.5.6:1234?token=xx", "invalid<group,#genre#\nMC,udp://239.4.5.6:1234", "LAN,#genre#\nMC,udp://239.4.5.6:1234\n#EXTVLCOPT:foo", "LAN,#genre#", "LAN,#genre#\n"..string.rep("MC,udp://239.4.5.6:1234\n",501)}) do assert(not pcall(C.normalize,txtSrc,bad)) end
assert(not pcall(C.normalize,C.get("catalog-bj-ct"),txt))
assert(not pcall(C.normalize,{id="custom",format="genre_txt"},txt))
fetch_result="200OK";fetch_body=ott;check(run("custom_set",{name="QA preserve",url=custom_url}));local old_custom=load(custom)
fetch_body=mc;local a="catalog-bj-cu";local b="catalog-cq-cu-relay"
local a_file=dir.."/"..C.file(a);local b_file=dir.."/"..C.file(b)
s=check(run("catalogue_add",{id=a}));assert(item(s,a).enabled and item(s,a).counts.multicast==1 and not item(s,a).token and not item(s,a).relay_prefix and not item(s,a).auto)
assert(load(personal).token==token and load(custom).token==old_custom.token)
local at=load(a_file).token
assert(not run("catalogue_add",{id=a}).ok)
fetch_body="#EXTM3U\n#EXTINF:-1,Fixture\n"..C.get(b).relay_prefix.."rtp/239.4.5.7:1234\n"
s=check(run("catalogue_add",{id=b}));assert(item(s,b).counts.multicast==1 and item(s,b).rows[1].channel=="rtp/239.4.5.7:1234" and not load(b_file).raw:find(C.get(b).relay_prefix,1,true))
local bt=load(b_file).token
assert(at~=bt and check(run("subscription",{source=b})).token==bt)
assert(contains(check(run("export",{source=b})).m3u,"rtp://@239.4.5.7:1234"))
assert(contains(check(run("export",{source="all"})).m3u,url))
vars.QUERY_STRING="source="..b.."&token="..bt;assert(contains(cgi(),"http://10.0.0.1:4022/rtp/239.4.5.7:1234"))
vars.QUERY_STRING="source="..a.."&token="..bt;blocked()
vars.QUERY_STRING="source=catalog-unknown&token="..bt;blocked()
st.state.mode="off";vars.QUERY_STRING="source="..b.."&token="..bt;blocked();st.state.mode="http"
fetch_body=ott;s=check(run("catalogue_refresh",{id=b}));assert(item(s,b).error=="invalid" and load(b_file).token==bt and load(b_file).raw:find("rtp://@239.4.5.7:1234",1,true))
fetch_body=mc;local n=curl_count();run("scheduled");assert(curl_count()==n)
check(run("catalogue_auto",{id=a,enabled=true}));now=now+86400;run("scheduled");assert(curl_count()==n+1 and load(a_file).token==at)
run("scheduled");assert(curl_count()==n+1)
check(run("catalogue_remove",{id=a}));assert(not files[a_file] and load(b_file).token==bt and load(custom).token==old_custom.token)
vars.QUERY_STRING="source="..a.."&token="..at;blocked()
check(run("catalogue_remove",{id=b}));assert(not files[b_file] and load(custom).token==old_custom.token and load(personal).token==token)
local c="catalog-sc-cd-ct";local d="catalog-bj-ct"
local c_file=dir.."/"..C.file(c);local d_file=dir.."/"..C.file(d)
fetch_body=txt;s=check(run("catalogue_add",{id=c}))
assert(item(s,c).counts.multicast==2 and not item(s,c).line_test_pending and not item(s,c).source_updated and not item(s,c).format and not item(s,c).auto)
local ct=load(c_file).token
fetch_body=mc;s=check(run("catalogue_add",{id=d}))
assert(item(s,d).counts.multicast==1 and not item(s,d).line_test_pending and not item(s,d).auto and load(d_file).token~=ct)
fetch_body="LAN,#genre#\nMC,https://example.test/live";s=check(run("catalogue_refresh",{id=c}));assert(item(s,c).error=="invalid" and load(c_file).token==ct and load(c_file).raw:match("^#EXTM3U"))
assert(load(custom).token==old_custom.token and load(personal).token==token)
check(run("catalogue_remove",{id=c}));check(run("catalogue_remove",{id=d}))
oldprint("PASS 64-entry curated catalogue; 63 independent local multicast sources, fixed TXT adapter, relay normalization, fixed origin, safe ID, no fetch on view, no HTTP injection, cache/token isolation, refresh retention, timer opt-in, CGI relay/revocation")
