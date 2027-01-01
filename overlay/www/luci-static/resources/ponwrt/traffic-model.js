// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';

// One arithmetic contract for measured traffic. Counters remain decimal
// uint64 strings until a difference has been computed; old numeric RPCs
// are accepted only when their values can be represented exactly.
const MAX=18446744073709551615n, SAFE=BigInt(Number.MAX_SAFE_INTEGER);
function counter(v){
 if(typeof v==='number')return Number.isSafeInteger(v)&&v>=0?BigInt(v):null;
 if(typeof v!=='string'||!/^\d{1,20}$/.test(v))return null;
 const n=BigInt(v);return n<=MAX?n:null;
}
function compact(n){return n===null?null:n<=SAFE?Number(n):String(n);}
function delta(a,b){const x=counter(a),y=counter(b);return x===null||y===null||x<y?null:x-y;}
function elapsed(dt,min=.5,max=15){return Number.isFinite(dt)&&dt>=min&&dt<=max;}
function rate(a,b,dt,min=.5,max=15){
 const d=delta(a,b);if(d===null||!elapsed(dt,min,max))return null;
 const result=Number(d)/dt;return Number.isFinite(result)&&result<=1e13?result:null;
}
function sameEpoch(a,b){return (a?.boot_id??null)===(b?.boot_id??null);}
function portRates(p,old,dt,same=true){
 const compatible=same&&p?.name===old?.name&&Number.isSafeInteger(p?.ifindex)&&p.ifindex>0&&p.ifindex===old?.ifindex&&p.carrier==='1'&&old.carrier==='1'&&p.admin!=='0'&&old.admin!=='0';
 const a=p?.stats||{},b=old?.stats||{};
 return {rx:compatible?rate(a.rx_bytes,b.rx_bytes,dt):null,tx:compatible?rate(a.tx_bytes,b.tx_bytes,dt):null};
}
function portSample(previous,reply){
 const empty={at:null,rows:new Map(),boot_id:null};
 if(reply?.ok!==true||reply.known!==true||!Number.isFinite(reply.sampled)||reply.sampled<0||!Array.isArray(reply.ports))return empty;
 const rows=new Map(),seen=new Set(),dups=new Set(),dt=previous?.at==null?NaN:reply.sampled-previous.at;
 for(const p of reply.ports){
  if(p?.role!=='lan'||!/^lan[1-9][0-9]*$/.test(p.name)||!Number.isSafeInteger(p.ifindex)||p.ifindex<1)continue;
  if(seen.has(p.name)){dups.add(p.name);continue;}seen.add(p.name);
  const carrier=p.admin==='0'?'0':['0','1'].includes(p.carrier)?p.carrier:null;
  const speed=carrier==='1'&&Number.isFinite(p.speed)&&p.speed>0&&p.speed<=1000000?p.speed:null;
  const old=previous?.rows.get(p.name);
  const stats={rx:counter(p.stats?.rx_bytes)!==null?String(p.stats.rx_bytes):null,tx:counter(p.stats?.tx_bytes)!==null?String(p.stats.tx_bytes):null};
  const rawOld=old&&{...old,stats:{rx_bytes:old.stats.rx,tx_bytes:old.stats.tx}};
  const r=portRates(p,rawOld,dt,sameEpoch(previous,reply));
  rows.set(p.name,{name:p.name,ifindex:p.ifindex,carrier,speed,stats,up:r.rx,down:r.tx});
 }
 for(const n of dups)rows.delete(n);
 return {at:reply.sampled,rows,boot_id:reply.boot_id??null};
}
function flowCounters(flows){
 const m=new Map(),dups=new Set();
 for(const r of flows||[]){
  if(!r||typeof r.key!=='string'||typeof r.device!=='string'||(r.path!=null&&!['ordinary','software-offload'].includes(r.path)))continue;
  const rawUp=r.up_bytes??r.up,rawDown=r.down_bytes??r.down;
  const up=counter(rawUp),down=counter(rawDown);
  if((rawUp!==null&&up===null)||(rawDown!==null&&down===null))continue;
  const k=r.device+'|'+r.key;if(m.has(k)){dups.add(k);continue;}
  m.set(k,{device:r.device,up,down,path:r.path??null});
 }
 for(const k of dups)m.delete(k);return m;
}
// G2 is separately scoped hardware-forwarded IPv4 NAT. Never combine
// its counters with conntrack or physical MIB, even if labels overlap.
function hardwareSample(previous,inventory){
 const h=inventory?.hardware,rows=new Map(),rates=new Map(),totals=new Map();
 const empty={at:null,epoch:null,map:rows,rates,totals};
 if(typeof inventory?.boot_id!=='string'||!inventory.boot_id||h?.scope!=='routed_ipv4_nat_pon_lan1_hw'||counter(h.epoch)===null||counter(h.epoch)===0n||!Number.isFinite(h.sampled)||h.sampled<0||!Array.isArray(h.rows)||h.rows.length>96)return empty;
 const slots=new Set(),dups=new Set();
 for(const r of h.rows){
  const d=uniqueDevice(inventory,r?.mac);
  if(!d||d.key!==r.device||d.network!=='lan'||d.routerPort!=='lan1'||!Number.isInteger(r.slot)||r.slot<1||r.slot>96)continue;
  const up=counter(r.up_bytes),down=counter(r.down_bytes);
  if(up===null&&down===null)continue;
  if(rows.has(d.key)||slots.has(r.slot)){dups.add(d.key);for(const [k,v] of rows)if(v.slot===r.slot)dups.add(k);continue;}
  slots.add(r.slot);rows.set(d.key,{up,down,slot:r.slot});
 }
 for(const k of dups)rows.delete(k);
 const same=previous?.epoch===String(h.epoch),dt=previous?.at==null?NaN:h.sampled-previous.at;
 for(const [k,r] of rows){
  const old=same&&previous.map.get(k),comparable=old?.slot===r.slot;
  // Exact cumulative delta since the immutable owner registration.
  totals.set(k,{up:compact(r.up),down:compact(r.down)});
  const speed=field=>comparable&&r[field]!==null&&old[field]!==null&&r[field]>=old[field]?(dt===0&&r[field]===old[field]?previous.rates.get(k)?.[field]??null:rate(String(r[field]),String(old[field]),dt,.5,15)):null;
  rates.set(k,{up:speed('up'),down:speed('down')});
 }
 return {at:h.sampled,epoch:String(h.epoch),map:rows,rates,totals};
}
// Supplied inventory is the single qualified SW source. No PPE table
// interpolation, owner inference from IP alone, or implicit hardware zero.
function terminalSample(previous,inventory,now){
 const good=!!(inventory?.ok&&Array.isArray(inventory.devices));
 const current=good?flowCounters(inventory.flows||[]):new Map();
 const boot_id=inventory?.boot_id??previous?.boot_id??null;
 const totals=new Map(sameEpoch(previous,{boot_id})?previous?.totals||[]:[]),rates=new Map();
 const dt=previous&&now>previous.at?(now-previous.at)/1000:0;
 const comparable=elapsed(dt,.001,12)&&!!previous?.good&&good&&sameEpoch(previous,{boot_id});
 if(comparable)for(const [k,r] of current){
  const old=previous.map.get(k);if(!old||old.path!==r.path)continue;
  let t=totals.get(r.device)||{up:null,down:null},v=rates.get(r.device)||{up:null,down:null};
  for(const field of ['up','down'])if(r[field]!==null&&old[field]!==null&&r[field]>=old[field]){
   const d=r[field]-old[field],speed=Number(d)/dt;
   if(!Number.isFinite(speed)||speed>1e13)continue;
   const n=(counter(t[field])??0n)+d,next=(v[field]??0)+speed;
   if(n<=MAX&&next<=1e13){t={...t,[field]:compact(n)};v[field]=next;}
  }
  totals.set(r.device,t);rates.set(r.device,v);
 }
 const hardware=hardwareSample(sameEpoch(previous,{boot_id})?previous?.hardware:null,inventory);
 return {at:now,good,boot_id,map:current,totals,rates,hardware,limited:!good||!inventory.flowComplete||inventory.sampleComplete===false||inventory.devices.some(d=>d.flowCoverage===false),comparable};
}
function uniqueDevice(inventory,mac){
 if(typeof mac!=='string'||!/^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(mac)||!inventory?.ok||!Array.isArray(inventory.devices))return null;
 const found=inventory.devices.filter(d=>typeof d?.mac==='string'&&d.mac.toLowerCase()===mac.toLowerCase());
 if(found.length!==1||found[0].ambiguous||typeof found[0].key!=='string')return null;
 return found[0];
}
function terminalByDevice(observation,d,softwareOnly=false){
 const s=observation?.sample;
 if(!d||!s?.good)return null;
 const verified=uniqueDevice(observation?.inventory,d.mac);
 if(!verified||verified.key!==d.key)return null;
 const hw=!softwareOnly&&s.hardware?.totals.get(d.key);
 if(hw){
  const r=s.hardware.rates.get(d.key);
  return {device:d.key,scope:'partial',source:'qdma-g2',up:r?.up??null,down:r?.down??null,up_total:hw.up??null,down_total:hw.down??null};
 }
 const r=s.rates.get(d.key),t=s.totals.get(d.key);
 return {device:d.key,scope:'partial',source:'conntrack',up:r?.up??null,down:r?.down??null,up_total:t?.up??null,down_total:t?.down??null};
}
// A topology rate is an endpoint-total display. Zero from an incomplete
// accounting path is not proof of zero terminal traffic. Keep the original
// measured zero intact for source-specific detail panels.
function topologyRate(observation,d){
 const r=terminalByDevice(observation,d);
 return r?{...r,up:r.scope==='partial'&&r.up===0?null:r.up,down:r.scope==='partial'&&r.down===0?null:r.down}:null;
}
function terminalByMac(observation,mac){
 return terminalByDevice(observation,uniqueDevice(observation?.inventory,mac));
}
return baseclass.extend({counter,compact,delta,rate,elapsed,sameEpoch,portRates,portSample,terminalSample,uniqueDevice,terminalByDevice,terminalByMac,topologyRate});
