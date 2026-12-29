'use strict';
'require view';
'require ui';
'require ponwrt.maintenance as m';

return view.extend({
 load(){return ui.menu.load();},
 render(tree){
  const {tr:t,el:E2,card,header,layout,authorizedAction:link,actions}=m;
  const go=(name,path,icon,primary=false)=>link(tree,name,path,icon,primary);
  const group=(zh,en,dz,de,a)=>a.filter(Boolean).length?card(t(zh,en),t(dz,de),E2('div',{class:'pg-maint-controls'},...a.filter(Boolean))):null;
  return layout(header(t('管理与安全','Administration & security'),t('从设备登录保护、远程访问到可信软件源。只有当前会话有权限的功能才会显示。','Manage login security, remote access and trusted repositories. Only permitted tasks are shown.')),
   E2('div',{class:'pg-maint-grid'},...[
    group('登录凭据','Login credentials','设置本机登录密码及密码策略；不会显示现有密码。','Change the device password and its policy. Existing passwords are never displayed.',[
      go(t('修改密码','Change password'),'admin/system/admin/password','shield',true),go(t('密码策略','Password policy'),'admin/system/admin/pwpolicy','settings')]),
    group('远程管理','Remote management','管理 SSH 实例、监听范围和公钥，建议先验证新登录再关闭原登录方式。','Configure SSH listeners and authorized keys; verify new access before disabling existing access.',[
      go(t('SSH 公钥','SSH public keys'),'admin/system/admin/sshkeys','terminal',true),go(t('SSH 监听','SSH access'),'admin/system/admin/dropbear','network'),go(t('Web 访问','Web access'),'admin/system/admin/uhttpd','shield')]),
    group('信任与扩展','Trust and extensions','维护 APK 的公钥信任及已安装功能的界面兼容性。勿导入不明来源的密钥。','Maintain trusted repository keys and installed UI compatibility. Do not import unknown keys.',[
      go(t('软件源公钥','Repository keys'),'admin/system/admin/repokeys','shield'),go(t('软件包','Packages'),'admin/system/package-manager','box'),go(t('界面兼容性','UI compatibility'),'admin/system/compatibility','box')]),
    group('维护入口','Maintenance','检查日志或备份设备后再改变服务配置。','Review logs and create a backup before changing services.',[
      go(t('备份与更新','Backup & update'),'admin/system/flash','download'),go(t('系统日志','System logs'),'admin/status/logs','log')])
   ].filter(Boolean)));
 },handleSave:null,handleSaveApply:null,handleReset:null
});
