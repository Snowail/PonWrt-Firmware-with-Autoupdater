local m=dofile('overlay/usr/lib/lua/luci/ponwrt_multiwan.lua')
local q={enabled=true,mode='weighted',carrier_preference=true,links={{interface='wan',device='wan0',carrier='mobile',weight=3,priority=2,health='up',latency=30},{interface='ponwrt_cellular',device='usb0',carrier='unicom',weight=1,priority=1,health='up',latency=20}},rules={}}
local d={mobile={'1.1.1.0/24'},unicom={'2.2.2.0/24'},telecom={'3.3.3.0/24'}}
assert(m.validate(q) and m.dual(q));assert(not m.cidr('300.1.1.0/24'));assert(not m.name('x;reboot'))
assert(#m.pool(q.links,'weighted')==2)
assert(m.pool(q.links,'failover')[1].i==2)
assert(m.pool(q.links,'latency')[1].i==2)
assert(m.pool(q.links,'weighted','mobile')[1].i==1)
local x=m.render(q,'br-lan',{'10.0.0.0/8'},d)
assert(x:find('numgen random mod 4 vmap',1,true));assert(x:find('0-2 : jump pick1',1,true))
assert(x:find('ip daddr @isp_mobile goto route_mobile',1,true))
assert(x:find('ip daddr @isp_unicom goto route_unicom',1,true))
assert(not x:find('goto route_telecom',1,true))
assert(x:find('ct mark & 0x00ff0000 == 0x00010000',1,true))
assert(x:find('fib daddr type local return',1,true))
q.links[1].health='down';assert(m.pool(q.links,'weighted')[1].i==2)
local y=m.render(q,'br-lan',{},d);assert(not y:find('goto route_mobile',1,true))
q.links[2].health='down';local z=m.render(q,'br-lan',{},d);assert(z:find('0x00ff0000 meta mark set',1,true))
q.links[2].weight=0;assert(not m.validate(q))
print('PASS Multi-WAN weighted/failover/latency/carrier, sticky marks and down routes')
local f=assert(io.open('/tmp/graphite-mwan-syntax.nft','w'));f:write(x);f:close()
q.links[2].weight=1;q.links[1].slot=4;q.links[2].slot=2
q.links[1].health='up';q.links[2].health='up'
q.links[3]={interface='wan_lan3',device='lan3',carrier='telecom',weight=2,priority=3,health='up',latency=15,slot=7}
q.links[4]={interface='wan_lan4',device='lan4',carrier='other',weight=2,priority=4,health='up',latency=10,slot=1}
assert(m.validate(q) and not m.dual(q));assert(#m.pool(q.links,'weighted')==4);assert(m.pool(q.links,'latency')[1].i==1)
local four=m.render(q,'br-lan',{},d)
assert(four:find('numgen random mod 8 vmap',1,true) and four:find('jump pick7',1,true))
q.links[4].health='down';assert(m.pool(q.links,'latency')[1].i==7)
table.remove(q.links,2);assert(m.pool(q.links,'weighted')[2].i==7)
q.links[4]={interface='wan_lan2',device='lan2',carrier='other',weight=1,priority=5,slot=5,health='up',latency=2}
q.links[5]={interface='ponwrt_cellular',device='usb0',carrier='mobile',weight=1,priority=2,slot=2,health='up',latency=18}
assert(m.validate(q) and not m.dual(q));assert(#q.links==5);assert(m.pool(q.links,'latency')[1].i==5)
q.links[5].slot=5;assert(not m.validate(q));q.links[5].slot=2
q.links[5].interface='wan_lan3';assert(not m.validate(q))
print('PASS four and five legacy links, stable IDs and duplicate rejection')
q.links={q.links[1],q.links[2]};assert(m.dual(q))
for _,name in ipairs{'wan_lan2','wan_lan3','wan_lan4','ponwrt_cellular'} do
 q.links[2].interface=name;assert(m.validate(q) and m.dual(q))
end
q.links[2].interface='wan_lan1';assert(m.validate(q) and not m.dual(q))
q.links[1].interface='wan_lan2';q.links[2].interface='ponwrt_cellular';assert(not m.dual(q))
print('PASS current PON + unique Ethernet or USB WAN2 activation gate')

-- FIB equality and identity are independent from policy weights.
local want=m.route_intent({health='up',device='eth0',gateway='192.0.2.1'})
assert(m.route_equal({{dst='default',gateway='192.0.2.1',dev='eth0',flags={'onlink'}}},want))
assert(not m.route_equal({{dst='default',gateway='192.0.2.1',dev='eth0'}},want))
assert(not m.route_equal({{dst='default',gateway='192.0.2.2',dev='eth0',flags={'onlink'}}},want))
assert(not m.route_equal({{dst='default',gateway='192.0.2.1',dev='eth0',flags={'onlink'},metric=20}},want))
assert(m.route_equal({{type='blackhole',dst='default'}},m.route_intent(nil)))
assert(not m.route_equal({{type='blackhole',dst='default'},{type='blackhole',dst='default'}},m.route_intent(nil)))
assert(m.identity_equal({interface='wan',ipv4='198.18.1.2/24',weight=1},{interface='wan',ipv4='198.18.1.2/24',weight=4}))
assert(not m.identity_equal({interface='wan',ipv4='198.18.1.2/24'},{interface='wan',ipv4='198.18.1.3/24'}))
print('PASS observed FIB comparison and routing identity semantics')

local scope=m.render_ppe('br-lan','pppoe-wan','lan1','pon0',1)
assert(scope:find('devices = { "lan1", "pon0" }; flags offload;',1,true))
assert(scope:find('ct direction reply ct state established ct status snat ct status & dnat == 0 ct mark == 0x00010000 meta mark == 0',1,true))
assert(not scope:find('eth1',1,true) and scope:find('meta nfproto ipv4',1,true))
assert(not pcall(m.render_ppe,'br-lan','wan;reboot','lan1','pon0',1))
local session='Id       Address              Device\n00000011 aa:bb:cc:dd:ee:ff pon0.81\n'
assert(m.pppoe_session(session,'pon0.81')=='00000011:aa:bb:cc:dd:ee:ff')
assert(not m.pppoe_session(session..'00000022 aa:bb:cc:dd:ee:ff pon0.81\n','pon0.81'))
assert(not m.pppoe_session(session,'pon0.82'))
assert(m.primary_main_default({{dst='default',dev='usb0',metric=600},{dst='default',dev='pppoe-wan'}},'pppoe-wan'))
assert(not m.primary_main_default({{dst='default',dev='usb0'},{dst='default',dev='pppoe-wan'}},'pppoe-wan'))
local fw={chain={family='inet',table='fw4',name='forward',hook='forward',prio=0,type='filter'}}
local ft={flowtable={family='inet',table='ponwrt_mwan_ppe',name='ft'}}
assert(m.ppe_ruleset({nftables={fw}},false))
assert(m.ppe_ruleset({nftables={fw,ft}},true))
assert(not m.ppe_ruleset({nftables={fw,ft}},false))
assert(not m.ppe_ruleset({nftables={fw,{chain={family='bridge',table='filter',hook='forward',name='forward'}}}},true))
print('PASS PPE scope, exact reply mark, PPPoE session identity, primary main FIB and exclusive nft hooks')

-- Real native fw4 JSON structure from Nokia MD with global flowtables off.
fw.chain.type='filter';fw.chain.policy='drop'
local mss={chain={family='inet',table='fw4',name='mangle_forward',hook='forward',prio=-150,type='filter',policy='accept'}}
local br={chain={family='bridge',table='fw4',name='forward',hook='forward',prio=-200,type='filter',policy='accept'}}
local rule={rule={family='inet',table='fw4',chain='mangle_forward',expr={
 {match={op='==',left={meta={key='iifname'}},right='pppoe-wan'}},
 {match={op='==',left={['&']={{payload={protocol='tcp',field='flags'}},{['|']={'fin','syn','rst'}}}},right='syn'}},
 {mangle={key={['tcp option']={name='maxseg',field='size'}},value={rt={key='mtu'}}}}
}}}
assert(m.ppe_ruleset({nftables={fw,mss,br,rule}},false))
assert(m.ppe_ruleset({nftables={fw,mss,br,rule,ft}},true))
rule.rule.expr[1].match.right={set={'pppoe-wan','eth1'}}
assert(m.ppe_ruleset({nftables={fw,mss,br,rule}},false))
rule.rule.expr[1].match.right='pppoe-wan'
rule.rule.expr[2].match.right='rst';assert(not m.ppe_ruleset({nftables={fw,mss,br,rule}},false))
rule.rule.expr[2].match.right='syn'
rule.rule.expr[3]={drop=true};assert(not m.ppe_ruleset({nftables={fw,mss,br,rule}},false))
rule.rule.expr[3]={mangle={key={['tcp option']={name='maxseg',field='size'}},value={rt={key='mtu'}}}}
assert(not m.ppe_ruleset({nftables={fw,mss,br,rule,{rule={family='bridge',table='fw4',chain='forward',expr={{accept=true}}}}}},false))
assert(not m.ppe_ruleset({nftables={fw,mss,br,rule,{flowtable={family='bridge',table='fw4',name='fb'}}}},false))
mss.chain.prio=-151;assert(not m.ppe_ruleset({nftables={fw,mss,br,rule}},false))
print('PASS actual fw4 native MSS shape and empty bridge hook; reject extra rules, flowtables and foreign priority')
