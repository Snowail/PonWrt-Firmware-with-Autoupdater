// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require ui';
'require ponwrt.maintenance as m';
'require ponwrt.controls as controls';

const callStatus=rpc.declare({object:'ponwrt.fileshare',method:'status',expect:{'':{}},reject:true});
const callStart=rpc.declare({object:'ponwrt.fileshare',method:'start',params:['protocol','path','uuid','password','autostart','ack'],reject:true});
const callStop=rpc.declare({object:'ponwrt.fileshare',method:'stop',params:['protocol'],reject:true});
const callForget=rpc.declare({object:'ponwrt.fileshare',method:'forget',params:['protocol','ack'],reject:true});
const t=m.tr;
const validPassword=s=>typeof s==='string'&&/^[A-Za-z0-9!@#$%&*_+.\-]{12,64}$/.test(s);
const safeTarget=s=>typeof s==='string'&&/^\/mnt\/[A-Za-z0-9][A-Za-z0-9._-]{0,47}$/.test(s);
const validUUID=s=>typeof s==='string'&&/^[A-Fa-f0-9][A-Fa-f0-9-]{2,62}[A-Fa-f0-9]$/.test(s);
const message={
 'lan-or-path':t('无法验证可信 LAN 或 USB 挂载路径。','Trusted LAN or USB mount path could not be verified.'),
 'path':t('挂载点不是独立普通 USB 目录，或路径存在符号链接。','Mount point is not a verified standalone USB directory or is a symlink.'),
 'storage-unavailable':t('USB 设备或挂载信息不完整。','USB device or mount information is incomplete.'),
 'uuid':t('文件系统 UUID 不唯一或已变化。','Filesystem UUID is ambiguous or changed.'),
 'device':t('USB 设备身份已变化。','USB device identity changed.'),
 'mount':t('未挂载、存在嵌套/系统挂载或设备已变更。','Not mounted, nested/system mount or device changed.'),
 'provider':t('服务组件或锁定的服务账户尚不可用。','Native provider or locked service account is unavailable.'),
 'busy':t('已有服务、端口、保护规则或旧会话；请先停止。','Existing service, port, protection rule or previous session; stop it first.'),
 'password':t('密码不符合要求或没有保存的 SMB 凭证。','Invalid password or no saved SMB credential.'),
 'password-or-ack':t('FTP 需要会话密码及明文风险确认。','FTP requires a session password and plaintext-risk acknowledgment.'),
 'hash':t('无法生成 SMB 密码哈希。','Unable to generate the SMB password hash.'),
 'save-config':t('无法保存共享设置。','Unable to save sharing configuration.'),
 'credential':t('凭证存储无法安全使用。','Credential storage cannot be used safely.'),
 'guard':t('LAN 防火墙隔离未能建立，服务不会启动。','LAN firewall guard failed; service remains off.'),
 'bind-flags':t('USB 私有只读挂载或禁止符号链接保护不成立。','Read-only private mount or symlink guard could not be verified.'),
 'guard-changed':t('网络保护或挂载状态变化，已请求停止。','Network guard or mount changed; service stopped.'),
 'device-or-lan-changed':t('USB 或 LAN 身份变化，服务已请求停止。','USB or LAN identity changed; service stopped.'),
 'listener':t('实际监听状态无法确认；保护规则保留直到服务停止。','Listener state could not be verified; protection remains until stopped.'),
 'cleanup':t('需要清理旧会话；保护仍然保留。','Previous session needs cleanup; protections are retained.'),
};
function resultMessage(code){return message[code]||t('操作未能完成，请重新检测设备与服务状态。','Operation did not complete; refresh device and service status.');}
function warn(msg){ui.addNotification(null,E('p',{},[msg]),'danger');}
async function invoke(fn,args){
 try{const r=await fn(...args);if(!r?.ok){warn(resultMessage(r?.error));return false;}return true;}
 catch(_e){warn(t('本机服务请求失败，请检查会话权限后重试。','Local service request failed; check session permissions.'));return false;}
}
function rerender(){window.setTimeout(()=>location.reload(),1100);}
function field(label,control,note){
 return E('div',{class:'pg-share-field'},[E('label',{},[E('span',{},[label]),control]),note?E('small',{},[note]):null]);
}
function details(label,value){return E('div',{class:'pg-share-fact'},[E('small',{},[label]),E('strong',{},[value||'—'])]);}
function badge(s){
 if(s?.running===true)return m.statusBadge(t('运行中','Running'),'good');
 if(s?.phase==='starting')return m.statusBadge(t('正在启动','Starting'),'unknown');
 if(s?.phase==='cleanup')return m.statusBadge(t('等待清理','Needs cleanup'),'warn');
 if(s?.phase==='failed')return m.statusBadge(t('启动或守护失败','Guard or startup failed'),'warn');
 if(s?.phase==='unknown')return m.statusBadge(t('状态未知','Unknown'),'unknown');
 return m.statusBadge(t('关闭','Off'),'unknown');
}
function switchRow(label,current,disabled,action){
 const toggle=controls.toggle(current,{label,disabled,onChange:(_checked,_ev,node)=>{
  // Display observed backend status until a confirmed operation completes.
  node.checked=current;
  return action();
 }});
 return E('div',{class:'pg-share-switch-row'},[E('strong',{},label),toggle]);
}
function serviceCard(data,p,devices){
 const smb=p==='smb',s=data?.services?.[p]||{},ready=s.available===true;
 const title=smb?'SMB 3':'FTP',user=s.username||(smb?'ponwrtshare':'ponwrtftp');
 const subtitle=smb?t('原生 ksmbd · SMB3 加密与签名 · IPv4 只读共享','Native ksmbd · SMB3 encryption/signing · IPv4 read-only'):
  t('原生 vsftpd · 被动 FTP · 仅当前会话 · 只读共享','Native vsftpd · passive FTP · current session · read-only');
 if(data?.ok!==true||typeof s.available!=='boolean')return m.card(m.taskTitle('box',title),subtitle,[
  m.statusBadge(t('状态读取失败','Status unavailable'),'warn'),
  E('p',{},[t('未能读取本机服务状态，不能判断是否安装。请重新检测或检查会话权限。','Service state could not be read; installation status is unknown. Refresh or verify session access.')])
 ]);
 if(!ready)return m.card(m.taskTitle('box',title),subtitle,[
  m.statusBadge(t('原生组件未就绪','Native provider unavailable'),'unknown'),
  E('p',{},[smb?t('未检测到当前内核所需的 ksmbd 模块或服务端可执行文件。','Matching kernel ksmbd module or native executable was not detected.'):
   t('未检测到可执行的 vsftpd。','Executable vsftpd not detected.')])
 ]);
 const active=s.running===true||s.busy===true||s.phase==='starting'||s.phase==='cleanup';
 const notices=E('div',{class:'pg-share-summary'},[
  details(t('用户名','Username'),user),details(t('局域网端口','LAN port'),smb?'445':'21 / 50100–50115'),
  details(t('当前共享目录','Current share'),s.running===true?s.path:null),
  details(t('访问地址','Address'),s.running===true&&s.address?(smb?'smb://':'ftp://')+s.address+(smb?'/USB':'/data'):'—')
 ]);
 const children=[E('div',{class:'pg-share-state'},[badge(s),m.statusBadge(t('原生组件可用','Native provider available'),'good'),E('span',{},[t('非匿名 · 只读 · 仅可信 IPv4 LAN','Authenticated · Read-only · Trusted IPv4 LAN only')])]),notices];
 if(s.reason)children.push(E('p',{class:'pg-share-note'},[resultMessage(s.reason)]));
 if(smb)children.push(E('p',{class:'pg-share-note'},[s.saved_password?t('已保存 SMB 密码哈希；不会显示密码或哈希。固件升级后如未保留凭证，需重新设置。完整备份可能含敏感哈希。','SMB password hash saved; never displayed. Re-enter it after a firmware upgrade if not retained. Full backups may contain sensitive hashes.') :t('尚未设置 SMB 密码。','No SMB password saved.')]));
 if(active){
  const stop=()=>m.confirm(t('停止文件共享？','Stop file sharing?'),t('关闭服务并清理私有挂载与自有防火墙保护。不会卸载原 USB 数据盘。','Stop the service and clean its private bind and guard; the original USB data mount stays mounted.'),async()=>{if(await invoke(callStop,[p])){m.success(t('正在停止，请重新检测。','Stopping; refresh status.'));rerender();}},t('停止共享','Stop sharing'));
  children.push(s.running===true?switchRow(t('共享服务','Sharing service'),true,!m.writable(),stop):
    controls.button(t('停止并清理','Stop and clean up'),{kind:'secondary',disabled:!m.writable(),onClick:stop}));
  return m.card(m.taskTitle('box',title),subtitle,children);
 }
 if(!devices.length||!data?.lan||!data?.account||s.phase==='unknown'){
  const pro=Array.isArray(L.env.requestpath)&&!L.env.requestpath.includes('basic');
  const mountURL=pro?L.url('admin','system','usb','mounts'):L.url('admin','ponwrt','basic','system','usb','storage');
  children.push(E('div',{class:'pg-share-empty'},[
   m.statusBadge(!devices.length?t('等待挂载 USB 数据盘','Waiting for mounted USB storage'):
      !data?.lan?t('等待可信 LAN','Waiting for trusted LAN'):t('暂不可启用','Unavailable'),'warn'),
   E('p',{},[!devices.length?t('先在「存储与挂载」添加挂载规则，启用并应用后，按当前热插拔策略重新连接 USB。确认实际已挂载到 /mnt/ 后，再回来设置共享。','Add and enable a mount rule in Storage and mounts, reconnect the USB using the current hotplug policy, then return after confirming its actual /mnt/ mount.'):
      t('请先确认可信 LAN、服务账户和运行状态。','Verify trusted LAN, service account and service state first.')]),
   !devices.length?E('a',{class:'btn pg-ui-button pg-ui-secondary',href:mountURL},t('存储与挂载','Storage and mounts')):null
  ]),switchRow(t('共享服务','Sharing service'),false,true,()=>{}));
  return m.card(m.taskTitle('box',title),subtitle,children);
 }
 const select=E('select',{class:'cbi-input-select',disabled:!m.writable()||!devices.length||null},devices.map((d,i)=>E('option',{value:String(i)},[d.path+' · '+d.dev+' · '+(d.fs||'')]))),
  selected=devices.findIndex(d=>d.path===s.saved_path&&d.uuid.toLowerCase()===String(s.saved_uuid||'').toLowerCase());
 if(selected>=0)select.value=String(selected);
 const pass=E('input',{type:'password',class:'cbi-input-password',autocomplete:'new-password',maxlength:64,
  placeholder:smb&&s.saved_password?t('留空继续使用已保存密码','Leave blank to reuse saved password'):t('设置独立的强密码','Choose an independent password'),disabled:!m.writable()||null});
 const auto=controls.toggle(smb&&s.autostart===true,{label:t('重启后恢复 SMB','Resume SMB on reboot'),disabled:!m.writable()});
 const ack=E('input',{type:'checkbox',disabled:!m.writable()||null});ack.checked=false;
 const enable=async()=>{
  const d=devices[Number(select.value)],password=pass.value;pass.value='';
  if(!d||!m.writable()||!data?.lan||!data.account||!ready)return warn(t('请先确认 USB 已挂载且可信局域网可用。','Verify mounted USB and trusted LAN first.'));
  if(!(smb&&s.saved_password&&password===''||validPassword(password)))return warn(t('密码须为 12–64 位字母数字及指定 ASCII 符号。','Password must be 12–64 letters, digits or listed ASCII symbols.'));
  if(!smb&&!ack.checked)return warn(t('请确认已了解普通 FTP 的明文风险。','Acknowledge plaintext FTP risk.'));
  const msg=t('仅共享已验证的目录 ','Share only the verified directory ')+d.path+t('，不格式化、不写入数据盘、不开放 WAN。','; no formatting, disk writes or WAN exposure.');
  await m.confirm(t('启用文件共享？','Enable file sharing?'),msg,async()=>{
   if(await invoke(callStart,[p,d.path,d.uuid,password,smb&&auto.checked,!smb&&ack.checked])){
    m.success(t('已请求启动；仅在设备、私有挂载、LAN 保护和监听验证通过后显示运行中。','Start requested; running is reported only after device, private bind, LAN guard and listener verification.'));rerender();
   }
  },t('确认启用','Enable'));
 };
 const disabled=!m.writable()||!devices.length||!data?.lan||!data?.account||s.phase==='unknown';
 const btn=switchRow(t('共享服务','Sharing service'),false,disabled,enable);
 children.push(E('div',{class:'pg-share-fields'},[
  field(t('USB 数据盘','USB data disk'),devices.length?select:E('span',{class:'pg-storage-empty'},[t('尚无符合条件的已挂载数据盘。','No eligible mounted USB data disk.')]),t('仅能选择当前实际挂载、唯一 UUID 的独立 /mnt/ 目录。','Only an actual mounted standalone /mnt/ path with a unique UUID may be selected.')),
  field(t('独立共享密码','Independent share password'),pass,t('12–64 位：字母、数字、! @ # $ % & * _ + . -。不要复用路由器登录密码。','12–64 characters: letters, digits and ! @ # $ % & * _ + . -. Never reuse router login password.')),
   ]),smb?E('div',{class:'pg-share-switch-row'},[E('div',{},[E('strong',{},t('重启后恢复 SMB','Resume SMB on reboot')),E('small',{},t('仅原 UUID 仍挂载且 LAN 校验通过时恢复。','Only if the original UUID remains mounted and LAN is verified.'))]),auto]):
      E('label',{class:'pg-share-check'},[ack,t('我了解 FTP 用户名、密码和文件内容在局域网中可能以明文传输。','I understand FTP may transmit credentials and file contents in plaintext on the LAN.')]),btn);
 if(smb&&s.saved_password&&m.writable())children.push(m.button(t('忘记已保存密码','Forget saved password'),()=>m.confirm(t('清除 SMB 凭证？','Forget SMB credential?'),t('将删除敏感密码哈希，下次启用时必须设置新密码。','Remove the sensitive hash; a new password will be required on next activation.'),async()=>{if(await invoke(callForget,['smb',true])){m.success(t('已清除保存的 SMB 密码。','Saved SMB credential removed.'));location.reload();}},t('清除','Forget'))));
 if(!smb)children.push(E('p',{class:'pg-share-note'},[t('FTP 凭证仅保存在本机内存中的 root 专有文件，停止或重启后失效，不会自动重新启用。建议优先使用 SMB3。','FTP credential is held only in a root-only volatile file; it expires after stop or reboot and is never auto-enabled. Prefer SMB3.')]));
 return m.card(m.taskTitle('box',title),subtitle,children);
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:()=>callStatus().catch(()=>null),
 render(data){
  const devices=Array.isArray(data?.devices)?data.devices.filter(d=>safeTarget(d?.path)&&validUUID(d?.uuid)&&typeof d.dev==='string'):[];
  return m.layout(
   E('link',{rel:'stylesheet',href:L.resource('ponwrt/fileshare.css')+'?v='+encodeURIComponent(L.env.resource_version||'5')}),
   m.header(t('USB 文件共享','USB file sharing'),t('将已挂载的 USB 数据盘作为轻量局域网 NAS。','Use a mounted USB data disk as lightweight LAN storage.'),[m.button(t('重新检测','Refresh'),()=>location.reload())],t('USB 扩展','USB extensions')),
   m.card(m.taskTitle('shield',t('共享范围','Sharing boundary')),null,[
    E('div',{class:'pg-share-summary pg-share-scope'},[
     details(t('可信 LAN','Trusted LAN'),data?.lan?data.lan.device+' · '+data.lan.ip:data?.ok===true?t('未验证','Unverified'):t('读取失败','Unavailable')),
     details(t('数据盘','Eligible data disks'),data?.ok===true?String(devices.length):'—'),
     details(t('访问权限','Access'),t('认证只读','Authenticated read-only'))
    ]),
    E('p',{class:'pg-share-note'},[t('不开放公网端口，不共享系统根目录或 overlay，不改动数据盘权限，不自动格式化/挂载；文件原有读权限仍然有效。拔盘前先停止共享，再在存储页卸载。管理密码建议通过可信 HTTPS 局域网提交。','No WAN port opening, system root/overlay sharing, data permission changes, formatting or automatic mounting. Existing filesystem read permissions still apply. Stop sharing before unmounting and unplugging. Submit credentials over trusted LAN HTTPS where possible.')]),
    data?.ok===true&&!data?.account?E('p',{class:'pg-share-note'},[t('专用锁定服务账户未通过校验，启动已禁用。','Locked service account has not passed validation; start is disabled.')]):null
   ]),
   E('div',{class:'pg-share-grid'},[serviceCard(data,'smb',devices),serviceCard(data,'ftp',devices)])
  );
 }
});
