-- Exercise the actual LuCI RPC/CGI entry point with an in-memory network/fs.
-- No network traffic, no writes and no real credential/playlist.
local base=arg[1] or "."
local installed=arg[2]=="installed"
local tree=installed and base or base.."/package/ponwrt-iptv-ui/root"
package.path=tree.."/usr/lib/lua/?.lua;"..package.path
local prettyToken=string.rep("a",64);local private="#EXTM3U\n#EXTINF:-1 group-title=\"Local\",Channel A\nudp://239.4.5.6:1234\n"
local st={state={mode="http",downstream="lan",listen_addr="10.0.0.1",port=4022},services={udpxy=true}}
local lan={up=true,l3_device="br-lan",["ipv4-address"]={{address="10.0.0.1",mask=24}}}
local vars={REQUEST_METHOD="GET",HTTP_HOST="10.0.0.1",SERVER_ADDR="10.0.0.1",REMOTE_ADDR="10.0.0.20",QUERY_STRING="token="..prettyToken}
local path="/etc/ponwrt-iptv-playlist/channels.json";local stored=true
local fs={lstat=function(p)if p==path then if stored then return {type="reg",uid=0,nlink=1,modedec=600,size=6} else return nil,2 end end
 if p=="/etc/ponwrt-iptv-playlist" then return {type="dir",uid=0,modedec=700} end;return nil,2 end,unlink=function(p) assert(p==path);stored=false;return true end}
local value,route="","10.0.0.20 dev br-lan src 10.0.0.1\n"
local json={parse=function(k)if k=="stored" then return {token=prettyToken,raw=private} elseif k=="status"then return st elseif k=="lan" then return lan end end,
 stringify=function(t)value=t;return "json" end}
package.preload["nixio.fs"]=function()return fs end
package.preload["luci.jsonc"]=function()return json end
function os.getenv(k)return vars[k]end
function io.read()return nil end
local oldOpen=io.open;function io.open(p,m)assert(p==path and m=="rb");return {read=function()return 'stored'end,close=function()return true end}end
local function stream(s)return {read=function()return s end,close=function()return true end}end
function io.popen(cmd)
 if cmd:match("^/usr/libexec/rpcd/ponwrt%.iptv call status") then return stream("status") end
 if cmd:match("^ubus call network%.interface%.lan status") then return stream("lan") end
 if cmd:match("^ip %-4 route get ") then return stream(route) end
 error("Unexpected command")
end
local output,oldPrint={},print
function io.write(...)for _,s in ipairs({...})do output[#output+1]=s end end
function print(...)end
local function run(action)
 arg={action};value=nil;output={}
 dofile(tree.."/usr/libexec/ponwrt-iptv-playlist.lua")
 return table.concat(output),value
end
local _,status=run("status");assert(status.ok and status.ready and not status.raw and not status.token and #status.rows==1)
local _,share=run("subscription");assert(share.ok and share.token==prettyToken)
local good=run("cgi");assert(good:find("Content-Type: audio/x-mpegurl",1,true) and good:find("http://10.0.0.1:4022/udp/239.4.5.6:1234",1,true))
assert(not good:find(prettyToken,1,true) and not good:find("video/",1,true))
local function reject(k,v)
 local old=vars[k];vars[k]=v;local res=run("cgi");assert(res:match("^Status: 403 Forbidden") and not res:find("EXTM3U",1,true),k);vars[k]=old
end
reject("QUERY_STRING","token="..prettyToken.."&channel=1");reject("QUERY_STRING","token="..string.rep("b",64))
reject("REQUEST_METHOD","POST");reject("SERVER_ADDR","203.0.113.1");reject("HTTP_HOST","public.example");reject("REMOTE_ADDR","10.0.1.1")
reject("REMOTE_ADDR","203.0.113.2");reject("HTTP_FORWARDED","for=10.0.0.20");reject("HTTP_X_FORWARDED_FOR","10.0.0.20");reject("HTTP_X_REAL_IP","10.0.0.20")
route="10.0.0.20 dev wan src 10.0.0.1\n";assert(run("cgi"):match("^Status: 403"));route="10.0.0.20 dev br-lan src 10.0.0.1\n"
st.pending=true;assert(run("cgi"):match("^Status: 403"));local _,r=run("subscription");assert(r.ok==false);st.pending=nil
for _,mode in ipairs({"off","direct","bridge"})do st.state.mode=mode;local _,s=run("status");assert(s.ok and not s.ready and #s.rows==1);assert(run("cgi"):match("^Status: 403")) end
st.state.mode="http";run("clear");assert(not stored and run("cgi"):match("^Status: 403"))
oldPrint("PASS native playlist status/reveal/text-only CGI, route/ACL-facing boundaries, modes and revocation; no player stream")
