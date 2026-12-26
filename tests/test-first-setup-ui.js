'use strict';
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const base = __dirname + '/../overlay/www/luci-static/resources/';
const viewSrc = readFileSync(base + 'view/system/ponwrt-setup.js', 'utf8');
const noticeSrc = readFileSync(base + 'ponwrt/setup-notice.js', 'utf8');
function E(tag, attrs={}, children=[]) {
    return {tag, attrs: attrs || {}, children: Array.isArray(children) ? children : [children]};
}
function walk(node, visitor) {
    if (node && typeof node === 'object') { visitor(node); (node.children || []).forEach(n => walk(n,visitor)); }
}
function text(node) {
    return node && typeof node === 'object' ? (node.children || []).map(text).join(' ') : String(node ?? '');
}
function button(node, label) {
    let found;
    walk(node,n=>{if(n.tag==='button' && text(n)===label) found=n;});
    assert(found,label);return found;
}
function findLink(node, href) {
    let found;
    walk(node,n=>{if(n.tag==='a' && n.attrs.href===href) found=n;});
    assert(found,href);return found;
}
const tick = () => new Promise(resolve => setImmediate(resolve));
const data = {
    state:'pending',supported:true,profile:'nokia_xg-040g-md-ubi',soc:'an7581',source:'bosa-ri',
    targets:[{name:'bosa',type:'ubi',expected_bytes:262144,status:'present'},
             {name:'ri',type:'ubi',expected_bytes:262144,status:'length-mismatch'}],
    pon:{mode:'xgspon',calibration:'ready',line:'operational',registration:'O5',phy:'yes',service:'yes'},
    wan:{up:'yes',available:'yes',address:'yes',default_route:'yes',dns:'yes'}
};
function fixture(writable, initial=data, lang='zh-cn') {
    const calls=[], notifications=[];
    const rpc = {declare: spec => {
        assert.equal(spec.object,'ponwrt.setup');
        return async (...args) => {
            calls.push([spec.method,args]);
            if (spec.method==='mark') return {ok:true};
            if (spec.method==='status') return {...initial};
            if (spec.method==='intro') return {state:initial.state};
            throw new Error('Unexpected RPC');
        };
    }};
    const L={url:(...parts)=>'/'+parts.join('/'),hasViewPermission:()=>writable,env:{dispatchpath:['admin','status','overview']}};
    const dom={content:(node,children)=>{node.children=Array.isArray(children)?children:[children];}};
    const ui={addNotification:(title,body,style)=>notifications.push({title,body,style})};
    const document={documentElement:{lang},createTextNode:s=>s};
    const view=new Function('view','rpc','ui','dom','E','L','document',viewSrc)({extend:x=>x},rpc,ui,dom,E,L,document);
    const notice=new Function('baseclass','rpc','ui','E','L','document',noticeSrc)({extend:x=>x},rpc,ui,E,L,document);
    return {view,notice,calls,notifications,L};
}
async function test() {
    let f=fixture(true), initial=await f.view.load(), page=f.view.render(initial);
    assert.match(text(page),/nokia_xg-040g-md-ubi/);
    assert.match(text(page),/10\.0\.0\.1/);
    assert.deepEqual(f.calls,[['status',[]]]);
    findLink(page,'/admin/system/admin');
    button(page,'English').attrs.click();
    assert.match(text(page),/First setup guide/);
    button(page,'简体中文').attrs.click();
    button(page,'下一步').attrs.click();
    assert.match(text(page),/bosa/);
    assert.match(text(page),/262144 B/);
    assert.match(text(page),/镜像长度与预期不同/);
    assert.match(text(page),/恢复操作：尚未开放/);
    assert(!text(page).includes('上传并写入'));
    button(page,'下一步').attrs.click();
    findLink(page,'/admin/pon/config');
    findLink(page,'/admin/pon/status');
    button(page,'下一步').attrs.click();
    findLink(page,'/admin/network/network');
    button(page,'下一步').attrs.click();
    assert.match(text(page),/O5/);
    assert.match(text(page),/物理层就绪/);
    assert.deepEqual(f.calls,[['status',[]]]);
    await button(page,'重新检查').attrs.click();
    await tick();
    assert.deepEqual(f.calls,[['status',[]],['status',[]]]);
    await button(page,'完成向导（仅关闭提示）').attrs.click();
    await tick();
    assert.deepEqual(f.calls,[['status',[]],['status',[]],['mark',['complete']]]);
    assert.match(text(page),/已关闭首次提示/);
    f=fixture(true);
    page=f.view.render(await f.view.load());
    await button(page,'稍后继续（关闭首页提示）').attrs.click();
    await tick();
    assert.deepEqual(f.calls,[['status',[]],['mark',['skipped']]]);
    f=fixture(false);
    page=f.view.render(await f.view.load());
    assert.match(text(page),/只读会话/);
    for(let i=0;i<4;i++) button(page,'下一步').attrs.click();
    assert.throws(()=>button(page,'完成向导（仅关闭提示）'));
    assert.throws(()=>button(page,'稍后继续（关闭首页提示）'));
    assert.deepEqual(f.calls,[['status',[]]]);
    f=fixture(true,{state:'quiet',supported:false,targets:[]},'en');
    page=f.view.render(await f.view.load());
    assert.match(text(page),/Could not strictly identify/);
    button(page,'Next').attrs.click();
    assert.match(text(page),/Unknown hardware or layout/);
    assert.match(text(page),/Restore action: not available/);
    assert(!text(page).includes('262144'));
    f=fixture(true); f.L.env.dispatchpath=['admin','pon','setup']; await f.notice.start();
    assert.equal(f.notifications.length,0); assert.deepEqual(f.calls,[]);
    for (const state of ['pending','quiet','skipped','complete']) {
        f=fixture(true,{...data,state});
        await f.notice.start();
        assert.equal(f.notifications.length,state==='pending'?1:0);
        if(state==='pending') findLink(f.notifications[0].body,'/admin/pon/setup');
        assert.deepEqual(f.calls,[['intro',[]]]);
    }
    console.log('PASS five-step LuCI guide, bilingual display, refresh, read-only role, explicit mark and passive intro.');
}
test().catch(e=>{console.error(e);process.exitCode=1;});
