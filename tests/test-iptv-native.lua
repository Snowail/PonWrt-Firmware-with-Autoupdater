local M=dofile("package/ponwrt-iptv-ui/root/usr/lib/lua/luci/ponwrt_iptv_plan.lua")
local function fixture()
 return {network={br={[".type"]="device",name="br-lan",type="bridge",ports={"lan1","lan2"}},lan={[".type"]="interface",proto="static",device="br-lan"},wan={[".type"]="interface",proto="pppoe",device="pon0.11"}},
 firewall={lan={[".type"]="zone",name="lan",network={"lan"}},wan={[".type"]="zone",name="wan",network={"wan"}}},
 igmpproxy={},udpxy={},services={igmpproxy={running=false,enabled=false},udpxy={running=false,enabled=false}},
 devices={{name="pon0",physical_pon=true},{name="pon0.11"}},interfaces={{name="lan",device="br-lan",up=true,ipv4={{address="10.0.0.1",mask=24}}}},
 table_busy=false,table988_busy=false,native_rule_busy=false,dae_active=false,flow_offload=false}
end
local function req()
 return {mode="native",guided=true,downstream="lan",native={pon="pon0",vid="43",proto="dhcp",dhcp_options={{code=12,format="text",value="fixture"},{code=60,format="hex",value="004100FF"},{code=61,format="hex",value="01020000004310"}},destinations={"198.18.0.0/16","203.0.113.8/32"},multicast={vid="40",proto="dhcp",sources={"172.16.0.0/16"}}}}
end
local function has(p,k,v)
 for _,o in ipairs(p.ops) do if o.key==k and o.value==v then return true end end
end
local function plan(r,s)local p=M.plan(r,s);assert(p.ok,table.concat(p.errors or {},":"));return p end
local function reject(r,s)local p=M.plan(r,s);assert(not p.ok and #p.ops==0) end
local p=plan(req(),fixture())
assert(has(p,"network.pwiptvb.device","pon0.43"))
assert(has(p,"network.pwiptvb.hostname","*"))
assert(has(p,"network.pwiptvb.sendopts","0x0c:66697874757265"))
assert(has(p,"network.pwiptvb.sendopts","0x3c:004100ff"))
assert(has(p,"network.pwiptvb.clientid","01020000004310"))
assert(has(p,"network.pwiptvb.sendclientid","auto"))
assert(has(p,"network.pwiptvb.ip4table","987") and has(p,"network.pwiptvb.peerdns","0"))
assert(has(p,"network.pwiptvm.ip4table","988") and has(p,"network.pwiptvm.defaultroute","0"))
assert(has(p,"network.ponwrt_iptv_rule1.priority","900") and has(p,"network.ponwrt_iptv_reject1.action","unreachable"))
assert(has(p,"firewall.ponwrt_iptv_biz_zone.masq_dest","198.18.0.0/16") and p.service=="igmpproxy")
assert(p.nft:find('ip daddr { 198.18.0.0/16, 203.0.113.8/32 } counter drop',1,true))
assert(p.nft:find('oifname "pon0.43" counter drop',1,true))
assert(not table.concat(p.changes," "):find("004100",1,true))
local f=assert(io.open("/tmp/graphite-native-iptv-test.nft","w"));f:write(p.nft);f:close()
plan(p.state,fixture())
local r=req();r.native.dhcp_options[4]={code=60,format="text",value="duplicate"};reject(r,fixture())
r=req();r.native.dhcp_options[1].value="\n";reject(r,fixture())
r=req();r.native.dhcp_options[2].value="abc";reject(r,fixture())
r=req();r.native.vid="11";reject(r,fixture())
r=req();r.native.multicast.vid="43";reject(r,fixture())
r=req();r.native.destinations={"0.0.0.0/0"};reject(r,fixture())
r=req();r.native.destinations={"10.0.0.0/24"};reject(r,fixture())
r=req();r.native.destinations={"198.18.0.0/16","198.18.1.0/24"};reject(r,fixture())
r=req();r.native.mac="01:00:00:00:00:00";reject(r,fixture())
r=req();r.native.proto="pppoe";r.native.dhcp_options=nil;r.native.username="fixture-user";r.native.password="fixture-secret";p=plan(r,fixture())
assert(has(p,"network.pwiptvb.username","fixture-user"))
assert(p.nft:find('oifname "pppoe-pwiptvb"',1,true))
assert(not table.concat(p.changes," "):find("fixture-secret",1,true))
r=req();r.native.proto="static";r.native.dhcp_options=nil;r.native.ipaddr="192.0.2.2";r.native.prefix="24";r.native.gateway="192.0.2.1";p=plan(r,fixture())
assert(has(p,"network.pwiptvb.gateway","192.0.2.1"));r.native.gateway="192.0.3.1";reject(r,fixture())
for _,k in ipairs{"table_busy","table988_busy","native_rule_busy","dae_active","flow_offload"} do local s=fixture();s[k]=true;reject(req(),s) end
print("PASS native IPTV authentication, VLANs, destination rules, scoped NAT, guards and conflicts")
