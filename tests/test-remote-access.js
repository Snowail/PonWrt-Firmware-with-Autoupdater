'use strict';
/* Exercise the exact pinned Aurora renderer, LuCI menu filtering and view
 * save/reset methods with isolated DOM/ACL/filesystem fixtures. No router. */
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const root=process.argv[2],source=process.argv[3];
assert(root&&source,'usage: node test-remote-access.js staged-root pinned-source-dir');
const lock=JSON.parse(fs.readFileSync(path.join(__dirname,'../tools/remote-access/inputs.json'),'utf8'));
const digest=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
for(const [p,h] of Object.entries(lock.navigation_source_sha256))assert.equal(digest(path.join(source,p)),h,p);
for(const [p,h] of Object.entries(lock.zerotier_package.pinned_source_sha256))assert.equal(digest(path.join(source,p)),h,p);
const apps=['ddns','natmap','xfrpc','zerotier'],parent='admin/services/remote-access';
const old={ddns:'admin/services/ddns',natmap:'admin/services/natmap',xfrpc:'admin/services/xfrpc',zerotier:'admin/vpn/zerotier'};
const views={ddns:'ddns/overview',natmap:'natmap',xfrpc:'xfrpc',zerotier:'zerotier/config'};
const specs={};
for(const [p,h] of Object.entries(lock.menu_sha256)){
 const f=path.join(root,p);assert.equal(digest(f),h,p);
 for(const [k,v] of Object.entries(JSON.parse(fs.readFileSync(f,'utf8')))){assert(!specs[k],k);specs[k]=v;}
}
const d=fs.readFileSync(path.join(source,'modules/luci-base/ucode/dispatcher.uc'),'utf8');
assert(d.includes("case 'alias':")&&d.includes("dispatch(http, [ ...split(action.path, '/')"));
assert(d.includes("check_acl_depends(cacl, session?.acls?."));
assert(d.includes("if (!child.satisfied)")&&d.includes('child.title && type(child.action)'));
const uiSource=fs.readFileSync(path.join(source,'modules/luci-base/htdocs/luci-static/resources/ui.js'),'utf8');
const getStart=uiSource.indexOf('\tgetChildren(node) {');
const getEnd=uiSource.indexOf('\n\t}\n});',getStart);
assert(getStart>=0&&getEnd>getStart);
const theme=fs.readFileSync(path.join(source,'menu-aurora-source.js'),'utf8');
const renderTabs=theme.slice(theme.indexOf('  renderTabs(tree) {'),theme.indexOf('  // Re-marks every nav surface'));
const rtStart=theme.indexOf('  renderTabMenu(tree, url, level = 0) {'),rtEnd=theme.indexOf('\n  },',rtStart)+5;assert(rtEnd>rtStart);
const renderTabMenu=theme.slice(rtStart,rtEnd);
class N{constructor(tag,attrs={},children=[]){this.tag=tag;this.attrs=attrs;this.children=children;this.style={};}appendChild(x){this.children.push(x);return x;}}
const E=(tag,a,c)=>new N(tag,a||{},c||[]);
const ctx={L:{env:{dispatchpath:[]},isObject:v=>v!=null&&typeof v==='object',naturalCompare:(a,b)=>a.localeCompare(b),url:(...parts)=>'/cgi-bin/luci/'+parts.join('/')},ui:{menu:{}},document:{querySelector:()=>container},E,_:x=>x};
let container;const reader=vm.runInNewContext('({'+uiSource.slice(getStart,getEnd+3)+'})',ctx);
const renderer=vm.runInNewContext('({'+renderTabs+renderTabMenu+'})',ctx);
ctx.ui.menu.getChildren=reader.getChildren.bind(ctx.ui.menu);
function treeFor(present,grants,readOnly=false){
 const files=new Set();
 for(const a of present){const k=parent+'/'+a;Object.keys(specs[k].depends.fs).forEach(f=>files.add(f));if(a==='zerotier')Object.keys(specs[k+'/interface'].depends.fs).forEach(f=>files.add(f));}
 const tree={children:{},satisfied:true};
 for(const [route,spec] of Object.entries(specs)){
  let n=tree;for(const s of route.split('/')){n.children??={};n=n.children[s]??={children:{},satisfied:true};}
  Object.assign(n,spec);
  const dep=spec.depends||{},fsSet=Array.isArray(dep.fs)?dep.fs:[dep.fs||{}];
  n.satisfied=fsSet.some(x=>Object.keys(x).every(f=>files.has(f)))&&(dep.acl||[]).every(a=>grants.includes(a));
  if(dep.uci?.zerotier&&!present.includes('zerotier'))n.satisfied=false;
  if(readOnly&&dep.acl)n.readonly=true;
 }
 return tree;
}
function node(t,route){return route.split('/').reduce((p,k)=>p?.children?.[k],t);}
const allGrants=apps.map(a=>'luci-app-'+a);
let count=0;
for(let mask=0;mask<16;mask++){
 const present=apps.filter((a,i)=>mask&(1<<i));
 for(let permissions=0;permissions<16;permissions++){
  const allowed=apps.filter((a,i)=>permissions&(1<<i));const grants=allowed.map(a=>'luci-app-'+a);
  const t=treeFor(present,grants);
  ctx.ui.menu.menu=t;
  const p=node(t,parent),expected=apps.filter(a=>present.includes(a)&&allowed.includes(a));
  assert.deepEqual(Array.from(ctx.ui.menu.getChildren(p),n=>n.name),expected);
  assert.equal(p.satisfied,present.length>0);
  for(const a of apps){
   const o=node(t,old[a]),canonical=node(t,parent+'/'+a);
   assert.equal(o.title,undefined);
   assert.equal(o.action.type,'alias');assert.equal(o.action.path,parent+'/'+a);
   assert.deepEqual(o.depends.acl,canonical.depends.acl);
   assert.equal(o.satisfied,canonical.satisfied);
   if(a==='zerotier'){
    for(const c of ['config','interface']){
      const legacy=node(t,old[a]+'/'+c),target=node(t,parent+'/'+a+'/'+c);
      assert.equal(legacy.title,undefined);assert.equal(legacy.action.path,parent+'/'+a+'/'+c);assert.equal(legacy.satisfied,target.satisfied);
    }
   }
  }
  // Actual pinned renderer creates one tab bar, plus ZeroTier native second
  // bar when config/interface selected. No extra form containers are made.
  for(const a of expected){
    ctx.L.env.dispatchpath=(parent+'/'+a+(a==='zerotier'?'/config':'')).split('/');
    container=new N('div');renderer.renderTabs(t);
    assert.equal(container.children.length,a==='zerotier'?2:1);
    const labels=container.children[0].children.map(x=>x.children[0].attrs.href);
    assert.deepEqual(Array.from(labels),expected.map(x=>ctx.L.url(parent,x)));
    assert.equal(container.children[0].children.filter(x=>x.attrs.class.endsWith(' active')).length,1);
    if(a==='zerotier')assert.deepEqual(Array.from(container.children[1].children,x=>x.children[0].attrs.href),['config','interface'].map(x=>ctx.L.url(parent+'/zerotier',x)));
  }
  count++;
 }
}
const actual=treeFor(apps,allGrants,true);ctx.ui.menu.menu=actual;
assert(ctx.ui.menu.getChildren(node(actual,parent)).every(n=>n.readonly));
assert.deepEqual(Array.from(ctx.ui.menu.getChildren(node(actual,'admin/services')),n=>n.name),['remote-access']);
assert.equal(ctx.ui.menu.getChildren(node(actual,'admin/vpn')).length,0);
console.log('PASS actual pinned LuCI getChildren + Aurora renderTabs; '+count+' package/ACL combinations, old aliases hidden, four native tabs, ZeroTier two nested tabs, read-only gate');
// Native views remain exact bytes. Evaluate their real modules with fixture
// runtime methods. Their unmodified base on-page save/reset methods operate
// only on current maincontent; Save&Apply uses LuCI global staged queue.
const loaded=[];
for(const a of apps){
 const view=views[a],p='www/luci-static/resources/view/'+view+'.js';
 const raw=fs.readFileSync(path.join(root,p),'utf8');
 assert(raw.includes("new form.Map('"+a+"'"),p);
 const ctx={view:{extend:x=>x},rpc:{declare:()=>()=>Promise.resolve({})},_:x=>x};
 const module=vm.runInNewContext('(function(){'+raw+'\n})()',ctx);
 for(const op of ['handleSave','handleSaveApply','handleReset'])assert.equal(module[op],undefined,a+' inherits native '+op);
 loaded.push(a);
}
const ztInterface=vm.runInNewContext('(function(){'+fs.readFileSync(path.join(root,'www/luci-static/resources/view/zerotier/interface.js'),'utf8')+'\n})()', {view:{extend:x=>x},_:x=>x});
for(const op of ['handleSave','handleSaveApply','handleReset'])assert.equal(ztInterface[op],null);
const luci=fs.readFileSync(path.join(source,'luci.js'),'utf8');
function method(name){const start=luci.indexOf('\t\t'+name+'('),end=luci.indexOf('\n\t\t},',start);assert(start>=0&&end>start);return luci.slice(start,end+5);}
const calls=[];let active;
const native=vm.runInNewContext('({'+['handleSave','handleSaveApply','handleReset'].map(method).join('\n')+'})',{
 document:{getElementById:id=>{assert.equal(id,'maincontent');return {querySelectorAll:sel=>{assert.equal(sel,'.cbi-map');return [{app:active}]}}}},
 DOM:{callClassMethod:(m,op)=>{calls.push([m.app,op]);return Promise.resolve();}},
 classes:{ui:{changes:{apply:flag=>calls.push(['native-global-apply',flag])}}}
});
(async()=>{
 for(const a of loaded){active=a;calls.length=0;await native.handleSave();assert.deepEqual(calls,[[a,'save']]);calls.length=0;await native.handleReset();assert.deepEqual(calls,[[a,'reset']]);calls.length=0;await native.handleSaveApply(null,'0');assert.deepEqual(calls,[[a,'save'],['native-global-apply',true]]);}
 console.log('PASS actual four unchanged view modules inherit native per-page save/reset; native Save&Apply queue retained; ZeroTier info read-only');
})().catch(e=>{console.error(e);process.exitCode=1});
