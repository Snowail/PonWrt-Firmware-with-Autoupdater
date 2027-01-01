'use strict';
'require baseclass';
'require rpc';
'require poll';
'require ponwrt.traffic-model as counters';
'require ponwrt.traffic-sampler as traffic';

// One native counter sampler for the whole loaded LuCI document. Do not
// enumerate PPE/conntrack/neighbor tables at 1 Hz. Native netifd statistics
// are the same physical netdev counters used by the NPU WAN display.
const callInterfaces=rpc.declare({object:'network.interface',method:'dump',expect:{interface:[]}});
const callDevices=rpc.declare({object:'luci-rpc',method:'getNetworkDevices',expect:{'':{}}});
const callDevice=rpc.declare({object:'network.device',method:'status',params:['name'],expect:{'':{}}});
const validName=n=>typeof n==='string'&&/^[A-Za-z0-9_.:-]{1,15}$/.test(n);
const validCount=n=>counters.counter(n)!==null;
const owns=(obj,k)=>Object.prototype.hasOwnProperty.call(obj||{},k);

function chooseBinding(interfaces,devices){
 if(!Array.isArray(interfaces))return null;
 const wan=interfaces.find(x=>x?.interface==='wan'&&x.up===true)||
  interfaces.find(x=>x?.interface==='ponwrt_cellular'&&x.up===true&&Array.isArray(x.route)&&
    x.route.some(r=>r.target==='0.0.0.0'&&r.mask===0));
 if(!wan)return null; // Never guess an unconfigured/disconnected physical port.
 const device=validName(wan.device)?wan.device:null;
 const logical=validName(wan.l3_device)?wan.l3_device:device;
 if(!logical||logical==='lo'||logical==='br-lan')return null;
 const fallback={name:logical,kind:'logical',logical,device,reason:'shared-or-unproven'};
 // The physical PON port may include hardware-forwarded traffic which
 // bypasses PPPoE/VLAN software counters. Only select it when the actual
 // WAN binding and inventory prove one dedicated PON path. If a separate
 // VLAN or bridge also uses the port, never mistake its IPTV/LAN traffic
 // for Internet WAN.
 if(!device||!devices||typeof devices!=='object'||Array.isArray(devices))return fallback;
 function ponParent(name,seen=new Set()){
  if(!validName(name)||seen.has(name)||seen.size>=5||!owns(devices,name))return null;
  seen.add(name);
  if(/^pon[0-9]+$/.test(name))return name;
  const d=devices[name];
  if(!d||d.bridge||d.devtype==='dsa')return null;
  if(validName(d.parent)){const p=ponParent(d.parent,seen);if(p)return p;}
  // Native netlink inventory has a real VLAN device. On a kernel where
  // parent is not populated, strict 802.1Q naming and existing physical
  // parent are sufficient; never unwrap bridges or guessed arbitrary names.
  const m=name.match(/^(pon[0-9]+)\.([0-9]{1,4})$/);
  if(m&&d.devtype==='vlan'&&Number(m[2])>=1&&Number(m[2])<=4094&&owns(devices,m[1]))return m[1];
  return null;
 }
 const base=ponParent(device);
 if(!base||!owns(devices,base)||devices[base]?.bridge||devices[base]?.wireless)return fallback;
 const allowed=new Set([base,device,logical]);
 function reaches(name,seen=new Set()){
  if(!validName(name)||seen.has(name)||seen.size>=8)return false;
  if(name===base||ponParent(name)===base||name.startsWith(base+'.'))return true;
  seen.add(name);const d=devices[name];
  return !!d&&(validName(d.parent)&&reaches(d.parent,seen)||Array.isArray(d.ports)&&d.ports.some(p=>reaches(p,seen)));
 }
 for(const i of interfaces){
  if(!i||i===wan||i.interface==='loopback')continue;
  // PPPoE's IPv6 companion is safe only when it uses the same actual device.
  const companion=i.interface==='wan6'||(i.interface==='wan_6'&&i.dynamic===true&&i.proto==='dhcpv6');
  const ifdevs=[i.device,i.l3_device].filter(validName);
  if(companion&&ifdevs.length&&ifdevs.every(n=>allowed.has(n)))continue;
  if([i.device,i.l3_device].some(n=>reaches(n)))return fallback;
 }
 for(const [n,d] of Object.entries(devices)){
  if(!d||!validName(n)||allowed.has(n))continue;
  if(reaches(n))return fallback; // includes another real VLAN, bridge or lower device.
 }
 return {name:base,kind:'physical',logical,device,reason:'dedicated-pon'};
}

