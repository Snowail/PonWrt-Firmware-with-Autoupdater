'use strict';
'require view';
'require rpc';
'require ui';
'require dom';
'require ponwrt.page as page';
'require ponwrt.network-page as net';
'require ponwrt.basic.access as wan';
'require ponwrt.calibration-panel as calibrationPanel';
const tr=net.tr;
const status=rpc.declare({object:'ponwrt.setup',method:'status',expect:{'':{}}});
const mark=rpc.declare({object:'ponwrt.setup',method:'mark',params:['state'],expect:{'':{}}});
const stepIcons=['chip','shield','fiber','network','activity'];
const names=[tr('确认设备','Identify device'),tr('校准恢复','Calibration'),tr('确认光路','Optical line'),tr('配置上网','Internet configuration'),tr('检查连接','Connection check')];
function tBool(x){return x==='yes'?tr('是','Yes'):x==='no'?tr('否','No'):tr('未确认','Unconfirmed');}
function known(d){return d?.supported===true&&typeof d.profile==='string'&&/^[a-z0-9_-]{1,48}$/.test(d.profile)&&/^an758[13]$/.test(d.soc||'');}
function text(n,s){dom.content(n,document.createTextNode(String(s)));}
return view.extend({handleSave:null,handleSaveApply:null,handleReset:null,
 load(){return status().catch(()=>({supported:false,targets:[]}));},
 render(initial){let current=0,data=initial||{},busy=false,wanOutcome='',calOutcome='',keepExisting=false,verified=false,loadingGeneration=0,wanKeepControl=null;const writable=!!L.hasViewPermission();
  const body=E('div'),progress=E('div'),foot=E('div',{class:'pg-toolbar-row pg-wizard-actions'}),note=E('p',{class:'pg-muted','aria-live':'polite'});
  const button=(s,click,primary=false)=>E('button',{type:'button',class:primary?'btn cbi-button-action':'btn cbi-button',click},s);
  const back=button(tr('上一步','Back'),()=>{if(!busy&&current>0){current--;draw();}}),next=button(tr('下一步','Next'),()=>{if(!busy&&current<names.length-1&&canAdvance()){current++;if(current===4){setBusy(true);status().then(x=>{data=x||data;}).catch(()=>{}).finally(()=>{draw();setBusy(false);});}else draw();}},true),skip=button(tr('稍后继续（关闭提示）','Later (dismiss prompt)'),()=>finish('skipped')),done=button(tr('完成向导（关闭提示）','Finish guide (dismiss prompt)'),()=>finish('complete'),true);
  const setBusy=v=>{busy=!!v;nav();};
  function canAdvance(){if(calOutcome==='uncertain')return false;return current!==3||!writable||!known(data)||keepExisting||wanOutcome==='kept'||wanOutcome==='no-change';}
  function nav(){if(wanKeepControl)wanKeepControl.disabled=busy;back.disabled=busy||current===0;next.disabled=busy||current===names.length-1||!canAdvance();skip.disabled=busy||!writable;done.disabled=busy||!writable||!verified||calOutcome==='uncertain';next.hidden=current===names.length-1;done.hidden=current!==names.length-1||!writable;skip.hidden=!writable;}
  async function finish(which){if(busy||!writable||(which==='complete'&&(!verified||calOutcome==='uncertain')))return;setBusy(true);try{const r=await mark(which);if(!r.ok)throw Error('state');data.state=which;text(note,tr('已关闭首次提示。此按钮仅修改向导状态，不修改网络或校准数据。','First-use prompt dismissed. This changes only guide state, not network or calibration.'));}catch(e){text(note,tr('无法保存向导状态，请稍后重试。','Could not save guide state. Try later.'));}finally{setBusy(false);}}
  function warn(s){return E('p',{class:'alert-message warning'},s);}
  function factStep(title,desc,rows,extra=[]){return net.section(stepIcons[current],title,desc,[net.facts(rows),...extra]);}
  function deviceStep(){return factStep(names[0],tr('先确认这是正在管理的光猫，保持有线 LAN 连接。','Verify this is your ONU and retain a wired LAN connection.'),[[tr('机型','Device model'),known(data)?data.profile:tr('未严格识别','Not verified')],[tr('处理器','SoC'),known(data)?data.soc:'—'],[tr('管理连接','Management connection'),tr('保留当前 LAN 地址','Current LAN address retained')]],known(data)?[E('p',{},tr('准备本机原始备份、运营商 VLAN 与宽带账号等资料。不会在此步骤修改设置。','Prepare original device backups and your ISP VLAN/account details. This step changes nothing.'))]:[warn(tr('无法严格核对机型或分区布局。请勿尝试恢复校准或自动修改 WAN；仍可浏览后续说明。','Device/layout could not be strictly verified. Do not restore calibration or change WAN automatically; guidance remains available.'))]);}
  function calibrationStep(generation){const inner=E('div',{},tr('正在读取本机校准状态…','Reading device calibration status…'));const node=net.section('shield',names[1],tr('只使用本机原件。已有正常校准应保留，恢复必须单独审核和确认。','Use originals from this unit only. Keep working calibration; review and confirm any restoration separately.'),[inner]);setBusy(true);
   Promise.resolve().then(()=>calibrationPanel.load()).then(info=>{if(generation!==loadingGeneration)return;dom.content(inner,calibrationPanel.render(info,{wizard:true,onBusy:setBusy,onResult:evt=>{
    if(evt?.kind==='decision'&&calOutcome!=='uncertain'){calOutcome=evt.decision;}
    if(evt?.kind==='restored'&&calOutcome!=='uncertain'){calOutcome='restored';text(note,tr('校准回读成功。请按恢复流程重启，再检查光路注册和上网状态。','Calibration readback succeeded. Reboot as directed, then check optical registration and internet access.'));}
    else if(evt?.kind==='write-failed'){calOutcome='uncertain';nav();text(note,tr('恢复结果未确认，请保持离线并按校准面板的恢复指引操作。','Restore result is not confirmed; stay offline and follow the panel recovery guidance.'));}
   }}));}).catch(()=>{if(generation===loadingGeneration)dom.content(inner,warn(tr('校准状态或权限不可用。无核验原件不得恢复；请保持现有分区不变。','Calibration status or permission is unavailable. Do not restore unverified data; keep current partitions unchanged.')));}).finally(()=>{if(generation===loadingGeneration)setBusy(false);});return node;
  }
  function opticalStep(){const p=data.pon||{};const rows=[[tr('检测到的主光口','Detected primary port'),known(data)?'pon0':'—'],[tr('当前光路制式','Current optical mode'),p.mode||'—'],[tr('注册状态','Registration state'),p.registration||'—'],[tr('数据业务就绪','Service readiness'),tBool(p.service)]];return factStep(names[2],tr('保持现有物理光路注册。下一步设置逻辑上网线路和 VLAN；不猜测 PON 制式、SN 或 LOID。','Retain existing optical registration. Configure the logical WAN and VLAN in the next step; do not guess optical mode, SN or LOID.'),rows,[E('p',{},tr('若光路尚未注册，请先确认光纤连接与运营商合法认证资料。修改物理制式/认证需专业模式的原生 PON 配置及单独重启，不会纳入 WAN 90 秒事务。','If unregistered, verify optical connection and legitimate ISP credentials. Physical line mode/authentication changes require native PON configuration and a separate restart in Professional mode; they are not part of the 90-second WAN transaction.'))]);}
  function wanStep(generation){const keep=E('input',{type:'checkbox'});wanKeepControl=keep;keep.checked=keepExisting;keep.addEventListener('change',()=>{keepExisting=keep.checked;nav();});const inner=E('div');const wrapper=net.section('network',names[3],tr('选择本机路由或独立透明桥接，填写实际运营商参数。试用后确认联网，未确认自动回滚。','Choose routed or transparent bridge access, enter actual ISP parameters, and verify connectivity during the rollback trial.'),[inner,E('label',{class:'pg-basic-check'},[keep,tr(' 保留现有上网配置并继续，不修改 WAN。',' Keep current internet configuration and continue without changing WAN.')])]);
   if(calOutcome==='uncertain'){dom.content(inner,warn(tr('恢复结果未确认，当前向导禁止 WAN 写入。','Restore result is unconfirmed; WAN writes are blocked in this guide.')));return wrapper;}
   if(!known(data)){dom.content(inner,warn(tr('未严格识别机型，向导不执行 WAN 变更。','Device not strictly identified; this guide will not modify WAN.')));return wrapper;}
   dom.content(inner,wan.render(null,{wizard:true,onBusy:setBusy,onResult:evt=>{wanOutcome=evt?.kind||'';if(wanOutcome==='draft'||wanOutcome==='uncertain'){keepExisting=false;keep.checked=false;}if(wanOutcome==='kept'||wanOutcome==='no-change'){keepExisting=false;keep.checked=false;}nav();if(wanOutcome==='rolled-back'||wanOutcome==='expired')text(note,tr('试用未保留，请重新配置或选择保留当前设置。','Trial not kept. Reconfigure or explicitly retain current settings.'));}}));return wrapper;
  }
  function verifyStep(){const p=data.pon||{},w=data.wan||{};const content=E('div'),check=E('input',{type:'checkbox'});check.checked=verified;check.addEventListener('change',()=>{verified=check.checked;nav();});
   const rows=()=>{dom.content(content,[w.bridge_kind==='internet'?E('p',{class:'pg-network-notice'},tr('透明桥接模式：本机 WAN/WAN6 停用为预期状态，请在接到专用桥口的下级路由器验证实际公网、DNS、IPv6；本机管理从其他 LAN 访问。','Transparent bridge: router WAN/WAN6 being down is expected. Verify Internet, DNS and IPv6 on the downstream router connected to the dedicated port; retain another LAN for management.')):null,net.facts([[tr('光纤注册','Optical registration'),p.registration||'—'],[tr('WAN 接口','WAN device'),w.device||'—'],[tr('接口已连接','WAN up'),tBool(w.up)],[tr('已获取地址','IP address obtained'),tBool(w.address)],[tr('有默认路由','Default route present'),tBool(w.default_route)],[tr('有 DNS','DNS available'),tBool(w.dns)]]),E('p',{},tr('请在自己的终端验证上网、DNS 和 IPv6，再完成向导。','Verify internet access, DNS and IPv6 from your own client before finishing setup.'))]);};rows();
   const refresh=button(tr('重新检查','Check again'),async()=>{if(busy)return;setBusy(true);try{data=await status();draw();}catch(e){text(note,tr('检查失败，请稍后重试。','Check failed; try again.'));}finally{setBusy(false);}});
   return net.section('activity',names[4],calOutcome==='restored'?tr('校准恢复已完成回读，仍需验证光路与联网。','Calibration readback completed; optical and internet verification are still needed.'):tr('检查实际检测结果。','Review detected connection state.'),[content,refresh,writable?E('label',{class:'pg-basic-check'},[check,tr(' 我已自行验证连接，了解完成只关闭向导提示。',' I have verified the connection myself and understand finishing only dismisses the guide.')]):E('p',{},tr('只读会话可以查看，但不能标记完成。','Read-only sessions can view but cannot mark the guide complete.'))]);
  }
  function draw(){const generation=++loadingGeneration;dom.content(progress,E('ol',{class:'pg-wizard-steps','aria-label':tr('配置步骤','Setup steps')},names.map((name,i)=>E('li',{class:i===current?'active':i<current?'complete':'','aria-current':i===current?'step':null},[E('span',{class:'pg-wizard-step-icon'},[net.icon(stepIcons[i]),E('small',{},String(i+1))]),E('strong',{},name)]))));
   const node=current===0?deviceStep():current===1?calibrationStep(generation):current===2?opticalStep():current===3?wanStep(generation):verifyStep();dom.content(body,node);nav();}
  foot.append(skip,back,next,done);draw();
  return E('div',{class:'pg-basic-network pg-wizard'},[net.styles(),page.header(tr('首次配置向导','First setup wizard'),tr('从本机校准到实际宽带设置。每一步独立确认，任何写入都不会自动开始。','From device calibration to actual broadband setup. Each operation is separately confirmed; no write starts automatically.')),progress,body,note,foot]);
 }
});
