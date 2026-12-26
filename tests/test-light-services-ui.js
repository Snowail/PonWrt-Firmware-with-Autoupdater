'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const file=process.argv[2], sections=[];
class Section {
 constructor(type,name){this.type=type;this.name=name;this.rows=[];sections.push(this);}
 tab(){return null;}
 taboption(tab,type,name){const o={tab,type,name,value(){},depends(){}};this.rows.push(o);return o;}
 option(type,name){return this.taboption('',type,name);}
}
function Map(){this.section=(type,name)=>new Section(type,name);this.render=()=>sections;}
function GridSection(){}
GridSection.prototype.renderSectionAdd=function(){};
const form={Map,GridSection,NamedSection:function(){},ListValue:function(){},Flag:function(){},Value:function(){}};
const context={form,view:{extend:x=>x},rpc:{declare:()=>()=>Promise.resolve({})},_:x=>x,ui:{},widgets:{},L:{}};
const m=vm.runInNewContext('String.prototype.format=function(){return this.toString();};(function(){'+fs.readFileSync(file,'utf8')+'\n})()',context);
m.render();
const common=sections.find(s=>s.name==='common');
assert(common.rows.some(o=>o.type===form.Flag&&o.name==='enabled'&&o.default==='0'&&o.rmempty===false));
assert(common.rows.some(o=>o.name==='token'&&o.password===true));
assert(!common.rows.some(o=>o.name==='disabled'||o.name==='init'));
const proxies=sections.find(s=>s.type===GridSection);
assert(proxies.rows.some(o=>o.name==='enabled'&&o.type===form.Flag&&o.default==='0'));
assert(proxies.rows.some(o=>o.name==='type'&&o.type===form.ListValue));
console.log('PASS actual LuCI xfrpc render uses named common enabled, masked token, default-off generic proxy and typed selection');
