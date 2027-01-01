// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require rpc';
'require dom';
'require ponwrt.network-page as net';
'require ponwrt.controls as controls';
const tr=net.tr;
const get=rpc.declare({object:'ponwrt.wanvlan',method:'registration_status',expect:{'':{}}});
const save=rpc.declare({object:'ponwrt.wanvlan',method:'registration_save',params:['optical_mode','serial','registration','loid','loid_password'],expect:{'':{}}});
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const load=()=>Promise.all([get().catch(()=>({ok:false})),access('ubus','ponwrt.wanvlan','registration_save').catch(()=>false)]);
function input(max){return E('input',{type:'password',maxlength:max,autocomplete:'new-password',spellcheck:false,autocapitalize:'none'});}
return baseclass.extend({load,render(initial,opts={}){
 const root=E('div',{class:'pg-basic-registration'}),opticalSlot=E('div',{class:'pg-registration-optical-slot'}),body=E('div'),msg=E('p',{class:'pg-muted','role':'status','aria-live':'polite'});
 let data=null,write=false,busy=false,opticalMode=null,reboot=false,draft=false,generation=0;
 const labels={serial:tr('设备序列号（SN）','Device serial number (SN)'),registration:tr('注册密码（Registration-ID）','Registration-ID / password'),loid:tr('LOID','LOID'),loid_password:tr('LOID 密码','LOID password')};
 const fields={serial:input(16),registration:input(76),loid:input(24),loid_password:input(12)};
 const saved=tr('已设置 · 留空保留','Set · leave blank to retain');
 const blank=tr('运营商提供的认证信息','ISP-provided authentication details');
 const rebootHint=tr('已保存，重启光猫后生效。','Saved. Restart the ONU to apply.');
 const unavailable=tr('暂时无法读取光路认证配置。','Optical authentication settings unavailable.');
 const button=controls.button(tr('保存认证配置','Save authentication'),{kind:'primary',onClick:apply,disabled:true});
 const cancel=controls.button(tr('取消更改','Discard changes'),{onClick:()=>{opticalMode=data?.mode;clear();show();}});
 const refresh=controls.button(tr('重新读取','Read again'),{onClick:()=>reload()});
 const profile=()=>opticalMode===data?.mode?data:data?.profiles?.[opticalMode===''?'auto':opticalMode]||data;
 const opticalChanged=()=>opticalMode!==null&&opticalMode!==data?.mode;
 const active=()=>[...(profile()?.serial_supported?['serial','registration']:[]),...(profile()?.loid_supported?['loid','loid_password']:[])];
 function ready(){opts.onReady?.(!reboot&&!draft&&!busy);}
 function clear(){for(const i of Object.values(fields))i.value='';draft=false;}
 function update(){
  const errors={registration_config:unavailable,registration_group:tr('当前光路制式不支持此认证信息。','This authentication field is unavailable for the selected optical mode.'),registration_serial:tr('序列号应为 16 位十六进制，或 4 位厂商代码加 8 位十六进制。','Use 16 hex digits, or 4 vendor characters and 8 hex digits.'),registration_password:tr('注册密码最多 36 个 ASCII 字符。','Registration password: at most 36 ASCII characters.'),registration_value:tr('请检查 LOID 或密码的长度与字符。','Check the length and characters of LOID or password.'),registration_loid_required:tr('请输入运营商提供的 LOID。','Enter the LOID supplied by your ISP.'),registration_optical_mode:tr('请选择设备支持的光路制式。','Choose an optical mode supported by the device.'),registration_mode_unavailable:tr('更新固件后可切换认证方式。','Update firmware to switch authentication methods.'),pending:tr('请先完成正在进行的配置。','Finish the pending configuration first.')};
  const inactive=!write||busy||!data?.ok||data.pending===true;draft=opticalChanged()||active().some(k=>fields[k].value.length>0);
  for(const [name,n] of Object.entries(fields)){n.disabled=inactive;n.placeholder=profile()?.['has_'+name]?saved:name==='serial'?tr('留空使用出厂序列号','Leave blank to use factory SN'):blank;}
  button.disabled=inactive||!draft;cancel.disabled=busy||!draft;refresh.disabled=busy;ready();
  return errors;
 }
 function opticalField(control){dom.content(opticalSlot,controls.field(tr('光路制式','Optical line mode'),control));}
 function show(){
  if(!data?.ok){opticalField(E('select',{disabled:true},[E('option',{},'—')]));dom.content(body,[E('p',{class:'pg-muted'},unavailable),refresh]);update();return;}
  if(opticalMode===null)opticalMode=data.mode;
  const optics={'':tr('自动（驱动默认）','Auto (driver default)'),gpon:'GPON',xgpon:'XG-PON',xgspon:'XGS-PON','epon-1g':'EPON 1G','epon-10g-1g':'10G-EPON (10G/1G)','epon-10g-10g':'10G-EPON (10G/10G)'};
  const supported=Array.isArray(data.optical_modes)?data.optical_modes.filter(x=>Object.hasOwn(optics,x)):[];
  const opticalOptions=[...new Set([...supported,data.mode])];
  const optical=E('select',{},opticalOptions.map(x=>E('option',{value:x},optics[x]||x)));
  optical.value=opticalMode;optical.disabled=busy||!write||data.pending===true||supported.length===0;
  optical.addEventListener('change',()=>{const sn=fields.serial.value;opticalMode=optical.value;clear();if(profile()?.serial_supported)fields.serial.value=sn;show();});
  const p=profile(),columns=[];
  if(p?.serial_supported)columns.push(E('div',{class:'pg-registration-column'},['serial','registration'].map(k=>controls.field(labels[k],fields[k]))));
  if(p?.loid_supported)columns.push(E('div',{class:'pg-registration-column'},['loid','loid_password'].map(k=>controls.field(labels[k],fields[k]))));
  opticalField(optical);
  const content=E('div',{class:'pg-registration-form'},columns.length?[E('div',{class:'pg-registration-fields'},columns)]:[]);
  dom.content(body,[content,E('div',{class:'pg-toolbar-row pg-registration-actions'},[button,cancel,refresh]),E('small',{class:'pg-muted'},tr('保存后重启光猫生效。','Restart the ONU after saving.'))]);
  update();if(reboot)msg.textContent=rebootHint;else if(!write)msg.textContent=tr('当前为只读权限。','Read-only access.');else if(profile()?.serial_supported&&profile()?.loid_supported&&profile()?.mode_selectable!==true)msg.textContent=tr('更新固件后可切换认证方式。','Update firmware to switch authentication methods.');else if(data.pending)msg.textContent=tr('请先完成正在进行的配置。','Finish the pending configuration first.');
 }
 function assign(r){data=r?.[0];write=!!L.hasViewPermission()&&r?.[1]===true;reboot=data?.reboot_required===true;opticalMode=null;clear();show();}
 async function reload(){if(busy)return;const g=++generation;busy=true;ready();show();try{const r=await load();if(g!==generation||!root.isConnected)return;busy=false;msg.textContent='';assign(r);}finally{if(g===generation){busy=false;ready();}}}
 async function apply(){if(button.disabled||busy)return;const payload=Object.keys(fields).map(k=>active().includes(k)?fields[k].value:'');
  busy=true;ready();show();
  try{const r=await save(opticalMode,...payload);if(r?.ok){clear();data=r;opticalMode=r.mode;reboot=r.reboot_required===true;msg.textContent=reboot?rebootHint:tr('认证配置未改变。','Authentication settings unchanged.');}else msg.textContent=update()[r?.error]||unavailable;}
  catch(e){msg.textContent=unavailable;}finally{busy=false;show();}
 }
 for(const n of Object.values(fields))n.addEventListener('input',update);
 root.append(opticalSlot,body,msg);
 root.opticalControl=opticalSlot;root.restoreOpticalControl=()=>root.insertBefore(opticalSlot,body);
 if(initial)assign(initial);else{opticalField(E('select',{disabled:true},[E('option',{},'—')]));dom.content(body,E('p',{class:'pg-muted'},tr('正在读取光路认证配置…','Reading optical authentication…')));opts.onReady?.(false);window.setTimeout(()=>{if(root.isConnected)void reload();},0);}
 return root;
}});
