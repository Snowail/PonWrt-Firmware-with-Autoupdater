// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require rpc';
'require fs';
'require uci';
'require form';
'require ui';
'require ponwrt.maintenance as m';
'require ponwrt.controls as controls';

const callInventory=rpc.declare({object:'ponwrt.storage',method:'inventory',expect:{'':{}},reject:true});
const callBlock=rpc.declare({object:'luci',method:'getBlockDevices',expect:{'':{}},reject:true});
const callMounts=rpc.declare({object:'luci',method:'getMountPoints',expect:{'':{}},reject:true});
const t=m.tr, safeTarget=x=>typeof x==='string'&&/^\/mnt\/[A-Za-z0-9][A-Za-z0-9._-]{0,47}$/.test(x);
const safeUUID=x=>typeof x==='string'&&/^[0-9A-Fa-f][0-9A-Fa-f-]{2,62}[0-9A-Fa-f]$/.test(x);
const id=x=>String(x||'').toLowerCase();
const safeNode=x=>typeof x==='string'&&/^\/dev\/[\w][\w.-]{0,63}$/.test(x);
const array=x=>Array.isArray(x)?x:[];
const object=x=>x&&typeof x==='object'&&!Array.isArray(x)?x:null;
function bytes(n){return Number.isSafeInteger(n)&&n>=0?'%1024.2mB'.format(n):'—';}
function value(v){return v===null||v===undefined||v===''?'—':String(v);}
function inventory(d) {
 // jsonc represents an empty Lua array as {} on some builds.
 if(d?.ok!==true||(!Array.isArray(d.devices)&&!(object(d.devices)&&!Object.keys(d.devices).length)))return null;
 const list=array(d.devices).filter(x=>safeNode(x?.dev)&&/^\d+:\d+$/.test(x.identity||'')&&
   (Array.isArray(x.mounts)||(object(x.mounts)&&!Object.keys(x.mounts).length))&&
   array(x.mounts).every(v=>typeof v?.target==='string'&&typeof v.root==='string'&&typeof v.fstype==='string'));
 if(list.length!==array(d.devices).length)return null;
 const targets=array(d.targets).filter(x=>typeof x?.target==='string'&&/^\d+:\d+$/.test(x.identity||''));
 const targetsValid=(Array.isArray(d.targets)||object(d.targets)&&!Object.keys(d.targets).length)&&targets.length===array(d.targets).length;
 return {...d,mounts_complete:d.mounts_complete===true&&!!targetsValid,targets,devices:list.map(x=>({...x,mounts:array(x.mounts)}))};
}
function normalize(info,blocks,mounts){
 const b=object(blocks);
 const all=b?Object.values(b).filter(x=>safeNode(x?.dev)):[];
 const count=Object.create(null);
 for(const x of all)if(safeUUID(x.uuid))count[id(x.uuid)]=(count[id(x.uuid)]||0)+1;
 return array(info?.devices).map(d=>{
  const meta=all.find(x=>x.dev===d.dev)||{};
  // FUSE or a stacked mount can have a different mountinfo device number.
  // If native LuCI explicitly reports this node/unique UUID as the source,
  // show the actual report but never assume kernel identity for an action.
  const reported=array(mounts).filter(v=>{
    if(typeof v?.mount!=='string'||typeof v.device!=='string')return false;
    return v.device===d.dev||safeUUID(meta.uuid)&&count[id(meta.uuid)]===1&&id(v.device)===id('/dev/disk/by-uuid/'+meta.uuid);
  }).filter(v=>!d.mounts.some(x=>x.target===v.mount)).map(v=>({
    target:v.mount,root:null,fstype:typeof v.type==='string'?v.type:meta.type||'',reportedOnly:true
  }));
  const mounted=[...d.mounts,...reported];
  const protectedMount=mounted.some(x=>x.reportedOnly||!safeTarget(x.target)||x.root!=='/');
  const fsType=typeof meta.type==='string'&&/^[a-zA-Z0-9._+-]{1,32}$/.test(meta.type)?meta.type:null;
  const knownFS=['ext2','ext3','ext4','vfat','exfat','f2fs','ntfs','ntfs3','xfs','btrfs'].includes(fsType);
  const uniqueUUID=safeUUID(meta.uuid)&&count[id(meta.uuid)]===1;
  const eligible=info?.complete===true&&info?.mounts_complete===true&&b&&uniqueUUID&&
      knownFS&&!protectedMount&&d.readonly===false;
  return {...d,mounts:mounted,uuid:safeUUID(meta.uuid)?meta.uuid:null,label:String(meta.label||'').slice(0,160),
    fs:fsType,meta,eligible,protectedMount,uniqueUUID,duplicateUUID:safeUUID(meta.uuid)&&count[id(meta.uuid)]>1};
 });
}
function configured(device,section){
 // Follow native block(fstab) precedence: UUID, label, literal device. An
 // advanced alias/label or non-USB configuration is left untouched in Basic.
 if(section.uuid)return id(section.uuid)===id(device.uuid);
 if(section.label)return !!device.meta.label&&section.label===device.meta.label;
 return section.device===device.dev;
}
function fstabRows(){return [...uci.sections('fstab','mount'),...uci.sections('fstab','swap')];}
function duplicate(device,sid){return fstabRows().some(row=>row['.name']!==sid&&configured(device,row));}
function targetUsed(target,sid){return uci.sections('fstab','mount').some(row=>row['.name']!==sid&&row.target===target);}
function targetOccupied(target,device,info){
 return array(info?.targets).some(x=>x.target===target&&x.identity!==device.identity||
    x.target.startsWith(target+'/')||target.startsWith(x.target+'/'));
}
function eligibleRow(row,devices,info){
 if(!row||row['.type']!=='mount'||!safeTarget(row.target)||!safeUUID(row.uuid)||row.label||row.device||
     (row.options&&row.options!=='defaults')||row.is_rootfs==='1')return false;
 const d=devices.find(x=>id(x.uuid)===id(row.uuid));
 return !!d?.eligible&&(!row.fstype||row.fstype==='auto'||row.fstype===d.fs)&&!duplicate(d,row['.name'])&&!targetUsed(row.target,row['.name'])&&!targetOccupied(row.target,d,info);
}
async function load(){
 const [raw,blocks,mounts,loaded]=await Promise.all([
  callInventory().catch(()=>null),callBlock().catch(()=>null),callMounts().then(x=>Array.isArray(x?.result)?x.result:null).catch(()=>null),
  uci.load('fstab').then(()=>true).catch(()=>false)
 ]);
 const info=inventory(raw);
 return {info,blocks,mounts:Array.isArray(mounts)?mounts:null,loaded,devices:normalize(info,blocks,mounts)};
}
async function unmount(device,entry){
 if(!m.writable()||!device.uniqueUUID||!safeTarget(entry.target)||entry.root!=='/'||device.protectedMount)throw new Error(t('此挂载点不能在普通模式卸载。','This mount cannot be unmounted in Basic mode.'));
 const [raw,blocks]=await Promise.all([callInventory(),callBlock()]);
 const info=inventory(raw);
 // A hot-plugged replacement can reuse /dev/sdX and the same major:minor.
 // Recheck the unique filesystem UUID as well as the live kernel mount.
 const d=normalize(info,blocks,[]).find(x=>x.dev===device.dev&&x.identity===device.identity&&x.uniqueUUID&&id(x.uuid)===id(device.uuid));
 // Fresh kernel proof, not stale browser data; refuse nested/bind/system
 // targets and multiple aliases. Native umount is never forced.
 if(!info?.complete||!info?.mounts_complete||!d||d.mounts.length!==1||d.mounts[0].target!==entry.target||d.mounts[0].root!=='/'||targetOccupied(entry.target,d,info))
  throw new Error(t('设备或挂载状态已变化，请重新检测。','Device or mount state changed; refresh.'));
 const res=await fs.exec('/bin/umount',[entry.target]);
 if(res?.code!==0)throw new Error(t('卸载失败，可能仍在使用。','Unmount failed; the device may be busy.'));
 m.success(t('已请求卸载，重新检测确认状态。','Unmount completed; refresh to confirm status.'));
 location.reload();
}
function deviceDetails(data,d){
  const mounted=d.mounts.length>0, known=data.info.mounts_complete===true;
  const status=m.statusBadge(mounted?t('已挂载','Mounted'):known?t('未挂载','Not mounted'):t('挂载状态未知','Mount status unknown'),mounted?'good':'unknown');
  const info=[d.partition?t('分区','Partition'):t('磁盘','Disk'),d.usb_port?'USB '+d.usb_port:null,bytes(d.size),d.readonly===true?t('只读','Read-only'):null,d.fs||t('文件系统未识别','Filesystem unrecognized')].filter(Boolean).join(' · ');
  const mounts=d.mounts.map(x=>{
   const usage=data.mounts?.find(v=>v.mount===x.target);
   const available=usage&&Number.isSafeInteger(usage.avail)?t(' 可用 ',' free ')+bytes(usage.avail)+' / '+bytes(usage.size):'';
   return E('div',{class:'pg-storage-mount'},[
    E('div',{},[E('strong',{},[value(x.target)]),E('small',{},[value(x.fstype)+(x.readonly?' · '+t('只读','Read-only'):'')+(x.reportedOnly?' · '+t('来源设备号未确认','Source identity unverified'):'')+available])]),
    m.writable()&&known&&data.info.complete&&d.uniqueUUID&&!d.protectedMount&&d.mounts.length===1&&safeTarget(x.target)&&x.root==='/'&&!targetOccupied(x.target,d,data.info)?
      m.button(t('卸载','Unmount'),()=>m.confirm(t('卸载此 USB 文件系统？','Unmount this USB filesystem?'),
        t('确认应用均已停止读写。不会强制卸载，也不会删除文件或格式化。','Ensure apps are no longer using it. No forced unmount, deletion or formatting.'),()=>unmount(d,x),t('卸载','Unmount'))):null
   ]);
  });
  return {status,info,details:[
   d.label?E('small',{},[t('卷标：','Label: ')+d.label]):null,
   d.uuid?E('small',{},['UUID: '+d.uuid+(d.duplicateUUID?' · '+t('重复，不可配置','Duplicate, not configurable'):'')]):null,
   d.protectedMount?E('p',{class:'pg-storage-note'},t('包含系统、绑定或非标准挂载；普通模式不修改。','System, bind or nonstandard mount; not managed in Basic.')):null,
   ...mounts]};
}
function deviceRow(data,d){
 const x=deviceDetails(data,d);
 return E('div',{class:'pg-storage-device'},[E('div',{class:'pg-storage-device-head'},[E('div',{},[E('strong',{},d.dev),E('small',{},x.info)]),x.status]),...x.details]);
}
// Keep native widget binding/parse/save; only render its Flag as an accessible
// Graphite slider. The grid's cloned modal option uses the same subclass.
const SwitchFlag=form.Flag.extend({renderWidget(section_id,option_index,cfgvalue){
 const wrapper=form.Flag.prototype.renderWidget.call(this,section_id,option_index,cfgvalue);
 controls.enhanceNative(wrapper,'input[type=checkbox]');
 const switch_=wrapper.querySelector('[role=switch]');
 if(switch_)switch_.setAttribute('aria-label',t('启用挂载规则','Enable mount rule'));
 return wrapper;
}});
function editor(data){
 if(!data.loaded||!data.info?.complete||!data.info.mounts_complete||!data.blocks)
  return Promise.resolve([E('p',{class:'pg-storage-empty'},t('挂载配置不可用；请重新检测。','Mount configuration unavailable; refresh.'))]);
 const devices=data.devices, proposed=()=>devices.find(d=>d.eligible&&!duplicate(d,null));
 const existing=()=>uci.sections('fstab','mount').some(row=>eligibleRow(row,devices,data.info));
 if(!existing()&&!proposed())return Promise.resolve([E('p',{class:'pg-storage-empty'},t('没有可安全管理的普通 USB 挂载规则。原有高级、离线或系统配置保留不变。','No safe simple USB mount rule is available. Advanced, offline and system settings remain unchanged.'))]);
 const map=new form.Map('fstab',null,null);
 const s=map.section(form.GridSection,'mount',t('数据盘挂载规则','Data disk mount rules'),t('按 UUID 绑定 USB 数据盘，使用 /mnt/ 下独立目录。新规则默认禁用。','Bind a USB filesystem by UUID under /mnt/. New rules are disabled by default.'));
 s.anonymous=true;s.modaltitle=t('USB 挂载规则','USB mount rule');
 // Existing standard entries remain editable and removable even when all
 // available USB filesystems are already configured.
 s.addremove=true;s.sortable=false;
 s.filter=sid=>eligibleRow(uci.get('fstab',sid),devices,data.info);
 s.renderSectionAdd=function(){
  if(!proposed()||map.readonly)return E('p',{class:'pg-storage-note'},t('没有可新建规则的唯一、已识别 USB 文件系统。','No additional uniquely identified USB filesystems are available.'));
  return form.GridSection.prototype.renderSectionAdd.apply(this,arguments);
 };
 s.handleAdd=function(){
  const d=proposed();if(!d||map.readonly||!m.writable())return Promise.resolve();
  const prefix='/mnt/usb-'+d.dev.split('/').pop().slice(0,25);
  let target=prefix,idx=1;
  while((targetUsed(target,null)||targetOccupied(target,d,data.info))&&idx<100)target=prefix+'-'+idx++;
  if(targetUsed(target,null)||targetOccupied(target,d,data.info))return Promise.reject(new Error(t('没有可用挂载目录。','No unused mount directory.')));
  const sid=uci.add('fstab','mount');uci.set('fstab',sid,'uuid',d.uuid);uci.set('fstab',sid,'target',target);uci.set('fstab',sid,'enabled','0');
  map.addedSection=sid;
  return this.renderMoreOptionsModal(sid);
 };
 let o=s.option(form.DummyValue,'_device',t('设备','Device'));o.textvalue=sid=>{
  const d=devices.find(x=>id(x.uuid)===id(uci.get('fstab',sid,'uuid')));
  return E('span',{},[d?d.dev+' · '+d.fs:t('设备不存在','Device absent')]);
 };
 o=s.option(form.ListValue,'uuid','UUID');o.modalonly=true;o.rmempty=false;
 for(const d of devices.filter(x=>x.eligible))o.value(d.uuid,d.dev+' · '+d.uuid);
 o.validate=(sid,v)=>{
  const d=devices.find(x=>id(x.uuid)===id(v));
  return d?.eligible&&!duplicate(d,sid)||t('请选择唯一且未被其他规则使用的 USB 文件系统。','Select a unique, unused USB filesystem.');
 };
 o=s.option(form.Value,'target',t('挂载目录','Mount directory'));o.rmempty=false;
 o.validate=function(sid,v){
  const uuid=this.section.children.find(opt=>opt.option==='uuid')?.formvalue(sid)||uci.get('fstab',sid,'uuid');
  const d=devices.find(x=>id(x.uuid)===id(uuid));
  return safeTarget(v)&&d?.eligible&&!targetUsed(v,sid)&&!targetOccupied(v,d,data.info)||t('请输入未占用的 /mnt/ 独立目录，例如 /mnt/usb-data。','Use an unused directory under /mnt/, e.g. /mnt/usb-data.');
 };
 o=s.option(SwitchFlag,'enabled',t('启用','Enabled'));o.default='0';o.rmempty=false;
 o.description=t('启用并应用后，安全卸载、重新插入 USB 可按当前热插拔规则自动挂载；本页不会触发系统全局挂载。','Enable and apply, then safely unplug/reconnect for the current hotplug policy. This page never triggers system-wide mounting.');
 return map.render().then(node=>{
  node.classList.add('pg-basic-storage-map');
  const advanced=fstabRows().filter(row=>!eligibleRow(row,devices,data.info)).length;
  return [E('p',{class:'pg-storage-note'},t('此处仅管理安全、UUID 绑定的普通 USB 数据盘规则；不会格式化、创建 extroot 或修改全局自动挂载策略。','Only simple UUID-bound USB data-disk rules are managed here; no formatting, extroot or global automount changes.')),
    node,advanced?E('p',{class:'pg-storage-note'},advanced+t(' 条高级、离线或系统存储规则原样保留；可在专业模式管理。',' advanced, offline or system rules are preserved; manage in Professional mode.')):null];
 });
}
return baseclass.extend({load,deviceDetails,deviceRow,editor,inventory,normalize,safeTarget,eligibleRow});
