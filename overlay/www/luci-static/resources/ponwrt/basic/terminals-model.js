'use strict';
'require baseclass';
'require ponwrt.basic.config as cfg';
'require ponwrt.basic.firewall-model as fw';
'require ponwrt.icons as icons';

const aliasConfig='ponwrt_terminals';
const key=d=>d.device+'/'+d.mac;
const cleanAlias=s=>typeof s==='string'&&s.length<=40&&!/[<>\u0000-\u001f\u007f]/.test(s);
const iconValid=s=>Object.prototype.hasOwnProperty.call(icons.presets,s);
function profile(data,d){
 const rows=cfg.sections(data,aliasConfig,'terminal').filter(r=>r.mac===d.mac&&r.device===d.device);
 const r=rows.length===1?rows[0]:null;
 return {row:r,conflict:rows.length>1,alias:r&&cleanAlias(r.alias)?r.alias:'',icon:r&&iconValid(r.icon)?r.icon:'devices',iconExplicit:!!(r&&iconValid(r.icon)),iconAuto:r?.icon==='auto'};
}
function profilePlan(data,d,name,icon){
 const p=profile(data,d);if(p.conflict||!cleanAlias(name)||!(icon==='auto'||iconValid(icon))||!cfg.validMac(d.mac)||!/^[A-Za-z0-9_.:-]{1,64}$/.test(d.device))return null;
 const values={mac:d.mac,device:d.device,alias:name||null,icon};
 if(p.row)return [cfg.setOp(aliasConfig,p.row['.name'],p.row,values)].filter(Boolean);
 return [cfg.addOp(aliasConfig,'terminal',Object.fromEntries(Object.entries(values).filter(([,v])=>v!==null)))];
}
// Manual annotations never establish physical directness, guest policy or
// realtime LLDP ownership. They are scoped to the current observed router
// ingress; a moved endpoint does not inherit its previous downstream port.
const topoKind=s=>['switch','ap','router','other'].includes(s);
const topoText=(s,n)=>typeof s==='string'&&s.length<=n&&!/[<>\u0000-\u001f\u007f]/.test(s);
function uplinkProfile(data,p){
 const rows=cfg.sections(data,aliasConfig,'uplink').filter(r=>r.port===p);
 const r=rows.length===1?rows[0]:null;
 return {row:r,conflict:rows.length>1,name:r&&topoText(r.name,40)?r.name:'',kind:r&&topoKind(r.kind)?r.kind:'other'};
}
function attachmentProfile(data,d,p){
 const rows=cfg.sections(data,aliasConfig,'attachment').filter(r=>r.device===d.device&&r.mac===d.mac&&r.ingress===p);
 const r=rows.length===1?rows[0]:null;
 return {row:r,conflict:rows.length>1,parent:r&&topoText(r.parent,40)?r.parent:'',port:r&&topoText(r.remote_port,32)?r.remote_port:'',uplink:r&&topoText(r.uplink,80)?r.uplink:''};
}
function pathInfo(data,d,rows=[]){
 if(d.wifi)return {kind:'wifi',radio:d.wifi};
 if(!d.routerPort)return {kind:d.ports?.length>1?'multiple':'unknown'};
 const p=d.routerPort,u=uplinkProfile(data,p),a=attachmentProfile(data,d,p);
 const peer=d.uplinkKnown&&d.uplink&&topoKind(d.uplink.kind)?d.uplink:null;
 const remoteName=peer&&(topoText(peer.name,80)&&peer.name||peer.mac)||'';
 const manualName=!u.conflict&&u.name||'';
 const name=remoteName||manualName;
 const source=remoteName?'lldp':manualName?'manual':null;
 const ref=source==='lldp'?(peer.mac||remoteName):manualName;
 const attachment=!a.conflict&&a.uplink===ref&&ref?a:null;
 const shared=!!d.sharedUplink||rows.filter(x=>x.routerPort===p).length>1||!!name;
 return {kind:peer?.kind||u.kind,ingress:p,shared,name,source,peerPort:peer&&topoText(peer.peerPort,48)?peer.peerPort:'',infrastructure:!!d.infrastructure,parent:attachment?.parent||'',remotePort:attachment?.port||'',manualAttachment:!!attachment&&(!!attachment.parent||!!attachment.port)};
}
function topologyPlan(data,d,values,inventory){
 const live=inventory?.devices?.find(x=>x.key===d.key),p=live?.routerPort;
 if(!inventory?.ok||!inventory.complete||!p||!/^lan[0-9]{1,9}$/.test(p)||live.wifi||!inventory.topology?.ports?.some(x=>x.port===p)||!cfg.validMac(d.mac)||!/^[A-Za-z0-9_.:-]{1,64}$/.test(d.device))return null;
 const u=uplinkProfile(data,p),a=attachmentProfile(data,d,p);
 if(u.conflict||a.conflict||!topoText(values.name,40)||!topoKind(values.kind)||!topoText(values.parent,40)||!topoText(values.remotePort,32))return null;
 const peer=live.uplinkKnown&&live.uplink&&topoKind(live.uplink.kind)?live.uplink:null;
 const actual=peer&&(topoText(peer.name,80)&&peer.name||peer.mac)||'';
 const ref=actual?(peer.mac||actual):values.name;
 if((values.parent||values.remotePort)&&(!ref||live.infrastructure))return null;
 const ops=[];
 if(values.name){const v={port:p,name:values.name,kind:values.kind};ops.push(u.row?cfg.setOp(aliasConfig,u.row['.name'],u.row,v):cfg.addOp(aliasConfig,'uplink',v));}
 else if(u.row)ops.push(cfg.removeOp(aliasConfig,u.row['.name']));
 if(values.parent||values.remotePort){const v={device:d.device,mac:d.mac,ingress:p,uplink:ref,parent:values.parent||null,remote_port:values.remotePort||null};ops.push(a.row?cfg.setOp(aliasConfig,a.row['.name'],a.row,v):cfg.addOp(aliasConfig,'attachment',Object.fromEntries(Object.entries(v).filter(([,v])=>v!==null))));}
 else if(a.row)ops.push(cfg.removeOp(aliasConfig,a.row['.name']));
 return ops.filter(Boolean);
}
function localNet(data,d){
 const i=cfg.unique(cfg.sections(data,'network','interface').filter(x=>x['.name']===d.network));
 return i&&i.device===d.device&&!i.ifname?cfg.lanAddress(i):null;
}
function lease(data,d){
 const hosts=cfg.sections(data,'dhcp','host'),rows=hosts.filter(r=>cfg.list(r.mac).some(m=>m.toLowerCase()===d.mac));
 const r=rows.length===1?rows[0]:null;
 const simple=r&&cfg.list(r.mac).length===1&&cfg.ip4(r.ip)!=null&&Object.keys(r).every(k=>k.startsWith('.')||['name','mac','ip','leasetime'].includes(k));
 return {row:r,conflict:rows.length>1||!!r&&!simple,ip:simple?r.ip:null};
}
function validLocal(ip,net){const n=cfg.ip4(ip);return net&&n!==null&&n>net.base&&n<net.last&&n!==net.a;}
function currentOwner(inventory,d,ip){if(!inventory?.ok||!inventory.complete)return false;const matched=inventory.devices.filter(x=>x.ips.includes(ip));return matched.length===1&&matched[0].key===d.key&&!matched[0].ambiguous;}
function leasePlan(data,d,ip,inventory){
 const net=localNet(data,d),l=lease(data,d);
 if(l.conflict||d.network!=='lan'||!validLocal(ip,net)||!currentOwner(inventory,d,ip))return null;
 const dhcp=cfg.unique(cfg.sections(data,'dhcp','dhcp').filter(r=>r.interface==='lan'));
 if(!dhcp||dhcp.ignore==='1'||['disabled','relay'].includes(dhcp.dhcpv4))return null;
 if(cfg.sections(data,'dhcp','host').some(r=>r!==l.row&&cfg.list(r.ip).includes(ip)))return null;
 if(inventory.devices.some(o=>o.key!==d.key&&o.ips.includes(ip)))return null;
 // Only a positively identified, still present terminal can be assigned.
 if(!inventory.devices.some(o=>o.key===d.key&&o.ips.some(a=>validLocal(a,net))))return null;
 const values={mac:l.row&&!Array.isArray(l.row.mac)?d.mac:[d.mac],ip};
 return l.row?[cfg.setOp('dhcp',l.row['.name'],l.row,values)].filter(Boolean):[cfg.addOp('dhcp','host',values)];
}
function staticMappings(data,d){
 const l=lease(data,d),ips=new Set(d.ips);if(l.ip)ips.add(l.ip);
 return cfg.sections(data,'firewall','redirect').filter(r=>ips.has(r.dest_ip)&&(!r.target||r.target==='DNAT')).map(r=>({name:r.name||r['.name'],section:r['.name'],proto:cfg.list(r.proto).join('/')||'TCP/UDP',outside:r.src_dport||'全部',inside:r.dest_port||r.src_dport||'全部',enabled:r.enabled!=='0',dmz:fw.isDmz(r),source:'config'}));
}
function dynamicMappings(reply,d){
 if(!Array.isArray(reply?.rules))return null;
 return reply.rules.filter(r=>d.ips.includes(r.intaddr)).map(r=>({name:r.descr||'UPnP / PCP',proto:r.proto||'—',outside:r.extport||'—',inside:r.intport||'—',enabled:true,source:'dynamic'}));
}
function forwardPlan(data,d,ip,proto,outside,inside,dynamic,inventory){
 const a=fw.range(String(outside)),b=fw.range(String(inside)),ports=fw.managementPorts(data.state.dropbear,data.state.uhttpd);
 const lan=cfg.unique(cfg.sections(data,'firewall','zone').filter(z=>z.name==='lan')),wan=cfg.unique(cfg.sections(data,'firewall','zone').filter(z=>z.name==='wan'));
 if(d.network!=='lan'||!a||!b||a[0]!==a[1]||b[0]!==b[1]||!['tcp','udp'].includes(proto)||!ports||ports.includes(a[0])||!lan||!wan||cfg.list(lan.network).join(',')!=='lan'||cfg.list(wan.network).some(n=>!['wan','wan6'].includes(n))||!cfg.list(wan.network).includes('wan')||cfg.list(lan.device).length||cfg.list(wan.device).length||wan.masq!=='1'||lease(data,d).ip!==ip||!validLocal(ip,localNet(data,d))||!currentOwner(inventory,d,ip)||!Array.isArray(dynamic?.rules))return null;
 if(cfg.sections(data,'firewall','include').some(r=>r.enabled!=='0'))return null;
 for(const r of cfg.sections(data,'firewall','redirect').filter(r=>r.enabled!=='0')){
  if(fw.isDmz(r))return null;
  if(!(r.src==='wan'||!r.src||r.src==='*'))continue;
  if(r.target&&r.target!=='DNAT'||r.family&&r.family!=='ipv4'&&r.family!=='any')return null;
  const p=fw.range(r.src_dport);if(!p||cfg.list(r.proto).some(x=>!['tcp','udp'].includes(x)))return null;
  if(a[0]>=p[0]&&a[0]<=p[1]&&(!cfg.list(r.proto).length||cfg.list(r.proto).includes(proto)))return null;
 }
 if(dynamic.rules.some(r=>String(r.proto).toLowerCase()===proto&&String(r.extport)===String(a[0])))return null;
 return [cfg.addOp('firewall','redirect',{name:'PonWrt terminal '+proto.toUpperCase()+' '+a[0],src:'wan',dest:'lan',target:'DNAT',family:'ipv4',proto:[proto],src_dport:String(a[0]),dest_ip:ip,dest_port:String(b[0]),enabled:'1',reflection:'0'})];
}
function hardwareFlows(ppe,devices){
 const out=[],byIP=new Map(),limited=!Array.isArray(ppe?.entries)||Number(ppe?.bound_count)>ppe.entries.filter(e=>e.state==='BND').length;
 if(limited&&(!Array.isArray(ppe?.entries)))return {flows:[],limited:true};
 for(const d of devices)for(const a of d.ips.filter(ip=>cfg.ip4(ip)!==null))byIP.set(a,byIP.has(a)?null:d.key);
 for(const e of ppe.entries){
  if(e.state!=='BND'||!/^IPv4 HNAPT$/.test(e.type)||!Number.isSafeInteger(e.bytes)||e.bytes<=0||typeof e.index!=='string')continue;
  const parse=s=>typeof s==='string'&&s.match(/^(\d+\.\d+\.\d+\.\d+):\d+->(\d+\.\d+\.\d+\.\d+):\d+$/);
  const a=parse(e.orig),b=parse(e.new_flow);if(!a||!b)continue;
  const up=byIP.get(a[1]),down=byIP.get(b[2]),id=['ppe',e.index,e.orig,e.new_flow,e.eth,e.type].join('|');
  if(up&&up!==down)out.push({device:up,key:id,up:e.bytes,down:null});
  if(down&&up!==down)out.push({device:down,key:id,up:null,down:e.bytes});
 }
 return {flows:out,limited};
}
function validCounter(n){return n===null||Number.isSafeInteger(n)&&n>=0;}
function counterMap(flows){
 const m=new Map(),dups=new Set();
 for(const r of flows||[]){
  if(!r||typeof r.key!=='string'||typeof r.device!=='string'||!validCounter(r.up)||!validCounter(r.down))continue;
  const k=r.device+'|'+r.key;if(m.has(k)){dups.add(k);continue;}m.set(k,r);
 }
 for(const k of dups)m.delete(k);return m;
}
// Only matched, non-decreasing observations add to totals. Never infer bytes
// for disappeared/new flows, missing directions, resets, or absent snapshots.
function sample(previous,inventory,ppe,now){
 const good=inventory?.ok&&Array.isArray(inventory.devices),hw=good?hardwareFlows(ppe,inventory.devices):{flows:[],limited:true};
 const current=good?counterMap([...(inventory.flows||[]),...hw.flows]):new Map(),totals=new Map(previous?.totals||[]),rates=new Map();
 const elapsed=previous&&now>previous.at?(now-previous.at)/1000:0,comparable=elapsed>0&&elapsed<=12&&previous.good&&good;
 if(comparable)for(const [k,r] of current){
  const old=previous.map.get(k);if(!old)continue;
  let t=totals.get(r.device)||{up:null,down:null},v=rates.get(r.device)||{up:null,down:null};
  for(const field of ['up','down'])if(r[field]!==null&&old[field]!==null&&r[field]>=old[field]){
   const delta=r[field]-old[field];v[field]=(v[field]??0)+delta/elapsed;t={...t,[field]:(t[field]??0)+delta};
  }
  totals.set(r.device,t);rates.set(r.device,v);
 }
 return {at:now,good,map:current,totals,rates,limited:!good||hw.limited||!inventory.flowComplete||inventory.sampleComplete===false,comparable};
}
return baseclass.extend({aliasConfig,key,cleanAlias,iconValid,profile,profilePlan,uplinkProfile,attachmentProfile,pathInfo,topologyPlan,lease,leasePlan,localNet,validLocal,currentOwner,staticMappings,dynamicMappings,forwardPlan,hardwareFlows,sample});
