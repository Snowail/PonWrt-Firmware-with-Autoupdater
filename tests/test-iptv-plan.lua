-- Run with Lua 5.1: lua tests/test-iptv-plan.lua [path-to-module]
local M=dofile((arg and arg[1]) or "package/ponwrt-iptv-ui/root/usr/lib/lua/luci/ponwrt_iptv_plan.lua")
local function fixture()
 return {
  network={lanbr={[".type"]="device",name="br-lan",type="bridge",ports={"lan1","lan2"}},lan={[".type"]="interface",device="br-lan"},iptvwan={[".type"]="interface",device="pon0.50"},wan={[".type"]="interface",device="pon0.10"}},
  firewall={lan={[".type"]="zone",name="lan",network={"lan"}},iptv={[".type"]="zone",name="iptv",network={"iptvwan"}},wan={[".type"]="zone",name="wan",network={"wan"}}},
  igmpproxy={cfg1={[".type"]="igmpproxy",quickleave="0"}},
  udpxy={cfg2={[".type"]="udpxy",disabled="1",respawn="1",verbose="0",status="1",port="4022"}},
  services={igmpproxy={running=false,enabled=false},udpxy={running=false,enabled=false}},
  devices={{name="lan1",lan=true},{name="lan2",lan=true},{name="pon0",lan=false},{name="pon0.10",lan=false},{name="pon0.50",lan=false}},
  interfaces={{name="lan",device="br-lan",up=true,ipv4={"10.0.0.1/24"}},{name="iptvwan",device="pon0.50",up=true,ipv4={"10.9.0.2/24"}},{name="wan",device="pon0.10",up=true,ipv4={"10.8.0.2/24"}}}
 }
