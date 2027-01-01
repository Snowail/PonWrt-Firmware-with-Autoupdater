'use strict';
'require baseclass';
'require ponwrt.network-page as net';
'require dom';
'require ponwrt.traffic-model as traffic';
const tr=net.tr;
const unknown=tr('未知','Unknown'), on=tr('开启','Enabled'), off=tr('关闭','Disabled');
const value=s=>s==='1'?on:s==='0'?off:s==='default'?tr('未显式配置','Not explicitly set'):unknown;
const names={igmp:tr('IGMP Snooping · 组播侦听','IGMP snooping'),stp:tr('STP · 生成树协议','Spanning Tree Protocol (STP)')};
const decimal=traffic.counter;
function bytes(s){const x=decimal(s);if(x===null)return unknown;let n=x,unit='B';for(const u of ['KiB','MiB','GiB','TiB','PiB','EiB']){if(n<1024n)break;n/=1024n;unit=u;}return unit==='B'?String(x)+' B':(Number(x)/Math.pow(1024,['B','KiB','MiB','GiB','TiB','PiB','EiB'].indexOf(unit))).toFixed(2)+' '+unit;}
function rate(n){
 if(n===null||!Number.isFinite(n))return unknown;
 n*=8;
 return n>=1e9?(n/1e9).toFixed(2)+' Gb/s':n>=1e6?(n/1e6).toFixed(2)+' Mb/s':n>=1e3?(n/1e3).toFixed(1)+' kb/s':n.toFixed(0)+' b/s';
}
const pair=(a,b)=>[a,b].map(v=>decimal(v)===null?unknown:BigInt(v).toLocaleString()).join(' / ');
function speed(p){if(p.carrier!=='1'||typeof p.speed!=='number'||p.speed<=0)return unknown;return p.speed>=1000?(p.speed/1000)+' Gb/s':p.speed+' Mb/s';}
// ITU-T G.984.2 common deployed GPON profile, G.987.2 XG-PON
// and G.9807.1 XGS-PON: standard nominal optical rates, not Ethernet
// negotiation or a subscriber's internet throughput.
const ponModes={gpon:['GPON','2.5 / 1.25 Gb/s'],xgpon:['XG-PON','10 / 2.5 Gb/s'],xgspon:['XGS-PON','10 / 10 Gb/s'],'epon-1g':['EPON 1G','1 / 1 Gb/s'],'epon-10g-1g':['10G-EPON','10 / 1 Gb/s'],'epon-10g-10g':['10G-EPON','10 / 10 Gb/s']};
function ponInfo(p){
 const d=p.optical||{},active=Object.prototype.hasOwnProperty.call(ponModes,d.active_mode)?ponModes[d.active_mode]:null,configured=Object.prototype.hasOwnProperty.call(ponModes,d.configured_mode)?ponModes[d.configured_mode]:null;
 const registered=!!(active&&d.state==='registered'&&p.admin!=='0'&&p.carrier!=='0');
 return {registered,mode:active?active[0]:configured?tr('配置：','Configured: ')+configured[0]:unknown,nominal:registered?active[1]:'—',
  link:p.admin==='0'?tr('已停用','Disabled'):registered?tr('已注册','Registered'):d.state==='no-signal'?tr('无光信号','No optical signal'):d.state==='registering'?tr('注册中','Registering'):d.state==='inactive'?tr('未注册','Not registered'):p.carrier==='1'?tr('有链路','Link present'):p.carrier==='0'?tr('未连接','Link down'):unknown};
}
function jack(role){
 if(role==='pon')return net.icon('fiber');
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),p=document.createElementNS(svg.namespaceURI,'path');
 svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('class','pg-icon');svg.setAttribute('aria-hidden','true');
 svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.5');svg.setAttribute('stroke-linejoin','round');svg.setAttribute('stroke-linecap','round');
 p.setAttribute('d','M3 5h18v14H3zM6 8h12v4h-2v3H8v-3H6zm3 0v2m3-2v2m3-2v2');
 svg.append(p);return svg;
}
function linkText(p){if(p.role==='pon')return ponInfo(p).link;return p.admin==='0'?tr('已停用','Disabled'):p.carrier==='1'?tr('已连接','Link up'):p.carrier==='0'?tr('未连接','Link down'):unknown;}
const bridgeState=s=>({disabled:tr('已停用','Disabled'),listening:tr('监听中','Listening'),learning:tr('学习中','Learning'),forwarding:tr('转发中','Forwarding'),blocking:tr('已阻塞','Blocking')})[s]||unknown;
function portCard(p,selected,choose){const optical=p.role==='pon'?ponInfo(p):null;return E('button',{type:'button',class:'pg-switch-port','data-port':p.name,'aria-pressed':selected?'true':'false',click:()=>choose(p.name)},[E('span',{class:'pg-switch-card-top'},[E('span',{class:'pg-switch-jack'},jack(p.role)),E('strong',{},p.role==='pon'?'PON':p.name.toUpperCase()),E('i',{class:'pg-state-dot','data-tone':optical?optical.registered?'good':'neutral':p.carrier==='1'&&p.admin!=='0'?(p.stp_port_state==='blocking'?'warn':'good'):'neutral'})]),E('span',{class:'pg-switch-card-bottom'},[E('small',{},p.carrier==='1'&&p.stp_port_state==='blocking'?bridgeState('blocking'):linkText(p)),E('strong',{},optical?optical.mode:p.carrier==='1'?speed(p):'—')])]);}
function port(p,old,dt){
 const optical=p.role==='pon'?ponInfo(p):null,connected=linkText(p);
 const label=p.role==='pon'?'PON':p.name.toUpperCase();
 const role=p.role==='pon'?tr('光纤上联 · '+p.name,'Optical uplink · '+p.name):p.role==='wan'?tr('以太网 WAN','Ethernet WAN'):p.bridge?tr('局域网 · br-lan','LAN · br-lan'):tr('物理 LAN 口','Physical LAN port');
 const a=p.stats||{},r=traffic.portRates(p,old,dt);
 const row=(title,val,rt)=>E('div',{},[E('small',{},title),E('strong',{},bytes(val)),E('strong',{},rt)]);
 const duplex=p.duplex==='full'?tr('全双工','Full duplex'):p.duplex==='half'?tr('半双工','Half duplex'):unknown;
 return E('article',{class:'pg-switch-detail','data-detail-port':p.name},[
  E('div',{class:'pg-switch-head'},[E('div',{class:'pg-switch-jack'},jack(p.role)),E('div',{},[E('strong',{},label),E('small',{},role)]),net.badge(connected,optical?optical.registered?'ok':'neutral':p.admin!=='0'&&p.carrier==='1'?'ok':'neutral')]),
  E('div',{class:'pg-switch-main'},optical?[
   E('div',{},[E('span',{},tr('光接入制式','Optical access mode')),E('strong',{},optical.mode)]),
   E('div',{},[E('span',{},tr('标称下行 / 上行速率','Nominal downstream / upstream rate')),E('strong',{},optical.nominal)])
  ]:[E('div',{},[E('span',{},tr('链路速率','Link speed')),E('strong',{},speed(p))]),E('div',{},[E('span',{},tr('双工','Duplex')),E('strong',{},duplex)])]),
  E('div',{class:'pg-switch-traces'},[
   E('div',{},[E('small',{},tr('流向','Direction')),E('small',{},tr('累计流量','Total')),E('small',{},tr('实时速率','Rate'))]),
   row('RX',a.rx_bytes,rate(r.rx)),row('TX',a.tx_bytes,rate(r.tx))]),
  p.bridge?E('div',{class:'pg-muted'},[tr('桥端口状态：','Bridge port state: '),net.badge(bridgeState(p.stp_port_state),p.stp_port_state==='blocking'?'warn':p.stp_port_state==='forwarding'?'ok':'neutral'),p.carrier==='1'&&p.stp_port_state==='blocking'?E('p',{},tr('生成树阻塞此端口以保护二层网络；可检查是否有重复连线。','Spanning tree has blocked this port; check for redundant cabling.')):null]):null,
  net.facts([[tr('MTU','MTU'),p.mtu??unknown],[tr('收 / 发包','RX / TX packets'),pair(a.rx_packets,a.tx_packets)],[tr('收 / 发错误','RX / TX errors'),pair(a.rx_errors,a.tx_errors)],[tr('收 / 发丢弃','RX / TX dropped'),pair(a.rx_dropped,a.tx_dropped)]])
 ]);
}

