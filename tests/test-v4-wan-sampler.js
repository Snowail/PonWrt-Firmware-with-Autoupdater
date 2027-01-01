'use strict';
const assert=require('assert'),fs=require('fs'),path=require('path');
const read=p=>fs.readFileSync(path.join(__dirname,'../overlay/www/luci-static/resources/ponwrt',p),'utf8');
const ext={extend:x=>x}, hooks={}, pollCalls=[], poll={add:(f,i)=>pollCalls.push({f,i}),remove:f=>pollCalls.splice(pollCalls.findIndex(p=>p.f===f),1)};
const doc={hidden:false,documentElement:{lang:'zh-cn'},addEventListener:(n,f)=>hooks[n]=f,removeEventListener:n=>delete hooks[n]};
const rpc={declare:()=>async()=>({})};
const counters=new Function('baseclass',read('traffic-model.js'))(ext);
const W=new Function('baseclass','rpc','poll','document','performance','counters','traffic',read('wan-sampler.js'))(ext,rpc,poll,doc,{now:()=>0},counters,{});
const routes=new Function('baseclass',read('routes.js'))(ext);
const devs={pon0:{type:1},'pon0.81':{parent:'pon0',devtype:'vlan'},'pppoe-wan':{type:512},'br-lan':{bridge:true,ports:['lan1']},lan1:{}};
const iface=[{interface:'wan',up:true,proto:'pppoe',device:'pon0.81',l3_device:'pppoe-wan'},{interface:'wan6',up:true,device:'pon0.81',l3_device:'pppoe-wan'},{interface:'lan',up:true,device:'br-lan'}];
assert.equal(W.chooseBinding(iface,devs).name,'pon0');
assert.equal(W.chooseBinding(iface,devs).kind,'physical');
const dyn={interface:'wan_6',dynamic:true,proto:'dhcpv6',up:true,device:'pon0.81',l3_device:'pppoe-wan'};
assert.equal(W.chooseBinding([...iface,dyn],devs).kind,'physical');
assert.equal(W.chooseBinding([...iface,{...dyn,dynamic:false}],devs).kind,'logical');
assert.equal(W.chooseBinding([...iface,{...dyn,device:'pon0.85'}],devs).kind,'logical');
assert.equal(W.chooseBinding(iface,{...devs,'pon0.85':{parent:'pon0',devtype:'vlan'}}).name,'pppoe-wan');
assert.equal(W.chooseBinding(iface,{...devs,'br-lan':{bridge:true,ports:['pon0.81','lan1']}}).kind,'logical');
assert.equal(W.chooseBinding([...iface,{interface:'iptv',device:'pon0.85',up:false}],devs).kind,'logical');
assert.equal(W.chooseBinding(iface,{}).kind,'logical');
assert.equal(W.chooseBinding([{interface:'wan',up:false,device:'pon0'}],devs),null);
assert.equal(W.chooseBinding([{interface:'wan',up:true,device:'../oops',l3_device:'br-lan'}],devs),null);
assert.equal(W.bytes({statistics:{rx_bytes:0,tx_bytes:0}}).rx,0);
assert.equal(W.bytes({statistics:{rx_bytes:-1,tx_bytes:7}}),null);
assert.equal(W.bytes({statistics:{rx_bytes:2**53,tx_bytes:7}}),null);
assert.equal(W.bytes({statistics:{rx_bytes:1},up:true}),null);
assert.equal(W.bytes({statistics:{rx_bytes:1,tx_bytes:1},present:false}),null);
const a=W.subscribe(()=>{}),b=W.subscribe(()=>{});
assert.equal(pollCalls.length,1);assert.equal(pollCalls[0].i,1);a();assert.equal(pollCalls.length,1);b();assert.equal(pollCalls.length,0);

