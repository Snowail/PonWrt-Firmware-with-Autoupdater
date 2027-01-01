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
    E('p',{},t('管理 USB 数据盘的挂载与分区。拔盘前请先停止应用读写并卸载；Swap、extroot 等高级配置可在专业模式管理。','Manage USB disk mounts and partitions. Stop applications and unmount before unplugging. Advanced swap and extroot settings are available in Professional mode.')),
    E('p',{},t('选择已识别且文件系统可用的 USB 分区；加密、RAID 等高级设备请在专业模式设置。','Choose a detected USB partition with an available filesystem. Use Professional mode for encryption, RAID and mapped devices.'))
   ])
  );
 }
});
