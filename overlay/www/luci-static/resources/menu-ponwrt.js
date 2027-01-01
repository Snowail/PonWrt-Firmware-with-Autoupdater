'use strict';
'require baseclass';
'require ui';
'require rpc';
'require fs';
'require poll';
'require ponwrt.icons as icons';
'require ponwrt.page as page';
'require ponwrt.routes as routes';
'require ponwrt.search as search';
'require ponwrt.wan-sampler as wanRate';

const zh = /^zh/i.test(document.documentElement.lang || '');
function tr(z,e){return zh?z:_(e);}
function read(k, d){try{return localStorage.getItem('ponwrt.'+k)||d;}catch(e){return d;}}
function save(k,v){try{localStorage.setItem('ponwrt.'+k,v);}catch(e){}}
const B=routes.B, HOME=routes.HOME;
const routeLabels=new Map();
const link=(path,icon,z,e)=>{routeLabels.set(path,[z,e]);return [path,icon,tr(z,e)];};
const overview=[tr('总览','Overview'),[link(HOME,'home','运行概览','Dashboard')]];
const opticalShared=[link('admin/pon/status','fiber','光纤状态','Optical status'),link('admin/pon/connection-diagnostics','activity','连接诊断','Connection diagnostics'),link('admin/pon/connections','link','实时连接','Live connections'),link('admin/status/npu','chip','硬件与性能','Hardware & performance')];
const basicGroups=[
 overview,
 [tr('光猫与上网','Optical & Internet'),[opticalShared[0],link(B+'network/wan','network','宽带与上网','Broadband & Internet'),link(B+'network/multiwan','network','多线路上网','Multi-WAN'),...opticalShared.slice(1)]],
 [tr('局域网','Local network'),[
  link('admin/network/terminals','devices','在线终端','Online devices'),link(B+'network/lan','network','局域网与地址分配','LAN & address allocation'),
  link(B+'network/dns','route','DNS 设置','DNS settings'),
  link(B+'network/firewall','shield','防火墙','Firewall'),link('admin/network/switch-ports','network','交换机','Switch ports')]],
 [tr('服务','Services'),[
  link(B+'services/remote-access','link','公网访问','Remote access'),
  link(B+'services/dae','route','DAE','DAE'),link(B+'services/iptv','tv','IPTV','IPTV'),
  link(B+'services/gameblock','game','游戏机屏蔽','Game console blocking'),
  link(B+'services/wol','power','网络唤醒','Wake on LAN'),link(B+'services/upnp','network','UPnP','UPnP')]],
 [tr('系统','System'),[
  link(B+'system/general','settings','系统与时间','System & time'),link(B+'system/usb','usb','USB 扩展与存储','USB & storage'),
  link(B+'system/security','shield','管理与安全','Administration & security'),
  link(B+'system/backup','download','备份与更新','Backup & update'),
  link(B+'system/reboot','power','重启','Reboot')]]
];
const proOptical=[tr('光猫与上网','Optical & Internet'),[opticalShared[0],
 link('admin/pon/config','settings','PON 参数','PON parameters'),
 link('admin/pon/hardware','chip','硬件身份','Hardware identity'),
 link('admin/pon/diagnostics','activity','PON 诊断','PON diagnostics'),
 link('admin/pon/calibration','shield','校准与身份恢复','Calibration and identity restore'),
 ...opticalShared.slice(1)]];
const hiddenNative=new Set([HOME,'admin/status/npu','admin/pon/setup','admin/pon/broadband',
 'admin/network/pon','admin/network/iptv-player','admin/services/remote-access','admin/services/udpxy-native',
 'admin/system/argon','admin/system/argon-config','admin/system/compatibility','admin/system/mounts']);
