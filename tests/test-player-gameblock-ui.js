'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class N{
 constructor(tag,a={},c=[]){this.tag=tag;this.children=[];this.handlers={};Object.assign(this,a);if(a.click){delete this.click;this.handlers.click=a.click;}this.value=a.value||'';this.checked=false;c.forEach(x=>this.appendChild(x));}
 appendChild(x){this.children.push(x);if(this.tag==='select'&&this.children.length===1)this.value=x.value;return x;}
 replaceChildren(...x){this.children=x;if(this.tag==='select')this.value=x[0].value;}
 addEventListener(n,f){this.handlers[n]=f;} click(){if(!this.disabled&&this.handlers.click)this.handlers.click({currentTarget:this});} pause(){} removeAttribute(){} load(){} select(){}
}
const E=(t,a,c)=>new N(t,a||{},c||[]);
const calls=[],opened=[];
let modal=null, download=null;let result,document={createElement:E,head:{appendChild:e=>{}}};
const ctx={E,_:s=>s,URL:{createObjectURL:b=>{download=b;return 'blob:local'},revokeObjectURL:()=>{}},Blob,setTimeout:()=>{},ui:{showModal:(title,kids)=>{modal=E('div',{},kids)},hideModal:()=>{modal=null}},view:{extend:x=>x},rpc:{declare:opts=>(...a)=>{calls.push([opts.method,...a]);return Promise.resolve(result(opts.method,a));}},
 L:{hasViewPermission:()=>true,resource:x=>'/luci-static/resources/'+x,url:x=>'/cgi-bin/luci/'+x}, location:{origin:'http://10.0.0.1',hostname:'10.0.0.1'},window:{addEventListener:()=>{},open:(...a)=>opened.push(a)},navigator:{},document,confirm:()=>true};
function module(file){return vm.runInNewContext('(function(){'+fs.readFileSync(file,'utf8')+'\n})()',ctx);}
function all(root,p){let out=[];if(root instanceof N){if(p(root))out.push(root);for(const c of root.children)out.push(...all(c,p));}return out;}
function btn(root,label){const n=all(root,n=>n.tag==='button'&&(n.textContent===label||n.children[0]===label))[0];assert.ok(n,label);return n;}
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 // The management list now shares a real Basic/Pro class (tested end-to-end
 // by test-iptv-mixed-browser.py). Keep a fast source/URI negative gate here;
 // do not fake the real native loader's complex DOM or weaken gameblock.
 const shared=fs.readFileSync('package/ponwrt-iptv-ui/htdocs/luci-static/resources/ponwrt/iptv-channels.js','utf8');
 for(const file of ['package/ponwrt-iptv-ui/htdocs/luci-static/resources/view/iptv/channels.js','overlay/www/luci-static/resources/view/ponwrt/basic/services/channels.js']){
  const source=fs.readFileSync(file,'utf8');assert(source.includes("'require ponwrt.iptv-channels as channels';")&&source.includes('render:channels.render'));assert(!/mpegts|video[<"']|stream-proxy/.test(source))
 }
 assert(shared.includes('频道来源与订阅')&&shared.includes('筛选条件')&&shared.includes('批准并完成'));
 assert(!/fetch\(|["']video["']|["']audio["']|["']iframe["']/.test(shared));
 const token='a'.repeat(64),expected={ready:true,addr:'10.0.0.1'},response={ok:true,addr:'10.0.0.1',token};
 const urlctx={b:{private4:v=>v==='10.0.0.1',fail:s=>{throw Error(s)}},location:{origin:'http://10.0.0.1',hostname:'10.0.0.1'}};
 const func=shared.slice(shared.indexOf('function subURL('),shared.indexOf('return baseclass.extend('));const localURL=vm.runInNewContext(func+';subURL',urlctx);
 assert.equal(localURL(response,expected,'personal'),'http://10.0.0.1/cgi-bin/ponwrt-iptv-list?token='+token);
 urlctx.location={hostname:'router.lan',origin:'https://router.lan'};assert.equal(localURL(response,expected,'custom'),'https://router.lan/cgi-bin/ponwrt-iptv-list?source=custom&token='+token);
 for(const [r,e] of [[{...response,addr:'8.8.8.8'},expected],[{...response,token:'bad'},expected],[response,{...expected,ready:false}],[response,{...expected,addr:'10.0.0.2'}]])assert.throws(()=>localURL(r,e,'personal'));
 urlctx.location={hostname:'wan.example',origin:'https://wan.example'};assert.throws(()=>localURL(response,expected,'preset'));
 let m,root;
 calls.length=0;result=(method,args)=>method==='status'?{ok:true,active:false}:method==='preview'?{ok:true,readonly:JSON.parse(args[0]).strategy!=='dns',policy:{dae:'example'}}:{ok:true};
 ctx.baseclass=ctx.view;m=module('overlay/www/luci-static/resources/ponwrt/basic/gameblock-legacy.js');root=m.render(await m.load());assert.deepEqual(calls,[['status']]);
 btn(root,'确认并启用 DNS-only 试行规则').click();assert.equal(calls.length,1);
 const sels=all(root,n=>n.tag==='select');sels[0].value='dns';all(root,n=>n.type==='checkbox')[0].checked=true;
 btn(root,'填入 Steam 官方连接域名候选').click();btn(root,'预览').click();await tick();
 const req=JSON.parse(calls.at(-1)[1]);assert.equal(req.strategy,'dns');assert.equal(req.whole_lan,true);assert.deepEqual(req.domains,['steamcontent.com']);
 btn(root,'确认并启用 DNS-only 试行规则').click();await tick();assert.ok(!calls.some(x=>x[0]==='apply'));
 sels[0].value='dae';btn(root,'预览').click();await tick();const before=calls.length;btn(root,'确认并启用 DNS-only 试行规则').click();assert.equal(calls.length,before);
 let active=true, compatible=true, approved={profile:'Steam',mode:'update',strategy:'dns',domains:['steamcontent.com']};
 result=(method)=>{if(method==='status')return {ok:true,active,pending:active,compatible,preset:approved};if(method==='resume'){active=true;return {ok:true}}if(method==='rollback'){active=false;return {ok:true}}throw new Error(method)};
 root=m.render(await m.load());let quick=all(root,n=>n.tag==='button'&&n.textContent==='一键停用当前规则 / Disable')[0];
 assert(quick&&!quick.disabled);quick.click();await tick();assert(!active&&calls.some(x=>x[0]==='rollback'));assert.equal(quick.textContent,'一键启用已确认规则 / Enable saved policy');
 assert(quick.disabled);const beforeResume=calls.length;quick.click();assert.equal(calls.length,beforeResume);
 ctx.L.hasViewPermission=()=>false;root=m.render(await m.load());quick=all(root,n=>n.tag==='button'&&n.textContent==='一键启用已确认规则 / Enable saved policy')[0];assert(quick.disabled);
 console.log('PASS native shared IPTV source/explicit private URI boundaries and legacy gameblock preview/rollback only, no new legacy apply/resume; DAE export cannot apply');
})().catch(e=>{console.error(e);process.exit(1);});
