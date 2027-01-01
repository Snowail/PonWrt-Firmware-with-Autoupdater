-- SPDX-License-Identifier: MIT
package.path='overlay/usr/lib/lua/?.lua;'..package.path
local m=require'luci.ponwrt_mwan_ethernet_ppe'
local function fixture(port)
 local idx=tonumber(port:sub(4))
 local selected={interface='wan_'..port,device=port,slot=2,health='up',gateway='192.168.83.1',
  identity={interface='wan_'..port,device=port,lower=port,proto='dhcp',carrier=1,
   ifindex=idx+20,lower_ifindex=idx+20,ipv4='192.168.83.2/24',gateway='192.168.83.1'}}
 local main={interface='wan',slot=1,health='up'}
 local profile={board='nokia,xg-040g-md-ubi',variant='standard',soc='an7581',management_port='lan1',wan2_max=1,
  ports={{device=port,domain='integrated-dsa',mac='GMAC1/GSW',management=false,wan2_candidate=true,dsa_index=idx}}}
 local s={owner='wan_'..port,graphite_port=port,graphite_bridge='br-lan',uci_device=port,proto='dhcp',wan_metric=600+10*idx,
  wan_nat=true,lan_forward=true,port_conflict=false,foreign_flowtable=false,extra_hooks=false,npu_attached=false,ppe_qualified=true,
  bridge={name='br-lan',ifindex=10,mac='02:00:00:00:00:01',ipv4='10.0.0.1/24',members={lan1=true},vlan_filtering=0},
  lan1={name='lan1',ifindex=11,carrier=1,master=10,mac='02:00:00:00:00:01'},
  wan2={name=port,ifindex=idx+20,iflink=12,carrier=1,switch_id='0123',mac='02:00:00:00:00:02',ipv4='192.168.83.2/24'},
  conduit={name='eth0',ifindex=12,carrier=1},
  gateway_neighbours={{dst='192.168.83.1',dev=port,lladdr='02:00:00:00:00:03',state={'REACHABLE'}}},
  main_routes={{dst='10.0.0.0/24',dev='br-lan',scope='link',prefsrc='10.0.0.1',protocol='kernel'},
   {dst='192.168.83.0/24',dev=port,scope='link',prefsrc='192.168.83.2',protocol='static',metric=600+10*idx}}}
 return profile,selected,main,s
end
local passes=0
local function check(x,msg) assert(x,msg);passes=passes+1 end
for _,port in ipairs{'lan2','lan3','lan4'} do
 local p,l,a,s=fixture(port);local i,why=m.qualify(p,l,a,s)
 check(i and i.wan==port and i.lan_prefix=='10.0.0.0/24',why)
 check(i.mark=='0x00020000' and i.table==18102)
 local r=m.admit(i,'ft')
 check(r:find('ct direction original',1,true) and r:find('ct state established',1,true) and r:find('ct status seen-reply',1,true))
 check(r:find('ct status snat ct status & dnat == 0',1,true))
 check(r:find('ct mark == 0x00020000 meta mark == 0x00020000',1,true))
 check(r:find('iifname "br-lan"',1,true) and r:find('oifname "'..port..'"',1,true))
 check(not r:find('ct mark set',1,true) and not r:find('meta mark set',1,true))
 check(table.concat(m.devices(i,true),',')=='lan1,pon0,'..port)
 check(m.route_command(i,'replace')=='ip -4 route replace 10.0.0.0/24 dev br-lan scope link table 18102')
 local routes={{dst='default',dev=port,gateway='192.168.83.1',flags={'onlink'}},
   {dst='10.0.0.0/24',dev='br-lan',scope='link'}}
 check(m.check_slot_fib(i,routes))
 check(not m.check_slot_fib(i,{routes[1]}))
 check(not m.check_slot_fib(i,{routes[1],routes[2],{dst='10.0.0.3/32',dev='lan3'}}))
 routes[1].flags={'onlink','linkdown'};check(not m.check_slot_fib(i,routes));routes[1].flags={'onlink'}
 routes[2].dev=port;check(not m.check_slot_fib(i,routes))
 local text=m.render_r6_table(i,{slot=1,lan='br-lan',wan='pppoe-wan',lanport='lan1',ponport='pon0'})
 check(text:find('iifname "pppoe-wan" oifname "br-lan" ct direction reply',1,true))
 check(text:find('ct mark == 0x00010000 meta mark == 0',1,true))
 check(text:find('devices = { "lan1", "pon0", "'..port..'" }',1,true))
 check(text:find(r,1,true))
 local f=assert(io.open('/tmp/graphite-wan2-'..port..'.nft','w'));f:write(text);f:close()
