// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require fs';
'require ponwrt.basic.service as b';
const manager=rpc.declare({object:'luci.ddns',method:'get_ddns_state',reject:true});
const services=rpc.declare({object:'luci.ddns',method:'get_services_status',reject:true});
const CA='/etc/ssl/certs/ca-certificates.crt';
// The basic path supports the preinstalled, version-locked Cloudflare
// provider definitions. Other/custom providers remain editable in Pro.
const PROVIDER='cloudflare.com-v4';
async function available(){
 try{const d=await fs.list('/usr/share/ddns/default');if(!d.some(x=>x.name===PROVIDER+'.json'&&x.type==='file'))return [];
 const spec=JSON.parse(await fs.read('/usr/share/ddns/default/'+PROVIDER+'.json'));
 return [['4','IPv4（A 记录）','ipv4'],['6','IPv6（AAAA 记录）','ipv6']].filter(x=>spec[x[2]]?.url==='update_cloudflare_com_v4.sh').map(x=>x.slice(0,2));}catch(e){return [];}
}
function known(row){return row?.service_name===PROVIDER;}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 async load(){const [cfg,state,st,providers]=await Promise.all([b.config('ddns'),manager().catch(()=>null),services().catch(()=>null),available()]);return {cfg,state,st,providers};},
 render({cfg,state,st,providers}){
 if(cfg===null)return b.layout('动态域名 DDNS','让自己的域名随公网地址变化自动更新。',[b.card('配置不可用',null,[b.empty('无法读取 DDNS 配置。请重新读取后重试。')])],[b.button('重新读取',b.reload)]);
 const write=b.W()&&!!cfg, rules=b.sections(cfg,'service'),global=b.named(cfg,'global','ddns');
 const auto=state&&typeof state._enabled==='boolean'?state._enabled:null;
 const safe=(r)=>known(r)&&providers.some(([v])=>v===(r.use_ipv6==='1'?'6':'4'))&&r.use_https==='1'&&(r.cacert===CA||!r.cacert&&global?.cacert===CA);
 const allSafe=rules.every(r=>!b.yes(r.enabled)||safe(r));
 const toggle=auto===null?null:b.switchAction('自动更新',auto,()=>b.confirm('修改 DDNS 自动更新？',
   auto?'停止 DDNS 更新并关闭开机自启。':'启用 DDNS 的开机和接口事件更新。仅已启用的规则将运行。',async()=>{
    await b.clean();if(!auto){const [current,defs]=await Promise.all([b.config('ddns',true),available()]);const g=b.named(current,'global','ddns');if(!current||!g||b.sections(current,'service').some(r=>b.yes(r.enabled)&&!(known(r)&&defs.some(([v])=>v===(r.use_ipv6==='1'?'6':'4'))&&r.use_https==='1'&&(r.cacert===CA||!r.cacert&&g.cacert===CA))))b.fail('当前有启用的高级或非 HTTPS 规则，请重新读取或切换专业模式核对。');}if(auto){await b.init('ddns','disable');await b.init('ddns','stop');}else{await b.init('ddns','enable');await b.init('ddns','start');}b.reload();
   }),write&&(auto||allSafe));
 const list=rules.map(r=>{
  const sid=b.idOf(r),enabled=b.yes(r.enabled),info=st?.[sid],ip=typeof info?.ip==='string'?info.ip:'暂无更新记录';
  const can=enabled||safe(r);
  return b.row(r.lookup_host||sid,`${r.use_ipv6==='1'?'IPv6 / AAAA':'IPv4 / A'} · ${r.service_name||'自定义服务商'} · ${info?.pid?'运行中':'尚未运行或无运行记录'} · ${ip}`,
   [b.switchAction('更新此域名',enabled,()=>b.change('ddns',cfg,[{op:'set',sid,values:{enabled:enabled?'0':'1'}}],
    enabled?'停用这条域名更新规则。':'请核对 Cloudflare 域名和 API 令牌后启用 HTTPS 更新。'),write&&can)],{icon:'link',status:b.flagPill(enabled),note:!can?'其他服务商或高级设置请在专业模式编辑。':null});
 });
 const provider=b.choose(providers,providers[0]?.[0]),zone=b.input('','example.com'),domain=b.input('','home.example.com'),token=b.input('','Cloudflare API Token','password',512);
 const add=b.button('添加域名',()=>{
  const host=domain.value.trim().toLowerCase(),base=zone.value.trim().toLowerCase(),secret=token.value,pr=provider.value;
  if(!providers.some(([n])=>n===pr)||!b.domain(host)||!b.domain(base)||(host!==base&&!host.endsWith('.'+base))||!secret||!b.safeSecret(secret))b.fail('请输入所属 Zone、有效完整域名和 API Token。域名必须属于该 Zone。');
  if(!global||global.cacert==='IGNORE')b.fail('全局 HTTPS 校验设置不安全，请先在专业模式修正。');
  if(rules.some(r=>r.lookup_host===host&&r.service_name===PROVIDER&&r.use_ipv6===(pr==='6'?'1':'0')))b.fail('已有相同域名与协议规则。');
  const v6=pr==='6',net=v6?'wan6':'wan',sid=b.newId(cfg,'ddns'),providerDomain=(host===base?'':host.slice(0,-base.length-1))+'@'+base;
  return b.change('ddns',cfg,[{op:'add',sid,type:'service',values:{enabled:'0',service_name:PROVIDER,lookup_host:host,domain:providerDomain,
    username:'Bearer',password:secret,use_https:'1',cacert:CA,use_ipv6:v6?'1':'0',ip_source:'network',ip_network:net,interface:net}}],
    '创建默认停用的 Cloudflare HTTPS 域名规则（'+host+'）。检查凭据后，再单独启用。');
 },true,write&&providers.length>0&&!!global);
 return b.layout('动态域名 DDNS','让自己的域名随公网地址变化自动更新。',[
  b.card('域名更新',null,[b.facts([['自动更新',auto===null?b.pill('状态不可用','unknown'):b.flagPill(auto)],['现有规则',cfg?rules.length:'—']])],toggle?[toggle]:[]),
  b.card('我的域名',null,list.length?list:[b.empty('尚未添加域名。')]),
  b.card('添加 Cloudflare 域名','基础模式使用固件内置的 Cloudflare 服务商。其他服务商请切换专业模式。',providers.length?[b.fields(b.field('地址类型',provider),b.field('Cloudflare Zone',zone,'例如 example.com'),b.field('完整域名',domain),b.field('API Token',token,'创建 API 令牌时，为对应 Zone 授予读取及 DNS 编辑权限。')),add,b.textNote('添加后启用规则，通过 HTTPS 更新域名。需要从外网访问时，请先确认公网地址可达；内网穿透可使用 NATMap 或 FRP。')]:[b.empty('Cloudflare 服务商配置读取失败，请检查 DDNS 软件包。')])],
  [b.button('重新读取',b.reload)]);
 }
});
