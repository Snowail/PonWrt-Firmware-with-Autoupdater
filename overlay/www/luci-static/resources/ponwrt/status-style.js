'use strict';
'require baseclass';
'require ponwrt.icons as icons';

const glyph={routes:'route',routesj:'route',nftables:'shield',iptables:'shield',syslog:'file',dmesg:'chip',processes:'activity',load:'activity',bandwidth:'activity',connections:'link',wireless:'wifi',channel_analysis:'wifi'};
const levels=['emerg','alert','crit','err','warn','notice','info','debug'];
function logLevel(line,index,data,kind){
 if(kind==='dmesg')return levels[data?.levels?.[index]]||'unknown';
 const m=line.match(/^\[[^\]\n]+\]\s+[a-z0-9_-]+\.(emerg|alert|crit|err|warn|warning|notice|info|debug):/i)||
  line.match(/^[A-Z][a-z]{2}\s+[A-Z][a-z]{2}\s+\d+\s+\d\d:\d\d:\d\d\s+\d{4}\s+[a-z0-9_-]+\.(emerg|alert|crit|err|warn|warning|notice|info|debug)\b/i);
 return m?(m[1].toLowerCase()==='warning'?'warn':m[1].toLowerCase()):'unknown';
}
function drawLog(pre,data,kind){
 const value=typeof data?.value==='string'?data.value:'';
 const lines=value===''?[]:value.split('\n'),frag=document.createDocumentFragment();
 const atTail=pre.scrollHeight-pre.clientHeight-pre.scrollTop<24,oldTop=pre.scrollTop;
 lines.forEach((line,i)=>{
  const severity=logLevel(line,i,data,kind),row=document.createElement('span');
  row.className='pg-status-log-row';row.dataset.level=severity;row.title=severity;
  row.append(document.createTextNode(line));frag.append(row);
  if(i+1<lines.length)frag.append(document.createTextNode('\n'));
 });
 pre.replaceChildren(frag);
 pre.scrollTop=atTail?pre.scrollHeight:oldTop;
}
function attachLog(root,data,kind){
 const old=root.querySelector('#syslog');if(!old)return;
 const pre=E('pre',{id:'syslog',class:'pg-status-log',tabindex:'0','aria-label':kind==='dmesg'?_('Kernel Log'):_('System Log')});
 old.replaceWith(pre);drawLog(pre,data,kind);
 for(const [id,tail] of [['scrollDownButton',true],['scrollUpButton',false]]){
  const btn=root.querySelector('#'+id);
  if(btn)btn.addEventListener('click',ev=>{ev.preventDefault();ev.stopImmediatePropagation();pre.scrollTop=tail?pre.scrollHeight:0;pre.focus({preventScroll:true});},true);
 }
}
// Keep the native history coordinate system and its minute/channel labels,
// but reserve a separate caption row below each chart instead of covering data.
function placeAxis(chart,svg){
 const width=svg.viewBox?.baseVal?.width||chart.offsetWidth-2;
 if(!(width>0))return;
 const labels=[...svg.children].filter(n=>n.localName==='text'&&!n.id&&n.hasAttribute('x'));
 if(!labels.length)return;
 let axis=chart.nextElementSibling;
 if(!axis?.classList.contains('pg-status-axis')){
  axis=E('div',{class:'pg-status-axis','aria-label':_('Time / channel axis')});chart.after(axis);
 }
 const items=[];
 for(const node of labels){
  const pos=Number(node.getAttribute('x'))/width*100;
  if(!Number.isFinite(pos))continue;
  const label=document.createElement('span');
  label.style.setProperty('--pg-axis-pos',Math.max(0,Math.min(100,pos))+'%');
  if(pos>=93)label.classList.add('pg-axis-edge');else if(pos<=3)label.classList.add('pg-axis-start');
  label.append(document.createTextNode(node.textContent||''));
  items.push(label);node.remove();
 }
 axis.replaceChildren(...items);
}
function graph(root,kind){
 if(!['load','bandwidth','connections','wireless','channel_analysis'].includes(kind))return;
 const width=Math.max(1,(document.querySelector('#view')?.offsetWidth||700)-2);
 for(const svg of root.querySelectorAll('svg')){
  if(!svg.querySelector('polyline'))continue;
  svg.parentElement.classList.add('pg-status-chart');
  // The native realtime history uses pixel coordinates calculated against
  // #view at render. Keep that exact coordinate system during responsive resize.
  if(kind!=='channel_analysis'){
   svg.setAttribute('viewBox','0 0 '+width+' 298');
   svg.setAttribute('preserveAspectRatio','none');
   placeAxis(svg.parentElement,svg);
  }
 }
}
function wrap(native,kind,args){
 const root=E('div',{class:'pg-pro-status pg-pro-status-'+kind},[
  E('link',{rel:'stylesheet',href:L.resource('ponwrt/status-style.css')+'?v='+encodeURIComponent(L.env.resource_version||'1')}),
  native
 ]);
 let title=root.querySelector('h2');
 if(!title&&kind==='nftables'){title=E('h2',{},_('Firewall'));root.children[0].after(title);}
 if(title){title.classList.add('pg-status-title');title.prepend(icons.node(glyph[kind]||'activity'));}
 // Keep native section layout and event handlers. Tables may scroll locally
 // on narrow screens instead of pushing the entire page off canvas.
 for(const tbl of root.querySelectorAll('table.table')){
  const scroll=E('div',{class:'pg-status-table-scroll'});tbl.before(scroll);scroll.append(tbl);
 }
 if(kind==='syslog'||kind==='dmesg'){attachLog(root,args[0],kind);const max=root.querySelector('#logMaxRows');if(max&&!max.value)max.value='1000';}
 graph(root,kind);
 return root;
}
function decorate(Native,kind){
 const spec={render(...args){
  const result=Native.prototype.render.apply(this,args);
  return result&&typeof result.then==='function'?result.then(n=>wrap(n,kind,args)):wrap(result,kind,args);
 }};
 if(kind==='syslog'||kind==='dmesg')spec.pollLog=async function(){
  const pre=document.querySelector('.pg-pro-status #syslog');
  if(!pre)return;
  const request=(this.pgLogRequest||0)+1;this.pgLogRequest=request;
  const data=await this.retrieveLog();
  if(pre.isConnected&&request===this.pgLogRequest)drawLog(pre,data,kind);
 };
 return Native.extend(spec);
}
// A deterministic, subdued set for adjacent BSSs; the native chart and legend
// share this value. Related hues stay distinguishable without neon colours.
function channelColor(key){
 let n=2166136261;for(const c of String(key))n=Math.imul(n^c.charCodeAt(0),16777619)>>>0;
 return ['#76a990','#799bb6','#c19a6c','#b08b9e','#9b9ebc','#83a9ad','#a4ad79','#ae9290'][(n^(n>>>16))&7];
}
return baseclass.extend({decorate,channelColor,placeAxis});
