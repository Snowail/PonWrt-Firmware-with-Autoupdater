'use strict';
'require view';
'require fs';
'require ui';
'require uci';
'require ponwrt.maintenance as m';
const {tr:t,el,card,header,layout,actions,authorizedAction}=m;
return view.extend({
 load(){return Promise.all([fs.list('/www'+L.resource('view/plugins')).then(list=>({list})).catch(e=>e.name==='NotFoundError'?{list:[]}:{error:e}),uci.load('luci_plugins').catch(()=>null),ui.menu.load()]);},
 render([d,_,tree]){
  const installed=Array.isArray(d.list)?d.list.filter(x=>x.type==='file'&&/^[A-Za-z0-9_.-]+\.js$/.test(x.name)):[];
  const current=uci.get('luci_plugins','global','enabled')==='1';
  const link=authorizedAction(tree,t('管理软件包','Manage packages'),'admin/system/package-manager','box',true);
  const results=installed.map(x=>el('div',{class:'pg-maint-key'},el('div',{},el('strong',{},x.name),el('small',{class:'pg-maint-sub'},t('检测到提供者文件，尚未验证兼容性','Provider file detected; compatibility unverified')))));
  return layout(header(t('插件提供者','Plugin providers'),t('仅查看实际安装的提供者，不通过执行插件代码判断兼容性。','Inspect installed providers without executing provider scripts to assess compatibility.'),actions(link)),
    card(t('实际安装','Actually installed'),d.error?t('读取失败，不能判断是否存在插件。','Read failed; provider presence is unknown.'):installed.length?t('现有全局配置：','Existing global setting: ')+(current?t('启用','Enabled'):t('禁用','Disabled')):t('没有检测到提供者。','No providers detected.'),results),
    installed.length?card(t('兼容性提示','Compatibility notice'),t('未知提供者不会自动载入配置界面。当前配置及已启用服务不会被这个检查页面修改；请使用兼容版本。','Unknown providers are not loaded automatically. This inspection does not modify prior configuration or enabled services; use a compatible version.'),[]):null);
 },handleSave:null,handleSaveApply:null,handleReset:null
});
