// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require rpc';
'require ponwrt.traffic-model as model';

// Existing RPC projections only. Share a bounded in-flight/cache window
// within LuCI, never make a configuration preflight serve cached data.
const switchStatus=rpc.declare({object:'ponwrt.wanvlan',method:'switch_status',params:['include_optical'],reject:true});
const snapshot=rpc.declare({object:'ponwrt.terminals',method:'snapshot',reject:true});
function create(deps){
 let sample=null,last=null;
 const channels=new Map(),histories=new Map(),knownPhysical=new Set();
 function cached(key,ttl,fetch){
  const now=deps.now(),entry=channels.get(key);
  if(entry?.pending)return entry.pending;
  if(entry&&now>=entry.at&&now-entry.at<ttl)return Promise.resolve(entry.value);
  const next={at:now,value:null,pending:null};
  next.pending=Promise.resolve().then(fetch).then(v=>{next.value=v;return v;},()=>null).finally(()=>{next.at=deps.now();next.pending=null;});
  channels.set(key,next);return next.pending;
 }
 function ports(optical=false){
  const now=deps.now(),opt=channels.get('optical');
  // The optical projection contains all physical counters too. Prefer its
  // in-flight/recent sample for consumers that don't need optical metadata.
  if(!optical&&opt&&(opt.pending||now>=opt.at&&now-opt.at<2500))return opt.pending||Promise.resolve(opt.value);
  return cached(optical?'optical':'ports',2500,()=>deps.ports(optical?'1':undefined));
 }
 function terminals(){
  return cached('terminals',4000,async()=>{
   let inventory=null;try{inventory=await deps.terminals();}catch(e){}
   const raw=inventory?.ok?inventory:null;
   const sourceTime=Number.isFinite(raw?.sampled)?raw.sampled*1000:null;
   const at=sourceTime??deps.now();
   // A failed, reset or missing snapshot creates a baseline. The clock
   // provenance cannot be mixed within the same sample series.
   if(last&&last.sourceClock!==(sourceTime!==null))sample=null;
   if(sample?.at===at&&raw&&last?.inventory&&model.sameEpoch(raw,last.inventory))return last;
   sample=model.terminalSample(sample,raw,at);
   last=Object.freeze({inventory:raw,sample,sourceClock:sourceTime!==null});return last;
  });
 }
 function portData(reply,name){
  if(!reply?.ok||!reply.known||!Array.isArray(reply.ports)||!Number.isFinite(reply.sampled))return null;
  const found=reply.ports.filter(p=>p?.name===name&&['lan','wan','pon'].includes(p.role));
  if(found.length!==1)return null;
  const p=found[0],rx=p.stats?.rx_bytes,tx=p.stats?.tx_bytes;
  if(p.carrier!=='1'||p.admin==='0'||!Number.isSafeInteger(p.ifindex)||p.ifindex<=0||model.counter(rx)===null||model.counter(tx)===null)return null;
  return {rx,tx,ifindex:p.ifindex,sampled:reply.sampled,boot_id:reply.boot_id??null};
 }
 async function physical(name){return portData(await ports(false),name);}
 async function interfaceHistory(name,native){
  const reply=await ports(false);
  const entries=reply?.ok&&reply.known&&Array.isArray(reply.ports)?reply.ports.filter(p=>p?.name===name&&['lan','wan','pon'].includes(p.role)):[];
  if(entries.length!==1){
   if(knownPhysical.has(name)){histories.delete(name);return {scope:'physical',identity:'physical:'+name,rows:[]};}
   return {scope:'native',identity:'native:'+name,rows:await native()};
  }
  knownPhysical.add(name);
  const p=entries[0],sample=portData(reply,name),old=histories.get(name);
  if(!sample){histories.delete(name);return {scope:'physical',identity:'physical:'+name,rows:[]};}
  const same=old&&old.ifindex===sample.ifindex&&old.boot_id===sample.boot_id;
  const row=[sample.sampled,sample.rx,p.stats?.rx_packets??null,sample.tx,p.stats?.tx_packets??null];
  const hist=same?old.rows:[],prev=hist.at(-1);
  const rows=prev&&prev[0]===sample.sampled?hist:prev&&(sample.sampled<prev[0]||sample.sampled-prev[0]>15)?[row]:[...hist,row].slice(-300);
  histories.set(name,{ifindex:sample.ifindex,boot_id:sample.boot_id,rows});
  return {scope:'physical',identity:'physical:'+name+':'+sample.ifindex+':'+(sample.boot_id??''),rows};
 }
 return {ports,terminals,physical,interfaceHistory};
}
const common=create({ports:optical=>optical?switchStatus(optical):switchStatus(),terminals:snapshot,now:()=>performance.now()});
return baseclass.extend({create,ports:common.ports,terminals:common.terminals,physical:common.physical,interfaceHistory:common.interfaceHistory,terminalByDevice:model.terminalByDevice,terminalByMac:model.terminalByMac,topologyRate:model.topologyRate});
