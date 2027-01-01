// Shared Graphite page primitives. Native LuCI form controls and handlers are
// not recreated; contextual actions are added only once after their own
// authorized route and heading have rendered.
'use strict';
'require baseclass';
'require ponwrt.icons as icons';

function isPro(){try{return localStorage.getItem('ponwrt.mode')==='pro';}catch(e){return false;}}
function action(label,href,icon,primary){
 const children=[E('span',{},label)];if(icon)children.unshift(icons.node(icon));
 return E('a',{'class':'btn pg-action'+(primary?' cbi-button-action':''),'href':href},children);
}
function asArray(value){return value==null?[]:Array.isArray(value)?value:[value];}
function header(title,subtitle,actions,eyebrow){
 const head=E('div',{'class':'pg-page-heading'},[]);
 if(eyebrow)head.append(E('div',{'class':'pg-kicker'},eyebrow));
 head.append(title?.nodeType===1?title:E('h2',{},title));
 if(subtitle)head.append(subtitle?.nodeType===1?subtitle:E('p',{'class':'pg-page-subtitle'},subtitle));
 const right=E('div',{'class':'pg-page-actions'},asArray(actions));
 return E('div',{'class':'pg-page-header'},[head,right]);
}
function card(title,description,children,actions){
 const h=E('div',{'class':'pg-section-head'},[
  E('div',{},[E('h3',{},title),description?E('p',{'class':'pg-section-descr'},description):null].filter(Boolean)),
  E('div',{'class':'pg-section-actions'},asArray(actions))]);
 return E('section',{'class':'pg-card pg-section'},[h,E('div',{'class':'pg-section-content'},asArray(children))]);
}
function decorateNative(view,config){
 if(!view)return false;
 // A custom Graphite view already owns the title; no duplicate wrappers.
 const previous=view.querySelector('.pg-page-header');
 if(previous){
  if(config?.action&&!previous.querySelector('[data-pg-contextual]')){
   const bar=previous.querySelector('.pg-page-actions');
   if(bar){const a=config.action();a.dataset.pgContextual='1';bar.append(a);}
  }
  return true;
 }
 // Native view roots are rendered asynchronously. Do not move the loading
 // placeholder, modal headings or a hidden tab's heading.
 const h=Array.from(view.querySelectorAll('h2,h1')).find(h=>!h.closest('.modal,[hidden]')&&h.textContent.trim());
 if(!h||!h.parentNode)return false;
 let subtitle=h.nextElementSibling;
 if(!subtitle||!subtitle.matches('.cbi-map-descr,.pg-page-subtitle'))subtitle=null;
 const where=h.parentNode, marker=document.createComment('PonWrt page title');
 where.insertBefore(marker,h);
 const a=config?.action?config.action():null;if(a)a.dataset.pgContextual='1';
 const wrap=header(h,subtitle,a?[a]:[],null);
 wrap.classList.add('pg-native-heading');
 where.insertBefore(wrap,marker);marker.remove();
 return true;
}
// Native polling stays functional; move its indicator into the current page
// header without changing LuCI's own handler or displaying a fourth global tool.
function mirrorPoll(heading){
 const source=document.getElementById('indicators'), bar=heading?.querySelector('.pg-page-actions');
 if(!source||!bar)return;
 let button=null;
 const refresh=()=>{
  const original=source.querySelector('[data-indicator="poll-status"]');
  if(!original){button?.remove();button=null;return;}
  if(!button){
   button=E('button',{'type':'button','class':'btn pg-action pg-page-poll',
    'click':()=>source.querySelector('[data-indicator="poll-status"]')?.click()},[icons.node('refresh'),E('span')]);
   bar.prepend(button);
  }
  const paused=original.getAttribute('data-style')==='inactive',zh=/^zh/i.test(document.documentElement.lang||'');
  // This control toggles native automatic polling (and the shared sidebar
  // sampler); it is not the task's explicit re-read/refresh action.
  const label=paused?(zh?'恢复自动刷新':'Resume auto-refresh'):(zh?'自动刷新':'Auto-refresh');
  const action=paused?label:(zh?'暂停自动刷新':'Pause auto-refresh');
  button.lastElementChild.textContent=label;
  button.setAttribute('aria-pressed',String(paused));
  button.disabled=!original.hasAttribute('data-clickable');
  button.setAttribute('title',action);button.setAttribute('aria-label',action);
 };
 const observer=new MutationObserver(refresh);
 observer.observe(source,{childList:true,characterData:true,attributes:true,subtree:true});
 refresh();
}
function installNative(config){
 const root=document.getElementById('maincontent');if(!root)return;
 let observer=null, timer=null;
 const tabmenu=document.getElementById('tabmenu');
 const attempt=()=>{const view=document.getElementById('view');if(decorateNative(view,config)){const heading=view.querySelector('.pg-page-header');if(heading&&tabmenu?.children.length)heading.after(tabmenu);mirrorPoll(heading);if(observer)observer.disconnect();if(timer)clearTimeout(timer);return true;}return false;};
 if(attempt())return;
 observer=new MutationObserver(attempt);observer.observe(root,{childList:true,subtree:true});
 timer=setTimeout(()=>observer.disconnect(),20000);
}
return baseclass.extend({header,card,action,isPro,decorateNative,installNative});
