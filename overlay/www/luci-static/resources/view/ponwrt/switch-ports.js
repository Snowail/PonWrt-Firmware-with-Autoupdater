'use strict';
'require view';
'require rpc';
'require poll';
'require ui';
'require dom';
'require uci';
'require ponwrt.page as page';
'require ponwrt.network-page as net';
'require ponwrt.basic.config as cfg';
'require ponwrt.controls as controls';

const tr=net.tr;
const btn=(text,onClick,primary=false,disabled=false)=>controls.button(text,{onClick,kind:primary?'primary':'secondary',disabled});
const status=rpc.declare({object:'ponwrt.wanvlan',method:'switch_status',params:['include_optical'],expect:{'':{}}}),
 preview=rpc.declare({object:'ponwrt.wanvlan',method:'switch_preview',params:['igmp','stp'],expect:{'':{}}}),
 apply=rpc.declare({object:'ponwrt.wanvlan',method:'switch_apply',params:['igmp','stp','expect'],expect:{'':{}}}),
 confirm=rpc.declare({object:'ponwrt.wanvlan',method:'confirm',params:['token'],expect:{'':{}}}),
 rollback=rpc.declare({object:'ponwrt.wanvlan',method:'rollback',params:['token'],expect:{'':{}}}),
 access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const unknown=tr('未知','Unknown'), on=tr('开启','Enabled'), off=tr('关闭','Disabled');
const value=s=>s==='1'?on:s==='0'?off:s==='default'?tr('未显式配置','Not explicitly set'):unknown;
const names={igmp:tr('IGMP Snooping · 组播侦听','IGMP snooping'),stp:tr('STP · 生成树协议','Spanning Tree Protocol (STP)')};
function decimal(s){try{if(typeof s!=='string'||!/^[0-9]{1,20}$/.test(s))return null;const n=BigInt(s);return n<=18446744073709551615n?n:null;}catch(e){return null;}}
function bytes(s){const x=decimal(s);if(x===null)return unknown;let n=x,unit='B';for(const u of ['KiB','MiB','GiB','TiB','PiB','EiB']){if(n<1024n)break;n/=1024n;unit=u;}return unit==='B'?String(x)+' B':(Number(x)/Math.pow(1024,['B','KiB','MiB','GiB','TiB','PiB','EiB'].indexOf(unit))).toFixed(2)+' '+unit;}
function rate(cur,prev,seconds){const a=decimal(cur),b=decimal(prev);if(a===null||b===null||a<b||!Number.isFinite(seconds)||seconds<0.5||seconds>15)return unknown;
 const n=Number(a-b)*8/seconds;
 return n>=1e9?(n/1e9).toFixed(2)+' Gb/s':n>=1e6?(n/1e6).toFixed(2)+' Mb/s':n>=1e3?(n/1e3).toFixed(1)+' kb/s':n.toFixed(0)+' b/s';}
