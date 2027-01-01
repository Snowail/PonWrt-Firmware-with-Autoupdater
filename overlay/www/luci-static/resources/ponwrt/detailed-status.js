// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require rpc';
'require uci';
'require dom';
'require ponwrt.network-page as net';
'require ponwrt.icons as icons';
'require ponwrt.basic.config as cfg';
'require ponwrt.basic.terminals-model as model';
'require ponwrt.basic.topology-model as topologyModel';
'require ponwrt.topology-editor as topologyEditor';
'require ponwrt.switch-status as switchStatus';
'require ponwrt.traffic-sampler as traffic';
const tr=net.tr, dash='—', text=v=>document.createTextNode(v===null||v===undefined||v===''?dash:String(v));
const hintsRPC=rpc.declare({object:'luci-rpc',method:'getHostHints',reject:true});
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const arr=x=>Array.isArray(x)?x:[], obj=x=>x&&typeof x==='object'&&!Array.isArray(x)?x:{};
const nm=x=>typeof x==='number'&&Number.isFinite(x)&&x>=0;
const list=x=>Array.isArray(x)?x.filter(y=>typeof y==='string'&&y!==''):[];
const asNumber=x=>(typeof x==='string'&&/^\d+$/.test(x)||typeof x==='number')?Number(x):null;
const duration=x=>nm(x)?'%t'.format(x):dash;
function bytes(x){if(!nm(x))return dash;const units=['B','KiB','MiB','GiB','TiB','PiB'];let n=x,i=0;while(n>=1024&&i<units.length-1){n/=1024;i++;}return (i?n.toFixed(2):String(Math.round(n)))+' '+units[i];}
function tile(i,l,v,wide=false){return E('div',{class:'pg-metric-tile pg-status-tile'+(wide?' pg-status-wide':'')},[icons.node(i),E('div',{class:'pg-metric-content'},[E('span',{class:'pg-metric-label'},l),E('strong',{},text(v))])]);}
function meter(i,l,v,max,unit=true){const known=nm(v)&&nm(max)&&max>0&&v<=max,rate=known?100*v/max:null;return E('div',{class:'pg-health-row with-meter'},[
 E('span',{class:'pg-health-label'},[icons.node(i),E('span',{},text(l))]),
 E('strong',{title:known?Math.round(rate)+'%':dash},text(known?(unit?bytes(v)+' / '+bytes(max):v+' / '+max)+' · '+Math.round(rate)+'%':dash)),
 E('div',{class:'pg-health-bar','aria-hidden':'true','data-unknown':String(!known)},E('b',{style:'width:'+(known?rate:0)+'%'}))
]);}
function system(data){
 const [board,info,bench,cpu,usage,temp,luci]=arr(data).map(x=>x??{}),b=obj(board),s=obj(info),r=obj(b.release);
 const version=[r.description, [luci?.branch,luci?.revision].filter(Boolean).join(' ')].filter(Boolean).join(' / ');
 const load=arr(s.load);return E('div',{class:'pg-status-metrics'},[
 tile('router',tr('主机名','Hostname'),b.hostname),tile('clock',tr('运行时间','Uptime'),duration(s.uptime)),
 tile('devices',tr('设备型号','Model'),b.model,true),
 tile('chip',tr('架构','Architecture'),b.system,true),
 tile('box',tr('目标平台','Target Platform'),r.target),tile('chip',tr('内核版本','Kernel Version'),b.kernel),
 tile('log',tr('固件版本','Firmware Version'),version,true),
 tile('activity',tr('平均负载','Load Average'),load.length===3&&load.every(nm)?load.map(v=>(v/65535).toFixed(2)).join(' · '):null),
 tile('chip',tr('CPU 使用率','CPU usage (%)'),nm(usage?.cpuusage)?usage.cpuusage+'%':usage?.cpuusage)
 ].filter(Boolean));
}
function memory(info){
 const mem=obj(info?.memory),swap=obj(info?.swap),avail=nm(mem.available)?mem.available:nm(mem.free)&&nm(mem.buffered)?mem.free+mem.buffered:null;
 const used=nm(mem.total)&&nm(mem.free)?mem.total-mem.free:null;
 return E('div',{class:'pg-home pg-status-health'},[
 meter('chip',tr('可用内存','Total Available'),avail,mem.total),meter('chip',tr('已用内存','Used'),used,mem.total),
 nm(mem.buffered)?meter('box',tr('缓冲','Buffered'),mem.buffered,mem.total):null,
 nm(mem.cached)?meter('box',tr('缓存','Cached'),mem.cached,mem.total):null,
 swap.total>0?meter('nas',tr('可用 Swap','Swap free'),swap.free,swap.total):null
 ].filter(Boolean));
}
function storage(data){
 const info=obj(data?.[0]),mounts=arr(data?.[1]),root=obj(info.root),tmp=obj(info.tmp),k=x=>nm(x)?x*1024:null;
 const rows=[meter('nas',tr('磁盘空间','Disk space'),k(root.used),k(root.total)),meter('box',tr('临时空间','Temp space'),k(tmp.used),k(tmp.total))];
 const seen=new Set();
 for(const m of mounts){if(!m||typeof m.mount!=='string'||['/rom','/tmp','/dev','/overlay','/'].includes(m.mount))continue;
  const label=(m.device||dash)+' ('+m.mount+')';if(seen.has(label))continue;seen.add(label);rows.push(meter('nas',label,nm(m.size)&&nm(m.free)?m.size-m.free:null,m.size));}
 return E('div',{class:'pg-home pg-status-health'},rows);
}
function call(n,method){try{return typeof n?.[method]==='function'?n[method]():null;}catch(e){return null;}}
function field(i,label,value){return E('div',{class:'pg-status-field'},[icons.node(i),E('span',{},label),E('div',{},Array.isArray(value)?value.length?value.map(v=>E('span',{},text(v))):text(null):text(value))]);}
// Link-layer data from the observed netifd device, not a PPP tunnel.
function ethernetAccess(dev){
 const name=call(dev,'getName'),kind=call(dev,'getType'),mac=call(dev,'getMAC');
 if(!name||dev?._devstate?.('type')!==1||!['ethernet','vlan','switch','bridge','wifi'].includes(kind)||typeof mac!=='string'||!/^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(mac)||/^00:00:00:00:00:00$/i.test(mac)||(parseInt(mac.slice(0,2),16)&1))return null;
 return {name,mac};
}
function accessLink(ifc,peers){
 const l2=call(ifc,'getL2Device'),l3=call(ifc,'getL3Device'),own=ethernetAccess(l2)||ethernetAccess(l3);
 if(own)return own;
 // Dynamic DHCPv6 over PPP shares the *same observed* L3 device as its
 // parent. Only inherit from an unambiguous PPPoE WAN on that exact link.
 const link=call(l3,'getName');
 if(!link||call(ifc,'getProtocol')!=='dhcpv6')return null;
 const matches=peers.filter(p=>call(p,'getProtocol')==='pppoe'&&call(call(p,'getL3Device'),'getName')===link).map(p=>ethernetAccess(call(p,'getL2Device'))).filter(Boolean);
 const keys=new Set(matches.map(p=>p.name+'/'+p.mac));
 return keys.size===1?matches[0]:null;
}
function wanCard(ifc,v6,peers){
 const dev=call(ifc,'getL3Device'),proto=call(ifc,'getProtocol'),up=!!dev&&proto!=='none'&&call(ifc,'isUp')===true,
 name=call(ifc,'getName'),addr=list(call(ifc,v6?'getIP6Addrs':'getIPAddrs')),dns=list(call(ifc,v6?'getDNS6Addrs':'getDNSAddrs')),expiry=call(ifc,'getExpiry'),uptime=call(ifc,'getUptime');
 const pd=v6?list(call(ifc,'getIP6Prefixes')):[],device=call(dev,'getName')||dev?.device;
 const desc=call(ifc,'getI18n'),access=accessLink(ifc,peers);
 const fields=[field('link',tr('协议','Protocol'),desc&&desc!==_('Unknown')?desc:proto),field('network',tr('地址','Address'),addr.length?addr:null),
 v6?field('route',tr('已委派前缀','Prefix Delegated'),pd.length?pd:null):null,
 field('route',tr('网关','Gateway'),call(ifc,v6?'getGateway6Addr':'getGatewayAddr')),
 field('cloud','DNS',dns.length?dns:null),(v6&&proto==='dhcpv6'||!v6&&proto==='dhcp'&&nm(expiry))?field('clock',tr('租期剩余','Expires'),duration(expiry)):null,field('clock',tr('已连接','Connected'),duration(uptime)),
 field('ethernet',tr('设备','Device'),call(dev,'getI18n')||device),access&&access.name!==device?field('ethernet',tr('接入设备','Access device'),access.name):null,access?field('shield',tr('接入 MAC 地址','Access MAC address'),access.mac):null];
 return E('article',{class:'pg-status-upstream','data-family':v6?'ipv6':'ipv4'},[E('div',{class:'pg-status-upstream-head'},[icons.node('cloud'),E('strong',{},(v6?tr('IPv6 上游','IPv6 Upstream'):tr('IPv4 上游','IPv4 Upstream'))+(name?' · '+name:'')),net.badge(up?tr('在线','Online'):tr('未连接','Not connected'),up?'ok':'neutral')]),...fields.filter(Boolean)]);
}
function network(data){
 const [ct,max,wans,wan6s,stats,users]=arr(data),v=asNumber(ct),m=asNumber(max);
 const peers=arr(wans),cards=[...peers.map(i=>wanCard(i,false,peers)),...arr(wan6s).map(i=>wanCard(i,true,peers))];
 const unknown=(v6)=>E('div',{class:'pg-status-upstream','data-family':v6?'ipv6':'ipv4'},[E('div',{class:'pg-status-upstream-head'},[icons.node('cloud'),E('strong',{},v6?tr('IPv6 上游','IPv6 Upstream'):tr('IPv4 上游','IPv4 Upstream')),net.badge(tr('未检测到','Not detected'),'neutral')])]);
 if(!arr(wans).length)cards.push(unknown(false));if(!arr(wan6s).length)cards.push(unknown(true));
 return E('div',{class:'pg-status-network'},[E('div',{class:'pg-status-upstream-grid'},cards),E('div',{class:'pg-home pg-status-health'},[meter('link',tr('活动连接','Active Connections'),v,m,false),E('div',{class:'pg-health-row'},[E('span',{class:'pg-health-label'},[icons.node('devices'),tr('在线用户','Online Users')]),E('strong',{},text(users?.onlineusers))])])]);
}
function dhcp6Stats(data){
 const [, , ,interfaces,stats]=arr(data),rows=[],seen=new Set();
 for(const i of arr(interfaces)){
  if(call(i,'getProtocol')!=='dhcpv6')continue;
  const dev=call(call(i,'getL3Device'),'getName');if(!dev||seen.has(dev))continue;seen.add(dev);
  for(const [k,v] of Object.entries(obj(stats?.result?.[dev]))){
   if(nm(v)||typeof v==='string'&&/^\d+$/.test(v))rows.push([dev,String(k),String(v)]);
  }
 }
 return rows.length?compactTable([tr('接口','Interface'),tr('统计项','Counter'),tr('数据包','Packets')],rows,''):null;
}
// Use native lease and UPnP renderers so existing create/delete event
// handlers, native validation and permission enforcement are retained. Move
// the same table DOM into the compact responsive layout, never recreate actions.
// Native UPnP's host hint is a display string entering cbi_update_table's
// HTML cell path. Escape it and every other unescaped display-only field before
// invoking that native renderer, keeping the opaque delete token unchanged.
function nativeData(id,data){
 if(id!=='80_upnp'||!Array.isArray(data)||!Array.isArray(data[0]?.rules))return data;
 const escape=v=>typeof v==='string'?'%h'.format(v):v;
 return [{...data[0],rules:data[0].rules.filter(x=>x&&typeof x==='object').map(r=>({...r,host_hint:escape(r.host_hint),intaddr:escape(r.intaddr),intport:escape(r.intport),extport:escape(r.extport),proto:escape(r.proto)}))},...data.slice(1)];
}
function compactNative(content,allow){
 const root=E('div',{class:'pcn-page pg-status-tables'},content);
 for(const table of root.querySelectorAll('table')){
  table.classList.add('pcn-table','pg-status-table');
  const header=table.querySelector('tr');if(!header||!header.querySelector('th'))continue;
  const labels=Array.from(header.children).map(x=>x.textContent.trim());
  if(!allow&&header.lastElementChild?.classList.contains('cbi-section-actions')){for(const r of Array.from(table.querySelectorAll('tr')))if(r.children.length===labels.length)r.lastElementChild.remove();labels.pop();}
  if(!allow)for(const b of table.querySelectorAll('button'))b.remove();
  const head=table.createTHead();head.append(header);
  for(const r of table.querySelectorAll('tr')){if(r===header)continue;for(const [i,cell] of Array.from(r.children).entries())if(cell.tagName==='TD'&&cell.colSpan===1)cell.dataset.label=labels[i]||'';}
 }
 return root;
}
function compactTable(labels,rows,empty){
 const head=E('thead',{},E('tr',{},labels.map(x=>E('th',{scope:'col'},x)))),body=E('tbody',{},rows.length?rows.map(row=>E('tr',{},row.map((x,i)=>E('td',{'data-label':labels[i]||''},text(x))))):[E('tr',{},E('td',{colspan:labels.length},empty))]);
 return E('div',{class:'pcn-page pg-status-tables'},E('table',{class:'table pcn-table pg-status-table'},[head,body]));
}
function ddns(data){
 return compactTable([tr('配置','Configuration'),tr('下次更新','Next Update'),tr('查询主机名','Lookup Hostname'),tr('已注册 IP','Registered IP'),tr('网络','Network')],Object.entries(obj(data?.[0])).map(([name,s])=>{
  const get=k=>{try{return uci.get('ddns',name,k);}catch(e){return null;}};
  return [name,s?.next_update||tr('未知','Unknown'),get('lookup_host'),s?.ip||tr('无数据','No Data'),(get('use_ipv6')==='1'?'IPv6':'IPv4')+' / '+(get('interface')||dash)];
 }),tr('没有已配置服务。','There is no service configured.'));
}
// Native port details are supplemental only: present actual PoE metrics and
// explicitly configured bridge VLAN memberships, never duplicate physical cards.
function portExtras(data){
 const poe=obj(data?.[5]),rows=[];
 for(const [name,pse] of Object.entries(poe)){
  const p=obj(pse),state=p['c33-power-status']||p['podl-power-status'];
  if(!state)continue;
  const power=p['c33-actual-power'],limit=p['c33-available-power-limit'];
  rows.push([name,tr('PoE 状态','PoE status'),String(state)+(nm(power)?' · '+(power/1000).toFixed(1)+' W':'')+(nm(limit)?' / '+(limit/1000).toFixed(1)+' W':'')]);
 }
 for(const row of uci.sections('network','bridge-vlan')){
  if(!row.device||!/^\d{1,4}$/.test(row.vlan)||Number(row.vlan)>4095)continue;
  const members=Array.isArray(row.ports)?row.ports:typeof row.ports==='string'?row.ports.split(/\s+/):[];
  if(!members.length)continue;
  rows.push([row.device,tr('VLAN','VLAN')+' '+row.vlan,members.join(' · ')]);
 }
 return rows.length?E('div',{class:'pg-status-port-extra'},[E('strong',{},tr('VLAN / PoE','VLAN / PoE')),compactTable([tr('设备','Device'),tr('类型','Type'),tr('详情','Details')],rows,'')]):null;
}
function createTopology(){
 let aliases={state:{ponwrt_terminals:[]}},hints={},trafficObservation=null,ports=null,metaAt=0;
 const safeName=h=>typeof h==='string'&&h.length<=128&&!/[\u0000-\u001f\u007f<>]/.test(h)?h:'';
 function profile(d){const p=model.profile(aliases,d);if(!p.row&&!p.conflict){const other=cfg.sections(aliases,model.aliasConfig,'terminal').filter(x=>x.mac===d.mac);if(other.length===1){if(model.cleanAlias(other[0].alias))p.alias=other[0].alias;if(model.iconValid(other[0].icon)){p.icon=other[0].icon;p.iconExplicit=true;}else if(other[0].icon==='auto')p.iconAuto=true;}}
  if(!p.iconExplicit&&!p.iconAuto&&!p.conflict)try{const old=localStorage.getItem('ponwrt.client-icon.'+d.mac);if(model.iconValid(old)){p.icon=old;p.iconExplicit=true;}}catch(e){}
  if(!p.iconExplicit&&!p.conflict)p.icon=d.infrastructure&&['switch','ap','router'].includes(d.uplink?.kind)?d.uplink.kind:icons.infer(p.alias,safeName(hints[d.mac]?.name),d.uplink?.name,d.name,d.model);return p;}
 const label=d=>profile(d).alias||(d.infrastructure?safeName(d.uplink?.name):'')||safeName(hints[d.mac]?.name)||d.mac;
 const graph=topologyEditor.create({readOnly:true,canWrite:()=>false,legacyUplink:p=>model.uplinkProfile(aliases,p),legacyAttachment:(d,p)=>model.attachmentProfile(aliases,d,p),profile,activity:d=>{const r=traffic.topologyRate(trafficObservation,d);return !!(r&&(r.up>0||r.down>0));},rate:d=>d&&traffic.topologyRate(trafficObservation,d)});
 // The shared component renders a dedicated read-only diagram, with zoom only.
 graph.node.classList.add('pg-status-topology');
 const status=E('span',{class:'pg-muted pg-status-topology-count','aria-live':'polite'});
 // Move the intact shared toolbar into the existing section header. Its
 // callbacks and responsive zoom visibility remain owned by the graph.
 const toolbar=graph.node.querySelector('.pg-graph-actions');
 const root=net.section('network',tr('网络拓扑','Network topology'),null,[graph.node],toolbar);
 root.classList.add('pg-status-topology-section');
 root.querySelector('.pg-section-head>div:first-child').append(status);
 async function update(w){
  const meta=Date.now()-metaAt>=20000||!metaAt;
  const [observation,h]=await Promise.all([traffic.terminals(),meta?hintsRPC().catch(()=>null):Promise.resolve(hints)]);
  if(meta){try{await uci.load(model.aliasConfig);aliases={state:{ponwrt_terminals:uci.sections(model.aliasConfig)}};}catch(e){aliases={state:{ponwrt_terminals:[]}};}hints=Object.fromEntries(Object.entries(obj(h)).map(([k,v])=>[k.toLowerCase(),v]));metaAt=Date.now();}
  const s=observation?.inventory,valid=s?.ok&&Array.isArray(s.devices);trafficObservation=observation;ports=topologyModel.portSample(ports,w);graph.update(valid?s:null,label,ports);
  status.textContent=valid?(s.complete?tr('已检测设备：','Detected devices: '):tr('部分设备：','Partial devices: '))+s.devices.length:tr('在线终端数据不可读。','Terminal inventory unavailable.');
 }
 return {node:root,update};
}
async function readPorts(){return traffic.ports(true);}
async function allowWrite(){if(!L.hasViewPermission())return {dhcp:false,upnp:false};const [dhcp,upnp]=await Promise.all([access('uci','dhcp','write').catch(()=>false),access('ubus','luci.upnp','delete_rule').catch(()=>false)]);return {dhcp:!!dhcp,upnp:!!upnp};}
return baseclass.extend({system,memory,storage,network,dhcp6Stats,compactNative,nativeData,ddns,createTopology,readPorts,allowWrite,portExtras,switchStatus});
