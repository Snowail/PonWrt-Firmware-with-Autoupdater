'use strict';
'require baseclass';
'require rpc';
'require ui';
'require uci';
'require dom';
'require ponwrt.network-page as net';
'require ponwrt.basic.config as cfg';
const tr=net.tr;
const state=rpc.declare({object:'ponwrt.wanvlan',method:'bridge_status',expect:{'':{}}}),
 preview=rpc.declare({object:'ponwrt.wanvlan',method:'bridge_preview',params:['kind','port','vid'],expect:{'':{}}}),
 apply=rpc.declare({object:'ponwrt.wanvlan',method:'bridge_apply',params:['kind','port','vid','expect'],expect:{'':{}}}),
 confirm=rpc.declare({object:'ponwrt.wanvlan',method:'confirm',params:['token'],expect:{'':{}}}),
 rollback=rpc.declare({object:'ponwrt.wanvlan',method:'rollback',params:['token'],expect:{'':{}}}),
 access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const errors={bridge_management:tr('没有另一条已连通的独立管理 LAN。请先将管理电脑接到保留的有线 LAN 口，再重试。','No other connected management LAN. Connect your management PC to a retained wired LAN port first.'),bridge_custom:tr('当前不是可安全自动转换的标准布局，或已有桥接被其他配置修改。请使用专业模式。','Custom or changed topology; automatic conversion is not safe. Use Professional mode.'),bridge_used:tr('端口或 VLAN 已被其他网络或业务占用。','Port or VLAN is used by another network/service.'),bridge_scope:tr('转换现有上网线路必须使用当前 WAN VLAN；独立透传应选择另一个未使用的有标签 VLAN。','Internet conversion must use the current WAN VLAN. Independent bridging requires another unused tagged VLAN.'),bridge_firewall:tr('现有防火墙无法保证未入区桥接设备的本机访问安全。请在专业模式核对。','Current firewall cannot safely isolate access to the router from the unzoned bridge. Review Professional mode.'),bridge_board:tr('无法核对板级物理 LAN 端口。','Physical board LAN port inventory unavailable.'),pending:tr('已有待确认事务或未应用配置，请先处理。','Resolve the pending trial or configuration.'),stale:tr('预览后配置已改变或管理连接不可用，请重新预览。','Configuration changed or management connection became unavailable. Preview again.')};