end
local rejects={
 function(p,l,a,s) p.board='nokia,xg-040g-tf-ubi' end,
 function(p,l,a,s) p.variant='usb-sfp' end,
 function(p,l,a,s) p.ports[1].dsa_index=3 end,
 function(p,l,a,s) l.interface='ponwrt_cellular' end,
 function(p,l,a,s) l.identity.proto='pppoe' end,
 function(p,l,a,s) l.identity.lower='lan2.100' end,
 function(p,l,a,s) l.identity.vlan=100 end,
 function(p,l,a,s) l.identity.ifindex=100 end,
 function(p,l,a,s) l.identity.gateway='192.168.84.1' end,
 function(p,l,a,s) l.health='down' end,
 function(p,l,a,s) l.slot=1 end,
 function(p,l,a,s) l.identity.ipv4='192.168.83.2/24,192.168.83.3/24' end,
 function(p,l,a,s) s.owner='wan_lan3' end,
 function(p,l,a,s) s.wan_nat=false end,
 function(p,l,a,s) s.wan_metric=0 end,
 function(p,l,a,s) s.main_routes[2].metric=0 end,
 function(p,l,a,s) s.port_conflict=true end,
 function(p,l,a,s) s.npu_attached=true end,
 function(p,l,a,s) s.ppe_qualified=false end,
 function(p,l,a,s) s.foreign_flowtable=true end,
 function(p,l,a,s) s.extra_hooks=true end,
 function(p,l,a,s) s.bridge.members.lan2=true end,
 function(p,l,a,s) s.bridge.members.lan1=nil end,
 function(p,l,a,s) s.bridge.vlan_filtering=1 end,
 function(p,l,a,s) s.wan2.master=10 end,
 function(p,l,a,s) s.wan2.carrier=0 end,
 function(p,l,a,s) s.wan2.iflink=s.wan2.ifindex end,
 function(p,l,a,s) s.wan2.switch_id='' end,
 function(p,l,a,s) s.conduit.ifindex=32 end,
 function(p,l,a,s) s.wan2.ipv4='192.168.83.3/24' end,
 function(p,l,a,s) s.bridge.ipv4='192.168.83.17/24' end,
 function(p,l,a,s) s.main_routes[1].gateway='10.0.0.2' end,
 function(p,l,a,s) s.main_routes[2].dev='lan3' end,
 function(p,l,a,s) s.main_routes[3]=s.main_routes[1] end,
 function(p,l,a,s) s.main_routes[3]={dst='10.0.0.2',dev='lan3'} end,
 function(p,l,a,s) s.main_routes[3]={dst='192.168.0.0/16',dev='lan3'} end,
 function(p,l,a,s) s.main_routes[3]=10 end,
 function(p,l,a,s) s.conduit.name=nil end,
 function(p,l,a,s) s.gateway_neighbours[1].state={'FAILED'} end,
 function(p,l,a,s) s.gateway_neighbours[1].dev='lan3' end,
 function(p,l,a,s) s.gateway_neighbours[1].lladdr='01:00:00:00:00:01' end,
 function(p,l,a,s) s.gateway_neighbours[2]=s.gateway_neighbours[1] end,
 function(p,l,a,s) s.wan2.mac='00:00:00:00:00:00' end,
}
for _,mutate in ipairs(rejects) do local p,l,a,s=fixture('lan2');mutate(p,l,a,s);check(not m.qualify(p,l,a,s)) end
local p,l,a,s=fixture('lan2');local i=m.qualify(p,l,a,s)
l.latency=100;l.weight=42;s.gateway_neighbours[1].state={'STALE'};check(m.qualify(p,l,a,s).signature==i.signature)
s.gateway_neighbours[1].lladdr='02:00:00:00:00:04';check(m.qualify(p,l,a,s).signature~=i.signature)
s.gateway_neighbours[1].lladdr='02:00:00:00:00:03'
s.wan2.ipv4='192.168.83.3/24';l.identity.ipv4=s.wan2.ipv4;s.main_routes[2].prefsrc='192.168.83.3'
check(m.qualify(p,l,a,s).signature~=i.signature)
print('Ethernet WAN2 model assertions: '..passes)
