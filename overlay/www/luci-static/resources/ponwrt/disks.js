// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require rpc';
'require ui';
'require ponwrt.controls as controls';
'require ponwrt.maintenance as m';
const t=m.tr;
const inspectRPC=rpc.declare({object:'ponwrt.disks',method:'inspect',expect:{'':{}},reject:true});
const statusRPC=rpc.declare({object:'ponwrt.disks',method:'status',expect:{'':{}},reject:true});
const previewRPC=rpc.declare({object:'ponwrt.disks',method:'preview',params:['device','action','filesystem','scheme','layout'],expect:{'':{}},reject:true});
const applyRPC=rpc.declare({object:'ponwrt.disks',method:'apply',params:['token','confirm'],expect:{'':{}},reject:true});
const pendingRPC=rpc.declare({object:'uci',method:'changes',expect:{'':{}},reject:true});
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false},reject:true});
const diskPath=v=>typeof v==='string'&&/^\/dev\/sd[a-z]+$/.test(v);
const partPath=v=>typeof v==='string'&&/^\/dev\/sd[a-z]+\d+$/.test(v);
const mib=1048576, size=n=>Number.isSafeInteger(n)&&n>=0?'%1024.2mB'.format(n):'—';
const reason={
 'not-verified-usb':t('不是已验证的可移除 USB 磁盘。','Not a verified removable USB disk.'),
 'geometry-unavailable':t('无法验证全部设备与分区的几何信息。','Complete device geometry could not be verified.'),
 'table-unavailable':t('未能确认 GPT/MBR 分区表，或内核分区信息不同步。','Partition table is unverified or kernel geometry is out of sync.'),
 'metadata-unavailable':t('文件系统探测不可用，请重新检测。','Filesystem probing unavailable; refresh.'),
 'busy-or-readonly':t('磁盘只读或正在被其他块设备使用。','Read-only disk or held by another block device.'),
 'sharing':t('请先停用 SMB/FTP 文件共享。','Stop SMB/FTP file sharing first.'),
 'mounted':t('此磁盘仍有挂载的分区，请全部卸载。','Unmount all filesystems on this disk first.'),
 'mount-info':t('无法验证挂载状态，禁止操作。','Mount state unverified; operation blocked.'),
 'swap-info':t('无法验证交换分区状态。','Swap state unverified.'),
 'swap-active':t('磁盘正在用作交换空间，请先停用。','Disable swap on this disk before maintenance.'),
 'anonymous-automount':t('请先在专业模式关闭未知设备的自动挂载和自动交换。','Disable anonymous automount/autoswap in Professional mode first.'),
 'fstab-enabled':t('请先停用此设备的挂载/交换规则并应用。','Disable matching mount/swap rules and apply first.'),
 'busy':t('其他磁盘操作正在进行，或需检查上次状态。','Another operation is active, or the last state requires review.'),
 'expired-or-confirmation':t('预览已过期或确认文字不一致，请重新预览。','Preview expired or confirmation text mismatched.'),
 'device-changed':t('设备身份、分区或文件系统发生变化，请重新检测。','Device identity, partition table or filesystem changed; refresh.'),
 'invalid-layout':t('分区布局超过可用容量、数量或最小分区限制。','Layout exceeds disk capacity, partition limit or minimum size.'),
 'tool':t('所需原生工具不可用。','Required native utility unavailable.'),
 'too-small':t('目标分区过小，不适用于所选文件系统。','Target partition is too small for the filesystem.'),
 'native-command-failed':t('原生写入命令失败或超时；磁盘可能已部分修改，禁止自动重试。','Native command failed or timed out; disk may be partially modified. No automatic retry.'),
 'readback-failed':t('写后验证未通过，磁盘可能已发生变化。请重新检测。','Readback verification failed. Changes may still have occurred; refresh.'),
 'worker-timeout':t('上次任务结果不明。检查磁盘状态，切勿反复执行；重启后才能解除残留锁。','Previous operation outcome unknown. Inspect disk; do not repeat. Reboot clears a stale lock.'),
 'state':t('磁盘维护状态目录无效，禁止操作。请检查系统日志。','Invalid maintenance state directory; operations blocked. Check system log.'),
 'operation-failed':t('本机操作未完成，请重新检测。','Local operation incomplete; refresh.')
};
const err=v=>reason[v]||t('操作未确认成功，重新检测后再试。','Operation not confirmed; refresh before retry.');
const array=x=>Array.isArray(x)?x:[];
function note(v){return E('p',{class:'pg-disk-note'},v);}
async function noPending(){
 try{
  const r=await pendingRPC(),changes=r?.changes;
  if(!changes||typeof changes!=='object'||Object.values(changes).some(x=>!Array.isArray(x)||x.length))throw Error();
  return true;
 }catch(_){
  notify(t('请先处理待应用配置并保存/应用，再执行磁盘维护。','Resolve pending configuration and save/apply before disk maintenance.'));
  return false;
 }
}
function notify(s){ui.addNotification(null,E('p',{},s),'danger');}
function modal(title,children){ui.showModal(title,children);}
function actions(...nodes){return E('div',{class:'pg-disk-actions'},nodes);}
const cancel=()=>controls.button(t('取消','Cancel'),{onClick:()=>ui.hideModal()});
const fsLabels={ext4:'ext4 · Linux',exfat:'exFAT · Windows/macOS',fat32:'FAT32 · 兼容设备'};
const choose=(items,value)=>{
 const el=E('select',{class:'cbi-input-select'},items.map(([id,label])=>E('option',{value:id},label)));
 el.value=value;return el;
};
// The backend retains its durable last-job audit. The browser only keeps the
// ID of an operation it has actively followed across an ordinary page reload.
const JOB_KEY='ponwrt.usb.followed-job';
let memoryJob=null;
function rememberJob(id){
 memoryJob=id;try{sessionStorage.setItem(JOB_KEY,id);return true;}catch(_){return false;}
}
function followedJob(){try{return sessionStorage.getItem(JOB_KEY)||memoryJob;}catch(_){return memoryJob;}}
function forgetJob(){memoryJob=null;try{sessionStorage.removeItem(JOB_KEY);}catch(_){}}
function terminal(s){return ['succeeded','failed'].includes(s?.phase);}
function announceResult(s){
 const name=s.device||'USB';
 const title=s.action==='format'?t('格式化','Format'):t('分区调整','Partition layout');
 const message=name+' · '+title+' · '+(s.phase==='succeeded'?t('操作成功，已验证新的磁盘状态。','Succeeded; new disk state verified.'):t('操作失败：','Failed: ')+err(s.reason));
 ui.addNotification(null,E('p',{},message),s.phase==='succeeded'?'info':'danger');
}
function statusNode(s){
 const phase=s?.phase;
 // A terminal record is historical, not a persistent status banner. Unknown
 // remains visible because the backend continues to block unsafe operations.
 if(!phase||phase==='none'||terminal(s))return null;
 const active=['queued','working'].includes(phase);
 const operation=s.action==='format'?t('格式化','Format'):t('调整分区','Partition layout');
 const phrase=phase==='queued'?t('等待执行','Queued'):phase==='working'?(s.action==='format'?t('正在格式化','Formatting'):t('正在调整分区','Rebuilding partitions')):phase==='unknown'?t('结果不明','Outcome unknown'):t('状态未知','Unknown');
 return E('div',{class:'pg-disk-status',role:'status','aria-live':'polite'},[
  E('strong',{},[s.device||'USB',' · ',operation]),
  m.statusBadge(phrase,active?'unknown':'warn'),
  active?E('progress',{class:'pg-disk-progress','aria-label':operation+' · '+phrase}):null,
  active?note(phase==='queued'?t('正在准备任务，请勿拔插设备。','Preparing the job; do not unplug the device.'):t('请勿拔插设备。写入完成后将自动读取并验证结果。','Do not unplug the device. Results will be verified automatically after writing.')):null,
  s.reason?note(err(s.reason)):null,
  !active?controls.button(t('重新检测','Refresh'),{onClick:()=>location.reload()}):null
 ]);
}
function busy(s){return ['queued','working','unknown'].includes(s?.phase);}
async function load(){
 const [inventory,status,preview,apply]=await Promise.all([
  inspectRPC().catch(()=>null),statusRPC().catch(()=>null),
  access('ubus','ponwrt.disks','preview').catch(()=>false),access('ubus','ponwrt.disks','apply').catch(()=>false)]);
 return {inventory,status,write:preview===true&&apply===true&&m.writable()};
}
function completeJob(s,box){
 if(rememberJob(s.id)){
  // The new view re-reads disks, filesystem UUIDs and mount state before
  // displaying one completion notification. No stale terminal block remains.
  location.reload();
 }else{
  forgetJob();announceResult(s);
  // Storage denied: retain the terminal refresh action rather than losing
  // the only completion notification across an automatic navigation.
  box.replaceChildren(controls.button(t('重新检测','Refresh'),{onClick:()=>location.reload()}));
 }
}
function waitJob(id,box){
 let unknownChecks=0;
 const update=async()=>{
  const status=await statusRPC().catch(()=>null);
  if(!box.isConnected)return;
  if(status?.ok===true&&status.id===id){
   if(terminal(status)){completeJob(status,box);return;}
   box.replaceChildren(statusNode(status));
   if(status.phase==='unknown'&&++unknownChecks>=3)return;
   if(status.phase!=='unknown')unknownChecks=0;
  }else if(status?.ok===true&&status.phase==='unknown'){
   box.replaceChildren(statusNode(status));return;
  }
  window.setTimeout(update,1500);
 };
 window.setTimeout(update,850);
}
function confirmation(p,box){
 if(p?.ok!==true)return notify(err(p?.error));
 const confirm=E('input',{type:'text',class:'cbi-input-text',autocomplete:'off',spellcheck:'false',placeholder:p.confirm});
 const go=controls.button(t('确认并执行','Confirm and execute'),{kind:'danger',disabled:true,onClick:async()=>{
  if(go.disabled||confirm.value!==p.confirm)return;
  go.disabled=true;
  try{
   if(!await noPending()){go.disabled=false;return;}
   const r=await applyRPC(p.token,confirm.value);confirm.value='';
   if(r?.ok!==true){notify(err(r?.error));return;}
   ui.hideModal();
   box.parentElement?.querySelectorAll('.pg-disk-card button').forEach(b=>b.disabled=true);
   rememberJob(r.job);
   box.replaceChildren(statusNode({phase:'queued',device:p.device,action:p.new_filesystem?'format':'layout'}));
   waitJob(r.job,box);
  }catch(_){notify(t('请求状态未知，请先重新检测。','Request outcome unknown; refresh before retry.'));}
 }});
 confirm.addEventListener('input',()=>go.disabled=confirm.value!==p.confirm);
 const info=E('div',{class:'pg-disk-confirm-info'},[
  m.metric(t('目标设备','Target'),p.device),m.metric(t('型号','Model'),p.model||'—'),m.metric(t('容量','Capacity'),size(p.size)),
  m.metric(t('硬件路径 / 设备号','USB path / device ID'),(p.port||'—')+' · '+(p.identity||'—'))]);
 const layout=array(p.new_layout);
 modal(t('不可撤销的磁盘操作','Irreversible disk operation'),[
  E('p',{class:'pg-disk-danger'},t('此操作会使目标中的数据不可访问。请确认备份完整。操作期间不要拔盘、挂载或启动文件共享。','This operation makes data on the target inaccessible. Confirm your backup. Never unplug, mount or start sharing during maintenance.')),
  info,
  p.new_filesystem?note(t('格式化为：','Format as: ')+fsLabels[p.new_filesystem]):note(t('重新创建分区表：','Recreate partition table: ')+(p.new_scheme==='gpt'?'GPT':'MBR')),
  layout.length?E('div',{class:'pg-disk-preview'},layout.map((x,i)=>E('div',{},['#'+(i+1),m.statusBadge(fsLabels[x.filesystem]||x.filesystem),E('strong',{},size(x.bytes))]))):null,
  !p.new_filesystem&&!layout.length?note(t('此方案清空全部分区，只保留空分区表。','This plan removes every partition, leaving an empty table.')):null,
  !p.new_filesystem?note(t('重新分区不保留旧分区数据，也不会自动格式化。完成后在分区卡中另行选择文件系统。','Repartitioning does not preserve data and does not auto-format; choose a filesystem afterward.')):null,
  controls.field(t('输入以下文字确认','Type this exact phrase to confirm')+'：'+p.confirm,confirm,{hint:t('预览仅 120 秒有效；执行前将再次确认设备身份与当前分区。','Preview expires in 120 seconds; device identity and current partitions are rechecked before execution.')}),
  actions(cancel(),go)
 ]);
}
function format(d,part,box){
 const options=Object.entries(fsLabels).filter(([k])=>d.formats?.[k]===true);
 if(!options.length)return notify(err('tool'));
 const fs=choose(options,options[0][0]);
 const go=controls.button(t('预览格式化','Preview format'),{kind:'danger',onClick:async()=>{
  if(go.disabled)return;go.disabled=true;
  try{if(!await noPending())return;const p=await previewRPC(part.device,'format',fs.value,'','');if(p?.ok){ui.hideModal();confirmation(p,box);}else notify(err(p?.error));}catch(_){notify(err('operation-failed'));}finally{go.disabled=false;}
 }});
 modal(t('格式化分区','Format partition'),[
  m.metric(t('目标设备','Target'),part.device+' · '+size(part.size)),
  note(t('格式化会清除该分区原有文件系统与数据；只计划写入选定分区，请先备份。','Formatting destroys the selected partition filesystem and data. Only the selected partition is planned for writes; back up first.')),
  controls.field(t('文件系统','Filesystem'),fs),actions(cancel(),go)
 ]);
}
function layout(d,box){
 const scheme=choose([['gpt','GPT'],['dos','MBR']],d.scheme==='dos'?'dos':'gpt');
 const max=Math.floor(d.bytes/mib)-2;
 const rows=array(d.partitions).map(p=>({size:Math.max(16,Math.floor(p.size/mib)),fs:p.filesystem==='vfat'?'fat32':p.filesystem==='exfat'?'exfat':'ext4'}));
 if(!rows.length)rows.push({size:Math.max(16,max),fs:'ext4'});
 const editor=E('div',{class:'pg-disk-layout-editor'}),summary=E('p',{class:'pg-disk-note'});
 const add=controls.button(t('添加分区','Add partition'),{kind:'add',onClick:()=>{
  const used=rows.reduce((a,r)=>a+Number(r.size||0),0);rows.push({size:Math.max(16,max-used),fs:'ext4'});render();
 }});
 const go=controls.button(t('预览分区布局','Preview layout'),{kind:'danger',onClick:async()=>{
  if(go.disabled)return;go.disabled=true;
  try{
   if(!await noPending())return;
   const p=await previewRPC(d.device,'layout','',scheme.value,rows.map(r=>r.size+':'+r.fs).join(','));
   if(p?.ok){ui.hideModal();confirmation(p,box);}else notify(err(p?.error));
  }catch(_){notify(err('operation-failed'));}finally{validate();}
 }});
 function validate(){
  const used=rows.reduce((a,r)=>a+Number(r.size||0),0),limit=scheme.value==='dos'?4:16;
  const ok=rows.length<=limit&&rows.every(r=>Number.isSafeInteger(+r.size)&&+r.size>=(r.fs==='fat32'?64:16))&&used<=max&&(scheme.value!=='dos'||d.bytes/d.logical<=4294967295);
  summary.textContent=t('拟分配：','Planned: ')+size(used*mib)+' / '+size(max*mib)+' · '+t('未分配：','Unallocated: ')+size(Math.max(0,max-used)*mib);
  go.disabled=!ok;add.disabled=rows.length>=limit||max-used<16;
 }
 function render(){
  editor.replaceChildren(...rows.map((r,i)=>{
   const n=E('input',{type:'number',class:'cbi-input-text',min:16,max:String(max),step:1,value:String(r.size),'aria-label':t('分区大小 MiB','Partition size MiB')+' '+(i+1)});
   n.addEventListener('input',()=>{r.size=n.value;validate();});
   const fs=choose(Object.entries(fsLabels),r.fs);fs.addEventListener('change',()=>{r.fs=fs.value;validate();});
   return E('div',{class:'pg-disk-layout-row'},[E('strong',{},'#'+(i+1)),controls.field(t('容量 MiB','Size MiB'),n),controls.field(t('预期用途','Intended use'),fs),
    controls.button(t('删除','Remove'),{kind:'danger',delete:true,onClick:()=>{rows.splice(i,1);render();}})]);
  }));validate();
 }
 scheme.addEventListener('change',validate);render();
 modal(t('调整磁盘分区','Rebuild partitions'),[
  m.metric(t('物理磁盘','Physical disk'),d.device+' · '+size(d.bytes)),
  E('p',{class:'pg-disk-danger'},t('此处只支持明确破坏性重建：添加、删除或修改拟定分区容量。不会无损移动已有文件或缩扩文件系统。','Destructive rebuild only: add, remove or change proposed sizes. No in-place filesystem move or resize.')),
  controls.field(t('分区表类型','Partition table type'),scheme),editor,summary,actions(add),actions(cancel(),go)
 ]);
}
function partitionCard(d,can,jobBox,storageData,storage,visible){
 const parts=array(d.partitions).filter(p=>partPath(p?.device)&&Number.isSafeInteger(p.start)&&Number.isSafeInteger(p.size)&&p.start>=0&&p.size>0&&p.start+p.size<=d.bytes);
 const noGeom=parts.length!==array(d.partitions).length;
 const ribbon=E('div',{class:'pg-disk-ribbon','aria-label':t('真实分区容量分布','Actual partition allocation')});
 if(parts.length)parts.forEach((p,i)=>ribbon.append(E('span',{class:'pg-disk-segment','data-part':String(i%3),style:'left:'+100*p.start/d.bytes+'%;width:'+100*p.size/d.bytes+'%',title:p.device+' · '+size(p.size)})));
 const used=parts.reduce((v,p)=>v+p.size,0);
 const disk=storageData.devices.find(x=>x.dev===d.device), partData=parts.map(p=>storageData.devices.find(x=>x.dev===p.device));
 const other=storageData.devices.filter(x=>x.dev.startsWith(d.device)&&/^\d+$/.test(x.dev.slice(d.device.length))&&!parts.some(p=>p.device===x.dev));
 // Match both read-only inventory and maintenance geometry. A stale snapshot,
 // unknown filesystem, unsupported topology or missing proof is never a write enable.
 const coherent=!!disk&&disk.size===d.bytes&&disk.usb_port===d.port&&disk.readonly===false&&
   partData.every((x,i)=>x&&x.size===parts[i].size&&x.usb_port===d.port&&x.readonly===false)&&!other.length;
 const blocked=d.blocked?err(d.blocked):noGeom?err('geometry-unavailable'):!coherent?t('设备扫描与维护信息不一致，请重新检测。','Inventory and maintenance geometry disagree; refresh.'):null;
 const formatTool=Object.values(d.formats||{}).some(x=>x===true);
 const allowed=can&&!blocked;
 visible.add(d.device);for(const p of parts)visible.add(p.device);for(const x of other)visible.add(x.dev);
 const diskDetails=disk?storage.deviceDetails(storageData,disk):null;
 return E('article',{class:'pg-disk-card'},[
  E('div',{class:'pg-disk-head'},[E('div',{},[m.taskTitle('usb',d.model||d.device),E('small',{},d.device+' · USB '+(d.port||'—')+' · '+size(d.bytes))]),m.statusBadge(d.scheme==='gpt'?'GPT':d.scheme==='dos'?'MBR':d.scheme==='none'?t('无分区表','No table'):t('未知','Unknown'))]),
  diskDetails&&(!parts.length||disk.mounts.length||disk.fs)?E('div',{class:'pg-disk-part-info'},[diskDetails.status,...diskDetails.details]):null,
  !noGeom&&d.scheme?ribbon:null,
  !noGeom&&d.scheme?note(t('分区合计：','Partition total: ')+size(used)+' · '+t('未分配：','Unallocated: ')+size(d.bytes-used)):null,
  blocked?note(blocked):null,
  !formatTool?note(err('tool')):null,
  ...parts.map((p,i)=>{
   const meta=partData[i],details=meta?storage.deviceDetails(storageData,meta):null;
   const format=controls.button(t('格式化…','Format…'),{kind:'secondary',disabled:!allowed||!formatTool,onClick:()=>formatPartition(d,p,jobBox)});
   return E('div',{class:'pg-storage-device pg-disk-part'},[
    E('div',{class:'pg-disk-part-top'},[E('div',{},[E('strong',{},p.device),E('small',{},(p.filesystem||t('未识别文件系统','Unknown filesystem'))+' · '+size(p.size))]),details?.status||m.statusBadge(t('状态未知','Status unknown')),format]),
    details?E('div',{class:'pg-disk-part-info'},details.details):p.label?E('small',{},p.label):null
   ]);
  }),
  ...other.map(x=>storage.deviceRow(storageData,x)),
  actions(controls.button(t('调整分区…','Rebuild partitions…'),{kind:'secondary',disabled:!allowed,onClick:()=>layout(d,jobBox)}))
 ]);
}
// Keep the selected filesystem plan separate from the button variable.
const formatPartition=format;
function panel(data,storageData,storage){
 const job=data?.status;
 const box=E('div',{class:'pg-disk-job'},[statusNode(job)]);
 if(job?.id&&busy(job)&&job.phase!=='unknown'){
  rememberJob(job.id);waitJob(job.id,box);
 }else if(job?.ok===true&&terminal(job)&&job.id===followedJob()){
  forgetJob();window.setTimeout(()=>{if(box.isConnected)announceResult(job);},0);
 }else if(job?.ok===true&&job.phase==='none')forgetJob();
 const complete=storageData.info?.complete&&storageData.info?.mounts_complete&&!!storageData.blocks;
 const can=data?.write&&data?.status?.ok===true&&!busy(data.status)&&complete;
 const disks=array(data?.inventory?.disks).filter(d=>diskPath(d.device)&&Number.isSafeInteger(d.bytes)&&d.bytes>0);
 const nodes=[box],visible=new Set();
 if(!data?.write)nodes.push(note(t('当前会话没有磁盘维护写入权限；仅显示状态。','Disk maintenance is read-only for this session.')));
 if(data?.status?.ok!==true)nodes.push(note(t('无法读取磁盘维护任务状态：','Maintenance status unavailable: ')+err(data?.status?.error)));
 else if(busy(data.status))nodes.push(note(err('busy')));
 if(!complete)nodes.push(note(t('设备扫描、挂载信息或文件系统探测不完整；暂不允许维护。','Device scan, mounts or filesystem probe incomplete; maintenance blocked.')));
 if(data?.inventory?.ok!==true)nodes.push(note(t('磁盘几何信息不可用；只读设备列表依然保留，不提供破坏性操作。','Disk geometry unavailable; read-only inventory remains, destructive operations disabled.')));
 const cards=disks.map(d=>partitionCard(d,can,box,storageData,storage,visible));
 // Fallback is read-only with respect to destructive actions; preserve UUID/
 // mounted information and independently proven unmount actions. Group only
 // kernel sdX partitions with their corresponding physical disk name.
 const groups=new Map();
 for(const d of storageData.devices.filter(x=>!visible.has(x.dev))){
  const key=d.dev.match(/^\/dev\/sd[a-z]+/)?.[0]||d.dev;
  if(!groups.has(key))groups.set(key,[]);groups.get(key).push(d);
 }
 for(const [key,rows] of groups){
  const physical=rows.find(x=>x.dev===key),children=rows.filter(x=>x!==physical);
  const ds=physical?storage.deviceDetails(storageData,physical):null;
  cards.push(E('article',{class:'pg-disk-card'},[
   E('div',{class:'pg-disk-head'},[E('div',{},[m.taskTitle('usb',key),physical?E('small',{},ds.info):null]),ds?.status||m.statusBadge(t('仅查看','Read-only'))]),
   note(t('磁盘身份或维护条件尚未核验。请先检查识别及挂载状态。','Disk identity or maintenance conditions are unverified. Check the inventory and mounts first.')),
   physical?E('div',{class:'pg-disk-part-info'},ds.details):null,...children.map(x=>storage.deviceRow(storageData,x))
  ]));
 }
 if(!cards.length)nodes.push(note(complete?t('尚未检测到 USB 块设备。','No USB block devices detected.'):t('扫描不完整，无法确认没有设备。','Scan incomplete; device absence cannot be confirmed.')));
 else nodes.push(E('div',{class:'pg-disk-card-grid'},cards));
 return m.card(m.taskTitle('usb',t('USB 磁盘与分区','USB disks and partitions')),t('文件系统、实际挂载状态及维护操作。格式化与重新分区均需要预览和输入确认。','Filesystem, actual mounts and maintenance. Formatting and repartitioning require preview and typed confirmation.'),[E('div',{class:'pg-disk-panel'},nodes)]);
}
return baseclass.extend({load,panel});
