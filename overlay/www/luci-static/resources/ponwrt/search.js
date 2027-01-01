// SPDX-License-Identifier: MIT
// Search only build-time static UI metadata; never read/scan other views,
// user inputs, UCI values, logs, tokens or runtime device identifiers.
'use strict';
'require baseclass';
'require ui';
'require ponwrt.icons as icons';
const zh=()=>/^zh/i.test(document.documentElement.lang||'');
const tr=(z,e)=>zh()?z:_(e);
const variants={'臺':'台','網':'网','際':'际','設':'设','備':'备','連':'连','線':'线','啟':'启','關':'关','儲':'储','碼':'码','轉':'转','發':'发','規':'规','則':'则','認':'认','證':'证','憑':'凭','據':'据','賬':'账','寬':'宽','頻':'频','橋':'桥','接':'接','電':'电','機':'机','體':'体','區':'区','劃':'划','態':'态','顯':'显','開':'开','擇':'择','選':'选','時':'时','間':'间','頁':'页','寫':'写','讀':'读','掃':'扫','檔':'档','案':'案','離':'离','動':'动','服':'服','務':'务'};
const normalize=s=>String(s??'').normalize('NFKC').toLowerCase().trim().replace(/[\s\u3000]+/g,' ').replace(/[\u3400-\u9fff]/g,c=>variants[c]||c);
const labelOf=a=>a.find(s=>zh()?/[\u3400-\u9fff]/.test(s):!/[\u3400-\u9fff]/.test(s))||a[0]||'';
const idOK=id=>typeof id==='string'&&/^[0-9a-f]{16}$/.test(id);
let loading=null;
function catalog(){
 if(!loading)loading=fetch(L.resource('ponwrt/search-index.json')+'?v='+encodeURIComponent(L.env.resource_version||''),{credentials:'same-origin'})
  .then(async r=>{if(!r.ok)throw Error();const s=await r.text();if(s.length>2100000)throw Error();const x=JSON.parse(s);if(x.schema!==1||!x.views||!x.glossary)throw Error();return x;})
  .catch(()=>({schema:1,views:{},glossary:{}}));
 return loading;
}
function matches(label,q){
 if(label===q)return 110;
 if(label.startsWith(q))return 84;
 if(label.includes(q))return 55;
 return 0;
}
function rows(entries,index){
 const out=[];
 for(const route of entries){
  const common={...route,mode:route.mode};
  const routeLabels=[...new Set([...(Array.isArray(route.labels)?route.labels:[route.label]),...(index.routes?.[route.path]||[])])];
  const routeTerms=Object.entries(index.glossary||{}).filter(([k])=>routeLabels.some(x=>normalize(x).includes(normalize(k)))).flatMap(([k,v])=>[k,...v]);
  out.push({...common,labels:routeLabels,kind:'page',title:route.label,terms:routeTerms,detail:[]});
  if(!route.view)continue;
  const xs=index.views[route.view];
  if(!Array.isArray(xs))continue;
  for(const x of xs){
   if(!idOK(x.id)||!Array.isArray(x.labels)||!x.labels.length||x.labels.some(s=>typeof s!=='string'))continue;
   if(route.view==='system/system'){
    if((x.tab==='zram'||x.labels.some(v=>/zram/i.test(v)))&&!L.hasSystemFeature('zram'))continue;
    if((x.tab==='timesync'||x.labels.some(v=>/\bNTP\b/i.test(v)))&&!L.hasSystemFeature('sysntpd'))continue;
   }
   const detail=Array.isArray(x.detail)?x.detail:[],terms=Array.isArray(x.terms)?x.terms.flatMap(k=>[k,...(index.glossary[k]||[])]):[];
   out.push({...common,id:x.id,labels:x.labels,kind:x.kind,option:x.option,tab:x.tab,title:labelOf(x.labels),detail,terms,href:route.href+'#pg-find-'+x.id});
  }
 }
 return out.map(r=>({...r,searchLabels:r.labels.map(normalize),searchContext:normalize([r.group,...(r.crumb||[]),r.view||'',r.option||''].join(' ')),searchTerms:normalize(r.terms.join(' ')),termList:r.terms.map(normalize),searchDetail:normalize(r.detail.join(' '))}));
}
function rank(r,q,mode){
 if(!q)return r.kind==='page'&&[mode,'shared'].includes(r.mode)?1:0;
 const tokens=q.split(' ').filter(Boolean);
 const hay=[...r.searchLabels,r.searchContext,r.searchTerms,r.searchDetail].join(' ');
 if(!tokens.every(t=>hay.includes(t)))return 0;
 let score=Math.max(...r.searchLabels.map(x=>matches(x,q)),0);
 if(!score){const phrase=Math.max(...r.termList.map(x=>matches(x,q)),0);score=phrase===110?94:phrase?38:matches(r.searchContext,q)?20:10;}
 if(r.kind==='field')score+=10;
 else if(r.kind==='section'||r.kind==='page')score+=7;
 if(r.mode===mode||r.mode==='shared')score+=15;
 if(r.searchDetail.includes(q))score+=3;
 return score;
}
function modeName(m){return m==='pro'?tr('专业','Pro'):m==='ordinary'?tr('普通','Basic'):tr('通用','Shared');}
function open(entries,mode){
 const list=E('div',{class:'pg-search-results',role:'listbox','aria-label':tr('查找结果','Search results')});
 const input=E('input',{type:'search',class:'pg-search-input',placeholder:tr('搜索设置、说明或功能','Search settings, help or features'),'aria-label':tr('查找功能','Find a feature'),autocomplete:'off','aria-controls':'pg-global-search-results','aria-autocomplete':'list'});
 list.id='pg-global-search-results';let all=rows(entries,{views:{},glossary:{}}),selected=-1;
 const select=(i,scroll=false)=>{
  const links=Array.from(list.querySelectorAll('.pg-search-link'));selected=Math.max(-1,Math.min(i,links.length-1));
  links.forEach((a,n)=>{a.classList.toggle('is-selected',n===selected);a.setAttribute('aria-selected',String(n===selected));});
  if(selected>=0){input.setAttribute('aria-activedescendant',links[selected].id);if(scroll)links[selected].scrollIntoView({block:'nearest'});}
  else input.removeAttribute('aria-activedescendant');
 };
 const draw=()=>{
  const q=normalize(input.value).slice(0,120);list.replaceChildren();
  const seen=new Set(),hits=all.map(r=>({r,score:rank(r,q,mode)})).filter(x=>x.score).sort((a,b)=>b.score-a.score||a.r.title.localeCompare(b.r.title));
  for(const {r} of hits){
   const key=r.path+'\0'+r.title+'\0'+(r.option||'');
   if(seen.has(key))continue;seen.add(key);if(list.children.length>=40)break;
   const crumb=[r.group,...(r.crumb||[])].filter(Boolean).join(' / ');
   const detail=q?r.detail.find(x=>normalize(x).includes(q))||r.detail[0]:null;
   list.append(E('a',{href:r.href,class:'pg-search-link',role:'option','aria-selected':'false',id:'pg-search-'+list.children.length,click:()=>ui.hideModal()},[
    icons.node(r.icon||'search'),E('span',{class:'pg-search-text'},[
     E('strong',{},r.title),E('small',{},crumb),detail?E('small',{class:'pg-search-excerpt'},detail.slice(0,130)):null]),
    E('small',{class:'pg-search-mode'},modeName(r.mode))
   ]));
  }
  if(!list.children.length)list.append(E('p',{},tr('没有匹配的已授权功能','No matching authorized features')));
  select(-1);
 };
 input.addEventListener('input',draw);
 input.addEventListener('keydown',e=>{
  const links=Array.from(list.querySelectorAll('.pg-search-link'));
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();select(e.key==='ArrowDown'?selected+1:Math.max(0,selected-1),true);}
  else if(e.key==='Enter'&&links.length){e.preventDefault();links[Math.max(0,selected)].click();}
  else if(e.key==='Escape'){e.preventDefault();ui.hideModal();}
 });
 draw();ui.showModal(tr('快速查找功能','Quick find'),[input,list,E('div',{class:'right'},E('button',{type:'button',class:'btn',click:()=>ui.hideModal()},_('Close')))]);input.focus();
 catalog().then(index=>{if(input.isConnected){all=rows(entries,index);draw();}});
}
const selectors=['.pg-field-label','.pg-basic-label','.pg-basic-card-title','.pg-section-head h3','.pg-basic-row-text > strong','.pg-control-copy > span','.cbi-value-title','[data-title]','h1','h2','h3','h4','summary','button','label'];
function staticLabel(node){return normalize(node.getAttribute('data-title')||node.getAttribute('aria-label')||node.textContent);}
function reveal(node){
 // Only native tab navigation and details disclosure are safe to operate.
 // Never click a setting, edit/add button or dependency-changing control.
 const panes=[];for(let x=node.parentElement;x&&x.id!=='view';x=x.parentElement)if(x.hasAttribute('data-tab'))panes.unshift(x);
 for(const pane of panes){
  if(pane.dataset.tabActive==='true')continue;
  const parent=pane.parentElement;
  const item=parent?.previousElementSibling?.classList.contains('cbi-tabmenu')?parent.previousElementSibling:Array.from(parent?.children||[]).find(x=>x.classList.contains('cbi-tabmenu'));
  const tab=Array.from(item?.children||[]).find(x=>x.getAttribute('data-tab')===pane.getAttribute('data-tab'));
  if(tab&&tab.getClientRects().length)tab.querySelector('a')?.click();
 }
 for(let x=node.parentElement;x&&x.id!=='view';x=x.parentElement)if(x.tagName==='DETAILS')x.open=true;
}
function target(view,entry){
 const names=entry.labels.map(normalize);
 let nodes=[];
 if(typeof entry.option==='string'&&/^[A-Za-z0-9_.-]{1,80}$/.test(entry.option))
  nodes=Array.from(view.querySelectorAll('[data-name]')).filter(x=>x.getAttribute('data-name')===entry.option&&(!entry.tab||x.closest('[data-tab]')?.dataset.tab===entry.tab));
 if(!nodes.length)nodes=Array.from(view.querySelectorAll(selectors.join(','))).filter(x=>names.includes(staticLabel(x)));
 if(!nodes.length&&entry.kind==='text'){
  // Static explanatory texts may be shown as a note rather than a setting.
  // Match only the exact indexed text, never collect arbitrary page content.
  nodes=Array.from(view.querySelectorAll('.pg-field-hint,.pg-section-descr,.pg-basic-muted,.cbi-value-description,.cbi-section-descr,.pg-disk-note,p')).filter(x=>names.includes(normalize(x.textContent)));
 }
 const n=nodes.find(x=>x.getClientRects().length)||nodes[0];
 if(!n)return null;
 const frame=n.closest('.pg-field,.pg-control-row,.pg-basic-field,.pg-basic-row,.cbi-value,.cbi-value-field')||n;
 reveal(frame);
 return frame.getClientRects().length&&!frame.closest('.hidden,[hidden],[data-tab-active=false]')?frame:null;
}
function install(entries){
 const hit=location.hash.match(/^#pg-find-([0-9a-f]{16})$/);if(!hit)return;
 const path=(L.env.dispatchpath||L.env.requestpath||[]).join('/');
 const current=entries.find(r=>r.path===path&&r.view);
 if(!current)return;
 catalog().then(index=>{
  const found=(index.views[current.view]||[]).find(r=>r.id===hit[1]);if(!found)return;
  let count=0;
  const finish=()=>{try{history.replaceState(history.state,'',location.pathname+location.search);}catch(_){}};
  const seek=()=>{
   const view=document.getElementById('view'),node=view&&target(view,found);
   if(node){
    view.querySelectorAll('.pg-search-highlight').forEach(x=>x.classList.remove('pg-search-highlight'));node.classList.add('pg-search-highlight');node.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
    window.setTimeout(()=>node.classList.remove('pg-search-highlight'),6500);finish();
   }else if(++count<36)window.setTimeout(seek,200);
   else{finish();ui.addNotification(null,E('p',{},tr('已打开对应页面。此设置可能需要展开当前设备或协议的配置。','Opened the matching page. This setting may require opening the current device or protocol configuration.')),'info');}
  };
  seek();
 });
}
return baseclass.extend({open,install,normalize,rows,rank});
