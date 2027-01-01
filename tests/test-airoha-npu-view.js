'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const src=fs.readFileSync(process.argv[2] || path.join(__dirname,'htdocs/luci-static/resources/view/airoha_npu/status.js'),'utf8');
const calls=[], messages=[], samplerReads=[];let write=true, pro=true, modal=null, armTtl=60, now=Date.now();
let status={soc:'en7581',cpu_avail_governors:'ondemand performance',cpu_governor:'ondemand',cpu_avail_freqs:'800000 1000000',cpu_min_freq:800000,cpu_max_freq:1000000,cpufreq_writable:true,oc_available:true,oc_active:false,oc_min_mhz:1000,oc_max_mhz:1400,oc_step_mhz:50};
class Node {
 constructor(t,a={},c=[]){this.tag=t;this.attrs=a;this.id=a.id;this.value=a.value||'';this.checked=false;this.open=false;this.disabled=false;this.children=[];this.handlers={};this.style={};this.classList={toggle(){}};if(a.click)this.handlers.click=a.click;(Array.isArray(c)?c:[c]).forEach(x=>this.appendChild(x));}
 appendChild(x){this.children.push(x);if(x&&x.attrs&&x.attrs.selected==='')this.value=x.value;return x;}
 replaceChildren(...x){this.children=x;}
 addEventListener(k,f){this.handlers[k]=f;}
 trigger(k){if(this.handlers[k]&&!(k==='click'&&this.disabled))this.handlers[k]({target:this,currentTarget:this});}
}
function E(t,a,c){return new Node(t,a||{},c==null?[]:c);}
const ctx={E,URL,_:s=>s,pgWan:{subscribe:fn=>{samplerReads.push('wan');assert.equal(typeof fn,'function');return ()=>{};}},pgTraffic:{terminals:()=>{samplerReads.push('terminals');return Promise.resolve({inventory:null,sample:null});},terminalByMac:()=>null},pgIcons:{node:n=>E('svg',{})},pgPage:{isPro:()=>pro,header:(title,subtitle,actions)=>E('div',{},[title,subtitle,...(actions||[])])},view:{extend:x=>x},poll:{add(){},remove(){}},rpc:{declare:o=>(...args)=>{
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
const code=src.replace(/return view.extend\(\{/, 'return { expose: {pgIPv6Evidence,pgIPv6Presentation,pgIPv6Scope,renderOcControls, renderGovSelect, renderFreqSelect, renderCpuReset, renderTokenInfo, cpuWritable, setStatus:function(s){_st.latest.st=s;}}, view: view.extend({').replace(/\}\);\s*$/, '}) };');
assert.ok(src.includes("'require ponwrt.wan-sampler as pgWan';"),'LuCI loader must inject shared WAN sampler');
assert.ok(src.includes("'require ponwrt.traffic-sampler as pgTraffic';"),'LuCI loader must inject shared terminal sampler');
const m=vm.runInContext('(function(){'+code+'})()',ctx), api=m.expose;
function find(n,p){if(!(n instanceof Node))return null;if(p(n))return n;for(const c of n.children){const x=find(c,p);if(x)return x;}return null;}
function id(n,v){const el=find(n,x=>x.id===v);assert.ok(el,v);return el;}
function btn(n,t){const el=find(n,x=>x.tag==='button'&&x.children[0]===t);assert.ok(el,t);return el;}
async function wait(){await new Promise(r=>setImmediate(r));}
async function run(){
 api.setStatus(status);
 // Ordinary mode does not instantiate any advanced OC DOM or invoke its actions.
 pro=false;const basic=m.view.render([status,{},{}]);assert.ok(id(basic,'anpu-root'));assert.equal(find(basic,n=>n.id==='anpu-advanced-oc'),null);assert.equal(find(basic,n=>n.id==='ponwrt-oc-stress'),null);
 pro=true;const root=m.view.render([status,{},{}]);assert.ok(id(root,'anpu-root'));assert.equal(calls.length,0,'render must not write');assert.deepEqual(samplerReads,['wan','terminals'],'render reads shared samplers once; repeated render coalesces the in-flight sample');
 // netifd may split address/PD/default route across WAN6 and PPP dynamic aliases.
 const mk=(name,addrs=[],route=[],prefix=[],extra={})=>({interface:name,up:true,'ipv6-address':addrs.map(address=>({address})),route,'ipv6-prefix':prefix.map(address=>({address})),...extra});
 const def=[{target:'::',mask:0,source:'2001:db8:10::/64'}];
 const v=(...rows)=>api.pgIPv6Evidence(rows),label=x=>api.pgIPv6Presentation(x);
 let x=v(mk('wan',[],def,[],{l3_device:'pppoe-wan'}),mk('wan_6',['2001:db8::2'],[],['2001:db8:10::'],{dynamic:true,proto:'dhcpv6',l3_device:'pppoe-wan'}));
 assert.ok(x.global&&x.pd&&x.route);assert.equal(label(x).label,'Global address · Route present');assert.equal(label(x).tone,'good');
 x=v(mk('wan',[],def,[],{l3_device:'pppoe-wan'}),mk('wan_auto',['2001:db8::2'],[],[],{dynamic:true,proto:'dhcpv6',l3_device:'pppoe-wan'}));assert.ok(x.global&&x.route);
 x=v(mk('wan6',[],[],['2001:db8:10::']));assert.equal(label(x).label,'Delegated prefix · No route observed');assert.equal(label(x).tone,'warn');
 x=v(mk('wan6',['fd00::1'],def),mk('lan',['2001:db8::2']),mk('zt0',['2001:db8::3']));assert.equal(label(x).label,'ULA only · Route present');assert.equal(x.global,false);assert.equal(label(x).tone,'warn');
 x=v(mk('wan6',['fe80::1','::1','::','ff02::1','::ffff:192.0.2.1'],[]),mk('lan',['2001:db8::2']),mk('zt0',['2001:db8::3'],def));assert.equal(label(x).label,'LAN only · No route observed');assert.equal(x.route,false);
 x=v(mk('wan6',['2001:db8::2'],def,[],{up:false}));assert.equal(label(x).label,'No address · No route observed');
 x=v(mk('wan6',[],def,[]));assert.equal(label(x).label,'No address · Route present');
 assert.equal(label(api.pgIPv6Evidence(null)).tone,'unknown');assert.equal(api.pgIPv6Scope('2001::1::2'),null);
 assert.equal(label(v(mk('wan6',['2001:db8::2'],[{target:'::',mask:0,type:'blackhole'}]))).label,'Global address · No route observed');
 assert.equal(label(v(mk('wan6',[],[],[],{'ipv6-address':[{address:'2001:db8::2',valid:0}]}))).label,'No address · No route observed');

 const oc=id(root,'anpu-advanced-oc'),inp=id(oc,'anpu-oc-input');
 assert.equal(inp.attrs.type,'range');assert.equal(inp.attrs.min,'1200');assert.equal(inp.attrs.max,'1400');assert.equal(inp.attrs.step,'50');assert.equal(inp.value,'1200');assert.equal(inp.disabled,true);
 assert.equal(find(oc,n=>n.attrs.type==='number'||n.attrs.type==='checkbox'),null);assert.ok(id(oc,'anpu-oc-apply').disabled);
 assert.equal(find(oc,n=>n.id==='ponwrt-oc-stress'),null);
 assert.equal(calls.length,0,'mount preview must not write or probe raw PLL');
 oc._anpuSync({...status,cpu_temp:49,cpu_max_freq:1200000,oc_available:true,oc_active:false});
 assert.equal(id(oc,'anpu-oc-temperature').textContent,'49 °C');assert.equal(id(oc,'anpu-oc-current-max').textContent,'1200 MHz');assert.equal(inp.disabled,true);
 // Native exact capability exposes the real cpufreq maximum; legacy flags never do.
 const native={...status,cpu_temp:49,cpu_max_freq:1200000,oc_available:true,oc_active:false,oc_min_mhz:1200,oc_max_mhz:1400,oc_step_mhz:50};
 oc._anpuSync(native);assert.equal(inp.disabled,false);
 inp.value='1250';inp.trigger('input');id(oc,'anpu-oc-apply').trigger('click');
 assert.ok(modal);assert.equal(calls.filter(c=>c[0]==='setMaxFreq').length,0);
 btn(modal,'Confirm').trigger('click');await wait();
 assert.equal(calls.filter(c=>c[0]==='setMaxFreq'&&c[1]===1250000).length,1);
 oc._anpuSync({...native,oc_active:true,cpu_max_freq:1250000});
 inp.value='1200';inp.trigger('input');id(oc,'anpu-oc-apply').trigger('click');await wait();
 assert.equal(calls.filter(c=>c[0]==='setMaxFreq'&&c[1]===1200000).length,1);
 oc._anpuSync({...native,cpu_temp:70});inp.value='1400';inp.trigger('input');
 assert.ok(id(oc,'anpu-oc-apply').disabled);
 write=false;oc._anpuSync(native);assert.ok(inp.disabled);write=true;
 oc._anpuSync({cpu_temp:0,cpu_max_freq:0});assert.equal(id(oc,'anpu-oc-temperature').textContent,'—');assert.equal(id(oc,'anpu-oc-current-max').textContent,'—');
 assert.equal(id(api.renderOcControls({...status,oc_available:false}),'anpu-oc-input').disabled,true);
 write=false;assert.equal(id(api.renderOcControls(status),'anpu-oc-input').disabled,true);assert.equal(api.renderGovSelect('ondemand','ondemand',status).disabled,true);
 write=true;api.setStatus(status);api.renderCpuReset(status).trigger('click');await wait();assert.equal(calls.filter(c=>c[0]==='resetCpuFreq').length,1);
 assert.equal(calls.filter(c=>['armOverclock','setOverclock','testOverclock','confirmBootProfile','stopStressTest'].includes(c[0])).length,0);
 assert.equal(api.renderCpuReset({...status,oc_active:true}).disabled,true);assert.equal(api.renderGovSelect('ondemand','ondemand',{}).disabled,true);
 const token=api.renderTokenInfo();btn(token,'Refresh token diagnostics').trigger('click');await wait();assert.ok(calls.find(c=>c[0]==='getTokenInfo'));
 console.log('PASS real NPU module render; shared sampler dependency contract, read-only/coalesced reads; no auto RPC writes; native 1200–1400 MHz/50 control, explicit confirm + stock restore; no raw PLL controls or writes; actual temperature/limit telemetry; standard reset only; ACL/active/unknown gates; optional read-only token diagnostic');
}
run().catch(e=>{console.error(e);process.exitCode=1;});
