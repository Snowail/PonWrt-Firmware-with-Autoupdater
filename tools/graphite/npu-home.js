// Read-only Graphite overview. Reuses the actual NPU snapshot and forwarding
// topology, never calls a tuning, reboot or stress method.
var callPgSetup=rpc.declare({object:'ponwrt.setup',method:'status',expect:{'':{}}});
var callPgNetwork=rpc.declare({object:'network.interface',method:'dump',expect:{interface:[]}});
var callPgSystem=rpc.declare({object:'system',method:'info',expect:{'':{}}});
var callPgProfiles=rpc.declare({object:'uci',method:'get',params:['config'],expect:{values:{}}});
var pgProfiles={};
function pgProfile(c){var all=Object.values(pgProfiles||{}).filter(r=>r['.type']==='terminal'&&r.mac===(c.mac||'').toLowerCase()),rows=all.filter(r=>r.device==='br-lan');return rows.length===1?rows[0]:rows.length===0&&all.length===1?all[0]:null;}
function pgClientName(c){var a=pgProfile(c)?.alias;return typeof a==='string'&&a.length<=40&&a?a:c.displayName||c.mac||'—';}
var pgLastStatus=null, pgNet=null, pgSystem=null, pgStatusAt=0, pgFetching=false, pgHistory=[];
function pgText(z,e){return /^zh/i.test(document.documentElement?.lang||'')?z:_(e);}
function pgIconKey(mac){return /^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(mac||'')?'ponwrt.client-icon.'+mac.toLowerCase():null;}
function pgClientIcon(c){var key=pgIconKey(c.mac),p=pgProfile(c),kind=p?.icon;const valid=k=>Object.prototype.hasOwnProperty.call(pgIcons.presets,k);try{if(key&&kind!=='auto'&&!valid(kind))kind=localStorage.getItem(key);}catch(e){}return valid(kind)?kind:pgIcons.infer(pgClientName(c),c.displayName,c.hostname,c.model);}
function pgClientLabel(c){return E('span',{'class':'pg-client-label'},[pgIcons.node(pgClientIcon(c)),E('span',{},document.createTextNode(pgClientName(c)))]);}
function pgMapRate(v){return _st.latest.metrics?.sampleReady!==true?'—':fmtRate(v);}
var pgTerminalObservation=null,pgTerminalPending=false;
function pgClientMeasured(c){return pgTraffic.terminalByMac(pgTerminalObservation,c?.mac);}
function pgClientRateValue(c,dir='total'){
 const r=pgClientMeasured(c);if(!r)return null;
 const n=dir==='total'?r.up===null||r.down===null?null:r.up+r.down:r[dir];
 return typeof n==='number'&&Number.isFinite(n)?n*8/1e6:null;
}
function pgClientRate(c,dir='total'){const n=pgClientRateValue(c,dir);return n===null?'—':fmtRate(n);}
function pgClientVolume(c){
 const m=pgClientMeasured(c);if(!m||m.up_total===null||m.down_total===null)return '—';
 return fmtBytes(Number(BigInt(m.up_total)+BigInt(m.down_total)));
}
function pgClientCoverage(c){const r=pgClientMeasured(c);return pgClientRateValue(c)===null?pgText('暂无统计','No samples'):r?.source==='qdma-g2'?pgText('硬件 · 部分流量','Hardware · partial traffic'):pgText('部分流量','Partial traffic');}
function pgMeasuredClients(cs){return (cs||[]).slice().sort((a,b)=>(pgClientRateValue(b)??-1)-(pgClientRateValue(a)??-1)||b.bndCnt-a.bndCnt);}
var pgWanSubscribed=false;
function pgSharedWanRate(dir){const v=pgLastWanSample;return v?.rateReady?fmtRate(v[dir]):'—';}
function pgEnsureWan(){
 if(pgWanSubscribed)return;pgWanSubscribed=true;
 pgWan.subscribe(v=>{pgApplyWan(v);const q=document.getElementById('anpu-cdm4-q');if(q&&_st.latest.metrics?.hasWifi===false)q.textContent='↓ '+pgSharedWanRate('d')+' / ↑ '+pgSharedWanRate('u');if(document.getElementById('anpu-topo-body'))renderTopologySection();});
}
function pgFetchTerminalTraffic(){
 pgEnsureWan();
 if(pgTerminalPending||document.hidden)return;pgTerminalPending=true;
 pgTraffic.terminals().then(observation=>{
  if(pgTerminalObservation===observation)return;
  pgTerminalObservation=observation;
  if(document.getElementById('pg-client-list'))pgUpdateHome();
  else if(document.getElementById('anpu-root'))updateAllDom();
 }).catch(()=>{pgTerminalObservation=null;}).finally(()=>{pgTerminalPending=false;});
}

