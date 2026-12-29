'use strict';
'require view';
'require rpc';
'require ui';
'require uci';
'require ponwrt.maintenance as m';
const {tr:t,el,button,confirm,card,taskTitle,statusBadge,header,layout,writable}=m;
const reboot=rpc.declare({object:'system',method:'reboot',reject:true});
return view.extend({
 load(){return uci.changes().then(changes=>({changes})).catch(error=>({error}));},
 render(d){
  const pending=Object.keys(d.changes||{}).length>0, warning=d.error?t('尚未确认未应用的配置。','Pending configuration status unknown.'):pending?t('有未应用配置，重启可能使其丢失。','Unapplied configuration may be lost.'):t('未发现待应用的配置。','No pending configuration was found.');
  return layout(header(t('重启设备','Reboot device'),t('重启不会恢复出厂设置，但会短时中断网络。','A reboot will not reset the device, but interrupts connectivity.')),
   card(taskTitle('power',t('确认重启','Confirm reboot')),warning,[el('p',{},statusBadge(d.error?t('配置状态未知','Configuration status unknown'):pending?t('待应用配置','Unapplied configuration'):t('没有待应用配置','No pending configuration'),d.error||pending?'warn':'unknown')),button(t('重新启动','Reboot'),()=>confirm(t('重新启动路由器？','Restart the router?'),warning+' '+t('确认后等待管理页面重新连通。','Wait for the management interface to reconnect.'),async()=>{
    const res=await reboot();if(res!==0&&res?.result!==0&&Object.keys(res||{}).length)throw new Error(t('重启请求未成功。','Reboot request failed.'));
    ui.showModal(t('正在重启…','Rebooting…'),[el('p',{class:'spinning'},t('等待设备重新连接。','Waiting for device reconnect.'))]);ui.awaitReconnect();
   }),true,!writable()||!!d.error)]));
 },handleSave:null,handleSaveApply:null,handleReset:null
});
