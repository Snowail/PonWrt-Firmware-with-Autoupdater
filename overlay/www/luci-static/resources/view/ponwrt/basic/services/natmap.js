// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require fs';
'require ponwrt.basic.service as b';
async function mappings(service){
 const map={};if(!service)return map;
 await Promise.all(Object.entries(service.instances||{}).map(async([sid,x])=>{
  if(!x?.running||!Number.isInteger(x.pid)||x.pid<1||x.pid>2147483647)return;
  try{const t=JSON.parse(await fs.read('/var/run/natmap/'+x.pid+'.json'));
   if(typeof t.ip==='string'&&b.port(String(t.port)))map[sid]={ip:t.ip,port:t.port};}catch(e){}
 }));return map;
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 async load(){const [cfg,service]=await Promise.all([b.config('natmap'),b.status('natmap')]);return {cfg,service,map:await mappings(service)};},
 render({cfg,service,map}){
 if(cfg===null)return b.layout('公网端口 NATMap','查询外部映射；只有符合 NAT 条件的线路才能实现穿透。',[b.card('配置不可用',null,[b.empty('无法读取 NATMap 配置。请重新读取后重试。')])],[b.button('重新读取',b.reload)]);
 const rules=b.sections(cfg,'natmap'),write=b.W()&&!!cfg;
 const rows=rules.map(r=>{const sid=b.idOf(r),enabled=b.yes(r.enable),m=map[sid],simple=!r.notify_script&&!r.forward_target&&!r.fwmark&&r.udp_mode!=='0';
  return b.row((r.udp_mode==='0'?'TCP':'UDP')+' · '+(r.port||'未设端口'),
   [m?m.ip+':'+m.port:'未取得公网映射',r.forward_target?'有转发目标：请核对高级规则':'无转发目标'].join(' · '),
   [b.switchAction('映射',enabled,()=>b.change('natmap',cfg,[{op:'set',sid,values:{enable:enabled?'0':'1'}}],
    enabled?'停用这个映射。':'此操作可能建立公网可达端口。若存在转发目标，将暴露对应服务；请确认授权和访问控制。'),write&&(enabled||simple))],{icon:'route',status:m?b.pill('已取得映射','live'):b.flagPill(enabled),note:!simple?'高级脚本/转发/协议：请在专业模式启用':null});});
 const bind=b.input('','5201'),stun=b.input('','stun.example.net:3478'),iface=b.choose([['wan','WAN · IPv4']], 'wan');
 const add=b.button('添加映射',()=>{
  const p=bind.value.trim(),server=stun.value.trim(),m=/^([^:]+):([0-9]+)$/.exec(server);
  if(!b.port(p)||!m||!b.host(m[1])||!b.port(m[2]))b.fail('请输入 1–65535 的绑定端口及主机名:端口格式的 STUN 服务器。');
  if(rules.some(r=>r.port===p&&r.udp_mode!=='0'))b.fail('已存在相同 UDP 绑定端口。');
  return b.change('natmap',cfg,[{op:'add',sid:b.newId(cfg,'nat'),type:'natmap',values:{enable:'0',udp_mode:'1',family:'ipv4',interface:iface.value,interval:'30',stun_server:server,port:p}}],
   '创建默认停用的 UDP/STUN 映射。此操作不添加转发目标、不开放防火墙。');
 },true,write);
 return b.layout('公网端口 NATMap','查询外部映射；只有符合 NAT 条件的线路才能实现穿透。',[
  b.card('映射状态',null,[b.facts([['服务',b.statusPill(service)],['获得映射',service?Object.keys(map).length:'—']])]),
  b.card('现有映射',null,rows.length?rows:[b.empty('暂无映射规则。')]),
  b.card('添加 UDP 映射',null,[b.fields(b.field('绑定端口',bind),b.field('STUN 服务器',stun,'由您选择可信服务器'),b.field('上游接口',iface)),add,b.textNote('高级 TCP/IPv6、端口范围、转发目标或通知脚本请切换专业模式。')])],
  [b.button('重新读取',b.reload)]);
 }
});