function pgSvg(cl,viewBox){
 var e=document.createElementNS('http://www.w3.org/2000/svg','svg');e.setAttribute('class',cl);e.setAttribute('viewBox',viewBox);e.setAttribute('role','img');return e;
}
function pgSvgEl(tag,attrs){var e=document.createElementNS('http://www.w3.org/2000/svg',tag);Object.keys(attrs||{}).forEach(k=>e.setAttribute(k,attrs[k]));return e;}
function pgMetric(label,id,detail,icon,spark){
 var items=[pgIcons.node(icon),E('div',{'class':'pg-metric-content'},[E('div',{'class':'pg-metric-label'},label),E('div',{'class':'pg-metric-value'},[E('strong',{'class':'pg-metric-number','id':id},'—'),E('small',{'class':'pg-metric-unit','id':id+'-unit'},'')]),E('div',{'class':'pg-metric-foot','id':id+'-source'},detail)])];
 if(spark){var svg=pgSvg('pg-mini-trend','0 0 80 30');svg.id=spark;svg.setAttribute('aria-label',pgText('实时采样趋势','Live sampled trend'));items.push(svg);}
 return E('div',{'class':'pg-metric-tile'},items);
}
function pgLink(route,label,icon){
 var a=pgPage.action(label,L.url(...route.split('/')),icon,false);a.dataset.pgRoute=route;a.hidden=true;return a;
}
function pgConnectionNode(label,id,icon,route){
 var a=E('a',{'class':'pg-connection-node','data-pg-route':route,'data-pg-static':'1','aria-disabled':'true'},[pgIcons.node(icon),E('div',{},[E('strong',{},label),E('span',{'class':'pg-muted','id':id},'—')])]);return a;
}
function pgStatus(label,id){const address=id==='pg-ipv4'||id==='pg-ipv6';return E('div',{'class':'pg-connection-state'},[E('span',{},label),E('span',{'class':'pg-state-chip','id':id,'data-tone':'unknown',...(address?{'tabindex':'0','style':'cursor:help'}:{})},[E('i',{'class':'pg-state-dot'}),E('span',{},'—')])]);}
function pgSetStatus(id,label,tone){const n=document.getElementById(id);if(!n)return;n.dataset.tone=tone||'unknown';const t=n.querySelector('span');if(t)t.textContent=label;}
// Keep address details local to the authenticated overview. All entries come
// from the existing native netifd snapshot; no address guessing or new RPCs.
function pgUnique(v){return [...new Set(v.filter(Boolean))];}
function pgMask(value,bits){
 if(typeof value!=='number'&&(typeof value!=='string'||!/^\d+$/.test(value)))return null;
 const n=Number(value);return Number.isInteger(n)&&n>=0&&n<=bits?n:null;
}
function pgCIDR(row,bits){
 const n=pgMask(row?.mask,bits);return row?.address?row.address+(n===null?'':'/'+n):null;
}
function pgV4Literal(addr){
 return typeof addr==='string'&&addr.split('.').length===4&&addr.split('.').every(x=>/^(?:0|[1-9][0-9]{0,2})$/.test(x)&&Number(x)<=255)&&addr!=='0.0.0.0';
}
function pgV6Literal(addr){
 if(typeof addr!=='string'||!/^[0-9a-f:.]+$/i.test(addr)||!addr.includes(':'))return null;
 try{return new URL('http://['+addr+']/').hostname.slice(1,-1);}catch(e){return null;}
}
// A LAN or overlay address never proves that WAN IPv6 is configured.
function pgIPv6Scope(addr){
 const parsed=pgV6Literal(addr);if(!parsed)return null;
 const word=parseInt(parsed.split(':')[0]||'0',16);
 return (word&0xe000)===0x2000?'global':(word&0xfe00)===0xfc00?'ula':null;
}
function pgValidAddress(row){return row&&typeof row==='object'&&row.valid!==0&&row.valid!=='0';}
function pgAddressItems(r,key,family){
 if(r?.up!==true||!Array.isArray(r[key]))return [];
 return r[key].filter(x=>pgValidAddress(x)&&(family===4?pgV4Literal(x.address):pgIPv6Scope(x.address)!=null));
}
function pgDefaultRoutes(active,family){
 return active.flatMap(r=>(Array.isArray(r?.route)?r.route:[]).filter(rt=>rt&&rt.target===(family===4?'0.0.0.0':'::')&&pgMask(rt.mask,family===4?32:128)===0&&rt.reject!==true&&(!rt.type||rt.type==='unicast')).map(rt=>{
  const next=family===4?(pgV4Literal(rt.nexthop)?rt.nexthop:null):(rt.nexthop!=='::'&&pgV6Literal(rt.nexthop)?rt.nexthop:null);
  // A PPP point-to-point default route can legitimately report no nexthop.
  // If netifd supplies no gateway value, display the observed interface only.
  const name=typeof r.interface==='string'?r.interface:'—';
  return name+' · '+(next||pgText('接口路由','Interface route'));
 }));
}
function pgValues(v){return v.length?v.join(', '):pgText('未见','Not observed');}
function pgIPv4Evidence(wan,lan){
 const addresses=r=>pgUnique(pgAddressItems(r,'ipv4-address',4).map(x=>pgCIDR(x,32)));
 return {known:!!wan&&typeof wan.up==='boolean',wan:addresses(wan),lan:addresses(lan),
  routes:pgUnique(pgDefaultRoutes(wan?.up===true?[wan]:[],4))};
}
function pgIPv4Presentation(v){
 return {ready:v.wan.length>0&&v.routes.length>0,detail:[
  pgText('WAN IPv4 地址：','WAN IPv4 address: ')+pgValues(v.wan),
  pgText('WAN IPv4 默认路由：','WAN IPv4 default route: ')+pgValues(v.routes),
  pgText('LAN IPv4 地址：','LAN IPv4 address: ')+pgValues(v.lan)
 ].join('\n')};
}
// Classify only active WAN / WAN6 and associated dynamic DHCPv6 interfaces.
function pgIPv6Evidence(rows){
 const empty={known:false,global:false,ula:false,pd:false,ulaPd:false,route:false,local:false,names:[],globalAddresses:[],ulaAddresses:[],pdPrefixes:[],ulaPrefixes:[],lanAddresses:[],lanPrefixes:[],routes:[]};
 if(!Array.isArray(rows)||!rows.length)return empty;
 const byName=n=>rows.find(r=>r?.interface===n),wan=byName('wan'),wan6=byName('wan6');
 const root=[wan,wan6].filter(Boolean),devs=new Set(root.flatMap(r=>[r.device,r.l3_device]).filter(x=>typeof x==='string'&&x));
 const active=rows.filter(r=>r?.up===true&&(
  ['wan','wan6','wan_6','wan6_6'].includes(r.interface)||
  (r.dynamic===true&&r.proto==='dhcpv6'&&[r.device,r.l3_device].some(d=>devs.has(d)))
 ));
 const addrs=active.flatMap(r=>pgAddressItems(r,'ipv6-address',6)),prefixes=active.flatMap(r=>pgAddressItems(r,'ipv6-prefix',6));
 const values=(rs,scope)=>pgUnique(rs.filter(x=>!scope||pgIPv6Scope(x.address)===scope).map(x=>pgCIDR(x,128)));
 const globalAddresses=values(addrs,'global'),ulaAddresses=values(addrs,'ula'),pdPrefixes=values(prefixes,'global'),ulaPrefixes=values(prefixes,'ula');
 const lan=byName('lan'),assignments=lan?.up===true&&Array.isArray(lan['ipv6-prefix-assignment'])?lan['ipv6-prefix-assignment'].filter(pgValidAddress):[];
 const locals=assignments.map(x=>x['local-address']).filter(x=>pgValidAddress(x)&&pgIPv6Scope(x.address)!=null);
 // Some netifd versions expose the LAN's allocated prefix and local address
 // together, rather than listing the same local address in ipv6-address.
 const lanAddresses=values(pgAddressItems(lan,'ipv6-address',6).concat(locals));
 const lanPrefixes=values(assignments.filter(x=>pgIPv6Scope(x.address)!=null)),routes=pgUnique(pgDefaultRoutes(active,6));
 return {known:root.some(r=>typeof r.up==='boolean')||active.length>0||typeof lan?.up==='boolean',
  global:globalAddresses.length>0,ula:ulaAddresses.length>0,pd:pdPrefixes.length>0,ulaPd:ulaPrefixes.length>0,
  route:routes.length>0,local:lanAddresses.length>0||lanPrefixes.length>0,names:pgUnique(active.map(r=>r.interface)),
  globalAddresses,ulaAddresses,pdPrefixes,ulaPrefixes,lanAddresses,lanPrefixes,routes};
}
function pgIPv6Presentation(v){
 const global=v.global||v.pd, assigned=global||v.ula||v.ulaPd;
 if(!v.known)return {label:pgText('状态未知','Unknown'),tone:'unknown',detail:pgText('未取得接口状态。','Interface status unavailable.'),configured:false,ready:false};
 const address=v.global?pgText('公网地址','Global address'):v.pd?pgText('委派前缀','Delegated prefix'):v.ula||v.ulaPd?pgText('仅 ULA','ULA only'):v.local?pgText('仅局域网','LAN only'):pgText('无地址','No address');
 const route=v.route?pgText('有路由','Route present'):pgText('未见路由','No route observed');
 const detail=[
  pgText('WAN 全局地址：','WAN global address: ')+pgValues(v.globalAddresses),
  pgText('WAN ULA 地址：','WAN ULA address: ')+pgValues(v.ulaAddresses),
  pgText('全局委派前缀：','Global delegated prefix: ')+pgValues(v.pdPrefixes),
  pgText('ULA 委派前缀：','ULA delegated prefix: ')+pgValues(v.ulaPrefixes),
  pgText('LAN IPv6 地址：','LAN IPv6 address: ')+pgValues(v.lanAddresses),
  pgText('LAN 分配前缀：','LAN assigned prefix: ')+pgValues(v.lanPrefixes),
  pgText('WAN IPv6 默认路由（netifd）：','WAN IPv6 default route (netifd): ')+pgValues(v.routes),
  pgText('观察接口：','Observed interfaces: ')+pgValues(v.names)
 ].join('\n');
 return {label:address+' · '+route,tone:global&&v.route?'good':'warn',detail,configured:assigned,ready:global&&v.route};
}
function pgConnSummary(){
 var p=pgLastStatus?.pon,w=pgLastStatus?.wan,valid=Array.isArray(pgNet)&&pgNet.length>0;
 var wan=valid?pgNet.find(it=>it.interface==='wan'):null,lan=valid?pgNet.find(it=>it.interface==='lan'):null;
 // Do not infer Internet reachability from an assigned route or address.
 var pReg=p?.registration&&p.registration!=='unknown'?String(p.registration):null,
    pGood=pReg=== 'O5'||pReg==='registered', pFault=pReg!==null&&!pGood;
 // Protected Basic bridge planner records the user's explicitly configured
 // Internet bridge. Downstream addresses are never inferred. Verify the
 // native no-protocol bridge device separately from line registration.
 const bridge=w?.bridge_kind==='internet',bridgeIf=bridge&&valid?pgNet.find(r=>r.interface==='pw_pon_bridge'&&r.proto==='none'&&r.device==='br-pw-pon'):null;
 const bridgeUp=typeof bridgeIf?.up==='boolean'?bridgeIf.up:null;
 var protocol=wan?.proto?String(wan.proto).toUpperCase():null,wup=typeof wan?.up==='boolean'?wan.up:w?.up==='yes'?true:w?.up==='no'?false:null;
 const v4=pgIPv4Evidence(wan,lan),ip4=pgIPv4Presentation(v4);
 var v4Known=v4.known,ipv4=ip4.ready,ipv6=pgIPv6Presentation(pgIPv6Evidence(pgNet));
 var lUp=typeof lan?.up==='boolean'?lan.up:null;
 const unknown=pgText('状态未知','Unknown'), local=pgText('已配置','Configured'),down=pgText('未连接','Disconnected');
 pgSetStatus('pg-pon',pReg?pReg+(pGood?pgText(' 已注册',' registered'):''):unknown,pGood?'good':pFault?'warn':'unknown');
 const ppLabel=bridge?pgText('透明桥接','Bridge'):protocol==='PPPOE'?'PPPoE':protocol||pgText('WAN','WAN');const wp=document.getElementById('pg-wan-label');if(wp)wp.textContent=ppLabel;
 pgSetStatus('pg-wan',bridge?(bridgeUp===true?pgText('桥接已启用','Bridge up'):bridgeUp===false?pgText('桥接待检查','Check bridge'):pgText('桥接已配置','Bridge configured')):wup===true?pgText('已连接','Connected'):wup===false?down:unknown,bridge?(bridgeUp===true?'good':bridgeUp===false?'warn':'unknown'):wup===true?'good':wup===false?'warn':'unknown');
 const downstream=pgText('下级路由器','Downstream router');
 const ipv4Label=bridge?downstream:!v4Known?unknown:ipv4?local:pgText('未配置','Not configured');
 pgSetStatus('pg-ipv4',ipv4Label,bridge?'unknown':!v4Known?'unknown':ipv4?'good':'warn');
 pgSetStatus('pg-ipv6',bridge?downstream:ipv6.label,bridge?'unknown':ipv6.tone);
 const hint=bridge?pgText('透明桥接由下级路由器获取公网地址和默认路由。','The downstream router obtains Internet addresses and routes.')+'\n':'';
 for(const [id,label,detail] of [['pg-ipv4',ipv4Label,ip4.detail],['pg-ipv6',bridge?downstream:ipv6.label,ipv6.detail]]){
  const n=document.getElementById(id);if(n){n.title=hint+detail;n.setAttribute('aria-label',label+'。'+n.title);}
 }
 pgSetStatus('pg-lan',lUp===true?pgText('已启用','Up'):lUp===false?pgText('未启用','Down'):unknown,lUp===true?'good':lUp===false?'warn':'unknown');
 const linkUp=bridge?bridgeUp:wup;
 pgSetStatus('pg-home-state',pGood&&linkUp===true?(bridge?pgText('桥接接口就绪','Bridge interface ready'):pgText('本地链路就绪','Local link ready')):pFault||linkUp===false?pgText('连接待检查','Check connection'):pgText('等待状态','Awaiting status'),pGood&&linkUp===true?'good':pFault||linkUp===false?'warn':'unknown');
 const text=(id,v)=>{const n=document.getElementById(id);if(n)n.textContent=v;};
 text('pg-pon-node',(p?.mode&&p.mode!=='unknown'?String(p.mode).toUpperCase():'PON')+' · '+(pGood?pgText('已注册','Registered'):pReg||unknown));
 text('pg-router-node',bridge?pgText('透明桥接','Transparent bridge'):protocol|| (wup===true?pgText('WAN 已连接','WAN connected'):unknown));
 text('pg-endpoint-node',bridge?pgText('下级路由器负责联网','Downstream router establishes Internet'):ipv4&&ipv6.ready?pgText('双栈地址与路由就绪','Dual-stack addressing & routes ready'):ipv4?pgText('IPv4 地址与路由就绪','IPv4 addressing & route ready'):ipv6.ready?pgText('IPv6 地址与路由就绪','IPv6 addressing & route ready'):ipv6.configured?pgText('IPv6 已获取 · 检查路由','IPv6 assigned · check route'):unknown);
 const line=document.getElementById('pg-connection-lines');if(line){line.dataset.pon=pGood?'good':pFault?'warn':'unknown';line.dataset.wan=linkUp===true?'good':linkUp===false?'warn':'unknown';}
}
function pgHealthRow(label,id,bar,icon,chip){
 const labelNode=E('span',{'class':'pg-health-label','id':id+'-label'},[icon?pgIcons.node(icon):null,E('span',{},label)].filter(Boolean));
 const value=chip?E('span',{'class':'pg-state-chip','id':id,'data-tone':'unknown'},[E('i',{'class':'pg-state-dot'}),E('span',{},'—')]):E('strong',{'id':id},'—');
 const body=[labelNode,value];if(bar)body.push(E('div',{'class':'pg-health-bar','aria-hidden':'true','data-unknown':'true'},E('b',{'id':id+'-bar','style':'width:0%'})));
 return E('div',{'class':'pg-health-row'+(bar?' with-meter':'')+(id==='pg-offload'?' pg-health-secondary':'')},body);
}
function pgRateGraph(){
 var svg=pgSvg('pg-traffic-chart','0 0 620 200');svg.id='pg-trend';svg.setAttribute('aria-label',pgText('最近 60 秒实际 WAN 下载与上传速率，单位 Mbps','Actual WAN download and upload rate over the last 60 seconds, Mbps'));
 return svg;
}
function pgTrace(id,values,max,field){
 var svg=document.getElementById(id);if(!svg)return;svg.replaceChildren();
 if(values.length<2)return;
 const t0=values[0].t,t1=values[values.length-1].t,dx=Math.max(1,t1-t0);
 const line=values.map((v,i)=>(i?'L':'M')+(2+(v.t-t0)/dx*76).toFixed(1)+' '+(28-25*v[field]/Math.max(.001,max)).toFixed(1)).join(' ');
 svg.append(pgSvgEl('path',{d:line,'class':field==='d'?'pg-series-down':'pg-series-up'}));
}
// Real monotonic 60-second horizontal window; wall-clock labels are derived
// from the same timestamps, never stretch a few samples into a full minute.
var pgLastWanSample=null;
function pgDrawHistory(sample){
 var svg=document.getElementById('pg-trend'),note=document.getElementById('pg-chart-note');if(!svg)return;
 pgLastWanSample=sample;pgHistory=sample.history||[];svg.replaceChildren();
 const max=Math.max(.001,...pgHistory.flatMap(v=>[v.d,v.u]));
 pgTrace('pg-down-spark',pgHistory,max,'d');pgTrace('pg-up-spark',pgHistory,max,'u');
 const source=pgWan.description(sample),width=Math.max(240,svg.clientWidth||620),height=Math.max(160,svg.clientHeight||200);
 svg.setAttribute('viewBox','0 0 '+width+' '+height);
 if(note){note.textContent=(pgHistory.length<2?(sample.valid?pgText('等待下一次实时采样','Waiting for the next live sample'):pgText('流量数据暂不可用','Traffic telemetry unavailable'))+' · ':'')+source;note.title=source;}
 if(pgHistory.length<2){
  const empty=pgSvgEl('text',{x:width/2,y:height/2,'text-anchor':'middle','class':'pg-chart-label'});empty.textContent=sample.valid?pgText('正在采集流量…','Sampling traffic…'):pgText('流量暂不可用','Traffic unavailable');svg.append(empty);return;
 }
 const raw=Math.max(.001,max/4),pow=Math.pow(10,Math.floor(Math.log10(raw))),step=( [1,2,2.5,5,10].find(v=>v>=raw/pow)||10)*pow,ceiling=4*step;
 const x0=42,x1=width-12,y0=10,y1=height-27,t1=pgHistory[pgHistory.length-1].t,t0=t1-60000,wallOrigin=Date.now()-performance.now();
 const x=t=>x0+Math.max(0,Math.min(1,(t-t0)/60000))*(x1-x0),y=v=>y1-Math.max(0,Math.min(1,v/ceiling))*(y1-y0);
 const labelVal=v=>v>=100?String(Math.round(v)):String(Number(v.toPrecision(3)));
 for(let i=0;i<=4;i++){
  const yy=y(ceiling-step*i);svg.append(pgSvgEl('line',{x1:x0,y1:yy,x2:x1,y2:yy,'class':'pg-chart-grid'}));
  const label=pgSvgEl('text',{x:x0-7,y:yy+3,'text-anchor':'end','class':'pg-chart-label'});label.textContent=labelVal(ceiling-step*i);svg.append(label);
 }
 const pad=n=>String(n).padStart(2,'0'),ticks=width<420?2:4;
 for(let i=0;i<=ticks;i++){
  const t=t0+60000*i/ticks,d=new Date(wallOrigin+t),label=pgSvgEl('text',{x:x(t),y:height-6,'text-anchor':i===0?'start':i===ticks?'end':'middle','class':'pg-chart-label pg-chart-time'});
  label.textContent=pad(d.getHours())+':'+pad(d.getMinutes())+':'+pad(d.getSeconds());svg.append(label);
 }
 const defs=pgSvgEl('defs');for(const [field,color] of [['d','var(--pg-accent)'],['u','var(--pg-chart-up)']]){
  const gradient=pgSvgEl('linearGradient',{id:'pg-area-'+field,x1:'0%',x2:'0%',y1:'0%',y2:'100%'});
  gradient.append(pgSvgEl('stop',{offset:'0%','stop-color':color,'stop-opacity':field==='d'?'.24':'.13'}),pgSvgEl('stop',{offset:'100%','stop-color':color,'stop-opacity':'0'}));defs.append(gradient);
 }
 svg.append(defs);
 for(const [field,cls] of [['d','pg-series-down'],['u','pg-series-up']]){
  const points=pgHistory.filter(v=>v.t>=t0&&Number.isFinite(v[field]));if(points.length<2)continue;
  const line=points.map((v,i)=>(i?'L':'M')+x(v.t).toFixed(1)+' '+y(v[field]).toFixed(1)).join(' ');
  const area=line+' L'+x(points.at(-1).t).toFixed(1)+' '+y1+' L'+x(points[0].t).toFixed(1)+' '+y1+' Z';
  svg.append(pgSvgEl('path',{d:area,fill:'url(#pg-area-'+field+')','class':'pg-chart-area'}),pgSvgEl('path',{d:line,'class':cls}));
 }
}
function pgApplyWan(sample){
 pgLastWanSample=sample;
 const label=pgWan.shortLabel(sample)+(sample.binding?.kind==='logical'?pgText(' · 可能低估PPE',' · may undercount PPE'):'');
 for(const [id,value] of [['pg-down',sample.d],['pg-up',sample.u]]){
  const n=document.getElementById(id),u=document.getElementById(id+'-unit'),source=document.getElementById(id+'-source');
  if(n&&u){const v=sample.rateReady?fmtRate(value):'—',m=String(v).match(/^([0-9.]+)\s*(.*)$/);n.textContent=m?m[1]:v;u.textContent=m?m[2]:'';}
  if(source){source.textContent=label;source.title=pgWan.description(sample);}
 }
 pgDrawHistory(sample);
}
function pgFilterLinks(root){
 ui.menu.load().then(tree=>root.querySelectorAll('[data-pg-route]').forEach(a=>{
  const original=a.dataset.pgRoute,mode=pgPage.isPro()?'pro':'ordinary';
  const choices=mode==='ordinary'?{
   'admin/network/network':pgRoutes.B+'network/wan',
   'admin/services/ddns':pgRoutes.B+'services/remote-access',
   'admin/network/iptv':pgRoutes.B+'services/iptv',
   'admin/system/flash':pgRoutes.B+'system/backup'
  }:{};const p=choices[original]||original;
  const n=pgRoutes.visible(tree,p)?pgRoutes.lookup(tree,p):null;
  if(a.dataset.pgStatic){a.setAttribute('aria-disabled',String(!n));if(n)a.setAttribute('href',L.url(...p.split('/')));else a.removeAttribute('href');}
  else{a.hidden=!n;if(n)a.href=L.url(...p.split('/'));}
 })).catch(()=>{root.querySelectorAll('[data-pg-static]').forEach(a=>a.removeAttribute('href'));});
}
function pgUpdateClients(){
 var container=document.getElementById('pg-client-list');if(!container)return;
 var clients=pgMeasuredClients(_st.latest.clients), query=(document.getElementById('pg-client-query')?.value||'').trim().toLowerCase();
 var filtered=clients.filter(c=>[pgClientName(c),c.mac,c.ip,c.ip6,c.pathLabel].join(' ').toLowerCase().includes(query));
 var limit=80, rows=filtered.slice(0,limit);
 clearNode(container);
 if(!rows.length){container.append(E('p',{'class':'pg-muted'},pgText('未检测到在线终端，或未匹配到搜索条件。','No online clients detected or matched.')));return;}
 container.append(E('div',{'class':'pg-client-grid'},rows.map(c=>E('div',{'class':'pg-client-row'},[
 E('button',{'type':'button','class':'pg-client-focus','aria-pressed':_st.focusedClient===c.mac?'true':'false','click':()=>{_st.focusedClient=_st.focusedClient===c.mac?null:c.mac;_st.topoMode='clients';document.querySelectorAll('.anpu-tmode').forEach(b=>b.classList.toggle('anpu-pill-on',b.dataset.mode==='clients'));renderTopologySection();pgUpdateClients();}},[
 pgClientLabel(c),E('small',{'class':'pg-muted'},[c.ip||'',c.mac||''].filter(Boolean).join(' · '))]),
 E('div',{'class':'pg-client-rates'},[E('strong',{},pgClientRate(c)),E('small',{'class':'pg-muted'},pgClientCoverage(c)),E('small',{'class':'pg-muted'},c.pathLabel||'—')])]))));
 if(filtered.length>limit)container.append(E('p',{'class':'pg-muted'},pgText('显示前 80 台终端；其余设备可通过搜索查看。','Showing the first 80 clients; use search to find others.')));
}
function pgUpdateHome(){
 var latest=_st.latest||{}, st=latest.st||{}, fe=latest.fe||{}, m=latest.metrics;
 var text=(id,v)=>{var node=document.getElementById(id);if(node)node.textContent=v;};
 var valid=!!(m&&Object.keys(fe).length&&!fe.error&&!fe.unsupported);
 const topoReady=valid&&m.sampleReady===true;
 const metric=(id,v)=>{const a=String(v).match(/^([0-9.]+)\s*(.*)$/);text(id,a?a[1]:v);text(id+'-unit',a?a[2]:'');};
 metric('pg-terminal',valid?String((latest.clients||[]).length)+' '+pgText('台','devices'):'—');
 metric('pg-temperature',Number.isFinite(Number(st.cpu_temp))&&Number(st.cpu_temp)>0?Number(st.cpu_temp).toFixed(0)+' °C':'—');
 const health=(id,v)=>{const n=document.getElementById(id+'-bar'),known=typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=100;if(n){n.style.width=(known?v:0)+'%';n.parentElement.dataset.unknown=String(!known);}text(id,known?Math.round(v)+'%':'—');}
 const loaded=st.npu_loaded;pgSetStatus('pg-hw',loaded===true?pgText('NPU 已载入','NPU loaded'):loaded===false?pgText('NPU 未载入','NPU not loaded'):pgText('状态未知','Unknown'),loaded===true?'good':loaded===false?'warn':'unknown');
 text('pg-offload',topoReady&&m.totalMbps>.05&&Number.isFinite(m.offloadPct)?Math.round(m.offloadPct)+'%':pgText('暂无有效占比','No measured ratio'));
 health('pg-cpu',valid&&m.cpuSampleReady===true&&Number.isFinite(m.cpuBusyPct)?m.cpuBusyPct:null);
 const mem=pgSystem?.memory,total=Number(mem?.total),available=Number(mem?.available??mem?.free),memoryKnown=!!mem&&total>0&&Number.isFinite(available)&&available>=0&&available<=total;
 health('pg-ram',memoryKnown?100*(total-available)/total:null);
 const ramLabel=document.getElementById('pg-ram-label')?.querySelector('span');
 if(ramLabel){ramLabel.textContent=memoryKnown?'RAM · '+Math.round((total-available)/1048576)+' / '+Math.round(total/1048576)+' MiB':'RAM · —';ramLabel.title=memoryKnown?(mem.available!=null?pgText('总量减可用内存','Total minus available memory'):pgText('总量减空闲内存（含缓存）','Total minus free memory, includes cache')):pgText('尚无可用内存统计','Memory statistics unavailable');}
 const uptime=pgSystem?.uptime,seconds=Number(uptime),pad=n=>String(n).padStart(2,'0');
 text('pg-uptime',uptime!=null&&Number.isFinite(seconds)&&seconds>=0?Math.floor(seconds/86400)+pgText(' 天 ',' d ')+pad(Math.floor(seconds/3600%24))+':'+pad(Math.floor(seconds/60%60)):'—');
 pgSetStatus('pg-topo-live',topoReady?pgText('实时采样','Live samples'):valid?pgText('等待速率采样','Waiting for rate samples'):pgText('状态未知','Unavailable'),topoReady?'good':'unknown');
 pgConnSummary();pgUpdateClients();renderTopologySection();
 if(!pgFetching&&Date.now()-pgStatusAt>20000){
  pgFetching=true;
  Promise.all([callPgSetup().catch(()=>null),callPgNetwork().catch(()=>null),callPgSystem().catch(()=>null),callPgProfiles('ponwrt_terminals').catch(()=>null)]).then(v=>{[pgLastStatus,pgNet,pgSystem]=v;pgProfiles=v[3]||{};}).finally(()=>{
   pgFetching=false;pgStatusAt=Date.now();if(document.getElementById('pg-client-list'))pgUpdateHome();
  });
 }
}
function pgHardwareHeader(st){
 const badge=E('span',{'class':'pg-state-chip','id':'anpu-live-badge','data-tone':'good'},[
   E('i',{'class':'pg-state-dot','id':'anpu-live-dot','style':'background:var(--pg-ppe)'}),
   E('span',{'id':'anpu-live-txt'},_('Live')+' · '+_st.pollSec+'s')]);
 const speed=E('div',{'class':'anpu-pill-grp'},[3,5,10].map(sec=>E('button',{'type':'button','class':'anpu-pill anpu-sec-btn'+(_st.pollSec===sec?' anpu-pill-on':''),'data-sec':String(sec),'click':()=>{
   _st.pollSec=sec;
   document.querySelectorAll('.anpu-sec-btn').forEach(b=>b.className='anpu-pill anpu-sec-btn'+(Number(b.dataset.sec)===sec?' anpu-pill-on':''));
   const text=document.getElementById('anpu-live-txt');if(text&&!_st.paused)text.textContent=_('Live')+' · '+sec+'s';restartPoll();
 }},sec+'s')));
 const pause=E('button',{'type':'button','id':'anpu-pause-btn','class':'btn pg-action','click':ev=>{
  _st.paused=!_st.paused;ev.target.textContent=_st.paused?_('Resume'):_('Pause');
  document.getElementById('anpu-root')?.classList.toggle('anpu-paused',_st.paused);
  const dot=document.getElementById('anpu-live-dot'),text=document.getElementById('anpu-live-txt');
  if(dot)dot.style.background=_st.paused?'var(--pg-cpu)':'var(--pg-ppe)';
  if(text)text.textContent=_st.paused?_('Paused'):_('Live')+' · '+_st.pollSec+'s';
 }},_('Pause'));
 return pgPage.header(pgText('硬件与性能','Hardware & performance'),[st.board_model,st.npu_version].filter(Boolean).join(' · ')||(pgPage.isPro()?pgText('硬件引擎与实验性控制','Hardware engine and experimental controls'):pgText('硬件引擎与性能监测','Hardware engine and monitoring')),[badge,speed,pause]);
}
function pgHome(){
 const st=_st.latest.st||{};
 const connection=pgPage.card(pgText('连接状态','Connection status'),null,[
  E('div',{'class':'pg-connection-diagram','id':'pg-connection-lines'},[
   pgConnectionNode(pgText('光纤接入','Optical access'),'pg-pon-node','fiber','admin/pon/status'),
   E('div',{'class':'pg-connection-line pg-connection-line-pon'},E('i')),
   pgConnectionNode(st.board_model||pgText('本机光猫','This ONT'),'pg-router-node','router','admin/network/network'),
   E('div',{'class':'pg-connection-line pg-connection-line-wan'},E('i')),
   pgConnectionNode(pgText('互联网 / 局域网','Internet / LAN'),'pg-endpoint-node','network','admin/pon/connection-diagnostics')]),
  E('div',{'class':'pg-connection-states'},[
   pgStatus('PON','pg-pon'),E('div',{'class':'pg-connection-state'},[E('span',{'id':'pg-wan-label'},'WAN'),E('span',{'class':'pg-state-chip','id':'pg-wan','data-tone':'unknown'},[E('i',{'class':'pg-state-dot'}),E('span',{},'—')])]),
   pgStatus('IPv4','pg-ipv4'),pgStatus('IPv6','pg-ipv6'),pgStatus('LAN','pg-lan')])]);
 connection.classList.add('pg-connection-card');
 const topoToggle=E('div',{'class':'anpu-pill-grp pg-topology-modes'},['clients','soc'].map(mode=>E('button',{'type':'button','class':'anpu-pill anpu-tmode'+(mode==='clients'?' anpu-pill-on':''),'data-mode':mode,'click':()=>{_st.topoMode=mode;document.querySelectorAll('.anpu-tmode').forEach(b=>b.classList.toggle('anpu-pill-on',b.dataset.mode===mode));renderTopologySection();}},mode==='clients'?pgText('终端视图','Client view'):pgText('芯片端口','Chip ports'))));
 const topo=pgPage.card(pgText('实时转发通路','Live forwarding path'),pgText('设备流量来自硬件计数或已测量的软件连接（部分流量）；转发路径分配为估算。','Client traffic from hardware counters or measured software connections (partial); forwarding path split is estimated.'),[
  E('div',{'class':'pg-topo-meta'},[E('div',{'class':'pg-topo-legend'},[
   ['ppe','PPE '+pgText('硬件处理','hardware')],['cpu','CPU '+pgText('回落','fallback')],['direct',pgText('内网直通','Local switching')],['idle',pgText('待机','Idle')]
  ].map(x=>E('span',{'class':'pg-legend-'+x[0]},[E('i'),x[1]]))),E('span',{'class':'pg-muted'},pgText('点击终端，查看完整转发路径','Select a device to trace its forwarding path'))]),
  E('div',{'id':'anpu-topo-body'}),E('div',{'class':'anpu-insp'},[E('strong',{'id':'anpu-insp-title'},pgText('终端流量走向','Client traffic path')),E('span',{'id':'anpu-insp-desc','class':'anpu-muted'},'')])],
  [E('span',{'class':'pg-state-chip','id':'pg-topo-live','data-tone':'unknown'},[E('i',{'class':'pg-state-dot'}),E('span',{},'—')]),topoToggle]);
 topo.classList.add('pg-home-topology','anpu-card');
 const traffic=pgPage.card(pgText('实时流量','Live traffic'),pgText('Mbps · 最近 60 秒','Mbps · Last 60 seconds'),[pgRateGraph(),E('p',{'id':'pg-chart-note','class':'pg-muted'},pgText('等待实时采样','Awaiting live samples'))],
  E('div',{'class':'pg-chart-legend'},[E('span',{'class':'pg-legend-down'},[E('i'),pgText('下载','Download')]),E('span',{'class':'pg-legend-up'},[E('i'),pgText('上传','Upload')])]));
 traffic.classList.add('pg-traffic-card');
 const health=pgPage.card(pgText('系统健康','System health'),null,[pgHealthRow(pgText('硬件加速','Hardware acceleration'),'pg-hw',false,'bolt',true),pgHealthRow(pgText('实际硬件转发占比','Measured hardware forwarding'),'pg-offload'),pgHealthRow(pgText('CPU 使用率','CPU usage'),'pg-cpu',true),pgHealthRow('RAM','pg-ram',true),pgHealthRow(pgText('运行时间','Uptime'),'pg-uptime',false,'clock')],pgLink('admin/status/npu',pgText('性能','Performance'),'chip'));
 health.classList.add('pg-health-card');
 const clients=pgPage.card(pgText('在线终端','Online clients'),null,[E('div',{'id':'pg-client-list'})],[E('input',{'id':'pg-client-query','type':'search','placeholder':pgText('名称 / IP / MAC','Name / IP / MAC'),'input':pgUpdateClients}),pgLink('admin/network/terminals',pgText('终端管理','Manage devices'),'devices')]);
 const shortcuts=pgPage.card(pgText('常用功能','Quick actions'),null,[E('div',{'class':'pg-shortcuts'},[
 ['admin/pon/status','fiber',pgText('光纤状态','Optical status')],['admin/services/ddns','link',pgText('公网访问','Remote access')],['admin/network/iptv','tv','IPTV'],['admin/system/flash','download',pgText('备份与更新','Backup & update')]
 ].map(x=>pgLink(x[0],x[2],x[1])))]);
 const root=E('div',{'class':'anpu-root pg-home','id':'anpu-root'},[
  E('style',{'type':'text/css'},viewCSS),
  pgPage.header(pgText('运行概览','Dashboard'),pgText('光猫、上网链路与设备运行状态','Optical link, Internet connection and device health'),[E('span',{'class':'pg-state-chip','id':'pg-home-state','data-tone':'unknown'},[E('i',{'class':'pg-state-dot'}),E('span',{},'—')])]),
  connection,
  E('div',{'class':'pg-home-metrics pg-metrics-group'},[
   pgMetric(pgText('下载速率','Download rate'),'pg-down','WAN','download','pg-down-spark'),
   pgMetric(pgText('上传速率','Upload rate'),'pg-up','WAN','activity','pg-up-spark'),
   pgMetric(pgText('在线设备','Online devices'),'pg-terminal',pgText('当前检测','Detected now'),'devices'),
   pgMetric(pgText('CPU 温度','CPU temperature'),'pg-temperature','SoC','chip')]),
  topo,E('div',{'class':'pg-home-split'},[traffic,health]),clients,shortcuts
 ]);
 pgFilterLinks(root);document.addEventListener('ponwrt-mode-change',()=>pgFilterLinks(root));requestAnimationFrame(()=>{pgUpdateHome();pgEnsureWan();const resizeGraph=()=>{if(pgLastWanSample)pgDrawHistory(pgLastWanSample);};if(typeof ResizeObserver==='function'){const graph=document.getElementById('pg-trend');if(graph)new ResizeObserver(resizeGraph).observe(graph);}window.addEventListener('resize',renderTopologySection);});restartPoll();return root;
}
