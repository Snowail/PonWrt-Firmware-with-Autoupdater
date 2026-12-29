// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require ponwrt.basic.service as b';
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 async load(){const [cfg,service]=await Promise.all([b.config('xfrpc'),b.status('xfrpc')]);return {cfg,service};},
 render({cfg,service}){
 if(cfg===null)return b.layout('反向隧道 FRP','通过您自己的公网 FRPS 访问局域网服务。',[b.card('配置不可用',null,[b.empty('无法读取 FRP 配置。请重新读取后重试。')])],[b.button('重新读取',b.reload)]);
 const common=b.named(cfg,'common','xfrpc'),write=b.W()&&!!common,enabled=b.yes(common?.enabled);
 const endpoint=b.input(common?.server_addr||'','frps.example.com'),serverPort=b.input(common?.server_port||'7000'),token=b.input('','留空保留现有令牌','password',512);
 const set=b.button('保存服务器',()=>{
  const addr=endpoint.value.trim(),port=serverPort.value.trim(),secret=token.value;
  if(!b.host(addr)||addr==='0.0.0.0'||!b.port(port)||!b.safeSecret(secret))b.fail('请输入有效的服务器地址、端口与无控制字符的令牌。');
  if(enabled)b.fail('请先停用 FRP 服务，再修改服务器。');
  const values={server_addr:addr,server_port:port};if(secret)values.token=secret;
  return b.change('xfrpc',cfg,[{op:'set',sid:'common',values}],'更新 FRPS 连接参数。不会自动启动服务；留空的令牌保持不变。');
 },true,write&&!enabled&&service?.running!==true);
 const rules=(cfg||[]).filter(r=>r['.name']!=='common'&&['xfrpc','tcp','http','https','socks5','iod'].includes(r['.type']));
 const basicRule=r=>{const generic=r['.type']==='xfrpc',ty=generic?r.type:r['.type'];return ty==='tcp'&&b.private4(r.local_ip)&&b.port(String(r.local_port))&&b.port(String(r.remote_port));};
 const enabledRule=r=>r.enabled==null?r['.type']!=='xfrpc':b.yes(r.enabled);
 const toggle=b.switchAction('服务',enabled,()=>{
  if(!enabled&&rules.some(r=>enabledRule(r)&&!basicRule(r)))b.fail('已有高级启用规则，请切换专业模式确认后再启动。');
  if(!enabled&&(!b.host(common.server_addr||'')||common.server_addr==='0.0.0.0'||!b.port(String(common.server_port||''))))b.fail('请先配置有效的 FRPS 服务器。');
  return b.change('xfrpc',cfg,[{op:'set',sid:'common',values:{enabled:enabled?'0':'1'}}],enabled?'停用 FRP，现有外部访问将中断。':'连接您配置的 FRPS，并启动已经启用的转发规则。请确认服务器与全部启用目标可信。');
 },write);

 const rows=rules.map(r=>{const sid=b.idOf(r),isGeneric=r['.type']==='xfrpc',on=r.enabled==null?!isGeneric:b.yes(r.enabled),ty=isGeneric?r.type:r['.type'];
  return b.row(sid,(ty||'未指定')+' · '+(r.local_ip||'—')+':'+(r.local_port||'—')+' → '+(r.remote_port||'—'),
   [b.switchAction('转发',on,()=>b.change('xfrpc',cfg,[{op:'set',sid,values:{enabled:on?'0':'1'}}],
    on?'停用该转发。':'启用该转发后，FRPS 可能使目标成为公网服务。请确认授权。'),write&&(on||ty==='tcp'&&b.private4(r.local_ip)&&b.port(String(r.local_port))&&b.port(String(r.remote_port))))],{icon:'link',status:b.flagPill(on)});});
 const label=b.input('','nas_https'),target=b.input('','192.168.1.20'),localPort=b.input('','443'),remote=b.input('','8443');
 const add=b.button('添加 TCP 转发',()=>{
  const sid=label.value.trim(),addr=target.value.trim(),lp=localPort.value.trim(),rp=remote.value.trim();
  if(!b.name(sid)||sid==='common'||cfg.some(r=>r['.name']===sid)||!b.private4(addr)||!b.port(lp)||!b.port(rp))b.fail('使用唯一英文字母开头的规则名、私有 LAN IPv4 和有效端口。');
  return b.change('xfrpc',cfg,[{op:'add',sid,type:'xfrpc',values:{type:'tcp',enabled:'0',local_ip:addr,local_port:lp,remote_port:rp}}],
   '创建默认停用的 TCP 转发。明确启用后才会通过您的 FRPS 提供公网访问。');
 },true,write);
 return b.layout('反向隧道 FRP','通过您自己的公网 FRPS 访问局域网服务。',[
  b.card('隧道状态',null,[b.facts([['进程状态',b.statusPill(service)],['服务开关',b.flagPill(common?enabled:null)]])],[toggle]),
  b.card('连接服务器','修改服务器前请先停用服务。',[b.fields(b.field('FRPS 服务器',endpoint),b.field('服务器端口',serverPort),b.field('授权令牌',token)),set]),
  b.card('转发规则',null,rows.length?rows:[b.empty('暂无转发规则。')]),
  b.card('添加 TCP 转发','HTTP、HTTPS、特殊认证和其他协议请切换专业模式。',[b.fields(b.field('名称',label),b.field('LAN 目标 IPv4',target),b.field('目标端口',localPort),b.field('FRPS 远程端口',remote)),add])],
  [b.button('重新读取',b.reload)]);
 }
});
