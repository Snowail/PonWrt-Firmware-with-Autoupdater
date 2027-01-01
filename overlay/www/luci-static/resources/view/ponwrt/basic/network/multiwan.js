// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require ui';
'require ponwrt.page as page';
'require ponwrt.network-page as net';
'require ponwrt.controls as controls';

const tr=net.tr, status=rpc.declare({object:'ponwrt.multiwan',method:'status',expect:{'':{}}}),
 save=rpc.declare({object:'ponwrt.multiwan',method:'save',params:['enabled','mode','links','rules','carrier_preference','managed_offload'],expect:{'':{}}}),
 usbStatus=rpc.declare({object:'ponwrt.local',method:'usb_status',reject:true}),
 usbDraft=rpc.declare({object:'ponwrt.local',method:'draft',params:['device','proto','apn'],reject:true}),
 usbApply=rpc.declare({object:'ponwrt.local',method:'usb_apply',params:['mode'],reject:true}),
 wiredStatus=rpc.declare({object:'ponwrt.local',method:'wired_status',expect:{'':{}}}),
 wiredApply=rpc.declare({object:'ponwrt.local',method:'wired_apply',params:['action','port','proto','username','password','vlan'],expect:{'':{}}}),
 access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}}),
 firewallDefaults=rpc.declare({object:'uci',method:'get',params:['config','type'],expect:{values:{}},reject:true});
