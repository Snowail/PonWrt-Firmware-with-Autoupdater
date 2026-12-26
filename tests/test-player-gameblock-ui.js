'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class N{
 constructor(tag,a={},c=[]){this.tag=tag;this.children=[];this.handlers={};Object.assign(this,a);this.value=a.value||'';this.checked=false;c.forEach(x=>this.appendChild(x));}
 appendChild(x){this.children.push(x);if(this.tag==='select'&&this.children.length===1)this.value=x.value;return x;}
 replaceChildren(...x){this.children=x;if(this.tag==='select')this.value=x[0].value;}
 addEventListener(n,f){this.handlers[n]=f;} click(){this.handlers.click();} pause(){} removeAttribute(){} load(){} select(){}
}
const E=(t,a,c)=>new N(t,a||{},c||[]);
const calls=[],opened=[];
let result,document={createElement:E,head:{appendChild:e=>{}}};
const ctx={E,view:{extend:x=>x},rpc:{declare:opts=>(...a)=>{calls.push([opts.method,...a]);return Promise.resolve(result(opts.method,a));}},
 L:{resource:x=>'/luci-static/resources/'+x,url:x=>'/cgi-bin/luci/'+x}, location:{origin:'http://10.0.0.1',hostname:'10.0.0.1'},window:{addEventListener:()=>{},open:(...a)=>opened.push(a)},navigator:{},document,confirm:()=>true};
function module(file){return vm.runInNewContext('(function(){'+fs.readFileSync(file,'utf8')+'\n})()',ctx);}
function all(root,p){let out=[];if(root instanceof N){if(p(root))out.push(root);for(const c of root.children)out.push(...all(c,p));}return out;}
function btn(root,label){const n=all(root,n=>n.tag==='button'&&n.children[0]===label)[0];assert.ok(n,label);return n;}
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 let snapshot={ok:true,ready:true,addr:'10.0.0.1',port:4022,token:'a'.repeat(64),rows:[{name:'频道甲',group:'组甲'},{name:'频道乙',group:'组乙'}]};
 result=(method)=>method==='status'?snapshot:method==='save'?{ok:false,error:'Invalid playlist'}:{ok:true,ready:true,rows:[]};
 let m=module('package/ponwrt-iptv-ui/htdocs/luci-static/resources/view/iptv/player.js');
 let root=m.render(await m.load());assert.deepEqual(calls,[['status']]);assert.equal(all(root,n=>n.tag==='video').length,1);
 btn(root,'下载 M3U / 打开订阅').click();assert.equal(opened[0][0],'http://10.0.0.1/cgi-bin/ponwrt-iptv-list?token='+snapshot.token);
 const search=all(root,n=>n.type==='search')[0];search.value='乙';search.handlers.input();
 assert.equal(all(root,n=>n.tag==='button'&&n.children[0]==='频道甲').length,0);
 btn(root,'校验并保存 M3U').click();await tick();assert.equal(calls.at(-1)[0],'save');assert.equal(all(root,n=>n.textContent==='Invalid playlist').length,1);
 btn(root,'删除频道并撤销订阅').click();await tick();assert.equal(calls.at(-1)[0],'clear');
 calls.length=0;result=(method,args)=>method==='status'?{ok:true,active:false}:method==='preview'?{ok:true,readonly:JSON.parse(args[0]).strategy!=='dns',policy:{dae:'example'}}:{ok:true};
 m=module('overlay/www/luci-static/resources/view/network/gameblock.js');root=m.render(await m.load());assert.deepEqual(calls,[['status']]);
 btn(root,'确认并启用 DNS-only 试行规则').click();assert.equal(calls.length,1);
 const sels=all(root,n=>n.tag==='select');sels[0].value='dns';all(root,n=>n.type==='checkbox')[0].checked=true;
 btn(root,'填入 Steam 官方连接域名候选').click();btn(root,'预览').click();await tick();
 const req=JSON.parse(calls.at(-1)[1]);assert.equal(req.strategy,'dns');assert.equal(req.whole_lan,true);assert.deepEqual(req.domains,['steamcontent.com']);
 btn(root,'确认并启用 DNS-only 试行规则').click();await tick();assert.ok(calls.some(x=>x[0]==='apply'&&JSON.parse(x[1]).confirmed===true));
 sels[0].value='dae';btn(root,'预览').click();await tick();const before=calls.length;btn(root,'确认并启用 DNS-only 试行规则').click();assert.equal(calls.length,before);
 console.log('PASS independent LuCI player import/export/search/deletion and default-off gameblock explicit preview/apply; DAE export cannot apply');
})().catch(e=>{console.error(e);process.exit(1);});
