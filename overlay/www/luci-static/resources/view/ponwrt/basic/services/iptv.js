// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require ui';
'require ponwrt.basic.service as b';
'require ponwrt.routes as routes';
const read=rpc.declare({object:'ponwrt.iptv',method:'status',reject:true});
const preview=rpc.declare({object:'ponwrt.iptv',method:'preview',params:['request'],reject:true});
const apply=rpc.declare({object:'ponwrt.iptv',method:'apply',params:['token'],reject:true});
const keep=rpc.declare({object:'ponwrt.iptv',method:'confirm',params:['token'],reject:true});
const revert=rpc.declare({object:'ponwrt.iptv',method:'rollback',params:['token'],reject:true});
const MODES=[['off','普通网络直播 / 停用专用 IPTV','HTTP(S) 单播 OTT 直接播放；撤销本页专用 IPTV'],['bridge','机顶盒专口','专用 VLAN 桥接'],['direct','原生组播','优先给支持组播的客户端'],['http','HTTP 转播','手机或电视客户端']];
const names=rows=>(Array.isArray(rows)?rows:[]).map(x=>typeof x==='string'?x:x?.name).filter(x=>typeof x==='string');
function choices(rows,v){return b.choose([['','请选择'],...(rows||[]).map(r=>typeof r==='string'?[r,r]:[r.name,r.device?r.name+'（'+r.device+'）':r.name])],v||'');}
function addresses(st,iface){const r=(st.interfaces||[]).find(x=>x.name===iface);return (r?.ipv4||[]).map(v=>typeof v==='string'?v.split('/')[0]:v.address).filter(b.ipv4);}
function service(v){const running=typeof v==='boolean'?v:typeof v?.running==='boolean'?v.running:null;return b.pill(running===null?'未知':running?'运行中':'停止',running===null?'unknown':running?'live':'off');}
function label(v){return MODES.find(([x])=>x===v)?.[1]||'状态未知';}
function guideLink(path,label){
 const n=E('span',{},label);
 ui.menu.load().then(tree=>{
  if(routes.visible(tree,path))n.replaceChildren(E('a',{href:L.url(path)},label));
 }).catch(()=>{});
 return n;
}
function clientGuide(){
 const base='admin/ponwrt/basic/services/iptv/';
 return E('div',{class:'pg-iptv-client-guide'},[
  b.textNote('OTT 单播：授权 HTTP/HTTPS 频道通过现有宽带直接观看，无需修改 VLAN 或开启组播。'),
  E('p',{class:'pg-basic-muted'},[guideLink(base+'channels','频道'),'：导入或订阅 M3U；',guideLink(base+'client','客户端'),'：启用后打开独立网页播放器。'])
 ]);
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:()=>read().catch(()=>null),
 render(st){
 if(!st)return b.layout('IPTV 接入','独立电视、电脑或手机客户端。',[b.card('状态',null,[b.empty('无法读取 IPTV 状态；禁止修改。')])],[b.button('重新读取',b.reload)]);
 const s=st.state||{},pending=st.pending,write=b.W();
 const status=b.card('当前接入',null,[b.facts([['模式',b.pill(label(s.mode),s.mode==='off'?'off':MODES.some(([m])=>m===s.mode)?'neutral':'unknown')],['组播代理',service(st.services?.igmpproxy)],['HTTP 转播',service(st.services?.udpxy)]]),
  st.conflict||st.error||st.errors?.length?b.textNote('检测到当前 IPTV 状态异常，请查看专业模式详细诊断。'):null]);
 if(pending){
  const token=pending.token||pending.id;
  const valid=typeof token==='string'&&token.length>0;
  const finish=(fn,msg)=>b.confirm(msg,'只有已确认新网络仍可连接、业务正常时才保留配置；否则撤销。未确认会由路由器自动回滚。',async()=>{
   const r=await fn(token);if(!r?.ok)b.fail('未收到操作成功确认；请刷新状态。');b.reload();
  });
  const time=E('strong',{},'路由器负责自动回滚');
  let expiry=Number(pending.expires||pending.deadline||0);if(expiry&&expiry<1e11)expiry*=1000;
  if(expiry)time.textContent='剩余约 '+Math.max(0,Math.ceil((expiry-Date.now())/1000))+' 秒';
  return b.layout('IPTV 接入','有等待确认的先前变更。',[b.card('确认或回滚变更',null,[time,b.textNote('请检查当前管理连接与 IPTV。不要关闭页面前误以为已经确认。'),
   b.actions(b.button('保留配置',()=>finish(keep,'确认保留配置？'),true,write&&valid&&(!expiry||expiry>Date.now())),b.button('立即回滚',()=>finish(revert,'撤销变更？'),false,write&&valid),b.button('刷新',b.reload))]),status]);
 }
 let mode=MODES.some(([v])=>v===s.mode)?s.mode:'off';
 // These choices come from the backend's actual board, netifd, UCI and
 // firewall validation. Never reuse one unfiltered interface list.
 const e=st.eligible||{},eligible=e.ports||[],pon=e.pon||[],ups=e.upstream||[],downs=e.downstream||[];
 const port=choices(eligible,s.mode==='bridge'?s.port:''),uplink=choices(pon,s.uplink|| (pon.length===1?pon[0].name:''));
 const serviceVlan=b.input(s.service_vlan||'','运营商提供的 1–4094'),multicast=b.input(s.multicast_vlan||'','可选'),igmp=b.input(s.igmp_vlan||'','可选');
 const setup=b.choose([['existing','使用已建立的专用上游'],['create','在此创建独立 IPTV 上游']],s.create||!ups.length?'create':'existing');
 const upstream=choices(ups,s.upstream|| (ups.length===1?ups[0].name:''));const downstream=downs.some(r=>r.name==='lan'&&r.device==='br-lan')?'lan':'';
 const createPon=choices(pon,s.create?.pon|| (pon.length===1?pon[0].name:''));
 const vid=b.input(s.create?.vid||'','运营商提供的 1–4094'),proto=b.choose([['dhcp','自动获取 IPv4（DHCP）'],['static','运营商分配的静态 IPv4']],s.create?.proto||'dhcp');
 const staticIP=b.input(s.create?.ipaddr||'','运营商分配的 IPv4'),prefix=b.input(s.create?.prefix||'','前缀长度 1–30');
 const staticFields=b.fields(b.field('静态 IPv4 地址',staticIP),b.field('IPv4 前缀长度',prefix));
 const sources=b.area((s.sources||[]).join('\n'),'例如运营商提供的组播源网络 CIDR',3);
 const listen=b.choose([['','请选择']],s.listen_addr),httpPort=b.input(s.mode==='http'?s.port||'4022':'4022');
 function refreshAddr(){const prev=listen.value||s.listen_addr;listen.replaceChildren(E('option',{value:''},'请选择'));for(const a of addresses(st,downstream))listen.append(E('option',{value:a},a));if(addresses(st,downstream).includes(prev))listen.value=prev;else if(addresses(st,downstream).length===1)listen.value=addresses(st,downstream)[0];}
 refreshAddr();
 const off=E('div',{},[b.textNote('HTTP(S) 单播直接使用已有宽带。选择该模式无需专用 VLAN 或组播代理；切换自其他专用模式时仅撤销本页已管理的 IPTV，不改宽带或用户手工网络。'),clientGuide()]);
 function checked(label){const x=E('input',{type:'checkbox'});return {x,row:E('label',{class:'pg-basic-row'},[x,E('span',{},label)])};}
 const management=checked('我已通过另一个有线 LAN 口管理光猫，且机顶盒专口不再用于管理');
 const operator=checked('这些 VLAN 和接入参数由运营商提供，我有权使用此 IPTV 业务');
 // A read-only session must never get editable fields, including the
 // currently hidden modes. Mode changes only affect disclosure, not ACL.
 const editControls=[port,uplink,serviceVlan,multicast,igmp,setup,upstream,createPon,vid,proto,staticIP,prefix,sources,listen,httpPort,management.x,operator.x];
 for(const x of editControls)x.disabled=!write;
 const bridge=E('div',{},[b.textNote('机顶盒独占实际物理 LAN 端口；保留另一个已连接管理端口。虚拟接口、WAN 和已有其他用途的端口不会列出。'),b.fields(b.field('机顶盒 LAN 口',port),b.field('实际运营商上联设备',uplink),b.field('业务 VLAN',serviceVlan),b.field('组播 VLAN',multicast,'与业务 VLAN 相同则留空'),b.field('IGMP VLAN',igmp,'留空使用已有组播/业务 VLAN')),management.row]);
 const existing=E('div',{},[b.field('已建立的 IPTV 上游接口',upstream,'仅列出已上线且具有独立防火墙区域的 PON VLAN 接口；宽带 WAN 不可选。'),!ups.length?b.textNote('没有符合普通模式要求的现有上游。请选择在此创建独立 IPTV 上游。'):null]);
 const creation=E('div',{},[b.fields(b.field('实际 PON 光口',createPon),b.field('IPTV 业务 VLAN',vid),b.field('IPv4 获取方式',proto)),staticFields,b.textNote('不猜测 VLAN、不修改宽带凭据、LAN 或默认路由/DNS。静态地址仅支持同网段普通接入；运营商要求额外网关、认证、DHCP 专用选项或复杂 VLAN 时请使用专业模式。获取有效地址失败将自动撤销整个变更。')]);
 const routed=E('div',{},[b.field('IPTV 上游配置',setup),existing,creation,b.facts([['观看设备所在网络',downstream?'LAN · br-lan'+(addresses(st,downstream).length?' · '+addresses(st,downstream).join(' / '):''):'未检测到合规的家庭 LAN']]),b.textNote('组播/HTTP 转播固定在家庭 LAN 网桥，所有家庭 LAN 设备均可使用，不需要选择某个物理交换机口。')]);
 const direct=E('div',{},[b.field('运营商源网络（每行一个 IPv4 CIDR）',sources,'只填写运营商明确提供的源网络；不允许 0.0.0.0/0。')]);
 const http=E('div',{},[b.fields(b.field('LAN 监听地址',listen,'仅监听所选 LAN 地址'),b.field('HTTP 端口',httpPort)),b.textNote('转播确认后，在「频道」管理私网订阅。')]);
 function syncUp(){creation.hidden=setup.value!=='create';existing.hidden=setup.value==='create';staticFields.hidden=proto.value!=='static';}
 setup.addEventListener('change',syncUp);proto.addEventListener('change',syncUp);syncUp();
 const buttons=E('div',{class:'pg-basic-mode-choices'});
 function sync(){off.hidden=mode!=='off';operator.row.hidden=!['bridge','direct','http'].includes(mode);bridge.hidden=mode!=='bridge';routed.hidden=!['direct','http'].includes(mode);direct.hidden=mode!=='direct';http.hidden=mode!=='http';buttons.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.mode===mode)));}
 for(const [v,title,desc] of MODES){const x=E('button',{type:'button',class:'btn pg-basic-mode','data-mode':v,disabled:!write||null},[b.icon(({off:'tv',bridge:'network',direct:'route',http:'tv'})[v]),E('strong',{},title),E('small',{},desc)]);x.onclick=()=>{mode=v;sync();};buttons.append(x);}

 function request(){
  const o={mode,guided:true};if(mode==='off')return o;
  if(mode==='bridge'){
   if(!management.x.checked||!operator.x.checked)b.fail('请确认独立管理端口和运营商授权。');
   if(!names(eligible).includes(port.value)||!names(pon).includes(uplink.value)||!b.integer(serviceVlan.value,1,4094)||[multicast.value,igmp.value].some(x=>x&&!b.integer(x,1,4094))||multicast.value===serviceVlan.value)b.fail('请选择可用专口、实际上联和有效 VLAN。共享 VLAN 请留空。');
   return {...o,management_confirm:true,operator_confirm:true,port:port.value,uplink:uplink.value,service_vlan:serviceVlan.value,multicast_vlan:multicast.value,igmp_vlan:igmp.value};
  }
  if(downstream!=='lan')b.fail('未检测到合规的家庭 LAN；请检查网络配置，复杂布局使用专业模式。');
  o.downstream=downstream;
  if(!operator.x.checked)b.fail('请确认运营商授权及提供的实际参数。');
  if(setup.value==='create'){
   if(!names(pon).includes(createPon.value)||!b.integer(vid.value,1,4094))b.fail('请选择实际光口并填写运营商提供的业务 VLAN。');
   o.operator_confirm=true;o.create={pon:createPon.value,vid:vid.value,proto:proto.value};
   if(proto.value==='static'){
    if(!b.ipv4(staticIP.value)||!b.integer(prefix.value,1,30))b.fail('请填写运营商分配的静态 IPv4 及前缀。');
    o.create.ipaddr=staticIP.value;o.create.prefix=prefix.value;
   }
  }else{if(!names(ups).includes(upstream.value)||upstream.value===downstream)b.fail('请选择合规的独立 IPTV 上游接口。');o.upstream=upstream.value;}
  if(mode==='direct'){
   o.sources=sources.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
   if(!o.sources.length||o.sources.some(x=>{const a=x.split('/');return a.length!==2||!b.ipv4(a[0])||!b.integer(a[1],1,32);}))b.fail('请输入正确的运营商源网络 CIDR。');
  }else{
   if(!addresses(st,downstream).includes(listen.value)||!b.port(httpPort.value))b.fail('请选择确实存在的 LAN 地址和有效 HTTP 端口。');
   o.listen_addr=listen.value;o.port=httpPort.value;
  }return o;
 }
 const go=b.button('预览变更',async()=>{
  if(!write)b.fail('没有写入权限');await b.clean();const req=request(),r=await preview(JSON.stringify(req));if(!r?.ok||typeof r.token!=='string'||!r.token)b.fail((r?.errors||[]).join('；')||'预览未通过。请核对实际接口、VLAN、地址或专业模式中的现有配置。');
  const facts=Array.isArray(r.changes)?r.changes.map(v=>typeof v==='string'?v:JSON.stringify(v)):[];
  const cancel=b.button('取消',()=>ui.hideModal());
  const start=b.button('应用并等待确认',async()=>{
   await b.clean();const a=await apply(r.token);ui.hideModal();if(!a?.ok)b.fail('应用未确认成功。请刷新状态或等待路由器自动回滚。');b.reload();
  },true,write);
  ui.showModal('复核 IPTV 变更',[E('p',{},'确认后开始 90 秒左右的回滚保护。仅应用已预览的变更。必要时等待自动回滚。'),E('ul',{},facts.map(x=>E('li',{},x))),b.actions(cancel,start)]);
 },true,write&&!st.conflict);
 const syncGo=()=>{go.hidden=mode==='off'&&s.mode==='off';};buttons.addEventListener('click',syncGo);sync();syncGo();
 return b.layout('IPTV 接入','选择一种接入方式，不内置播放器。',[
  status,b.card('选择观看方式','普通网络直播无需配置，三种专用接入互斥。参数以运营商实际提供为准。',[buttons,off,bridge,routed,direct,http,operator.row,go]),
  b.card('如何观看',null,[b.textNote('机顶盒：插入专口。组播：优先用 VLC、IINA 或 Kodi 直接打开授权 M3U。手机或不支持组播的设备：使用已确认的 HTTP 转播和私网订阅。'),clientGuide()])],[b.button('重新读取',b.reload)]);
 }
});
