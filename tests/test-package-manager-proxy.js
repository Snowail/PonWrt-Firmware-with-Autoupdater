'use strict';
const assert = require('node:assert/strict');
const fs0 = require('node:fs');
const src = fs0.readFileSync(process.argv[2], 'utf8');
if (!String.prototype.format) String.prototype.format = function(...a) { let i=0; return this.replace(/%[sh]/g, () => a[i++]); };
function walk(node, pred) {
	if (Array.isArray(node)) return node.flatMap(n => walk(n,pred));
	if (!node || typeof node !== 'object') return [];
	return (pred(node) ? [node] : []).concat(walk(node.children,pred));
}
const path='/etc/ponwrt-update.proxy';
let value = 'http://10.0.0.1:7897\n', writes = 0, fail = '', reads = 0, delay;
function page({apk=true,writable=true,zh=true}={}) {
	let modal, notification, closed=false;
	const E = (tag,attrs,children) => Array.isArray(attrs) && children === undefined ? {tag,children:attrs} : ({tag, ...(attrs || {}), children, textContent: typeof children==='string' ? children : ''});
	const fs = { read: async p => {
		assert.equal(p,path); reads++;
		if(fail==='read') throw Error('private-credential');
		if(fail==='missing') throw Object.assign(Error(),{name:'NotFoundError'});
		return value;
	}, write: async (p,v) => {
		assert.equal(p,path);writes++;
		if(fail==='write') throw Error('private-credential');
		if(delay) await delay;
		value=v;
	}};
	const L = { hasSystemFeature: () => apk, hasViewPermission: () => writable, toArray: a=>a||[] };
	const ui = { showModal: (title, children) => { modal={title,children}; closed=false;}, hideModal:()=>closed=true, addNotification:(a,b)=>notification=b.textContent };
	const _=s=>zh && s==='Save' ? '保存' : s;
	const view=new Function('view','E','L','rpc','fs','ui','_','location','requestAnimationFrame',src)(
		{extend:x=>x},E,L,{declare:()=>()=>{}},fs,ui,_,{search:''},()=>{});
	const node=view.render([]);
	const find=(p)=>walk(node,p);
	const label=button=>Array.isArray(button.children)?button.children[0]:button.children;
	const btn=find(n=>n.tag==='button'&&label(n)===(zh?'设置代理':'Set proxy'))[0];
	const input=()=>walk(modal,n=>n.tag==='input'&&n.type==='password')[0];
	const submit=()=>walk(modal,n=>n.tag==='button'&&label(n)===(zh?'保存':'Save'))[0].click();
	const err=()=>walk(modal,n=>n.tag==='p').map(n=>n.textContent).filter(Boolean).join(' ');
	return {btn,find,label,input,submit,err,closed:()=>closed,notification:()=>notification};
}
(async()=>{
	const p=page();
	assert.ok(p.btn);
	const actions=p.find(n=>n.tag==='span'&&n.class==='control-group'&&n.children.includes(p.btn))[0];
	assert.equal(p.label(actions.children[actions.children.indexOf(p.btn)-2]),'Configure apk');
	assert.equal(p.btn.disabled,null);
	await p.btn.click(); assert.equal(p.input().value,value.trim());
	p.input().value='http://example.com:8080';
	await p.submit(); assert.equal(value,'http://example.com:8080\n'); assert.equal(p.closed(),true);
	await p.btn.click(); assert.equal(p.input().value,'http://example.com:8080');
	let n=writes;
	for (const input of ['file:///etc/passwd','ftp://host:1080', 'http://'+('a'.repeat(1100)),'http://host:70000','http://host/a','http://host\\@evil','http://host\nhttp://evil']) {
		p.input().value=input;await p.submit();assert.equal(writes,n,input);assert.match(p.err(),/有效/);
	}
	p.input().value='HTTPS://user:secret@host:8443'; await p.submit(); assert.equal(value,'https://user:secret@host:8443\n');
	await p.btn.click(); p.input().value='socks5h://[fd00::4]:1080'; await p.submit(); assert.equal(value,'socks5h://[fd00::4]:1080\n');
	await p.btn.click(); n=writes;
	value='http://other:8080\n';p.input().value='http://[fd00::5]:7890';
	await p.submit();assert.equal(writes,n);assert.match(p.err(),/其他页面/);
	await p.btn.click();assert.equal(p.input().value,'http://other:8080');
	p.input().value='http://[fd00::5]:7890'; fail='write'; await p.submit();
	assert.equal(value,'http://other:8080\n'); assert.match(p.err(),/保存代理失败/); assert.doesNotMatch(p.err(),/private-credential/);
	fail='';await p.submit(); assert.equal(value,'http://[fd00::5]:7890\n');
	await p.btn.click();p.input().value='';let release; delay=new Promise(r=>release=r);
	n=writes;const first=p.submit(); const second=p.submit();await second;
	await new Promise(r=>setImmediate(r));assert.equal(writes,n+1);release();await first;delay=null;assert.equal(value,'\n');
	fail='missing';await p.btn.click();assert.equal(p.input().value,'');fail='read';
	await p.btn.click();assert.match(p.notification(),/读取代理失败/);assert.doesNotMatch(p.notification(),/private-credential/); fail='';
	const ro=page({writable:false});assert.equal(ro.btn.disabled,true);n=reads;await ro.btn.click();assert.equal(reads,n);
	assert.equal(page({apk:false}).btn,undefined);
	assert.ok(page({zh:false}).btn);
	console.log('PASS software page real render, exact button position, shared storage, re-read, validation, conflict, permission failures, double-submit, blank/missing, readonly, apk-only, English and Chinese');
})().catch(e=>{console.error(e);process.exitCode=1});