const groupIcons={status:'activity',network:'network',system:'settings',services:'box',vpn:'shield',nas:'nas'};
const rowIcons={overview:'devices',network:'network',wireless:'activity',dhcp:'network',dns:'route',firewall:'shield',routes:'route',routesj:'route',log:'log',logs:'log',processes:'activity',system:'settings',admin:'shield',flash:'download','package-manager':'box',startup:'power',crontab:'terminal',mounts:'usb',usb:'usb',plugins:'box',reboot:'power'};
const lookup=routes.lookup,visible=routes.visible;
function current(path){const d=(L.env.dispatchpath||[]).join('/'),r=(L.env.requestpath||[]).join('/');return routes.isUnder(d,path)||routes.isUnder(r,path);}
function actualPath(){return (L.env.dispatchpath||L.env.requestpath||[]).join('/');}
const groupMeta=[
 {id:'overview',icon:'home',label:tr('总览','Overview')},
 {id:'optical',icon:'fiber',label:tr('光猫与上网','Optical & Internet')},
 {id:'lan',icon:'network',label:tr('局域网','Local network')},
 {id:'services',icon:'box',label:tr('服务','Services')},
 {id:'system',icon:'settings',label:tr('系统','System')}
];
function nativeGroups(tree,hasPlugins){
 const groups=[[overview[0],[...overview[1]]],[proOptical[0],[...proOptical[1]]],
  [groupMeta[2].label,[]],[groupMeta[3].label,[]],[groupMeta[4].label,[]]];
 const admin=lookup(tree,'admin');
 if(!admin)return groups;
 for(const top of ui.menu.getChildren(admin)){
  if(!top.title||['pon','ponwrt','logout'].includes(top.name))continue;
  const groupIndex=top.name==='status'?0:top.name==='network'?2:top.name==='system'?4:3;
  const base='admin/'+top.name,rows=[];let duplicateRoutes=false,duplicateFirewall=false;
  for(const c of ui.menu.getChildren(top)){
   const path=base+'/'+c.name;
   if(!c.title||!visible(tree,path)||hiddenNative.has(path))continue;
   if(path==='admin/system/plugins'&&hasPlugins===false)continue;
   if(path==='admin/network/diagnostics'&&visible(tree,'admin/pon/connection-diagnostics'))continue;
   if(['admin/status/routesj','admin/status/routes'].includes(path)){if(duplicateRoutes)continue;duplicateRoutes=true;}
   if(['admin/status/iptables','admin/status/nftables'].includes(path)){if(duplicateFirewall)continue;duplicateFirewall=true;}
   // Package-defined routes use their real native dispatch and ACL.
   rows.push([path,rowIcons[c.name]||groupIcons[top.name]||'box',path==='admin/status/overview'?tr('详细系统状态','Detailed system status'):_(c.title)]);
  }
  if(!rows.length&&top.action?.type&&top.action.type!=='firstchild'&&visible(tree,base))rows.push([base,groupIcons[top.name]||'box',_(top.title)]);
  if(rows.length){
   groups[groupIndex][1].push(...rows);
  }
 }
 return groups;
}
function formatBytes(n){if(typeof n!=='number'||!Number.isFinite(n)||n<0)return '—';return n>=1048576?(n/1048576).toFixed(1)+' MiB':(n/1024).toFixed(1)+' KiB';}
function labelLink(path,icon,label){const selected=current(path),parent=path==='admin/pon/status'&&current('admin/pon/setup');let a=E('a',{'href':L.url(...path.split('/')),'class':'pg-nav-link'+(selected||parent?' active':''),'title':label},[E('span',{'class':'pg-nav-label'},label)]);if(selected||parent)a.setAttribute('aria-current',selected?'page':'location');return a;}
const callInfo=rpc.declare({object:'system',method:'info',expect:{'':{}}});
const callBoard=rpc.declare({object:'system',method:'board',expect:{'':{}}});
function buildBottom(tree){
 const wrap=document.getElementById('pg-sidebar-bottom');if(!wrap)return;
 const counters={};
 let updating=false;
 const chart=document.createElementNS('http://www.w3.org/2000/svg','svg');chart.setAttribute('viewBox','0 0 180 28');chart.setAttribute('class','pg-side-spark');chart.setAttribute('aria-hidden','true');
 let dp=document.createElementNS(chart.namespaceURI,'path'),upath=document.createElementNS(chart.namespaceURI,'path');upath.setAttribute('opacity','.5');chart.append(dp,upath);
 const stats=E('div',{'class':'pg-side-stats'}),rail=E('div',{'class':'pg-side-rail'});
 [[tr('下行','Down'),'rx'],[tr('上行','Up'),'tx'],[tr('累计下载','Downloaded'),'received'],[tr('累计上传','Uploaded'),'sent'],[tr('实时连接','Connections'),'connections'],['RAM','ram']].forEach(([n,k])=>{counters[k]=E('strong',{},'—');stats.append(E('div',{'class':'pg-side-kpi'},[E('span',{'class':'pg-side-kpi-label'},n),counters[k]]));});
 const railConn=E('strong',{},'—'),railRam=E('strong',{},'—');rail.append(E('div',{'title':tr('实时连接','Connections')},[icons.node('link'),railConn]),E('div',{'title':'RAM'},[icons.node('chip'),railRam]));const boardName=E('strong',{},'—'), boardVersion=E('small',{},'—');
 const board=E('div',{'class':'pg-sidebar-device'},[icons.node('router'),E('div',{},[boardName,boardVersion])]);
 const source=E('div',{'class':'pg-side-meter-source'},'—');
 wrap.append(chart,source,stats,rail,board);
 callBoard().then(b=>{boardName.textContent=b?.model||b?.board_name||'—';boardVersion.textContent=b?.kernel?'Linux '+b.kernel:'—';}).catch(()=>{});
 if(visible(tree,'admin/logout'))wrap.append(E('a',{'class':'pg-sidebar-action','href':L.url('admin/logout'),'title':tr('退出登录','Log out')},[icons.node('logout'),E('span',{},tr('退出登录','Log out'))]));
 wanRate.subscribe(sample=>{
  const detail=wanRate.description(sample);source.textContent=wanRate.shortLabel(sample)+(sample.binding?.kind==='logical'?tr(' · 可能低估',' · may undercount'):'');
  source.title=detail;chart.setAttribute('aria-label',detail);chart.setAttribute('title',detail);
  counters.rx.textContent=sample.rateReady?sample.d.toFixed(2)+' Mb/s':'—';
  counters.tx.textContent=sample.rateReady?sample.u.toFixed(2)+' Mb/s':'—';
  counters.received.textContent=sample.valid?formatBytes(sample.rx):'—';
  counters.sent.textContent=sample.valid?formatBytes(sample.tx):'—';
  const a=sample.history||[],max=Math.max(.001,...a.flatMap(v=>[v.d,v.u])),t0=a[0]?.t||0,t1=a.at(-1)?.t||0;
  const trace=key=>a.length<2?'':a.map((v,i)=>(i?'L':'M')+((v.t-t0)*180/Math.max(1,t1-t0)).toFixed(1)+' '+(27-25*v[key]/max).toFixed(1)).join(' ');
  dp.setAttribute('d',trace('d'));upath.setAttribute('d',trace('u'));
 });
 async function update(){
  if(updating||document.hidden)return;updating=true;
  try{
  const [info,count]=await Promise.all([callInfo().catch(()=>null),fs.read('/proc/sys/net/netfilter/nf_conntrack_count').catch(()=>null)]);const conn=typeof count==='string'&&/^\d+$/.test(count.trim())?count.trim():'—';counters.connections.textContent=railConn.textContent=conn;const m=info?.memory, ram=m&&Number(m.total)>0&&Number.isFinite(Number(m.available??m.free))?Math.round(100*(1-Number(m.available??m.free)/m.total))+'%':'—';counters.ram.textContent=railRam.textContent=ram;
  }finally{updating=false;}
 }
 update();poll.add(update,8);
}
// Search walks only the same authorized route subtrees as ordinary/pro
// navigation, including real route tabs. Static metadata never grants access.
function searchRoutes(tree,hasPlugins){
 const entries=[],seen=new Set();
 function visit(path,group,icon,crumb,mode,depth=0){
  if(depth>6||!visible(tree,path)||hiddenNative.has(path)&&path!==HOME&&path!=='admin/status/npu'&&path!=='admin/pon/setup')return;
  const node=lookup(tree,path),type=node?.action?.type;
  const legacyPage=type==='template'||type==='cbi'||type==='form'||type==='call'&&node?.action?.module==='luci.dispatcher'&&['invoke_cbi_action','invoke_form_action'].includes(node.action.function);
  if(!node||!['view','firstchild','alias'].includes(type)&&!(mode==='pro'&&legacyPage))return;
  if(type==='alias'&&typeof node.action.path==='string'&&!visible(tree,node.action.path))return;
  const effective=routes.isShared(path)?'shared':mode;
  const label=crumb.at(-1),key=effective+'\0'+path;
  if(!seen.has(key)){
   seen.add(key);entries.push({path,group,icon,crumb,label,labels:[label,node.title,...(routeLabels.get(path)||[])].filter(x=>typeof x==='string'),mode:effective,
    href:L.url(...path.split('/')),view:type==='view'&&typeof node.action.path==='string'?node.action.path:null});
  }
  for(const child of ui.menu.getChildren(node)){
   if(!child.title||child.name==='logout')continue;
   visit(path+'/'+child.name,group,icon,[...crumb,_(child.title)],mode,depth+1);
  }
 }
 for(const [mode,groups] of [['ordinary',basicGroups],['pro',nativeGroups(tree,hasPlugins)]]){
  for(const [group,items] of groups)for(let [path,icon,label]of items){
   if(path===HOME&&!visible(tree,HOME)&&visible(tree,'admin/status/overview'))path='admin/status/overview';
   if(path==='admin/pon/connection-diagnostics'&&!visible(tree,path)&&mode==='pro'&&visible(tree,'admin/network/diagnostics'))path='admin/network/diagnostics';
   if(mode==='ordinary'&&!routes.isBasic(path)&&!routes.isShared(path)&&path!=='admin/status/overview')continue;
   if(mode==='pro'&&routes.isBasic(path))continue;
   visit(path,group,icon,[label],mode);
  }
 }
 if(visible(tree,'admin/pon/setup'))visit('admin/pon/setup',tr('光猫与上网','Optical & Internet'),'settings',[tr('光纤状态','Optical status'),tr('首次配置向导','First configuration wizard')],'ordinary');
 return entries;
}
function buildGlobalActions(tree,entries,onMode){
 const wrap=document.getElementById('pg-global-actions');if(!wrap)return;
 const pro=read('mode','ordinary')==='pro';
 const button=(icon,label,detail,handler)=>E('button',{'class':'pg-global-button','type':'button','title':label,'aria-label':label,'click':handler},[icons.node(icon),detail?E('span',{},detail):null].filter(Boolean));
 const runSearch=()=>search.open(entries,pro?'pro':'ordinary');
 const mode=button('settings',tr('切换界面模式','Switch interface mode'),pro?tr('专业','Pro'):tr('普通','Basic'),()=>{save('mode',pro?'ordinary':'pro');onMode();});
 const selectTheme=(v)=>{save('theme',v);document.documentElement.dataset.darkmode=v==='dark'?'true':'false';[dark,light].forEach((n,i)=>n.setAttribute('aria-pressed',String(v===(i?'light':'dark'))));};
 const dark=button('moon',tr('深色主题','Dark theme'),null,()=>selectTheme('dark')),light=button('sun',tr('浅色主题','Light theme'),null,()=>selectTheme('light'));
 [dark,light].forEach((n,i)=>n.setAttribute('aria-pressed',String(read('theme','dark')===(i?'light':'dark'))));
 wrap.replaceChildren(button('search',tr('查找功能','Find a feature'),tr('查找功能','Find'),runSearch),mode,E('div',{'class':'pg-theme-switch'},[dark,light]));
}
return baseclass.extend({
 __init__(){ui.menu.load().then(async tree=>{let hasPlugins=null;if(visible(tree,'admin/system/plugins')){try{let entries=await fs.list('/www/'+L.resource('view/plugins'));hasPlugins=entries.some(e=>e.type==='file'&&/\.js$/.test(e.name));}catch(e){hasPlugins=e?.name==='NotFoundError'?false:null;}}this.render(tree,hasPlugins);}).catch(e=>{const n=document.getElementById('pg-navigation');if(n)n.replaceChildren(E('a',{'href':L.url('admin/status/overview')},tr('打开原生概览','Open native overview')));});},
 render(tree,hasPlugins,navOnly=false){
  const nav=document.getElementById('pg-navigation'),shell=document.querySelector('.pg-shell'),drawer=document.getElementById('pg-drawer');
  if(!nav||!shell)return;
  // Bookmarks remain server-authorized and switch only the UI preference to
  // the mode appropriate for that page. No local preference is an ACL.
  const stored=read('mode','ordinary')==='pro'?'pro':'ordinary';
  const mode=routes.directMode(actualPath(),stored,tree);
  if(mode!==stored)save('mode',mode);
  document.documentElement.dataset.pgMode=mode;
  const pro=mode==='pro';
  if(current('admin/network/diagnostics')&&visible(tree,'admin/pon/connection-diagnostics')){location.replace(L.url('admin/pon/connection-diagnostics'));return;}
  nav.replaceChildren();const active=[],shown=new Set();
  const narrow=window.matchMedia('(max-width:860px)');
  const refreshCompact=()=>{shell.classList.toggle('pg-compact',!narrow.matches&&read('compact','0')==='1');nav.querySelectorAll('.pg-group-toggle').forEach(n=>n.setAttribute('aria-expanded',String(!shell.classList.contains('pg-compact')&&n.dataset.open==='1')));};
  if(!navOnly){
   refreshCompact();narrow.addEventListener?.('change',refreshCompact);
   drawer?.replaceChildren(icons.node('menu'));drawer?.addEventListener('click',()=>{if(narrow.matches)shell.classList.toggle('pg-open');else{save('compact',shell.classList.contains('pg-compact')?'0':'1');refreshCompact();}});
   document.addEventListener('keydown',e=>{if(e.key==='Escape')shell.classList.remove('pg-open');});
   shell.addEventListener('click',e=>{if(e.target===shell)shell.classList.remove('pg-open');});
  }
  const groups=pro?nativeGroups(tree,hasPlugins):basicGroups;
  for(const [groupIndex,[group,rows]] of groups.entries()){
   const list=E('div',{'class':'pg-group'}),listBody=E('div',{'class':'pg-group-body'});
   let groupActive=!pro&&groupIndex===1&&current('admin/pon/setup');
   for(let [path,icon,label,subgroup] of rows){
    if(path===HOME&&!visible(tree,HOME)&&visible(tree,'admin/status/overview'))path='admin/status/overview';
    if(path==='admin/pon/connection-diagnostics'&&!visible(tree,path)&&pro&&visible(tree,'admin/network/diagnostics'))path='admin/network/diagnostics';
    if(!visible(tree,path)||shown.has(path))continue;
    if(!pro&&!routes.isBasic(path)&&!routes.isShared(path)&&path!=='admin/status/overview')continue;
    if(pro&&routes.isBasic(path))continue;
    if(subgroup)listBody.append(E('div',{'class':'pg-nav-subgroup'},subgroup));
    listBody.append(labelLink(path,icon,label));shown.add(path);
    if(current(path)){const d=actualPath(),sub=d!==path&&routes.isUnder(d,path)?lookup(tree,d):null;active.push(group+' / '+label+(sub?.title?' / '+_(sub.title):''));groupActive=true;}
   }
   if(listBody.children.length){
    const meta=groupMeta[groupIndex],key='group.'+mode+'.'+meta.id;
    const header=E('button',{'type':'button','class':'pg-group-title pg-group-toggle'+(groupActive?' is-active':''),'aria-label':group,'title':group,'aria-controls':'pg-group-'+meta.id,'aria-expanded':'false'},[E('span',{'class':'pg-group-label'},[icons.node(meta.icon),E('span',{},group)]),E('span',{'class':'pg-group-chevron','aria-hidden':'true'},'⌄')]);
    listBody.id='pg-group-'+meta.id;
    let open=groupActive||read(key,'0')==='1';
    const sync=()=>{header.dataset.open=open?'1':'0';header.setAttribute('aria-expanded',String(open&&!shell.classList.contains('pg-compact')));listBody.hidden=!open;};
    sync();header.addEventListener('click',()=>{
     if(shell.classList.contains('pg-compact')&&!narrow.matches){open=true;save('compact','0');save(key,'1');sync();refreshCompact();header.scrollIntoView({block:'nearest'});return;}
     open=!open;save(key,open?'1':'0');sync();
    });
    list.append(header,listBody);nav.append(list);
   }
  }
  if(!pro&&current('admin/pon/setup'))document.getElementById('pg-crumb').textContent=tr('光猫与上网 / 光纤状态 / 首次配置向导','Optical & Internet / Optical status / First configuration wizard');
  else if(active.length)document.getElementById('pg-crumb').textContent=active.at(-1);
  let contextual=null;
  if(!pro&&current('admin/pon/status')&&visible(tree,'admin/pon/setup'))contextual=()=>page.action(tr('首次配置向导','First configuration wizard'),L.url('admin/pon/setup'),'settings',true);
  if(pro&&(current('admin/pon/config')||current('admin/pon/hardware'))&&visible(tree,'admin/pon/calibration'))contextual=()=>page.action(tr('校准与身份分区恢复','Calibration and identity restore'),L.url('admin/pon/calibration'),'shield',false);
  const entries=searchRoutes(tree,hasPlugins);
  if(!navOnly){this.renderTabs(tree);page.installNative({action:contextual});buildBottom(tree);window.addEventListener('hashchange',()=>search.install(entries));search.install(entries);}
  buildGlobalActions(tree,entries,()=>{
   const next=read('mode','ordinary')==='pro'?'pro':'ordinary';
   if(current(HOME)){this.render(tree,hasPlugins,true);document.dispatchEvent(new CustomEvent('ponwrt-mode-change'));return;}
   const target=routes.target(tree,next,actualPath());
   if(!target){save('mode',mode);return;}
   if(typeof poll.stop==='function')poll.stop();
   if(target===actualPath())location.reload();else location.assign(L.url(...target.split('/')));
  });
 },
 renderTabs(tree){
  const container=document.getElementById('tabmenu');if(!container)return;
  container.replaceChildren();
  const ordinary=document.documentElement.dataset.pgMode!=='pro';
  container.toggleAttribute('data-pg-route-tabs',ordinary);
  if(ordinary){container.setAttribute('role','navigation');container.setAttribute('aria-label',tr('本页标签','Section navigation'));}else{container.removeAttribute('role');container.removeAttribute('aria-label');}
  let parts=L.env.dispatchpath||[], depth=routes.isUnder(parts.join('/'),routes.B.slice(0,-1))?5:3,
      path=parts.slice(0,depth).join('/'),node=lookup(tree,path),index=depth;
  while(node){
   const children=ui.menu.getChildren(node);if(!children.length)break;
   const ul=E('ul',{'class':ordinary?'pg-route-tabs':'tabs'});let selected=null;
   for(const child of children){if(!visible(tree,path+'/'+child.name))continue;const a=child.name===parts[index],label=path==='admin/network/iptv'&&child.name==='advanced'?tr('HTTP 高级','Advanced HTTP'):_(child.title);ul.append(E('li',{'class':a?'active':''},E('a',{'href':L.url(...path.split('/'),child.name),'title':_(child.title),'aria-current':a?'page':null},label)));if(a)selected=child;}
   if(!ul.children.length)break;container.append(ul);container.style.display='';
   if(!selected)break;node=selected;path+='/'+selected.name;index++;
  }
 }
});
