// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require ponwrt.maintenance as m';
'require ponwrt.storage as storage';
'require ponwrt.disks as disks';
const t=m.tr;
return view.extend({
 load:()=>Promise.all([storage.load(),disks.load()]),
 async render([data,maintenance]){
  const config=await storage.editor(data);
  if(!config.some(e=>e?.classList?.contains('cbi-map')))this.handleSave=this.handleSaveApply=this.handleReset=null;
  return m.layout(
   E('link',{rel:'stylesheet',href:L.resource('ponwrt/storage.css')+'?v='+encodeURIComponent(L.env.resource_version||'5')}),
   m.header(t('USB 存储','USB storage'),t('查看连接的 USB 磁盘、文件系统和实际挂载状态。','Inspect USB disks, filesystems and actual mount state.'),[m.button(t('重新检测','Refresh'),()=>location.reload())],t('USB 扩展','USB extensions')),
   disks.panel(maintenance,data,storage),
   m.card(m.taskTitle('settings',t('挂载配置','Mount configuration')),null,config),
   m.card(m.taskTitle('shield',t('安全提示','Safe use')),null,[
    E('p',{},t('先停止应用读写，再卸载和拔出设备。专业模式可管理完整 fstab、Swap、extroot 及显式挂载操作；普通模式仅在磁盘维护中允许明确二次确认的格式化/重新分区，不会自动格式化或全局自动挂载。','Stop applications before unmounting and disconnecting. Professional mode includes full fstab, swap, extroot and explicit mount operations; Basic mode formats/repartitions only through explicitly confirmed maintenance; never automatic formatting or global mounting.')),
    E('p',{},t('挂载需核对内核设备号及文件系统驱动；身份尚未核验的设备仅供查看。加密、RAID 或设备映射请使用专业模式。','Mounting requires a matching kernel device number and an available filesystem driver. Unmatched devices are view-only; use Professional mode for encryption, RAID and mapped devices.'))
   ])
  );
 }
});
