'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const src = fs.readFileSync(path.join(__dirname,'../htdocs/luci-static/resources/view/iptv/config.js'),'utf8');
const messages = [];
const calls = [];
let modal = null, snapshot, failPreview = false;
let menu={children:{admin:{satisfied:true,children:{network:{satisfied:true,children:{iptv:{satisfied:true,children:{
 channels:{satisfied:true,action:{type:'view'}},client:{satisfied:true,action:{type:'view'}}
}}}}}}}};
class Node {
	constructor(tag, attrs={}, children=[]) {
		this.tag = tag; this.children=[]; this.handlers={}; Object.assign(this,attrs);
		this.id = attrs.id; this.value=attrs.value || ''; this.isConnected=true; this.hidden=false;
		if (!Array.isArray(children)) children=[children];
		children.forEach(x => this.appendChild(x));
	}
	appendChild(x) { assert.ok(x instanceof Node || typeof x==='string' || typeof x==='number'); this.children.push(x); if (x instanceof Node) x.parentNode=this; return x; }
	replaceChildren(...xs) { this.children=[]; xs.forEach(x=>this.appendChild(x)); }
	replaceChild(n,o) { const i=this.children.indexOf(o); assert.notEqual(i,-1); this.children[i]=n; n.parentNode=this; o.parentNode=null; }
	addEventListener(n,f){this.handlers[n]=f;}
	click(){ assert.equal(typeof this.handlers.click,'function'); if(!this.disabled)this.handlers.click({currentTarget:this}); }
	change(){ if(this.handlers.change)this.handlers.change({currentTarget:this}); }
	select(){}
}
function E(tag, attrs, children){ return new Node(tag,attrs||{},children||[]); }
function rpcCall(method,args) {
	calls.push([method,...args]);
	switch(method) {
	case 'status': return snapshot;
	case 'preview': return failPreview ? {ok:false,errors:['Conflict with an existing VLAN']} : {ok:true,token:'token1',changes:['Only one specified change'],expires:Date.now()+60000};
	case 'apply': snapshot={...snapshot,pending:{token:'token1',rollback_seconds:60}};return {ok:true,rollback_seconds:60};
	case 'confirm':
	case 'rollback': snapshot={...snapshot,pending:null};return {ok:true};
	default: throw Error(method);
	}
}
const ctx = {
	_,E,L:{hasViewPermission:()=>true,url:x=>'/cgi-bin/luci/'+x},view:{extend:x=>x},
	rpc:{declare:opts=> (...args)=>Promise.resolve(rpcCall(opts.method,args))},
	ui:{menu:{load:()=>Promise.resolve(menu)},addNotification:(title,body)=>messages.push(body.children.join('')),showModal:(title,children)=>modal=E('modal',{},children),hideModal:()=>modal=null},
	navigator:{},setInterval:()=>1,clearInterval:()=>{},Date
};
function _(s){return s;}
const mod=vm.runInNewContext('(function(){'+src+'\n})()',ctx);
const collect=vm.runInNewContext('(function(){'+src.replace(/return view.extend\([\s\S]*$/,'return {channelURL,ip4,numeric};')+'\n})()',ctx);
assert.equal(collect.channelURL('udp://@239.1.2.3:1234','10.0.0.1','4022'),'http://10.0.0.1:4022/udp/239.1.2.3:1234');
assert.equal(collect.channelURL('rtp://224.1.2.3:65535','192.168.1.1','1'),'http://192.168.1.1:1/rtp/224.1.2.3:65535');
for(const bad of ['udp://1.2.3.4:80','udp://240.1.2.3:80','udp://239.1.2.3:0','udp://239.1.2.3:65536','udp://239.01.2.3:123','udp://@user:pass@239.1.2.3:123','udp://239.1.2.3:123?x=1','udp://239.1.2.3:123\n','udp://239.1.2.3:123\n#EXTM3U','http://239.1.2.3:123','udp://239.1.2.3:123/abc','udp://239.1.2.3:abc'])
	assert.throws(()=>collect.channelURL(bad,'192.168.1.1','4022'),bad);
for(const a of ['0.0.0.0','127.0.0.1','224.1.2.3','255.255.255.255','10.0.0.256','[::1]'])
	assert.throws(()=>collect.channelURL('udp://239.1.2.3:123',a,'4022'),a);
function find(n, pred){if(!(n instanceof Node))return null; if(pred(n))return n; for(const c of n.children){const x=find(c,pred); if(x)return x;} return null;}
function field(root,id){return find(root,n=>n.id==='iptv-'+id);}
function button(root,label){const n=find(root,n=>n.tag==='button' && n.children[0]===label);assert.ok(n,label);return n;}
function tick(){return new Promise(resolve=>setImmediate(resolve));}
snapshot={devices:[{name:'lan1',lan:true},{name:'lan2',lan:true},{name:'pon0',lan:false}],interfaces:[{name:'lan',device:'br-lan',ipv4:['10.0.0.1']},{name:'iptv',device:'pon0.100',ipv4:['10.5.0.2']}],state:{mode:'off'},services:{igmpproxy:false,udpxy:false}};
async function run(){
	await mod.load();let main=E('main'), root=mod.render(snapshot);main.appendChild(root);
	await tick();
	assert.ok(find(root,n=>n.tag==='a' && n.href==='/cgi-bin/luci/admin/network/iptv/channels'));
	assert.ok(find(root,n=>n.tag==='a' && n.href==='/cgi-bin/luci/admin/network/iptv/client'));
	const pnode=menu.children.admin.children.network.children.iptv.children;
	pnode.client.satisfied=false;
	let readonlyGuide=mod.render(snapshot);await tick();
	assert.equal(find(readonlyGuide,n=>n.tag==='a' && n.href==='/cgi-bin/luci/admin/network/iptv/client'),null);
	pnode.client.satisfied=true;
	assert.deepEqual(calls,[['status']], 'Rendering must not mutate network');
	assert.equal(field(root,'mode').value,'off');
	assert.equal(field(root,'service-vlan').value,'');
	field(root,'mode').value='bridge';field(root,'mode').change();
	button(root,'Preview changes').click();assert.equal(calls.length,1,'Missing fields do not call backend');
	field(root,'bridge-port').value='lan2';field(root,'uplink').value='pon0';field(root,'service-vlan').value='4095';
	button(root,'Preview changes').click();assert.equal(calls.length,1,'Invalid VLAN no RPC');
	field(root,'service-vlan').value='100';field(root,'multicast-vlan').value='100';
	button(root,'Preview changes').click();assert.equal(calls.length,1,'Duplicate VLAN no RPC');
	field(root,'multicast-vlan').value='200';
	failPreview=true;button(root,'Preview changes').click();await tick();assert.equal(modal,null);assert.match(messages.at(-1),/Conflict/);
	failPreview=false;button(root,'Preview changes').click();await tick();assert.ok(modal);
	const req=JSON.parse(calls.at(-1)[1]);assert.deepEqual(req,{mode:'bridge',ports:['lan2'],access:'dedicated',snooping:false,querier:false,uplink:'pon0',service_vlan:'100',multicast_vlan:'200',igmp_vlan:''});
	button(modal,'Cancel').click();assert.equal(modal,null);assert.equal(calls.filter(x=>x[0]==='apply').length,0);
	button(root,'Preview changes').click();await tick();button(modal,'Apply and start rollback timer').click();await tick();
	root=main.children[0];assert.ok(button(root,'Keep changes'));button(root,'Roll back now').click();await tick();
	assert.deepEqual(calls.find(x=>x[0]==='rollback'),['rollback','token1']);
	root=main.children[0];field(root,'mode').value='direct';field(root,'mode').change();
	field(root,'downstream').value='lan';field(root,'upstream').value='iptv';field(root,'sources').value='0.0.0.0/0';
	const n=calls.length;button(root,'Preview changes').click();assert.equal(calls.length,n);
	field(root,'sources').value='10.12.0.0/16\n10.13.0.0/16';button(root,'Preview changes').click();await tick();
	assert.deepEqual(JSON.parse(calls.at(-1)[1]),{mode:'direct',upstream:'iptv',downstream:'lan',sources:['10.12.0.0/16','10.13.0.0/16']});
	button(modal,'Cancel').click();
	field(root,'mode').value='http';field(root,'mode').change();field(root,'downstream').change();
	field(root,'listen-addr').value='10.0.0.1';field(root,'http-port').value='4022';field(root,'channel-url').value='rtp://@239.1.2.3:1234';
	button(root,'Generate URL').click();assert.equal(field(root,'channel-http').value,'http://10.0.0.1:4022/rtp/239.1.2.3:1234');
	button(root,'Preview changes').click();await tick();assert.deepEqual(JSON.parse(calls.at(-1)[1]),{mode:'http',upstream:'iptv',downstream:'lan',listen_addr:'10.0.0.1',port:'4022'});
	button(modal,'Apply and start rollback timer').click();await tick();root=main.children[0];button(root,'Keep changes').click();await tick();
	assert.deepEqual(calls.find(x=>x[0]==='confirm'),['confirm','token1']);
	console.log('PASS strict URL validation, no default write, bridge invalid/duplicate VLAN, preview error/cancel/apply, pending rollback/confirm, direct source CIDR, HTTP mode and URL conversion');
}
run().catch(e=>{console.error(e);process.exitCode=1;});
