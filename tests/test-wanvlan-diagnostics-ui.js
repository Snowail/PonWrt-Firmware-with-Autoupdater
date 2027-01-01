'use strict';
/* Real Chromium/DOM with native LuCI view code loaded unchanged. Only rpcd,
 * LuCI shared primitives and hardware state are fixture boundaries. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');const base=path.join(__dirname,'../overlay/www/luci-static/resources');
const source=n=>fs.readFileSync(path.join(base,n+'.js'),'utf8');
const menu=JSON.parse(fs.readFileSync(path.join(__dirname,'../overlay/usr/share/luci/menu.d/luci-app-ponwrt-diagnostics.json'),'utf8'));
const route=menu['admin/pon/connection-diagnostics'];
assert.equal(route.action.path,'ponwrt/connection-diagnostics');
assert.deepEqual(route.depends.acl,['luci-app-ponwrt-diagnostics']);
const scripts=[source('ponwrt/wan-vlan'),source('view/'+route.action.path)];
(async()=>{const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM||'/usr/bin/chromium',args:['--no-sandbox']});
try{for(const [writable,pro,width] of [[true,false,1440],[true,true,1440],[false,false,390],[false,true,390]]){const page=await browser.newPage({viewport:{width,height:850}});
const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.setContent('<html lang="zh-cn"><body><main></main><aside></aside></body></html>');
await page.evaluate(({scripts,writable,pro})=>{
 const calls=window.calls=[];let src='pon0',trial=false;const E=(tag,attr={},children=[])=>{const el=document.createElement(tag);
 for(const [name,value] of Object.entries(attr||{})){if(value==null)continue;if(typeof value==='function')el.addEventListener(name,value);
 else el.setAttribute(name,String(value));}const add=v=>{if(Array.isArray(v)) v.forEach(add);else if(v!=null) el.append(v);};add(children);return el;};
 const dom={content:(el,nodes)=>{el.replaceChildren();el.append(...(Array.isArray(nodes)?nodes:[nodes]).filter(n=>n!=null));}};
 const ui={showModal:(title,nodes)=>dom.content(document.querySelector('aside'),[E('h3',{},title),...nodes]),hideModal:()=>document.querySelector('aside').replaceChildren(),addNotification:()=>{}};
 const status={supported:true,profile:'nokia_xg-040g-md-ubi',soc:'an7581',targets:[],pon:{},wan:{},state:'quiet'};
 const rpc={declare:spec=>async(...args)=>{calls.push([spec.object,spec.method,...args]);const m=spec.method;
 if(spec.object==='session')return writable;if(spec.object==='ponwrt.setup')return status;
 if(spec.object==='ponwrt.wanvlan'){
  if(m==='status')return{ok:true,device:src,proto:'pppoe',vid:src==='pon0'?'':'81'};
  if(m==='preview')return {ok:true,expect:'checked',plan:{old:src,target:'pon0.'+args[0],vid:args[0],create:true,change:true,wan6:true}};
  if(m==='apply'){trial=true;return {ok:true,token:'private',seconds:90};}
  if(m==='confirm'||m==='rollback'){if(!trial||args[0]!=='private')throw Error('bad token');trial=false;src=m==='confirm'?'pon0.81':'pon0';return {ok:true};}}
 if(spec.object==='ponwrt.diagnostics'){
  if(m==='tools')return {ok:true,tools:{ping:true,ping6:true,traceroute:true,traceroute6:true,dig:true,iperf3:true},vlan:{available:true,configured:[81],probe:true}};
  if(m==='vlan_probe'){await new Promise(r=>setTimeout(r,120));return{ok:true,vid:Number(args[0]),state:args[0]==='81'?'skipped':args[0]==='82'?'offer':'silent'};}
  if(m==='vlan_observe')return{ok:true,frames:3,limit:256,omitted:0,rows:[{id:'81',outer:81,frames:2,protocols:{pado:1,igmp:1}},{id:'4035',outer:4035,frames:1,protocols:{multicast4:1}}],configured:[81]};
  if(m==='run')return {ok:true,code:0,output:'result: <b>literal</b>'};}
 throw new Error(JSON.stringify(spec));
 }};
 const view={extend:x=>x},L={hasViewPermission:()=>writable,url:(...v)=>'/'+v.join('/')};
 const mod=new Function('baseclass','rpc','dom','ui','E',scripts[0])(view,rpc,dom,ui,E);
 // Fixture boundary: Graphite supplies the real shared heading/card components and mode.
 const pgPage={isPro:()=>pro,header:(title,subtitle,actions=[])=>E('header',{class:'pg-page-header'},[E('h2',{},title),E('p',{},subtitle),actions]),card:(title,description,children)=>E('section',{class:'pg-card pg-section'},[E('h3',{},title),description&&E('p',{},description),children])};
 const legacyVlan={load:()=>Promise.resolve({}),render:()=>mod.render(true,true)};
 const d=new Function('view','rpc','dom','E','L','pgPage','net',scripts[1])(view,rpc,dom,E,L,pgPage,{styles:()=>E('div')});
 window.mount=async k=>{const v=k==='legacy-vlan'?legacyVlan:d;document.querySelector('main').replaceChildren(v.render(await v.load()));};
 return window.mount('legacy-vlan');
},{scripts,writable,pro});
const button=n=>page.getByRole('button',{name:n,exact:true});
await button('读取当前绑定').click();const select=page.locator('main select');await select.selectOption('tag');await page.getByPlaceholder('1–4094').fill('81');
await button('预览变更').click();await page.getByText('pon0 → pon0.81',{exact:false}).waitFor();
assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='apply').length),0);
if(writable){await button('试用 90 秒…').click();await button('开始试用').click();assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='apply').length),0);
 await page.locator('aside input[type=checkbox]').check();await button('开始试用').click();await button('验证通过，保留').click();await button('读取当前绑定').click();await page.getByText('当前绑定：pon0.81 · pppoe',{exact:true}).waitFor();
}else assert.equal(await button('试用 90 秒…').count(),0);
await page.evaluate(()=>mount('diag'));
assert.equal(await page.locator('main .pg-page-header h2').textContent(),'连接诊断');
assert.deepEqual(await page.locator('main .pg-card h3').allTextContents(),['诊断工具','结果','业务 VLAN 观察']);
assert.equal(await page.getByLabel('地址族',{exact:true}).count(),pro?1:0);
assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='vlan_observe').length),0);
assert.equal(await button('观察业务 VLAN').isDisabled(),!writable);
if(writable){
 await button('观察业务 VLAN').click();await page.getByText('IGMP × 1 · PPPoE 发现应答 × 1',{exact:true}).waitFor();
 await page.getByText('4035',{exact:true}).waitFor();
 assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='vlan_observe').length),1);
}
assert.equal(await button('探测 PPPoE').isDisabled(),!writable);
assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='vlan_probe').length),0);
if(writable){
 const candidates=page.getByLabel('候选 VLAN',{exact:true});
 await candidates.fill('1,2,3,4,5,6,7');await button('探测 PPPoE').click();
 await page.getByText('请输入 1–6 个不同的 VLAN ID（1–4094），用逗号分隔。',{exact:true}).waitFor();
 assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='vlan_probe').length),0);
 await candidates.fill('81,82,83');await button('探测 PPPoE').click();
 await page.getByText('探测完成。',{exact:true}).waitFor();
 await page.getByText('已有配置，跳过',{exact:true}).waitFor();
 await page.getByText('收到 PPPoE 应答',{exact:true}).waitFor();
 await page.getByText('本次暂无应答',{exact:true}).waitFor();
 await candidates.fill('84,85,86');await button('探测 PPPoE').click();
 await button('停止探测').click();await page.getByText('已停止。',{exact:true}).waitFor();
 assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='vlan_probe').length),4);
}
await page.getByLabel('测试目标',{exact:true}).fill('::1');
if(writable){
 await button('运行').click();await page.getByText('result: <b>literal</b>',{exact:false}).waitFor();
 assert.deepEqual(await page.evaluate(()=>calls.filter(c=>c[1]==='run').at(-1).slice(0,6)),['ponwrt.diagnostics','run','ping','::1','6','A']);
 await page.getByLabel('工具',{exact:true}).selectOption('traceroute');
 await page.getByLabel('测试目标',{exact:true}).fill('router.example');
 if(pro)await page.getByLabel('地址族',{exact:true}).selectOption('6');
 await button('运行').click();await page.getByText('result: <b>literal</b>',{exact:false}).waitFor();
 assert.deepEqual(await page.evaluate(()=>calls.filter(c=>c[1]==='run').at(-1).slice(0,6)),['ponwrt.diagnostics','run','traceroute','router.example',pro?'6':'4','A']);
 await page.getByLabel('工具',{exact:true}).selectOption('dig');
 assert.equal(await page.getByLabel('记录类型',{exact:true}).count(),pro?1:0);
 if(pro)await page.getByLabel('记录类型',{exact:true}).selectOption('AAAA');
 await button('运行').click();await page.getByText('result: <b>literal</b>',{exact:false}).waitFor();
 assert.deepEqual(await page.evaluate(()=>calls.filter(c=>c[1]==='run').at(-1).slice(0,6)),['ponwrt.diagnostics','run','dig','router.example','4',pro?'AAAA':'A']);
}else assert.equal(await button('运行').isDisabled(),true);
await page.getByLabel('工具',{exact:true}).selectOption('iperf3');
await page.getByLabel('测试目标',{exact:true}).fill('server.example');
assert.equal(await page.getByLabel('服务端端口',{exact:true}).count(),1);
assert.equal(await page.getByLabel('TCP 目标速率上限',{exact:true}).count(),1);
assert.equal(await page.getByLabel('方向',{exact:true}).count(),1);
if(writable){
 if(pro)await page.getByLabel('地址族',{exact:true}).selectOption('4');{await page.getByLabel('服务端端口',{exact:true}).fill('5202');await page.getByLabel('TCP 目标速率上限',{exact:true}).selectOption('100M');await page.getByLabel('方向',{exact:true}).selectOption('down');}
 const before=await page.evaluate(()=>calls.filter(c=>c[1]==='run').length);
 await button('运行').click();assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='run').length),before);
 await page.getByLabel('测试授权',{exact:true}).check();await page.getByLabel('测试目标',{exact:true}).fill('new-server.example');
 assert.equal(await page.getByLabel('测试授权',{exact:true}).isChecked(),false);
 await button('运行').click();assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='run').length),before);
 await page.getByLabel('测试授权',{exact:true}).check();await button('运行').click();await page.getByText('result: <b>literal</b>',{exact:false}).waitFor();assert.equal(await page.locator('pre b').count(),0);
 assert.deepEqual(await page.evaluate(()=>calls.filter(c=>c[1]==='run').at(-1).slice(0,10)),['ponwrt.diagnostics','run','iperf3','new-server.example','4','A','5202','100M','down',true]);
}else{assert.equal(await button('运行').isDisabled(),true);assert.equal(await page.evaluate(()=>calls.filter(c=>c[1]==='run').length),0);}
assert.deepEqual(errors,[]);await page.close();}
console.log('PASS Chromium legacy standalone VLAN preview/consent/confirm/persistence; one canonical diagnostic entry and shared page header/cards in Basic/Pro, all four real RPC workflows, iperf3 target port, bounded rate and direction in Basic and Pro, IPv6 auto-selection, target-specific consent and read-only permissions.');}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
