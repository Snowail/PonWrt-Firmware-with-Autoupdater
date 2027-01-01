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
 return b.confirm(title,on?'在家庭 IPv4 LAN 启用 PonWrt TV 独立 HTTPS 应用，打开时即可观看已添加且允许播放的频道。':'停止 PonWrt TV 服务，保留频道列表。',async()=>{
  if(on)await b.clean();const r=result(await (on?enable():disable()));if(r.warning)ui.addNotification(null,E('p',{},r.warning),'warning');b.reload()
 },on?'确认启用':'确认关闭');
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:()=>Promise.all([status().catch(()=>null),access('ubus','ponwrt.tv','enable').catch(()=>false),access('ubus','ponwrt.tv','disable').catch(()=>false)]),
 render([s,allowed,stopAllowed]){
  const can=b.W()&&allowed===true,canStop=b.W()&&stopAllowed===true;
  if(!s?.ok)return b.layout('IPTV 客户端','请选择适合设备的独立播放器。',[b.card('电视应用',null,[b.empty('电视服务状态读取失败，请重新检测。')])],[b.button('重新读取',b.reload)]);
  const live=s.running===true,enabled=s.enabled===true,url=s.url===exactUrl?exactUrl:null;
  const certURL=pg.isPro()?L.url('admin','system','admin','tls'):L.url('admin','ponwrt','basic','system','security','tls');
  const channelsURL=pg.isPro()?L.url('admin','network','iptv','channels'):L.url('admin','ponwrt','basic','services','iptv','channels');
  const open=live&&url?E('a',{class:'btn cbi-button-action',href:url+'?v=10',target:'_blank',rel:'noopener noreferrer'},[b.icon('external'),E('span',{},'打开 / 安装 PonWrt TV')]):null;
  const sw=controls.toggle(enabled,{label:'启用 PonWrt TV',disabled:enabled?!canStop:!can||!s.lanSafe,onChange:(checked,_e,node)=>{node.checked=enabled;change(checked?can:canStop,s,checked)}});
  const app=b.card('PonWrt TV','独立应用，无需登录路由器看电视。',[controls.row('家庭 LAN 电视服务',sw,{hint:'在家庭 IPv4 LAN 上使用，开启后即可访问。'}),b.facts([['服务状态',b.pill(live?'运行中':enabled?'未就绪':'已停用',live?'live':enabled?'warn':'off')],['可信 LAN',b.pill(s.lanSafe?'已通过':'待确认',s.lanSafe?'live':'warn')],['设备 CA',b.pill(s.caReady?'已就绪':'待签发',s.caReady?'neutral':'off')]]),
   E('p',{},'访问地址：'+exactUrl),
   !s.lanSafe?b.textNote('请先检查 router.lan 与家庭 LAN 网络。'):null,
   b.textNote('从旧版升级后，请重新启用电视服务。现有频道与根证书保留。'),
   b.actions(enabled&&!live?b.button('修复并启动',()=>change(can,s,true),true,can&&s.lanSafe):null,open,E('a',{class:'btn',href:certURL},'HTTPS 与证书'))
  ]);
  const library=b.card('频道来源','单播频道通过当前宽带播放。',[b.facts([['已批准的单播频道',Number(s.approvedCount||0)]]),b.textNote('在「频道」添加地区预设、HTTPS 订阅或上传 M3U，然后确认允许 PonWrt TV 播放。'),b.textNote('选择频道即可播放；不兼容的编码、加密流可使用支持相应格式的客户端。'),E('a',{class:'btn',href:channelsURL},'管理频道与订阅')]);
  const guide=b.card('如何观看','按设备选择更合适的方式。',[
   b.row('手机 / 平板','先在 HTTPS 与证书中下载并信任本设备 CA。iPhone Safari：共享 → 添加到主屏幕；Android Chrome：菜单 → 安装应用。',[],{icon:'devices'}),
   b.row('PC / TV','Chrome 或 Edge：打开电视应用并安装。支持遥控/键盘方向键、Enter、PageUp/PageDown、F 全屏与 P 画中画（取决于播放器）。',[],{icon:'tv'}),
   b.row('原生 IPTV 客户端','在「频道」下载 M3U 或复制私网订阅，推荐 VLC（Windows/macOS/iOS/Android）、IINA 或 Kodi。',[],{icon:'info'}),
   b.textNote('不转码、不缓存节目、不预置节目；实际 iPhone 与运营商流仍需实测。')
  ]);
  app.style.setProperty('--pg-basic-span','12');library.style.setProperty('--pg-basic-span','7');guide.style.setProperty('--pg-basic-span','5');
  return b.layout('IPTV 客户端','独立电视应用与原生客户端。',[app,library,guide],[b.button('重新读取',b.reload)]);
 }
});
