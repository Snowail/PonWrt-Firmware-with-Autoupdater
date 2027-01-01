// SPDX-License-Identifier: MIT
// First-party task controls only. Never load/reparent an upstream form editor.
'use strict';
'require baseclass';
'require rpc';
'require uci';
'require ui';
'require ponwrt.page as pg';
'require ponwrt.controls as controls';
'require ponwrt.icons as icons';

const changeRPC=rpc.declare({object:'uci',method:'changes',reject:true});
const serviceRPC=rpc.declare({object:'service',method:'list',params:['name'],reject:true});
const initRPC=rpc.declare({object:'rc',method:'init',params:['name','action'],reject:true});
const W=()=>L.hasViewPermission()===true;
let mutationBusy=false;
function fail(message){const e=new Error(message);e.safe=true;throw e;}
function text(value){return typeof value==='string'?value:typeof value==='number'?String(value):'—';}
function notice(message,error=false){ui.addNotification(null,E('p',{},message),error?'error':'info');}
function showError(e){notice(e?.safe?e.message:'操作未完成，请刷新状态后重试。',true);}
const BUTTON_ICONS={'重新读取':'refresh','重新检测':'refresh','刷新状态':'refresh','刷新设备':'refresh','下载原始组播 M3U':'download','唤醒':'power','唤醒此设备':'power','启动 DAE':'power','停止 DAE':'power'};
function icon(name){return icons.node(name);}
function button(label,fn,primary=false,enabled=true){
 const symbol=BUTTON_ICONS[label];
 const kind=typeof primary==='string'?primary:/^(添加|新增|Add\b)/i.test(label)?'add':/^(删除|移除|Delete\b|Remove\b)/i.test(label)?'danger':primary?'primary':'secondary';
 const b=controls.button(label,{kind,icon:symbol,disabled:!enabled});
 if(fn)b.addEventListener('click',async()=>{if(b.disabled)return;b.disabled=true;
   try{await fn();}catch(e){showError(e);}finally{if(b.isConnected)b.disabled=!enabled;}});
 return b;
}
function readonlyNote(){return W()?null:E('p',{class:'pg-basic-muted'},'当前会话仅有读取权限。');}
function input(value='',placeholder='',type='text',max=128){
 const n=E('input',{type,class:'cbi-input-text',placeholder,maxlength:max,
  autocomplete:type==='password'?'new-password':'off',spellcheck:'false',disabled:!W()||null});
 n.value=value==null?'':String(value);return n;
}
function choose(options,value){
 const n=E('select',{class:'cbi-input-select',disabled:!W()||null},options.map(([v,label])=>E('option',{value:String(v)},label)));
 if(options.some(([v])=>String(v)===String(value)))n.value=String(value);return n;
}
function checkbox(label,checked=false){
 const c=E('input',{type:'checkbox',disabled:!W()||null});c.checked=!!checked;
 const row=E('label',{class:'pg-basic-check'},[c,E('span',{},label)]);
 return {input:c,node:row};
}
function toggle(label,checked=false,opts={}){const input=controls.toggle(checked,{label,disabled:!W()||!!opts.disabled,onChange:opts.onChange});return {input,node:controls.row(label,input,{hint:opts.hint})};}
// Live operation switches display only the last observed state. A click opens
// the existing confirmation; cancellation never leaves a visual false state.
function switchAction(label,state,fn,enabled=true){
 const node=controls.toggle(!!state,{label,disabled:!enabled||!W(),onChange:async(next,e,sw)=>{
  sw.checked=!!state;if(sw.disabled||!W())return;sw.disabled=true;
  try{await fn(next);}catch(err){showError(err);}finally{if(sw.isConnected)sw.disabled=!enabled||!W();}
 }});
 return E('div',{class:'pg-service-action-switch'},[E('span',{},label),node]);
}
function area(value='',placeholder='',rows=4){
 const n=E('textarea',{class:'cbi-input-text',rows,placeholder,disabled:!W()||null,spellcheck:'false'});
 n.value=value;return n;
}
function field(label,n,hint=''){const node=controls.field(label,n,{hint});node.classList.add('pg-basic-field');return node;}
// Status tone reflects the actual source, never inferred from success wording.
// Configuration switches are neutral; green only denotes observed running/link state.
function pill(label,tone='neutral'){
 if(!['neutral','live','off','unknown','warn'].includes(tone))tone='neutral';
 return E('span',{class:'pg-basic-pill pg-basic-pill-'+tone},[E('i',{'aria-hidden':'true'}),E('span',{},String(label))]);
}
function flagPill(value,on='已启用',off='停用'){
 return value==null?pill('未知','unknown'):pill(value?on:off,value?'neutral':'off');
}
function statusPill(s){return pill(statusText(s),s==null?'unknown':s.running?'live':'off');}
const METRIC_ICONS={'当前状态':'activity','进程状态':'activity','服务':'activity','引擎版本':'chip','开机自启':'power','自动更新':'refresh','现有规则':'log','获得映射':'route','服务开关':'power','已配置网络':'network','模式':'tv','组播代理':'route','HTTP 转播':'link','当前映射':'route','打印机':'printer','监听 LAN':'network'};
function facts(rows){return E('div',{class:'pg-basic-facts'},rows.map(([label,value])=>E('div',{class:'pg-basic-fact'},[
 E('small',{},[METRIC_ICONS[label]?icon(METRIC_ICONS[label]):null,E('span',{},label)].filter(Boolean)),
 value?.nodeType===1?value:E('strong',{},text(value))])));}
