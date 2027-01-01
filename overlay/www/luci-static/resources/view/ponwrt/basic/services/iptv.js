// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require ui';
'require ponwrt.basic.service as b';
'require ponwrt.routes as routes';
'require ponwrt.basic.iptv-native as native';
const read=rpc.declare({object:'ponwrt.iptv',method:'status',reject:true});
const preview=rpc.declare({object:'ponwrt.iptv',method:'preview',params:['request'],reject:true});
const apply=rpc.declare({object:'ponwrt.iptv',method:'apply',params:['token'],reject:true});
const keep=rpc.declare({object:'ponwrt.iptv',method:'confirm',params:['token'],reject:true});
const revert=rpc.declare({object:'ponwrt.iptv',method:'rollback',params:['token'],reject:true});
const MODES=[['off','普通网络直播','HTTP(S) 单播 OTT 直接播放'],['bridge','机顶盒专口','专用 VLAN 桥接'],['direct','原生组播','优先给支持组播的客户端'],['http','HTTP 转播','手机或电视客户端'],['native','运营商 App 专网','通过 IPTV 专网访问运营商 App']];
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
  b.textNote('OTT 单播：通过当前宽带直接播放 HTTP/HTTPS 频道。'),
  E('p',{class:'pg-basic-muted'},[guideLink(base+'channels','频道'),'：导入或订阅 M3U；',guideLink(base+'client','客户端'),'：启用后打开独立网页播放器。'])
 ]);
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:()=>read().catch(()=>null),
 render(st){
 if(!st)return b.layout('IPTV 接入','独立电视、电脑或手机客户端。',[b.card('状态',null,[b.empty('无法读取 IPTV 状态，请重新读取。')])],[b.button('重新读取',b.reload)]);
 const s=st.state||{},pending=st.pending,write=b.W(),legacy=st.services?.rtp2httpd?.draft||{};
 function interfaceStatus(name){
  const i=(st.interfaces||[]).find(x=>x.name===name),a=addresses(st,name);
  return E('div',{class:'pg-iptv-native-status'},[b.pill(i?.up===true?'已接入':i?.up===false?'未接入':'待检测',i?.up===true?'live':i?.up===false?'off':'unknown'),a.length?E('small',{},a.join(' / ')):null].filter(Boolean));
 }
 const nativeStatus=s.mode==='native'?b.facts([['业务接入',interfaceStatus('pwiptvb')],['运营商专网地址',String((s.native?.destinations||[]).length)+' 个地址段'],['组播接入',s.native?.multicast?interfaceStatus('pwiptvm'):b.pill('关闭','off')]]):null;
 const status=b.card('当前接入',null,[b.facts([['模式',b.pill(label(s.mode),s.mode==='off'?'off':MODES.some(([m])=>m===s.mode)?'neutral':'unknown')],['组播代理',service(s.ipv6?st.services?.omcproxy:st.services?.igmpproxy)],['HTTP 转播 · rtp2httpd',service(st.services?.rtp2httpd??st.services?.udpxy)],...(st.services?.rtp2httpd?.reconfigure?[['转播设置','旧版转播配置已更新，请重新设置接入']]:[])]),nativeStatus,
  st.conflict||st.error||st.errors?.length?b.textNote('当前 IPTV 配置需要检查。请查看专业模式接入状态后重试。'):null]);
 if(pending){
  const token=pending.token||pending.id;
  const valid=typeof token==='string'&&token.length>0;
  const finish=(fn,msg)=>b.confirm(msg,'检查网络与 IPTV 后保留设置，否则可撤销；超时自动回滚。',async()=>{
   const r=await fn(token);if(!r?.ok)b.fail('操作未完成，请刷新状态。');b.reload();
  });
  const time=E('strong',{},'路由器负责自动回滚');
  let expiry=Number(pending.expires||pending.deadline||0);if(expiry&&expiry<1e11)expiry*=1000;
  if(expiry)time.textContent='剩余约 '+Math.max(0,Math.ceil((expiry-Date.now())/1000))+' 秒';
  return b.layout('IPTV 接入','有等待确认的先前变更。',[b.card('确认或回滚变更',null,[time,b.textNote('请检查管理连接和 IPTV 播放，再选择保留或回滚。'),
   b.actions(b.button('保留配置',()=>finish(keep,'确认保留配置？'),true,write&&valid&&(!expiry||expiry>Date.now())),b.button('立即回滚',()=>finish(revert,'撤销变更？'),false,write&&valid),b.button('刷新',b.reload))]),status]);
 }
 let mode=MODES.some(([v])=>v===s.mode)?s.mode:'off';
 // These choices come from the backend's actual board, netifd, UCI and
 // firewall validation. Never reuse one unfiltered interface list.
 const e=st.eligible||{},eligible=e.ports||[],pon=e.pon||[],ups=e.upstream||[],downs=e.downstream||[];
 const selected=s.mode==='bridge'?(s.ports||[s.port]):[];
 const access=b.choose([['dedicated','机顶盒专口'],['trunk','单线复用（带标签）']],s.access||'dedicated');
 const cards=eligible.map(r=>{const name=typeof r==='string'?r:r.name;const c=b.checkbox(name,selected.includes(name));return {...c,name};});
 const ports=E('div',{class:'pg-basic-iptv-ports'},cards.map(c=>c.node));
 const trunk=choices(e.trunks||eligible,s.mode==='bridge'&&s.access==='trunk'?selected[0]:'');
 const snooping=b.checkbox('启用组播侦听（IGMP / MLD）',s.snooping===true||s.snooping==null&&s.access==='trunk'&&!!s.multicast_vlan);
 const querier=b.checkbox('启用组播查询器',s.querier===true);
 const uplink=choices(pon,s.uplink|| (pon.length===1?pon[0].name:''));
 const serviceVlan=b.input(s.service_vlan||'','运营商提供的 1–4094'),multicast=b.input(s.multicast_vlan||'','可选'),igmp=b.input(s.igmp_vlan||'','可选');
 const setup=b.choose([['existing','使用已建立的专用上游'],['create','在此创建独立 IPTV 上游']],s.create||!ups.length?'create':'existing');
 const upstream=choices(ups,s.upstream|| (names(ups).includes(legacy.upstream)?legacy.upstream:ups.length===1?ups[0].name:''));const downstream=downs.some(r=>r.name==='lan'&&r.device==='br-lan')?'lan':'';
 const createPon=choices(pon,s.create?.pon|| (pon.length===1?pon[0].name:''));
 const vid=b.input(s.create?.vid||'','运营商提供的 1–4094'),proto=b.choose([['dhcp','自动获取 IPv4（DHCP）'],['static','运营商分配的静态 IPv4']],s.create?.proto||'dhcp');
 const staticIP=b.input(s.create?.ipaddr||'','运营商分配的 IPv4'),prefix=b.input(s.create?.prefix||'','前缀长度 1–30');
 const staticFields=b.fields(b.field('静态 IPv4 地址',staticIP),b.field('IPv4 前缀长度',prefix));
 const sources=b.area((s.sources||[]).join('\n'),'例如运营商提供的组播源网络 CIDR',3);
 const ipv6=b.checkbox('同时启用 IPv6 组播（IGMPv3 / MLDv2）',s.ipv6===true),sources6=b.area((s.sources6||[]).join('\n'),'例如 2001:db8:1234::/48',3);
 const listen=b.choose([['','请选择']],s.listen_addr||legacy.listen_addr),httpPort=b.input(s.mode==='http'?s.port||'4022':legacy.port||'4022');
 function refreshAddr(){const prev=listen.value||s.listen_addr||legacy.listen_addr;listen.replaceChildren(E('option',{value:''},'请选择'));for(const a of addresses(st,downstream))listen.append(E('option',{value:a},a));if(addresses(st,downstream).includes(prev))listen.value=prev;else if(addresses(st,downstream).length===1)listen.value=addresses(st,downstream)[0];}
 refreshAddr();
 const off=E('div',{},[b.textNote('单播 HTTP/HTTPS 直播使用当前宽带，选择此模式可关闭专用 IPTV。'),clientGuide()]);
 function checked(label){const x=E('input',{type:'checkbox'});return {x,row:E('label',{class:'pg-basic-row'},[x,E('span',{},label)])};}
 const relayOn=b.checkbox('同时启用 HTTP 转播',!!s.relay),relay6=b.checkbox('接收 IPv6 组播',s.relay?.ipv6===true);
 const relayIP=b.input(s.relay?.ipaddr||'','运营商提供的静态 IPv4'),relayPrefix=b.input(s.relay?.prefix||'','1–30');
 const relayAddrs=addresses(st,downstream);
 const relayListen=b.choose([['','请选择'],...relayAddrs.map(a=>[a,a])],s.relay?.listen_addr||(relayAddrs.length===1?relayAddrs[0]:''));
 const relayPort=b.input(s.relay?.port||'4022');
 const relayFields=E('div',{},[b.fields(b.field('IPTV 静态 IPv4',relayIP),b.field('IPv4 前缀长度',relayPrefix),b.field('家庭 LAN 监听地址',relayListen),b.field('HTTP 端口',relayPort)),relay6.node,b.textNote('机顶盒保持原有接入方式，家庭 LAN 中的手机或电视可同时通过 HTTP 转播观看。')]);
 function syncRelay(){relayFields.hidden=!relayOn.input.checked;}
 relayOn.input.addEventListener('change',syncRelay);syncRelay();
 const management=checked('我已通过另一个有线 LAN 口管理光猫，且机顶盒专口不再用于管理');
 // A read-only session must never get editable fields, including the
 // currently hidden modes. Mode changes only affect disclosure, not ACL.
 const editControls=[access,trunk,snooping.input,querier.input,...cards.map(c=>c.input),uplink,serviceVlan,multicast,igmp,setup,upstream,createPon,vid,proto,staticIP,prefix,sources,ipv6.input,sources6,listen,httpPort,management.x,relayOn.input,relay6.input,relayIP,relayPrefix,relayListen,relayPort];
 for(const x of editControls)x.disabled=!write;
 const dedicatedField=b.field('机顶盒 LAN 口（可多选）',ports);
 const trunkField=b.field('单线复用 LAN 口',trunk,'下游交换机将业务 VLAN 设置为 Tagged。');
 const igmpField=b.field('IGMP VLAN',igmp,'留空使用已有组播/业务 VLAN');
 const bridge=E('div',{},[b.textNote('机顶盒专口使用独立网桥；单线复用保留普通 LAN，同时传递 IPTV 业务 VLAN。'),b.fields(b.field('交接方式',access),dedicatedField,trunkField,b.field('实际运营商上联设备',uplink),b.field('业务 VLAN',serviceVlan),b.field('组播 VLAN',multicast,'与业务 VLAN 相同则留空'),igmpField),snooping.node,querier.node,relayOn.node,relayFields,management.row]);
 function syncBridge(){
  const tagged=access.value==='trunk';dedicatedField.hidden=tagged;trunkField.hidden=!tagged;igmpField.hidden=tagged;
  if(tagged&&multicast.value){snooping.input.checked=true;snooping.input.disabled=true;}else snooping.input.disabled=!write;
  querier.input.disabled=!write||!snooping.input.checked;
  if(!snooping.input.checked)querier.input.checked=false;
 }
 access.addEventListener('change',syncBridge);multicast.addEventListener('input',syncBridge);snooping.input.addEventListener('change',syncBridge);syncBridge();
 const existing=E('div',{},[b.field('已建立的 IPTV 上游接口',upstream,'选择已启用且独立配置的 IPTV PON VLAN 接口。'),!ups.length?b.textNote('请选择创建新的 IPTV 上游接口。'):null]);
 const creation=E('div',{},[b.fields(b.field('实际 PON 光口',createPon),b.field('IPTV 业务 VLAN',vid),b.field('IPv4 获取方式',proto)),staticFields,b.textNote('填写运营商提供的 VLAN 和接入参数。静态地址填入同网段地址。运营商 App 的认证和专网地址可在专网接入方式设置。')]);
 const routed=E('div',{},[b.field('IPTV 上游配置',setup),existing,creation,ipv6.node,b.facts([['观看设备所在网络',downstream?'LAN · br-lan'+(addresses(st,downstream).length?' · '+addresses(st,downstream).join(' / '):''):'未检测到合规的家庭 LAN']]),b.textNote('组播和 HTTP 转播通过家庭 LAN 网桥提供给所有局域网设备。')]);
 const nativeSetup=native.build(st,write);
 const v6field=b.field('运营商 IPv6 源网络（每行一个 CIDR）',sources6);const direct=E('div',{},[b.field('运营商源网络（每行一个 IPv4 CIDR）',sources),v6field]);
 function sync6(){v6field.hidden=!ipv6.input.checked;sources6.disabled=!write||!ipv6.input.checked;}ipv6.input.addEventListener('change',sync6);sync6();
 const http=E('div',{},[b.fields(b.field('LAN 监听地址',listen,'仅监听所选 LAN 地址'),b.field('HTTP 端口',httpPort)),b.textNote('转播确认后，在「频道」管理私网订阅。')]);
 function syncUp(){creation.hidden=setup.value!=='create';existing.hidden=setup.value==='create';staticFields.hidden=proto.value!=='static';}
 setup.addEventListener('change',syncUp);proto.addEventListener('change',syncUp);syncUp();
 const buttons=E('div',{class:'pg-basic-mode-choices'});
 function sync(){off.hidden=mode!=='off';bridge.hidden=mode!=='bridge';routed.hidden=!['direct','http'].includes(mode);direct.hidden=mode!=='direct';http.hidden=mode!=='http';nativeSetup.node.hidden=mode!=='native';buttons.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.mode===mode)));}
 for(const [v,title,desc] of MODES){const x=E('button',{type:'button',class:'btn pg-basic-mode','data-mode':v,disabled:!write||null},[b.icon(({off:'tv',bridge:'network',direct:'route',http:'tv',native:'devices'})[v]),E('strong',{},title),E('small',{},desc)]);x.onclick=()=>{mode=v;sync();};buttons.append(x);}

 function request(){
  const o={mode,guided:true};if(mode==='off')return o;
  if(mode==='bridge'){
   if(!management.x.checked)b.fail('请确认独立管理端口。');
   const tagged=access.value==='trunk',chosen=tagged?[trunk.value]:cards.filter(c=>c.input.checked).map(c=>c.name);
   const ig=tagged?'':igmp.value;
   if(!chosen.length||chosen.some(p=>!names(tagged?(e.trunks||eligible):eligible).includes(p))||!names(pon).includes(uplink.value)||!b.integer(serviceVlan.value,1,4094)||[multicast.value,ig].some(x=>x&&!b.integer(x,1,4094))||multicast.value===serviceVlan.value)b.fail('请选择可用专口、实际上联和有效 VLAN。共享 VLAN 请留空。');
   const bridgeReq={...o,management_confirm:true,ports:chosen,access:access.value,snooping:snooping.input.checked,querier:querier.input.checked,uplink:uplink.value,service_vlan:serviceVlan.value,multicast_vlan:multicast.value,igmp_vlan:ig};
   if(relayOn.input.checked){
    if(!b.ipv4(relayIP.value)||!b.integer(relayPrefix.value,1,30)||!relayAddrs.includes(relayListen.value)||!b.integer(relayPort.value,1024,65535))b.fail('请填写 IPTV 静态 IPv4、前缀，选择家庭 LAN 地址和有效 HTTP 端口。');
    bridgeReq.relay={ipaddr:relayIP.value,prefix:relayPrefix.value,listen_addr:relayListen.value,port:relayPort.value,ipv6:relay6.input.checked};
   }
   return bridgeReq;
  }
  if(downstream!=='lan')b.fail('未检测到合规的家庭 LAN；请检查网络配置，复杂布局使用专业模式。');
  o.downstream=downstream;
  if(mode==='native'){o.native=nativeSetup.read();return o;}
  if(setup.value==='create'){
   if(!names(pon).includes(createPon.value)||!b.integer(vid.value,1,4094))b.fail('请选择实际光口并填写运营商提供的业务 VLAN。');
   o.create={pon:createPon.value,vid:vid.value,proto:proto.value};
   if(proto.value==='static'){
    if(!b.ipv4(staticIP.value)||!b.integer(prefix.value,1,30))b.fail('请填写运营商分配的静态 IPv4 及前缀。');
    o.create.ipaddr=staticIP.value;o.create.prefix=prefix.value;
   }
  }else{if(!names(ups).includes(upstream.value)||upstream.value===downstream)b.fail('请选择合规的独立 IPTV 上游接口。');o.upstream=upstream.value;}
  if(ipv6.input.checked)o.ipv6=true;
  if(mode==='direct'){
   if(o.ipv6){o.sources6=sources6.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);if(!o.sources6.length||o.sources6.some(x=>!/^[0-9a-fA-F:]+\/[1-9][0-9]{0,2}$/.test(x)))b.fail('请输入运营商 IPv6 源网络 CIDR。');}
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
   await b.clean();const a=await apply(r.token);ui.hideModal();if(!a?.ok)b.fail('请刷新状态，若连接中断请等待自动回滚。');b.reload();
  },true,write);
  ui.showModal('复核 IPTV 变更',[E('p',{},'核对预览并开始试用，90 秒内确认配置，否则自动回滚。'),E('ul',{},facts.map(x=>E('li',{},x))),b.actions(cancel,start)]);
 },true,write&&!st.conflict);
 const syncGo=()=>{go.hidden=mode==='off'&&s.mode==='off';selection.classList.toggle('pg-iptv-native-selected',mode==='native');guide.hidden=mode==='native';};buttons.addEventListener('click',syncGo);sync();
 const selection=b.card('选择接入方式','普通网络直播直接使用客户端；运营商 App 专网需配置业务接入参数。',[buttons,off,bridge,routed,direct,http,nativeSetup.node,b.actions(go)]);
 const guide=b.card('如何观看',null,[b.textNote('机顶盒：插入专用 LAN 口。组播：用 VLC、IINA 或 Kodi 打开 M3U。手机：使用 PonWrt TV 或 HTTP 转播订阅。'),clientGuide()]);
 syncGo();
 return b.layout('IPTV 接入','按运营商提供的业务选择接入方式。',[
  status,selection,guide],[b.button('重新读取',b.reload)]);
 }
});