// Shared read-only port selector/detail. The switch settings page owns all
// configuration actions; the overview only consumes the existing status RPC.
function create(){
 const root=E('div',{class:'pg-switch-status'},[E('link',{rel:'stylesheet',href:L.resource('ponwrt/switch-ports.css')+'?v='+encodeURIComponent(L.env.resource_version||'2')})]);
 const grid=E('div',{class:'pg-switch-grid'}),detail=E('div',{class:'pg-switch-detail-slot'});
 root.append(grid,detail);let current=[],previous={},prior={},at=null,dt=NaN,selected=null,epoch=null;
 function choose(n){selected=n;draw();}
 function draw(){
  if(!current.some(p=>p.name===selected))selected=current[0]?.name||null;
  const focus=document.activeElement?.getAttribute('data-port');
  dom.content(grid,current.map(p=>portCard(p,p.name===selected,choose)));
  if(focus)Array.from(grid.querySelectorAll('[data-port]')).find(n=>n.dataset.port===focus)?.focus({preventScroll:true});
  const p=current.find(p=>p.name===selected);dom.content(detail,p?[port(p,prior[p.name],dt)]:[]);
 }
 function update(r){
  if(!r?.ok){current=[];previous={};prior={};at=null;epoch=null;dt=NaN;draw();dom.content(grid,E('p',{class:'pg-muted'},tr('物理端口状态暂不可读。','Physical port status unavailable.')));return;}
  current=Array.isArray(r.ports)?r.ports.filter(p=>p&&typeof p.name==='string'):[];prior=epoch===(r.boot_id??null)?previous:{};dt=Number.isFinite(r.sampled)&&Number.isFinite(at)?r.sampled-at:NaN;
  draw();previous=Object.fromEntries(current.map(p=>[p.name,p]));at=r.sampled;epoch=r.boot_id??null;
  if(!current.length)dom.content(grid,E('p',{class:'pg-muted'},tr('未检测到受支持的物理端口。','No supported physical ports detected.')));
 }
 return {node:root,update};
}
return baseclass.extend({portCard,port,ponInfo,create,unknown,on,off,value,names});
