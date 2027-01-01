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
-- The 1.0 migration retains only recognized draft fields; explicit HTTP
-- preview overwrites them, removes the migration marker and keeps baseline.
local legacy=fixture()
legacy.udpxy.cfg2.graphite_reconfigure="1"
legacy.udpxy.cfg2.bind="10.0.0.1"
legacy.udpxy.cfg2.source="10.9.0.2"
legacy.udpxy.cfg2.port="4122"
local plan=okay(reqhttp(),legacy);assert(find(plan,"udpxy.cfg2.graphite_reconfigure",nil,"delete"))
assert(find(plan,"udpxy.cfg2.port","4022"))
legacy.udpxy.cfg2.unsafe="1";no(reqhttp(),legacy)
print("PASS compatible legacy relay draft reuse; unexpected options rejected")
-- Multiple dedicated ports and tagged single-cable access.
local function four()
 local f=guided()
 f.network.lanbr.ports={"lan1","lan2","lan3","lan4"}
 for _,n in ipairs{"lan3","lan4"} do f.devices[#f.devices+1]={name=n,lan=true,physical_lan=true,member=true,carrier=false} end
 return f
end
local multi={mode='bridge',guided=true,management_confirm=true,ports={'lan2','lan3'},access='dedicated',uplink='pon0',service_vlan='41',multicast_vlan='42',igmp_vlan='43',snooping=true,querier=true}
p=okay(multi,four());assert(#p.state.ports==2 and p.state.ports[1]=='lan2' and p.state.ports[2]=='lan3')
assert(find(p,'network.lanbr.ports','lan2','del_list') and find(p,'network.lanbr.ports','lan3','del_list'))
assert(find(p,'network.ponwrt_iptv_mc.learning','0') and find(p,'network.ponwrt_iptv_bridge.igmp_snooping','1') and find(p,'network.ponwrt_iptv_bridge.multicast_querier','1'))
assert(p.nft:find('iifname "ct-iptv-mc" oifname "lan3" ether type ip6 ip6 daddr ff00::/8 meta l4proto udp counter accept',1,true))
assert(p.nft:find('iifname "lan2" oifname "ct-iptv-igmp" ether type ip6 meta l4proto ipv6-icmp icmpv6 type { 130, 131, 132, 143 } counter accept',1,true))
assert(not p.nft:find('iifname "lan2" oifname "lan3"',1,true))
okay(p.state,four())
f=four();f.mirror_ports={'lan2'};no(multi,f);f=four();f.network.wan_lan3={['.type']='interface',graphite_port='lan3',device='pon0.50'};no(multi,f)
multi.ports={'lan1','lan2'};no(multi,four());multi.ports={'lan2','lan2'};no(multi,four());multi.ports={'lan1','lan2','lan3','lan4'};no(multi,four())
multi.ports={'lan2'};multi.access='trunk';multi.igmp_vlan='43';no(multi,four());multi.igmp_vlan=''
p=okay(multi,four());assert(find(p,'network.ponwrt_iptv_lan.ifname','lan2') and find(p,'network.ponwrt_iptv_lan.vid','41'))
assert(not find(p,'network.lanbr.ports','lan2','del_list'))
assert(p.nft:find('chain multicast_ingress {',1,true) and p.nft:find('chain multicast_output {',1,true))
assert(p.nft:find('iifname "ct-iptv-lan" oifname "ct-iptv-svc"',1,true))
assert(not p.nft:find('iifname "ct-iptv-lan" oifname "ct-iptv-mc"',1,true))
okay(p.state,four());multi.snooping=false;no(multi,four());multi.snooping=true
if arg[2] then local file=assert(io.open(arg[2],"w"));file:write(p.nft);file:close() end
print('PASS multiport, management availability, bridge conflicts, trunk and IPv6 MLD plan cases')
-- Explicit dual-stack native proxy, IPv6 CIDR normalization and LAN-only relay.
local function dualfixture()
 local f=guided();f.omcproxy={};f.omcproxy_available=true;f.services.omcproxy={running=false,enabled=false}
 f.interfaces[2].ipv6={{address='fe80::1234',mask=64}}
 f.interfaces[1].ipv6={{address='fe80::1',mask=64}}
 return f
end
do
 local r=reqdirect();r.guided=true;r.ipv6=true;r.sources6={'2001:db8:54::/48','fd12:3456::/32'}
 local f=dualfixture();local p=okay(r,f)
 assert(p.service=='omcproxy' and p.state.ipv6 and #p.state.sources6==2)
 assert(find(p,'omcproxy.ponwrt_iptv_proxy.uplink','iptvwan') and find(p,'omcproxy.ponwrt_iptv_proxy.scope','realm'))
 assert(find(p,'omcproxy.ponwrt_iptv_proxy.altnet','2001:db8:54:0:0:0:0:0/48','add_list'))
 assert(find(p,'omcproxy.ponwrt_iptv_proxy.altnet','10.20.0.0/16','add_list'))
 assert(p.nft:find('ip6 saddr { 2001:db8:54:0:0:0:0:0/48',1,true))
 assert(p.nft:find('ip6 daddr ff00::/8 meta l4proto udp accept',1,true))
 assert(p.nft:find('icmpv6 type { 130, 131, 132, 143 } accept',1,true))
 assert(p.nft:find('chain iptv_output',1,true))
 assert(not find(p,'igmpproxy.ponwrt_iptv_up','phyint'))
 okay(p.state,f)
 local out=os.getenv('IPTV_DUAL_NFT');if out then local fd=assert(io.open(out,'w'));fd:write(p.nft);fd:close() end
 for _,v in ipairs({'::/0','fe80::/64','ff00::/8','2001:db8:54::1/48','2001:db8:::1/48','2001:db8::/129','2001:db8::%lan/64'}) do local x=reqdirect();x.guided=true;x.ipv6=true;x.sources6={v};no(x,f) end
 r.sources6={'2001:db8::/32','2001:0db8:0:0::/32'};no(r,f)
 r.sources6={'2001:db8::/32'}
 f.services.omcproxy.running=true;no(r,f);f.services.omcproxy.running=false
 f.omcproxy_available=false;no(r,f)
 f=dualfixture();f.firewall.iptv.family='ipv4';no(r,f)
 f=dualfixture();f.interfaces[2].ipv6={};no(r,f)
 f=dualfixture();f.dae_active=true;no(r,f)
 local h=reqhttp();h.guided=true;h.ipv6=true;p=okay(h,dualfixture())
 assert(p.service=='udpxy' and find(p,'udpxy.cfg2.ipv6','1') and find(p,'udpxy.cfg2.source','pon0.50'))
 assert(p.nft:find('ip6 daddr ff00::/8',1,true));okay(p.state,dualfixture())
 local c=create('dhcp');c.ipv6=true;p=okay(c,dualfixture());assert(find(p,'network.ponwrt_iptv_updev.ipv6','1'))
 assert(find(p,'network.ponwrt_iptv_uplink.defaultroute','0') and not find(p,'firewall.ponwrt_iptv_zone.family','ipv4'))
 local out=os.getenv('IPTV_HTTP6_NFT');if out then local fd=assert(io.open(out,'w'));fd:write(p.nft);fd:close() end
 print('PASS dualstack native proxy + source validation and IPv6 HTTP routing')
end
