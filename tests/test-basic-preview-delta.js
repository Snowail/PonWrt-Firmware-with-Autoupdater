'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const path=require('node:path').join(__dirname,'../overlay/www/luci-static/resources/ponwrt/basic/config.js');
const cfg=vm.runInNewContext('(function(){'+fs.readFileSync(path,'utf8')+'})()',{
 baseclass:{extend:x=>x},rpc:{declare:()=>()=>{}},net:{tr:(z,e)=>z}
});
const sec=(name,type,options={})=>({'.name':name,'.type':type,...options});
const state={
 network:[sec('lan','interface',{proto:'static',ipaddr:'192.0.2.1',netmask:'255.255.255.0'}),sec('wan','interface',{username:'secret-user',password:'secret-pass'})],
 dhcp:[sec('lan','dhcp',{interface:'lan',start:'100',limit:'150',ra:'server'}),sec('d','dnsmasq',{noresolv:'1',server:['127.0.0.1#6053']})],
 smartdns:[sec('policy','ponwrt-policy',{enabled:'1',learned:'1',presets_initialized:'1'}),sec('abc','ponwrt-rule',{domain:'taobao.com',kind:'forward',target:'223.5.5.5',enabled:'1'}),sec('def','ponwrt-upstream',{ip:'119.29.29.29',proto:'udp',port:'53'})],
 firewall:[sec('old','rule',{name:'Workstation',enabled:'1',proto:['tcp','udp']})]
};
const norm=ops=>cfg.normalizedOperations(state,ops),rows=ops=>cfg.previewRows(state,norm(ops)),json=o=>JSON.parse(JSON.stringify(o));
assert.equal(norm([{action:'set',config:'dhcp',section:'lan',values:{start:'100',limit:'150',ra:'server',new:null}}]).length,0);
let r=rows([{action:'set',config:'dhcp',section:'lan',values:{start:'100',limit:'120',ra:'server'}}]);
assert.deepEqual(json(r[0].fields.map(x=>[x.key,x.before,x.after])),[['limit','192.0.2.249','192.0.2.219']]);
r=rows([{action:'set',config:'network',section:'wan',values:{username:'changed-user',password:'changed-pass'}}]);
assert.equal(r[0].fields.length,2);assert(!JSON.stringify(r).match(/secret-user|secret-pass|changed-user|changed-pass/));
assert(r[0].fields.every(x=>x.before==='••••••'&&x.after==='已更新（隐藏）'));
assert(!cfg.safePreviewValue('target','https://user:password@example.com/dns-query?token=abc').match(/user|password|abc/));
r=rows([cfg.addOp('firewall','rule',{name:'new',proto:['udp','tcp'],enabled:'1'},'newrule'),cfg.removeOp('firewall','old')]);
assert.equal(r[0].action,'add');assert.equal(r[1].action,'remove');assert(r[1].label.includes('Workstation'));
r=rows([{action:'set',config:'firewall',section:'old',values:{proto:['udp','tcp']}}]);assert.deepEqual(json(r[0].fields.map(x=>[x.key,x.before,x.after])),[['proto','tcp、udp','udp、tcp']]);
const replace=[cfg.removeOp('smartdns','abc'),cfg.removeOp('smartdns','def'),cfg.addOp('smartdns','ponwrt-rule',{domain:'taobao.com',kind:'forward',target:'223.5.5.5',enabled:'1'}),cfg.addOp('smartdns','ponwrt-upstream',{ip:'119.29.29.29',proto:'udp',port:'53'})];
assert.equal(rows(replace).length,0);
replace[2].values.enabled='0';r=rows(replace);assert.equal(r.length,1);assert.equal(r[0].fields[0].key,'enabled');
assert.equal(r[0].fields[0].before,'开启');assert.equal(r[0].fields[0].after,'关闭');assert(!JSON.stringify(r).includes('119.29.29.29'));
state.smartdns.push(sec('second','ponwrt-upstream',{ip:'114.114.114.114',proto:'udp',port:'53'}));
r=rows([cfg.removeOp('smartdns','def'),cfg.removeOp('smartdns','second'),cfg.addOp('smartdns','ponwrt-upstream',{ip:'114.114.114.114',proto:'udp',port:'53'}),cfg.addOp('smartdns','ponwrt-upstream',{ip:'119.29.29.29',proto:'udp',port:'53'})]);
assert.equal(r.length,1);assert.equal(r[0].fields[0].key,'order');assert(r[0].fields[0].before.startsWith('119.29.29.29')&&r[0].fields[0].after.startsWith('114.114.114.114'));
console.log('PASS changed-only preview model: no-op, DHCP bounds, masked secrets, lists, add/remove, managed DNS');
