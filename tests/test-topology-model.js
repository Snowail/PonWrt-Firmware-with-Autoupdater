'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const traffic=new Function('baseclass',fs.readFileSync(path.join(__dirname,'../overlay/www/luci-static/resources/ponwrt/traffic-model.js'),'utf8'))({extend:x=>x});
const M=new Function('baseclass','traffic',fs.readFileSync(path.join(__dirname,'../overlay/www/luci-static/resources/ponwrt/basic/topology-model.js'),'utf8'))({extend:x=>x},traffic);
const ports=['lan1','lan2','lan3','lan4'],nas={device:'br-lan',mac:'02:11:22:33:44:01',key:'br-lan/02:11:22:33:44:01',routerPort:'lan1'},phone={device:'br-lan',mac:'02:11:22:33:44:02',key:'br-lan/02:11:22:33:44:02',routerPort:'lan1'};
const sw=M.make('n-sw','switch',{name:'Living room switch',parent:'lan1'}),ap=M.make('n-ap','ap',{name:'TP-LINK AP',parent:'n-sw',ssid:'home'}),n=M.fromDevice(nas,'n-nas','Home NAS','terminal','n-sw'),p=M.fromDevice(phone,'n-phone','iPhone','terminal','n-ap'),g=[sw,ap,n,p];
assert(M.validate(g,ports));
assert(M.validate(g.map(x=>x.id===sw.id?{...x,icon:'speaker'}:x),ports));assert(!M.validate(g.map(x=>x.id===sw.id?{...x,icon:'invalid'}:x),ports));assert.deepEqual(M.observedLocation(g,phone,[nas,phone],ports).graphPath,['Living room switch','TP-LINK AP']);
assert(M.observedLocation(g,{...phone,routerPort:'lan2'},[nas,phone],ports).stale);
assert(M.observedLocation(g,{...phone,device:'br-guest',key:'br-guest/'+phone.mac},[nas,phone],ports).stale);
assert(M.observedLocation(g,{...phone,wifi:'phy0-ap0'},[nas,phone],ports).stale);
assert(M.observedLocation(g,{...phone,routerPort:null},[nas,phone],ports).unverified);
assert.equal(M.link(g,'n-ap','n-sw',ports),null);assert.equal(M.link(g,'n-nas','n-phone',ports),null);assert.equal(M.link(g,'n-sw','lan1',ports),null);assert.equal(M.link(g,'lan9','n-sw',ports),null);
assert(!M.validate([...g,{...p,id:'n-other'}],ports));assert(!M.validate([...g,{...p,id:'n-other',mac:'02:11:22:33:44:03',name:'<x>'}],ports));
const b=M.link(g,'lan2','n-sw',ports);assert(M.validate(b,ports)&&M.observedLocation(b,phone,[nas,phone],ports).stale);
const deletion=M.remove(g,'n-ap');assert.equal(deletion.find(x=>x.id==='n-phone').parent,'');
console.log('PASS topology model graph routing, moved/mismatched devices, duplicate identity and cycle/port/depth guards.');

const wan={device:'pon0.81'},ok=(state,proto='pppoe',exit_code=undefined)=>({ok:true,state,proto,exit_code});
assert.deepEqual(M.dialState(ok('up'),wan),{state:'up',proto:'pppoe',code:null});
assert.deepEqual(M.dialState(ok('failed','pppoe',19),wan),{state:'failed',proto:'pppoe',code:19});
assert.equal(M.dialState(ok('pending'),wan).state,'pending');
assert.equal(M.dialState(ok('up','dhcp'),wan).proto,'dhcp');
assert.equal(M.dialState(ok('up'),{device:'usb0'}).state,'unknown');
assert.equal(M.dialState(ok('bridge',''),{bridge_kind:'internet',bridge_target:'pon0.81'}).state,'bridge');
assert.equal(M.dialState(ok('bridge',''),wan).state,'unknown');
assert.equal(M.dialState(null,wan).state,'unknown');
console.log('PASS PON dial label protocol/actual line binding, PPP failed/pending/up, DHCP and downstream bridge states.');