const pair=(a,b)=>[a,b].map(v=>decimal(v)===null?unknown:BigInt(v).toLocaleString()).join(' / ');
function speed(p){if(p.carrier!=='1'||typeof p.speed!=='number'||p.speed<=0)return unknown;return p.speed>=1000?(p.speed/1000)+' Gb/s':p.speed+' Mb/s';}
// ITU-T G.984.2 common deployed GPON profile, G.987.2 XG-PON
// and G.9807.1 XGS-PON: standard nominal optical rates, not Ethernet
// negotiation or a subscriber's internet throughput.
const ponModes={gpon:['GPON','2.5 / 1.25 Gb/s'],xgpon:['XG-PON','10 / 2.5 Gb/s'],xgspon:['XGS-PON','10 / 10 Gb/s'],'epon-1g':['EPON 1G','1 / 1 Gb/s'],'epon-10g-1g':['10G-EPON','10 / 1 Gb/s'],'epon-10g-10g':['10G-EPON','10 / 10 Gb/s']};
function ponInfo(p){
 const d=p.optical||{},active=Object.prototype.hasOwnProperty.call(ponModes,d.active_mode)?ponModes[d.active_mode]:null,configured=Object.prototype.hasOwnProperty.call(ponModes,d.configured_mode)?ponModes[d.configured_mode]:null;
 const registered=!!(active&&d.state==='registered'&&p.admin!=='0'&&p.carrier!=='0');
 return {registered,mode:active?active[0]:configured?tr('配置：','Configured: ')+configured[0]:unknown,nominal:registered?active[1]:'—',
  link:p.admin==='0'?tr('已停用','Disabled'):registered?tr('已注册','Registered'):d.state==='no-signal'?tr('无光信号','No optical signal'):d.state==='registering'?tr('注册中','Registering'):d.state==='inactive'?tr('未注册','Not registered'):p.carrier==='1'?tr('有链路','Link present'):p.carrier==='0'?tr('未连接','Link down'):unknown};
}
const errors={switch_board:tr('无法确认板级物理端口清单。','Physical board port inventory unavailable.'),switch_custom:tr('当前包含复杂桥接、VLAN、无线或自定义端口布局，请在专业模式的原生接口/设备中配置。','Custom bridge, VLAN, wireless or overlapping device topology. Use native Professional interfaces/devices.'),switch_management:tr('没有检测到已连接的 br-lan 有线管理端口。','No active wired br-lan management port detected.'),pending:tr('已有网络事务或未应用配置，请先处理。','Resolve the pending network trial or configuration first.'),stale:tr('预览后配置已变化，请重新读取和预览。','Configuration changed after preview. Reread and preview again.'),switch_value:tr('只允许当前桥接的两个明确二层选项。','Only the two explicit bridge options are allowed.')};
const error=r=>errors[r?.error]||errors[r?.reason]||tr('请求未能安全完成。请核对权限、网络布局并重新读取。','Request did not complete safely. Check permissions, topology and reread.')+(r?.error?' ['+r.error+']':'');
function jack(role){
 if(role==='pon')return net.icon('fiber');
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),p=document.createElementNS(svg.namespaceURI,'path');
 svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('class','pg-icon');svg.setAttribute('aria-hidden','true');
 svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.5');svg.setAttribute('stroke-linejoin','round');svg.setAttribute('stroke-linecap','round');
 p.setAttribute('d','M3 5h18v14H3zM6 8h12v4h-2v3H8v-3H6zm3 0v2m3-2v2m3-2v2');
 svg.append(p);return svg;
}
function linkText(p){if(p.role==='pon')return ponInfo(p).link;return p.admin==='0'?tr('已停用','Disabled'):p.carrier==='1'?tr('已连接','Link up'):p.carrier==='0'?tr('未连接','Link down'):unknown;}
function portCard(p,selected,choose){const optical=p.role==='pon'?ponInfo(p):null;return E('button',{type:'button',class:'pg-switch-port','data-port':p.name,'aria-pressed':selected?'true':'false',click:()=>choose(p.name)},[E('span',{class:'pg-switch-card-top'},[E('span',{class:'pg-switch-jack'},jack(p.role)),E('strong',{},p.role==='pon'?'PON':p.name.toUpperCase()),E('i',{class:'pg-state-dot','data-tone':optical?optical.registered?'good':'neutral':p.carrier==='1'&&p.admin!=='0'?'good':'neutral'})]),E('span',{class:'pg-switch-card-bottom'},[E('small',{},linkText(p)),E('strong',{},optical?optical.mode:p.carrier==='1'?speed(p):'—')])]);}
function port(p,old,dt){
 const optical=p.role==='pon'?ponInfo(p):null,connected=linkText(p);
 const label=p.role==='pon'?'PON':p.name.toUpperCase();
 const role=p.role==='pon'?tr('光纤上联 · '+p.name,'Optical uplink · '+p.name):p.role==='wan'?tr('以太网 WAN','Ethernet WAN'):p.bridge?tr('局域网 · br-lan','LAN · br-lan'):tr('物理 LAN 口','Physical LAN port');
 const a=p.stats||{},b=old?.ifindex===p.ifindex&&p.carrier==='1'&&old.carrier==='1'?old.stats||{}:{};
 const row=(title,val,rt)=>E('div',{},[E('small',{},title),E('strong',{},bytes(val)),E('strong',{},rt)]);
 const duplex=p.duplex==='full'?tr('全双工','Full duplex'):p.duplex==='half'?tr('半双工','Half duplex'):unknown;
 return E('article',{class:'pg-switch-detail','data-detail-port':p.name},[
  E('div',{class:'pg-switch-head'},[E('div',{class:'pg-switch-jack'},jack(p.role)),E('div',{},[E('strong',{},label),E('small',{},role)]),net.badge(connected,optical?optical.registered?'ok':'neutral':p.admin!=='0'&&p.carrier==='1'?'ok':'neutral')]),
  E('div',{class:'pg-switch-main'},optical?[
   E('div',{},[E('span',{},tr('光接入制式','Optical access mode')),E('strong',{},optical.mode)]),
   E('div',{},[E('span',{},tr('标称下行 / 上行速率','Nominal downstream / upstream rate')),E('strong',{},optical.nominal)])
  ]:[E('div',{},[E('span',{},tr('链路速率','Link speed')),E('strong',{},speed(p))]),E('div',{},[E('span',{},tr('双工','Duplex')),E('strong',{},duplex)])]),
  E('div',{class:'pg-switch-traces'},[
   E('div',{},[E('small',{},tr('流向','Direction')),E('small',{},tr('累计流量','Total')),E('small',{},tr('实时速率','Rate'))]),
   row('RX',a.rx_bytes,rate(a.rx_bytes,b.rx_bytes,dt)),row('TX',a.tx_bytes,rate(a.tx_bytes,b.tx_bytes,dt))]),
  net.facts([[tr('MTU','MTU'),p.mtu??unknown],[tr('收 / 发包','RX / TX packets'),pair(a.rx_packets,a.tx_packets)],[tr('收 / 发错误','RX / TX errors'),pair(a.rx_errors,a.tx_errors)],[tr('收 / 发丢弃','RX / TX dropped'),pair(a.rx_dropped,a.tx_dropped)]])
 ]);
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:async function(){return Promise.all([status('1').catch(()=>({ok:false})),access('ubus','ponwrt.wanvlan','switch_apply').catch(()=>false)]);},
 render:function(initial){
  const root=E('div',{class:'pg-network-page pg-basic-network pg-switch-page'}),grid=E('div',{class:'pg-switch-grid'}),detail=E('div',{class:'pg-switch-detail-slot'}),summary=E('div'),actionText=E('p',{class:'pg-muted','aria-live':'polite'}),clock=E('p',{class:'pg-switch-state','aria-live':'polite'}),bar=E('div',{class:'pg-toolbar-row'});
  const fields={}, facts={}, rmsg=E('p',{class:'pg-network-notice pg-muted'});let can=!!initial[1]&&L.hasViewPermission(),st=initial[0],previous={},at=null,busy=false,loading=false,plan=null,token=null,uncertain=false,deadline=0,timer=null,attached=false,selected=null,prior={},sampleDelta=NaN;const base={},drafts={};
  const say=t=>{actionText.textContent=t;};
  function option(k,desc){
   const sw=controls.toggle(false,{label:names[k],onChange:(checked)=>{drafts[k]=base[k]===checked?'keep':checked?'1':'0';plan=null;say(tr('请预览你要修改的选项。','Preview your selected changes.'));buttons();}});
   fields[k]=sw;facts[k]=E('div');drafts[k]='keep';
   return E('div',{class:'pg-switch-option'},[controls.row(names[k],sw,{hint:desc}),facts[k]]);
  }
  function updateSelection(ports){
   if(!ports.some(p=>p.name===selected))selected=ports[0]?.name||null;
   const focus=document.activeElement?.getAttribute('data-port');
   dom.content(grid,ports.map(p=>portCard(p,p.name===selected,choose)));
   if(focus)Array.from(grid.querySelectorAll('[data-port]')).find(n=>n.dataset.port===focus)?.focus({preventScroll:true});
   const p=ports.find(p=>p.name===selected);
   dom.content(detail,p?[port(p,prior[p.name],sampleDelta)]:[]);
  }
  function choose(name){selected=name;updateSelection(st?.ports||[]);}
  function resetDraft(){for(const k of Object.keys(fields))drafts[k]='keep';}
  function draw(r){
   st=r;
   if(!r?.ok){dom.content(grid,E('p',{class:'pg-muted','aria-live':'polite'},tr('状态暂不可读，请重新读取。','Status unavailable. Read again.')));dom.content(detail,[]);dom.content(summary,[]);at=null;previous={};prior={};sampleDelta=NaN;for(const k of Object.keys(fields))dom.content(facts[k],net.facts([[tr('当前状态','Runtime'),unknown],[tr('保存配置','Saved option'),unknown]]));rmsg.textContent=error(r);buttons();return;}
   const ports=Array.isArray(r.ports)?r.ports:[],dt=typeof r.sampled==='number'&&typeof at==='number'?r.sampled-at:NaN;
   prior=previous;sampleDelta=dt;updateSelection(ports);
   previous=Object.fromEntries(ports.map(p=>[p.name,p]));at=r.sampled;
   if(!ports.length)dom.content(grid,E('p',{class:'pg-muted'},r.known?tr('未检测到受支持的物理端口。','No supported physical ports detected.'):errors.switch_board));
   dom.content(summary,net.summary([['network',tr('物理端口','Physical ports'),r.known?ports.length:unknown],['link',tr('已连接','Link up'),r.known?ports.filter(p=>p.carrier==='1'&&p.admin!=='0').length:unknown],['fiber',tr('光纤上联','Optical uplink'),ports.some(p=>p.role==='pon')?ponInfo(ports.find(p=>p.role==='pon')).link:unknown]]));
   const c=r.config||{};
   for(const k of ['igmp','stp']){
    const v=['0','1'].includes(c[k])?c[k]:c.runtime?.[k],next=v==='1'?true:v==='0'?false:null;
    if(base[k]!==undefined&&base[k]!==next&&!token){drafts[k]='keep';plan=null;}
    base[k]=next;if(drafts[k]==='keep')fields[k].checked=next===true;
    dom.content(facts[k],net.facts([[tr('当前状态','Runtime'),value(c.runtime?.[k])],[tr('保存配置','Saved option'),value(c[k])]]));
   }
   rmsg.textContent=c.editable?tr('仅修改 br-lan 这两个选项，保留 IPTV、其他桥接和现有接口成员。实际应用可能短时间中断网络。','Only these two br-lan options change; existing IPTV, separate bridges and interface membership are retained. Applying may briefly interrupt networking.'):error(c);
   buttons();
  }
  async function refresh(){
   if(busy||loading)return;loading=true;buttons();
   try{draw(await status('1'));}catch(e){draw({ok:false});}finally{loading=false;buttons();}
  }
  const values=()=>[drafts.igmp,drafts.stp];
  const changed=()=>values().some(v=>v!=='keep');
  const ready=()=>!!st?.ok&&st.config?.editable===true&&can&&L.hasViewPermission()&&!st.pending;
  function buttons(){
   for(const k of Object.keys(fields))fields[k].disabled=busy||!!token||!ready()||base[k]==null;
   if(token){dom.content(bar,[btn(tr('已验证，保留更改','Verified, keep changes'),()=>finish(true),true,busy||uncertain),btn(tr('立即撤销','Roll back now'),()=>finish(false),false,busy||uncertain)]);return;}
   dom.content(bar,[btn(tr('重新读取','Read again'),refresh,false,busy||loading),btn(tr('预览变更','Preview changes'),doPreview,!plan,busy||!ready()||!changed()),plan?btn(tr('试用 90 秒','Try for 90 seconds'),start,true,busy||!ready()):null]);
  }
  function proposed(p){return ['igmp','stp'].filter(k=>p[k].old!==p[k].target).map(k=>names[k]+': '+value(p[k].old)+' → '+value(p[k].target));}
  async function clean(){const c=await uci.changes();return !c?.network||!Object.keys(c.network).length;}
  async function doPreview(){
   if(busy||!ready()||!changed())return;
   busy=true;plan=null;buttons();
   try{if(!(await clean())){say(errors.pending);return;}
    const v=values(),x=await preview(...v);if(!x.ok){say(error(x));return;}
    if(!x.plan?.change){say(tr('所选设置与已保存配置相同，无需应用。','The selected settings already match the saved configuration.'));return;}
    plan={...x,values:v};say(proposed(x.plan).join('； '));
   }catch(e){say(error({}));}finally{busy=false;buttons();}
  }
  function start(){
   if(busy||!ready()||!plan)return;
   const p=plan,ack=E('input',{type:'checkbox'}),a2=E('input',{type:'checkbox'});
   ui.showModal(tr('试用交换机设置 90 秒','Trial switching settings for 90 seconds'),[E('ul',{},proposed(p.plan).map(x=>E('li',{},x))),
    E('p',{},tr('网络可能暂时中断，STP 可能等待转发状态；组播侦听依赖正确的组播查询，可能影响 IPTV。请勿在试用期间同时修改接口、重启或断电。90 秒未确认自动回滚。','Network may briefly disconnect; STP may delay forwarding. Snooping requires correct multicast querying and may affect IPTV. Do not edit interfaces, reboot or cut power during the trial. Unconfirmed changes roll back after 90 seconds.')),
    E('label',{class:'pg-basic-check'},[ack,tr(' 我已备份配置并正在本地有线 LAN 管理。',' I backed up the configuration and am managing over local wired LAN.')]),
    E('label',{class:'pg-basic-check'},[a2,tr(' 我确认预览的二层变更，将核对管理连接、普通网络及正在使用的 IPTV。',' I confirm these Layer 2 changes and will verify management, network access and any IPTV in use.')]),
    E('div',{class:'pg-toolbar-row'},[btn(tr('取消','Cancel'),ui.hideModal),btn(tr('开始试用','Start trial'),async()=>{
     if(!ack.checked||!a2.checked||busy||!ready()||plan!==p||p.values.join()!==values().join())return;
     ui.hideModal();busy=true;buttons();let request=false;
     try{if(!(await clean())){plan=null;say(errors.pending);return;}
      request=true;const x=await apply(...p.values,p.expect);plan=null;
      if(!x.ok){say(error(x));if(x.error!=='rpc_apply')return;throw Error('uncertain');}
      if(typeof x.token!=='string'||!x.token||!Number.isFinite(x.seconds))throw Error('uncertain');
      token=x.token;deadline=Date.now()+Math.min(90,x.seconds)*1000;say(tr('请确认局域网及 IPTV（如使用）正常，再保留；断开页面或不确认将自动回滚。','Verify LAN and IPTV if used before keeping. Leaving or not confirming triggers rollback.'));tick();timer=window.setInterval(tick,1000);
     }catch(e){plan=null;if(request){token='uncertain';uncertain=true;deadline=Date.now()+92000;say(tr('试用结果不确定，等待 90 秒回滚期限再重新读取。','Trial result is uncertain. Wait for rollback deadline and reread.'));tick();timer=window.setInterval(tick,1000);}else say(error({}));}
     finally{busy=false;buttons();}
    },true)])]);
  }
  function tick(){const n=Math.max(0,Math.ceil((deadline-Date.now())/1000));clock.textContent=tr('剩余 ','Time left: ')+n+' s';if(!n){clearInterval(timer);timer=null;token=null;uncertain=false;plan=null;clock.textContent='';resetDraft();say(tr('试用期限已结束，正在重新读取实际配置。','Trial expired. Rereading the actual configuration.'));void refresh();buttons();}}
  async function finish(keep){
   if(!token||busy||uncertain)return;busy=true;buttons();
   try{const r=await (keep?confirm:rollback)(token);if(!r.ok){say(error(r));return;}clearInterval(timer);timer=null;token=null;clock.textContent='';resetDraft();say(keep?tr('已确认保留设置。','Changes kept.'):tr('已确认回滚设置。','Changes rolled back.'));}
   catch(e){say(tr('确认结果未知，请等待试用期限结束后核对实际配置。','Confirmation outcome unknown. Verify actual settings after the trial expires.'));}
   finally{busy=false;buttons();if(!token)void refresh();}
  }
  const layerControls=E('div',{class:'pg-switch-options'},[option('igmp',tr('抑制无关 IPv4 组播洪泛；IPTV 要有正确查询和组成员，不能盲目启用。','Reduce unnecessary IPv4 multicast flooding; IPTV needs correct queries and group membership.')),option('stp',tr('防止以太网二层环路；拓扑收敛需要时间。','Prevent Layer 2 Ethernet loops; convergence takes time.'))]);
  root.append(net.styles(),E('link',{rel:'stylesheet',href:L.resource('ponwrt/switch-ports.css')+'?v='+encodeURIComponent(L.env.resource_version||'2')}),page.header(tr('交换机','Switch'),tr('查看物理端口链路与流量，并管理局域网二层设置。','View physical ports and traffic, and manage basic LAN switching.')),
   summary,net.section('network',tr('物理端口','Physical ports'),tr('按本机板型和已检测到的实体网络设备动态展示。','Dynamically identified from this board and present physical network devices.'),[grid,detail]),
   net.section('settings',tr('二层交换设置','Layer 2 switching'),tr('标准 br-lan 配置 · 安全试用后保留','Standard br-lan · Keep only after a safe trial'),[layerControls,rmsg,can?null:E('p',{class:'pg-muted'},tr('当前为只读会话。','This session is read-only.')),actionText,clock,bar]));
  draw(st);
  const sampler=()=>{if(!root.isConnected){if(attached)poll.remove(sampler);return;}attached=true;if(!document.hidden)return refresh();};
  poll.add(sampler,3);
  return root;
 }
});
