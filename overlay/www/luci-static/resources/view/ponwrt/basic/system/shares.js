// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require ui';
'require ponwrt.maintenance as m';
'require ponwrt.controls as controls';

const callStatus=rpc.declare({object:'ponwrt.fileshare',method:'status',expect:{'':{}},reject:true});
const callStart=rpc.declare({object:'ponwrt.fileshare',method:'start',params:['protocol','path','uuid','password','autostart','ack','shares'],reject:true});
const callStop=rpc.declare({object:'ponwrt.fileshare',method:'stop',params:['protocol'],reject:true});
const callForget=rpc.declare({object:'ponwrt.fileshare',method:'forget',params:['protocol','ack'],reject:true});
const t=m.tr;
const validPassword=s=>typeof s==='string'&&/^[A-Za-z0-9!@#$%&*_+.\-]{8,64}$/.test(s)&&/[A-Za-z]/.test(s)&&/\d/.test(s);
const component=s=>typeof s==='string'&&/^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$/.test(s);
function validateShares(rows){
 if(!Array.isArray(rows)||!rows.length||rows.length>8)return false;
 const names=new Set(),dirs=[];
 for(const r of rows){
  if(!component(r.name)||r.name.length>32||typeof r.directory!=='string'||r.directory.length>120||typeof r.writable!=='boolean')return false;
  const n=r.name.toLowerCase(),d=r.directory.toLowerCase();
  if(names.has(n)||['global','homes','printers'].includes(n)||d&& !d.split('/').every(component))return false;
  if(dirs.some(x=>!x||!d||x===d||x.startsWith(d+'/')||d.startsWith(x+'/')))return false;
  names.add(n);dirs.push(d);
 }
 return true;
}
const safeTarget=s=>typeof s==='string'&&/^\/mnt\/[A-Za-z0-9][A-Za-z0-9._-]{0,47}$/.test(s);
const validUUID=s=>typeof s==='string'&&/^[A-Fa-f0-9][A-Fa-f0-9-]{2,62}[A-Fa-f0-9]$/.test(s);
const message={
 'lan-or-path':t('无法验证可信 LAN 或 USB 挂载路径。','Trusted LAN or USB mount path could not be verified.'),
 'share-invalid':t('共享名称或目录不正确；名称须唯一，目录不能重叠。','Share names must be unique and directories cannot overlap.'),
 'ftp-home':t('FTP 独立账户目录未就绪，请重新检测。','FTP service account directory is unavailable. Refresh and retry.'),
 'ftp-jail':t('FTP 共享根目录未就绪，请停止服务并重新检测。','FTP share root is unavailable. Stop and refresh.'),
 'disk-readonly':t('当前数据盘为只读挂载，请关闭写入权限。','The data disk is mounted read-only. Disable write access.'),
 'directory-create':t('目录创建失败，请检查数据盘是否可写。','Could not create the directory. Check whether the disk is writable.'),
 'directory-path':t('共享目录无效或包含符号链接。','The share directory is invalid or contains a symbolic link.'),
 'directory-permission':t('该目录的现有权限限制了写入。请为 ponwrtshare 授权，或新建共享目录。','Existing directory permissions prevent writes. Grant ponwrtshare access or choose a new share directory.'),
 'path':t('请选择独立的 USB 数据盘目录。','Select a standalone USB data directory.'),
 'storage-unavailable':t('USB 设备或挂载信息不完整。','USB device or mount information is incomplete.'),
 'uuid-unavailable':t('暂时无法读取已挂载数据盘的 UUID，请重新检测。','Mounted disk UUID is temporarily unavailable. Refresh and retry.'),
 'uuid':t('文件系统 UUID 不唯一或已变化。','Filesystem UUID is ambiguous or changed.'),
 'device':t('USB 设备身份已变化。','USB device identity changed.'),
 'mount':t('未挂载、存在嵌套/系统挂载或设备已变更。','Not mounted, nested/system mount or device changed.'),
 'provider':t('共享服务组件暂不可用，请检查软件包。','File sharing components are unavailable. Check installed packages.'),
 'samba-running':t('Samba 正在运行。请在专业模式的「系统 / 启动项」停止 Samba4 后，再启用内置 SMB。','Samba is running. Stop Samba4 in System / Startup (professional mode) before enabling built-in SMB.'),
 'external-ksmbd':t('已有其他 ksmbd 服务在运行，请先停止该服务。','Another ksmbd service is running. Stop it before enabling this share.'),
 'smb-port-in-use':t('TCP 445 端口已被占用，请先停止占用该端口的服务。','TCP port 445 is occupied. Stop the service using it first.'),
 'smb-status-unknown':t('暂时无法读取 SMB 端口状态，请重新检测。','SMB port status is unavailable. Refresh to check again.'),
 'busy':t('已有服务、端口、保护规则或旧会话；请先停止。','Existing service, port, protection rule or previous session; stop it first.'),
 'password':t('密码不符合要求或没有保存的 SMB 凭证。','Invalid password or no saved SMB credential.'),
 'password-or-ack':t('FTP 需要会话密码及明文风险确认。','FTP requires a session password and plaintext-risk acknowledgment.'),
 'hash':t('无法生成 SMB 密码哈希。','Unable to generate the SMB password hash.'),
 'save-config':t('无法保存共享设置。','Unable to save sharing configuration.'),
 'credential':t('凭证存储无法安全使用。','Credential storage cannot be used safely.'),
 'guard':t('LAN 访问规则创建失败，请检查防火墙后重试。','LAN firewall guard failed; service remains off.'),
 'bind-flags':t('请检查 USB 数据盘的挂载目录与文件系统。','Check the USB disk mount directory and filesystem.'),
 'guard-changed':t('网络保护或挂载状态变化，已请求停止。','Network guard or mount changed; service stopped.'),
 'device-or-lan-changed':t('USB 或 LAN 身份变化，服务已请求停止。','USB or LAN identity changed; service stopped.'),
 'listener':t('服务监听状态待核对，请停止服务后重新检测。','Service listener status needs verification. Stop the service and refresh.'),
 'lan-read':t('暂时无法读取局域网状态，检查网络后重试。','LAN status could not be read. Check the network and retry.'),
 'lan-ipv6-read':t('暂时无法读取局域网 IPv6 地址，请重新检测。','LAN IPv6 addresses could not be read. Refresh and retry.'),
 'lan-changed':t('局域网地址或访问范围发生变化，请重新启用共享。','LAN address or access scope changed. Enable sharing again.'),
 'disk-mode-changed':t('数据盘挂载模式发生变化，请重新启用共享。','Disk mount mode changed. Enable sharing again.'),
 'invalid':t('共享设置不正确，请检查输入。','Invalid share settings. Check the inputs.'),
 'request':t('无法建立共享会话，请重新检测。','Could not create the sharing session. Refresh and retry.'),
 'start':t('无法启动共享服务，请重新检测。','Could not start the sharing service. Refresh and retry.'),
 'stop':t('无法停止共享服务，请重试。','Could not stop the sharing service. Retry.'),
 'preflight':t('启动前检查失败，请确认数据盘已挂载并设置共享密码。','Preflight failed. Check USB mount and share password.'),
 'runtime-dir':t('无法创建服务运行目录，请重新检测。','Could not create service runtime directory. Refresh and retry.'),
 'bind':t('共享目录挂载或卸载失败，请停止服务并重新检测。','Share mount or unmount failed. Stop the service and refresh.'),
 'changed':t('共享设备或网络状态已变化，请重新启用。','Sharing device or network state changed. Enable again.'),
 'config':t('无法生成共享服务配置，请重新检测。','Could not generate service configuration. Refresh and retry.'),
 'module':t('SMB 内核模块加载失败，请检查固件组件。','SMB kernel module could not load. Check firmware components.'),
 'daemon':t('共享服务进程已退出，请重新启用。','Sharing process exited. Enable again.'),
 'daemon-owner':t('无法确认共享服务进程身份，请停止并重新检测。','Could not verify the sharing process. Stop and refresh.'),
 'guard-unverified':t('无法读取局域网访问规则，请检查防火墙。','Could not read LAN access rules. Check the firewall.'),
 'unverified-owner':t('无法确认原有共享进程或规则，请停止其他共享服务。','Could not verify previous sharing process or rules. Stop other sharing services.'),
 'operation-failed':t('共享操作执行失败，请重新检测后重试。','Sharing operation failed. Refresh and retry.'),
 'cleanup':t('需要清理旧会话；保护仍然保留。','Previous session needs cleanup; protections are retained.'),
};
function resultMessage(code){
 const stable=typeof code==='string'&&/^[a-z][a-z0-9-]{0,63}$/.test(code)?code:'operation-failed';
 const reason=Object.prototype.hasOwnProperty.call(message,stable)?message[stable]:t('共享操作未完成，请重新检测设备与服务状态。','Sharing operation did not complete. Refresh device and service status.');
 return reason+' ('+stable+')';
}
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
 if(s?.phase==='failed')return m.statusBadge(t('服务已停止','Service stopped'),'warn');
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
function shareEditor(smb,initial,disk,disabled){
 const defaults=[{name:smb?'USB':'data',directory:'',writable:false}];
 let rows=validateShares(initial)?initial.map(x=>({...x})):defaults;
 const root=E('div',{class:'pg-share-list'});
 function render(){
  root.replaceChildren();
  rows.forEach((r,i)=>{
   const name=E('input',{type:'text',value:r.name,maxlength:32,placeholder:t('共享名称','Share name'),disabled:disabled||null});
   const directory=E('input',{type:'text',value:r.directory,maxlength:120,placeholder:t('留空表示数据盘根目录','Blank for disk root'),disabled:disabled||null});
   name.addEventListener('input',()=>{r.name=name.value;});
   directory.addEventListener('input',()=>{r.directory=directory.value;});
   const write=controls.toggle(r.writable,{label:t('允许写入','Allow writes'),disabled:disabled||disk()?.readonly===true,onChange:v=>{r.writable=v;}});
   const remove=controls.button(t('删除','Remove'),{kind:'secondary',disabled:disabled,onClick:()=>{rows.splice(i,1);render();}});
   root.appendChild(E('div',{class:'pg-share-entry'},[
    E('div',{class:'pg-share-entry-fields'},[field(t('共享名称','Share name'),name),field(t('目录路径','Directory path'),directory)]),
    E('small',{class:'pg-muted'},(disk()?.path||'/mnt/…')+'/'),
    E('div',{class:'pg-share-entry-actions'},[E('span',{},t('允许写入','Allow writes')),write,remove])
   ]));
  });
  root.appendChild(controls.button(t('添加共享目录','Add share'),{kind:'secondary',disabled:disabled||rows.length>=8,onClick:()=>{rows.push({name:'Share'+(rows.length+1),directory:'',writable:false});render();}}));
 }
 render();return {node:root,rows:()=>rows,refresh:render};
}
function serviceCard(data,p,devices){
 const smb=p==='smb',s=data?.services?.[p]||{},ready=s.available===true;
 const title=smb?'SMB 3':'FTP',user=s.username||(smb?'ponwrtshare':'ponwrtftp');
 const activeShares=Array.isArray(s.active_shares)?s.active_shares:[{name:smb?'USB':'data',directory:'',writable:false}];
 const base=s.running===true&&s.address?(smb?'smb://':'ftp://')+s.address:null;
 const subtitle=smb?t('SMB3 · 加密与签名 · 双栈文件共享','SMB3 · encryption and signing · dual-stack sharing'):
  t('FTP · 被动模式 · 当前会话共享','FTP · passive mode · current session sharing');
 if(data?.ok!==true||typeof s.available!=='boolean')return m.card(m.taskTitle('box',title),subtitle,[
  m.statusBadge(t('状态读取失败','Status unavailable'),'warn'),
  E('p',{},[t('服务状态读取失败，请重新检测或检查会话权限。','Service status could not be read. Refresh or check session permissions.')])
 ]);
 if(!ready)return m.card(m.taskTitle('box',title),subtitle,[
  m.statusBadge(t('原生组件未就绪','Native provider unavailable'),'unknown'),
  E('p',{},[smb?t('未检测到当前内核所需的 ksmbd 模块或服务端可执行文件。','Matching kernel ksmbd module or native executable was not detected.'):
   t('未检测到可执行的 vsftpd。','Executable vsftpd not detected.')]),
  smb&&s.conflict?E('p',{class:'pg-share-note'},resultMessage(s.conflict)):null
 ]);
 const active=s.running===true||s.busy===true||s.phase==='starting'||s.phase==='cleanup';
 const notices=E('div',{class:'pg-share-summary'},[
  details(t('用户名','Username'),user),details(t('局域网端口','LAN port'),smb?'445':'21 / 50100–50115'),
  details(t('当前共享目录','Current share'),s.running===true?s.path:null),
  details(t('访问地址','Address'),base?(activeShares.length===1?base+'/'+activeShares[0].name:base):'—')
 ]);
 const children=[E('div',{class:'pg-share-state'},[badge(s),m.statusBadge(t('原生组件可用','Native provider available'),'good'),E('span',{},[(smb&&data?.lan?.ipv6?t('需要密码 · 家庭双栈 LAN','Password required · dual-stack home LAN'):t('需要密码 · 家庭 IPv4 LAN','Password required · home IPv4 LAN'))])]),notices];
 if(s.reason)children.push(E('p',{class:'pg-share-note'},[resultMessage(s.reason)]));
 if(smb&&s.conflict){
  children.push(E('div',{class:'pg-share-empty'},[
   m.statusBadge(t('SMB 服务冲突','SMB service conflict'),'warn'),
   E('p',{},resultMessage(s.conflict)),
  ]));
  if(!active){children.push(switchRow(t('服务开关','Service switch'),false,true,()=>{}));return m.card(m.taskTitle('box',title),subtitle,children);}
 }else if(smb&&s.samba_installed===true)children.push(E('p',{class:'pg-share-note'},t('已安装 Samba。请择一使用 Samba 或内置 SMB。','Samba is installed. Choose either Samba or built-in SMB.')));

 if(smb)children.push(E('p',{class:'pg-share-note'},[s.saved_password?t('SMB 密码已设置，修改时请输入新密码。','An SMB password is set. Enter a new password to change it.') :t('尚未设置 SMB 密码。','No SMB password saved.')]));
 if(active){
  if(s.running===true&&activeShares.length)children.push(E('div',{class:'pg-share-list'},activeShares.map(r=>E('div',{class:'pg-share-entry'},[
   E('strong',{},r.name),E('span',{},(s.path||'')+(r.directory?'/'+r.directory:'')),base?E('span',{class:'pg-muted'},base+'/'+r.name):null,m.statusBadge(r.writable?t('读写','Read/write'):t('只读','Read-only'),r.writable?'good':'unknown')
  ]))));
  const stop=()=>m.confirm(t('停止文件共享？','Stop file sharing?'),t('停止共享服务，USB 数据盘保持挂载。','Stop the service and clean its private bind and guard; the original USB data mount stays mounted.'),async()=>{if(await invoke(callStop,[p])){m.success(t('正在停止，请重新检测。','Stopping; refresh status.'));rerender();}},t('停止共享','Stop sharing'));
  children.push(s.running===true?switchRow(t('服务开关','Service switch'),true,!m.writable(),stop):
    controls.button(t('停止并清理','Stop and clean up'),{kind:'secondary',disabled:!m.writable(),onClick:stop}));
  return m.card(m.taskTitle('box',title),subtitle,children);
 }
 if(!devices.length||!data?.lan||!data?.account||s.phase==='unknown'){
  const pro=Array.isArray(L.env.requestpath)&&!L.env.requestpath.includes('basic');
  const mountURL=pro?L.url('admin','system','usb','mounts'):L.url('admin','ponwrt','basic','system','usb','storage');
  children.push(E('div',{class:'pg-share-empty'},[
   m.statusBadge(!devices.length?(data?.storage_known===false?t('数据盘状态读取中','Reading data disk status'):t('等待挂载 USB 数据盘','Waiting for mounted USB storage')):
      !data?.lan?t('等待可信 LAN','Waiting for trusted LAN'):t('暂不可启用','Unavailable'),'warn'),
   E('p',{},[!devices.length?t('在「存储与挂载」添加并启用规则，重新插入 USB 后返回本页配置共享。','Add and enable a mount rule in Storage and mounts, reconnect the USB using the current hotplug policy, then return after confirming its actual /mnt/ mount.'):
      t('请检查 LAN、共享账号和服务状态。','Check LAN, the sharing account and service status.')]),
   !devices.length?E('a',{class:'btn pg-ui-button pg-ui-secondary',href:mountURL},t('存储与挂载','Storage and mounts')):null
  ]),switchRow(t('服务开关','Service switch'),false,true,()=>{}));
  return m.card(m.taskTitle('box',title),subtitle,children);
 }
 const select=E('select',{class:'cbi-input-select',disabled:!m.writable()||!devices.length||null},devices.map((d,i)=>E('option',{value:String(i)},[d.path+' · '+d.dev+' · '+(d.fs||'')]))),
  selected=devices.findIndex(d=>d.path===s.saved_path&&d.uuid.toLowerCase()===String(s.saved_uuid||'').toLowerCase());
 if(selected>=0)select.value=String(selected);
 const editor=shareEditor(smb,s.shares,()=>devices[Number(select.value)],!m.writable());
 select.addEventListener('change',()=>editor.refresh());
 const pass=E('input',{type:'password',class:'cbi-input-password',autocomplete:'new-password',maxlength:64,
  placeholder:smb&&s.saved_password?t('留空继续使用已保存密码','Leave blank to reuse saved password'):t('设置独立的强密码','Choose an independent password'),disabled:!m.writable()||null});
 const auto=controls.toggle(smb&&s.autostart===true,{label:t('重启后恢复 SMB','Resume SMB on reboot'),disabled:!m.writable()});
 const ack=E('input',{type:'checkbox',disabled:!m.writable()||null});ack.checked=false;
 const enable=async()=>{
  const d=devices[Number(select.value)],password=pass.value;pass.value='';
  if(!d||!m.writable()||!data?.lan||!data.account||!ready)return warn(t('请先确认 USB 已挂载且可信局域网可用。','Verify mounted USB and trusted LAN first.'));
  if(!(smb&&s.saved_password&&password===''||validPassword(password)))return warn(t('密码至少 8 位，需包含字母和数字。','Use at least 8 characters including letters and digits.'));
  const shares=editor.rows();if(!validateShares(shares))return warn(resultMessage('share-invalid'));
  if(d.readonly===true&&shares.some(r=>r.writable))return warn(resultMessage('disk-readonly'));
  if(!smb&&!ack.checked)return warn(t('请确认已了解普通 FTP 的明文风险。','Acknowledge plaintext FTP risk.'));
  const msg=t('共享数据盘 ','Share data disk ')+d.path+t(' 上的已选目录；不存在的目录将自动创建。',' using the selected directories. Missing directories will be created.')+(shares.some(r=>r.writable)?t('允许写入时，将为共享账户授予所选目录的写入权限；已有文件和子目录仍遵循原有权限。','Writable shares grant access to the selected directory; existing files and subdirectories retain their permissions.'):'');
  await m.confirm(t('启用文件共享？','Enable file sharing?'),msg,async()=>{
   if(await invoke(callStart,[p,d.path,d.uuid,password,smb&&auto.checked,!smb&&ack.checked,JSON.stringify(shares)])){
    m.success(t('正在启动共享服务并检查监听状态。','Starting file sharing and checking listener status.'));rerender();
   }
  },t('确认启用','Enable'));
 };
 const disabled=!m.writable()||!devices.length||!data?.lan||!data?.account||s.phase==='unknown';
 const btn=switchRow(t('服务开关','Service switch'),false,disabled,enable);
 children.push(E('div',{class:'pg-share-fields'},[
  field(t('USB 数据盘','USB data disk'),devices.length?select:E('span',{class:'pg-storage-empty'},[(data?.storage_known===false?t('暂时无法读取数据盘，请重新检测。','Data disk status is temporarily unavailable. Refresh to retry.'):t('尚无符合条件的已挂载数据盘。','No eligible mounted USB data disk.'))]),t('请选择已挂载在 /mnt/ 下且 UUID 唯一的 USB 数据盘。','Select a mounted USB data disk under /mnt/ with a unique UUID.')),
  field(t('独立共享密码','Independent share password'),pass,t('8–64 位，至少包含一个字母和一个数字。','8–64 characters with at least one letter and one digit.')),
  E('div',{class:'pg-share-field'},[E('strong',{},t('共享目录','Shared directories')),E('small',{},t('默认只读；目录不存在时自动创建。名称、路径支持英数、点、下划线和短横线。','Read-only by default; missing directories are created. Names and paths use letters, numbers, dots, underscores and hyphens.')),editor.node]),
   ]),smb?E('div',{class:'pg-share-switch-row'},[E('div',{},[E('strong',{},t('重启后恢复 SMB','Resume SMB on reboot')),E('small',{},t('仅原 UUID 仍挂载且 LAN 校验通过时恢复。','Only if the original UUID remains mounted and LAN is verified.'))]),auto]):
      E('label',{class:'pg-share-check'},[ack,t('我了解 FTP 用户名、密码和文件内容在局域网中可能以明文传输。','I understand FTP may transmit credentials and file contents in plaintext on the LAN.')]),btn);
 if(smb&&s.saved_password&&m.writable())children.push(m.button(t('忘记已保存密码','Forget saved password'),()=>m.confirm(t('清除 SMB 凭证？','Forget SMB credential?'),t('将删除敏感密码哈希，下次启用时必须设置新密码。','Remove the sensitive hash; a new password will be required on next activation.'),async()=>{if(await invoke(callForget,['smb',true])){m.success(t('已清除保存的 SMB 密码。','Saved SMB credential removed.'));location.reload();}},t('清除','Forget'))));
 if(!smb)children.push(E('p',{class:'pg-share-note'},[t('FTP 登录凭据在停止服务或重启后失效；推荐优先使用 SMB3。','The FTP login expires when the service stops or the device reboots. SMB3 is recommended.')]));
 return m.card(m.taskTitle('box',title),subtitle,children);
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 async load(){
  let data;
  for(let i=0;i<3;i++){
   data=await callStatus().catch(()=>null);
   if(data?.ok===true&&data.storage_known!==false)return data;
   if(i<2)await new Promise(r=>window.setTimeout(r,350));
  }
  return data;
 },
 render(data){
  const devices=Array.isArray(data?.devices)?data.devices.filter(d=>safeTarget(d?.path)&&validUUID(d?.uuid)&&typeof d.dev==='string'):[];
  const count=Number.isSafeInteger(data?.shared_count)&&data.shared_count>=0?data.shared_count:null;
  return m.layout(
   E('link',{rel:'stylesheet',href:L.resource('ponwrt/fileshare.css')+'?v='+encodeURIComponent(L.env.resource_version||'5')}),
   m.header(t('USB 文件共享','USB file sharing'),t('将已挂载的 USB 数据盘作为轻量局域网 NAS。','Use a mounted USB data disk as lightweight LAN storage.'),[m.button(t('重新检测','Refresh'),()=>location.reload())],t('USB 扩展','USB extensions')),
   m.card(m.taskTitle('shield',t('共享范围','Sharing boundary')),null,[
    E('div',{class:'pg-share-summary pg-share-scope'},[
     details(t('可信 LAN','Trusted LAN'),data?.lan?data.lan.device+' · '+data.lan.ip:data?.ok===true?t('未验证','Unverified'):t('读取失败','Unavailable')),
     details(t('数据盘','Eligible data disks'),data?.ok===true&&data.storage_known!==false?String(devices.length):'—'),
     details(t('已共享目录','Shared directories'),data?.ok===true&&count!==null?String(count):'—')
    ]),
    E('p',{class:'pg-share-note'},[t('选择 USB 数据盘，通过家庭 LAN 分享文件。拔盘前请先停止共享并在存储页卸载；推荐使用 SMB3。','Share files on USB storage through your home LAN. Stop sharing before unmounting or unplugging. SMB3 is recommended.')]),
    data?.ok===true&&!data?.account?E('p',{class:'pg-share-note'},[t('专用锁定服务账户未通过校验，启动已禁用。','Locked service account has not passed validation; start is disabled.')]):null
   ]),
   E('div',{class:'pg-share-grid'},[serviceCard(data,'smb',devices),serviceCard(data,'ftp',devices)])
  );
 }
});
