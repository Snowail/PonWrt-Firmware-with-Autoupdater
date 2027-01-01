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
'require ponwrt.switch-status as switchStatus';
'require ponwrt.port-mirror as mirror';

const tr=net.tr;
const btn=(text,onClick,primary=false,disabled=false)=>controls.button(text,{onClick,kind:primary?'primary':'secondary',disabled});
const status=rpc.declare({object:'ponwrt.wanvlan',method:'switch_status',params:['include_optical'],expect:{'':{}}}),
 preview=rpc.declare({object:'ponwrt.wanvlan',method:'switch_preview',params:['igmp','stp'],expect:{'':{}}}),
 apply=rpc.declare({object:'ponwrt.wanvlan',method:'switch_apply',params:['igmp','stp','expect'],expect:{'':{}}}),
 confirm=rpc.declare({object:'ponwrt.wanvlan',method:'confirm',params:['token'],expect:{'':{}}}),
 rollback=rpc.declare({object:'ponwrt.wanvlan',method:'rollback',params:['token'],expect:{'':{}}}),
 access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const {unknown,value,names,portCard,port,ponInfo}=switchStatus;
const errors={switch_board:tr('端口信息读取失败，请刷新。','Port information unavailable. Refresh the page.'),switch_runtime:tr('暂时无法读取 br-lan 实际交换状态，请稍后重新读取。','Bridge runtime status is unavailable. Read again shortly.'),switch_custom:tr('当前使用高级桥接或 VLAN 布局，请在专业模式编辑。','Custom bridge, VLAN, wireless or overlapping device topology. Use native Professional interfaces/devices.'),switch_management:tr('没有检测到已连接的 br-lan 有线管理端口。','No active wired br-lan management port detected.'),pending:tr('已有网络事务或未应用配置，请先处理。','Resolve the pending network trial or configuration first.'),stale:tr('预览后配置已变化，请重新读取和预览。','Configuration changed after preview. Reread and preview again.'),switch_value:tr('请选择桥接的组播侦听与生成树设置。','Choose the bridge multicast snooping and spanning tree settings.')};
const error=r=>errors[r?.error]||errors[r?.reason]||tr('请求未能安全完成。请核对权限、网络布局并重新读取。','Request did not complete safely. Check permissions, topology and reread.')+(r?.error?' ['+r.error+']':'');
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:async function(){return Promise.all([status('1').catch(()=>({ok:false})),access('ubus','ponwrt.wanvlan','switch_apply').catch(()=>false),mirror.load()]);},
 render:function(initial){
  const root=E('div',{class:'pg-network-page pg-basic-network pg-switch-page'}),grid=E('div',{class:'pg-switch-grid'}),detail=E('div',{class:'pg-switch-detail-slot'}),summary=E('div'),actionText=E('p',{class:'pg-muted','aria-live':'polite'}),clock=E('p',{class:'pg-switch-state','aria-live':'polite'}),bar=E('div',{class:'pg-toolbar-row'});
  const fields={}, facts={}, pendingTags={}, rmsg=E('p',{class:'pg-network-notice pg-muted'});let can=!!initial[1]&&L.hasViewPermission(),st=initial[0],previous={},at=null,busy=false,loading=false,fetching=null,generation=0,plan=null,token=null,uncertain=false,deadline=0,timer=null,attached=false,selected=null,prior={},sampleDelta=NaN,epoch=null;const base={},drafts={};
  const say=t=>{actionText.textContent=t;};
  function option(k,desc){
   const sw=controls.toggle(false,{label:names[k],onChange:(checked)=>{drafts[k]=base[k]===checked?'keep':checked?'1':'0';plan=null;say(tr('请预览你要修改的选项。','Preview your selected changes.'));buttons();}});
   fields[k]=sw;facts[k]=E('div');pendingTags[k]=net.badge(tr('待应用','Pending apply'),'warn');drafts[k]='keep';
   return E('div',{class:'pg-switch-option'},[controls.row(names[k],sw,{hint:desc}),pendingTags[k],facts[k]]);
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
   if(!r?.ok){dom.content(grid,E('p',{class:'pg-muted','aria-live':'polite'},tr('状态暂不可读，请重新读取。','Status unavailable. Read again.')));dom.content(detail,[]);dom.content(summary,[]);at=null;previous={};prior={};sampleDelta=NaN;epoch=null;for(const k of Object.keys(fields))dom.content(facts[k],net.facts([[tr('当前状态','Runtime'),unknown],[k==='stp'?tr('运行引擎','Running engine'):tr('本地组播查询器','Local multicast querier'),unknown]]));rmsg.textContent=error(r);buttons();return;}
   const ports=Array.isArray(r.ports)?r.ports:[],dt=typeof r.sampled==='number'&&typeof at==='number'?r.sampled-at:NaN;
   prior=epoch===(r.boot_id??null)?previous:{};sampleDelta=dt;updateSelection(ports);
   previous=Object.fromEntries(ports.map(p=>[p.name,p]));at=r.sampled;epoch=r.boot_id??null;
   if(!ports.length)dom.content(grid,E('p',{class:'pg-muted'},r.known?tr('未检测到受支持的物理端口。','No supported physical ports detected.'):errors.switch_board));
   dom.content(summary,net.summary([['network',tr('物理端口','Physical ports'),r.known?ports.length:unknown],['link',tr('已连接','Link up'),r.known?ports.filter(p=>p.carrier==='1'&&p.admin!=='0').length:unknown],['fiber',tr('光纤上联','Optical uplink'),ports.some(p=>p.role==='pon')?ponInfo(ports.find(p=>p.role==='pon')).link:unknown]]));
   const c=r.config||{};
   for(const k of ['igmp','stp']){
    const v=['0','1'].includes(c[k])?c[k]:c.runtime?.[k],next=v==='1'?true:v==='0'?false:null;
    // Keep the user's desired value across telemetry and temporary read errors.
    // A real saved/runtime change invalidates the old preview, not the draft.
    if(next!==null){
     if(base[k]!==undefined&&base[k]!==null&&base[k]!==next&&!token){if(plan)say(errors.stale);plan=null;}
     base[k]=next;
     if(!token&&drafts[k]===(next?'1':'0'))drafts[k]='keep';
    }
    const checked=drafts[k]==='keep'?base[k]===true:drafts[k]==='1';
    if(fields[k].checked!==checked)fields[k].checked=checked;
    const e=c.runtime?.stp_engine;const engine=({disabled:tr('关闭','Disabled'),kernel:tr('内核 STP','Kernel STP'),userspace:tr('用户态 STP / RSTP','Userspace STP / RSTP')})[e]||unknown;
    dom.content(facts[k],net.facts([[tr('当前状态','Runtime'),value(c.runtime?.[k])],...(k==='stp'?[[tr('运行引擎','Running engine'),engine]]:[[tr('本地组播查询器','Local multicast querier'),value(c.runtime?.querier)]])]));
   }
   rmsg.textContent=c.editable?tr('应用桥接选项时网络可能短时中断。','Applying bridge options may briefly interrupt networking.'):error(c);
   buttons();
  }
  async function refresh(manual=true){
   if(busy||manual&&loading)return;
   if(manual){loading=true;buttons();}
   try{
    // A poll that predates an action may be stale. Wait for it to retire
    // before starting (or sharing) a fetch for the current generation.
    if(fetching&&fetching.generation!==generation){await fetching.promise;if(busy)return;}
    if(!fetching){
     const sample={generation,promise:null};fetching=sample;
     sample.promise=(async()=>{
      let r;try{r=await status('1');}catch(e){r={ok:false};}
      if(sample.generation===generation&&!busy)draw(r);
     })().finally(()=>{if(fetching===sample)fetching=null;});
    }
    await fetching.promise;
   }finally{if(manual){loading=false;buttons();}}
  }
  const values=()=>[drafts.igmp,drafts.stp];
  const changed=()=>values().some(v=>v!=='keep');
  const ready=()=>!!st?.ok&&st.config?.editable===true&&can&&L.hasViewPermission()&&!st.pending;
  // Keep toolbar elements stable: polling is telemetry, not a manual action.
  const readButton=btn(tr('重新读取','Read again'),()=>refresh(true));
  const previewButton=btn(tr('预览变更','Preview changes'),doPreview,true);
  const trialButton=btn(tr('试用 90 秒','Try for 90 seconds'),start,true);
  const keepButton=btn(tr('已验证，保留更改','Verified, keep changes'),()=>finish(true),true);
  const rollbackButton=btn(tr('立即撤销','Roll back now'),()=>finish(false));
  bar.append(readButton,previewButton,trialButton,keepButton,rollbackButton);
  function disabled(node,v){v=!!v;if(node.disabled!==v)node.disabled=v;}
  function visible(node,v){const d=v?'':'none';if(node.style.display!==d)node.style.display=d;}
  function buttons(){
   const ok=ready(),trial=!!token;
   for(const k of Object.keys(fields)){disabled(fields[k],busy||trial||!ok||base[k]==null);visible(pendingTags[k],!trial&&drafts[k]!=='keep');}
   visible(readButton,!trial);visible(previewButton,!trial);visible(trialButton,!trial&&!!plan);
   visible(keepButton,trial);visible(rollbackButton,trial);
   disabled(readButton,busy||loading);
   disabled(previewButton,busy||!ok||!changed());
   disabled(trialButton,busy||!ok);
   disabled(keepButton,busy||uncertain);disabled(rollbackButton,busy||uncertain);
   if(previewButton.classList.contains('pg-ui-primary')===!!plan){
    previewButton.classList.toggle('pg-ui-primary',!plan);
    previewButton.classList.toggle('pg-ui-secondary',!!plan);
   }
  }
  function proposed(p){return ['igmp','stp'].filter(k=>p[k].old!==p[k].target).map(k=>names[k]+': '+value(p[k].old)+' → '+value(p[k].target));}
  async function clean(){const c=await uci.changes();return !c?.network||!Object.keys(c.network).length;}
  async function doPreview(){
   if(busy||!ready()||!changed())return;
   generation++;busy=true;plan=null;buttons();
   try{if(!(await clean())){say(errors.pending);return;}
    const v=values(),x=await preview(...v);if(!x.ok){say(error(x));return;}
    if(!x.plan?.change){say(tr('配置已是所选设置。','The selected settings already match the saved configuration.'));return;}
    plan={...x,values:v};say(proposed(x.plan).join('； '));
   }catch(e){say(error({}));}finally{busy=false;buttons();}
  }
  function start(){
   if(busy||!ready()||!plan)return;
   const p=plan,ack=E('input',{type:'checkbox'}),a2=E('input',{type:'checkbox'});
   ui.showModal(tr('试用交换机设置 90 秒','Trial switching settings for 90 seconds'),[E('ul',{},proposed(p.plan).map(x=>E('li',{},x))),
    E('p',{},tr('应用时网络可能短时中断，STP 收敛和组播侦听会影响转发。请通过有线 LAN 管理并在 90 秒内确认，超时自动回滚。','Networking may briefly disconnect. STP convergence and multicast snooping affect forwarding. Use wired LAN management and confirm within 90 seconds, or changes roll back.')),
    E('label',{class:'pg-basic-check'},[ack,tr(' 我已备份配置并正在本地有线 LAN 管理。',' I backed up the configuration and am managing over local wired LAN.')]),
    E('label',{class:'pg-basic-check'},[a2,tr(' 我确认预览的二层变更，将核对管理连接、普通网络及正在使用的 IPTV。',' I confirm these Layer 2 changes and will verify management, network access and any IPTV in use.')]),
    E('div',{class:'pg-toolbar-row'},[btn(tr('取消','Cancel'),ui.hideModal),btn(tr('开始试用','Start trial'),async()=>{
     if(!ack.checked||!a2.checked||busy||!ready()||plan!==p||p.values.join()!==values().join())return;
     ui.hideModal();generation++;busy=true;buttons();let request=false;
     try{if(!(await clean())){plan=null;say(errors.pending);return;}
      request=true;const x=await apply(...p.values,p.expect);plan=null;
      if(!x.ok){say(error(x));if(x.error!=='rpc_apply')return;throw Error('uncertain');}
      if(typeof x.token!=='string'||!x.token||!Number.isFinite(x.seconds))throw Error('uncertain');
      token=x.token;deadline=Date.now()+Math.min(90,x.seconds)*1000;say(tr('检查局域网和 IPTV（如使用）后保留配置，超时自动回滚。','Check LAN and IPTV (if used), then keep the settings. Changes roll back on timeout.'));tick();timer=window.setInterval(tick,1000);
     }catch(e){plan=null;if(request){token='uncertain';uncertain=true;deadline=Date.now()+92000;say(tr('请等待 90 秒试用结束后刷新。','Trial result is uncertain. Wait for rollback deadline and reread.'));tick();timer=window.setInterval(tick,1000);}else say(error({}));}
     finally{busy=false;buttons();}
    },true)])]);
  }
  function tick(){const n=Math.max(0,Math.ceil((deadline-Date.now())/1000));clock.textContent=tr('剩余 ','Time left: ')+n+' s';if(!n){clearInterval(timer);timer=null;token=null;uncertain=false;plan=null;clock.textContent='';resetDraft();say(tr('试用期限已结束，正在重新读取实际配置。','Trial expired. Rereading the actual configuration.'));void refresh();buttons();}}
  async function finish(keep){
   if(!token||busy||uncertain)return;generation++;busy=true;buttons();
   try{const r=await (keep?confirm:rollback)(token);if(!r.ok){say(error(r));return;}clearInterval(timer);timer=null;token=null;clock.textContent='';resetDraft();say(keep?tr('已确认保留设置。','Changes kept.'):tr('已确认回滚设置。','Changes rolled back.'));}
   catch(e){say(tr('请等待试用结束后刷新状态。','Refresh status after the trial ends.'));}
   finally{busy=false;buttons();if(!token)void refresh();}
  }
  const layerControls=E('div',{class:'pg-switch-options'},[option('igmp',tr('默认关闭，组播 IPTV 建议开启，需先配置正确查询和组成员。','Off by default; recommended for multicast IPTV with correctly configured queries and group membership.')),option('stp',tr('推荐开启（新安装默认开启）。生成树自动阻塞冗余网线形成的环路，保护局域网；重新连接网线时可能短暂停顿。','Recommended on (enabled on fresh installs). Spanning tree blocks redundant Ethernet paths to protect your LAN; reconnecting cables may briefly pause traffic.'))]);
  root.append(net.styles(),E('link',{rel:'stylesheet',href:L.resource('ponwrt/switch-ports.css')+'?v='+encodeURIComponent(L.env.resource_version||'2')}),page.header(tr('交换机','Switch'),tr('查看物理端口链路与流量，并管理局域网二层设置。','View physical ports and traffic, and manage basic LAN switching.')),
   summary,net.section('network',tr('物理端口','Physical ports'),tr('按本机板型和已检测到的实体网络设备动态展示。','Dynamically identified from this board and present physical network devices.'),[grid,detail]),
   net.section('settings',tr('二层交换设置','Layer 2 switching'),tr('标准 br-lan 配置 · 安全试用后保留','Standard br-lan · Keep only after a safe trial'),[layerControls,rmsg,can?null:E('p',{class:'pg-muted'},tr('当前为只读会话。','This session is read-only.')),actionText,clock,bar]));
  const mirrorSection=mirror.build(initial[2]);if(mirrorSection)root.append(mirrorSection);
  draw(st);
  const sampler=()=>{if(!root.isConnected){if(attached)poll.remove(sampler);return;}attached=true;if(!document.hidden)return refresh(false);};
  poll.add(sampler,3);
  return root;
 }
});
