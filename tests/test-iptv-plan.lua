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
