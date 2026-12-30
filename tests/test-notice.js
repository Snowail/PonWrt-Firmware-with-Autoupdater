'use strict';
const assert=require('node:assert/strict'),{readFileSync}=require('node:fs');
const source=readFileSync(__dirname+'/../overlay/www/luci-static/resources/ponwrt/notice.js','utf8');
async function test(){
 let tick,record,banner,count=0,modal;const saved=new Map();
 const fs={read:async p=>{if(p==='/etc/ponwrt-version')return 'device=router\nbuilt=local\n';assert.equal(p,'/etc/ponwrt-update.state');if(!record)throw Error('No cache');return record;}};
 const poll={add(fn,sec){assert.equal(sec,60);tick=fn;}};
 const E=(tag,attrs,children)=>({tag,attrs,children});
 const ui={addNotification(title,body,style){assert.match(title,/固件/);assert.equal(style,'warning');count++;banner=body;return {remove(){banner=null;}};},showModal(title,body){modal={title,body};},hideModal(){modal=null;}};
 const L={url:(...p)=>'/'+p.join('/')},document={createTextNode:text=>({text})},storage={getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v)};
 const create=()=>new Function('baseclass','fs','poll','ui','E','L','document','localStorage',source)({extend:o=>o},fs,poll,ui,E,L,document,storage);
 let app=create();app.start();await new Promise(r=>setImmediate(r));assert.equal(count,0);
 const payload='功能改进\n- 修复 <img src=x onerror=alert(1)>\n<script>NO EXECUTE</script>';
 record='router/local\n1234567890\nv2\nv2\nrelease-v2\n'+payload+'\n';await tick();await tick();assert.equal(count,1);
 // Only explicitly built text nodes, not HTML, render remote notes.
 let actions=banner.children[1].children;actions[0].attrs.click();assert.equal(banner,null);
 assert.match(modal.title,/更新公告/);assert.equal(modal.body[1].children[0].text,payload);
 assert.equal(modal.body[2].children[2].attrs.href,'/admin/system/flash#ponwrt-update');
 await tick();assert.equal(count,1);
 app=create();app.start();await new Promise(r=>setImmediate(r));await tick();assert.equal(count,1,'read persists after reload');
 record=record.replace('release-v2','release-v3');await tick();assert.equal(count,2,'same display but new tag must announce');
 banner.children[1].children[2].attrs.click();await tick();assert.equal(banner,null);assert.equal(count,2);
 record='router/local\n1234567891\n\nv3\nrelease-v3\n';await tick();assert.equal(count,2);
 record='router/other\n1234567892\nv4\nv4\nrelease-v4\n';await tick();assert.equal(banner,null);
 record='router/local\n1234567893\nv5\nv5\n';await tick();assert.equal(count,3,'legacy 4-line state remains readable');
 banner.children[1].children[0].attrs.click();assert.match(modal.body[1].children[0].text,/未提供/);
 console.log('PASS persistent release tag deduplication, mark read, new tag, no update, legacy cache and inert untrusted notes');
}
test().catch(e=>{console.error(e);process.exitCode=1;});
