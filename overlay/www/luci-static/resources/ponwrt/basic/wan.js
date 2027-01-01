'use strict';
'require baseclass';
'require rpc';
'require ui';
'require dom';
'require uci';
'require ponwrt.page as page';
'require ponwrt.network-page as net';
'require ponwrt.controls as widgets';
const tr=net.tr;
const methods=['line','vid','proto','ipv6','account','username','password','delegate'];
const state=rpc.declare({object:'ponwrt.wanvlan',method:'basic_status',expect:{'':{}}});
const preview=rpc.declare({object:'ponwrt.wanvlan',method:'basic_preview',params:methods,expect:{'':{}}});
const apply=rpc.declare({object:'ponwrt.wanvlan',method:'basic_apply',params:[...methods,'expect'],expect:{'':{}}});
const confirm=rpc.declare({object:'ponwrt.wanvlan',method:'confirm',params:['token'],expect:{'':{}}});
const rollback=rpc.declare({object:'ponwrt.wanvlan',method:'rollback',params:['token'],expect:{'':{}}});
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const getStatus=rpc.declare({object:'ponwrt.setup',method:'status',expect:{'':{}}});
const predict=rpc.declare({object:'ponwrt.diagnostics',method:'vlan_predict',params:['proto'],expect:{'':{}}});
const predictProbe=rpc.declare({object:'ponwrt.diagnostics',method:'vlan_predict_probe',params:['vid'],expect:{'':{}}});
const commonVids=new Set([35,41,81,100,400,401]);
const validVid=v=>Number.isInteger(v)&&v>=1&&v<=4094;
const label=(z,e)=>tr(z,e);
const errorText={line:tr('没有安全识别到标准主光口 pon0。','The standard primary PON line pon0 could not be identified safely.'),wan:tr('当前 WAN 使用自定义上联，请在专业模式编辑。','This WAN uses a custom uplink. Edit it in Professional mode.'),lan:tr('请通过有线 LAN 连接管理页面后重试。','Connect through a wired LAN before retrying.'),no_pon:tr('未检测到 pon0。','pon0 is unavailable.'),wan6:tr('当前 WAN6 使用独立配置，请在专业模式编辑。','This WAN6 uses independent settings. Edit it in Professional mode.'),complex:tr('当前网络使用自定义配置，请在专业模式编辑。','Custom network configuration detected. Edit it in Professional mode to preserve existing settings.'),vlan:tr('VLAN 必须是 1–4094 的整数。','VLAN must be an integer from 1 to 4094.'),credentials:tr('请输入缺失的宽带账号或密码；已保存的字段留空即可保留。','Enter missing PPPoE credentials; leave existing fields blank to retain them.'),ipv6:tr('当前 IPv6 使用高级配置，请在专业模式编辑。','The existing IPv6 configuration is complex; use Professional mode.'),delegate:tr('当前 IPv6 前缀委派使用高级配置，请在专业模式编辑。','The existing prefix delegation is custom; use Professional mode.'),pending:tr('已有待应用配置或事务。请先处理，再继续。','Resolve the pending configuration or transaction before continuing.'),stale:tr('配置或输入在预览后改变、或预览已过期。请重新预览。','The configuration/input changed or the preview expired. Preview again.'),expired:tr('试用已过期。请重新读取当前配置。','The trial expired. Reread current settings.')};
function err(r){return errorText[r?.error]||tr('没有执行变更。请检查权限、设备占用及系统状态。','No change was executed. Check permissions, device ownership and system state.')+(r?.error?' ['+r.error+']':'');}
function select(items){return E('select',{},items.map(x=>E('option',{value:x[0]},x[1])));}
function input(type,attrs){return E('input',{type,autocomplete:type==='password'?'new-password':'off',spellcheck:false,autocapitalize:'none',...attrs});}
function field(title,node,hint){return E('label',{class:'pg-basic-field'},[E('span',{class:'pg-basic-label'},title),node,hint?E('small',{class:'pg-muted'},hint):null]);}
function descProto(p){return p==='pppoe'?tr('光猫拨号（PPPoE）','PPPoE dial-up'):tr('自动获取地址（DHCP）','Automatic address (DHCP)');}
function desc6(p){return ({keep:tr('保留当前 IPv6','Keep current IPv6'),on:tr('启用 WAN IPv6','Enable WAN IPv6'),off:tr('关闭 WAN IPv6','Disable WAN IPv6'),custom:tr('自定义配置','Custom configuration')})[p]||'—';}
function proposed(p){
 if(!p?.change)return tr('没有需要修改的设置。','No settings need changing.');
 const out=[];
 if(p.old!==p.target)out.push(tr('上网接口：','WAN interface: ')+p.old+' → '+p.target);
 if(p.old_proto!==p.proto)out.push(tr('上网方式：','Connection mode: ')+descProto(p.old_proto)+' → '+descProto(p.proto));
 if(p.create)out.push(tr('新增 VLAN 设备：','Add VLAN device: ')+p.target);
 if(p.ipv6_effective&&p.ipv6_effective!=='keep'&&p.ipv6_before!==p.ipv6_effective)out.push(desc6(p.ipv6_before)+' → '+desc6(p.ipv6_effective));
 else if(p.ipv6_config_changed&&p.old===p.target&&p.delegate_before===p.delegate_effective)out.push(tr('更新 WAN IPv6 配置','Update WAN IPv6 configuration'));
 if(p.wan6_add)out.push(tr('新增 WAN6 接口','Add WAN6 interface'));
 const pd=v=>v==='on'?tr('开启','Enabled'):v==='off'?tr('关闭','Disabled'):tr('自定义','Custom');
 if(p.delegate_effective&&p.delegate_effective!=='keep'&&p.delegate_before!==p.delegate_effective)out.push(tr('委派 IPv6 前缀：','Delegate IPv6 prefixes: ')+pd(p.delegate_before)+' → '+pd(p.delegate_effective));
 if(p.username_changed)out.push(tr('更新宽带账号（隐藏）','Update ISP username (hidden)'));
 if(p.password_changed)out.push(tr('更新宽带密码（隐藏）','Update ISP password (hidden)'));
 return out.length?out.join(' · '):tr('更新宽带接入配置','Update broadband configuration');
}
function txt(x){return document.createTextNode(String(x));}
function simplify(r){return [r.line,r.device,r.proto,r.ipv6,r.has_credentials];}
return baseclass.extend({load:()=>state(),render(initial,opts={}){
 const root=E('div',{class:'pg-basic-wan'});let r=initial,busy=false,can=false,pending=null,token=null,timer=null,until=0,configured=false,uncertain=false,predicted='',generation=0,discovering=false,lastVid='';
 const message=E('p',{'class':'pg-muted pg-network-notice','aria-live':'polite'}),summary=E('div',{class:'pg-wan-summary'}),controls=E('div',{class:'pg-toolbar-row'}),formBody=E('div',{class:'pg-wan-form'}),credentialsBox=E('div',{class:'pg-wan-credentials'}),progress=E('div',{class:'pg-toolbar-row','aria-live':'polite'});
 const tagLabel=tr('运营商上网 VLAN','ISP internet VLAN'),ipv6Label=tr('WAN IPv6','WAN IPv6'),pdLabel=tr('委派 IPv6 前缀','Delegate IPv6 prefixes');
 const tag=widgets.toggle(true,{label:tagLabel}),ipv6=widgets.toggle(true,{label:ipv6Label}),pd=widgets.toggle(true,{label:pdLabel});
 const vid=input('number',{min:1,max:4094,step:1,placeholder:'1–4094'}),proto=select([['dhcp',descProto('dhcp')],['pppoe',descProto('pppoe')]]),user=input('password',{maxlength:128,placeholder:tr('留空保留已保存账号','Leave blank to retain username')}),pass=input('password',{maxlength:128,placeholder:tr('留空保留已保存密码','Leave blank to retain password')});
 const readOptical=E('span',{class:'pg-muted'},'—'),opticalCell=opts.registrationPanel?.opticalControl||widgets.field(tr('光路制式','Optical line mode'),readOptical);
 const firstRow=E('div',{class:'pg-wan-fields'},[widgets.field(tr('上网方式','Connection type'),proto),opticalCell]);
 const custom6=E('p',{class:'pg-muted'},tr('当前 IPv6 使用自定义配置，请在专业模式编辑。','Current IPv6 is custom; Basic mode retains it. Configure in Professional mode.'));
 const predictionStatus=E('small',{class:'pg-muted pg-vlan-prediction','role':'status','aria-live':'polite',hidden:true});
 const vlanField=widgets.field('VLAN ID',vid,{hint:tr('留空时开启 VLAN 可自动检测，也可直接填写运营商提供的 ID。','Enable VLAN with an empty field to discover it, or enter the ISP-provided ID.')});
 vlanField.append(predictionStatus);
 const pdRow=widgets.row(pdLabel,pd,{hint:tr('将运营商分配的 IPv6 前缀提供给局域网设备。','Make ISP-provided IPv6 prefixes available to LAN; retain LAN RA settings.')});
 const customPD=E('p',{class:'pg-muted'},tr('当前前缀委派为自定义配置，普通模式保持原样。','Custom prefix delegation is retained.'));
 const ip6Row=widgets.row(ipv6Label,ipv6,{hint:tr('保持局域网 RA 与 DHCPv6 配置不变。','Retains LAN RA and DHCPv6 configuration.')});
 const hasUser=()=>r?.has_username??r?.has_credentials??false,hasPass=()=>r?.has_password??r?.has_credentials??false;
 function original6(){return r?.ipv6_configured===false||r?.ipv6==null||r?.ipv6==='on';}
 function requestPD(){if(r?.delegate==='custom'||pd.checked===(r?.delegate!=='off'))return 'keep';return pd.checked?'on':'off';}
 function request6(){if(r?.ipv6==='custom')return 'keep';if(r?.ipv6_configured!==false&&r?.ipv6!=null&&ipv6.checked===original6())return 'keep';return ipv6.checked?'on':'off';}
 const notice=s=>dom.content(message,txt(s));const setBusy=b=>{busy=b;opts.onBusy?.(b||!!token);renderControls();};
 const notify=kind=>opts.onResult?.({kind});
 function button(s,fn,disabled,primary){return widgets.button(s,{onClick:fn,disabled:!!disabled,kind:primary?'primary':'secondary'});}
 function values(){const ppp=proto.value==='pppoe',u=ppp?user.value:'',p=ppp?pass.value:'';return [r?.line||'',tag.checked?(vid.value||predicted):'',proto.value,request6(),ppp&&(u.length||p.length)?'replace':'keep',u,p,requestPD()];}
 function valid(){const v=values();return v[0]==='pon0'&&(!tag.checked||/^[1-9][0-9]{0,3}$/.test(v[1])&&Number(v[1])<=4094)&&(v[2]!=='pppoe'||(!!v[5].length||hasUser())&&(!!v[6].length||hasPass()));}
 function resetPrediction(){
  generation++;predicted='';discovering=false;vid.placeholder='1–4094';predictionStatus.textContent='';predictionStatus.hidden=true;
 }
 function still(g,p){return g===generation&&root.isConnected&&configured&&can&&!busy&&!token&&tag.checked&&!vid.value&&!vid.validity.badInput&&proto.value===p;}
 function predictionMessage(s){predictionStatus.textContent=s;predictionStatus.hidden=false;}
 function showPrediction(n){
  predicted=String(n);vid.placeholder=predicted+tr(' (预测值)',' (Predicted)');
  predictionMessage(tr('预览时将使用预测值，也可以手动输入其他 ID。','The preview uses the predicted value; enter an ID to override.'));
 }
 function multiple(ids){
  predictionMessage(tr('检测到多个 VLAN：','Multiple VLANs detected: ')+ids.join('、')+tr('，请手动选择。','; choose manually.'));
 }
 async function discover(allowActive){
  if(!root.isConnected||!configured||!can||busy||token||!tag.checked||vid.value||vid.validity.badInput)return;
  resetPrediction();const g=generation,p=proto.value;discovering=true;
  predictionMessage(tr('正在检测运营商 VLAN…','Detecting ISP VLAN…'));renderControls();
  const unavailable=()=>predictionMessage(tr('暂时无法检测，请手动填写 VLAN ID。','Detection unavailable; enter the VLAN ID manually.'));
  const empty=()=>predictionMessage(tr('未检测到明确 VLAN，请手动填写。','No clear VLAN detected; enter it manually.'));
  try{
   const allowed=await access('ubus','ponwrt.diagnostics','vlan_predict');
   if(!still(g,p))return;if(!allowed){unavailable();return;}
   const result=await predict(p);
   if(!still(g,p))return;
   if(!result?.ok){unavailable();return;}
   const ids=Array.isArray(result.candidates)?result.candidates:[];
   if(ids.some(v=>!validVid(v))||new Set(ids).size!==ids.length){unavailable();return;}
   if(result.state==='single'&&ids.length===1&&ids[0]===result.vid&&result.source==='passive'){
    showPrediction(result.vid);return;
   }
   if(result.state==='multiple'&&ids.length>1){multiple(ids);return;}
   if(result.state==='reserved'){
    predictionMessage(tr('检测到的 VLAN 已用于其他业务，请手动确认。','The observed VLAN is used by another service; confirm manually.'));return;
   }
   if(result.state!=='none'||ids.length){unavailable();return;}
   const probes=Array.isArray(result.probe)?result.probe:[];
   // Only explicit toggle ON launches this bounded sequential active phase.
   // Typing, switching protocol/mode, leaving the page or toggling OFF
   // invalidates the generation and prevents any subsequent probe RPC.
   if(!allowActive||p!=='pppoe'||!probes.length){empty();return;}
   if(probes.length>6||new Set(probes).size!==probes.length||probes.some(v=>!commonVids.has(v))){unavailable();return;}
   const permit=await access('ubus','ponwrt.diagnostics','vlan_predict_probe');
   if(!still(g,p))return;if(!permit){unavailable();return;}
   const offers=[];
   for(const n of probes){
    if(!still(g,p))return;
    predictionMessage(tr('正在探测 VLAN ','Discovering VLAN ')+n+'…');
    const reply=await predictProbe(String(n));
    if(!still(g,p))return;
    if(!reply?.ok||reply.vid!==n||!['offer','silent','skipped'].includes(reply.state)){unavailable();return;}
    if(reply.state==='offer')offers.push(n);
   }
   if(offers.length===1)showPrediction(offers[0]);
   else if(offers.length>1)multiple(offers);
   else empty();
  }catch(e){if(still(g,p))unavailable();}
  finally{if(g===generation){discovering=false;renderControls();}}
 }
 function edit(){
  credentialsBox.hidden=proto.value!=='pppoe';vlanField.hidden=!tag.checked;ip6Row.hidden=r?.ipv6==='custom';custom6.hidden=r?.ipv6!=='custom';pdRow.hidden=r?.delegate==='custom';customPD.hidden=r?.delegate!=='custom';
  const disabled=busy||!!token||!can||!configured;[tag,vid,proto,ipv6,pd,user,pass].forEach(x=>x.disabled=disabled);
  vid.disabled=disabled||!tag.checked;ipv6.disabled=disabled||r?.ipv6==='custom';pd.disabled=disabled||r?.delegate==='custom';
  user.placeholder=hasUser()?tr('留空保留已保存账号','Leave blank to retain username'):tr('请输入宽带账号','Enter ISP username');
  pass.placeholder=hasPass()?tr('留空保留已保存密码','Leave blank to retain password'):tr('请输入宽带密码','Enter ISP password');
 }
 function renderControls(){if(!configured){dom.content(controls,[button(tr('重新读取','Read again'),load,busy)]);return;}edit();if(uncertain){dom.content(controls,[button(tr('等待重新读取','Waiting to reread'),()=>{},true)]);return;}if(token){dom.content(controls,[button(tr('联网正常，保留更改','Connection verified: keep'),()=>finish(true),busy,true),button(tr('立即撤销','Roll back now'),()=>finish(false),busy)]);return;}
  dom.content(controls,[button(tr('重新读取','Read again'),load,busy),button(tr('预览更改','Preview changes'),doPreview,busy||!can||discovering&&!vid.value,!pending?.plan?.change),pending&&pending.plan?.change?button(tr('试用 90 秒','Try for 90 seconds'),start,busy||!can,true):null]);}
 function drawInitial(x){resetPrediction();r=x;opts.onState?.(x);pending=null;configured=!!x?.ok&&!x.pending;summary.replaceChildren();
  if(!configured){if(opts.registrationPanel){opts.registrationPanel.restoreOpticalControl();root.insertBefore(opts.registrationPanel,formBody);}notice(x?.pending?tr('已有试用正在等待确认，会在未确认时自动回滚。','A trial is pending and will roll back without confirmation.'):err(x));formBody.hidden=true;renderControls();return;}
  if(opts.registrationPanel){firstRow.append(opts.registrationPanel.opticalControl);formBody.insertBefore(opts.registrationPanel,formBody.children[1]);}
  formBody.hidden=false;readOptical.textContent=x.line_mode?String(x.line_mode).toUpperCase():tr('驱动默认','Driver default');pd.checked=x.delegate!=='off';tag.checked=x.vid==null||x.vid!=='';vid.value=x.vid||'';lastVid=vid.value;proto.value=x.proto;ipv6.checked=original6();user.value=pass.value='';
  summary.append(net.summary([['fiber',tr('当前上网接口','Current WAN device'),x.device,x.line_mode?String(x.line_mode).toUpperCase():tr('驱动默认','Driver default')],['network',tr('上网方式','Connection mode'),String(x.proto).toUpperCase(),tr('已配置的协议','Configured protocol')],['route',tr('IPv6 当前配置','Current IPv6 configuration'),x.ipv6==='on'?tr('启用','Enabled'):x.ipv6==='off'?tr('关闭','Disabled'):tr('自定义','Custom'),tr('非实际联网检测','Not a reachability test'),'neutral']]));
  notice(can?tr('填写运营商提供的宽带接入参数。','Enter the broadband settings supplied by your ISP.'):tr('当前会话只能查看配置。','This session is read-only.'));renderControls();
  // Blank enabled state may be checked passively once. Never actively probe
  // from render, refresh, polling or a programmatic switch assignment.
  if(can&&tag.checked&&!vid.value){const g=generation;window.setTimeout(()=>{if(g===generation)void discover(false);},0);}
 }
 async function load(){if(busy||token)return;setBusy(true);try{const [x,a]=await Promise.all([state(),access('ubus','ponwrt.wanvlan','basic_apply')]);can=!!a&&L.hasViewPermission();drawInitial(x);}catch(e){drawInitial({ok:false});}finally{setBusy(false);}}
 function invalidate(){if(busy||token)return;pending=null;notify('draft');notice(tr('输入已改变，请预览后再试用。','The inputs changed. Preview before starting a trial.'));renderControls();}
 async function doPreview(){if(busy||token||!can)return;if(!valid()){notice(tr('请核对 VLAN ID、宽带账号和密码。','Check the VLAN ID and PPPoE credentials.'));return;}setBusy(true);pending=null;try{
  const changes=await uci.changes();if(changes?.network?.length)throw Error('pending');const x=await preview(...values());if(!x.ok){notice(err(x));return;}pending=x;
  const p=x.plan;notice(proposed(p));if(!p.change)notify('no-change');
 }catch(e){notice(e.message==='pending'?err({error:'pending'}):tr('预览失败，请检查当前会话。','Preview request failed; check the session.'));}finally{setBusy(false);}}
 function start(){if(busy||token||!can||!pending?.plan?.change)return;const p=pending,ack=E('input',{type:'checkbox'});ui.showModal(tr('试用宽带配置 90 秒','Trial WAN configuration for 90 seconds'),[E('p',{},proposed(p.plan)),E('p',{},tr('应用后宽带将短时中断。请通过独立有线 LAN 管理并提前备份；在 90 秒内检查上网并保留配置，否则自动回滚。试用期间请勿重启或断电。','Internet access will briefly disconnect. Back up your settings and use a separate wired LAN. Verify connectivity within 90 seconds and keep the settings; otherwise they roll back. Keep the device powered on during the trial.')),E('label',{},[ack,tr(' 我已做好备份，且处于独立有线 LAN 管理连接。',' I have a backup and a separate wired management LAN.')]),E('div',{class:'pg-toolbar-row'},[button(tr('取消','Cancel'),ui.hideModal,false),button(tr('开始试用','Start trial'),async()=>{if(!ack.checked||busy||pending!==p||!can||!valid())return;ui.hideModal();setBusy(true);try{const x=await apply(...values(),p.expect);if(!x.ok){notice(err(x));pending=null;return;}token=x.token;until=Date.now()+Math.min(Number(x.seconds)||90,90)*1000;pending=null;user.value=pass.value='';notice(tr('试用已开始。请实际验证上网、IPv6 和 DNS，再选择保留。','Trial started. Check internet, IPv6 and DNS before keeping.'));tick();timer=window.setInterval(tick,1000);}catch(e){notice(tr('试用结果待核对，请在 90 秒后刷新。','Trial result pending. Refresh after 90 seconds.'));pending=null;uncertain=true;token='uncertain';until=Date.now()+90000;notify('uncertain');tick();timer=window.setInterval(tick,1000);}finally{setBusy(false);}},false,true)])]);}
 function tick(){const remain=Math.max(0,Math.ceil((until-Date.now())/1000));dom.content(progress,txt(tr('剩余 ','Time left: ')+remain+' s'));if(!remain){if(timer)clearInterval(timer);timer=null;token=null;uncertain=false;opts.onBusy?.(false);notice(tr('试用已超时，正在读取当前配置。','The trial expired. Reading current settings.'));notify('expired');void load();}}
 async function finish(keep){if(!token||busy)return;setBusy(true);try{const x=await (keep?confirm:rollback)(token);if(!x.ok){notice(err(x));return;}if(timer)clearInterval(timer);timer=null;token=null;dom.content(progress,[]);notify(keep?'kept':'rolled-back');notice(keep?tr('已保留宽带配置。','WAN configuration kept.'):tr('已撤销宽带配置。','WAN configuration rolled back.'));}catch(e){notice(tr('请保持设备开机，等待试用结束后刷新。','Keep the device powered on and refresh after the trial expires.'));}finally{setBusy(false);if(!token)void load();}}
 credentialsBox.append(E('div',{class:'pg-wan-fields'},[
  widgets.field(tr('宽带账号','PPPoE username'),user),
  widgets.field(tr('宽带密码','PPPoE password'),pass)
 ]),E('p',{class:'pg-muted'},tr('账号与密码分别填写；留空保留原值。','Enter the username and password separately. Leave a field blank to keep its current value.')));
 formBody.append(
  firstRow,
  ...(opts.registrationPanel?[opts.registrationPanel]:[]),
  E('div',{class:'pg-wan-fields pg-wan-options'},[
   widgets.row(tagLabel,tag,{hint:tr('仅运营商要求使用 VLAN 标签时启用。','Enable when the ISP requires a tagged VLAN.')}),
   E('div',{class:'pg-wan-vlan-slot'},vlanField),
   E('div',{},[ip6Row,custom6]),E('div',{},[pdRow,customPD])
  ]),credentialsBox
 );
 tag.addEventListener('change',()=>{resetPrediction();invalidate();if(tag.checked&&!vid.value)void discover(true);});
 vid.addEventListener('input',e=>{
  const previous=lastVid;lastVid=vid.value;resetPrediction();invalidate();
  // Explicitly clearing a filled field permits a single passive observation.
  // Further active discovery requires the user's toggle action.
  if(previous&&!vid.value&&!vid.validity.badInput&&!e.data&&tag.checked)void discover(false);
 });
 for(const x of [proto])x.addEventListener('change',()=>{resetPrediction();invalidate();if(tag.checked&&!vid.value)void discover(false);});
 for(const x of [ipv6,pd,user,pass])x.addEventListener(x.tagName==='INPUT'?'input':'change',invalidate);
 root.append(summary,formBody,message,progress,controls);formBody.hidden=true;
 if(initial){Promise.resolve(access('ubus','ponwrt.wanvlan','basic_apply')).then(a=>{can=!!a&&L.hasViewPermission();drawInitial(initial);}).catch(()=>drawInitial({ok:false}));}else void load();
 return root;
}});
