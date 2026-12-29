'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),net=require('node:net'),path=require('node:path');
const cfg={list:v=>Array.isArray(v)?v:typeof v==='string'&&v?v.split(/\s+/):[],canonical:v=>JSON.stringify(v),ip4:s=>net.isIP(s)===4?s.split('.').reduce((a,v)=>a*256+Number(v),0):null};
const model=new Function('baseclass','cfg','dns',fs.readFileSync(path.join(__dirname,'../overlay/www/luci-static/resources/ponwrt/basic/firewall-model.js'),'utf8'))({extend:x=>x},cfg,{address:v=>net.isIP(v)?{family:net.isIP(v)}:null});
const sec=(kind,id,options)=>({'.type':kind,'.name':id,'.anonymous':false,...options});
const ports=model.managementPorts([sec('dropbear','main',{Port:'2222'})],[sec('uhttpd','main',{listen_http:['0.0.0.0:8081','[::]:8081'],listen_https:['[::]:8443']})]);
assert.deepEqual(ports,[22,80,443,2222,8081,8443]);assert.equal(model.managementPorts(null,[]),null);assert.equal(model.managementPorts([sec('dropbear','main',{Port:'bad'})],[sec('uhttpd','main',{})]),null);
const explicit=sec('redirect','explicit',{name:'Existing explicit forward',src:'wan',dest:'lan',target:'DNAT',family:'ipv4',proto:['tcp'],src_dport:'5000',dest_ip:'192.0.2.10',dest_port:'5000'});
const values=model.dmzRules(ports,'192.0.2.20'),dmz=values.map(x=>sec('redirect',x.section,x.values));
assert(dmz.length>1);for(const row of dmz){assert.equal(row.family,'ipv4');assert.equal(row.src,'wan');assert.equal(row.dest,'lan');assert.equal(row.dest_ip,'192.0.2.20');assert.equal(row.reflection,'0');assert.equal(row.dest_port,undefined);assert.deepEqual(row.proto,['tcp','udp']);}
const covered=new Set();for(const row of dmz){const [a,b]=model.range(row.src_dport);for(let n=a;n<=b;n++){assert(!covered.has(n));covered.add(n);}}
assert.equal(covered.size,65535-ports.length);for(const n of ports)assert(!covered.has(n));assert(covered.has(5000));
const state=model.dmzStatus([explicit,...dmz],ports);assert(state.valid&&state.same&&state.priority&&state.safeOthers);assert(!model.dmzStatus([...dmz,explicit],ports).priority);assert(!model.dmzStatus([explicit,...dmz],ports.concat(9000)).same);assert(!model.dmzStatus([{...explicit,src_dport:'22'},...dmz],ports).safeOthers);assert(!model.dmzStatus([{...explicit,src_dip:'192.0.2.1'},...dmz],ports).safeOthers);
assert(!model.dmzStatus([explicit,{...dmz[0],family:'ipv6'},...dmz.slice(1)],ports).valid);assert(!model.dmzStatus([explicit,{...dmz[0],foo:'unknown'},...dmz.slice(1)],ports).valid);
const lan={a:cfg.ip4('192.0.2.1'),base:cfg.ip4('192.0.2.0'),last:cfg.ip4('192.0.2.255')};assert(model.validTarget('192.0.2.20',lan));for(const bad of ['192.0.2.1','192.0.2.0','192.0.2.255','192.0.3.2','2001:db8::1'])assert(!model.validTarget(bad,lan));
const rules={name:'Fixture block',src:'lan',dest:'wan',family:'ipv6',proto:['tcp','udp'],target:'DROP',enabled:'1',src_ip:'2001:db8::/64',dest_ip:'2001:db8:1::3',dest_port:'80-90'};
const zones=['lan','wan'];assert(model.validRule(rules,zones,ports));assert(!model.validRule({...rules,src_ip:'192.0.2.1'},zones,ports));assert(!model.validRule({...rules,dest_port:'65536'},zones,ports));assert(!model.validRule({...rules,dest:null,dest_port:'22'},zones,ports));assert(!model.validRule({...rules,dest:null,dest_port:null},zones,ports));
assert(model.ownRule(sec('rule','pw_rule_1',rules),zones,ports));assert(!model.ownRule(sec('rule','cfg1',rules),zones,ports));assert(!model.ownRule(sec('rule','pw_rule_2',{...rules,mark:'1'}),zones,ports));assert.equal(model.nextRule([sec('redirect','pw_rule_1',{})]),'pw_rule_2');
if(process.argv[2])fs.writeFileSync(process.argv[2],JSON.stringify({ports,rows:[explicit,...dmz],rule:sec('rule','pw_rule_1',rules)}));
console.log('PASS DMZ ranges exact coverage except default/custom admin ports; explicit priority, stale/complex refusal, LAN target, IPv4-only, managed rule schema and management-block guard');