const modes=[['weighted',tr('加权分流','Weighted balancing')],['failover',tr('故障切换','Failover')],['latency',tr('规则选路 · 延迟优选','Policy routing · Lowest latency')],['carrier',tr('规则选路 · 运营商优选','Policy routing · Carrier preference')]];
const carriers=[['other',tr('其他 / 未知','Other / unknown')],['mobile',tr('移动','China Mobile')],['unicom',tr('联通','China Unicom')],['telecom',tr('电信','China Telecom')]];
const modeName=v=>modes.find(x=>x[0]===v)?.[1]||'—';
const copy=x=>JSON.parse(JSON.stringify(x));
function select(opts,value){const n=E('select',{class:'cbi-input-select'},opts.map(([v,t])=>E('option',{value:v},t)));n.value=value;return n;}
function input(value,type='text',opts={}){return E('input',{class:'cbi-input-text',type,value,...opts});}
function action(label,fn,kind='secondary',disabled=false){return controls.button(label,{kind,onClick:fn,disabled});}
const int=(v,min,max)=>/^\d+$/.test(String(v))&&Number(v)>=min&&Number(v)<=max;
const labelIf=x=>x?.interface==='wan'?tr('光纤宽带（PON）','Fiber broadband (PON)'):x?.interface==='ponwrt_cellular'?tr('USB 上网','USB uplink'):x?.interface||'—';
const states={disabled:tr('未启用','Disabled'),pending:tr('正在检测','Checking'),active:tr('运行中','Active'),blocked:tr('需要检查','Check required')};
const reasons={
 'managed-unqualified':tr('当前线路组合暂不支持自动硬件卸载管理。','This uplink combination does not support automatic hardware offload management.'),
 'managed-active-edit':tr('请先停用多线路，再修改线路。','Disable Multi-WAN before changing uplinks.'),
 'journal-conflict':tr('检测到卸载设置冲突，请检查原设置。','Offload ownership conflict; review the previous settings.'),
 'ppe-drain':tr('旧硬件转发连接尚未退出，请刷新状态或重启设备。','Previous hardware flows are still active. Refresh status or restart the device.'),
 'flow-offload':tr('当前线路组合使用软件转发。如已开启流量卸载，请先在防火墙关闭。','This uplink combination uses software forwarding. Turn off flow offloading in Firewall if enabled.'),
 'firewall-sync':tr('WAN2 防火墙配置未能应用，请检查防火墙设置后重试。','WAN2 firewall settings could not be applied. Check the firewall settings and try again.'),
 proxy:tr('代理服务已启用，请先停止。','Stop the proxy service first.'),
 'other-policy':tr('已有其他选路策略，请先关闭。','Disable other routing policies first.'),
 configuration:tr('请检查线路配置。','Check uplink configuration.'),
 'not-wan-zone':tr('选中的接口未加入 WAN 防火墙区域。','The selected interface is not in the WAN firewall zone.'),
 'old-usb-mode':tr('请先在 USB 上网页恢复原主线路。','Restore the original uplink in USB settings first.'),
 'resource-collision':tr('已有选路资源冲突，请检查专业网络配置。','Check Professional network configuration for conflicting routing resources.'),
 'nft-install':tr('流量选路规则未能应用。','Routing rules could not be installed.'),
 'wan2-conflict':tr('另一个 WAN2 仍处于启用状态，请先停止冲突线路。','Another WAN2 is still enabled; stop the conflicting uplink first.'),
 'dual-wan-members':tr('启用双路策略需要光纤宽带与一路 WAN2，请选择来源。','Enable dual WAN with fiber and one WAN2.'),
 'route-install':tr('线路路由未能应用。','Uplink routes could not be installed.')
};
function fail(e){const v=String(e?.message||e?.error||e||tr('请稍后重试。','Please try again.'));return reasons[v]||v;}
function read(){return status().catch(e=>({ok:false,error:fail(e)}));}
async function readOffload(){try{const values=await firewallDefaults('firewall','defaults');const defaults=Object.values(values||{});return defaults.length?defaults.some(d=>d?.flow_offloading==='1'||d?.flow_offloading_hw==='1'):null;}catch(e){return null;}}
function readWired(){return wiredStatus().catch(e=>({ok:false,error:fail(e),available:[],existing:[]}));}
function readUSB(){return usbStatus().catch(()=>null);}
return view.extend({handleSave:null,handleSaveApply:null,handleReset:null,
 load(){return Promise.all([read(),access('ubus','ponwrt.multiwan','save').catch(()=>false),readWired(),access('ubus','ponwrt.local','wired_apply').catch(()=>false),readOffload(),access('ubus','ponwrt.local','draft').catch(()=>false),access('ubus','ponwrt.local','usb_apply').catch(()=>false),readUSB()]);},
 render([initial,permission,initialWired,wiredPermission,initialOffload,usbDraftPermission,usbApplyPermission,initialUSB]){
 const writable=L.hasViewPermission()&&permission===true, wiredWritable=L.hasViewPermission()&&wiredPermission===true, root=E('div',{class:'pg-basic-network pg-multiwan'},[
 net.styles(),E('style',{},'.pg-multiwan .mw-lines{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:12px}.pg-multiwan .mw-line{border:1px solid var(--pg-border,#58627355);border-radius:10px;padding:14px;min-width:0}.pg-multiwan .mw-line h4{margin:0 0 10px;display:flex;gap:8px;align-items:center;justify-content:space-between}.pg-multiwan .mw-line .pg-field{margin-top:10px}.pg-multiwan .mw-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.pg-multiwan .mw-line select,.pg-multiwan .mw-line input{width:100%;min-width:0}.pg-multiwan .mw-message{margin:10px 0;white-space:normal;overflow-wrap:anywhere}.pg-multiwan .pg-network-section-title{display:flex;align-items:center;gap:8px}'),
 page.header(tr('多线路上网','Multi-WAN'),tr('光纤宽带与一路 WAN2 组合，分配新连接或在故障时切换。','Combine optical broadband with one WAN2 to distribute connections or switch on failure.'),net.routeLinks([['admin/ponwrt/basic/system/usb/mobile',tr('USB 接入','USB uplink')]]))
 ]);
 const content=E('div'), message=E('p',{class:'mw-message','aria-live':'polite',role:'status'});root.append(message,content);
 let live=initial, wired=initialWired, offload=initialOffload, usb=initialUSB, draft, busy=false, dirty=false;
 const msg=(s,kind='neutral')=>{message.textContent=s;message.dataset.tone=kind;};
 const wiredLines=()=>Array.isArray(wired?.existing)?wired.existing:[];
 const wiredPorts=()=>Array.isArray(wired?.available)?wired.available:[];
 const wan2port=p=>[...wiredPorts(),...wiredLines()].some(x=>x.port===p&&x.wan2_candidate===true);
 const management=()=>String(wired?.management_port||'').toUpperCase();
 const portRate=p=>{const v=Number(p.nominal_mbps);return Number.isFinite(v)&&v>0?(v>=1000?v/1000+' Gb/s':v+' Mb/s'):'';};
 const readyPorts=()=>wiredLines().length?[]:wiredPorts().filter(p=>wan2port(p.port)&&p.eligible===true&&p.up===false);
 const canJoin=a=>a.interface==='wan'||a.interface==='ponwrt_cellular'||wiredLines().some(w=>w.interface===a.interface&&wan2port(w.port));
 const usbWritable=L.hasViewPermission()&&usbDraftPermission===true;
 const secondChoices=()=>Array.isArray(live.available)?live.available.filter(a=>a.interface!=='wan'&&canJoin(a)):[];
 const mainLine=()=>Array.isArray(live.available)&&live.available.find(a=>a.interface==='wan')||{interface:'wan',device:'',up:null};
 const mainSettings=()=>net.routeLinks([['admin/ponwrt/basic/network/wan',tr('宽带接入设置','Broadband settings')]]);
 const lineFacts=pon=>net.facts([[tr('接口','Interface'),pon.interface],[tr('设备','Device'),pon.device||'—'],[tr('链路','Link'),pon.up===true?tr('已连接','Connected'):pon.up===false?tr('未连接','Disconnected'):'—']]);
 const mainCard=()=>E('div',{class:'mw-line'},[E('h4',{},labelIf(mainLine())),lineFacts(mainLine()),mainSettings()]);
 const nameIf=a=>{const w=wiredLines().find(x=>x.interface===a?.interface);return w?(w.port.toUpperCase()+' · '+(wan2port(w.port)?'WAN2':tr('有线上网','Ethernet WAN'))):labelIf(a);};
 async function readAll(){const [l,w,o,u]=await Promise.all([read(),readWired(),readOffload(),readUSB()]);live=l;wired=w;offload=o;usb=u;}
 function reset(){draft={enabled:live.enabled===true,mode:live.carrier_preference===true?'carrier':modes.some(x=>x[0]===live.mode&&x[0]!=='carrier')?live.mode:'failover',links:copy(Array.isArray(live.links)?live.links:[]).map(x=>({interface:x.interface,weight:Number(x.weight)||1,priority:Number(x.priority)||1,carrier:carriers.some(c=>c[0]===x.carrier)?x.carrier:'other'}))};dirty=false;}
 function refresh(){
  if(busy)return;if(dirty&&!window.confirm(tr('刷新将放弃未保存的修改，继续？','Refresh discards unsaved changes. Continue?')))return;
  busy=true;draw();readAll().then(()=>{reset();msg(live.ok===true?tr('线路状态已更新。','Line status refreshed.'):fail(live.error),live.ok?'good':'warn');}).finally(()=>{busy=false;draw();});
 }
 const canManage=()=>live.managed_capable===true&&Array.isArray(live.managed_sources)&&draft.links.length===2&&draft.links.some(x=>live.managed_sources.includes(x.interface))&&draft.links.some(x=>x.interface==='wan');
 function validate(){
  if(draft.enabled&&draft.links.some(x=>!canJoin(x)))return tr('当前策略仅支持光纤宽带与一路 WAN2，请重新选择 WAN2 来源。','This policy supports fiber and one WAN2. Select the WAN2 source again.');
  if(draft.enabled&&draft.links.filter(x=>x.interface!=='wan').length>1)return tr('只可启用一个 WAN2，请重新选择 WAN2 来源。','Only one WAN2 can be active; select the WAN2 source again.');
  if(draft.enabled&&(draft.links.length!==2||!draft.links.some(x=>x.interface==='wan')))return tr('启用双路策略需要光纤宽带与一路 WAN2，请选择来源。','Enable dual WAN with fiber and one WAN2.');
  if(draft.enabled&&offload===true&&!canManage())return reasons['flow-offload'];
  if(draft.links.some(x=>!int(x.weight,1,100)||!int(x.priority,1,100)))return tr('权重和优先级应为 1–100 的整数。','Weight and priority must be integers from 1 to 100.');
  const names=draft.links.map(x=>x.interface);
  if(new Set(names).size!==names.length)return tr('线路不可重复。','Uplinks cannot be duplicated.');
  if(draft.enabled&&draft.mode==='carrier'&&live.carrier_available!==true)return tr('运营商归属数据暂不可用，请选择其他策略。','Carrier data is unavailable; select another policy.');
  return '';
 }
 async function apply(){
  if(!writable||busy||live.ok!==true)return;const invalid=validate();if(invalid){msg(invalid,'warn');return;}
  const managed=offload===true&&draft.enabled&&canManage();
  const prompt=managed?tr('启用多线路并保留支持的硬件卸载？原转发连接退出后自动启用，必要时重启设备。','Enable Multi-WAN with supported hardware offload? It starts after previous flows drain; a restart may be needed.'):tr('保存并应用多线路策略？当前连接可能需要重新建立。','Save and apply multi-WAN policy? Current connections may need to reconnect.');
  if(!window.confirm(prompt))return;
  busy=true;draw();
  try{
   const v=await save(draft.enabled,draft.mode==='carrier'?'failover':draft.mode,draft.links.map(x=>({...x,weight:Number(x.weight),priority:Number(x.priority)})),[],draft.mode==='carrier',managed);
   if(v?.ok!==true){msg(fail(v?.error||v?.message||tr('策略未应用。','Policy was not applied.')),'warn');return;}
   await readAll();if(live.ok===true){reset();msg(live.managed&&live.managed.phase!=='active'?tr('正在等待原卸载连接退出。','Waiting for previous offloaded connections to drain.'):tr('多线路策略已应用。','Multi-WAN policy applied.'),'good');}
   else msg(tr('策略已保存，暂时无法刷新线路状态。','Policy saved; status is temporarily unavailable.'),'warn');
  }catch(e){msg(fail(e),'warn');}finally{busy=false;draw();}
 }
 function wiredButton(label,fn,kind,disabled){const n=action(label,fn,kind,disabled);n.dataset.wiredAction='1';return n;}
 function wiredChangeAllowed(){
  if(!wiredWritable||busy||live.ok!==true||live.enabled===true||live.managed)return false;
  return wired?.ok!==false&&Array.isArray(wired?.available)&&Array.isArray(wired?.existing);
 }
 function setSecond(value,old=draft.links){
  const previous=old.find(l=>l.interface!=='wan');
  const prior=n=>old.find(l=>l.interface===n)||{interface:n,weight:n==='wan'?1:previous?.weight??1,priority:n==='wan'?1:previous?.priority??2,carrier:'other'};
  draft.links=[prior('wan'),...(value?[prior(value)]:[])];dirty=true;
 }
 function approveSecond(value){return !draft.links.some(l=>l.interface!=='wan'&&l.interface!==value)||window.confirm(tr('更换 WAN2 来源并移除原策略中的其他线路？','Change WAN2 source and remove other uplinks from policy?'));}
 function addLine(wanted=null){
  if(!wiredChangeAllowed()||!draft.enabled)return;
  const ports=readyPorts();
  if(!ports.length||wired.remaining_capacity===0){msg(tr('请先拔下拟转换端口的网线，并保留至少一个管理 LAN 口。','Disconnect the target port and keep at least one management LAN port.'),'warn');return;}
  const initialPort=ports.some(p=>p.port===wanted)?wanted:ports[0].port;
  const port=select(ports.map(p=>[p.port,(p.name||p.port.toUpperCase())+(portRate(p)?' · '+portRate(p):'')]),initialPort),
   proto=select([['dhcp',tr('自动获取地址（DHCP）','Automatic address (DHCP)')],['pppoe',tr('光猫拨号（PPPoE）','PPPoE dial-up')]],'dhcp'),
   user=input('','text',{autocomplete:'off',maxlength:128,spellcheck:false,autocapitalize:'none'}),password=input('','password',{autocomplete:'new-password',maxlength:128}),vlan=input('','number',{min:1,max:4094,step:1,placeholder:'1–4094'}),
   tag=controls.toggle(false,{label:tr('运营商上网 VLAN','ISP internet VLAN')});
  const ppp=E('div',{class:'pg-wan-credentials'},E('div',{class:'pg-wan-fields'},[controls.field(tr('宽带账号','Broadband username'),user),controls.field(tr('宽带密码','Broadband password'),password)]));
  const vlanField=controls.field('VLAN ID',vlan),sync=()=>{ppp.hidden=proto.value!=='pppoe';vlanField.hidden=!tag.checked;vlan.disabled=!tag.checked;};
  proto.addEventListener('change',sync);tag.addEventListener('change',sync);sync();
  const notice=E('p',{class:'mw-message','aria-live':'polite',role:'status'}), cancel=action(tr('取消','Cancel'),()=>{password.value='';ui.hideModal();});
  [proto,user,password,vlan,tag].forEach(n=>{n.addEventListener('input',()=>{notice.textContent='';});n.addEventListener('change',()=>{notice.textContent='';});});
  const applyButton=action(tr('确认转换','Convert port'),async()=>{
   if(!wiredChangeAllowed()||!draft.enabled)return;
   notice.textContent='';
   if(tag.checked&&(!/^[1-9][0-9]{0,3}$/.test(vlan.value)||!int(vlan.value,1,4094))){notice.textContent=tr('VLAN ID 应在 1–4094 之间。','VLAN ID must be 1–4094.');return;}
   if(proto.value==='pppoe'&&(!user.value.trim()||!password.value)){notice.textContent=tr('请输入宽带账号及密码。','Enter broadband username and password.');return;}
   if(!approveSecond('wan_'+port.value))return;
   if(!window.confirm(tr('确认目标 LAN 口的网线已拔下？转换后请将上游宽带网线接到该口。','Confirm the selected LAN port is disconnected. Connect the upstream broadband cable after conversion.')))return;
   busy=true;applyButton.disabled=cancel.disabled=true;[port,proto,user,password,vlan,tag].forEach(n=>n.disabled=true);
   try{
    const res=await wiredApply('add',port.value,proto.value,proto.value==='pppoe'?user.value:'',proto.value==='pppoe'?password.value:'',tag.checked?vlan.value:'');
    if(res?.ok!==true){notice.textContent=fail(res?.message||res?.error);return;}
    password.value='';ui.hideModal();const prior=copy(draft);await readAll();draft=prior;if(secondChoices().some(a=>a.interface==='wan_'+port.value))setSecond('wan_'+port.value,prior.links);msg(res.message||tr('线路已添加，请连接上游网线。','Uplink added; connect the upstream cable.'),'good');
   }catch(e){notice.textContent=fail(e);}finally{busy=false;applyButton.disabled=cancel.disabled=false;[port,proto,user,password,vlan,tag].forEach(n=>n.disabled=false);sync();draw();}
  },'primary');
  ui.showModal(tr('添加线路','Add uplink'),[E('div',{class:'pg-basic-wan'},[
    E('p',{class:'pg-muted'},tr('选择已拔线的 LAN 端口，配置为 WAN2。','Choose a disconnected LAN port for WAN2.')),
    E('div',{class:'pg-wan-form'},[
      E('div',{class:'pg-wan-fields'},[controls.field(tr('采用哪种上网方式？','Connection type?'),proto),controls.field(tr('使用哪条上网线路？','Which internet line?'),port)]),
      E('div',{class:'pg-wan-fields pg-wan-options'},[controls.row(tr('运营商上网 VLAN','ISP internet VLAN'),tag,{hint:tr('运营商要求 VLAN 标签时启用。','Enable when your ISP requires a VLAN tag.')}),E('div',{class:'pg-wan-vlan-slot'},vlanField)]),
      ppp
    ]),notice,E('div',{class:'pg-toolbar-row mw-actions'},[cancel,applyButton])
  ])]);
 }
 async function configureUSB(){
  if(!writable||busy||live.enabled===true||live.managed||!draft.enabled)return;
  let data=null;
  try{data=await usbStatus();}catch(e){msg(tr('USB 状态暂不可用，请重新读取。','USB status is unavailable; refresh and retry.'),'warn');return;}
  const ready=Array.isArray(data?.modems)?data.modems.filter(m=>m.available&&typeof m.device==='string'&&['dhcp','qmi','mbim'].includes(m.proto)):[];
  const usable=ready.length&&!data?.draft&&usbWritable,prepare=!!data?.draft&&!data.usb_prepared&&data.uplink!=='legacy'&&ready.some(m=>m.device===data.usb_device)&&usbApplyPermission===true;
  const device=select(ready.map((m,i)=>[String(i),m.device+' · '+(m.driver||m.proto)]),'0'),apn=input('','text',{maxlength:100,placeholder:'APN'});
  const apnField=controls.field(tr('运营商 APN','Carrier APN'),apn);
  const sync=()=>apnField.hidden=ready[Number(device.value)]?.proto==='dhcp';device.addEventListener('change',sync);sync();
  const error=E('p',{class:'mw-message','aria-live':'polite'}),cancel=action(tr('取消','Cancel'),()=>ui.hideModal());
  const confirm=action(tr('保存 USB 线路','Save USB uplink'),async()=>{
   if(busy||live.enabled===true||live.managed||!draft.enabled||!writable||(!usable&&!prepare)||!approveSecond('ponwrt_cellular'))return;
   const m=ready[Number(device.value)],value=m?.proto==='dhcp'?'':apn.value.trim();
   if(usable&&(!m||(m.proto!=='dhcp'&&!/^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/.test(value)))){error.textContent=tr('请填写有效 APN。','Enter a valid APN.');return;}
   busy=true;confirm.disabled=cancel.disabled=true;
   try{
    const r=usable?await usbDraft(m.device,m.proto,value):await usbApply('standby');
    if(r?.ok!==true){error.textContent=fail(r?.message||r?.error);return;}
    const prior=copy(draft);await readAll();draft=prior;
    if(secondChoices().some(a=>a.interface==='ponwrt_cellular'))setSecond('ponwrt_cellular',prior.links);
    ui.hideModal();msg(tr('USB 线路已保存，保存并应用多线路策略即可启用。','USB uplink saved; apply the Multi-WAN policy to enable it.'),'good');
   }catch(e){error.textContent=fail(e);}finally{busy=false;confirm.disabled=cancel.disabled=false;draw();}
  },'primary',!usable&&!prepare);
  ui.showModal(tr('配置 USB 上网','Configure USB uplink'),[
   E('p',{},data?.uplink==='legacy'?tr('请在 USB 接入页恢复旧 PON 宽带设置。','Restore the previous PON configuration on the USB page.'):data?.draft?tr('已保存的 USB 线路可准备为 WAN2。','The saved USB uplink can be prepared as WAN2.'):ready.length?tr('选择已识别的 USB 网络设备。保存后可作为 WAN2。','Choose a detected USB network device. Save it as WAN2.'):tr('请连接 USB 网卡或手机并开启网络共享，iPhone 首次连接需确认信任。','Connect a USB adapter or phone and enable tethering; trust the device on iPhone.')),
   usable?controls.field(tr('USB 网络设备','USB network device'),device):null,usable?apnField:null,error,
   net.routeLinks([['admin/ponwrt/basic/system/usb/mobile',tr('USB 接入设置','USB uplink settings')]]),
   E('div',{class:'mw-actions'},[cancel,action(tr('重新检测','Detect again'),()=>{ui.hideModal();configureUSB();}),confirm])
  ].filter(Boolean));
 }
 const usbRemovable=()=>writable&&usbApplyPermission===true&&!busy&&live.ok===true&&live.enabled!==true&&!live.managed&&usb?.usb_removable===true;
 async function removeUSB(){
  if(!usbRemovable()||!window.confirm(tr('删除已保存的 USB 线路？下次使用时需重新添加。','Delete the saved USB uplink? Add it again when needed.')))return;
  busy=true;draw();
  try{
   const r=await usbApply('remove');
   if(r?.ok!==true){msg(fail(r?.message||r?.error),'warn');return;}
   const prior=copy(draft),wasDirty=dirty;await readAll();
   if(wasDirty){draft=prior;draft.links=draft.links.filter(x=>x.interface!=='ponwrt_cellular');dirty=true;}else reset();
   msg(tr('USB 线路已删除。','USB uplink deleted.'),'good');
  }catch(e){msg(fail(e),'warn');}finally{busy=false;draw();}
 }
 const removeUSBButton=()=>action(tr('删除 USB 线路','Delete USB uplink'),removeUSB,'danger',!usbRemovable());
 async function removeLine(w){
  if(!wiredChangeAllowed()||w.removable!==true||w.up===true)return;
  if(!window.confirm(tr('恢复 '+w.port.toUpperCase()+' 为 LAN？请先拔下该口的上游网线。','Restore '+w.port.toUpperCase()+' to LAN? Disconnect the upstream cable first.')))return;
  busy=true;draw();try{
   const res=await wiredApply('remove',w.port,'','','','');
   if(res?.ok!==true){msg(fail(res?.message||res?.error),'warn');return;}
   const prior=copy(draft),wasDirty=dirty;await readAll();if(wasDirty){draft=prior;draft.links=draft.links.filter(x=>x.interface!==w.interface);dirty=true;}else reset();msg(res.message||tr('端口已恢复为 LAN。','Port restored to LAN.'),'good');
  }catch(e){msg(fail(e),'warn');}finally{busy=false;draw();}
 }
 function draw(){
  content.replaceChildren();const allowed=writable&&!busy&&live.ok===true,change=()=>{dirty=true;};
  if(live.ok!==true){content.append(net.section('network',tr('线路状态暂不可用','Line status unavailable'),fail(live.error),[],action(tr('重新读取','Retry'),refresh,'secondary',busy)));return;}
  const on=controls.toggle(draft.enabled,{label:tr('启用多线路','Enable multi-WAN'),disabled:!allowed,onChange:v=>{draft.enabled=v;change(false);draw();}});
  const choices=modes.filter(x=>x[0]!=='carrier'||live.carrier_available===true||draft.mode==='carrier');
  const m=select(choices,draft.mode);m.disabled=!allowed;m.addEventListener('change',()=>{draft.mode=m.value;change();draw();});
  const carrierOption=Array.from(m.options).find(x=>x.value==='carrier');if(carrierOption&&live.carrier_available!==true)carrierOption.disabled=true;
  content.append(net.summary([['network',tr('当前策略','Current policy'),live.enabled?modeName(live.carrier_preference===true?'carrier':live.mode):tr('未启用','Disabled'),null,live.state==='active'?'ok':live.state==='blocked'?'warn':null],
    ['link',tr('线路数量','Uplinks'),String(live.enabled?(live.links||[]).length:1),live.enabled?tr('已纳入策略','Managed uplinks'):tr('仅光纤主线路','Fiber only')],
    ['activity',tr('运行状态','Status'),states[live.state]||tr('待检测','Unknown'),null,live.state==='blocked'||live.error?'warn':live.state==='active'?'ok':null]]));
  if(live.ppe&&!live.managed){
   const candidate=live.ppe.state==='testing';
   content.append(net.section('info',tr('PPE 兼容性实验','PPE compatibility test'),candidate?tr('PON IPv4 专用流表已启用，等待实测绑定；WAN2 仍使用软件转发。','Dedicated PON IPv4 flowtable installed; actual binding requires verification. WAN2 remains software forwarded.'):tr('当前未启用专用硬件流表。','Dedicated hardware flowtable is not active.'),[
    E('p',{class:'pg-muted'},tr('这是手动实验模式，不代表已验证的硬件兼容性。','Manual test mode; hardware compatibility is not yet verified.'))
   ]));
  }
  if(live.error)content.append(E('p',{class:'mw-message',role:'status','data-tone':'warn'},fail(live.error)));
  if(!writable)content.append(E('p',{class:'pg-muted'},tr('当前会话仅有读取权限。','This session has read-only access.')));
  if(live.managed){
   const phase=live.managed.phase;
   const note=phase==='active'?(live.ppe?.state==='testing'?(live.ppe.wan2==='candidate'?tr('PON 与有线 WAN2 专用流表运行中；IPv6 使用软件转发。','Dedicated PON and Ethernet WAN2 flowtables active; IPv6 uses software forwarding.'):tr('PON 专用流表运行中；WAN2 与 IPv6 使用软件转发。','Dedicated PON flowtable active; WAN2 and IPv6 use software forwarding.')):tr('当前 PON、WAN2 和 IPv6 使用软件转发。','PON, WAN2 and IPv6 are currently software forwarded.')):phase==='conflict'?tr('检测到配置冲突，保留当前配置。','Configuration conflict; current settings retained.'):(phase==='restore-pending'||phase==='restoring-native')?tr('正在清理旧流表并恢复原卸载设置。','Retiring offloaded flows and restoring previous settings.'):tr('正在等待原硬件流表清空，双线路尚未启用；可等待或手动重启。','Waiting for previous hardware flows to drain. Dual WAN remains disabled; wait or restart manually.');
   content.append(net.section('info',tr('硬件卸载','Hardware offload'),note,[
    action(tr('刷新状态','Refresh status'),refresh,'secondary',busy),
    action(tr('停用多线路','Disable Multi-WAN'),async()=>{if(busy||!writable||!window.confirm(tr('停用多线路并恢复原卸载设置？','Disable Multi-WAN and restore previous offload?')))return;busy=true;draw();try{const v=await save(false,'failover',[],[],false,false);if(!v?.ok)msg(fail(v?.error),'warn');await readAll();reset();}finally{busy=false;draw();}},'secondary',busy||!writable||phase==='conflict')
   ]));
   const secondaryName=live.managed.source||(live.links||[]).find(x=>x.interface!=='wan')?.interface;
   const secondary=(live.available||[]).find(a=>a.interface===secondaryName)||{interface:secondaryName,device:'',up:null};
   content.append(net.section('link',tr('上网线路','Uplinks'),null,[E('div',{class:'mw-lines'},[mainCard(),secondaryName?E('div',{class:'mw-line'},[E('h4',{},nameIf(secondary)),lineFacts(secondary)]):null].filter(Boolean))]));return;
  }

  if(!draft.enabled){
   content.append(net.section('network',tr('线路策略','Uplink policy'),tr('关闭后仅使用 PON 主线路，已保存的 WAN2 和选路设置保留。','When disabled, only the PON primary uplink is used; saved secondary uplink and policy settings are retained.'),[
    controls.row(tr('启用多线路','Enable multi-WAN'),on),
    dirty?E('p',{class:'pg-muted'},tr('保存并应用后将停用 WAN2。','Save and apply to stop WAN2.')):null
   ].filter(Boolean)));
   const pon=mainLine();
   content.append(net.section('link',tr('光纤宽带（PON）','Fiber broadband (PON)'),null,lineFacts(pon),mainSettings()));
   if(usb?.draft===true)content.append(net.section('link',tr('USB 上网 · 已保存线路','USB uplink · Saved uplink'),null,net.facts([[tr('设备','Device'),usb.usb_device||'—']]),removeUSBButton()));
   for(const w of wiredLines())content.append(net.section('link',w.port.toUpperCase()+' · '+tr('已保存线路','Saved uplink'),w.reason||null,net.facts([[tr('接入协议','Protocol'),w.proto==='pppoe'?'PPPoE':'DHCP'],[tr('VLAN','VLAN'),w.vlan||'—']]),w.managed===true?wiredButton(tr('恢复为 LAN','Restore to LAN'),()=>removeLine(w),'danger',!wiredChangeAllowed()||w.removable!==true||w.up===true):null));
   content.append(E('div',{class:'mw-actions'},[action(tr('刷新线路状态','Refresh uplinks'),refresh,'secondary',busy),action(tr('保存并应用','Save & apply'),apply,'primary',!allowed||!dirty)]));return;
  }
  const second=draft.links.filter(x=>x.interface!=='wan');
  const availableChoices=secondChoices(),unconfigured=wiredPorts().filter(p=>wan2port(p.port)&&!availableChoices.some(x=>x.interface==='wan_'+p.port));
  const options=[['',tr('请选择 WAN2 来源','Select WAN2 source')],...availableChoices.map(x=>[x.interface,nameIf(x)]),
   ...unconfigured.map(p=>['setup:'+p.port,(p.name||p.port.toUpperCase())+' · '+(readyPorts().some(x=>x.port===p.port)?tr('配置线路','Configure uplink'):tr('暂不可转换','Unavailable'))]),
   ...(!availableChoices.some(a=>a.interface==='ponwrt_cellular')?[['setup:usb',tr('USB 上网 · 配置线路','USB uplink · Configure uplink')]]:[])];
  const selected=second.length===1&&options.some(x=>x[0]===second[0].interface)?second[0].interface:'';
  const source=select(options,selected);source.disabled=!allowed;
  for(const opt of source.options){if(opt.value.startsWith('setup:lan'))opt.disabled=!wiredChangeAllowed()||!readyPorts().some(p=>opt.value==='setup:'+p.port)||wired.remaining_capacity===0;if(opt.value==='setup:usb')opt.disabled=!writable||live.enabled===true||!!live.managed;}
  source.addEventListener('change',()=>{
   const value=source.value;
   if(value.startsWith('setup:')){source.value=selected;if(value==='setup:usb')configureUSB();else addLine(value.slice(6));return;}
   if(!approveSecond(value)){source.value=selected;return;}
   setSecond(value);change();draw();
  });
  const desc={
   weighted:tr('按权重比例分配新的网络连接；线路故障后将新连接交给健康线路。','Distribute new connections by weight; healthy uplinks receive new connections after a failure.'),
   failover:tr('优先使用优先级最高的健康线路，故障时切换到备用线路。','Use the highest-priority healthy uplink; switch to another when it fails.'),
   latency:tr('根据线路实际探测延迟，优先选择延迟最低的健康线路。','Prefer the healthy uplink with the lowest measured latency.'),
   carrier:tr('按目标 IP 的运营商归属优先选择同运营商的健康线路，无法识别时按线路优先级选路。','Prefer a healthy uplink with the same carrier as the destination IP; unknown destinations follow uplink priority.')
  };
  content.append(net.section('network',tr('线路策略','Uplink policy'),desc[draft.mode],
    [controls.row(tr('启用多线路','Enable multi-WAN'),on),controls.field(tr('WAN2 来源','WAN2 source'),source,{hint:tr('有线 WAN2 或 USB 只能选择一个。','Choose one wired WAN2 or USB uplink.')}),controls.field(tr('选路模式','Routing mode'),m),
     second.length&&!selected?E('p',{class:'pg-muted'},tr('旧线路配置或当前不可用的来源仍保留，请重新选择 WAN2。','Previous or unavailable uplinks are retained; select WAN2 again.')):null,
     live.carrier_available!==true?E('p',{class:'pg-muted'},tr('运营商归属数据暂不可用，请选择其他策略。','Carrier data is unavailable; select another policy.')):null,
     selected&&offload===true&&!canManage()?E('div',{class:'pg-muted'},[E('p',{},reasons['flow-offload']),net.routeLinks([['admin/ponwrt/basic/network/firewall',tr('防火墙设置','Firewall settings')]])]):null,
     selected&&offload===true&&canManage()?E('p',{class:'pg-muted'},tr('自动管理支持的硬件卸载；首次启用时可能需要重启。','Supported hardware offload is managed automatically; the first activation may require a restart.')):null,
     E('p',{class:'pg-muted'},tr('IPv4 按策略分配；IPv6 保持光纤线路。','IPv4 uses policy routing; IPv6 remains on fiber.'))].filter(Boolean)));
  const available=Array.isArray(live.available)?live.available:[], existing=Array.isArray(live.links)?live.links:[];
  const union=[...available,...wiredLines().filter(w=>!available.some(a=>a.interface===w.interface)),...draft.links.filter(x=>!available.some(a=>a.interface===x.interface)&&!wiredLines().some(w=>w.interface===x.interface))];
  if(usb?.draft===true&&!union.some(a=>a.interface==='ponwrt_cellular'))union.push({interface:'ponwrt_cellular',device:usb.usb_device||'',up:false});
  if(!union.some(a=>a.interface==='wan'))union.unshift(mainLine());
  union.sort((a,b)=>Number(b.interface==='wan')-Number(a.interface==='wan'));
  const cards=union.map(a=>{
   const wline=wiredLines().find(w=>w.interface===a.interface),x=draft.links.find(l=>l.interface===a.interface),actual=existing.find(l=>l.interface===a.interface);
   const state=actual?.health||'unknown', health=state==='up'?tr('健康','Healthy'):state==='down'?tr('故障','Offline'):tr('待检测','Unknown');
   const fields=[E('div',{class:'pg-control-row'},[E('span',{class:'pg-field-label'},a.interface==='wan'?tr('固定主线路','Fixed primary uplink'):tr('WAN2 策略','WAN2 policy')),net.badge(a.interface==='wan'?tr('PON','PON'):x?tr('已纳入','Included'):tr('未纳入','Not included'),a.interface==='wan'||x?'ok':null)])];
   if(a.interface==='wan')fields.push(mainSettings());
   if(a.interface==='ponwrt_cellular'&&usb?.draft===true)fields.push(E('div',{class:'mw-actions'},[removeUSBButton()]));
   if(x){const w=input(x.weight,'number',{min:1,max:100}),p=input(x.priority,'number',{min:1,max:100});w.disabled=p.disabled=!allowed;w.addEventListener('input',()=>{x.weight=w.value;change();});p.addEventListener('input',()=>{x.priority=p.value;change();});const c=select(carriers,x.carrier);c.disabled=!allowed;c.addEventListener('change',()=>{x.carrier=c.value;change();});if(live.carrier_available===true)fields.push(controls.field(tr('运营商','Carrier'),c));if(draft.mode==='weighted')fields.push(controls.field(tr('分流权重','Weight'),w));else fields.push(controls.field(tr('线路优先级（数字小优先）','Priority (lower first)'),p));}
   if(wline){const blocked=draft.links.some(x=>x.interface===wline.interface);fields.push(net.facts([[tr('接入协议','Protocol'),wline.proto==='pppoe'?'PPPoE':'DHCP'],[tr('VLAN','VLAN'),wline.vlan||'—'],[tr('IPv4 地址','IPv4 address'),wline.address||'—'],[tr('网络状态','Network status'),wline.status_up===true?tr('已连接','Connected'):wline.status_up===false?tr('未连接','Disconnected'):'—']]));if(wline.managed===true)fields.push(E('div',{class:'mw-actions'},[wiredButton(tr('恢复为 LAN','Restore to LAN'),()=>removeLine(wline),'danger',!wiredChangeAllowed()||wline.removable!==true||wline.up===true)]));if(blocked&&live.enabled===true)fields.push(E('p',{class:'pg-muted'},tr('先停用多线路并保存，再恢复端口。','Disable Multi-WAN and save before restoring the port.')));else if(wline.reason)fields.push(E('p',{class:'pg-muted'},String(wline.reason)));}
   return E('div',{class:'mw-line'},[E('h4',{},[nameIf(a),net.badge(health,state==='up'?'ok':state==='down'?'warn':null)]),net.facts([[tr('接口','Interface'),a.interface],[tr('设备','Device'),a.device||'—'],[tr('链路','Link'),(wline?wline.up:a.up)===true?tr('已连接','Connected'):(wline?wline.up:a.up)===false?tr('未连接','Disconnected'):'—'],[tr('延迟','Latency'),Number.isFinite(actual?.latency)?actual.latency+' ms':'—']]),...fields]);
  });
  const capacity=Number.isInteger(wired?.remaining_capacity)&&wired.remaining_capacity>=0?Math.min(wiredLines().length?0:1,wired.remaining_capacity):null;
  const wiredNote=wired?.ok===true?E('div',{class:'pg-muted'},[
   E('p',{},(management()?management()+' · '+tr('保留用于局域网管理。','Reserved for LAN management.')+' ':'')+tr('本机仅可选择一个物理 LAN 口作为 WAN2，请先拔下目标端口的网线。','Only one eligible physical LAN port can serve as WAN2. Disconnect its cable first.')),
   live.enabled===true?E('p',{},tr('停用多线路并保存后，可添加或恢复端口。','Disable Multi-WAN and save before adding or restoring ports.')):null,
   E('p',{},(capacity===null?'':tr('剩余可新增有线线路：','Remaining Ethernet uplink capacity: ')+capacity+' · ')+tr('当前可转换端口：','Currently eligible ports: ')+readyPorts().length),
   ...(!readyPorts().length?wiredPorts().filter(p=>p.reason).map(p=>E('p',{},(p.name||p.port)+': '+String(p.reason))):[])
  ].filter(Boolean)):E('p',{class:'pg-muted'},tr('物理端口状态暂不可用。','Physical port status unavailable.'));
  content.append(net.section('link',tr('上网线路','Uplinks'),tr('光纤宽带固定为主线路。WAN2 可使用有线端口或 USB 接入。','Fiber is the fixed primary uplink. WAN2 can use a wired port or USB.'),[E('div',{class:'mw-lines'},cards.length?cards:[tr('暂无可用线路。','No available uplinks.')]),wiredNote],wiredButton(tr('添加线路','Add uplink'),()=>addLine(),'add',!wiredChangeAllowed()||!readyPorts().length||wired.remaining_capacity===0)));
  content.append(E('div',{class:'mw-actions'},[action(tr('刷新线路状态','Refresh uplinks'),refresh,'secondary',busy),action(tr('保存并应用','Save & apply'),apply,'primary',!allowed)]));
 }
 reset();draw();return root;
 }});
