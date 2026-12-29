/* SPDX-License-Identifier: MIT */
'use strict';
'require baseclass';
'require rpc';
'require ui';
'require ponwrt.basic.service as b';
'require ponwrt.controls as controls';
const status=rpc.declare({object:'ponwrt.gameblock',method:'matrix_status',reject:true});
const suggest=rpc.declare({object:'ponwrt.gameblock',method:'matrix_suggest',params:['profile','level'],reject:true});
const preview=rpc.declare({object:'ponwrt.gameblock',method:'matrix_preview',params:['request'],reject:true});
const apply=rpc.declare({object:'ponwrt.gameblock',method:'matrix_apply',params:['request'],reject:true});
const verify=rpc.declare({object:'ponwrt.gameblock',method:'matrix_verify',params:['profile'],reject:true});
const recover=rpc.declare({object:'ponwrt.gameblock',method:'matrix_recover',reject:true});
const rollbackLegacy=rpc.declare({object:'ponwrt.gameblock',method:'rollback',reject:true});
const brands={PlayStation:'Sony PlayStation',Switch:'Nintendo Switch',Xbox:'Microsoft Xbox',Steam:'Valve Steam',Epic:'Epic Games'};
const levels=[['firmware','仅版本检测'],['expanded','检测 + 固件下载'],['platform','整个平台']];
const arr=v=>Array.isArray(v)?v:[];
const clone=v=>JSON.parse(JSON.stringify(v));
const lines=v=>Array.from(new Set(v.split(/\r?\n/).map(s=>s.trim().toLowerCase()).filter(Boolean)));
const error=(r,fallback)=>b.fail(typeof r?.error==='string'?r.error:fallback);
function render(st){
 if(!st?.ok||!st.config||!Array.isArray(st.config.rows))return b.layout('游戏机屏蔽','',[b.card('状态','暂时无法读取规则。',[b.button('重新读取',b.reload)])]);
 const cfg=st.config;cfg.devices=arr(cfg.devices);cfg.allow=arr(cfg.allow);for(const r of cfg.rows)r.domains=arr(r.domains);
 const writable=b.W(),canEdit=writable&&!st.recovery&&!st.legacy;
 let pending=false;
 const all=E('div',{class:'pg-fwupdate'});
 let live=st.active&&st.compatible;
 const cfgcopy=()=>clone(cfg);
 const scopeLabel=v=>v==='global'?'全局 · 本机 DNS':'绑定设备 · 本机 DNS';
 const count=cfg.rows.filter(r=>r.enabled).length;
 const currentDomains=arr(st.domains);
 const inside=(d,s)=>d===s||d.endsWith('.'+s);
 const effective=r=>r.enabled?r.domains.filter(d=>currentDomains.includes(d)):r.domains;
 async function submit(next,title,quick=false){
  if(!canEdit||pending)return;
  pending=true;
  try{
   await b.clean();
   const r=await preview(JSON.stringify({config:next})).catch(()=>null);
   if(!r?.ok)return error(r,'规则预览失败');
   if(quick){
    const out=await apply(JSON.stringify({config:next,confirmed:true})).catch(()=>null);
    if(!out?.ok)return error(out,'规则未应用；请重新读取状态');
    b.reload();return;
   }
   const added=arr(r.domains).filter(x=>!currentDomains.includes(x));
   const removed=currentDomains.filter(x=>!arr(r.domains).includes(x));
   const changes=E('div',{class:'pg-fwupdate-preview'},[
    E('p',{},'范围：'+scopeLabel(next.scope)+(next.scope==='devices'?' · '+next.devices.join('、'):'')),
    E('p',{},'启用平台：'+next.rows.filter(x=>x.enabled).map(x=>brands[x.profile]).join('、')),
    added.length?E('div',{},[E('strong',{},'新增拦截域名'),E('ul',{},added.map(x=>E('li',{},x)))]):null,
    removed.length?E('div',{},[E('strong',{},'取消拦截域名'),E('ul',{},removed.map(x=>E('li',{},x)))]):null,
    next.rows.some(x=>x.enabled&&x.level==='platform')?b.textNote('整个平台会同时影响相关商店、游戏下载、账户与联网服务。'):null,
    next.rows.some(x=>x.enabled&&x.level==='expanded')?b.textNote('同时拦截已知固件下载域名；尚未确认独立下载端点的平台保留检测规则。'):null,
    next.scope==='devices'?b.textNote('按设备匹配发往路由器的 DNS 请求。首次启用请在对应设备测试联网。'):b.textNote('影响所有使用路由器 DNS 的客户端。应用可能短暂重启 DNS。')
   ].filter(Boolean));
   const cancel=b.button('取消',()=>ui.hideModal());
   const go=b.button('确认并应用',async()=>{
    await b.clean();
    const out=await apply(JSON.stringify({config:next,confirmed:true})).catch(()=>null);
    if(!out?.ok)return error(out,'规则未应用；请重新读取状态');
    ui.hideModal();b.reload();
   },true,writable);
   ui.showModal(title,[changes,b.actions(cancel,go)]);
  }finally{pending=false;}
 }
 async function edit(row,initial){
  if(!canEdit)return;
  let seq=0;
  const level=b.choose(levels,initial||row.level),area=b.area(row.domains.join('\n'),'每行一个已核对的完整域名',7);
  const hints=E('p',{class:'pg-basic-muted','aria-live':'polite'});
  const levelText={
   firmware:'优先屏蔽获取新系统版本信息的域名。暂无数据的平台请实测后补充。',
   expanded:'在版本检测规则上增加已核对的独立系统固件下载地址。',
   platform:'GeoSite 平台域名，也涉及商店、游戏、账户和联网。'
  };
  async function load(){
   const id=++seq,v=level.value;hints.textContent='正在读取候选域名…';
   const r=await suggest(row.profile,v).catch(()=>null);
   if(id!==seq)return;
   if(!r?.ok){hints.textContent='候选暂不可用，保留原有域名。';return;}
   area.value=arr(r.domains).join('\n');hints.textContent=levelText[v]+(arr(r.domains).length?'':' 目前待补充。')+(row.profile==='PlayStation'||row.profile==='Switch'?' 来源为公开协议研究，等待本机型验证。':'');
  }
  level.addEventListener('change',load);area.addEventListener('input',()=>{++seq;});
  hints.textContent=levelText[level.value];
  ui.showModal(brands[row.profile]+' · 屏蔽规则',[
   b.field('屏蔽强度',level),hints,b.field('拦截域名',area),
   b.textNote('IP / CIDR：暂无已验证的专属地址。共享 CDN 网段暂不拦截。'),
   b.actions(b.button('读取预设域名',load,false,writable),b.button('取消',()=>ui.hideModal()),b.button('预览更改',async()=>{
    const next=cfgcopy(),r=next.rows.find(x=>x.profile===row.profile);r.level=level.value;r.domains=lines(area.value);
    if(r.domains.length>64||r.domains.some(x=>!b.domain(x)))return b.fail('请输入有效域名（最多 64 个）。');
    if(r.enabled&&!r.domains.length)return b.fail('启用状态至少需要一个已核对域名。');
    ui.hideModal();await submit(next,'确认平台规则');
   },true,writable))
  ]);
  if(initial&&initial!==row.level)await load();
 }
 const headers=E('div',{class:'pg-fwupdate-row pg-fwupdate-header'},['平台','屏蔽强度','规则','状态','验证 / 开关'].map(v=>E('span',{},v)));
 const rows=cfg.rows.map(r=>{
  const name=brands[r.profile]||r.profile;
  const result=E('small',{class:'pg-basic-muted','aria-live':'polite'});
  const sw=controls.toggle(r.enabled,{label:name+' 固件屏蔽',disabled:!canEdit||(!r.enabled&&(!st.compatible||!r.domains.length))||null,onChange:async(checked,e,node)=>{
   node.checked=r.enabled;if(!canEdit)return;
   if(checked&&!r.domains.length)return b.fail('请先补充该平台的域名规则。');
   const n=cfgcopy();n.rows.find(x=>x.profile===r.profile).enabled=checked;
   try{await submit(n,(checked?'启用 ':'停用 ')+name,!checked||r.approved===true);}catch(err){b.showError(err);}
  }});
  const select=b.choose(levels,r.level);select.disabled=!canEdit;
  select.setAttribute('aria-label',name+' 屏蔽强度');select.addEventListener('change',()=>{const v=select.value;select.value=r.level;edit(r,v).catch(b.showError);});
  const verifyBtn=b.button('验证',async()=>{
   const v=await verify(r.profile).catch(()=>null);
   if(!v?.ok)return error(v,'验证暂不可用');
   if(!v.active){result.textContent='规则尚未运行';return;}
   const c=arr(v.connectivity);result.textContent='本机解析拦截 '+v.blocked+'/'+v.tested+'（A / AAAA）'+(c.length?'；连通测试 '+c.filter(x=>x.resolved).length+'/'+c.length:'')+(v.scope==='devices'?'；请在绑定设备验证':'');
  },false,writable&&r.enabled&&!!st.active);
  verifyBtn.setAttribute('aria-label','验证 '+name);
  const label=!r.domains.length?'待补充':r.enabled?(live&&effective(r).length?(cfg.scope==='devices'?'已应用':'运行中'):'待应用'):'已停用';
  return E('div',{class:'pg-fwupdate-row'},[
   E('div',{class:'pg-fwupdate-platform'},[b.icon('game'),E('strong',{},name)]),
   select,
   E('div',{class:'pg-fwupdate-rules'},[E('strong',{},String(r.domains.length)+' 域名'),E('small',{class:'pg-basic-muted'},'IP 0'),b.button('编辑',()=>edit(r),false,canEdit)]),
   E('div',{class:'pg-fwupdate-state'},[b.pill(label,(label==='运行中'||label==='已应用')?'live':label==='待应用'||label==='待补充'?'warn':'off'),E('small',{class:'pg-basic-muted'},r.level==='platform'?'GeoSite / 手动':r.profile==='PlayStation'||r.profile==='Switch'?'协议研究 / 手动':'实测待补充 / 手动'),result]),
   E('div',{class:'pg-fwupdate-actions'},[verifyBtn,sw])
  ]);
 });
 const scope=b.choose([['global','全局（所有本机 DNS 客户端）'],['devices','仅绑定设备（MAC / IP）']],cfg.scope);scope.disabled=!canEdit;
 scope.addEventListener('change',async()=>{const v=scope.value;scope.value=cfg.scope;
  if(v==='devices'&&count&&!st.scope_available)return b.notice('当前 LAN 防火墙或 DAE 环境尚不支持按设备应用。',true);
  const n=cfgcopy();n.scope=v;try{await submit(n,'确认屏蔽范围');}catch(e){b.showError(e);}
 });
 const input=b.input('','MAC / IPv4 / IPv6','text',64);
 const neighbours=Object.entries(st.devices||{}).filter(([m,v])=>typeof v==='string');
 const pick=b.choose([['','请选择可见设备'],...neighbours.map(([m,v])=>[m,m+' · '+v])],'');pick.disabled=!canEdit;pick.addEventListener('change',()=>{if(pick.value)input.value=pick.value;});
 async function addDevice(){
  const val=input.value.trim();if(!val)return b.fail('请输入 MAC 或完整 IP。');
  const n=cfgcopy();if(n.devices.includes(val))return b.fail('已绑定此设备。');n.devices.push(val);
  await submit(n,'添加目标设备');
 }
 async function removeDevice(d){const n=cfgcopy();n.devices=n.devices.filter(x=>x!==d);await submit(n,'移除目标设备');}
 const deviceRows=cfg.devices.map(d=>b.row(d,neighbours.find(x=>x[0]===d)?.[1]||null,[b.button('移除',()=>removeDevice(d),'danger',canEdit)],{icon:'devices'}));
 const allowInput=b.input('','例如 connect.example.com','text',253);
 async function changeAllow(add,d){
  const n=cfgcopy();if(add){const val=allowInput.value.trim().toLowerCase();if(!b.domain(val)||n.allow.includes(val))return b.fail('请输入有效且未添加的域名。');n.allow.push(val);}else n.allow=n.allow.filter(x=>x!==d);
  await submit(n,'更新连接测试允许域名');
 }
 const allowRows=cfg.allow.map(d=>b.row(d,'自定义允许域名',[b.button('移除',()=>changeAllow(false,d),'danger',canEdit)],{icon:'shield'}));
 const builtIn=arr(st.builtin);
 const top=[];
 if(count&&!st.recovery&&!st.legacy)top.push(b.button('全部停用',()=>{const n=cfgcopy();n.rows.forEach(r=>{r.enabled=false;});return submit(n,'全部停用');},false,writable));
 if(st.legacy)top.push(b.button('撤销旧版规则',()=>b.confirm('撤销旧版规则','恢复旧版 DNS 屏蔽前的状态，再使用新版平台规则。',async()=>{const x=await rollbackLegacy();if(!x?.ok)error(x,'撤销失败');b.reload();}),false,writable));
 if(st.recovery)top.push(b.button('恢复 DNS 规则状态',()=>b.confirm('恢复规则状态','撤销本功能可确认的运行资源，保留已保存的配置。',async()=>{const x=await recover();if(!x?.ok)error(x,'恢复失败');b.reload();}),false,writable));
 if(st.rules_need_refresh&&!st.recovery&&!st.legacy)top.push(b.button('应用新版内置规则',()=>submit(cfgcopy(),'应用新版内置规则'),true,writable&&st.compatible));
 if(!st.recovery&&!st.legacy&&count&&!st.active)top.push(b.button('应用已保存规则',()=>submit(cfgcopy(),'恢复已保存规则'),true,writable&&st.compatible));
 const layout=b.layout('游戏机屏蔽','优先阻止自动系统固件更新，按平台独立启停。',[
  b.card('屏蔽概览',null,[b.facts([['已启用平台',String(st.active?count:0)+' / 5'],['屏蔽范围',scopeLabel(cfg.scope)],['绑定设备',String(cfg.devices.length)],['当前状态',b.pill(st.legacy?'旧版规则':st.recovery?'待恢复':live?(cfg.scope==='devices'?'待设备验证':'运行中'):count?'待应用':'已停用',live?'live':count||st.recovery?'warn':'off')]]),st.reason?b.textNote(st.reason):null,st.legacy?b.textNote('检测到旧版单平台规则。请先撤销后设置新版规则。'):null]),
  b.card('平台固件更新','默认仅检测新系统版本；可选固件下载或整个平台。',[headers,...rows]),
  b.card('控制设备','全局范围覆盖路由器 DNS 客户端；绑定模式使用防火墙识别目标 MAC/IP。',[b.field('屏蔽范围',scope),cfg.devices.length?E('div',{},deviceRows):b.empty('尚未绑定设备'),b.fields(b.field('可见设备',pick),b.field('MAC 或 IP',input)),b.actions(b.button('添加设备',addDevice,'add',canEdit)),b.textNote('绑定设备模式仅重定向发往路由器的 UDP/TCP 53 请求（IPv4/IPv6），保留其他设备的 DNS。')]),
  b.card('连接测试允许域名','内置规则自动维护，始终优先放行。',[E('div',{class:'pg-fwupdate-builtins'},[
    E('strong',{},'固件内置'),st.rules_need_refresh?b.textNote('内置规则已更新，应用新版规则后生效。'):null,
    ...builtIn.map(g=>E('div',{class:'pg-fwupdate-allow-group'},[E('small',{class:'pg-basic-muted'},brands[g.profile]||g.profile),E('div',{class:'pg-fwupdate-allow'},arr(g.domains).map(d=>b.pill(d)))])),
    !builtIn.length?b.textNote('内置允许规则暂不可用。'):null
   ].filter(Boolean)),E('strong',{},'额外允许域名'),...allowRows,b.fields(b.field('自定义允许域名',allowInput)),b.actions(b.button('添加允许域名',()=>changeAllow(true),'add',canEdit)),b.textNote('直接 IP、已缓存地址和外部加密 DNS 使用独立路径；本页验证本机解析。')])
 ],top);
 all.append(E('style',{},`
.pg-fwupdate .pg-basic-service-grid{grid-template-columns:repeat(12,minmax(0,1fr))}
.pg-fwupdate .pg-basic-card{--pg-basic-span:12}
.pg-fwupdate .pg-basic-card:nth-child(3),.pg-fwupdate .pg-basic-card:nth-child(4){--pg-basic-span:6;align-self:stretch}
.pg-fwupdate .pg-basic-fact:nth-child(2)>strong{font-size:16px}
.pg-fwupdate-row{display:grid;grid-template-columns:minmax(145px,1.3fr) minmax(145px,1fr) minmax(110px,.7fr) minmax(90px,.65fr) minmax(105px,.7fr);align-items:center;gap:10px;padding:13px 0;border-bottom:1px solid var(--pg-stroke)}
.pg-fwupdate-row:last-child{border-bottom:0}
.pg-fwupdate-header{color:var(--pg-muted);font-size:12px;padding-top:4px}
.pg-fwupdate-platform,.pg-fwupdate-rules,.pg-fwupdate-actions{display:flex;align-items:center;gap:8px;min-width:0}
.pg-fwupdate-platform .pg-icon{color:var(--pg-muted);flex:none}
.pg-fwupdate-platform strong{font-size:14px;overflow-wrap:anywhere}
.pg-fwupdate-rules{flex-wrap:wrap}.pg-fwupdate-rules small,.pg-fwupdate-state small{display:block}.pg-fwupdate-rules .pg-ui-button{min-height:28px;padding:3px 9px}
.pg-fwupdate-row select{width:100%;min-width:0}
.pg-fwupdate-state small{margin-top:5px}
.pg-fwupdate-allow{display:flex;gap:5px;flex-wrap:wrap;overflow-wrap:anywhere}
.pg-fwupdate-builtins{display:grid;gap:10px;padding-bottom:12px;margin-bottom:12px;border-bottom:1px solid var(--pg-stroke)}.pg-fwupdate-allow-group{display:grid;gap:6px}
.pg-fwupdate-preview ul{max-height:220px;overflow:auto;overflow-wrap:anywhere}
@media(max-width:1000px){.pg-fwupdate-row{grid-template-columns:minmax(120px,1fr) minmax(112px,1fr) minmax(85px,.75fr) minmax(75px,.65fr) minmax(80px,.65fr);gap:8px}.pg-fwupdate-actions{flex-wrap:wrap}}
@media(max-width:760px){.pg-fwupdate .pg-basic-card:nth-child(n){--pg-basic-span:12}.pg-fwupdate-header{display:none}.pg-fwupdate-row{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:9px 12px;padding:14px 0}.pg-fwupdate-platform{grid-column:1/-1}.pg-fwupdate-state{grid-column:1}.pg-fwupdate-actions{grid-column:2;justify-content:flex-end}}
`),layout);
 return all;
}
return baseclass.extend({load:()=>status().catch(()=>null),render});
