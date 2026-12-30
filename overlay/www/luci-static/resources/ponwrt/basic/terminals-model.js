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
 const relevant=rows.filter(r=>!cfg.list(r.interface).length||cfg.list(r.interface).includes(d.network));
 const ips=[...new Set(relevant.map(r=>r.ip).filter(ip=>cfg.ip4(ip)!=null))],hostids=[...new Set(relevant.map(r=>cfg.hostId(r.hostid||'')).filter(Boolean))];
 const r=relevant.length===1?relevant[0]:null;
 return {row:r,conflict:relevant.length>1||rows.length>0&&!r||!!r&&!cfg.hostEditable(r),ip:ips.length===1?ips[0]:null,hostid:hostids.length===1?hostids[0]:null,ips,hostids};
}
function validLocal(ip,net){const n=cfg.ip4(ip);return net&&n!==null&&n>net.base&&n<net.last&&n!==net.a;}
function currentOwner(inventory,d,ip){if(!inventory?.ok||!inventory.complete)return false;const matched=inventory.devices.filter(x=>x.ips.includes(ip));return matched.length===1&&matched[0].key===d.key&&!matched[0].ambiguous;}
function ipv6Suffix(address){
 if(typeof address!=='string')return null;const s=address.split('/')[0].toLowerCase();
 if(!/^[a-f0-9:]+$/.test(s)||s.length>39||s.startsWith('fe80:')||s.startsWith('ff'))return null;
 const parts=s.split('::');if(parts.length>2)return null;const a=parts[0]?parts[0].split(':'):[],b=parts.length===2&&parts[1]?parts[1].split(':'):[];
 if([...a,...b].some(x=>!/^([0-9a-f]{1,4})$/.test(x))||parts.length===1&&a.length!==8||parts.length===2&&a.length+b.length>=8)return null;
 const all=[...a,...Array(8-a.length-b.length).fill('0'),...b];const first=parseInt(all[0],16);if((first&0xe000)!==0x2000&&(first&0xfe00)!==0xfc00)return null;
 return cfg.hostId(all.slice(4).map(x=>x.padStart(4,'0')).join(''));
}
// A display-only preview: retain the observed /64 prefix and replace the IID.
function previewIPv6(address,suffix){
 if(!ipv6Suffix(address))return address;
 const id=cfg.hostId(suffix);if(!id)return address;
 const raw=address.split('/')[0].toLowerCase(),parts=raw.split('::'),a=parts[0]?parts[0].split(':'):[],b=parts.length===2&&parts[1]?parts[1].split(':'):[];
 const words=[...a,...Array(8-a.length-b.length).fill('0'),...b].slice(0,4).concat(id.padStart(16,'0').match(/.{4}/g)).map(w=>parseInt(w,16).toString(16));
 let best=-1,len=0;
 for(let i=0;i<words.length;){if(words[i]!=='0'){i++;continue;}let j=i;while(words[j]==='0')j++;if(j-i>len){best=i;len=j-i;}i=j;}
 return len>=2?words.slice(0,best).join(':')+'::'+words.slice(best+len).join(':'):words.join(':');
}
function norm6(a){const id=ipv6Suffix(a);return id?previewIPv6(a,id):null;}
function dhcp6Addresses(d,leases,inventory,l){
 const rows=Array.isArray(leases?.dhcp6_leases)?leases.dhcp6_leases:[],addresses=new Set((d.ips||[]).map(norm6).filter(Boolean));
 const duid=v=>String(v||'').replaceAll(':','').split('%')[0].toLowerCase();
 const ownDuid=cfg.list(l?.row?.duid).length===1?duid(cfg.list(l.row.duid)[0]):'';
 const vals=r=>[r.ip6addr,r.ip6addrs,r.ipaddr,r.address].flat().map(norm6).filter(Boolean);
 const matching=rows.filter(r=>{
  const m=String(r.macaddr||'').toLowerCase();if(cfg.validMac(m))return m===d.mac;
  if(ownDuid&&duid(r.duid)===ownDuid)return true;
  return vals(r).some(a=>addresses.has(a)&&inventory?.ok&&inventory.complete&&inventory.devices.filter(o=>(o.ips||[]).some(x=>norm6(x)===a)).length===1&&inventory.devices.some(o=>o.key===d.key&&!o.ambiguous&&(o.ips||[]).some(x=>norm6(x)===a)));
 });
 return [...new Set(matching.flatMap(vals))];
}
function reservation(data,d,inventory,leases){
 const l=lease(data,d),net=localNet(data,d),dhcp=cfg.unique(cfg.sections(data,'dhcp','dhcp').filter(r=>r.interface==='lan'));
 const found=inventory?.ok&&inventory.complete&&inventory.devices.filter(x=>x.key===d.key&&x.mac===d.mac&&!x.ambiguous);
 const elsewhere=inventory?.ok&&inventory.complete&&inventory.devices.some(x=>x.mac===d.mac&&(x.key!==d.key||x.ambiguous));
 // A recorded graph node has a persisted MAC + interface identity; it
 // need not be online to reserve an unused address on that same LAN.
 const known=Array.isArray(found)&&(found.length===1||found.length===0&&d.historical===true&&!elsewhere);
 const canEdit=!!net&&d.network==='lan'&&cfg.validMac(d.mac)&&!!dhcp&&known&&!l.conflict;
 const assigned6=dhcp6Addresses(d,leases,inventory,l),ids=[...new Set(assigned6.map(ipv6Suffix).filter(Boolean))];
 const prefixes=[...new Set((inventory?.ok&&Array.isArray(inventory.lan6)?inventory.lan6:[]).map(a=>ipv6Suffix(a)?previewIPv6(a,'1'):null).filter(Boolean))];
 const unique6=a=>[...new Set(a.map(norm6).filter(Boolean))];
 return {...l,canEdit,can4:canEdit&&dhcp.ignore!=='1'&&!['disabled','relay'].includes(dhcp.dhcpv4),can6:canEdit,suggestion4:(Array.isArray(leases?.dhcp_leases)?leases.dhcp_leases:[]).find(r=>String(r.macaddr||'').toLowerCase()===d.mac&&validLocal(r.ipaddr,net))?.ipaddr||(d.ips||[]).find(a=>validLocal(a,net))||'',suggestion6:ids.length===1?ids[0]:'',public6:unique6((d.ips||[]).filter(a=>/^[23][0-9a-f]{3}:/i.test(a))),local6:unique6((d.ips||[]).filter(a=>/^f[cd][0-9a-f]{2}:/i.test(a))),assigned6,prefixes,dhcp6:!!dhcp&&dhcp.ignore!=='1'&&dhcp.dhcpv6==='server'&&dhcp.dhcpv6_na!=='0'};
}
function reservationPlan(data,d,values,inventory,leases){
 const l=reservation(data,d,inventory,leases),net=localNet(data,d),hs=cfg.sections(data,'dhcp','host');
 const ip=values.ip===undefined?l.ip||'':values.ip,hostid=values.hostid===undefined?l.hostid||'':cfg.hostId(values.hostid);
 if(hostid===null||typeof ip!=='string')return null;
 const change4=ip!==(l.ip||''),change6=hostid!==(l.hostid||'');
 if(!change4&&!change6)return [];
 if(!l.canEdit||change4&&ip&&!l.can4)return null;
 const updates={};
 if(change4){
  if(ip){
   if(!validLocal(ip,net)||hs.some(r=>r!==l.row&&cfg.list(r.ip).includes(ip)))return null;
   if(inventory.devices.some(o=>o.key!==d.key&&o.ips.includes(ip)))return null;
   const active=leases?.dhcp_leases;
   // For previously unobserved custom addresses, require the current lease inventory.
   if(!currentOwner(inventory,d,ip)&&!Array.isArray(active))return null;
   if(Array.isArray(active)&&active.some(r=>r.ipaddr===ip&&String(r.macaddr||'').toLowerCase()!==d.mac))return null;
  }
  updates.ip=ip||null;
 }
 if(change6){
  if(hostid){
   const lan=cfg.unique(cfg.sections(data,'network','interface').filter(x=>x['.name']==='lan'));
   const routerId=cfg.hostId(lan?.ip6ifaceid||'::1');
   if(hostid==='1'||hostid===routerId||cfg.list(lan?.ip6addr).some(a=>ipv6Suffix(a)===hostid)||hs.some(r=>r!==l.row&&cfg.hostId(r.hostid||'')===hostid))return null;
   if(inventory.devices.some(o=>o.key!==d.key&&(o.ips||[]).some(a=>ipv6Suffix(a)===hostid)))return null;
   // Do not overwrite DUID or interface constraints. MAC matching is native;
   // a client with a non-MAC DUID may require a verified DUID in Professional mode.
   if(l.dhcp6&&!Array.isArray(leases?.dhcp6_leases))return null;
   if(!l.row&&Array.isArray(leases?.dhcp6_leases)){
    const matching=leases.dhcp6_leases.filter(r=>String(r.macaddr||'').toLowerCase()===d.mac||[r.ip6addr,r.ip6addrs,r.ipaddr,r.address].flat().some(a=>typeof a==='string'&&(d.ips||[]).includes(a.split('/')[0])&&currentOwner(inventory,d,a.split('/')[0])));
    const duids=[...new Set(matching.map(r=>String(r.duid||'').replaceAll(':','').toLowerCase()).filter(v=>/^(?:[0-9a-f]{2}){2,128}$/.test(v)))];
    if(duids.length===1){if(hs.some(r=>r!==l.row&&cfg.list(r.duid).some(x=>x.replaceAll(':','').split('%')[0].toLowerCase()===duids[0])))return null;updates.duid=duids[0];}
   }
   if(Array.isArray(leases?.dhcp6_leases)&&leases.dhcp6_leases.some(r=>String(r.macaddr||'').toLowerCase()!==d.mac&&![r.ip6addr,r.ip6addrs,r.ipaddr,r.address].flat().some(a=>typeof a==='string'&&(d.ips||[]).includes(a.split('/')[0]))&&[r.ip6addr,r.ip6addrs,r.ipaddr,r.address].flat().some(a=>ipv6Suffix(a)===hostid)))return null;
  }
  updates.hostid=hostid||null;
 }
 if(l.row){
  if(!ip&&!hostid)return [cfg.hostClearOp(l.row,['ip','hostid'])].filter(Boolean);
  return [cfg.setOp('dhcp',l.row['.name'],l.row,updates)].filter(Boolean);
 }
 return [cfg.addOp('dhcp','host',{mac:[d.mac],...Object.fromEntries(Object.entries(updates).filter(([,v])=>v!==null))})];
}
function leasePlan(data,d,ip,inventory,leases){return reservationPlan(data,d,{ip},inventory,leases);}
function staticMappings(data,d){
 const l=lease(data,d),ips=new Set(d.ips);for(const ip of l.ips)ips.add(ip);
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
return baseclass.extend({aliasConfig,key,cleanAlias,iconValid,profile,profilePlan,uplinkProfile,attachmentProfile,pathInfo,topologyPlan,lease,leasePlan,reservation,reservationPlan,ipv6Suffix,previewIPv6,localNet,validLocal,currentOwner,staticMappings,dynamicMappings,forwardPlan,hardwareFlows,sample});
