'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const src=fs.readFileSync(process.argv[2] || path.join(__dirname,'htdocs/luci-static/resources/view/airoha_npu/status.js'),'utf8');
const calls=[], messages=[];let write=true, modal=null, armTtl=60, now=Date.now();
let status={soc:'en7581',cpu_avail_governors:'ondemand performance',cpu_governor:'ondemand',cpu_avail_freqs:'800000 1000000',cpu_min_freq:800000,cpu_max_freq:1000000,cpufreq_writable:true,oc_available:true,oc_active:false,oc_min_mhz:1000,oc_max_mhz:1400,oc_step_mhz:50};
class Node {
 constructor(t,a={},c=[]){this.tag=t;this.attrs=a;this.id=a.id;this.value=a.value||'';this.checked=false;this.open=false;this.disabled=false;this.children=[];this.handlers={};this.style={};this.classList={toggle(){}};if(a.click)this.handlers.click=a.click;(Array.isArray(c)?c:[c]).forEach(x=>this.appendChild(x));}
 appendChild(x){this.children.push(x);if(x&&x.attrs&&x.attrs.selected==='')this.value=x.value;return x;}
 replaceChildren(...x){this.children=x;}
 addEventListener(k,f){this.handlers[k]=f;}
 trigger(k){if(this.handlers[k]&&!(k==='click'&&this.disabled))this.handlers[k]({target:this,currentTarget:this});}
}
function E(t,a,c){return new Node(t,a||{},c==null?[]:c);}
const ctx={E,_:s=>s,view:{extend:x=>x},poll:{add(){},remove(){}},rpc:{declare:o=>(...args)=>{
 calls.push([o.method,...args]);
 if(o.method==='getStatus')return Promise.resolve(status);
 if(o.method==='getTokenInfo')return Promise.resolve({token_available:true,token_count:1,token_size:16,npu_active:true,tx_queues:[{band:0,count:1}],station_counts:[{band:0,sta:1}]});
 if(o.method==='armOverclock')return Promise.resolve({result:'ok',token:'only-token',expires_in:armTtl});
 if(o.method==='setOverclock')return Promise.resolve({result:'ok',actual_mhz:args[0]});
 if(o.method==='testOverclock')return Promise.resolve({result:'passed',target_mhz:args[0],rollback_verified:true,persistent:false,samples:[{second:1,temp_c:45,freq_mhz:args[0]}]});
 if(o.method==='getBootProfile')return Promise.resolve({candidate:true,target_mhz:1250,tested:true,confirmed:false,persistent:false});
 if(o.method==='confirmBootProfile')return Promise.resolve({result:'confirmed',persistent:false});
 return Promise.resolve({result:'ok'});
}},L:{hasViewPermission:()=>write,resolveDefault:(p,d)=>p.catch(()=>d)},ui:{showModal:(t,c)=>modal=E('modal',{},c),hideModal:()=>modal=null,addNotification:(t,e)=>messages.push(e)},document:{getElementById:()=>null,querySelectorAll:()=>[],querySelector:()=>null,hidden:false},requestAnimationFrame(){},window:{addEventListener(){}},Date:{now:()=>now}};
vm.createContext(ctx);
vm.runInContext("String.prototype.format=function(){var a=arguments,i=0;return this.replace(/%[ds]/g,function(){return String(a[i++]);});};",ctx);
const code=src.replace(/return view.extend\(\{/, 'return { expose: {renderOcControls, renderGovSelect, renderFreqSelect, renderCpuReset, renderTokenInfo, ocLimits, validOc, cpuWritable, setStatus:function(s){_st.latest.st=s;}}, view: view.extend({').replace(/\}\);\s*$/, '}) };');
const m=vm.runInContext('(function(){'+code+'})()',ctx), api=m.expose;
function find(n,p){if(!(n instanceof Node))return null;if(p(n))return n;for(const c of n.children){const x=find(c,p);if(x)return x;}return null;}
function id(n,v){const el=find(n,x=>x.id===v);assert.ok(el,v);return el;}
function btn(n,t){const el=find(n,x=>x.tag==='button'&&x.children[0]===t);assert.ok(el,t);return el;}
async function wait(){await new Promise(r=>setImmediate(r));}
async function run(){
 api.setStatus(status);
 const root=m.view.render([status,{},{}]);assert.ok(id(root,'anpu-root'));assert.equal(calls.length,0,'render must not write');
 const oc=id(root,'anpu-advanced-oc'), unlock=id(oc,'anpu-oc-unlock'), inp=id(oc,'anpu-oc-input'), arm=id(oc,'anpu-oc-arm');
 assert.equal(oc.open,false);assert.equal(inp.disabled,true);assert.equal(arm.disabled,true);
 unlock.checked=true;unlock.trigger('change');assert.equal(inp.disabled,false);
 for(const val of ['','1201','1e3','1200.0','1401','0999',' 1200','1500']){inp.value=val;inp.trigger('input');assert.equal(arm.disabled,true,val);}
 inp.value='1200';inp.trigger('input');assert.equal(arm.disabled,false);arm.trigger('click');await wait();assert.ok(modal);
 assert.deepEqual(calls,[['armOverclock',1200]]);
 btn(modal,'Cancel').trigger('click');await wait();assert.equal(calls.filter(c=>c[0]==='setOverclock').length,0);
 unlock.checked=true;unlock.trigger('change');inp.value='1250';inp.trigger('input');arm.trigger('click');await wait();
 btn(modal,'Confirm and apply PLL change').trigger('click');await wait();
 assert.deepEqual(calls.find(c=>c[0]==='setOverclock'),['setOverclock',1250,'only-token']);
 unlock.checked=true;unlock.trigger('change');inp.value='1300';inp.trigger('input');armTtl=1;arm.trigger('click');await wait();
 now+=1001;btn(modal,'Confirm and apply PLL change').trigger('click');await wait();
 assert.equal(calls.filter(c=>c[0]==='setOverclock').length,1,'expired token cannot apply');
 armTtl=60;unlock.checked=true;unlock.trigger('change');inp.value='1300';inp.trigger('input');arm.trigger('click');await wait();
 api.setStatus({...status,oc_available:false});btn(modal,'Confirm and apply PLL change').trigger('click');await wait();
 assert.equal(calls.filter(c=>c[0]==='setOverclock').length,1,'changed capability cannot apply');
 api.setStatus(status);unlock.checked=true;unlock.trigger('change');inp.value='1250';inp.trigger('input');arm.trigger('click');await wait();
 btn(modal,'Confirm and run bounded CPU test').trigger('click');await wait();
 assert.deepEqual(calls.find(c=>c[0]==='testOverclock'),['testOverclock',1250,'only-token']);
 const stress=id(oc,'ponwrt-oc-stress');
 btn(stress,'Check U-Boot profile').trigger('click');await wait();
 assert.equal(btn(stress,'Confirm local boot test').disabled,false);
 btn(stress,'Confirm local boot test').trigger('click');await wait();assert.ok(modal);
 btn(modal,'Cancel').trigger('click');await wait();
 assert.ok(!calls.find(c=>c[0]==='confirmBootProfile'));
 btn(stress,'Confirm local boot test').trigger('click');await wait();
 btn(modal,'Confirm local test only').trigger('click');await wait();
 assert.deepEqual(calls.find(c=>c[0]==='confirmBootProfile'),['confirmBootProfile',true]);
 api.setStatus(status);api.renderCpuReset(status).trigger('click');await wait();
 assert.equal(calls.filter(c=>c[0]==='resetCpuFreq').length,1,'reset invokes standard only');
 assert.equal(calls.filter(c=>c[0]==='setOverclock').length,1);

 write=false;const ro=api.renderOcControls(status);assert.equal(id(ro,'anpu-oc-unlock').disabled,true);assert.equal(api.renderGovSelect('ondemand','ondemand',status).disabled,true);
 write=true;assert.equal(api.renderCpuReset({...status,oc_active:true}).disabled,true);assert.equal(api.renderGovSelect('ondemand','ondemand',{}).disabled,true);
 assert.equal(id(api.renderOcControls({...status,oc_available:false}),'anpu-oc-unlock').disabled,true);
 const token=api.renderTokenInfo();btn(token,'Refresh token diagnostics').trigger('click');await wait();assert.ok(calls.find(c=>c[0]==='getTokenInfo'));
 console.log('PASS real NPU module render; no auto RPC writes; default locked and collapsed; strict MHz range/step; arm then explicit confirm token; cancel, expired token and changed gate; standard reset only; ACL and active/unknown gates; optional read-only token diagnostic');
}
run().catch(e=>{console.error(e);process.exitCode=1;});