const port=(name,rx,tx,carrier='1',ifindex=4)=>({name,role:'lan',carrier,admin:'1',ifindex,speed:2500,stats:{rx_bytes:rx,tx_bytes:tx}});
const reply=(sampled,ports)=>({ok:true,known:true,sampled,ports});
let ps=M.portSample(null,reply(1,[port('lan1','9007199254740000','9007199254741000')]));
assert.equal(ps.rows.get('lan1').up,null);
ps=M.portSample(ps,reply(6,[port('lan1','9007199254977500','9007199260191000')]));
assert.equal(ps.rows.get('lan1').up,47500);assert.equal(ps.rows.get('lan1').down,1090000);
assert.equal(ps.rows.get('lan1').speed,2500);
assert.equal(M.portSample(ps,reply(11,[port('lan1','1','2')])).rows.get('lan1').up,null);
assert.equal(M.portSample(ps,reply(11,[port('lan1','9007199254977500','9007199260191000','0')])).rows.get('lan1').speed,null);
assert.equal(M.portSample(ps,reply(11,[port('lan1','9007199254977500','9007199260191000','1',5)])).rows.get('lan1').up,null);
assert.equal(M.portSample(ps,reply(22,[port('lan1','9007199254977501','9007199260191001')])).rows.get('lan1').up,null);
assert.equal(M.portSample(ps,{ok:false}).rows.size,0);
assert.equal(M.portSample(ps,reply(11,[port('lan1','1','2'),port('lan1','3','4')])).rows.size,0);
console.log('PASS real LAN UInt64 counters (RX upload, TX download), missing, reset, link down, long interval, identity mismatch, duplicate and unknown guards.');


const legacy=M.make('n-legacy','other',{name:'Legacy',parent:'lan2'});
const router=M.make('n-router','router',{name:'Router',parent:'lan3'});
assert(M.validate([...g,legacy,router],ports));
assert.equal(M.link([...g,legacy,router],legacy.id,'n-phone',ports),null);
const moved=M.link([...g,legacy,router],router.id,'n-phone',ports);assert(moved&&moved.find(x=>x.id==='n-phone').parent===router.id);
assert.equal(M.link(moved,'n-phone',router.id,ports),null);
const f={x:10,y:20,w:100,h:60},q={x:400,y:20,w:100,h:60};
assert(M.wirePath(f,q,[],300).includes(' C '));
const detour=M.wirePath(f,q,[{x:180,y:10,w:120,h:150}],300);
assert(detour.includes(' Q ')&&!detour.includes(' C '));
assert(!M.wirePath(f,q,[{x:180,y:0,w:120,h:300}],300));
console.log('PASS atomic single-parent reparent, legacy type, router parent, and obstacle channel/blocked-path rules.');

assert(M.positions({'n-node':{x:0,y:10000},'local-ap':{x:5000,y:5000}}));
assert(!M.positions({'lan1':{x:0,y:10000}}));assert(!M.positions({'n-node':{x:NaN,y:1}}));assert(!M.positions({'n-node':{x:1.5,y:1}}));
assert(!M.positions(Object.fromEntries(Array.from({length:97},(_,i)=>['n-'+i,{x:0,y:0}]))));
const reverse=M.freeWirePath({x:400,y:50,w:100,h:60},{x:10,y:220,w:100,h:60},[{x:180,y:10,w:120,h:190}],600,400);
assert(reverse.includes(' Q '));
console.log('PASS bounded separated positions and freeform reverse-direction routing.');

assert(!M.positions([])); // write schema remains a map; reader compatibility is tested in Chromium.

// Removing a MAC preserves unrelated coordinate entries and reconnectable nodes.
{
 const target=M.make('n-target','switch',{mac:'02:00:00:00:00:01',device:'br-lan',parent:'lan1'});
 const child=M.make('n-child','terminal',{mac:'02:00:00:00:00:02',device:'br-lan',parent:target.id,port:'Port3'});
 const other=M.make('n-other','terminal',{mac:'02:00:00:00:00:03',device:'br-lan',parent:'lan2'});
 const out=M.forget([target,child,other],{'n-target':{x:1,y:2},'n-auto-020000000001':{x:2,y:3},'n-other':{x:3,y:4},'local-ap':{x:4,y:5}},target.mac,['lan1','lan2']);
 assert(out.removed===1&&out.detached===1&&out.positionsRemoved===2);
 assert.deepEqual(out.nodes,[{...child,parent:'',port:''},other]);
 assert.deepEqual(out.positions,{'n-other':{x:3,y:4},'local-ap':{x:4,y:5}});
}
