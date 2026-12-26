'use strict';
// Test actual reviewed LuCI menu filtering and Aurora tab rendering. Backend
// dependency satisfaction is simulated using exact pinned dispatcher semantics.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const root=process.argv[2],source=process.argv[3];assert(root&&source,'usage: node tests/test-menu-layout.js root pinned-source-dir');
const lock=JSON.parse(fs.readFileSync(path.join(__dirname,'../tools/menu-layout/inputs.json'))),nav=JSON.parse(fs.readFileSync(path.join(__dirname,'../tools/remote-access/inputs.json')));
for(const [p,h] of Object.entries(nav.navigation_source_sha256))assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(source,p))).digest('hex'),h,p);
const specs={};for(const [p,h] of Object.entries(lock.menu_sha256)){const b=fs.readFileSync(path.join(root,p));assert.equal(crypto.createHash('sha256').update(b).digest('hex'),h);Object.assign(specs,JSON.parse(b));}
const uiSource=fs.readFileSync(path.join(source,'modules/luci-base/htdocs/luci-static/resources/ui.js'),'utf8'),theme=fs.readFileSync(path.join(source,'menu-aurora-source.js'),'utf8'),d=fs.readFileSync(path.join(source,'modules/luci-base/ucode/dispatcher.uc'),'utf8');
assert(d.includes("case 'alias':")&&d.includes("dispatch(http, [ ...split(action.path, '/')"));assert(d.includes("else if (kind == 'absent')")&&d.includes('if (stat(path) != null)'));
const gs=uiSource.indexOf('\tgetChildren(node) {'),ge=uiSource.indexOf('\n\t}\n});',gs);assert(gs>=0&&ge>gs);
const rs=theme.indexOf('  renderTabMenu(tree, url, level = 0) {'),re=theme.indexOf('\n  },',rs)+5;assert(re>rs);
class N{constructor(tag,attrs={},children=[]){this.tag=tag;this.attrs=attrs;this.children=children;this.style={};}appendChild(x){this.children.push(x);return x;}}
const ctx={L:{env:{dispatchpath:[]},isObject:v=>v!=null&&typeof v==='object',naturalCompare:(a,b)=>a.localeCompare(b),url:(...p)=>'/cgi-bin/luci/'+p.join('/')},ui:{menu:{}},E:(t,a,c)=>new N(t,a,c),_:x=>x};
const reader=vm.runInNewContext('({'+uiSource.slice(gs,ge+3)+'})',ctx);ctx.ui.menu.getChildren=reader.getChildren.bind(ctx.ui.menu);
const ms=theme.indexOf('  renderMainMenu(tree, url, level = 0, navigationItems = null) {'),me=theme.indexOf('\n  },',ms)+5; assert(me>ms); let container;ctx.document={querySelector:()=>container};const renderer=vm.runInNewContext('({'+theme.slice(rs,re)+theme.slice(ms,me)+'})',ctx);renderer.isActivePath=()=>false;
const node=(t,r)=>r.split('/').reduce((n,k)=>n?.children?.[k],t);
function tree(files,uci,grants){const t={children:{},satisfied:true};for(const [route,s] of Object.entries(specs)){let n=t;for(const k of route.split('/')){n.children??={};n=n.children[k]??={children:{},satisfied:true};}Object.assign(n,s);const dep=s.depends||{};n.satisfied=(Array.isArray(dep.fs)?dep.fs:[dep.fs||{}]).some(alt=>Object.entries(alt).every(([k,v])=>v==='absent'?!files.has(k):files.has(k)))&&Object.keys(dep.uci||{}).every(k=>uci.has(k))&&(dep.acl||[]).every(k=>grants.has(k));}ctx.ui.menu.menu=t;return t;}
const children=(t,r)=>{const n=node(t,r);return n?.satisfied?Array.from(ctx.ui.menu.getChildren(n),n=>n.name):[]};
const f=['/tmp/pon-board-identity.available','/usr/libexec/airoha-pon-debug','/www/luci-static/resources/view/iptv/config.js','/etc/config/udpxy','/www/luci-static/resources/view/system/ponwrt-usb.js','/etc/config/p910nd','/www/luci-static/resources/view/p910nd.js','/www/luci-static/resources/view/system/ponwrt-setup.js','/usr/libexec/rpcd/ponwrt.setup'];
const grants=['luci-app-pon','luci-app-ponwrt-iptv','luci-app-udpxy','luci-app-ponwrt-local','luci-app-p910nd','luci-app-ponwrt-setup'];let count=0;
for(let mask=0;mask<512;mask++)for(let acl=0;acl<64;acl++)for(let u=0;u<4;u++){
 const ff=new Set(f.filter((_,i)=>mask&(1<<i))),gg=new Set(grants.filter((_,i)=>acl&(1<<i))),uu=new Set(['pon','p910nd'].filter((_,i)=>u&(1<<i)));if(uu.has('pon'))ff.add('/etc/config/pon');const t=tree(ff,uu,gg);
 const pon=gg.has(grants[0])&&uu.has('pon'),wizard=ff.has(f[7])&&ff.has(f[8])&&gg.has(grants[5]);assert.deepEqual(children(t,'admin/pon'),[...(wizard?['setup']:[]),...(pon?['status','config',...(ff.has(f[0])?['hardware']:[]),...(ff.has(f[1])?['diagnostics']:[])]:[])]);
 for(const a of ['/status','/config','/hardware','/diagnostics']){const old=node(t,'admin/network/pon'+a),nw=node(t,'admin/pon'+a);assert(!old.title&&old.firstchild_ineligible);assert.equal(old.action.path,'admin/pon'+a);assert.equal(old.satisfied,nw.satisfied);}
 const oldPon=node(t,'admin/network/pon'),oldWizard=node(t,'admin/system/ponwrt_setup');assert.equal(oldPon.satisfied,pon);assert.equal(oldPon.action.path,'admin/pon/status');assert.equal(oldWizard.satisfied,wizard);assert(!oldWizard.title);assert.equal(oldWizard.action.path,'admin/pon/setup');
 const cfg=ff.has(f[2])&&gg.has(grants[1]),udp=ff.has(f[3])&&gg.has(grants[2]);assert.deepEqual(children(t,'admin/network/iptv'),ff.has(f[2])?[...(cfg?['config']:[]),...(udp?['advanced']:[])]:[]);assert.equal(node(t,'admin/services/udpxy').satisfied,udp);assert.equal(node(t,'admin/services/udpxy-native').satisfied,udp&&!ff.has(f[2]));assert(!node(t,'admin/services/udpxy').title);
 const devices=ff.has(f[4])&&gg.has(grants[3]),printer=ff.has(f[5])&&ff.has(f[6])&&gg.has(grants[4])&&uu.has('p910nd');assert.deepEqual(children(t,'admin/system/usb'),[...(devices?['devices']:[]),...(printer?['printer']:[])]);
 for(const [old,nw] of [['admin/system/ponwrt_usb','admin/system/usb/devices'],['admin/system/p910nd','admin/system/usb/printer']]){assert(!node(t,old).title);assert.equal(node(t,old).satisfied,node(t,nw).satisfied);assert.equal(node(t,old).action.path,nw);}count++;
}
const t=tree(new Set([...f,'/etc/config/pon']),new Set(['pon','p910nd']),new Set(grants));
for(const [r,expected] of [['admin/pon',['setup','status','config','hardware','diagnostics']],['admin/network/iptv',['config','advanced']],['admin/system/usb',['devices','printer']]]){assert.deepEqual(children(t,r),expected);ctx.L.env.dispatchpath=r.split('/').concat(expected[0]);container=new N('div');const tab=r==='admin/pon'?renderer.renderMainMenu(node(t,r),r,1):renderer.renderTabMenu(node(t,r),r,0);assert.deepEqual(Array.from(tab.children,n=>n.children[0].attrs.href),expected.map(v=>'/cgi-bin/luci/'+r+'/'+v));}
console.log(`PASS ${count} pinned LuCI navigation dependency/ACL cases + native Aurora tab renderer and original route aliases`);
