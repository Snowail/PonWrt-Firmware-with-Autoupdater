// SPDX-License-Identifier: Apache-2.0
// First-party Graphite service pages: original option lifecycle, RPC, and rollback.
'use strict';
'require baseclass';
'require ponwrt.page as page';
'require ui';
const ROUTES={
 ddns:'admin/services/remote-access/ddns',natmap:'admin/services/remote-access/natmap',xfrpc:'admin/services/remote-access/xfrpc',
 zerotier:'admin/services/remote-access/zerotier/config',ztinfo:'admin/services/remote-access/zerotier/interface',
 iptv:'admin/network/iptv/config',channels:'admin/network/iptv/channels',udpxy:'admin/network/iptv/advanced',
 p910nd:'admin/system/usb/printer',usb:'admin/system/usb/devices',mounts:'admin/system/usb/mounts'
};
const copy={
 dae:['透明代理 · DAE','控制代理引擎、规则和地理数据。','先验证配置，再启动服务。未开启时不改变原有直连或 PON 拨号；配置文件含节点密钥，请勿分享。','配置、服务状态与日志'],
 ddns:['动态域名 · DDNS','把自己的域名同步到变化的公网地址。','先选择服务商，检查 IPv4 / IPv6、授权和 HTTPS，再启动更新。动态域名不会自动获得公网地址或开放防火墙。','域名服务与更新记录'],
 natmap:['公网端口 · NATMap','使用 STUN 获取外部映射，适合具备相应 NAT 条件的连接。','添加映射前先确认公网可达性。外部地址不代表连通成功；仅开放确实需要的服务。','映射、端口与目标'],
 xfrpc:['反向隧道 · FRP','在已有 FRPS 或独立公网服务器上建立连接。','填写自己的 FRPS 服务器、认证信息和转发目标，再有选择地开启隧道。未知服务器可能读取流量或暴露局域网服务。','FRPS 连接与转发规则'],
 zerotier:['虚拟局域网 · ZeroTier','把经过授权的远端设备连接到自己的虚拟网络。','配置网络 ID 并在控制端批准加入；加入虚拟网络不会自动获准访问所有本地 LAN。保留已有身份和网络 ID。','加入网络与高级配置'],
 ztinfo:['ZeroTier · 接口信息','显示系统实际识别的虚拟网卡及地址。','先确认虚拟网络授权、地址分配和本地防火墙，再验证跨设备连接。','虚拟接口与流量'],
 iptv:['IPTV · 接入设置','机顶盒、原生组播、HTTP 转播三种互斥路径。','仅填写运营商提供的参数。适用路径配置成功后，用电视、电脑或手机上的独立客户端观看。','接入模式与安全预览'],
 channels:['IPTV · 频道与客户端','导入自己的频道，提供独立客户端访问。','电脑和电视优先使用 VLC、IINA 或 Kodi；不能接收组播的客户端可添加私网 HTTP 订阅。没有浏览器播放器。','频道与私网订阅'],
 udpxy:['IPTV · 手动 HTTP 转播','高级 udpxy 参数，仅供了解协议的用户。','不要同时使用手动 udpxy 与 IPTV 统一管理；先确认专用监听 LAN 与输入接口，避免把转播暴露到公网。','手动转播配置'],
 upnp:['自动端口映射 · UPnP','查看客户端申请的端口映射并管理映射策略。','只有可信局域网应用需要时才启用。检查映射对象、协议和有效期，不应向 WAN 暴露控制服务。','实时映射与服务设置'],
 p910nd:['USB · 打印机共享','连接 USB 打印机后，通过局域网共享给其他设备。','使用实际设备节点和可信 LAN。打印机共享是明文服务，不要开放公网；终端需要自行安装对应驱动。','打印设备、监听接口与共享设置'],
 usb:['USB · 移动网络与外设','查看实际 USB 设备、手机共享或移动上网卡。','先连接自己的手机或上网卡，再检测驱动；创建的备用网络默认禁用，不接管现有 PON/WAN。','设备与备用连接'],
 wol:['网络唤醒 · WoL','唤醒已连接或已收藏的 LAN 设备。','目标主板和网卡需要启用 WoL。只向可信 LAN 发送魔术包，唤醒请求不保证设备已经开机。','设备与唤醒'],
 gameblock:['游戏机屏蔽','管理自己局域网中的游戏机连接规则。','首次明确确认作用范围，之后才允许复用规则一键启停。DNS-only 影响使用本机 DNS 的全部客户端，无法阻断绕过 DNS 的连接。','快速开关与规则预览']
};
function allowedFromTree(tree,name) {
 let n=tree;
 for(const part of ROUTES[name].split('/')) {
  n=n?.children?.[part];if(!n?.satisfied)return false;
 }
 return true;
}
function linkSpec(id) {
 const rows=[];
 const add=(name,title,icon)=>rows.push({name,title,icon});
 if(id==='zerotier')add('ztinfo','实际接口与地址','activity');
 if(id==='ztinfo')add('zerotier','管理网络','settings');
 if(id==='iptv')add('channels','频道与客户端','tv');
 if(id==='channels'||id==='udpxy')add('iptv','接入设置','network');
 if(id==='p910nd')add('usb','USB 外设检测','usb');
 if(id==='usb') {add('p910nd','打印机共享','usb');if(page.isPro())add('mounts','挂载点','box');}
 return rows;
}
function style() {
 if(typeof L.resource!=='function'||document.getElementById('pg-service-css'))return;
 const version=L.env?.resource_version||'';
 document.head.append(E('link',{id:'pg-service-css',rel:'stylesheet',href:L.resource('ponwrt/services.css')+'?v='+encodeURIComponent(version)}));
}
function topSections(node) {
 return Array.from(node.querySelectorAll('.cbi-section')).filter(el=>!el.parentElement?.closest('.cbi-section')&&!el.closest('.cbi-value'));
}
function reorder(node,id,data) {
 const sections=topSections(node);
 // DDNS task list before global controls. Keep the real GridSection and
 // its existing edit/remove/add handlers and polling references.
 if(id==='ddns') {
  const grid=sections.find(el=>el.querySelector('.cbi-section-table'));
  const first=sections[0];
  if(grid&&first&&grid!==first&&grid.parentNode===first.parentNode)first.before(grid);
 }
 if(id==='natmap'&&sections[0]&&!sections[0].querySelector('h3'))sections[0].prepend(E('h3',{},'映射规则'));
 if(id==='iptv'){
  const first=sections[0], guide=node.querySelector('details.cbi-section');
  const modes=node.querySelector('.pg-iptv-choices')?.closest('.cbi-section');
  const pending=node.querySelector('[data-pg-iptv-pending]');
  // The mode choices (or pending rollback controls) are the actual task.
  // Keep both safety notes in the guide; do not bury the action under
  // a duplicate paragraph and standalone status card on a phone.
  if(guide){
   for(const p of Array.from(node.children)){
    if(p.tagName==='P'&&p.textContent.includes('频道管理和客户端指南'))p.remove();
    else if(p.tagName==='P'&&p.textContent.includes('高级 HTTP 转播标签'))guide.append(p);
    else if(p.classList?.contains('cbi-map-descr'))guide.append(p);
   }
  }
  const task=data?.pending?pending:modes;
  if(first&&task&&task!==first&&first.parentNode===task.parentNode)first.before(task);
 }
 // Users with an existing playlist should immediately see search/download.
 // First-use guide remains first when there are no channels.
 if(id==='channels'&&Array.isArray(data?.rows)&&data.rows.length) {
  const list=sections.find(el=>el.querySelector('#iptv-ch-search'));
  const first=sections[0];
  if(list&&first&&list!==first&&list.parentNode===first.parentNode)first.before(list);
 }
 // ZeroTier's network entries are the primary task. Show joined network
 // settings before deep identity/interface defaults (after live status).
 if(id==='zerotier') {
  const table=sections.find(el=>el.querySelector('.cbi-section-table'));
  const globals=sections.find(el=>!el.querySelector('.cbi-section-table')&&el.querySelector('input[id*="cbid.zerotier.global"]'));
  if(table&&globals&&table.parentNode===globals.parentNode)globals.before(table);
 }
 for(const el of sections)el.classList.add('pg-service-section','pg-section');
 return sections.length;
}
function observed(id,data) {
 if(id==='natmap'&&data&&typeof data==='object')return ['返回映射记录',String(Object.keys(data).length)];
 if(id==='ztinfo'&&Array.isArray(data))return ['已识别接口',String(data.length)];
 if(id==='dae'&&Array.isArray(data?.[2])) {
  const current=data[2].find(x=>x.name==='dae');
  if(current&&typeof current.version==='string')return ['已安装引擎',current.version];
 }
 if(id==='iptv'&&data?.state&&typeof data.state.mode==='string')return ['已配置接入',({off:'未开启',bridge:'机顶盒专口',direct:'原生组播',http:'HTTP 转播'})[data.state.mode]||'未知'];
 if(id==='usb'&&Array.isArray(data?.modems))return ['识别网络设备',String(data.modems.length)];
 if(id==='wol'&&data&&typeof data==='object')return ['当前邻居记录',String(Object.keys(data).length)];
 return null;
}
function layout(id,value,data) {
 const label=copy[id]; if(!label)throw Error('Unknown PonWrt service '+id);
 style();
 const nodes=Array.isArray(value)?value:[value];
 const root=E('div',{'class':'pg-service-page','data-pg-service':id});
 const head=page.header(label[0],label[1],[]);
 root.append(head);
 const bar=head.querySelector('.pg-page-actions');
 const actionNodes=[];
 // Prominent contextual actions re-use the same real DOM controls; no
 // duplicated handlers or forged state. Database writes are never automatic.
 if(id==='usb') {
  for(const node of nodes)if(node instanceof Node) {
   const detect=Array.from(node.querySelectorAll('button')).find(b=>b.textContent.trim()==='重新检测');
   if(detect){detect.classList.add('pg-action');actionNodes.push(detect);break;}
  }
 }
 const spec=linkSpec(id);
 function actions(tree) {
  const links=spec.filter(r=>tree?allowedFromTree(tree,r.name):Array.from(document.querySelectorAll('a[href]')).some(a=>a.getAttribute('href')===L.url(ROUTES[r.name])||a.pathname===L.url(ROUTES[r.name])))
   .map(r=>page.action(r.title,L.url(ROUTES[r.name]),r.icon,false));
  bar.replaceChildren(...actionNodes,...links);
 }
 actions(null);
 // A view can finish before menu-ponwrt inserts tab links. Ask the
 // already ACL-filtered dispatcher tree instead of racing its DOM render.
 if(typeof ui!=='undefined'&&ui.menu?.load)ui.menu.load().then(actions).catch(()=>{});
 const state=observed(id,data);
 const guide=E('div',{'class':'pg-service-guide'},[
  E('h3',{},'使用说明'),E('p',{},label[2]),
  id==='dae'?E('p',{'class':'pg-service-note'},'界面随固件更新；独立软件源只更新 DAE 引擎和地理数据。'):null].filter(Boolean));
 const metrics=state?E('div',{'class':'pg-service-metric'},[E('span',{},state[0]),E('strong',{},state[1])]):null;
 root.append(E('section',{'class':'pg-card pg-section pg-service-overview'+(state?' pg-service-has-metric':'')},[guide,metrics].filter(Boolean)));
 for(const node of nodes) {
  if(!(node instanceof Node))throw Error('Unexpected native service render result');
  let sections=0;
  if(node.nodeType===Node.ELEMENT_NODE) {
   const h=Array.from(node.children).find(el=>el.tagName==='H2');if(h)h.remove();
   node.classList.add('pg-service-controls');
   sections=reorder(node,id,data);
  }
  // Native map already contains its own live CBI sections. Do not nest the
  // whole form in another stock card. Only standalone tables/content need
  // their own card. Native save/apply still finds the exact original map.
  root.append(sections?node:page.card(label[3],'',[node]));
 }
 return root;
}
function wrap(klass,id) {
 const original=klass.prototype.render;if(typeof original!=='function')throw Error('Missing native service renderer');
 // LuCI class identity intact; inherited load/save/reset methods unchanged.
 klass.prototype.render=function(...args) {return Promise.resolve(original.apply(this,args)).then(node=>layout(id,node,args[0]));};
 return klass;
}
return baseclass.extend({layout,wrap});