function treeOf(paths){
 const root={satisfied:true,children:{}};
 for(const p of paths){let n=root;for(const k of p.split('/'))n=n.children[k]??=( {satisfied:true,children:{}});}
 return root;
}
const B=routes.B,home=routes.HOME;
const tree=treeOf([home,'admin/pon/status','admin/pon/setup',B+'network/wan',B+'network/lan','admin/network/network','admin/network/dhcp','admin/services/example-third-party',B+'system/backup','admin/system/flash']);
assert.equal(routes.directMode('admin/services/example-third-party','ordinary',tree),'pro');
assert.equal(routes.directMode('admin/pon/setup','pro',tree),'ordinary');
assert.equal(routes.directMode('admin/pon/status','pro',tree),'pro');
assert.equal(routes.target(tree,'pro',B+'network/wan'),'admin/network/network');
assert.equal(routes.target(tree,'ordinary','admin/network/dhcp'),B+'network/lan');
assert.equal(routes.target(tree,'ordinary','admin/services/example-third-party'),home);
assert.equal(routes.target(tree,'pro','admin/pon/setup'),'admin/network/network');
const shared=treeOf([home,'admin/pon/connections','admin/system/package-manager',B+'system/usb/storage','admin/system/usb/mounts']);
assert.equal(routes.directMode('admin/pon/connections','ordinary',shared),'ordinary');
assert.equal(routes.target(shared,'pro','admin/pon/connections'),'admin/pon/connections');
assert.equal(routes.target(shared,'ordinary','admin/system/package-manager'),home);
assert.equal(routes.target(shared,'ordinary','admin/system/usb/mounts'),B+'system/usb/storage');
assert.equal(routes.target(tree,'pro',B+'system/backup'),'admin/system/flash');
tree.children.admin.children.system.children.flash.satisfied=false;
assert.equal(routes.target(tree,'pro',B+'system/backup'),home);
(async()=>{
 let t=0,hidden=false,ifs=iface,inventory=devs,rx=1000,tx=500,last,other,calls={dump:0,inventory:0,status:0};
 const S=W.createSampler({now:()=>t,hidden:()=>hidden,interfaces:async()=>{calls.dump++;return ifs;},devices:async()=>{calls.inventory++;return inventory;},device:async n=>{calls.status++;assert(n==='pon0'||n==='pppoe-wan');return {statistics:{rx_bytes:rx,tx_bytes:tx}};}});
 const off1=S.subscribe(v=>last=v),off2=S.subscribe(v=>other=v);
 await S.tick();assert.equal(last.rateReady,false);assert.equal(last.binding.kind,'physical');assert.strictEqual(last,other);
 for(let i=1;i<=11;i++){t=i*1000;rx+=1e6;tx+=125000;await S.tick();assert.equal(last.d,8);assert.equal(last.u,1);assert.strictEqual(last,other);}
 assert.deepEqual(calls,{dump:2,inventory:2,status:12});
 assert.equal(last.history.length,11);
 t+=1000;rx=50;tx=20;await S.tick();assert.equal(last.rateReady,false);assert.equal(last.history.length,0);
 t+=1000;rx+=1000;tx+=500;await S.tick();assert.equal(last.rateReady,true);
 hidden=true;const before={...calls};t+=1000;await S.tick();t+=1000;await S.tick();assert.deepEqual(calls,before);assert.equal(last.reason,'hidden');assert.equal(last.history.length,0);
 hidden=false;t+=1000;await S.tick();assert.equal(last.rateReady,false);
 inventory={...devs,'pon0.85':{parent:'pon0',devtype:'vlan'}};
 t+=10000;await S.tick();assert.equal(last.binding.name,'pppoe-wan');assert.equal(last.rateReady,false);assert.equal(last.history.length,0);
 ifs=[{interface:'wan',up:false}];t+=10000;await S.tick();assert.equal(last.reason,'disconnected');const offline={...calls};
 for(let i=0;i<9;i++){t+=1000;await S.tick();}
 assert.deepEqual(calls,offline);off1();off2();
 console.log('PASS shared 1s native sampler: two subscribers one poll; exact 2 resolver pairs/12 samples; exclusive physical/ambiguous logical; reset/hidden/change/offline and live ACL-mode mapping');
})().catch(e=>{console.error(e);process.exit(1);});
