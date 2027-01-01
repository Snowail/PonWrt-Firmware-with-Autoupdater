'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const res=path.join(__dirname,'../overlay/www/luci-static/resources/ponwrt/basic'),baseclass={extend:x=>x};
const cfg=new Function('baseclass','uci','rpc','ui','dom','page','controls','net',fs.readFileSync(path.join(res,'config.js'),'utf8'))(baseclass,{},{declare:()=>()=>{}},{},{},{},{},{tr:x=>x});
const g=new Function('baseclass','cfg',fs.readFileSync(path.join(__dirname,'fixtures/legacy-guest-model.js'),'utf8'))(baseclass,cfg);
const sec=(t,n,o)=>({'.type':t,'.name':n,...o});
const copy=x=>JSON.parse(JSON.stringify(x)),names=['lan1','lan2','lan3','lan4'];
const baseline={state:{
 network:[sec('device','brlan',{name:'br-lan',type:'bridge',ports:names}),sec('interface','lan',{proto:'static',device:'br-lan',ipaddr:'10.0.0.1',netmask:'255.255.255.0'}),sec('interface','wan',{proto:'pppoe',device:'pon0.81'}),sec('interface','wan6',{proto:'dhcpv6',device:'@wan'})],
 dhcp:[sec('dnsmasq','main',{interface:['lan','zerotier'],localservice:'1'}),sec('dhcp','lan',{interface:'lan',start:'100',limit:'150'})],
 firewall:[sec('defaults','defaults',{input:'REJECT',forward:'REJECT',output:'ACCEPT'}),sec('zone','lan',{name:'lan',network:['lan']}),sec('zone','wan',{name:'wan',network:['wan','wan6'],masq:'1'}),sec('forwarding','fwd',{src:'lan',dest:'wan'}),sec('rule','nativeicmp',{name:'Allow-ICMPv6-Forward',src:'wan',dest:'*',family:'ipv6',proto:'icmp',target:'ACCEPT',icmp_type:['echo-request','echo-reply','destination-unreachable','packet-too-big','time-exceeded','bad-header','unknown-header-type']})],
 ponwrt_terminals:[sec('defaults','main',{}),sec('uplink','switch',{port:'lan1',name:'External switch',kind:'switch'})]
}};
function runtime(guestPorts=[],linked=['lan1'],ready=guestPorts.length>0){
 return {ok:true,complete:true,lan:{present:true,vlan:'0',members:names.filter(n=>!guestPorts.includes(n))},guest:{present:ready,vlan:ready?'1':undefined,members:guestPorts},ports:names.map((name,i)=>({name,ifindex:i+5,carrier:linked.includes(name)?'1':'0',admin:'1',lan:!guestPorts.includes(name),guest:guestPorts.includes(name)})),used4:['10.0.0.0/24','10.0.0.1/32','198.51.100.9/32'],interfaces:[{name:'lan',up:true,device:'br-lan',ipv4:['10.0.0.1/24']},...(ready?[{name:'guest_pw',up:true,device:'br-pw-guest.30',ipv4:['192.168.30.1/24']}]:[])],access:Object.fromEntries(guestPorts.map(n=>[n,true])),firewall:ready,firewallLegacy:ready,legacyIncludesAbsent:true,dns:ready,dhcp6:ready};
}
const inv={ok:true,complete:true,devices:Array.from({length:6},(_,i)=>({key:'lan/'+i,routerPort:'lan1',ports:['lan1'],sharedUplink:true}))};
function apply(data,plan){const out=copy(data);for(const op of plan.ops){let r=out.state[op.config];if(op.action==='add'){assert(!r.find(q=>q['.name']===op.name));r.push(sec(op.type,op.name||'anon'+r.length,op.values));}else if(op.action==='remove'){out.state[op.config]=r.filter(x=>x['.name']!==op.section);}else{let x=r.find(x=>x['.name']===op.section);assert(x);for(const [k,v] of Object.entries(op.values)){if(v===null)delete x[k];else x[k]=v;}}}return out;}
const r=runtime(),d=copy(baseline);
assert.equal(g.configState(d).kind,'absent');
assert.deepEqual(g.eligiblePorts(d,r,inv),['lan2','lan3','lan4']);
assert.equal(g.provision(d,r,inv,{port:'lan1'}),null); // sole working management port even if user intends entire shared uplink
assert(g.eligiblePorts(d,runtime([],['lan1','lan2']),inv).includes('lan1')); // deliberate whole physical port allowed
const tpl=g.provision(d,r,inv,{port:null});assert(tpl&&tpl.kind==='template'&&tpl.ops.length===12);assert.deepEqual(tpl.guestPorts,[]);
assert.equal(g.candidate(d,{...r,used4:['192.168.30.0/24']}),'192.168.253.1');
const readyData=apply(d,tpl);assert.equal(g.configState(readyData).kind,'ready');assert.deepEqual(readyData.state.dhcp[0].interface,['lan','zerotier','guest_pw']);
const p=g.provision(d,r,inv,{port:'lan2'}),active=apply(d,p),a=runtime(['lan2']);assert(p&&p.kind==='assign');assert.deepEqual(g.configState(active).ports,['lan2']);
assert.deepEqual(active.state.network[0].ports,['lan1','lan3','lan4']);assert.deepEqual(active.state.network.find(x=>x['.name']==='pw_guest_vlan').ports,['lan2:u*']);
assert(g.verified(p,a));assert(!g.verified(p,{...a,access:{lan2:false}}));assert(!g.verified(p,{...a,firewall:false}));assert(!g.verified(p,{...a,dhcp6:false}));
const p2=g.provision(active,a,inv,{port:'lan3'});assert(p2);const active2=apply(active,p2),a2=runtime(['lan2','lan3']);assert.deepEqual(g.configState(active2).ports,['lan2','lan3']);assert(g.verified(p2,a2));
const back=g.restore(active2,a2,inv,'lan2');assert(back&&g.verified(back,runtime(['lan3'])));const active3=apply(active2,back);assert.deepEqual(active3.state.network[0].ports,['lan1','lan2','lan4']);assert.deepEqual(g.configState(active3).ports,['lan3']);
const back2=g.restore(active3,runtime(['lan3']),inv,'lan3');const restored=apply(active3,back2);assert.deepEqual(restored.state.network[0].ports,names);assert.equal(g.configState(restored).kind,'ready');assert(g.verified(back2,runtime([],['lan1'],true)));
assert(g.restore(active,{...a,access:{lan2:false},firewall:false},inv,'lan2')); // recover degraded but owned member back to trusted LAN
const custom=copy(active);custom.state.network.find(x=>x['.name']==='pw_guest_vlan').ports=['lan2:t'];assert.equal(g.configState(custom).kind,'custom');assert(!g.restore(custom,a,inv,'lan2'));
const advanced=copy(d);advanced.state.network.push(sec('bridge-vlan','tagged',{device:'br-lan',ports:['lan2:t'],vlan:'10'}));assert(!g.provision(advanced,r,inv,{port:'lan2'}));
const unsafe=copy(d);unsafe.state.firewall[0].forward='ACCEPT';assert.equal(g.configState(unsafe).kind,'custom');const upgraded=copy(d);
upgraded.state.firewall.push(sec('include','openclash',{type:'script',path:'/var/etc/openclash.include'}),sec('include','LUCKY_go',{type:'script',path:'/var/etc/LUCKY.include',enabled:'1',fw4_compatible:'1'}),...['input','srcnat','forward'].map(n=>sec('include','zerotier_'+n,{type:'nftables',path:'/var/run/zerotier-one/_fw4/'+n+'.nft',position:'chain-pre',chain:n})));
assert.equal(g.configState(upgraded).kind,'absent');assert.deepEqual(g.eligiblePorts(upgraded,r,inv),['lan2','lan3','lan4']);assert(!g.provision(upgraded,{...r,legacyIncludesAbsent:false},inv,{port:'lan2'}));
const upgradedPlan=g.provision(upgraded,r,inv,{port:'lan2'});assert(upgradedPlan.ops.some(o=>o.name==='pw_guest_guard'));
assert(upgradedPlan.ops.every(o=>!['openclash','LUCKY_go','zerotier_input','zerotier_srcnat','zerotier_forward'].includes(o.section||o.name)));
const unknown=copy(upgraded);unknown.state.firewall.find(x=>x['.name']==='zerotier_forward').path='/etc/foreign.nft';assert.equal(g.configState(unknown).kind,'custom');assert(!g.provision(unknown,r,inv,{port:'lan2'}));
const old=copy(readyData);old.state.firewall=old.state.firewall.filter(x=>x['.name']!=='pw_guest_guard');assert.equal(g.configState(old).kind,'ready');assert(!g.configState(old).guard);
assert(g.provision(old,{...runtime([],['lan1'],true),firewall:false,firewallLegacy:true},inv,{port:'lan2'}).ops.some(o=>o.name==='pw_guest_guard'));
const wild=copy(d);wild.state.firewall.push(sec('rule','all',{src:'*',dest:'*',target:'ACCEPT'}));assert.equal(g.configState(wild).kind,'custom');
assert(!g.provision(d,{...r,complete:false},inv,{port:'lan2'}));
assert(!g.provision(d,r,{...inv,complete:false},{port:'lan2'}));
assert(g.verified(tpl,runtime([],['lan1'],true)));
if(process.argv[2])fs.writeFileSync(process.argv[2],JSON.stringify({plan:p.ops,template:tpl.ops}));
console.log('PASS guest planner: four physical ports, preserve sole management port, explicit shared port assignment, dormant template, unused subnet fallback, DNS preservation, multi-port restoration/order, custom topology and stale/runtime rejection.');
