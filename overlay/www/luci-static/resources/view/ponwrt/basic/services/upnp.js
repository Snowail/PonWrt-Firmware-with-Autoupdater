// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require ponwrt.basic.service as b';
const get=rpc.declare({object:'luci.upnp',method:'get_status',reject:true});
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 async load(){const [cfg,maps]=await Promise.all([b.config('upnpd'),get().catch(()=>null)]);return {cfg,maps};},
 render({cfg,maps}){
 const c=b.named(cfg,'config','upnpd'),write=b.W()&&!!c,on=b.yes(c?.enabled),rules=Array.isArray(maps?.rules)?maps.rules:null;
 const safe=c&&b.yes(c.secure_mode)&&(c.internal_iface==='lan'||Array.isArray(c.internal_iface)&&c.internal_iface.length===1&&c.internal_iface[0]==='lan');
 const toggle=b.switchAction('自动端口映射',on,()=>{
  if(!on&&!safe)b.fail('请先在专业模式确认安全模式已启用，且仅允许 LAN 申请映射。');
  const values={enabled:on?'0':'1'};if(!on)values.enable_upnp='1';
  return b.change('upnpd',cfg,[{op:'set',sid:'config',values}],on?'关闭自动端口映射。已有映射可能失效。':'允许可信 LAN 客户端申请自己的公网端口。不会放开 WAN 管理入口；请核对实际应用需要。');
 },write&&(on||safe));
 // Upstream delete_rule indexes the lease file using a firewall-list row
 // number. The two enumerations need not be identical. Do not present a
 // potentially destructive unverified individual deletion in Basic mode.
 const list=(rules||[]).map(r=>b.row((r.host_hint||r.intaddr||'未知终端')+' · '+(r.proto||'—'),(r.extport||'—')+' → '+(r.intaddr||'—')+':'+(r.intport||'—')+' · '+(r.descr||'应用映射'),[],{icon:'route'}));
 return b.layout('自动端口映射 UPnP','只有可信局域网应用需要时才开启。',[
  b.card('服务状态',null,[b.facts([['服务开关',b.flagPill(c?on:null,'启用','关闭')],['当前映射',rules?rules.length:'—']]),!safe?b.textNote('高级安全模式 / 监听范围不符合基础模式要求，请先切换专业模式核对。'):null],[toggle]),
  b.card('当前映射','查看正在申请的外部端口；不需要时关闭对应客户端服务。',rules===null?[b.empty('无法读取实际映射状态。')]:list.length?[...list,b.textNote('单条映射的完整原生管理位于专业模式。')]:[b.empty('没有活动映射。')])],
  [b.button('重新读取',b.reload)]);
 }
});
