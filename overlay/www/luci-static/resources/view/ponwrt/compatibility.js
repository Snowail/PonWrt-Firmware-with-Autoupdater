'use strict';
'require view';
'require ui';
'require rpc';
'require ponwrt.maintenance as m';
const {tr:t,el,button,card,header,layout,nav,authorizedAction,actions,metric}=m;
const inventory=rpc.declare({object:'ponwrt.ui',method:'inventory',reject:true});
const allowedPath=/^admin\/(?:[a-zA-Z0-9_.-]+\/)*[a-zA-Z0-9_.-]+$/;
const viewPath=/^[a-zA-Z0-9_][a-zA-Z0-9_.\/-]*$/;
function safeRoute(path){return typeof path==='string'&&path.length<256&&allowedPath.test(path)&&path.split('/').every(s=>s!=='.'&&s!=='..');}
function entries(tree){
 const result=[];
 function visit(n,path){
  if(!n?.satisfied||!safeRoute(path)||path==='admin/system/compatibility'||path.startsWith('admin/logout'))return;
  if(n.title&&n.action?.type==='view'&&typeof n.action.path==='string')result.push([path,n]);
  else if(n.title&&['cbi','form','template','call','function'].includes(n.action?.type))result.push([path,n]);
  for(const [k,v] of Object.entries(n.children||{}))visit(v,path+'/'+k);
 }
 for(const [k,v] of Object.entries(tree?.children?.admin?.children||{}))visit(v,'admin/'+k);
 return result;
}
function assess(path,n,first){
 const a=n?.action,b=first.get(path);
 if(b&&b.kind===a?.type&&b.path===a?.path&&typeof b.owner==='string')
   return {allow:true,builtin:true,kind:t('固件内置入口（定义匹配）','Firmware-integrated route (definition matches)')};
 // Syntax/engine check only, not proof the runtime app conforms to Graphite UI.
 if(a?.type==='view'&&viewPath.test(a.path)&&!a.path.split('/').some(s=>s==='.'||s==='..'||!s))
   return {allow:true,builtin:false,kind:t('原生 JS 界面，尚未验证','Native JS view, unverified')};
 if(a?.type==='template'||a?.type==='cbi'||a?.type==='form'||a?.type==='call'&&a.module==='luci.dispatcher'&&['invoke_cbi_action','invoke_form_action'].includes(a.function))
  return {allow:true,builtin:false,kind:t('传统 LuCI 界面 · 专业模式','Legacy LuCI page · Professional mode')};
 return {allow:false,builtin:false,kind:t('非页面入口，请通过所属应用使用','Non-page action; use its application')};
}
function packageAssessment(p){
 if(p.luaController)
  return {kind:t('包含传统 Lua 控制器 · 专业模式','Legacy Lua controller · Professional mode'),warning:true};
 if(p.nativeCBI||p.legacyTemplate||p.legacyRoutes>0||p.pluginProvider)
  return {kind:t('旧版 LuCI 扩展，兼容性待验证','Legacy LuCI extension; compatibility pending'),warning:true};
 if(p.jsRoutes>0&&p.jsFiles&&p.invalidMenus===0)
  return {kind:t('声明原生 JS 页面，尚未验证','Declares native JS pages; unverified'),warning:false};
 return {kind:t('未检测到完整 JS 页面声明或清单读取异常','No complete JS declaration detected, or unreadable metadata'),warning:true};
}
return view.extend({
 load(){return Promise.all([ui.menu.load(),inventory().catch(()=>null)]);},
 render([tree,info]){
  const target=new URLSearchParams(location.search).get('route');
  const pkg=authorizedAction(tree,t('管理软件包','Manage packages'),'admin/system/package-manager','box',true);
  const n=safeRoute(target)?nav(tree,target):null;
  const first=new Map(info?.ok&&Array.isArray(info.firstParty)?info.firstParty.filter(x=>safeRoute(x.route)).map(x=>[x.route,x]):[]);
  const msg=t('查看已安装 APK 和 LuCI 授权入口；传统和现代扩展均可在专业模式打开。','Inspect installed APKs and authorized LuCI routes; modern and legacy pages are available in Professional mode.');
  const unavailable=info?.ok
   ?info.partial?t('扩展扫描尚未完成，请刷新查看完整列表。','Scan reached a bound or some declarations were unreadable; results are partial.')
    :!info.romAvailable?t('固件内置菜单读取失败，请刷新后检查。','Built-in menu information could not be read. Refresh to check.'):''
   :t('软件包列表读取失败，请刷新页面。','Package list could not be read. Refresh the page.');
  let detail;
  if(target){
    if(!n)detail=card(t('无法访问该页面','Page not available'),t('页面不存在或当前会话没有访问权限。','This route is missing or not authorized for this session.'),[]);
    else{
     const a=assess(target,n,first);
     const open=button(a.builtin?t('打开内置功能','Open built-in feature'):t('我了解风险，打开已安装扩展','I understand; open the installed extension'),()=>{if(!safeRoute(target)||!nav(tree,target)||!assess(target,nav(tree,target),first).allow)return;location.href=L.url(...target.split('/'));},true,!a.allow);
     detail=card(_(String(n.title||target)),a.kind,[el('p',{},target),
      el('p',{},a.builtin?t('该路由声明与当前固件内置定义相符；可按原权限访问。','The declaration matches the built-in firmware definition; original permissions apply.'):
       a.allow?t('打开已安装的传统 LuCI 扩展前，请确认来源可信。若遇界面问题，请检查扩展版本。','Open installed legacy LuCI extensions from trusted sources. If the interface has problems, check the extension version.'):
       t('请使用兼容版本或在软件包页面管理。此检查没有执行该旧版入口。','Use a compatible version or manage it in the package manager. This check has not executed the legacy entry.')),
      open,pkg?pkg.cloneNode(true):null]);
    }
  }else{
   const apps=info?.ok&&Array.isArray(info.apps)?info.apps:[];
   const list=el('div',{class:'pg-maint-compat'}),filter=el('input',{type:'search','aria-label':t('筛选已授权页面','Filter authorized pages'),placeholder:t('名称或路径','Name or route')});
   const all=entries(tree).sort(([a],[b])=>a.localeCompare(b)),builtins=all.filter(([p,n])=>assess(p,n,first).builtin),unknown=all.filter(([p,n])=>!assess(p,n,first).builtin);
   function draw(){
    const q=filter.value.toLowerCase();
    list.replaceChildren(...unknown.filter(([p,n])=>!q||(p+' '+n.title).toLowerCase().includes(q)).map(([p,n])=>el('div',{class:'pg-maint-key'},
      el('div',{},el('b',{},_(String(n.title))),el('small',{class:'pg-maint-sub'},assess(p,n,first).kind),el('code',{},p)),
      el('a',{class:'btn',href:L.url('admin/system/compatibility')+'?route='+encodeURIComponent(p)},t('检查入口','Review')))));
    if(!list.children.length)list.append(el('p',{class:'pg-muted'},t('暂无待验证的扩展入口。','No matching unverified routes.')));
   }
   filter.addEventListener('input',draw);draw();
   const rows=apps.map(p=>{
     const a=packageAssessment(p),name=String(p.name||''),valid=/^luci-app-[A-Za-z0-9_.+~-]{1,117}$/.test(name);
     return el('div',{class:'pg-maint-key'},el('div',{},el('b',{},name),el('small',{class:'pg-maint-sub'},String(p.version||'')+' · '+a.kind),
       a.warning?el('p',{},t('若菜单中缺少应用，请检查其版本或重新安装兼容的软件包。','If an application is missing from the menu, check its version or install a compatible package.')):null),
       pkg&&valid?el('a',{class:'btn',href:L.url('admin/system/package-manager')+'?query='+encodeURIComponent(name)},t('管理此软件包','Manage package')):null);
   });
   const builtinDetails=el('details',{},el('summary',{},t('查看已集成的授权入口','View authorized built-in routes')+' ('+builtins.length+')'),
    ...builtins.map(([p,n])=>el('div',{class:'pg-maint-key'},el('div',{},el('b',{},_(String(n.title))),el('code',{},p)),el('a',{class:'btn',href:L.url(...p.split('/'))},t('打开','Open')))));
   detail=[
     card(t('安装清单','Installed packages'),t('查看已安装的 LuCI 扩展及兼容状态，包括旧版和无菜单的应用。','View installed LuCI extensions and compatibility status, including legacy apps without a menu entry.'),
      [el('div',{class:'pg-maint-metrics'},metric(t('已安装扩展','Installed extensions'),info?.ok?String(apps.length):'—'),metric(t('需要检查','Needs review'),info?.ok?String(apps.filter(p=>packageAssessment(p).warning).length):'—')),
       ...rows,!rows.length&&info?.ok?el('p',{class:'pg-muted'},t('未发现已安装第三方 LuCI 应用。','No installed third-party LuCI apps found.')):null]),
     card(t('待验证的传统 LuCI 扩展','Unverified or legacy authorized routes'),t('检查现代 JS 与传统 LuCI 页面；实际功能仍由软件包提供。','Review modern JS and traditional LuCI pages; functionality is provided by the installed package.'),[filter,list]),
     card(t('固件内置入口','Firmware-integrated routes'),t('核对固件内置菜单与已安装软件包版本。','Compare the built-in menu with installed package versions.'),[builtinDetails])
   ];
  }
  return layout(header(t('扩展界面兼容性','Extension UI compatibility'),msg,actions(pkg)),unavailable?card(t('核验状态','Verification status'),unavailable,[]):null,...(Array.isArray(detail)?detail:[detail]));
 },handleSave:null,handleSaveApply:null,handleReset:null
});
