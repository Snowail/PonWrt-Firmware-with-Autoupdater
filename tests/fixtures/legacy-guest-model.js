// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require ponwrt.basic.config as cfg';
const C=['network','dhcp','firewall','ponwrt_terminals'],N='guest_pw',B='br-pw-guest',I=B+'.30',V='30';
const names={bridge:'pw_guest_bridge',vlan:'pw_guest_vlan',iface:N,dhcp:'pw_guest_dhcp',zone:'pw_guest_zone',fwd:'pw_guest_wan',dns:'pw_guest_dns',dhcp4:'pw_guest_dhcp4',dhcp6:'pw_guest_dhcp6',ndp:'pw_guest_ndp',guard:'pw_guest_guard',meta:'pw_guest_port'};
const list=cfg.list,canon=cfg.canonical;
const one=(rows,id)=>rows.filter(r=>r['.name']===id).length===1?rows.find(r=>r['.name']===id):null;
const cfgRows=(data,c)=>data?.state?.[c]||[];
const section=(data,c,id)=>one(cfgRows(data,c),id);
const sorted=a=>[...a].sort();
const same=(a,b)=>canon(a)===canon(b);
const physical=n=>typeof n==='string'&&/^[a-zA-Z][a-zA-Z0-9_-]{0,14}$/.test(n)&&n!=='pon0'&&n!=='lo';
function exact(row,type,values){
 if(!row||row['.type']!==type)return false;
 const actual=Object.fromEntries(Object.entries(row).filter(([k])=>!k.startsWith('.')));
 return same(actual,values);
}
const guardSpec=['firewall',names.guard,'include',{type:'nftables',path:'/usr/share/ponwrt/guest-guard.nft',position:'table-pre'}];
function specs(ip,ports=[]){
 const n=N,dev={name:B,type:'bridge',bridge_empty:'1',vlan_filtering:'1',stp:'0',igmp_snooping:'0'},bv={device:B,vlan:V,local:'1'};
 if(ports.length){dev.ports=[...ports];bv.ports=ports.map(port=>port+':u*');}
 const r=(id,label,v)=>['firewall',id,'rule',{name:'PonWrt guest '+label,src:n,target:'ACCEPT',...v}];
 return [['network',names.bridge,'device',dev],['network',names.vlan,'bridge-vlan',bv],['network',names.iface,'interface',{device:I,proto:'static',ipaddr:ip,netmask:'255.255.255.0',ip6assign:'64'}],
  ['dhcp',names.dhcp,'dhcp',{interface:N,start:'100',limit:'150',leasetime:'4h',dhcpv4:'server',ra:'server',dhcpv6:'server',ra_slaac:'1'}],
  ['firewall',names.zone,'zone',{name:N,network:[N],input:'REJECT',output:'ACCEPT',forward:'REJECT'}],['firewall',names.fwd,'forwarding',{src:N,dest:'wan'}],
  r(names.dns,'DNS',{proto:['tcp','udp'],dest_port:'53'}),r(names.dhcp4,'DHCPv4',{family:'ipv4',proto:['udp'],src_port:'68',dest_port:'67'}),r(names.dhcp6,'DHCPv6',{family:'ipv6',proto:['udp'],src_port:'546',dest_port:'547'}),r(names.ndp,'IPv6 neighbor discovery',{family:'ipv6',proto:['icmp'],icmp_type:['router-solicitation','neighbour-solicitation','neighbour-advertisement']}),guardSpec];
}
function available(data){return C.every(c=>Array.isArray(data?.state?.[c]));}
function net4(s,mask){
 if(typeof s!=='string')return null;const p=s.split('/');if(p.length>2)return null;
 const i=cfg.ip4(p[0]),b=p.length===2?Number(p[1]):mask;if(i===null||!Number.isInteger(b)||b<0||b>32)return null;
 const size=2**(32-b),base=Math.floor(i/size)*size;return {base,last:base+size-1};
}
function overlap(a,b){return a&&b&&a.base<=b.last&&b.base<=a.last;}
function candidate(data,live){
 if(!available(data)||!live?.ok||!live.complete||!Array.isArray(live.used4))return null;
 const used=live.used4.map(v=>net4(v,32));if(used.some(a=>!a))return null;
 for(const r of cfgRows(data,'network').filter(r=>r['.type']==='interface'&&r.proto==='static')){
  for(const ip of list(r.ipaddr)){
   const a=net4(ip,cfg.prefix(r.netmask));if(!a)return null;used.push(a);
  }
 }
 for(const r of cfgRows(data,'network').filter(r=>['route','route4'].includes(r['.type']))){
  if(!r.target||r.target==='0.0.0.0'||r.target==='0.0.0.0/0')continue;
  const a=net4(r.target,cfg.prefix(r.netmask));if(!a)return null;used.push(a);
 }
 for(const ip of ['192.168.30.1','192.168.253.1','10.253.30.1','172.30.253.1']){
  const n=net4(ip,24);if(!used.some(x=>overlap(x,n)))return ip;
 }
 return null;
}
function hasRef(v,needle){return list(v).some(x=>typeof x==='string'&&(x===needle||x.startsWith(needle+'.')||x.startsWith(needle+':')||x==='@'+needle));}
function owned(data,conf,r){
 const id=r['.name'];return specs('192.168.30.1').some(([c,n])=>c===conf&&n===id);
}
function stockICMP(r){const allowed=['echo-request','echo-reply','destination-unreachable','packet-too-big','time-exceeded','bad-header','unknown-header-type'];return r['.type']==='rule'&&r.src==='wan'&&r.dest==='*'&&r.target==='ACCEPT'&&r.family==='ipv6'&&list(r.proto).join()==='icmp'&&list(r.icmp_type).length>0&&list(r.icmp_type).every(v=>allowed.includes(v));}
function knownInclude(r){
 if(r['.type']!=='include')return false;
 const vals=Object.fromEntries(Object.entries(r).filter(([k])=>!k.startsWith('.')));
 if(vals.enabled==='1')delete vals.enabled;
 const id=r['.name'];
 if(['openclash','LUCKY_go'].includes(id)){
  const path=id==='openclash'?'/var/etc/openclash.include':'/var/etc/LUCKY.include';
  if(vals.fw4_compatible==='1')delete vals.fw4_compatible;
  return same(vals,{type:'script',path});
 }
 const chain={zerotier_input:'input',zerotier_srcnat:'srcnat',zerotier_forward:'forward'}[id];
 return !!chain&&same(vals,{type:'nftables',path:'/var/run/zerotier-one/_fw4/'+chain+'.nft',position:'chain-pre',chain});
}
function compat(data,live){
 const enabled=cfgRows(data,'firewall').filter(r=>r['.type']==='include'&&r.enabled!=='0');
 return !enabled.some(r=>knownInclude(r)&&['openclash','LUCKY_go'].includes(r['.name']))||live?.legacyIncludesAbsent===true;
}
function conflicts(data,installed){
 const nr=cfgRows(data,'network'),dr=cfgRows(data,'dhcp'),fr=cfgRows(data,'firewall');
 if(nr.some(r=>!owned(data,'network',r)&&(['interface','device','bridge-vlan'].includes(r['.type']))&&(r.name===B||r['.name']===N||hasRef(r.device,B)||hasRef(r.ifname,B)||hasRef(r.ports,B)||hasRef(r.device,N)||hasRef(r.ifname,N))))return true;
 if(dr.some(r=>!owned(data,'dhcp',r)&&r['.type']==='dhcp'&&r.interface===N))return true;
 if(fr.some(r=>!owned(data,'firewall',r)&&r.enabled!=='0'&&((r['.type']==='zone'&&(r.name===N||(list(r.network).includes(N)||list(r.network).includes('*'))||list(r.device).some(v=>v==='*'||v.includes('*')||v.includes('+')||v===B||v===I)))||(['rule','redirect','forwarding'].includes(r['.type'])&&(r.src===N||r.dest===N||r.src==='*'||r.dest==='*'&&!stockICMP(r)||r['.type']==='forwarding'&&(!r.src||!r.dest)))||r['.type']==='include'&&!knownInclude(r))))return true;
 // Preserve native WAN policy, require a uniquely defined ordinary WAN zone.
 const wan=cfg.unique(fr.filter(r=>r['.type']==='zone'&&r.name==='wan'));
 const def=cfg.unique(fr.filter(r=>r['.type']==='defaults'));if(!wan||!list(wan.network).includes('wan')||!def||!['REJECT','DROP'].includes(def.input)||!['REJECT','DROP'].includes(def.forward))return true;
 const dns=dr.filter(r=>r['.type']==='dnsmasq');
 if(dns.length!==1||list(dns[0].notinterface).includes(N)||list(dns[0].notinterface).includes(I))return true;
 if(installed&&list(dns[0].interface).length&&!list(dns[0].interface).includes(N))return true;
 return false;
}
function configState(data){
 if(!available(data))return {kind:'unknown'};
 const all=specs('192.168.30.1'),guard=section(data,'firewall',names.guard),required=guard?all:all.filter(([,id])=>id!==names.guard),present=all.filter(([c,n])=>section(data,c,n)),meta=section(data,'ponwrt_terminals',names.meta);
 // Duplicate IDs, partially owned templates and hand-edited fields fail closed.
 if(!present.length&&!meta)return conflicts(data,false)?{kind:'custom'}:{kind:'absent'};
 if(present.length!==required.length)return {kind:'custom'};
 const iface=section(data,'network',N),ip=iface.ipaddr,net=net4(ip,24);
 if(typeof ip!=='string'||cfg.ip4(ip)===null||!net||cfg.ip4(ip)!==net.base+1)return {kind:'custom'};
 let ports=[];
 if(meta){
  ports=list(meta.ports);const origin=list(meta.original_ports);
  const vals={ports,original_ports:origin,original_style:meta.original_style,lan_section:meta.lan_section};
  if(!ports.length||ports.length>=origin.length||ports.some(p=>!physical(p)||!origin.includes(p))||new Set(ports).size!==ports.length||origin.length<2||origin.some(p=>!physical(p))||new Set(origin).size!==origin.length||!['list','string'].includes(meta.original_style)||!/^[-A-Za-z0-9_]+$/.test(meta.lan_section||'')||!exact(meta,'guest_port',vals)||!same(ports,origin.filter(p=>ports.includes(p))))return {kind:'custom'};
 }
 if(!specs(ip,ports).filter(([,id])=>guard||id!==names.guard).every(([c,id,t,v])=>exact(section(data,c,id),t,v))||conflicts(data,true))return {kind:'custom'};
 return {kind:ports.length?'assigned':'ready',ip,ports,meta,guard:!!guard};
}
function baseLan(data,live){
 if(!live?.ok||!live.complete||!live.lan?.present||live.lan.vlan!=='0'||!Array.isArray(live.lan.members)||!Array.isArray(live.ports))return null;
 const n=cfgRows(data,'network'),br=cfg.unique(n.filter(r=>r['.type']==='device'&&r.name==='br-lan')),lan=cfg.unique(n.filter(r=>r['.type']==='interface'&&r['.name']==='lan'));
 if(!br||!lan||lan.device!=='br-lan'||lan.proto!=='static'||lan.disabled==='1'||lan.ifname||br.type!=='bridge'||br.vlan_filtering==='1'||n.some(r=>r['.type']==='bridge-vlan'&&r.device==='br-lan'))return null;
 const members=list(br.ports),phys=new Map(live.ports.map(p=>[p.name,p]));
 if(members.length<1||members.length>16||new Set(members).size!==members.length||members.some(n=>!physical(n)||!phys.get(n)?.lan)||!same(sorted(members),sorted(live.lan.members)))return null;
 const li=live.interfaces?.filter(i=>i.name==='lan');
 if(li?.length!==1||li[0].up!==true||li[0].device!=='br-lan')return null;
 return {br,members,phys};
}
function portRefs(data,port,br){
 return cfgRows(data,'firewall').some(r=>r.enabled!=='0'&&hasRef(r.device,port))||cfgRows(data,'network').some(r=>r!==br&&!(r['.name']===names.bridge||r['.name']===names.vlan)&&(['interface','device','bridge-vlan'].includes(r['.type']))&&(hasRef(r.device,port)||hasRef(r.ifname,port)||hasRef(r.ports,port)||r.name===port&&r['.type']==='device'&&r.type&&r.type!=='ethernet'&&r.type!=='none'));
}
function eligiblePorts(data,live,inventory){
 const b=baseLan(data,live),st=configState(data);
 if(!b||!inventory?.ok||!inventory.complete||!['absent','ready','assigned'].includes(st.kind)||!compat(data,live))return [];
 if(st.kind==='assigned'&&(b.br['.name']!==st.meta.lan_section||!same(b.members,list(st.meta.original_ports).filter(n=>!st.ports.includes(n)))||!guestRuntime(st,live)))return [];
 return b.members.filter(n=>{
  const p=b.phys.get(n);return p?.admin==='1'&&['0','1'].includes(p.carrier)&&!portRefs(data,n,b.br)&&b.members.some(v=>v!==n&&b.phys.get(v)?.carrier==='1'&&b.phys.get(v)?.admin==='1');
 });
}
function guestRuntime(st,live){
 return live.guest?.present===true&&live.guest.vlan==='1'&&same(sorted(live.guest.members||[]),sorted(st.ports||[]))&&(st.ports||[]).every(n=>live.access?.[n]===true);
}
function dnsOp(data){
 const d=cfg.unique(cfgRows(data,'dhcp').filter(r=>r['.type']==='dnsmasq'));
 if(!d||!list(d.interface).length||list(d.interface).includes(N))return null;
 return cfg.setOp('dhcp',d['.name'],d,{interface:[...list(d.interface),N]});
}
function provision(data,live,inventory,request){
 const st=configState(data);
 if(!['absent','ready','assigned'].includes(st.kind)||!live?.ok||!live.complete||!baseLan(data,live)||!compat(data,live))return null;
 const ip=st.ip||candidate(data,live);if(!ip)return null;
 const port=request?.port||null;
 if(!port&&st.kind!=='absent')return null;
 const b=baseLan(data,live),p=port?b.phys.get(port):null;
 if(port&&(!p||!eligiblePorts(data,live,inventory).includes(port)))return null;
 if(st.kind==='absent'&&live.guest?.present||st.kind!=='absent'&&(!guestRuntime(st,live)||(st.guard?live.firewall!==true:live.firewallLegacy!==true)||live.dns!==true||live.dhcp6!==true))return null;
 const origin=st.meta?list(st.meta.original_ports):b.members,prior=st.ports||[],next=origin.filter(n=>prior.includes(n)||n===port);
 const ops=st.kind==='absent'?specs(ip,next).map(([c,id,t,v])=>cfg.addOp(c,t,v,id)):[];
 if(st.kind!=='absent'&&!st.guard)ops.push(cfg.addOp(guardSpec[0],guardSpec[2],guardSpec[3],guardSpec[1]));
 if(st.kind==='absent'){const dns=dnsOp(data);if(dns)ops.push(dns);}
 if(port){
  const style=st.meta?.original_style||(Array.isArray(b.br.ports)?'list':'string'),remain=origin.filter(n=>!next.includes(n));
  ops.push(cfg.setOp('network',b.br['.name'],b.br,{ports:style==='list'?remain:remain.join(' ')}));
  if(st.kind!=='absent'){
   ops.push(cfg.setOp('network',names.bridge,section(data,'network',names.bridge),{ports:next}));
   ops.push(cfg.setOp('network',names.vlan,section(data,'network',names.vlan),{ports:next.map(n=>n+':u*')}));
  }
  const meta={ports:next,original_ports:origin,original_style:style,lan_section:b.br['.name']};
  ops.push(st.meta?cfg.setOp('ponwrt_terminals',names.meta,st.meta,meta):cfg.addOp('ponwrt_terminals','guest_port',meta,names.meta));
 }
 return {kind:port?'assign':'template',port,ip,guestPorts:next,ifindex:p?.ifindex||null,ops:ops.filter(Boolean)};
}
function restore(data,live,inventory,port){
 const s=configState(data);
 if(s.kind!=='assigned'||!s.ports.includes(port)||!live?.ok||!live.complete||!live.guest?.present||live.guest.vlan!=='1'||!same(sorted(live.guest.members||[]),sorted(s.ports))||!inventory?.ok||!inventory.complete)return null;
 const b=baseLan(data,live),p=b?.phys.get(port);
 if(!b||!p||!p.guest||p.lan||p.admin!=='1'||b.br['.name']!==s.meta.lan_section||!same(b.members,list(s.meta.original_ports).filter(x=>!s.ports.includes(x)))||!b.members.some(v=>b.phys.get(v)?.carrier==='1'&&b.phys.get(v)?.admin==='1')||portRefs(data,port,b.br))return null;
 const old=list(s.meta.original_ports),next=s.ports.filter(n=>n!==port),remaining=old.filter(n=>!next.includes(n)),ops=[cfg.setOp('network',b.br['.name'],b.br,{ports:s.meta.original_style==='list'?remaining:remaining.join(' ')}),cfg.setOp('network',names.bridge,section(data,'network',names.bridge),{ports:next.length?next:null}),cfg.setOp('network',names.vlan,section(data,'network',names.vlan),{ports:next.length?next.map(n=>n+':u*'):null}),next.length?cfg.setOp('ponwrt_terminals',names.meta,s.meta,{ports:next}):cfg.removeOp('ponwrt_terminals',names.meta)];
 return {kind:'restore',port,ip:s.ip,guestPorts:next,ifindex:p.ifindex,ops:ops.filter(Boolean)};
}
function verified(plan,live){
 if(!live?.ok||!live.complete||!live.lan?.present||live.lan.vlan!=='0'||!live.ports?.some(p=>p.lan&&p.carrier==='1'&&p.admin==='1'))return false;
 // A restore must recover trusted membership even if the guest service
 // was degraded; moving a port out cannot introduce guest exposure.
 if(plan.kind==='restore'){
  const p=live.ports?.find(p=>p.name===plan.port);
  return !!p&&p.ifindex===plan.ifindex&&p.lan&&!p.guest&&live.guest?.present===true&&same(sorted(live.guest.members||[]),sorted(plan.guestPorts));
 }
 if(!guestRuntime({ports:plan.guestPorts},live)||live.firewall!==true||live.dns!==true||live.dhcp6!==true)return false;
 const iface=live.interfaces?.filter(i=>i.name===N);
 if(iface?.length!==1||iface[0].device!==I||!iface[0].up||!list(iface[0].ipv4).includes(plan.ip+'/24'))return false;
 if(plan.kind==='template')return !live.guest.members.length;
 const p=live.ports?.find(p=>p.name===plan.port);if(!p||p.ifindex!==plan.ifindex)return false;
 if(plan.kind==='assign')return p.guest&&!p.lan;
 return false;
}
return baseclass.extend({configs:C,network:N,bridge:B,device:I,vlan:V,names,specs,configState,candidate,baseLan,eligiblePorts,guestRuntime,provision,restore,verified,knownInclude});
