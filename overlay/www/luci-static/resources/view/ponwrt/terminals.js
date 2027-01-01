// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require ui';
'require rpc';
'require poll';
'require ponwrt.page as page';
'require ponwrt.icons as icons';
'require ponwrt.controls as controls';
'require ponwrt.network-page as net';
'require ponwrt.basic.config as cfg';
'require ponwrt.basic.terminals-model as model';
'require ponwrt.traffic-sampler as traffic';
'require ponwrt.topology-editor as topologyEditor';
'require ponwrt.basic.topology-model as topologyModel';
const tr=net.tr;
const asText=v=>document.createTextNode(String(v??''));
const snapshot=rpc.declare({object:'ponwrt.terminals',method:'snapshot',reject:true});
const hintsRPC=rpc.declare({object:'luci-rpc',method:'getHostHints',reject:true});
const leasesRPC=rpc.declare({object:'luci-rpc',method:'getDHCPLeases',reject:true});
const upnpRPC=rpc.declare({object:'luci.upnp',method:'get_status',reject:true});
const configs=[model.aliasConfig,'network','dhcp','firewall','dropbear','uhttpd'];
const empty=()=>tr('暂未采样','Awaiting samples');
const pretty=(n,rate=false)=>{
 if(typeof n==='string'&&/^\d{1,20}$/.test(n))n=Number(n);
 if(n==null||!Number.isFinite(n)||n<0)return '—';
 const units=rate?['B/s','KiB/s','MiB/s','GiB/s']:['B','KiB','MiB','GiB','TiB'];let x=n,i=0;while(x>=1024&&i<units.length-1){x/=1024;i++;}return (i?x.toFixed(x<10?1:0):Math.round(x))+' '+units[i];
};
function tag(label,good=false){return E('span',{class:'pg-term-tag'+(good?' pg-term-good':'')},[E('span',{class:'pg-term-dot'}),label]);}
function button(label,fn,kind='secondary',disabled=false){return controls.button(label,{kind,disabled,onClick:fn});}
function to(route,label){return button(label,()=>{location.href=L.url(...route.split('/'));});}
function safeName(h){return typeof h==='string'&&h.length<=128&&!/[\u0000-\u001f\u007f]/.test(h)?h:'';}
function state(d){return d.state==='associated'?tr('Wi-Fi 已关联','Wi-Fi associated'):d.state==='reachable'?tr('当前可达','Reachable'):d.state==='learned'?tr('近期出现','Seen recently'):tr('近期邻居','Recent neighbor');}
function peerKind(k){return ({switch:tr('交换机','Switch'),ap:'AP',router:tr('路由器','Router'),other:tr('外部设备','External device')})[k]||tr('外部设备','External device');}
function pathLabel(x){
 if(x.kind==='wifi')return tr('光猫 AP','Router AP')+' · Wi-Fi · '+x.radio;
 if(!x.ingress)return x.kind==='multiple'?tr('多个接入端口','Multiple paths'):tr('接入位置待确认','Path unknown');
 const base=x.ingress.toUpperCase();
 if(x.stale)return base+' · '+tr('拓扑待更新','Topology changed');
 if(x.graphPath)return [base,...x.graphPath].join(' → ')+(x.remotePort?' · '+x.remotePort:'');
 if(!x.name)return base+(x.shared?tr(' → 外部设备（待识别）',' → External device (unknown)'):tr(' · 接入端口',' · Ingress port'));
 return base+' → '+x.name+(x.source==='manual'?tr('（手工）',' (manual)'):'')+(x.parent?' → '+x.parent:'')+(x.remotePort?' · '+x.remotePort+tr('（手工）',' (manual)'):x.infrastructure&&x.peerPort?' · '+x.peerPort:'');
}
function detailCard(icon,title,description,children,actions){return net.section(icon,title,description,[E('div',{class:'pg-term-card-body'},children.filter(Boolean)),E('div',{class:'pg-term-card-footer'},actions.filter(Boolean))]);}
function textField(label,value){return E('div',{class:'pg-term-fact'},[E('small',{},asText(label)),E('strong',{},asText(value??'—'))]);}
function msg(t){ui.addNotification(null,E('p',{},t));}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load(){return cfg.load(configs);},
 render(data){
  const root=E('div',{class:'pg-basic-network pg-terminals'},[net.styles(),page.header(tr('在线终端','Online devices'),tr('查看家庭设备的接入位置、地址和连接状态，集中管理常用设备。','Inspect home clients and manage their addresses and common settings.'))]);
  root.append(E('style',{},'.pg-terminals .pg-term-table{display:grid;gap:4px}.pg-term-row{box-sizing:border-box;display:grid;grid-template-columns:minmax(165px,1.5fr) minmax(130px,1fr) minmax(120px,1fr) minmax(85px,.6fr) minmax(145px,1fr);align-items:center;gap:12px;padding:10px;border:1px solid transparent;border-radius:9px;width:100%;text-align:left;background:transparent;color:inherit;cursor:pointer}.pg-term-row:hover,.pg-term-row[aria-pressed=true]{border-color:var(--pg-border,#555);background:var(--pg-surface-2,rgba(120,120,120,.07))}.pg-term-head{font-size:.76rem;opacity:.65;cursor:default}.pg-term-cell,.pg-term-id{min-width:0;display:flex;flex-direction:column;gap:4px;overflow-wrap:anywhere}.pg-term-id{flex-direction:row;align-items:center;gap:10px}.pg-term-id .pg-icon{width:24px;height:24px;flex:none}.pg-term-cell small,.pg-term-fact small{opacity:.68}.pg-term-tag{display:inline-flex;align-items:center;gap:6px;font-size:.8rem;border:1px solid var(--pg-border,#555);border-radius:999px;padding:3px 8px;width:max-content;max-width:100%;overflow-wrap:anywhere}.pg-term-dot{width:6px;height:6px;border-radius:50%;background:#888;flex:none}.pg-term-good .pg-term-dot{background:#79ad8d}.pg-term-summary{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.pg-term-detail-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;align-items:stretch}.pg-term-detail-grid>.pg-section{margin:0;display:flex;flex-direction:column;min-width:0}.pg-term-detail-grid>.pg-section>.pg-section-content{display:flex;flex-direction:column;flex:1;min-width:0}.pg-term-card-body{display:grid;gap:10px;align-content:start;min-width:0}.pg-term-card-body>p{margin:0}.pg-term-card-footer{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:auto;padding-top:14px;min-width:0}.pg-term-facts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.pg-term-fact{display:flex;flex-direction:column;gap:4px;min-width:0;overflow-wrap:anywhere}.pg-term-list{padding:0;margin:0;list-style:none;display:grid;gap:7px}.pg-term-map{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:8px 0;border-bottom:1px solid var(--pg-border,#555)}.pg-term-topology{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}.pg-term-topo-row{display:flex;gap:8px;align-items:center;min-width:0;flex-wrap:wrap;max-width:100%;border:1px solid var(--pg-line);border-radius:8px;padding:8px 10px}.pg-term-topo-row>.pg-icon{width:18px;height:18px;flex:none;color:var(--pg-muted)}.pg-term-topo-row>.pg-term-cell{max-width:100%}.pg-term-search{max-width:260px}.pg-term-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}.pg-term-note{font-size:.83rem;opacity:.75;line-height:1.5}@media(max-width:820px){.pg-term-row{grid-template-columns:minmax(120px,1.4fr) minmax(85px,1fr) minmax(65px,.7fr);gap:8px}.pg-term-row .pg-term-path,.pg-term-row .pg-term-traffic{display:none}.pg-term-detail-grid{grid-template-columns:1fr}}'));
  const query=E('input',{type:'search',class:'pg-term-search',placeholder:tr('名称 / MAC / IP','Name / MAC / IP'),'aria-label':tr('搜索终端','Search devices')});
  const hardwareControl=E('div',{});
  const stat=E('div',{class:'pg-term-summary','aria-live':'polite'}),table=E('div',{class:'pg-term-table'}),detail=E('div',{class:'pg-term-detail-grid'});
  const graph=topologyEditor.create({canWrite:()=>cfg.allowed(data,[model.aliasConfig]),legacyUplink:p=>model.uplinkProfile(data,p),legacyAttachment:(d,p)=>model.attachmentProfile(data,d,p),profile:d=>profile(d),reservation:d=>{const r=model.reservation(data,d,live,leases);const w=cfg.allowed(data,['network','dhcp']);return {...r,canEdit:r.canEdit&&w,can4:r.can4&&w,can6:r.can6&&w};},hostIdLabel:cfg.hostIdLabel,previewIPv6:model.previewIPv6,validateProfiles:async (entries,problem)=>!!(await prepareProfiles(entries,problem)),applyProfiles,onForget:forgetDevice,activity:d=>{const r=measured(d);return !!(r&&(r.up>0||r.down>0));},rate:d=>d&&traffic.topologyRate({inventory:live,sample:sampled},d),onSelect:d=>{if(d){selected=d.key;rows(false);}},onChange:()=>rows(false)});
  root.append(net.section('network',tr('网络拓扑','Network topology'),null,[graph.node]),net.section('devices',tr('设备列表','Device list'),tr('来自邻居表、交换机学习与本机无线关联；历史地址不当作实时在线。','Neighbors, switch learning and local radio association establish current presence.'),[stat,hardwareControl,table],[query]),detail);
  let live=null,hints={},dyn=null,leases=null,portSample=null,sampled=null,selected=null,inflight=false,lastMeta=0,nextDue=0,initialMac=new URLSearchParams(location.search).get('mac');
  function measured(d,softwareOnly=false){return traffic.terminalByDevice({inventory:live,sample:sampled},d,softwareOnly);}
  function sourceLabel(r){return r?.source==='qdma-g2'?tr('硬件卸载 · 部分流量','Hardware offload · partial traffic'):tr('软件连接 · 部分流量','Software connections · partial traffic');}
  function updateHardware(){
   const h=live?.hardwareAccounting;
   if(!h?.available){hardwareControl.replaceChildren();return;}
   const row=cfg.sections(data,model.aliasConfig,'defaults').find(x=>x['.name']==='main');
   const toggle=controls.toggle(h.enabled===true,{label:tr('硬件流量统计','Hardware traffic statistics'),disabled:!row||!cfg.allowed(data,[model.aliasConfig]),onChange:v=>{
    if(!row)return;
    const op=cfg.setOp(model.aliasConfig,'main',row,{hardware_accounting:v?'1':'0'});
    cfg.stage(data,[model.aliasConfig],op?[op]:[],[],{warning:tr('默认关闭。开启后登记 LAN1 的已识别设备与 PON IPv4 硬件转发流量；关闭停止登记和读取，本次开机的登记保留。','Off by default. Register identified LAN1 devices and PON IPv4 hardware traffic; disabling stops registration and reads, retaining owners until reboot.')});
   }});
   const state=h.enabled===false?tr('关闭','Off'):h.state==='valid'?tr('已登记 ','Registered ')+h.owners+' / '+h.capacity:h.state==='invalid'?tr('待重启','Restart needed'):h.state==='disabled'?tr('等待设备登记','Awaiting registration'):tr('读取中','Reading');
   hardwareControl.replaceChildren(E('div',{class:'pg-term-summary'},[E('strong',{},tr('硬件流量统计','Hardware traffic statistics')),toggle,tag(state,h.state==='valid'&&h.enabled===true)]));
  }
  function profile(d){
   const p=model.profile(data,d);
   if(!p.row&&!p.conflict){const other=cfg.sections(data,model.aliasConfig,'terminal').filter(x=>x.mac===d.mac);if(other.length===1){if(model.cleanAlias(other[0].alias))p.alias=other[0].alias;if(model.iconValid(other[0].icon)){p.icon=other[0].icon;p.iconExplicit=true;}else if(other[0].icon==='auto')p.iconAuto=true;}}
   if(!p.iconExplicit&&!p.iconAuto&&!p.conflict)try{const old=localStorage.getItem('ponwrt.client-icon.'+d.mac);if(model.iconValid(old)){p.icon=old;p.iconExplicit=true;}}catch(e){}
   if(!p.iconExplicit&&!p.conflict)p.icon=d.infrastructure&&['switch','ap','router'].includes(d.uplink?.kind)?d.uplink.kind:icons.infer(p.alias,safeName(hints[d.mac]?.name),d.uplink?.name,d.name,d.model);
   return p;
  }
  function label(d){const p=profile(d);return p.alias||(d.infrastructure?safeName(d.uplink?.name):'')||safeName(hints[d.mac]?.name)||d.mac;}
  function configWrite(cs){return cfg.allowed(data,cs);}
  function staged(cs,ops,preflight,warning){if(!ops)return msg(tr('核对设备状态与配置后再试，或打开专业模式。','Review the device and configuration, or use Professional mode.'));ui.hideModal();cfg.stage(data,cs,ops,[],{preflight,warning});}
  function locationOf(d,ds){const g=graph.location(d,ds);if(g?.stale)return d.routerPort?g:{kind:'unknown'};return g&&!g.unlinked&&!g.unverified?g:model.pathInfo(data,d,ds);}
  function editLocation(d,ds){
   const x=locationOf(d,ds),p=x.ingress;if(!p)return;
   const u=model.uplinkProfile(data,p),a=model.attachmentProfile(data,d,p);
   const name=cfg.input('text',u.name,{maxlength:40,placeholder:tr('例如 客厅交换机','e.g. Living room switch')});
   const kind=cfg.select([['switch',peerKind('switch')],['ap','AP'],['router',peerKind('router')],['other',peerKind('other')]],u.kind==='other'?'switch':u.kind);
   const parent=cfg.input('text',x.parent,{maxlength:40,placeholder:tr('例如 客厅 AP（可留空）','e.g. Living room AP (optional)')});
   const remotePort=cfg.input('text',x.remotePort,{maxlength:32,placeholder:tr('例如 Port 3（可留空）','e.g. Port 3 (optional)')});
   ui.showModal(tr('标注接入位置','Annotate access path'),[
    E('p',{},asText(tr('路由器接入端口：','Router ingress: ')+p.toUpperCase())),
    x.source==='lldp'?E('p',{},asText(tr('LLDP 发现：','LLDP discovery: ')+x.name+(x.peerPort?' · '+tr('邻居上联 ','Neighbor uplink ')+x.peerPort:''))):null,
    controls.field(tr('外部上联设备名称','External uplink name'),name),controls.field(tr('设备类型','Device type'),kind),
    E('small',{class:'pg-muted'},tr('上联名称应用于此路由端口；留空删除手工标注。LLDP 已发现的设备优先展示。','The uplink name applies to this router port. Clear it to remove the manual label. LLDP discovery takes precedence.')),
    x.infrastructure?null:controls.field(tr('后续接入设备（可选）','Further downstream device (optional)'),parent),
    x.infrastructure?null:controls.field(tr('终端所在端口（可选）','Terminal port (optional)'),remotePort),
    E('small',{class:'pg-muted'},tr('在交换机或 AP 管理页查看端口后，可手工标注终端位置。','Check the switch or AP management page, then label the client\'s port.')),
    E('div',{class:'pg-term-actions'},[button(tr('取消','Cancel'),ui.hideModal),button(tr('预览并应用','Review & apply'),()=>{
     const values={name:name.value.trim(),kind:kind.value,parent:x.infrastructure?'':parent.value.trim(),remotePort:x.infrastructure?'':remotePort.value.trim()},plan=model.topologyPlan(data,d,values,live);
     if(!plan)return msg(tr('请确认接入端口并填写有效名称。','Verify the ingress and enter a valid name.'));
     staged([model.aliasConfig],plan,async now=>cfg.canonical(model.topologyPlan(now,d,values,await snapshot().catch(()=>null)))===cfg.canonical(plan));
    },'primary')])]);
  }
  async function prepareProfiles(entries,problem){
   const plans=[],bindingChanges=[];
   for(const e of entries){
    const {d,name,kind,binding}=e,p=profile(d),l=model.lease(data,d),profileChanged=name!==p.alias||kind!==(p.iconExplicit?p.icon:'auto');
    const plan=profileChanged?model.profilePlan(data,d,name,kind):[];
    if(!plan){problem.textContent=tr('请填写有效名称和图标。','Enter a valid name and icon.');return null;}
    plans.push(...plan);
    if(binding.ip!==undefined&&binding.ip!==(l.ip||'')||binding.hostid!==undefined&&cfg.hostId(binding.hostid)!==(l.hostid||''))bindingChanges.push(e);
   }
   if(!bindingChanges.length)return {ops:plans,cs:[model.aliasConfig],preflight:null};
   let results;try{const [s,ls]=await Promise.all([snapshot().catch(()=>null),leasesRPC().catch(()=>null)]);results=bindingChanges.map(e=>model.reservationPlan(data,e.d,e.binding,s,ls));}catch(e){results=null;}
   const deny=()=>{problem.textContent=tr('请检查 IPv4 是否在 LAN 子网内、IPv6 后缀是否有效，以及地址是否已分配或绑定给其他设备。','Check the LAN IPv4 subnet, the IPv6 suffix and existing address assignments.');return null;};
   if(!results||results.some(r=>!r))return deny();
   const flat=results.flat();for(const k of ['ip','hostid','duid']){const values=flat.map(op=>op.values?.[k]).filter(Boolean);if(values.length!==new Set(values).size)return deny();}
   const preflight=async now=>{const [s,ls]=await Promise.all([snapshot().catch(()=>null),leasesRPC().catch(()=>null)]);return cfg.canonical(bindingChanges.map(e=>model.reservationPlan(now,e.d,e.binding,s,ls)))===cfg.canonical(results);};
   return {ops:[...plans,...flat],cs:[model.aliasConfig,'network','dhcp'],preflight};
  }
  async function applyProfiles(entries,problem){
   const plan=await prepareProfiles(entries,problem);if(!plan)return false;
   if(!plan.ops.length){ui.hideModal();return true;}
   staged(plan.cs,plan.ops,plan.preflight,plan.preflight?tr('固定地址在终端重新连接或续租后生效。','Fixed addresses take effect when the device reconnects or renews its lease.'):undefined);return true;
  }
  async function forgetDevice(d){
   const g=graph.forgetPlan(d);
   if(!g||!configWrite([model.aliasConfig]))return msg(tr('请先保存或撤销拓扑编辑，再重试。','Save or discard topology edits before trying again.'));
   const [inv,ls]=await Promise.all([snapshot().catch(()=>null),leasesRPC().catch(()=>null)]);
   const p=model.forgetPlan(data,d,false,inv,ls);
   if(!p)return msg(tr('设备身份或保存记录存在冲突，请刷新后重试。','Device identity or saved records conflict. Refresh and retry.'));
   const clear=E('input',{type:'checkbox'});clear.disabled=!(p.reservationAllowed&&configWrite([model.aliasConfig,'network','dhcp']));
   const scope=tr('将移除该 MAC 的拓扑卡片 ','Remove saved topology cards for this MAC: ')+g.removed+tr(' 个、坐标 ','; positions: ')+g.positionsRemoved+tr(' 项、名称/图标记录 ','; alias/icon records: ')+p.aliases+tr(' 项、接入位置记录 ','; path annotations: ')+p.attachments+tr(' 项。','.');
   const downstream=g.detached?tr('会断开 '+g.detached+' 个下游标注的连线及对应端口标记，但保留这些设备。','Detach '+g.detached+' downstream annotations and their port labels, keeping those devices.'):null;
   const warning=tr('不阻止设备联网，不清除实时地址或系统邻居表；仍被检测到的设备会自动重新出现。不会删除防火墙、DMZ 或端口映射。','Does not block connectivity or clear live addresses or system neighbors; detected devices may reappear automatically. Firewall, DMZ and port forwarding are retained.');
   const bindWarning=tr('如果取消固定地址，终端重新连接或续租后地址可能改变，依赖该地址的防火墙或端口映射可能需要手工调整。','Removing reservations may change the address on renew or reconnect; firewall or forwarding rules that depend on it may need manual updates.');
   const bindList=[...p.ips,...p.hostids.map(cfg.hostIdLabel)].join(' · ');
   const graphOnly=tr('拓扑与浏览器图标会先清理；配置采用原生回滚应用。若配置回滚，拓扑记录不会自动恢复，可再次执行本操作。','Topology and browser icon are cleared first; configuration uses native rollback. If configuration rolls back, topology is not automatically restored; retry this action.');
   ui.showModal(tr('忘记设备','Forget device'),[
    E('p',{},asText(label(d)+' · '+d.mac)),E('p',{},scope),downstream?E('p',{},downstream):null,
    E('p',{},warning),
    p.hasBinding?E('label',{class:'pg-basic-check'},[clear,tr(' 同时取消该设备固定 IPv4 / IPv6 地址（',' Also remove this device’s static IPv4 / IPv6 reservations (')+bindList+')']):null,
    p.hasBinding&&!p.reservationAllowed?E('p',{class:'pg-muted'},tr('此固定分配有冲突或不属于可安全修改的唯一记录，保持原状。','Reservation is conflicting or not a uniquely editable record; it will be retained.')):null,
    p.hasBinding?E('p',{class:'alert-message warning'},bindWarning):null,
    p.dependencies.length?E('p',{},tr('当前检测到地址相关规则：','Current address-related rules: ')+p.dependencies.join('、')):null,
    E('p',{class:'pg-muted'},tr('保留其他设备、共享上联和高级字段。浏览器本地旧图标也会清理。','Other devices, shared uplinks and advanced fields are preserved. Legacy browser icon is also cleared.')),
    E('div',{class:'pg-term-actions'},[button(tr('取消','Cancel'),ui.hideModal),button(tr('预览忘记操作','Review forget'),()=>{
     const removeBinding=clear.checked&&!clear.disabled,cs=removeBinding?[model.aliasConfig,'network','dhcp']:[model.aliasConfig];
     const plan=model.forgetPlan(data,d,removeBinding,inv,ls);
     if(!plan||!configWrite(cs))return msg(tr('配置或权限已改变，请刷新后重试。','Configuration or permission changed. Refresh and retry.'));
     const preflight=async now=>{const [s,l]=await Promise.all([snapshot().catch(()=>null),leasesRPC().catch(()=>null)]);const next=model.forgetPlan(now,d,removeBinding,s,l);return !!next&&cfg.canonical(next.ops)===cfg.canonical(plan.ops)&&cfg.canonical(graph.forgetPlan(d))===cfg.canonical(g);};
     ui.hideModal();
     cfg.stage(data,cs,plan.ops,[],{preflight,sideOnly:true,warning:[scope,downstream,warning,removeBinding?bindWarning:null,graphOnly].filter(Boolean).join(' '),beforeSave:async()=>{
      await graph.forget(d,g);
      try{localStorage.removeItem('ponwrt.client-icon.'+d.mac);}catch(e){}
      selected=null;rows(false);
     }});
    },'danger')])]);
  }
  function forward(d){
   const ip=model.lease(data,d).ip,proto=cfg.select([['tcp','TCP'],['udp','UDP']],'tcp'),outside=cfg.input('number','',{min:1,max:65535}),inside=cfg.input('number','',{min:1,max:65535});
   ui.showModal(tr('添加端口转发','Add port forwarding'),[E('p',{},asText(label(d)+' · '+ip)),controls.field(tr('协议','Protocol'),proto),controls.field(tr('外部端口','External port'),outside),controls.field(tr('设备端口','Device port'),inside),E('p',{class:'pg-muted'},tr('从 WAN 访问目标设备的指定端口；请选择需要开放的服务。','Allow WAN access to the selected port on this device.')),E('div',{class:'pg-term-actions'},[button(tr('取消','Cancel'),ui.hideModal),button(tr('预览并应用','Review & apply'),()=>{const p=proto.value,a=outside.value,b=inside.value,cs=['network','dhcp','firewall','dropbear','uhttpd'],plan=model.forwardPlan(data,d,ip,p,a,b,dyn,live);staged(cs,plan,async now=>{const [s,u]=await Promise.all([snapshot().catch(()=>null),upnpRPC().catch(()=>null)]);return cfg.canonical(model.forwardPlan(now,d,ip,p,a,b,u,s))===cfg.canonical(plan);},tr('此设置开放 WAN 入站到指定设备和端口。请核对服务并通过原生回滚应用。','This opens WAN inbound traffic to the selected device and port. Review the service and apply with rollback.'));},'primary')])]);
  }
  function rows(updateGraph=true){
   const ds=live?.ok&&Array.isArray(live.devices)?live.devices:[],term=query.value.trim().toLowerCase(),filtered=ds.filter(d=>[label(d),d.mac,...d.ips,d.network,...d.ports,pathLabel(locationOf(d,ds))].join(' ').toLowerCase().includes(term));
   if(!selected&&initialMac&&ds.length){const match=ds.filter(x=>x.mac===initialMac.toLowerCase());if(match.length===1)selected=match[0].key;initialMac=null;}
   stat.replaceChildren(tag(live?.ok?(live.complete?tr('已检测设备 ','Detected devices '):tr('部分设备 ','Partial devices '))+ds.length:tr('设备读取失败','Inventory unavailable'),!!live?.ok),tag(live?.flowComplete?tr('连接表已读取','Connections sampled'):tr('连接统计部分可用','Connection statistics partial')),tag(nextDue>Date.now()?tr('大表采样降频','Sampling large table less often'):tr('流量每 5 秒采样','Traffic samples every 5 s')));
   updateHardware();
   const topo=live?.topology;
   if(topo)stat.append(tag(topo.lldp==='ready'?tr('LLDP 已读取','LLDP sampled'):tr('LLDP 暂不可用','LLDP unavailable'),topo.lldp==='ready'));
   if(updateGraph)graph.update(live,label,portSample);
   table.replaceChildren(E('div',{class:'pg-term-row pg-term-head'},[E('span',{class:'pg-term-heading'},tr('终端名称','Device name')),E('span',{class:'pg-term-heading'},tr('IP 地址','IP addresses')),E('span',{class:'pg-term-heading pg-term-path'},tr('接入位置','Connection path')),E('span',{class:'pg-term-heading'},tr('连接数','Connections')),E('span',{class:'pg-term-heading pg-term-traffic'},tr('上行 / 下行','Up / down'))]));
   for(const d of filtered){
    const p=profile(d),loc=locationOf(d,ds),r=measured(d),m=E('div',{class:'pg-term-cell'},[E('strong',{},asText(label(d))),E('small',{},d.mac)]);
    const line=E('button',{type:'button',class:'pg-term-row','aria-pressed':String(selected===d.key)},[E('span',{class:'pg-term-id'},[icons.node(p.icon),m]),E('span',{class:'pg-term-cell'},[E('strong',{},d.ips.find(a=>cfg.ip4(a)!==null)||'—'),E('small',{},d.ips.find(a=>a.includes(':')&&!a.startsWith('fe80:'))||d.ips.find(a=>a.includes(':'))||'—')]),E('span',{class:'pg-term-cell pg-term-path'},[E('strong',{},pathLabel(loc)),loc.graphPath?E('small',{class:'pg-muted'},tr('手工拓扑','Manual topology')):null,tag(state(d),['associated','reachable'].includes(d.state))]),E('span',{},d.count==null?'—':(live.flowComplete?'':'≥')+d.count),E('span',{class:'pg-term-cell pg-term-traffic'},[E('strong',{},pretty(r?.up,true)+' / '+pretty(r?.down,true)),E('small',{},sourceLabel(r))])]);
    line.addEventListener('click',()=>{selected=selected===d.key?null:d.key;rows();});table.append(line);
   }
   if(!filtered.length)table.append(E('p',{class:'pg-muted'},live?.ok?tr('暂无匹配的终端。','No matching devices.'):tr('等待获取设备。','Waiting for device inventory.')));
   const d=ds.find(x=>x.key===selected);if(!d){detail.replaceChildren();return;}
   const p=profile(d),l=model.lease(data,d),r=measured(d),sw=measured(d,true),hw=r?.source==='qdma-g2',mappings=model.staticMappings(data,d),dynamic=model.dynamicMappings(dyn,d);
   const ip=l.ip,mayForward=!!ip&&model.currentOwner(live,d,ip)&&Array.isArray(dynamic)&&configWrite(['network','dhcp','firewall','dropbear','uhttpd']);
   const loc=locationOf(d,ds);
   const cards=[
    detailCard(p.icon,asText(label(d)),pathLabel(locationOf(d,ds)),[E('div',{class:'pg-term-facts'},[textField('MAC',d.mac),textField(tr('网络','Network'),d.network),textField('IPv4',d.ips.filter(a=>cfg.ip4(a)!==null).join(' · ')||'—'),textField('IPv6',d.ips.filter(a=>a.includes(':')).join(' · ')||'—'),textField(tr('接入位置','Access path'),pathLabel(loc)),loc.peerPort?textField(tr('外部设备上联端口','External device uplink'),loc.peerPort):null,loc.source||loc.manualAttachment?textField(tr('位置来源','Path source'),[loc.source==='lldp'?'LLDP':loc.source==='manual'?tr('手工标注','Manual label'):'',loc.manualAttachment&&loc.source!=='manual'?tr('终端端口手工标注','Manual terminal port'):''].filter(Boolean).join(' · ')):null,textField(tr('连接数','Connection count'),d.count==null?'—':(live.flowComplete?'':'≥')+d.count)]),tag(state(d),['reachable','associated'].includes(d.state))],[button(tr('在拓扑中定位','Locate in topology'),()=>graph.focus(d)),button(tr('忘记设备','Forget device'),()=>forgetDevice(d),'danger',!configWrite([model.aliasConfig]))]),
    detailCard('activity',tr('流量统计','Traffic statistics'),sourceLabel(r),[E('div',{class:'pg-term-facts'},[textField(tr('上行速率','Upload rate'),pretty(r?.up,true)),textField(tr('下行速率','Download rate'),pretty(r?.down,true)),textField(hw?tr('登记后上传','Uploaded since registration'):tr('本次观测上传','Observed uploaded'),pretty(r?.up_total)),textField(hw?tr('登记后下载','Downloaded since registration'):tr('本次观测下载','Observed downloaded'),pretty(r?.down_total))]),E('p',{class:'pg-term-note'},hw?tr('统计 LAN1 经 PON 的 IPv4 硬件卸载流量。','LAN1 to PON IPv4 hardware-offloaded traffic.'):tr('统计已测量的软件连接流量；本次观测从打开本页开始。','Measured software connection traffic; observation starts when this page opens.')),hw?E('div',{class:'pg-term-facts'},[textField(tr('软件上行','Software upload'),pretty(sw?.up,true)),textField(tr('软件下载','Software download'),pretty(sw?.down,true)),textField(tr('软件观测上传','Observed software upload'),pretty(sw?.up_total)),textField(tr('软件观测下载','Observed software download'),pretty(sw?.down_total))]):null],[button(tr('限速 · 待支持','Rate limit · planned'),()=>{},'secondary',true)]),
    detailCard('network',tr('固定地址','Address reservation'),null,[E('div',{class:'pg-term-facts'},[textField(tr('固定 IPv4','Reserved IPv4'),l.ips.join(' · ')||tr('未绑定','Unbound')),textField(tr('IPv6 固定后缀','IPv6 fixed suffix'),l.hostids.map(cfg.hostIdLabel).join(' · ')||tr('未绑定','Unbound'))]),E('p',{class:'pg-term-note'},tr('在拓扑的编辑设备中修改 IPv4 与 IPv6 静态分配。','Edit IPv4 and IPv6 reservations in the topology device editor.'))],[to('admin/ponwrt/basic/network/lan',tr('地址分配管理','Address allocation'))]),
    detailCard('route',tr('端口映射与 DMZ','Port forwarding & DMZ'),null,[tag(mappings.some(m=>m.dmz&&m.enabled)?tr('配置为 DMZ 主机','Configured DMZ host'):tr('未配置 DMZ','No configured DMZ')),E('ul',{class:'pg-term-list'},[...mappings,...(dynamic||[])].map(m=>E('li',{class:'pg-term-map'},[E('span',{},asText(m.name+' · '+m.proto+' '+m.outside+' → '+m.inside)),tag(m.source==='dynamic'?tr('UPnP 当前映射','Current UPnP mapping'):m.enabled?tr('已配置','Configured'):tr('已停用','Disabled'),m.enabled)]))),!mappings.length&&!dynamic?.length?E('p',{class:'pg-muted'},tr('暂无端口映射。','No port mappings.')):null,dynamic===null?E('p',{class:'pg-term-note'},tr('请刷新 UPnP 状态，或前往服务页检查。','Refresh UPnP status or check its service page.')):null],[button(tr('添加端口转发','Add port forwarding'),()=>forward(d),'add',!mayForward),to('admin/ponwrt/basic/network/firewall',tr('防火墙管理','Firewall management')),to('admin/ponwrt/basic/services/upnp',tr('自动映射管理','UPnP management'))])];
   detail.replaceChildren(...cards);
  }
  query.addEventListener('input',rows);
  async function refresh(){
   if(inflight||!root.isConnected||Date.now()<nextDue)return;inflight=true;const begin=Date.now();
   try{
    const meta=Date.now()-lastMeta>=20000;
    const [observation,h,u,w,ls]=await Promise.all([traffic.terminals(),meta?hintsRPC().catch(()=>null):Promise.resolve(hints),meta?upnpRPC().catch(()=>null):Promise.resolve(dyn),traffic.ports(),meta?leasesRPC().catch(()=>null):Promise.resolve(leases)]);
    if(meta){hints=Object.fromEntries(Object.entries(h||{}).map(([k,v])=>[k.toLowerCase(),v]));dyn=u;leases=ls;lastMeta=Date.now();}
    live=observation?.inventory??null;sampled=observation?.sample??null;portSample=topologyModel.portSample(portSample,w);nextDue=Date.now()+(!live?.flowComplete||Date.now()-begin>2500?15000:0);rows();
   }finally{inflight=false;}
  }
  rows();poll.add(refresh,5);window.setTimeout(refresh,100);return root;
 }
});
