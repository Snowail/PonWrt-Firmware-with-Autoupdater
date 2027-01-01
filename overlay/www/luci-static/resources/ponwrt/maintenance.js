'use strict';
'require baseclass';
'require ui';
'require fs';
'require ponwrt.page as page';
'require ponwrt.controls as controls';
'require ponwrt.icons as icons';

const zh = /^zh/i.test(document.documentElement.lang||'');
function tr(a,b){return zh?a:_(b);}
function el(tag,attr,...children){return E(tag,attr,children);}
function text(s){return document.createTextNode(String(s??''));}
function writable(){return L.hasViewPermission()===true;}
function button(label,onClick,primary=false,disabled=false){
 const kind=typeof primary==='string'?primary:/^(添加|新增|Add\b)/i.test(label)?'add':/^(删除|移除|Delete\b|Remove\b)/i.test(label)?'danger':primary?'primary':'secondary';
 return controls.button(label,{kind,disabled,onClick:ui.createHandlerFn(null,onClick)});
}
function failure(e){ui.addNotification(null,el('p',{},tr('操作失败：','Operation failed: ')+String(e?.message??e)), 'danger');}
function success(s){ui.addNotification(null,el('p',{},s),'info');}
async function confirm(title,descr,action,label=tr('确认','Confirm')){
 return new Promise((resolve)=>{
  ui.showModal(title,[el('p',{},descr),el('div',{class:'right'},button(tr('取消','Cancel'),()=>{ui.hideModal();resolve(false);}),
   button(label,async()=>{ui.hideModal();try{await action();resolve(true);}catch(e){failure(e);resolve(false);}},true))]);
 });
}
function nav(tree,path){
 let n=tree;for(const p of path.split('/')){n=n?.children?.[p];if(!n||!n.satisfied)return null;}return n;
}
function authorizedAction(tree,label,path,icon,primary=false){
 return nav(tree,path)?page.action(label,L.url(...path.split('/')),icon,primary):null;
}
function actions(...a){return a.filter(Boolean);}
function header(t,d,a=[],k=tr('系统','System')){return page.header(t,d,a,k);}
function card(t,d,c,a=[]){return page.card(t,d,c,a);}
function taskTitle(icon,label){return el('span',{class:'pg-maint-title'},icons.node(icon),el('span',{},label));}
function statusBadge(label,tone='unknown'){return el('span',{class:'pg-state-chip','data-tone':['good','warn','bad','unknown'].includes(tone)?tone:'unknown'},el('i',{class:'pg-state-dot'}),el('span',{},label));}
function layout(...children){return el('div',{class:'pg-maintenance'},el('link',{rel:'stylesheet',href:L.resource('ponwrt/maintenance.css')+'?v='+encodeURIComponent(L.env.resource_version||'2')}),...children);}
async function read(path,absentValue=null){
 try{return await fs.read(path);}catch(e){if(e.name==='NotFoundError'&&absentValue!==null)return absentValue;throw e;}
}
async function compareWrite(path,previous,value,mode,missing=''){
 if(!writable())throw new Error(tr('当前会话没有写权限。','Your session is read-only.'));
 if(await read(path,missing)!==previous)throw new Error(tr('文件已被其他会话修改；请刷新后重试。','The file changed in another session; reload before saving.'));
 await fs.write(path,value,mode);
 if(await read(path)!==value)throw new Error(tr('写后读取验证失败。','Read-back verification failed.'));
}
function metric(label,value){return el('div',{class:'pg-maint-metric'},el('small',{},label),el('strong',{},value));}
function table(headers,rows){return el('table',{class:'table pg-maint-table'},el('thead',{},el('tr',{},...headers.map(t=>el('th',{scope:'col'},t)))),el('tbody',{},...rows));}
function display(v){return v==null||v===''?'—':String(v);}
return baseclass.extend({tr,el,text,writable,button,confirm,failure,success,nav,authorizedAction,actions,header,card,taskTitle,statusBadge,layout,read,compareWrite,metric,table,display});