function row(title,desc,controls=[],meta={}){return E('div',{class:'pg-basic-row'},[
 meta.icon?E('span',{class:'pg-basic-row-symbol'},icon(meta.icon)):null,
 E('div',{class:'pg-basic-row-text'},[E('strong',{},title),desc?E('small',{},desc):null,meta.note?E('div',{class:'pg-basic-row-advice'},[icon('info'),E('span',{},meta.note)]):null].filter(Boolean)),
 meta.status||controls.filter(Boolean).length?E('div',{class:'pg-basic-actions'},[meta.status,...controls].filter(Boolean)):null].filter(Boolean));}
function details(title,children){return E('details',{class:'pg-basic-details'},[E('summary',{},[icon('info'),E('span',{},title)]),...children]);}
function actions(...children){return E('div',{class:'pg-basic-actions'},children.filter(Boolean));}
function fields(...children){return E('div',{class:'pg-basic-fields'},children.filter(Boolean));}
function textNote(s){return E('p',{class:'pg-basic-muted'},s);}
function empty(s){return E('p',{class:'pg-basic-empty'},[icon('info'),E('span',{},s)]);}
const CARD_ICONS={
 '服务状态':'activity','常用设置':'settings','完整配置':'terminal','域名更新':'refresh','我的域名':'link','添加 Cloudflare 域名':'edit',
 '屏蔽概览':'shield','平台固件更新':'game','控制设备':'devices','连接测试允许域名':'shield','快速开关':'power','首次设置':'game','高级说明':'info','状态':'activity','当前接入':'tv','确认或回滚变更':'clock','选择观看方式':'tv','选择接入方式':'tv','业务接入':'network','运营商专网地址':'route','组播接入':'route','如何观看':'devices',
 '映射状态':'activity','现有映射':'route','添加 UDP 映射':'edit','当前映射':'route','已知与收藏设备':'devices','手动唤醒':'power',
 '隧道状态':'activity','连接服务器':'link','转发规则':'route','添加 TCP 转发':'edit','我的网络':'network','添加网络':'edit',
 '观看方式':'tv','频道列表':'log','导入频道':'download','HTTP 私网订阅':'shield','当前状态':'activity','共享列表':'printer','添加打印机':'edit','客户端连接':'devices',
 '已识别的连接':'usb','备用接口':'network','接入指南':'info'
};
function card(title,descr,children,buttons=[]){
 const node=pg.card(E('span',{class:'pg-basic-card-title'},[icon(CARD_ICONS[title]||'box'),E('span',{},title)]),descr,children.filter(Boolean),buttons);
 node.classList.add('pg-basic-card');return node;
}
// Each page uses proportional task cards; sparse status/record cards no longer
// occupy the entire desktop width. The container, not viewport, controls wrap.
const PAGE_SPANS={
 'DAE 透明代理':[12,7,5],'动态域名 DDNS':[12,12,12],'公网端口 NATMap':[12,5,7],'反向隧道 FRP':[5,7,5,7],
 '虚拟局域网 ZeroTier':[12,5,7],'自动端口映射 UPnP':[5,7],'网络唤醒 WoL':[8,4],
 'IPTV 接入':[12,8,4],'IPTV 频道与客户端':[12,7,5,12],'游戏机屏蔽':[12,12,6,6],
 'USB 移动网络':[5,7,6,6],'USB 打印机共享':[12,6,6,12]
};
function layout(title,desc,cards,top=[]){
 const css=E('link',{rel:'stylesheet',href:L.resource('ponwrt/basic/service.css')+'?v='+encodeURIComponent(L.env?.resource_version||'')});
 const available=cards.filter(Boolean),spans=PAGE_SPANS[title]||[];
 // Alternate transaction/error layouts stay full-width, never obscure a pending confirmation.
 if(available.length===spans.length)available.forEach((n,i)=>n.style.setProperty('--pg-basic-span',spans[i]));
 return E('div',{class:'pg-basic-service'},[css,pg.header(title,desc,top),readonlyNote(),E('div',{class:'pg-basic-service-grid'},available)].filter(Boolean));
}
function confirm(title,description,fn,label='确认'){
 // The outer page is never held busy by an Escape/cancelled modal.
 const cancel=E('button',{type:'button',class:'btn',click:()=>ui.hideModal()},'取消');
 const go=E('button',{type:'button',class:'btn cbi-button-action',disabled:!W()||null},label);
 go.addEventListener('click',async()=>{if(go.disabled||!W()||mutationBusy)return;go.disabled=true;cancel.disabled=true;mutationBusy=true;
  try{ui.hideModal();await fn();}catch(e){showError(e);}finally{mutationBusy=false;}});
 ui.showModal(title,[E('p',{},description),E('div',{class:'right'},[cancel,' ',go])]);
}
function reload(){location.reload();}
async function status(name){
 try{
  const r=await serviceRPC(name);
  if(!r||typeof r!=='object'||Array.isArray(r))return null;
  const s=r[name];if(!s)return {running:false,instances:{}};
  if(!s.instances||typeof s.instances!=='object')return {running:false,instances:{}};
  return {running:Object.values(s.instances).some(i=>i?.running===true),instances:s.instances};
 }catch(e){return null;}
}
function statusText(s){return s==null?'状态不可用':s.running?'运行中':'未运行';}
async function init(name,action){
 if(!W())fail('没有写入权限');
 // Finite own service and action list; no arbitrary command string.
 if(!['dae','ddns'].includes(name)||!['start','stop','enable','disable'].includes(action))fail('操作范围无效');
 const r=await initRPC(name,action);
 if(r==null||r===false||(typeof r==='number'&&r!==0)||(typeof r==='object'&&Object.hasOwn(r,'result')&&r.result!==0&&r.result!==true))
   fail('服务操作失败，请刷新状态。');
 return r;
}
function clone(v){return JSON.parse(JSON.stringify(v));}
function snap(config){return clone(uci.sections(config).map(s=>s));}
function canonical(v){
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
 return JSON.stringify(v);
}
async function config(name,fresh=false){try{if(fresh)uci.unload(name);await uci.load(name);return snap(name);}catch(e){return null;}}
function sections(s,type){return Array.isArray(s)?s.filter(x=>x['.type']===type):[];}
function named(s,id,type){return sections(s,type).find(x=>x['.name']===id)||null;}
function yes(v){return /^1$|^true$|^yes$|^on$/.test(String(v||''));}
function name(v){return /^[A-Za-z][A-Za-z0-9_]{0,31}$/.test(v);}
function port(v){return /^(?:[1-9][0-9]{0,4})$/.test(v)&&+v<=65535;}
function integer(v,min,max){return /^(0|[1-9][0-9]*)$/.test(v)&&+v>=min&&+v<=max;}
function host(v){if(/^\d+(?:\.\d+){3}$/.test(v))return !!ipv4(v);return /^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*$/.test(v)&&v.length<=253;}
function domain(v){return v.includes('.')&&host(v)&&!/^\d+\.\d+\.\d+\.\d+$/.test(v);}
function ipv4(v){const a=String(v).split('.');return a.length===4&&a.every(x=>/^(0|[1-9][0-9]{0,2})$/.test(x)&&+x<=255)?a.map(Number):null;}
function private4(v){const a=ipv4(v);return !!a&&(a[0]===10||a[0]===172&&a[1]>=16&&a[1]<=31||a[0]===192&&a[1]===168);}
function safeSecret(v){return typeof v==='string'&&v.length<=512&&!/[\x00-\x1f\x7f]/.test(v);}
function idOf(s){const n=s?.['.name'];if(typeof n!=='string'||!/^[-A-Za-z0-9_]{1,64}$/.test(n))fail('配置项名称无效，请切换专业模式');return n;}
function newId(rows,stem){for(let n=1;n<=999;n++){const id='ponwrt_'+stem+'_'+n;if(!rows.some(s=>s['.name']===id))return id;}fail('配置项已达上限');}
async function pending(){
 const response=await changeRPC();
 if(!response||typeof response.changes!=='object'||response.changes==null||(Array.isArray(response.changes)&&response.changes.length!==0))fail('请先处理当前待应用修改。');
 for(const x of Object.values(response.changes))if(!Array.isArray(x))fail('待应用修改格式异常');
 return Object.fromEntries(Object.entries(response.changes).filter(([,v])=>v.length));
}
async function clean(){if(Object.keys(await pending()).length)fail('已有待应用修改，请先在专业模式或顶部提示处理。');}
// Only own one configuration file at a time, with a real fresh snapshot,
// exact named section(s), scalar changes, and rollback-protected native apply.
// Never silently apply existing/unrelated pending changes. The RPC delta is
// rechecked after save; uncertainty keeps the staged changes unapplied.
async function applyConfig(conf,old,plan){
 if(!W())fail('没有写入权限');
 if(!Array.isArray(old)||!Array.isArray(plan)||!plan.length)fail('没有可编辑的配置');
 const allowed=['dae','ddns','natmap','xfrpc','zerotier','upnpd','p910nd'];
 if(!allowed.includes(conf))fail('配置超出此页面范围');
 await clean();
 uci.unload(conf);const fresh=await config(conf);
 if(!fresh||canonical(fresh)!==canonical(old))fail('配置已改变，请刷新并重新确认。');
 const expected=new Map(),added=new Map(),touched=new Set();
 for(const op of plan){
  if(!['set','add'].includes(op.op)||!/^[-A-Za-z0-9_]{1,64}$/.test(op.sid)||!op.values||typeof op.values!=='object')fail('无效的配置请求');
  const prior=fresh.find(s=>s['.name']===op.sid);
  if(op.op==='add'){
   if(prior||!name(op.sid)||!name(op.type))fail('配置项已存在或类型无效');
   uci.add(conf,op.type,op.sid);added.set(op.sid,op.type);
  }else if(!prior)fail('配置项已不存在，请刷新');
  touched.add(op.sid);
  for(const [k,v] of Object.entries(op.values)){
   if(!name(k)||typeof v!=='string'||v.length>512||/[\x00-\x1f\x7f]/.test(v))fail('选项格式无效');
   if(op.op==='set'&&String(prior[k]??'')===v)continue;
   uci.set(conf,op.sid,k,v);expected.set(op.sid+'\0'+k,v);
  }
 }
 if(!expected.size&&!added.size)fail('未修改配置');
 await clean(); // still no remote staged changes before writing our scope
 await uci.save();
 const delta=await pending();
 if(Object.keys(delta).length!==1||!Array.isArray(delta[conf])||!delta[conf].length)fail('请在待应用队列中核对配置。');
 const seen=new Set(), addedSeen=new Set();
 for(const d of delta[conf]){
  if(!Array.isArray(d)||!touched.has(d[1]))fail('还有其他待应用修改，请先检查。');
  if((d[0]==='add'||d[0]==='set')&&d.length===3&&added.get(d[1])===d[2]){addedSeen.add(d[1]);continue;}
  if(d[0]==='set'&&d.length===4){
   const key=d[1]+'\0'+d[2];if(expected.get(key)!==String(d[3]))fail('还有其他待应用修改，请先检查。');
   seen.add(key);continue;
  }
  fail('待应用项包含未预期操作，请手动检查。');
 }
 if(seen.size!==expected.size||addedSeen.size!==added.size)fail('配置校验失败，请重新读取后重试。');
 // Native UCI checked apply; preserve LuCI connectivity warning and rollback.
 ui.changes.apply(true);
}
function change(conf,old,plan,description){return confirm('确认保存并应用',description,()=>applyConfig(conf,old,plan),'保存并应用');}
return baseclass.extend({W,fail,text,notice,showError,button,icon,pill,flagPill,statusPill,input,choose,checkbox,toggle,switchAction,area,field,facts,row,details,actions,fields,textNote,empty,card,layout,confirm,reload,status,statusText,init,config,sections,named,yes,name,port,integer,host,domain,ipv4,private4,safeSecret,idOf,newId,clean,applyConfig,change});