function bytes(status){
 if(!status||typeof status!=='object'||status.present===false||status.up===false)return null;
 // Actual netifd network.device.status exposes the statistics object.
 const s=status.statistics;
 return s&&validCount(s.rx_bytes)&&validCount(s.tx_bytes)?{rx:s.rx_bytes,tx:s.tx_bytes}:null;
}
function createSampler(deps){
 let binding=null,resolvedAt=-Infinity,prev=null,history=[],last=null,epoch=0,busy=false;
 const subscribers=new Set();
 const emit=x=>{last=Object.freeze({...x,history:history.map(v=>({...v}))});for(const fn of subscribers)fn(last);};
 function reset(reason,clearBinding=false){
  epoch++;prev=null;history=[];
  if(clearBinding){binding=null;resolvedAt=-Infinity;}
  emit({binding,valid:false,reason,d:null,u:null,rx:null,tx:null,rateReady:false});
 }
 async function tick(){
  if(deps.hidden()){if(last?.reason!=='hidden')reset('hidden',true);return;}
  if(busy)return;
  busy=true;const version=epoch;
  try{
   let now=deps.now();
   if(now-resolvedAt>=10000){
    let interfaces,devices;
    try{[interfaces,devices]=await Promise.all([deps.interfaces(),deps.devices().catch(()=>null)]);}
    catch(e){if(version===epoch){reset('unavailable',true);resolvedAt=deps.now();}return;}
    if(version!==epoch||deps.hidden())return;
    const next=chooseBinding(interfaces,devices);
    resolvedAt=deps.now();
    if(!next){binding=null;prev=null;history=[];emit({binding:null,valid:false,reason:'disconnected',d:null,u:null,rx:null,tx:null,rateReady:false});return;}
    if(!binding||binding.name!==next.name||binding.kind!==next.kind||binding.device!==next.device||binding.logical!==next.logical){prev=null;history=[];}
    binding=next;
   }
   if(!binding)return; // Do not enumerate routes once a second while offline.
   let data;
   try{data=binding.kind==='physical'&&deps.physical?await deps.physical(binding.name):bytes(await deps.device(binding.name));}catch(e){data=null;}
   if(version!==epoch||deps.hidden())return;
   now=deps.now();
   if(!data){prev=null;history=[];emit({binding,valid:false,reason:'unavailable',d:null,u:null,rx:null,tx:null,rateReady:false});return;}
   const sourceTime=Number.isFinite(data.sampled)?data.sampled*1000:now;
   const same=prev&&(prev.boot_id??null)===(data.boot_id??null)&&(prev.ifindex??null)===(data.ifindex??null);
   if(same&&prev.sourceTime===sourceTime)return; // shared cached port sample
   const dt=same?(sourceTime-prev.sourceTime)/1000:0;
   const dr=same?counters.rate(data.rx,prev.rx,dt,.05,4.5):null,ur=same?counters.rate(data.tx,prev.tx,dt,.05,4.5):null;
   const ready=dr!==null&&ur!==null,d=ready?dr*8/1e6:null,u=ready?ur*8/1e6:null;
   if(!ready)history=[];
   if(ready)history=history.filter(v=>now-v.t<=60000).concat({t:now,d,u}).slice(-60);
   prev={t:now,sourceTime,...data};
   emit({binding,valid:true,reason:ready?'sample':'baseline',d,u,...data,rateReady:ready});
  }finally{busy=false;}
 }
 return {tick,reset,subscribe(fn){subscribers.add(fn);if(last)fn(last);return ()=>subscribers.delete(fn);},count(){return subscribers.size;}};
}
const zh=()=>/^zh/i.test(document.documentElement.lang||'');
function shortLabel(s){
 if(!s?.binding)return zh()?'WAN 状态未知':'WAN unavailable';
 const b=s.binding;
 return zh()?(b.kind==='physical'?'物理口 ':'逻辑口 ')+b.name:(b.kind==='physical'?'Physical ':'Logical ')+b.name;
}
function description(s){
 if(!s?.binding)return zh()?'未取得当前已连接 WAN 的字节计数。':'No counters from the connected WAN.';
 if(s.binding.kind==='physical')return zh()?'PON 物理口总流量（含硬件转发）。':'Total traffic on the dedicated WAN PON physical port includes hardware forwarding and may include line broadcast and management frames.';
 return zh()?'WAN 逻辑接口流量统计。':'Current WAN logical interface counters may undercount hardware bypass; shared-port IPTV/LAN traffic is not included.';
}
const sampler=createSampler({now:()=>performance.now(),hidden:()=>document.hidden,interfaces:callInterfaces,devices:callDevices,device:callDevice,physical:traffic.physical});
let started=false;
function visibility(){sampler.reset(document.hidden?'hidden':'resume',true);}
function paused(){sampler.reset('paused',true);}
function subscribe(fn){
 const off=sampler.subscribe(fn);
 if(!started){started=true;document.addEventListener('visibilitychange',visibility);document.addEventListener('poll-stop',paused);poll.add(sampler.tick,1);}
 return ()=>{off();if(!sampler.count()&&started){started=false;poll.remove(sampler.tick);document.removeEventListener('visibilitychange',visibility);document.removeEventListener('poll-stop',paused);sampler.reset('idle',true);}};
}
return baseclass.extend({subscribe,shortLabel,description,chooseBinding,createSampler,bytes});
