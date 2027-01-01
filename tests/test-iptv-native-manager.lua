-- Run the actual manager adapter functions (same source, native ARM64 Lua
-- bindings), with no top-level RPC dispatch or real network access.
-- Only dynamic command outputs are fixture-backed; all planner-generated
-- nft text, family parsing, reload decisions and validation logic are real.
local repo=assert(arg[1])
package.path=repo.."/package/ponwrt-iptv-ui/root/usr/lib/lua/?.lua;"..package.path
local json=require("luci.jsonc")
local planner=require("luci.ponwrt_iptv_plan")
local codec=require("luci.ponwrt_iptv_state")
local f=assert(io.open(repo.."/package/ponwrt-iptv-ui/root/usr/libexec/ponwrt-iptv-manager.lua","r"))
local script=f:read("*a");f:close();script=script:sub(assert(script:find("\n",1,true))+1)
local body=assert(script:match("^(.-)\nA.now=os.time"),"manager source dispatch boundary")
local output,existing,commands={},{},{}
local env=setmetatable({}, {__index=_G})
env.io=setmetatable({popen=function(cmd)
 local key=assert(cmd:match("^(.-) 2>/dev/null; printf"),cmd)
 assert(output[key]~=nil,"unexpected inspected command: "..key)
 return {read=function()return output[key].."\n__PONWRT_STATUS__0" end,close=function()end}
end},{__index=io})
env.os=setmetatable({execute=function(cmd)
 commands[#commands+1]=cmd
 local family=cmd:match("^nft list table (%w+) ponwrt_iptv ")
 if family then return existing[family] and 0 or 1 end
 return 0
end},{__index=os})
local factory=assert(loadstring(body.."\nreturn A,families,runtime_interfaces,ipv6_routes_safe,bridge_relay_safe","manager adapter"))
setfenv(factory,env)
local A,families,runtime_interfaces,ipv6_routes_safe,bridge_relay_safe=factory()
local function fixture()
 return {
  network={lanbr={[".type"]="device",name="br-lan",type="bridge",ports={"lan1","lan2","lan3"}},lan={[".type"]="interface",device="br-lan",proto="static"},wan={[".type"]="interface",device="pon0.10"}},
  firewall={lan={[".type"]="zone",name="lan",network={"lan"}},wan={[".type"]="zone",name="wan",network={"wan"}}},
  igmpproxy={},udpxy={cfg2={[".type"]="udpxy",disabled="1",respawn="1",verbose="0",status="1",port="4022"}},
  services={igmpproxy={running=false,enabled=false},udpxy={running=false,enabled=false}},
  devices={{name="lan1",lan=true,physical_lan=true,carrier=true,member=true},{name="lan2",lan=true,physical_lan=true,carrier=true,member=true},{name="lan3",lan=true,physical_lan=true,carrier=true,member=true},{name="pon0",physical_pon=true},{name="pon0.10"}},
  interfaces={{name="lan",device="br-lan",up=true,ipv4={"10.0.0.1/24"}},{name="wan",device="pon0.10",up=true,ipv4={"10.8.0.2/24"}}},table_busy=false
 }
end
local function plan(req)
 local p=planner.plan(req,fixture());assert(p.ok,table.concat(p.errors or {},":"));return {present=true,data=p.nft,mode=644}
end
local req={mode="bridge",ports={"lan1","lan2"},uplink="pon0",access="dedicated",service_vlan="41",multicast_vlan="42",igmp_vlan="43",guided=true,management_confirm=true}
local bridge=plan(req)
req.relay={ipaddr="10.99.0.2",prefix="24",listen_addr="10.0.0.1",port="4022",ipv6=true}
local combined=plan(req)
local inetdata=assert(combined.data:match("\n(table inet ponwrt_iptv\n.*)"))
-- Exact real generated inet half, not a mock table string.
local inet={present=true,data=inetdata,mode=644}
local absent={present=false}
assert(not next(families(absent)))
local b=families(bridge);assert(b.bridge and not b.inet)
local c=families(combined);assert(c.bridge and c.inet)
local i=families(inet);assert(i.inet and not i.bridge)
assert(not pcall(families,{present=true,data="table ip ponwrt_iptv\n"}))
assert(not pcall(families,{present=true,data=combined.data.."\ntable inet ponwrt_iptv\n"}))
-- Never remove foreign tables; switching bridge/inet/mixed removes only owned
-- old families, boot recovery recognizes all three without executing commands.
for _,old in ipairs({absent,bridge,inet,combined}) do for _,new in ipairs({absent,bridge,inet,combined}) do assert(pcall(A.reload,old,new,true,{})) end end
existing={bridge=true,inet=true}
assert(A.tables_match(combined));assert(not A.tables_match(bridge));assert(not A.tables_match(inet));assert(not A.tables_match(absent))
commands={}
A.reload(combined,bridge,false,{"network","firewall","nft"})
local log=table.concat(commands,"\n")
assert(log:find("nft delete table inet ponwrt_iptv",1,true) and not log:find("nft delete table bridge ponwrt_iptv",1,true))
commands={}
A.reload(combined,inet,false,{"network","firewall","nft"})
log=table.concat(commands,"\n")
assert(log:find("nft delete table bridge ponwrt_iptv",1,true) and not log:find("nft delete table inet ponwrt_iptv",1,true))
-- Actual parser consumes the full ip output; tentative and dadfailed addresses
-- are never announced ready, unconnected IPv6 default routes cannot slip by.
output["ubus -t 3 call network.interface dump"]=json.stringify({interface={
 {interface="lan",up=true,l3_device="br-lan",["ipv4-address"]={{address="10.0.0.1",mask=24}}},
 {interface="ponwrt_iptv",up=true,l3_device="br-iptv",["ipv4-address"]={{address="10.99.0.2",mask=24}}}
}})
output["ip -6 -o addr show dev 'br-lan' scope link"]="5: br-lan inet6 fe80::1234/64 scope link \n"
output["ip -6 -o addr show dev 'br-iptv' scope link"]="8: br-iptv inet6 fe80::a/64 scope link tentative \n8: br-iptv inet6 fe80::b/64 scope link dadfailed \n8: br-iptv inet6 fe80::c/64 scope link \n"
local r=runtime_interfaces()
assert(#r==2 and #r[1].ipv6==1 and r[1].ipv6[1].address=="fe80::1234")
assert(#r[2].ipv6==1 and r[2].ipv6[1].address=="fe80::c")
output["ip -6 route show table all"]="default via fe80::1 dev wan proto ra\nfe80::/64 dev br-iptv proto kernel\n"
assert(pcall(ipv6_routes_safe,"br-iptv"))
output["ip -6 route show table all"]=output["ip -6 route show table all"].."default via fe80::1 dev br-iptv proto ra\n"
assert(not pcall(ipv6_routes_safe,"br-iptv"))
output["ip -6 route show table all"]="default via fe80::1 dev wan proto ra\nfe80::/64 dev br-iptv proto kernel\n"
output["ip -4 route show table main"]="default via 10.8.0.1 dev wan proto static\n10.0.0.0/24 dev br-lan proto kernel\n"
output["ip -4 route show table 987"]="10.99.0.0/24 dev br-iptv proto kernel scope link src 10.99.0.2\n"
assert(bridge_relay_safe(req.relay))
output["ip -4 route show table main"]=output["ip -4 route show table main"].."10.99.0.0/24 dev br-iptv proto kernel\n"
assert(not pcall(bridge_relay_safe,req.relay))
output["ip -4 route show table main"]="10.0.0.0/24 dev br-lan proto kernel\n"
output["ip -4 route show table 987"]="default via 10.99.0.1 dev br-iptv\n"
assert(not pcall(bridge_relay_safe,req.relay))
-- Public status with repeated table identity remains fully encoded.
local shared={running=false,enabled=false}
local response={state={mode="off"},services={rtp2httpd=shared,udpxy=shared}}
local public=json.parse(codec.encode(response,json))
assert(public.services.rtp2httpd.running==false and public.services.udpxy.running==false)
print("PASS actual ARM64 manager generated bridge/inet/combined family parsing, ownership transitions, IPv6 and relay route safety, public response aliases")
