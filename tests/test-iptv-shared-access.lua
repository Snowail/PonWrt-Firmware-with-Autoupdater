-- Independent shared STB/HTTP relay regression. Run using Lua 5.1.
local M=dofile((arg and arg[1]) or "package/ponwrt-iptv-ui/root/usr/lib/lua/luci/ponwrt_iptv_plan.lua")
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
local function req()
 return {mode="bridge",ports={"lan1","lan2"},uplink="pon0",access="dedicated",service_vlan="41",multicast_vlan="42",igmp_vlan="43",relay={ipaddr="10.99.0.2",prefix="24",listen_addr="10.0.0.1",port="4022",ipv6=true},guided=true,management_confirm=true}
end
local count=0
local function okay(r,s) local p=M.plan(r,s);assert(p.ok,table.concat(p.errors or {},":"));count=count+1;return p end
local function no(r,s) local p=M.plan(r,s);assert(not p.ok,"unexpectedly accepted");assert(#p.ops==0);count=count+1 end
local function find(p,key,val,op)
 for _,x in ipairs(p.ops) do if x.key==key and x.value==val and (not op or x.op==op) then return true end end
end
local function has(p,x) assert(p.nft:find(x,1,true),x) end
local r=req();local s=fixture();local p=okay(r,s)
assert(p.service=="udpxy" and p.state.relay.ipv6 and p.state.relay.ipaddr=="10.99.0.2")
assert(find(p,"network.lanbr.ports","lan1","del_list") and find(p,"network.lanbr.ports","lan2","del_list"))
assert(find(p,"network.ponwrt_iptv.proto","static") and find(p,"network.ponwrt_iptv.ipaddr","10.99.0.2/24","add_list"))
for _,k in ipairs({"defaultroute","peerdns","delegate"}) do assert(find(p,"network.ponwrt_iptv."..k,"0")) end
assert(find(p,"network.ponwrt_iptv.ip4table","987"))
assert(find(p,"udpxy.cfg2.source","br-iptv") and find(p,"udpxy.cfg2.bind","10.0.0.1") and find(p,"udpxy.cfg2.ipv6","1"))
for _,k in ipairs({"input","output","forward"}) do assert(find(p,"firewall.ponwrt_iptv_relay_zone."..k,"DROP")) end
assert(find(p,"firewall.ponwrt_iptv_relay_udp6.dest_ip","ff00::/8"))
has(p,'table bridge ponwrt_iptv');has(p,'table inet ponwrt_iptv');has(p,'chain iptv_input')
has(p,'iifname "ct-iptv-mc" ether type ip ip daddr 224.0.0.0/4 ip protocol udp accept')
has(p,'oifname "ct-iptv-igmp" ether type ip ip protocol igmp accept')
has(p,'meta ibrname "br-iptv" counter drop');has(p,'meta obrname "br-iptv" counter drop')
has(p,'ip daddr 10.0.0.1 tcp dport 4022 iifname != { "br-lan", "lo" } counter drop')
has(p,'iifname "br-iptv" counter drop');has(p,'oifname "br-iptv" counter drop')
for _,v in ipairs(p.ops) do assert(not v.key:find("^network%.wan") and not v.key:match("gateway$") and not v.key:match("forwarding$")) end
if arg and arg[2] then local f=assert(io.open(arg[2],"w"));f:write(p.nft);f:close() end
r=req();r.access="trunk";r.ports={"lan1"};r.igmp_vlan="";r.querier=true;p=okay(r,fixture())
assert(not find(p,"network.lanbr.ports","lan1","del_list"));assert(find(p,"network.ponwrt_iptv_lan.name","ct-iptv-lan"));has(p,'oifname "ct-iptv-svc" ether type ip ip protocol igmp accept')
if arg and arg[3] then local f=assert(io.open(arg[3],"w"));f:write(p.nft);f:close() end
r=req();r.relay.ipv6=false;p=okay(r,fixture());assert(find(p,"udpxy.cfg2.ipv6","0") and not find(p,"firewall.ponwrt_iptv_relay_udp6.dest_ip","ff00::/8"))
r=req();r.relay=nil;p=okay(r,fixture());assert(not p.service and find(p,"network.ponwrt_iptv.proto","none") and not p.nft:find("table inet",1,true))
for _,addr in ipairs({"10.0.0.2","10.8.0.10","10.99.0.0","10.99.0.255","0.0.0.0","10.99.0.02","224.0.0.1"}) do r=req();r.relay.ipaddr=addr;no(r,fixture()) end
for _,port in ipairs({"0","80","65536","04022","4022;bad"}) do r=req();r.relay.port=port;no(r,fixture()) end
for _,bind in ipairs({"0.0.0.0","10.99.0.2","10.8.0.2","127.0.0.1"}) do r=req();r.relay.listen_addr=bind;no(r,fixture()) end
for _,key in ipairs({"prefix","ipaddr","listen_addr","port"}) do r=req();r.relay[key]=nil;no(r,fixture()) end
s=fixture();s.table_busy=true;no(req(),s)
s=fixture();s.listeners={"4022"};no(req(),s)
s=fixture();s.services.udpxy.running=true;no(req(),s)
s=fixture();s.udpxy.cfg2.source="wan";no(req(),s)
s=fixture();s.firewall.other={[".type"]="zone",name="pw_iptv_relay",network={"wan"}};no(req(),s)
r=req();r.relay.ipv6="1";no(r,fixture())
r=req();r.relay={};no(r,fixture())
r=req();r.relay.extra=true;no(r,fixture())
r=req();r.mode="off";no(r,fixture())
r=req();r.ports={"lan1","lan2","lan3"};no(r,fixture())
print("PASS shared STB/HTTP relay "..count.." cases")
