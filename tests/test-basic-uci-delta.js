'use strict';
// Pure comparisons use exact tuple shapes captured from native ARM64 rpcd.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const path=require('node:path').join(__dirname,'../overlay/www/luci-static/resources/ponwrt/basic/config.js');
const source=fs.readFileSync(path,'utf8');
const cfg=vm.runInNewContext('(function(){'+source+'})()',{
 baseclass:{extend:x=>x},rpc:{declare:()=>()=>{}},net:{tr:()=>{}}
});
const section=(name,type,options={})=>({'.name':name,'.type':type,...options});
const state={
 network:[section('lan','interface',{ipaddr:'192.0.2.1',ip6ifaceid:'::1'}),section('devlan','device',{ports:['lan1']}),section('wan6','interface',{reqprefix:'56',delegate:'1'})],
 dhcp:[section('fixture','host',{ip:'192.0.2.2',mac:['02:00:00:00:00:01']})],
 firewall:[section('defaults','defaults')]
};
const configs=Object.keys(state),ops=[
 cfg.setOp('network','lan',state.network[0],{ipaddr:'192.0.2.7',ip6ifaceid:'::ab'}),
 cfg.setOp('network','devlan',state.network[1],{ports:['lan1','lan2']}),
 cfg.setOp('network','wan6',state.network[2],{reqprefix:null,delegate:null}),
 cfg.addOp('dhcp','host',{mac:['02:00:00:00:00:44'],ip:'192.0.2.44',name:'local'}),
 cfg.addOp('firewall','rule',{name:'local rule',src:'lan',proto:['tcp','udp'],target:'DROP'},'pw_rule_1'),
 cfg.removeOp('dhcp','fixture')
];
const native={
 dhcp:[['remove','fixture'],['add','cfg03fe63','host'],['list-add','cfg03fe63','mac','02:00:00:00:00:44'],['set','cfg03fe63','name','local'],['set','cfg03fe63','ip','192.0.2.44']],
 firewall:[['set','pw_rule_1','rule'],['set','pw_rule_1','target','DROP'],['set','pw_rule_1','src','lan'],['set','pw_rule_1','name','local rule'],['list-add','pw_rule_1','proto','tcp'],['list-add','pw_rule_1','proto','udp']],
 network:[['set','lan','ipaddr','192.0.2.7'],['set','lan','ip6ifaceid','::ab'],['remove','devlan','ports'],['list-add','devlan','ports','lan1'],['list-add','devlan','ports','lan2'],['remove','wan6','reqprefix'],['remove','wan6','delegate']]
};
const expected=cfg.expectedDelta(state,configs,ops);
assert.equal(cfg.matchingDelta(expected,native),true,'native multi config add/delete/list/unset');
const reject=(label,mutate)=>{const actual=JSON.parse(JSON.stringify(native));mutate(actual);assert.equal(cfg.matchingDelta(expected,actual),false,label);};
reject('outside',d=>d.ddns=[['set','rule','enabled','1']]);
reject('same option wrong value',d=>d.network[0][3]='x');
reject('same section extra option',d=>d.network.push(['set','lan','metric','2']));
reject('second write to exact same option',d=>d.network.push(['set','lan','ipaddr','192.0.2.7']));
reject('list wrong order',d=>[d.network[3],d.network[4]]=[d.network[4],d.network[3]]);
reject('list duplicate',d=>d.network.splice(4,0,d.network[3]));
reject('list remove missing',d=>d.network.splice(2,1));
reject('pending unknown',d=>d.network.push(['reorder','lan','0']));
reject('additional new section',d=>d.dhcp.push(['add','cfgExtra','host']));
reject('anonymous collides with existing',d=>d.dhcp.forEach(row=>{if(row[1]==='cfg03fe63')row[1]='fixture';}));
reject('anonymous wrong type',d=>d.dhcp[1][2]='other');
reject('anonymous missing value',d=>d.dhcp.pop());
reject('named wrong identifier',d=>d.firewall[0][1]='other');
reject('remove missing',d=>d.dhcp.shift());
reject('unset missing',d=>d.network.pop());
reject('missing config',d=>delete d.firewall);
reject('not a tuple',d=>d.network.push({}));
reject('value type wrong',d=>d.network[0][3]=42);
const trans=cfg.expectedDelta(state,['network'],[
 cfg.setOp('network','lan',state.network[0],{ipaddr:['192.0.2.3'],new_list:['abc','abc']}),
 cfg.setOp('network','devlan',state.network[1],{ports:'lan4'}),
 cfg.addOp('network','interface',{none:'',onlylist:['a','b'],proto:'none'},'newfixture')
]);
assert.equal(cfg.matchingDelta(trans,{network:[
 ['list-add','lan','new_list','abc'],['list-add','lan','new_list','abc'],['remove','lan','ipaddr'],['list-add','lan','ipaddr','192.0.2.3'],
 ['remove','devlan','ports'],['set','devlan','ports','lan4'],
 ['set','newfixture','interface'],['set','newfixture','proto','none'],['list-add','newfixture','onlylist','a'],['list-add','newfixture','onlylist','b']
]}),true,'scalar/list conversions, empty added option ignored by native');
const adds=cfg.expectedDelta(state,['firewall'],[cfg.addOp('firewall','rule',{name:'one'}),cfg.addOp('firewall','rule',{name:'two'})]);
assert.equal(cfg.matchingDelta(adds,{firewall:[['add','cfgX','rule'],['set','cfgX','name','one'],['add','cfgY','rule'],['set','cfgY','name','two']]}),true);
assert.equal(cfg.matchingDelta(adds,{firewall:[['add','cfgY','rule'],['set','cfgY','name','two'],['add','cfgX','rule'],['set','cfgX','name','one']]}),false,'section order');
console.log('PASS exact native UCI delta model: positives and 18 mismatch cases');
