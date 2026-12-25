'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs');
const code=fs.readFileSync(process.argv[2], 'utf8');
if (!String.prototype.format) String.prototype.format=function(...args){let i=0;return this.replace(/%[sd]/g,()=>String(args[i++]));};
function elements(node) {
	if (Array.isArray(node)) return node.flatMap(elements);
	return node && typeof node==='object' ? [node].concat(elements(node.children)) : [];
}
function str(n){if(Array.isArray(n))return n.map(str).join(' ');if(n&&typeof n==='object')return str(n.children);return String(n??'');}
let status={}, ppe={}, token={}, pollFn;
const requests=[], allowed=['getStatus','getPpeEntries','getTokenInfo'];
const rpc={declare: x=>{assert(allowed.includes(x.method)); assert(!x.params);return async()=>{requests.push(x.method);return {getStatus:status,getPpeEntries:ppe,getTokenInfo:token}[x.method];};}};
const L={resolveDefault:(promise,fallback)=>Promise.resolve(promise).catch(()=>fallback),bind:(f,t)=>f.bind(t)};
const E=(tag,attrs,children)=>({tag,attrs:attrs||{},children});
let currentGovernor={}, currentMax={}, currentPpe={};
const doc={getElementById: id=>({'airoha-npu-governor-value':currentGovernor,'airoha-npu-maxfreq-value':currentMax,'airoha-npu-ppe-availability':currentPpe}[id]||null)};
const view=new Function('view','poll','rpc','ui','L','E','_','document',code)({extend:x=>x},{add:f=>{pollFn=f;}},rpc,{},L,E,s=>s,doc);
(async()=>{
	for(const soc of ['en7581','an7583']){
		status={soc,cpu_cur_freq:1200000,cpu_max_freq:1400000,cpu_min_freq:500000,cpu_governor:'schedutil',npu_loaded:true,npu_cores:4,npu_version:'TLB',offload_bound:5,offload_total:7,ppe_available:true};
		ppe={entries:[{index:'00ab',state:'BND',type:'IPv4',orig:'192.0.2.1:80'}]};
		token={token_available:true,token_count:3,token_size:10,npu_active:true,station_counts:[{band:0,count:1,tx_packets:10,tx_retries:1}],tx_queues:[]};
		const rendered=view.render(await view.load()); const txt=str(rendered);
		assert.match(txt,/schedutil/);assert.match(txt,/1200 MHz/);assert.match(txt,/1400 MHz/);
		assert.match(txt,/AN758[13]/);assert.match(txt,/Bound 5 \/ Total 7/);
		assert.match(txt,/192.0.2.1:80/);assert.match(txt,/3 \/ 10 tokens/);
		assert(!elements(rendered).some(n=>['button','select','input'].includes(n.tag)));
		assert(!/Overclock|Direct PLL write/.test(txt));
		status.cpu_governor='performance';status.cpu_max_freq=1300000;
		await pollFn();assert.equal(currentGovernor.textContent,'performance');assert.equal(currentMax.textContent,'1300 MHz');
	}
	status={};ppe={};token={};let n=view.render(await view.load());assert.match(str(n),/PPE debugfs counters unavailable/);
	assert.match(str(n),/WiFi station statistics unavailable/);assert(requests.every(m=>allowed.includes(m)));
	console.log('PASS pinned NPU real view load/render/poll for AN7581 & AN7583, data unavailable, only read RPCs, no write controls');
})().catch(e=>{console.error(e);process.exitCode=1;});

