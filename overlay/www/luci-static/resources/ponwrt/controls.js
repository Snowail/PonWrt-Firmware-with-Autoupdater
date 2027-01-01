// SPDX-License-Identifier: MIT
// Graphite task UI controls. State is a draft unless the caller explicitly
// confirms a real operation using its native authenticated backend. No RPC.
'use strict';
'require baseclass';
'require ponwrt.icons as icons';

let serial=0;
const asText=v=>document.createTextNode(String(v??''));
const kinds=new Set(['primary','secondary','add','danger','ghost']);
function name(node,label){if(label&&!node.getAttribute('aria-label')&&!node.getAttribute('aria-labelledby')){if(node.getAttribute('role')==='switch')node.setAttribute('aria-label',String(label));else if(!node.id)node.id='pg-control-'+(++serial);}}
function toggle(initial,opts={}){
 const rail=E('span',{'class':'pg-switch-track','aria-hidden':'true'},E('span',{'class':'pg-switch-thumb'}));
 const node=E('button',{type:'button',class:'pg-switch',role:'switch','aria-checked':'false','aria-label':opts.label||null,disabled:opts.disabled?true:null},[rail]);
 let checked=false;
 Object.defineProperty(node,'checked',{configurable:true,enumerable:true,get(){return checked;},set(value){checked=!!value;node.setAttribute('aria-checked',String(checked));}});
 node.checked=initial;
 if(typeof opts.onChange==='function')node.addEventListener('change',e=>opts.onChange(node.checked,e,node));
 // Native button accessibility already dispatches click for Space and Enter.
 node.addEventListener('click',()=>{if(node.disabled)return;node.checked=!node.checked;node.dispatchEvent(new Event('change',{bubbles:true}));});
 return node;
}
function button(label,opts={}){
 const kind=kinds.has(opts.kind)?opts.kind:'secondary';
 const glyph=opts.icon||(kind==='add'?'plus':kind==='danger'&&opts.delete?'trash':null);
 const children=[];if(glyph)children.push(icons.node(glyph));children.push(E('span',{},asText(label)));
 const node=E('button',{type:'button',class:'btn pg-ui-button pg-ui-'+kind,disabled:opts.disabled?true:null,'aria-label':opts.ariaLabel||null,title:opts.title||null},children);
 if(typeof opts.onClick==='function')node.addEventListener('click',opts.onClick);
 return node;
}
function describe(node,hint){if(!hint)return null;const id='pg-hint-'+(++serial);const old=node.getAttribute('aria-describedby');node.setAttribute('aria-describedby',old?old+' '+id:id);return E('small',{class:'pg-field-hint',id},asText(hint));}
function row(label,node,opts={}){
 name(node,label);const title=E('span',{class:'pg-field-label'},asText(label));
 const desc=describe(node,opts.hint);
 return E('div',{class:'pg-control-row'+(opts.wide?' pg-wide':'')},[E('div',{class:'pg-control-copy'},[title,desc].filter(Boolean)),node]);
}
function field(label,node,opts={}){
 if(node.getAttribute('role')==='switch')return row(label,node,opts);
 name(node,label);if(!node.id)node.id='pg-control-'+(++serial);
 const desc=describe(node,opts.hint);
 return E('div',{class:'pg-field'+(opts.wide?' pg-wide':'')},[E('label',{for:node.id,class:'pg-field-label'},asText(label)),node,desc].filter(Boolean));
}
// For already-reviewed native form.Flag in ordinary-only maps. Keep the
// actual checkbox DOM, binding, native validation/dependencies, and events;
// present it as an accessible switch. Never transform arbitrary consent.
function enhanceNative(root,selector='input[type="checkbox"]'){
 for(const input of root.querySelectorAll(selector)){
  if(input.classList.contains('pg-native-backing')||input.closest('.pg-basic-check,[data-pg-consent],.modal'))continue;
  const frame=input.closest('.cbi-checkbox');if(!frame)continue;
  const label=Array.from(frame.querySelectorAll('label')).find(x=>x.htmlFor===input.id);
  const title=input.getAttribute('aria-label')||input.closest('.cbi-value')?.querySelector('.cbi-value-title')?.textContent?.trim()||label?.textContent?.trim()||(/^(zh)/i.test(document.documentElement.lang||'')?'启用':'Enabled');
  const button=toggle(input.checked,{label:title,disabled:input.disabled,onChange:checked=>{
   if(!input.disabled&&input.checked!==checked)input.click();
   button.checked=input.checked;
  }});
  const sync=()=>{button.checked=input.checked;button.disabled=input.disabled;};
  // The original input stays in the native UI widget for getValue/setValue,
  // dependency events, validation and save/apply. Only the real switch button
  // is presented and focusable; no duplicate checkbox or CSS checkbox mimic.
  input.classList.add('pg-native-backing');input.setAttribute('aria-hidden','true');input.tabIndex=-1;input.hidden=true;
  if(label){label.hidden=true;label.setAttribute('aria-hidden','true');}
  frame.classList.add('pg-native-switch-frame');frame.append(button);
  input.addEventListener('input',sync);input.addEventListener('change',sync);
  const desc=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'checked');
  if(desc?.get&&desc?.set&&!Object.hasOwn(input,'checked'))Object.defineProperty(input,'checked',{configurable:true,get(){return desc.get.call(this);},set(v){desc.set.call(this,v);sync();}});
  new MutationObserver(sync).observe(input,{attributes:true,attributeFilter:['disabled','checked']});sync();
 }
 return root;
}
return baseclass.extend({toggle,button,field,row,enhanceNative});
