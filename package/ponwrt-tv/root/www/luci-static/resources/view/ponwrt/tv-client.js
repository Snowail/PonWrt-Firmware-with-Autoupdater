// SPDX-License-Identifier: Apache-2.0
'use strict';
'require view';
'require rpc';
'require ui';
'require ponwrt.basic.service as b';
'require ponwrt.controls as controls';
'require ponwrt.page as pg';
const call=(method,params=[])=>rpc.declare({object:'ponwrt.tv',method,params,reject:true});
const status=call('status'),enable=call('enable'),disable=call('disable');
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const exactUrl='https://tv.router.lan:8443/';
function result(r){if(!r?.ok)b.fail(typeof r?.error==='string'?r.error.slice(0,160):'操作未确认成功');return r}
function change(can,s,on){
 const title=on?'开启 PonWrt TV':'关闭 PonWrt TV';
 return b.confirm(title,on?'仅在当前通过核验的可信家庭 LAN 上启用独立 HTTPS 应用；LAN设备无需观看密钥。不会开放 WAN、ZeroTier 或 IPv6 监听。仅管理员批准的原始频道可中转；其合法公网 CDN 跳转自动处理。':'停止独立 HTTPS 监听并撤销本功能拥有的本地 DNS 记录，不更改 LuCI、udpxy 或原始频道库。',async()=>{
  if(on)await b.clean();const r=result(await (on?enable():disable()));if(r.warning)ui.addNotification(null,E('p',{},r.warning),'warning');b.reload()
 },on?'确认启用':'确认关闭');
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:()=>Promise.all([status().catch(()=>null),access('ubus','ponwrt.tv','enable').catch(()=>false),access('ubus','ponwrt.tv','disable').catch(()=>false)]),
 render([s,allowed,stopAllowed]){
  const can=b.W()&&allowed===true,canStop=b.W()&&stopAllowed===true;
  if(!s?.ok)return b.layout('IPTV 客户端','请选择适合设备的独立播放器。',[b.card('电视应用',null,[b.empty('独立电视服务状态不可用。不会启用监听。')])],[b.button('重新读取',b.reload)]);
  const live=s.running===true,enabled=s.enabled===true,url=s.url===exactUrl?exactUrl:null;
  const certURL=pg.isPro()?L.url('admin','system','admin','tls'):L.url('admin','ponwrt','basic','system','security','tls');
  const channelsURL=pg.isPro()?L.url('admin','network','iptv','channels'):L.url('admin','ponwrt','basic','services','iptv','channels');
  const open=live&&url?E('a',{class:'btn cbi-button-action',href:url+'?v=10',target:'_blank',rel:'noopener noreferrer'},[b.icon('external'),E('span',{},'打开 / 安装 PonWrt TV')]):null;
  const sw=controls.toggle(enabled,{label:'启用 PonWrt TV',disabled:enabled?!canStop:!can||!s.lanSafe,onChange:(checked,_e,node)=>{node.checked=enabled;change(checked?can:canStop,s,checked)}});
  const app=b.card('PonWrt TV','独立应用，无需登录路由器看电视。',[controls.row('家庭 LAN 电视服务',sw,{hint:'默认关闭；仅通过安全拓扑核验的家庭 IPv4 LAN，无需观看密钥。'}),b.facts([['服务状态',b.pill(live?'运行中':enabled?'未就绪':'已停用',live?'live':enabled?'warn':'off')],['可信 LAN',b.pill(s.lanSafe?'已通过':'待确认',s.lanSafe?'live':'warn')],['设备 CA',b.pill(s.caReady?'已就绪':'待签发',s.caReady?'neutral':'off')]]),
   E('p',{},'访问地址：'+exactUrl),
   !s.lanSafe?b.textNote('请先确认 router.lan / br-lan 为隔离可信家庭 LAN。'):null,
   b.textNote('升级自旧观看密钥版本后，请管理员重新启用一次。原频道审批和本地 CA 保留。开启后无需任何观看密钥。'),
   b.actions(enabled&&!live?b.button('修复并启动',()=>change(can,s,true),true,can&&s.lanSafe):null,open,E('a',{class:'btn',href:certURL},'HTTPS 与证书'))
  ]);
  const library=b.card('频道来源','单播无需专用 IPTV VLAN。',[b.facts([['已批准的单播频道',Number(s.approvedCount||0)]]),b.textNote('在频道页导入自己的 M3U、添加江苏移动预设或 HTTPS 订阅，并在同一个流程确认允许电视应用播放。已批准地址会自动出现。'),b.textNote('本地导入可匹配已批准 HTTP，个人 HTTPS HLS 也可由浏览器直接访问。已批准频道的安全公网 CDN 跳转与标准 HLS 资源自动处理，无需重复审核。私网、DRM 及不支持的分片和编码请使用原生客户端。'),E('a',{class:'btn',href:channelsURL},'管理频道与订阅')]);
  const guide=b.card('如何观看','按设备选择更合适的方式。',[
   b.row('手机 / 平板','先在 HTTPS 与证书中下载并信任本设备 CA。iPhone Safari：共享 → 添加到主屏幕；Android Chrome：菜单 → 安装应用。',[],{icon:'devices'}),
   b.row('PC / TV','Chrome 或 Edge：打开电视应用并安装。支持遥控/键盘方向键、Enter、PageUp/PageDown、F 全屏与 P 画中画（取决于播放器）。',[],{icon:'tv'}),
   b.row('原生 IPTV 客户端','VLC（Windows/macOS/iOS/Android）或 IINA、Kodi。通过频道页下载原始 M3U 或私网订阅。单播、原生组播及浏览器不支持的编码推荐使用客户端。',[],{icon:'info'}),
   b.textNote('不转码、不缓存节目、不预置节目；实际 iPhone 与运营商流仍需实测。')
  ]);
  app.style.setProperty('--pg-basic-span','12');library.style.setProperty('--pg-basic-span','7');guide.style.setProperty('--pg-basic-span','5');
  return b.layout('IPTV 客户端','独立电视应用与原生客户端。',[app,library,guide],[b.button('重新读取',b.reload)]);
 }
});
