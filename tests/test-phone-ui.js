'use strict';
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const file = 'overlay/www/luci-static/resources/view/system/ponwrt-usb.js';
let sent=[];
function E(tag, attr={}, children) {return {tag,attr,children, value:tag==='select'?'0':'',addEventListener(){}};}
const context={E, L:{url:s=>s,hasViewPermission:()=>true}, view:{extend:x=>x},
  rpc:{declare:({method})=> (...args)=> {sent.push([method,...args]);return Promise.resolve({ok:true})}},
  ui:{createHandlerFn:(_,f)=>f,addNotification(){}}};
const page=vm.runInNewContext('(function(){'+fs.readFileSync(file,'utf8')+'})()',context);
function find(node,p) {if (!node || typeof node!=='object') return null;if(p(node))return node;
 return (Array.isArray(node.children)?node.children:[]).map(n=>find(n,p)).find(Boolean)||null}
(async()=>{
 for(const driver of ['ipheth','rndis_host','cdc_ncm','cdc_ether']){
 sent=[];
 const data={apple_usb:driver==='ipheth',apple_tools:true,modems:[{device:'ethUSB',proto:'dhcp',driver,carrier:'up',available:true}]};
 const root=page.render(data);
 const apn=find(root,n=>n.tag==='input'), save=find(root,n=>n.tag==='button'&&n.children==='保存禁用的备用接口');
 assert(apn.disabled);assert(!save.attr.disabled);await save.attr.click();
 assert.deepStrictEqual(sent,[['draft','ethUSB','dhcp','']]);assert(save.disabled);
 assert(JSON.stringify(root).includes('Trust This Computer?'));
 }
 sent=[];
 const root=page.render({apple_usb:true,apple_tools:false,modems:[{device:'ethUSB',proto:'dhcp',driver:'ipheth',carrier:'down',available:false}]});
 const save=find(root,n=>n.tag==='button'&&n.children==='保存禁用的备用接口');
 assert(save.attr.disabled); assert(JSON.stringify(root).includes('缺少配对工具'));
 await save.attr.click();assert.deepStrictEqual(sent,[]);
 const existing=page.render({draft:true,modems:[{device:'ethUSB',proto:'dhcp',driver:'ipheth',available:true}]});
 assert(find(existing,n=>n.tag==='button'&&n.children==='保存禁用的备用接口').attr.disabled);
 console.log('PASS actual LuCI render/draft entry for iPhone and 3 Android USB transports, missing tools and existing draft');
})().catch(e=>{console.error(e);process.exitCode=1});