end
local function reqbridge() return {mode="bridge",port="lan1",uplink="pon0",service_vlan="41",multicast_vlan="42",igmp_vlan="43"} end
local function reqdirect() return {mode="direct",upstream="iptvwan",downstream="lan",sources={"10.20.0.0/16","172.16.0.0/16"}} end
local function reqhttp() return {mode="http",upstream="iptvwan",downstream="lan",port="4022",listen_addr="10.0.0.1"} end
local count=0
local function okay(r,s) local p=M.plan(r,s);assert(p.ok,table.concat(p.errors or {},":"));count=count+1;return p end
local function no(r,s) local p=M.plan(r,s);assert(not p.ok,"unexpectedly accepted "..r.mode);assert(#p.ops==0);count=count+1 end
local function find(p,key,val,op)
 for _,x in ipairs(p.ops) do if x.key==key and x.value==val and (not op or x.op==op) then return true end end
end
local s=fixture();local p=okay({mode="off"},s);assert(#p.ops==0 and not p.service and not p.nft)
p=okay(reqbridge(),s);assert(find(p,"network.lanbr.ports","lan1","del_list"));assert(#s.network.lanbr.ports==2)
assert(p.nft:find('meta ibrname "br-iptv"',1,true));assert(p.nft:find("counter drop",1,true));assert(p.nft:find("table bridge ponwrt_iptv",1,true))
for _,v in ipairs(p.ops) do assert(v.key:find("^network%.ponwrt_iptv") or v.key=="network.lanbr.ports" or v.key:find("^firewall%.ponwrt_iptv")) end
for _,v in ipairs({"0","4095","01","1;evil","-1","1.0",""}) do local r=reqbridge();r.service_vlan=v;no(r,fixture()) end
local r=reqbridge();r.multicast_vlan="41";no(r,fixture())
r=reqbridge();r.igmp_vlan="50";no(r,fixture())
r=reqbridge();r.port="lan2";s=fixture();s.network.lanbr.ports={"lan2"};no(r,s)
s=fixture();s.network.other={[".type"]="interface",device="lan1.100"};no(reqbridge(),s)
s=fixture();s.network.vlan={[".type"]="bridge-vlan",device="br-lan",ports={"lan1:t"}};no(reqbridge(),s)
s=fixture();s.network.vlan={[".type"]="device",ifname="pon0",vid="41",name="custom"};no(reqbridge(),s)
s=fixture();s.network.ponwrt_iptv={[".type"]="interface"};no(reqbridge(),s)
s=fixture();s.devices[#s.devices+1]={name="pon0.41"};no(reqbridge(),s)
s=fixture();s.network.lanbr.vlan_filtering="1";no(reqbridge(),s)
r=reqbridge();r.uplink="eth0";no(r,fixture())
p=okay(reqdirect(),fixture());assert(p.service=="igmpproxy")
assert(find(p,"igmpproxy.ponwrt_iptv_up.altnet","10.20.0.0/16","add_list"));assert(find(p,"firewall.ponwrt_iptv_multicast.src_ip","10.20.0.0/16","add_list"))
assert(find(p,"firewall.ponwrt_iptv_multicast.dest_ip","224.0.0.0/4"));assert(find(p,"firewall.ponwrt_iptv_multicast.src","iptv"))
for _,v in ipairs(p.ops) do assert(not v.key:match("^igmpproxy%..+%.zone$")) end
for _,cidr in ipairs({"0.0.0.0/0","10.1.2.3/24","127.0.0.0/8","224.0.0.0/4","10.2.0.0/33","010.0.0.0/8","10.0.0.0/00","10.0.0.0/1 ;foo"}) do r=reqdirect();r.sources={cidr};no(r,fixture()) end
r=reqdirect();r.sources={"10.0.0.0/8","10.0.0.0/8"};no(r,fixture())
r=reqdirect();r.upstream="wan";no(r,fixture())
s=fixture();s.firewall.iptv.network={"iptvwan","wan"};no(reqdirect(),s)
s=fixture();s.igmpproxy.phy={[".type"]="phyint",network="wan"};no(reqdirect(),s)
s=fixture();s.services.igmpproxy.running=true;no(reqdirect(),s)
p=okay(reqhttp(),fixture());assert(p.service=="udpxy");assert(find(p,"udpxy.cfg2.bind","10.0.0.1"));assert(find(p,"udpxy.cfg2.source","10.9.0.2"));assert(find(p,"firewall.ponwrt_iptv_http_reject.target","REJECT"))
assert(p.nft:find("table inet ponwrt_iptv",1,true));assert(p.nft:find("hook input priority -5",1,true));assert(p.nft:find('ip daddr 10.0.0.1 tcp dport 4022 iifname != { "br-lan", "lo" } counter drop',1,true));assert(find(p,"firewall.ponwrt_iptv_http_guard.path","/etc/ponwrt-iptv.nft"))
local f=fixture();f.firewall.prior_accept={[".type"]="rule",src="wan",target="ACCEPT",dest_port="4022"};local guarded=okay(reqhttp(),f);assert(guarded.nft:find("priority -5",1,true))

for _,addr in ipairs({"0.0.0.0","10.9.0.2","127.0.0.1","10.0.0.2","10.0.0.01","::"}) do r=reqhttp();r.listen_addr=addr;no(r,fixture()) end
for _,port in ipairs({"80","0","65536","04022","4022;foo"}) do r=reqhttp();r.port=port;no(r,fixture()) end
s=fixture();s.udpxy.cfg2.bind="10.0.0.1";no(reqhttp(),s)
s=fixture();s.services.udpxy.running=true;no(reqhttp(),s)
s=fixture();s.listeners={"4022"};no(reqhttp(),s)
s=fixture();s.interfaces[2].up=false;no(reqhttp(),s)
s=fixture();s.interfaces[2].device="br-lan";no(reqhttp(),s)
s=fixture();s.network.lan.device="lan2";no(reqbridge(),s)
s=fixture();s.network.lanbr.ports={"lan1","lan1"};no(reqbridge(),s)
s=fixture();s.firewall.extra={[".type"]="zone",device={"lan1"}};no(reqbridge(),s)
s=fixture();s.interfaces[2].ipv4={"10.9.0.2/24","10.9.0.3/24"};no(reqhttp(),s)
r=reqbridge();r.unknown="x";no(r,fixture())
no({mode="bogus"},fixture())
print("PASS IPTV pure planner "..count.." cases")
-- Guided access: actual PON/board physical port categories and native
-- independently provisioned IP table. No WAN credentials or management
-- config operations are ever emitted.
local function guided()
 local f=fixture()
 f.network.lan.proto="static"
 f.network.wan.username="private fixture user";f.network.wan.password="private fixture pass"
 f.network.iptvwan.proto="dhcp";f.network.iptvwan.defaultroute="0";f.network.iptvwan.peerdns="0";f.network.iptvwan.delegate="0"
 f.firewall.iptv.input="DROP";f.firewall.iptv.forward="DROP";f.firewall.iptv.masq="0"
 f.devices[1].physical_lan=true;f.devices[1].member=true;f.devices[1].carrier=true
 f.devices[2].physical_lan=true;f.devices[2].member=true;f.devices[2].carrier=true
 f.devices[3].physical_pon=true
 f.devices[#f.devices+1]={name="zt-test",lan=true,member=true,carrier=true,physical_lan=false}
 f.devices[#f.devices+1]={name="lan99",lan=true,member=true,carrier=true,physical_lan=false}
 f.table_busy=false
 return f
end
local function create(proto)
 local r={mode="http",guided=true,downstream="lan",listen_addr="10.0.0.1",port="4022",create={pon="pon0",vid="85",proto=proto}}
 if proto=="static" then r.create.ipaddr="10.99.0.2";r.create.prefix="24" end
 return r
end
local f=guided();local e=M.eligibility(f)
assert(#e.ports==2 and #e.pon==1 and #e.upstream==1 and #e.downstream==1)
assert(e.upstream[1].name=="iptvwan" and e.downstream[1].device=="br-lan")
f.devices[2].carrier=false;assert(#M.eligibility(f).ports==1 and M.eligibility(f).ports[1].name=="lan2")
f=guided();f.network.lanbr.ports={"lan1","ether-a"};f.devices[2].name="ether-a"
e=M.eligibility(f);assert(#e.ports==2 and e.ports[2].name=="ether-a")
r=reqbridge();r.guided=true;r.management_confirm=true;r.port="ether-a"
p=okay(r,f);assert(p.state.management_confirm==true and p.state.operator_confirm==nil);r.management_confirm=false;no(r,f)
r.port="lan99";r.management_confirm=true;no(r,f)
for _,proto in ipairs({"dhcp","static"}) do
 f=guided();r=create(proto);p=okay(r,f)
 assert(p.state.create.vid=="85" and p.state.upstream=="ponwrt_iptv_uplink" and p.service=="udpxy")
 for _,k in ipairs({"defaultroute","peerdns","delegate","ipv6"}) do assert(find(p,"network.ponwrt_iptv_uplink."..k,"0")) end
 assert(find(p,"network.ponwrt_iptv_uplink.ip4table","987") and find(p,"network.ponwrt_iptv_updev.name","pon0.85"))
 assert(find(p,"firewall.ponwrt_iptv_zone.input","DROP") and find(p,"firewall.ponwrt_iptv_zone.forward","DROP") and find(p,"firewall.ponwrt_iptv_zone.masq","0"))
 assert(find(p,"udpxy.cfg2.source","pon0.85") and find(p,"firewall.ponwrt_iptv_http_mc.dest_ip","224.0.0.0/4"))
 assert(p.nft:find('iifname "pon0.85" counter drop',1,true) and p.nft:find('oifname "pon0.85" counter drop',1,true))
 for _,o in ipairs(p.ops) do assert(not o.key:match("^network%.wan") and not o.key:match("^network%.lan")) end
 assert(f.network.wan.password=="private fixture pass")
 if proto=="dhcp" then assert(find(p,"network.ponwrt_iptv_uplink.classlessroute","0") and find(p,"network.ponwrt_iptv_uplink.defaultreqopts","0") and find(p,"firewall.ponwrt_iptv_dhcp.dest_port","68"))
 else assert(find(p,"network.ponwrt_iptv_uplink.ipaddr","10.99.0.2/24","add_list")) end
 -- Re-plan normalized request after preview exactly as apply does.
 okay(p.state,f)
end
r=create("dhcp");r.mode="direct";r.port=nil;r.listen_addr=nil;r.sources={"10.20.0.0/16"}
p=okay(r,guided());assert(p.nft:find('ip saddr { 10.20.0.0/16 }',1,true) and p.service=="igmpproxy")
r=reqhttp();r.guided=true;okay(r,guided());r.downstream="wan";no(r,guided())
for _,v in ipairs({"0","01","4095","81;bad","50","10",""}) do r=create("dhcp");r.create.vid=v;no(r,guided()) end
-- Legacy request field is accepted but neither required nor persisted.
r=create("dhcp");r.operator_confirm=false;p=okay(r,guided());assert(p.state.operator_confirm==nil)
r=create("pppoe");no(r,guided())
r=create("dhcp");r.create.username="never";no(r,guided())
r=create("dhcp");r.create.ipaddr="10.99.0.2";no(r,guided())
r=create("static");r.create.ipaddr="10.0.0.2";no(r,guided())
r=create("static");r.create.ipaddr="10.99.0.0";no(r,guided())
r=create("static");r.create.prefix="0";no(r,guided())
f=guided();f.table_busy=true;no(create("dhcp"),f)
f=guided();f.network.custom={[".type"]="rule",lookup="987"};no(create("dhcp"),f)
f=guided();f.network.custom={[".type"]="device",type="8021ad",name="outer",ifname="pon0",vid="85"};no(create("dhcp"),f)
f=guided();f.devices[#f.devices+1]={name="pon0.85",lan=false};no(create("dhcp"),f)
f=guided();f.firewall.include={[".type"]="include",path="/etc/firewall.user"};no(create("dhcp"),f)
f=guided();f.network.iptvwan.defaultroute="1";r=reqhttp();r.guided=true;no(r,f);assert(#M.eligibility(f).upstream==0)
f=guided();f.firewall.iptv.masq="1";no(r,f)
print("PASS guided access and collision cases; total "..count)
