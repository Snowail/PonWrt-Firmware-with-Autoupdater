// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require ui';
'require ponwrt.basic.service as b';
'require ponwrt.controls as controls';
const status=rpc.declare({object:'ponwrt.zerotier',method:'status',reject:true});
const preview=rpc.declare({object:'ponwrt.zerotier',method:'preview',params:['request'],reject:true});
const apply=rpc.declare({object:'ponwrt.zerotier',method:'apply',params:['request','expect'],reject:true});
const confirm=rpc.declare({object:'ponwrt.zerotier',method:'confirm',params:['token'],reject:true});
const rollback=rpc.declare({object:'ponwrt.zerotier',method:'rollback',params:['token'],reject:true});
const networkId=v=>/^[0-9a-f]{16}$/i.test(v);
const alias=v=>/^[A-Za-z][A-Za-z0-9_]{0,14}$/.test(v)&&!(/^(?:lo$|loopback$|wan|wwan|pon|lan|guest|br_|cellular)/i.test(v));
const TOKEN='ponwrt-zerotier-txn';
const tokenOK=v=>typeof v==='string'&&/^[0-9a-f]{32}$/i.test(v);
function getToken(){try{const v=sessionStorage.getItem(TOKEN);return tokenOK(v)?v:null;}catch(e){return null;}}
function setToken(t){try{if(t)sessionStorage.setItem(TOKEN,t);else sessionStorage.removeItem(TOKEN);return true;}catch(e){return false;}}
const ERR={invalid:'请求格式有误',bad_network_id:'网络 ID 必须为 16 位十六进制',bad_interface:'接口名无效或保留（例如 WAN、LAN、PON），请用字母开头的 1–15 位字母、数字或下划线',choose_existing:'已存在绑定实际设备的逻辑接口，请选择并复用，不创建重复接口',interface_conflict:'接口名或设备与已有配置冲突，不覆盖',interface_referenced:'设备/接口已被其他接口、防火墙或 DHCP 配置引用，请在专业模式核对',duplicate_network:'网络 ID 已存在或重复，请查看现有记录',advanced_network:'该网络设置了高级路由、DNS 或防火墙，请在专业模式处理',not_joined:'先启用服务并加入网络',not_authorized:'尚未检测到已授权的真实网卡，请等待控制端批准并重新检测',managed_modified:'本功能所属的接口或 DNS 记录已被修改，不自动覆盖或清理，请在专业模式核对',device_changed:'控制端实际网卡已变化；请退出后重新加入或先手工核对旧绑定',dns_multiple:'检测到多个 dnsmasq 实例，请在专业模式选择正确实例',dns_custom:'dnsmasq 存在自定义监听地址、通配或非列表配置，请在专业模式核对',dns_excluded:'dnsmasq 显式排除了该接口；不会移除您的排除规则',dns_disabled:'dnsmasq DNS 端口已停用',dns_default_unsafe:'dnsmasq 默认监听范围未限制本地服务，请先在专业模式核对',dns_last_interface:'移除最后一条明确 dnsmasq 监听项会变成默认监听所有接口，已阻止；请先在专业模式设置安全范围',await_interface:'netifd 尚未确认真实接口和设备，请稍候重新检测或回滚',await_dns:'dnsmasq 运行生成配置尚未确认实际设备，请稍候重新检测或回滚',pending:'已有待确认配置，请先保留或回滚',stale:'配置或实际设备已改变，请重新检测并预览',expired:'事务已失效，等待自动回滚后重试',not_found:'记录已不存在，请重新检测'};
const button=(text,fn,primary=false,enabled=true)=>controls.button(text,{kind:text.includes('添加')?'add':text.includes('删除')?'danger':primary?'primary':'secondary',disabled:!enabled,onClick:async(e)=>{const node=e.currentTarget;if(node.disabled)return;node.disabled=true;try{await fn();}catch(e){b.notice(e?.safe?e.message:'操作未确认成功，请重新检测。',true);}finally{if(node.isConnected)node.disabled=!enabled;}}});
const why=code=>ERR[code]||'操作未确认成功，请重新检测；不会自动覆盖已有配置。';
function requireOK(r){if(!r?.ok)b.fail(why(r?.error));return r;}
function list(v){return Array.isArray(v)?v:[];}
function dnsText(code){return ({dns_default:'原有默认本地监听范围，无需增加列表项',dns_default_unsafe:'原有默认范围未限制本地服务，请专业核对',dns_whitelist:'现有明确监听列表尚未包含',dns_included:'现有监听列表已包含该接口',dns_excluded:'现有明确排除规则',dns_multiple:'存在多个 dnsmasq 实例，请专业核对',dns_custom:'自定义监听配置，请专业核对',dns_disabled:'DNS 端口已停用'})[code]||'待检测';}
function runtimeText(code){return ({included:'生成配置含实际设备',default:'生成配置为默认范围',excluded:'生成配置明确排除',not_included:'生成配置尚未包含'})[code]||'运行生成配置待确认';}
function liveLabel(n){if(n.joined==='OK'&&n.device)return n.bound?'已授权 · 已绑定':n.configured?'已配置 · 待 netifd 生效':'已授权 · 待绑定';if(n.joined==='ACCESS_DENIED')return '控制端尚未授权';if(n.joined==='REQUESTING_CONFIGURATION')return '正在等待配置';if(n.joined==='unsafe_device')return '检测到不安全或无法核对的设备';if(n.joined==='duplicate')return '设备关联冲突';return n.enabled?'等待实际设备':'已停用';}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 async load(){const [cfg,service,st]=await Promise.all([b.config('zerotier'),b.status('zerotier'),status().catch(()=>null)]);return {cfg,service,st};},
 render({cfg,service,st}){
 const global=b.named(cfg,'global','zerotier'),write=b.W()&&!!global;let current=st||{},svc=service,busy=false,working=false;
 let attempted=new Set(),token=getToken();const results=E('div'),topStatus=E('div'),message=E('p',{class:'pg-basic-muted',role:'status'});
 const inspect=async()=>{if(working)return;working=true;try{const [r,s]=await Promise.all([status(),b.status('zerotier')]);current=requireOK(r);svc=s;if(!current.pending&&token){token=null;setToken(null);}draw();}catch(e){message.textContent=e.safe?e.message:'实际状态无法读取，禁止自动配置。';current={ok:false};draw();}finally{working=false;}maybeAuto();};
 function writeable(){return write&&current.ok===true&&!current.pending&&!busy;}
 const reread=button('重新检测',inspect);
 async function execute(req,expect){if(!writeable())b.fail('当前有待确认事务或写入权限不足。');busy=true;draw();try{
  await b.clean();const r=requireOK(await apply(JSON.stringify(req),expect));if(!tokenOK(r.token))b.fail('未获得事务标识；请等待自动回滚。');
  token=r.token;if(!setToken(token))message.textContent='无法在浏览器保存事务标识，请保持本页打开；未确认会自动回滚。';
  current={ok:true,pending:true,remaining:r.seconds||90,ready:false};ui.hideModal();draw();
 }finally{busy=false;}await inspect();}
 async function run(req,automatic=false){if(!writeable())b.fail('当前状态禁止写入。');busy=true;draw();let r;
  try{await b.clean();r=requireOK(await preview(JSON.stringify(req)));}finally{busy=false;draw();}
  if(!r.change){b.notice('已是所请求的配置，未做重复修改。');return;}
  if(!tokenOK(r.expect))b.fail('预览标识无效');
  if(automatic){message.textContent='已检测到控制端授权与实际设备，正在创建您已确认的接口；需在回滚期限内核对并保留。';await execute(req,r.expect);return;}
  const go=button('确认并应用',()=>execute(req,r.expect),true,writeable());
  ui.showModal('复核 ZeroTier 配置变更',[E('p',{},'只修改下列范围，任何更改均有 90 秒自动回滚保护。退出或重绑可能中断通过该虚拟网络连接的管理会话，建议从本地 LAN 操作。'),E('ul',{},list(r.summary).map(x=>E('li',{},String(x)))),b.actions(button('取消',()=>ui.hideModal()),go)]);
 }
 function maybeAuto(){if(!writeable()||document.hidden||!L.Poll.active()||document.body.classList.contains('modal-overlay-active'))return;const n=list(current.networks).find(x=>x.auto_ready===true&&networkId(x.id)&&!attempted.has(x.id));if(!n)return;
  attempted.add(n.id);run({action:'bind',id:n.id},true).catch(e=>{message.textContent=e.safe?e.message:'自动绑定未确认成功；请重新检测后手动完成。';draw();});
 }
 async function finish(keep){if(!write||!current.pending||!tokenOK(token)||busy)return;busy=true;draw();try{
  requireOK(await(keep?confirm(token):rollback(token)));setToken(null);token=null;message.textContent=keep?'配置已保留。':'配置已回滚。';
 }finally{busy=false;}await inspect();}
 function edit(n,join=false){if(!writeable())return;
  const choices=list(n.candidates),name=b.input(n.interface||(choices.length===1?choices[0]:''),'例如 studiozt','text',15);
  const pick=choices.length?E('div',{class:'pg-basic-actions'},choices.map(v=>button(v,()=>{name.value=v;},false,true))):null;
  ui.showModal(join?'加入并配置接口':'关联逻辑接口',[
    b.textNote(choices.length?'已检测到以下关联接口，点击名称复用。手工网络及高级选项保持不变。':'请输入自定义逻辑接口名；授权后将创建无协议接口。'),
    pick,b.field('自定义接口名',name,'字母开头，1–15 位；选择已有接口不会覆盖其设置。'),
    b.textNote('DNS 监听将自动核对并在必要时添加该接口；保留原有监听范围与防火墙策略。'),
    b.actions(button('取消',()=>ui.hideModal()),button('预览配置',async()=>{const value=name.value.trim();if(!alias(value))b.fail(why('bad_interface'));ui.hideModal();await run({action:join?'join':'configure',id:n.id,interface:value});},true,writeable()))].filter(Boolean));
 }
 function addNetwork(){if(!writeable())return;
  const network=b.input('','16 位网络 ID','text',16),name=b.input('','例如 studiozt','text',15);
  const submit=button('预览配置',async()=>{const id=network.value.trim().toLowerCase(),value=name.value.trim();if(!networkId(id))b.fail(why('bad_network_id'));if(!alias(value))b.fail(why('bad_interface'));ui.hideModal();await run({action:'add',id,interface:value});},true,writeable());
  ui.showModal('添加网络',[controls.field('网络 ID',network),controls.field('自定义接口名',name,{hint:'授权后将建立真实 netifd 无协议接口。'}),b.textNote('新网络默认停用，需启用并经受信任控制端批准。绑定后自动核对 DNS 监听；不开放防火墙。'),b.actions(button('取消',()=>ui.hideModal()),submit)]);
 }
 function draw(){
  const pending=current.pending===true,can=writeable();
  const rows=list(current.networks),enabled=current.ok&&!pending?current.global===true:b.yes(global?.enabled);
  const toggle=controls.toggle(enabled,{label:'ZeroTier 服务',disabled:!(can&&(enabled||rows.every(n=>!n.enabled||n.safe))),onChange:async(checked,event,node)=>{
   node.checked=enabled;
   try{
    if(!can)b.fail('当前有待确认事务或状态不可用');if(!enabled&&rows.some(n=>n.enabled&&!n.safe))b.fail('存在高级启用网络，请在专业模式核对。');
    await b.clean();const fresh=await b.config('zerotier',true),g=b.named(fresh,'global','zerotier');if(!g||b.yes(g.enabled)!==enabled)b.fail('服务状态已变化，请重新检测。');await b.change('zerotier',fresh,[{op:'set',sid:'global',values:{enabled:enabled?'0':'1'}}],enabled?'停用虚拟网络服务，保留已配置网络及接口意图。':'启动已配置的受信任网络，不自动添加防火墙区域或规则。');
   }catch(e){b.notice(e?.safe?e.message:'服务状态无法修改，请重新检测。',true);}
  }});
  topStatus.replaceChildren(b.facts([['进程状态',b.statusPill(svc)],['已配置网络',current.ok&&!pending?rows.length:'—']]),controls.row('ZeroTier 服务',toggle,{hint:'启用后连接已有网络；继续保留原防火墙和路由。'}));
  results.replaceChildren();
  if(pending){results.append(b.card('确认或回滚变更','请在剩余时间内确认管理连接、实际设备和运行配置。',[b.facts([['剩余时间',String(current.remaining??'—')+' 秒'],['验证状态',b.pill(current.ready===true?'已满足确认条件':'待实际生效',current.ready===true?'live':'warn')]]),
    current.binding?b.facts([['逻辑接口',current.binding.interface],['实际设备',current.binding.device],['DNS 监听','需运行配置确认']]):null,
    b.textNote(!token?'事务来自另一个会话或浏览器未保留标识，请等待自动回滚。':current.ready===true?'确认后保存配置；不确认则由 rpcd 自动回滚。':why(current.reason||'await_interface')),b.actions(button('重新检测',inspect),button('立即回滚',()=>finish(false),false,write&&!!token&&!busy),button('保留配置',()=>finish(true),true,write&&!!token&&!busy&&current.ready===true))]));return;}
  if(!current.ok){const existing=b.sections(cfg,'network').map(n=>b.row(String(n.id||n['.name']||'未知记录'),'原有 UCI 配置 · 实际授权与设备未知',[],{icon:'network',status:b.flagPill(n.enabled==null?true:b.yes(n.enabled),'配置已启用','配置停用')}));results.append(b.card('我的网络',null,[b.textNote('专用管理状态无法读取；以下仅显示原有配置，禁止修改。可在专业模式核对。'),...(existing.length?existing:[b.empty('网络状态不可用')])]));return;}
  const listRows=rows.map(n=>{
   const live=liveLabel(n),desc=[n.device?'实际设备 '+n.device:null,n.interface?'逻辑接口 '+n.interface+' · 不配置协议'+(n.native?'（复用）':''):list(n.candidates).length?'存在多个关联接口，请选择':'未设置逻辑接口',list(n.ipv4).length?'IPv4 '+list(n.ipv4).join('、'):null,list(n.ipv6).length?'IPv6 '+list(n.ipv6).join('、'):null].filter(Boolean).join(' · ');
   const tools=[];if(n.enabled)tools.push(button('退出网络',()=>run({action:'leave',id:n.id}),false,can));else tools.push(button(n.interface?'加入网络':'加入并配置',()=>n.interface?run({action:'join',id:n.id}):edit(n,true),true,can&&n.safe));
   tools.push(button('配置接口',()=>edit(n),false,can&&(n.can_configure===true||n.safe)));tools.push(button('删除记录',()=>run({action:'delete',id:n.id}),false,can));
   if(n.manual_ready||n.auto_ready)tools.push(button('完成实际绑定',()=>{attempted.add(n.id);return run({action:'bind',id:n.id});},true,can));
   const notes=[n.block?why(n.block):null,n.interface?'DNS 监听：'+dnsText(n.dns_scope)+' · '+runtimeText(n.dns_runtime):'先设置自定义接口名，授权后依据实际网卡自动建立。',!n.safe?'保留已有高级网络选项，不自动修改。':null].filter(Boolean).join('；');
   return b.row(n.id,desc,tools,{icon:'network',status:b.pill(live,n.joined==='OK'&&n.bound?'live':n.block||n.joined==='unsafe_device'?'warn':n.enabled?'neutral':'off'),note:notes});
  });
  for(const o of list(current.orphans))listRows.push(b.row(o.id,'原网络记录已不存在 · '+String(o.interface||'—'),[button('核对并清理所属配置',()=>run({action:'orphan_cleanup',id:o.id}),false,can)],{icon:'network',status:b.pill('残留待检查','warn')}));
  results.append(b.card('我的网络',current.live_available?'依据控制端授权、实际内核设备与地址展示。':'ZeroTier CLI 暂不可用，等待真实设备；不会猜测接口名。',listRows.length?listRows:[b.empty('暂无网络。')],[button('添加网络',addNetwork,true,can)]));
 }
 draw();const root=b.layout('虚拟局域网 ZeroTier','受信任控制端批准后，使用真实网卡建立逻辑接口。',[
 b.card('服务状态',null,[topStatus,message]),E('div',{class:'pg-zt-results'},results)], [reread]);
 // UI-only deferred intent: previously explicitly confirmed, no hidden
 // background writes when page is closed, hidden, read-only or Poll is paused.
 L.Poll.add(inspect,5);setTimeout(()=>{if(root.isConnected)maybeAuto();},100);
 return root;
 }
});
