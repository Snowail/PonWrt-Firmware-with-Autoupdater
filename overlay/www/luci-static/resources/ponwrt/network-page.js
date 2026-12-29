'use strict';
'require baseclass';
'require ponwrt.page as page';
'require ponwrt.icons as icons';
'require ui';
'require dom';

const zh=/^zh/i.test(document.documentElement.lang||'');
function tr(z,e){return zh?z:_(e);}
function val(x){return x==null||x===''?'—':String(x);}
function labelValue(label,value){return E('div',{class:'pg-network-kv'},[E('dt',{},label),E('dd',{},value instanceof Node?value:document.createTextNode(val(value)))]);}
function facts(items){return E('dl',{class:'pg-network-facts'},items.map(x=>labelValue(x[0],x[1])));}
function badge(value,kind){return E('span',{class:'pg-state-chip','data-tone':kind==='ok'?'good':kind==='warn'?'warn':'neutral'},[E('i',{class:'pg-state-dot'}),val(value)]);}
function tile(icon,label,value,caption,tone){return E('div',{class:'pg-metric-tile pg-network-tile'},[icons.node(icon),E('div',{class:'pg-metric-content'},[E('span',{class:'pg-metric-label'},label),tone?badge(value,tone):E('strong',{class:'pg-metric-number'},val(value)),caption?E('small',{class:'pg-metric-foot'},caption):null])]);}
function summary(items){return E('div',{class:'pg-basic-summary'},items.map(x=>tile(...x)));}
function section(icon,title,description,children,actions){const card=page.card(title,description,children,actions),heading=card.querySelector('h3');if(heading){heading.classList.add('pg-network-section-title');heading.prepend(icons.node(icon));}return card;}
function icon(name){return icons.node(name);}
function action(route,label,primary){return page.action(label,L.url(...route.split('/')),null,primary);}
function routeLinks(items){
 const root=E('div',{class:'pg-toolbar-row'});
 Promise.resolve(ui.menu.load()).then(tree=>{for(const [route,label,primary,suffix] of items){let n=tree;for(const seg of route.split('/')){n=n?.children?.[seg];if(!n?.satisfied){n=null;break;}}if(!n)continue;root.append(page.action(label,L.url(...route.split('/'))+(suffix||''),null,primary));}}).catch(()=>{});
 return root;
}
function metric(label,v,caption){return E('div',{class:'pg-card pg-network-metric'},[E('span',{class:'pg-kicker'},label),E('strong',{class:'pg-metric'},val(v)),caption?E('small',{class:'pg-muted'},caption):null]);}
function button(label,fn,primary){return E('button',{class:primary?'btn cbi-button-action':'btn cbi-button',type:'button',click:fn},label);}
function styles(){return E('link',{rel:'stylesheet',href:L.resource('ponwrt/network.css')+'?v='+encodeURIComponent(L.env.resource_version||'2')});}
function readOnly(m){return !L.hasViewPermission()||m.readonly===true;}
// Uses the native form Map validation/UCI save path. No unchecked apply shortcut.
function controls(m){
 const apply=button(tr('保存并应用','Save & apply'),ui.createHandlerFn(null,()=>{if(readOnly(m))return;return m.save().then(()=>ui.changes.apply(true));}),true),
 save=button(tr('仅保存','Save only'),ui.createHandlerFn(null,()=>{if(!readOnly(m))return m.save();})),
 reset=button(tr('重置未保存内容','Reset unsaved fields'),ui.createHandlerFn(null,()=>{if(!readOnly(m))return m.reset();}));
 [apply,save,reset].forEach(x=>x.disabled=readOnly(m));return [reset,save,apply];
}
function formPage(title,subtitle,m,extra){
 return m.render().then(root=>E('div',{class:'pg-network-page'},[
  styles(),page.header(title,subtitle,controls(m)),extra||null,root,
  E('p',{class:'pg-muted'},tr('保存只暂存更改；应用时由原生事务确认和回滚保护。修改管理地址请保持有线连接。','Save stages changes; native confirmation and rollback protect Apply. Keep a wired management session when changing management addresses.'))
 ]));
}
return baseclass.extend({tr,val,facts,badge,metric,tile,summary,section,icon,action,routeLinks,button,styles,controls,formPage});