const err=r=>errors[r?.error]||tr('无法安全执行桥接，请检查现有配置或专业模式。','Safe bridging is unavailable. Review configuration in Professional mode.')+(r?.error?' ['+r.error+']':'');
const actionLabel=v=>v==='disable'?tr('停用，保留原配置','Stop, retain configuration'):v==='restore'?tr('恢复原启用状态','Restore original enablement'):tr('保持不变','Unchanged');
function proposed(p){
 if(!p?.change)return tr('没有需要修改的设置。','No settings need changing.');
 const out=[(p.kind==='restore'?tr('恢复局域网端口：','Restore LAN port: '):tr('创建透明桥：','Create transparent bridge: '))+p.target+' ↔ '+p.port];
 for(const [label,key] of [['WAN','wan_action'],['WAN6','wan6_action']])if(['disable','restore'].includes(p[key]))out.push(label+' '+actionLabel(p[key]));
 return out.join(' · ');
}
return baseclass.extend({
 load:()=>state().catch(()=>({ok:false})),
 render(initial,opts={}){
  const root=E('div',{class:'pg-basic-bridge'}),content=E('div'),msg=E('p',{class:'pg-network-notice pg-muted','aria-live':'polite'}),bar=E('div',{class:'pg-toolbar-row'}),clock=E('div',{class:'pg-muted','aria-live':'polite'});
  let st=initial,busy=false,can=false,pending=null,token=null,uncertain=false,until=0,timer=null,kind,port,vid,ready=false;
  const say=t=>dom.content(msg,document.createTextNode(t)),notify=k=>opts.onResult?.({kind:k}),setBusy=b=>{busy=b;opts.onBusy?.(b||!!token);drawBar();};
  function v(){return st?.mode==='bridge'?['restore','','']:[kind.value,port.value,kind.value==='internet'?st.vid:vid.value];}
  function drawBar(){if(!ready){dom.content(bar,[cfg.button(tr('重新读取','Read again'),load,false,busy)]);return;}
   if(kind&&st.mode==='routed'){kind.disabled=port.disabled=vid.disabled=busy||!!token||!can;vid.parentNode.hidden=kind.value!=='isolated';}
   if(uncertain){dom.content(bar,[cfg.button(tr('等待重新读取','Waiting to reread'),()=>{},false,true)]);return;}
   if(token){dom.content(bar,[cfg.button(tr('已验证，保留桥接更改','Verified, keep bridge changes'),()=>finish(true),true,busy),cfg.button(tr('立即撤销','Roll back now'),()=>finish(false),false,busy)]);return;}
   dom.content(bar,[cfg.button(tr('重新读取','Read again'),load,false,busy),cfg.button(st.mode==='bridge'?tr('预览恢复路由','Preview route restoration'):tr('预览桥接','Preview bridge'),doPreview,!pending,busy||!can||(st.mode==='routed'&&!port?.value)),pending?cfg.button(tr('试用 90 秒','Try for 90 seconds'),start,true,busy||!can):null]);
  }
  function changed(){if(busy||token)return;pending=null;notify('draft');say(tr('输入已改变，请重新预览。','Inputs changed. Preview again.'));drawBar();}
  function draw(x){st=x;opts.onState?.(x);ready=!!x?.ok&&!x.pending;pending=null;
   if(!ready){dom.content(content,net.section('info',tr('桥接不可用','Bridge unavailable'),null,[E('p',{},x?.pending?tr('已有试用正在等待确认。','A trial is awaiting confirmation.'):err(x))]));drawBar();return;}
   if(x.mode==='bridge'){
    dom.content(content,[net.summary([['fiber',tr('桥接设备','Bridge device'),x.target],['network',tr('专用 LAN 口','Dedicated LAN port'),x.port],['route',tr('桥接类型','Bridge type'),x.kind==='internet'?tr('公网线路透明桥接','Internet transparent bridge'):tr('独立业务 VLAN','Independent service VLAN'),null,'neutral']]),E('p',{class:'pg-muted'},tr('恢复功能只识别本向导创建的未被手动修改的桥接，并恢复原端口及 WAN 启用状态；桥接期间手动修改的凭据不会被覆盖。','Restoration recognizes only an unchanged bridge created by this guide. It restores port membership and WAN enablement, without overwriting credentials edited in the meantime.'))]);say(tr('确认下级路由器与本机管理连接后，可恢复原路由配置。','Verify downstream router and local management before restoring routing.'));
   }else{
    kind=cfg.select([['internet',tr('当前公网线路改为透明桥接','Convert current internet line to transparent bridge')],['isolated',tr('另一个未使用 VLAN 独立透传','Bridge another unused tagged VLAN')]],'internet');
    port=cfg.select([['',tr('选择专用 LAN 口','Select dedicated LAN port')],...(x.ports||[]).map(p=>[p.name,p.name+(p.carrier?tr(' · 有连接',' · Link up'):tr(' · 未连接',' · Link down'))])],'');
    vid=cfg.input('number','',{min:1,max:4094,step:1,placeholder:'1–4094'});
    const management=E('p',{class:'pg-muted'}),managementText=()=>{const current=(x.ports||[]).find(p=>p.name===port.value);management.textContent=current?tr('已检测到保留的连通管理端口：','Other linked management ports detected: ')+current.management.join(', '):tr('必须保留至少一个仍已连通的其他有线管理 LAN。','At least one other linked wired management LAN must remain.');};
    [kind,port,vid].forEach(n=>n.addEventListener(n===vid?'input':'change',()=>{managementText();changed();}));managementText();
    dom.content(content,[net.summary([['fiber',tr('当前上网设备','Current WAN device'),x.device],['network',tr('当前协议','Current protocol'),String(x.proto||'').toUpperCase()],['route',tr('可选专用端口','Eligible dedicated ports'),(x.ports||[]).length]]),E('div',{class:'pg-basic-form'},[cfg.field(tr('透明桥接用途','Bridge purpose'),kind,tr('公网转换会停止本机拨号；独立透传保留本机现有 WAN。','Internet conversion stops router dial-up; an independent bridge keeps existing WAN.')),cfg.field(tr('专用 LAN 口','Dedicated LAN port'),port),cfg.field('VLAN ID',vid,tr('仅另一未占用的 802.1Q VLAN。','Only another unused 802.1Q VLAN.'))]),management,E('p',{class:'pg-muted'},tr('公网转换使用当前 VLAN：','Internet conversion uses current VLAN: ')+(x.vid||tr('物理链路（无标签选择）','Physical link (no tag selected)'))),E('p',{class:'pg-muted'},tr('专用端口将从 br-lan 移入无本机 IP 的透明桥；下级路由器负责拨号、网关、DNS 和防火墙。本机保留其余管理端口、校准和原凭据。','The dedicated port moves from br-lan to an IP-less transparent bridge. The downstream router manages dialing, gateway, DNS and firewall. Other management ports, calibration and original credentials are retained.'))]);
    say((x.ports||[]).length?tr('请选择桥接用途和专用端口。','Choose a bridge purpose and dedicated port.'):err({error:'bridge_management'}));
   }drawBar();
  }
  async function load(){if(busy||token)return;setBusy(true);try{const [x,a]=await Promise.all([state(),access('ubus','ponwrt.wanvlan','bridge_apply')]);can=!!a&&L.hasViewPermission();draw(x);}catch(e){draw({ok:false});}finally{setBusy(false);}}
  async function doPreview(){if(busy||token||!can)return;const a=v();if(st.mode==='routed'&&(!a[1]||(a[0]==='isolated'&&(!/^[1-9]\d{0,3}$/.test(a[2])||Number(a[2])>4094)))){say(tr('请明确选择端口和有效 VLAN ID。','Choose a port and valid VLAN ID.'));return;}
   setBusy(true);pending=null;try{const d=await uci.changes();if(d?.network?.length||d?.firewall?.length){say(err({error:'pending'}));return;}const x=await preview(...a);if(!x.ok){say(err(x));return;}pending=x.plan?.change?x:null;const p=x.plan;say(proposed(p));
   }catch(e){say(tr('预览未完成。','Preview failed.'));}finally{setBusy(false);}}
  function start(){if(busy||!can||!pending||token)return;const p=pending,ack=E('input',{type:'checkbox'}),ack2=E('input',{type:'checkbox'});
   ui.showModal(tr('试用透明桥接 90 秒','Trial bridge for 90 seconds'),[E('p',{},proposed(p.plan)),E('p',{},tr('操作会重载网络。继续前必须备份配置，管理电脑连接到另一个保留的有线 LAN 口。公网转换后，由独立下级路由器拨号或获取地址；不要把未受保护交换机/终端接入公网桥口。未确认将回滚。','The network reloads. Back up configuration and connect management to another retained wired LAN port. The downstream router handles Internet access after conversion; do not attach an unprotected switch/client directly to the service port. Unconfirmed changes roll back.')),E('label',{class:'pg-basic-check'},[ack,tr(' 我已备份并通过另一个保留的有线 LAN 管理。',' I have a backup and am managing through another retained wired LAN.')]),E('label',{class:'pg-basic-check'},[ack2,p.plan.raw_trunk?tr(' 我确认本机 WAN/WAN6 会停止，并且未选择标签的原始物理链路可能透传全部以太网标签。',' I confirm router WAN/WAN6 will stop and the raw physical link may carry all Ethernet VLAN tags.'):p.plan.kind==='internet'?tr(' 我确认本机 WAN/WAN6 将停止，由下级路由器接管。',' I confirm router WAN/WAN6 will stop and the downstream router takes over.'):tr(' 我确认预览的专用桥接端口及当前 WAN 操作。',' I confirm the dedicated port and current WAN action.')]),E('div',{class:'pg-toolbar-row'},[cfg.button(tr('取消','Cancel'),ui.hideModal),cfg.button(tr('开始试用','Start trial'),async()=>{if(!ack.checked||!ack2.checked||busy||!can||pending!==p)return;ui.hideModal();setBusy(true);try{const x=await apply(...v(),p.expect);if(!x.ok){pending=null;say(err(x));return;}token=x.token;until=Date.now()+Math.min(Number(x.seconds)||90,90)*1000;pending=null;say(tr('请同时确认保留的本地管理连接和下级路由器的真实联网结果。','Verify both retained management and actual downstream internet access.'));tick();timer=window.setInterval(tick,1000);}catch(e){pending=null;uncertain=true;token='uncertain';until=Date.now()+90000;notify('uncertain');say(tr('试用结果不确定，等待 90 秒后重新读取。','Trial result uncertain. Wait 90 seconds and reread.'));tick();timer=window.setInterval(tick,1000);}finally{setBusy(false);}},true)])]);}
  function tick(){const n=Math.max(0,Math.ceil((until-Date.now())/1000));clock.textContent=(tr('剩余 ','Time left: ')+n+' s');if(!n){clearInterval(timer);timer=null;token=null;uncertain=false;opts.onBusy?.(false);notify('expired');void load();}}
  async function finish(keep){if(!token||busy||uncertain)return;setBusy(true);try{const x=await (keep?confirm:rollback)(token);if(!x.ok){say(err(x));return;}clearInterval(timer);timer=null;token=null;clock.textContent='';notify(keep?'kept':'rolled-back');}catch(e){say(tr('未收到确认结果，等待试用结束后重新读取。','No confirmation result. Wait for expiry and reread.'));}finally{setBusy(false);if(!token)void load();}}
  root.append(content,msg,clock,bar);
  if(initial){Promise.resolve(access('ubus','ponwrt.wanvlan','bridge_apply')).then(a=>{can=!!a&&L.hasViewPermission();draw(initial);}).catch(()=>draw({ok:false}));}else void load();
  return root;
 }
});
