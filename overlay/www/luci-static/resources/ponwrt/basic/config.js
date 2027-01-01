'use strict';
'require baseclass';
'require uci';
'require rpc';
'require request';
'require ui';
'require dom';
'require ponwrt.page as page';
'require ponwrt.controls as controls';
'require ponwrt.network-page as net';
const tr=net.tr;
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const changeRPC=rpc.declare({object:'uci',method:'changes',reject:true});
const transactionStatus=rpc.declare({object:'ponwrt.wanvlan',method:'basic_status',expect:{'':{}}});
const clone=x=>JSON.parse(JSON.stringify(x));
function canonical(v){if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';return JSON.stringify(v);}
async function load(names){const state={},perms={};await Promise.all(names.map(async name=>{try{await uci.load(name);state[name]=clone(uci.sections(name));perms[name]=!!L.hasViewPermission()&&!!(await access('uci',name,'write'));}catch(e){state[name]=null;perms[name]=false;}}));return {state,perms};}
function sections(data,c,t){return (data.state[c]||[]).filter(x=>x['.type']===t);}
function unique(items){return items.length===1?items[0]:null;}
function allowed(data,configs){return configs.every(c=>data.perms[c]===true&&data.state[c]!==null)&&!!L.hasViewPermission();}
function input(type,value,attrs={}){if(type==='checkbox'){const n=controls.toggle(!!value,{label:attrs['aria-label'],disabled:!!attrs.disabled});for(const k of ['id','title'])if(attrs[k])n.setAttribute(k,attrs[k]);return n;}const n=E('input',{type,...attrs});n.value=value??'';return n;}
function select(items,value){const n=E('select',{},items.map(([v,l])=>E('option',{value:v},l)));n.value=value;return n;}
function field(title,node,hint){const n=controls.field(title,node,{hint});n.classList.add('pg-basic-field');n.querySelector('.pg-field-label')?.classList.add('pg-basic-label');return n;}
function check(title,on){return field(title,input('checkbox',on));}
function button(label,fn,primary=false,disabled=false){return controls.button(label,{kind:typeof primary==='string'?primary:/^(添加|新增|Add\b)/i.test(label)?'add':/^(删除|移除|Delete\b|Remove\b)/i.test(label)?'danger':primary?'primary':'secondary',disabled,onClick:fn});}
function warn(text){return E('p',{class:'alert-message warning'},text);}
function changes(data,names){return names.map(n=>canonical(data.state[n]));}
// Native rpcd returns {changes:[]} when clean, or a config -> tuple list.
// Do not use LuCI uci.changes() here: its default can mask malformed replies.
async function pending(){
 const reply=await changeRPC().catch(()=>null), c=reply?.changes;
 if(!c||typeof c!=='object'||Array.isArray(c)&&c.length!==0)throw Error('unverified');
 const out=Object.create(null);
 for(const [name,rows] of Object.entries(c)){
  if(!Array.isArray(rows))throw Error('unverified');
  if(rows.length)out[name]=rows;
 }
 return out;
}
const present=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const identifier=v=>typeof v==='string'&&/^[-A-Za-z0-9_]+$/.test(v);
function optionDelta(prior,k,value,adding){
 const old=prior?.[k], exists=!!prior&&present(prior,k);
 // Native uci.set treats an empty scalar as unset; rpcd add ignores it.
 if(value===null||value==='')return !adding&&exists?[['remove']]:[];
 if(typeof value!=='string'&&!Array.isArray(value)||Array.isArray(value)&&!value.every(v=>typeof v==='string'))throw Error('operation');
 if(Array.isArray(value)){
  return [...(exists?[['remove']]:[]),...value.map(v=>['list-add',v])];
 }
 if(exists&&old===value)return [];
 return [...(Array.isArray(old)?[['remove']]:[]),['set',value]];
}
// Build a frozen, exact per-section delta before mutating the UCI draft.
// The native RPC may reorder different options, but ordered list operations,
// section creation order and each option's operation/value must match exactly.
function expectedDelta(state,configs,operations){
 const expected=new Map();
 for(const conf of configs){
  if(!Array.isArray(state[conf]))throw Error('unverified');
  expected.set(conf,{known:new Map(state[conf].map(s=>[s['.name'],s])),byId:new Map(),created:[]});
 }
 for(const op of operations){
  const c=expected.get(op.config);
  if(!c)throw Error('operation');
  const group={header:null,options:new Map()};
  if(op.action==='add'){
   const named=op.name!==undefined&&op.name!==null;
   if(!identifier(op.type)||named&&(!identifier(op.name)||c.known.has(op.name)||c.byId.has(op.name)))throw Error('operation');
   group.header=[named?'set':'add',op.type];
   c.created.push({sid:named?op.name:null,group});
   if(named)c.byId.set(op.name,group);
  }else{
   if(!identifier(op.section)||!c.known.has(op.section)||c.byId.has(op.section))throw Error('operation');
   if(op.action==='remove'){
    group.header=['remove'];c.byId.set(op.section,group);continue;
   }
   if(op.action!=='set')throw Error('operation');
   c.byId.set(op.section,group);
  }
  if(!op.values||typeof op.values!=='object'||Array.isArray(op.values))throw Error('operation');
  for(const [k,v] of Object.entries(op.values)){
   if(!identifier(k))throw Error('operation');
   const delta=optionDelta(op.action==='add'?null:c.known.get(op.section),k,v,op.action==='add');
   if(delta.length)group.options.set(k,delta);
  }
  if(op.action==='set'&&!group.options.size)c.byId.delete(op.section);
 }
 return expected;
}
function matchingDelta(expected,actual){
 if(!actual||typeof actual!=='object'||Array.isArray(actual))return false;
 for(const name of Object.keys(actual))if(!expected.has(name))return false;
 for(const [name,exp] of expected){
  const groups=new Map(),created=[];
  for(const d of actual[name]||[]){
   if(!Array.isArray(d)||!identifier(d[1]))return false;
   const [act,sid,opt,val]=d;
   if(!groups.has(sid))groups.set(sid,{header:null,options:new Map()});
   const g=groups.get(sid);
   if((act==='set'||act==='add')&&d.length===3&&identifier(opt)){
    if(g.header||g.options.size)return false;
    g.header=[act,opt];created.push(sid);
   }else if(act==='remove'&&d.length===2){
    if(g.header||g.options.size)return false;
    g.header=['remove'];
   }else if(identifier(opt)&&((act==='set'||act==='list-add')&&d.length===4&&typeof val==='string'||act==='remove'&&d.length===3)){
    if(g.header?.[0]==='remove')return false;
    if(!g.options.has(opt))g.options.set(opt,[]);
    g.options.get(opt).push(d.length===4?[act,val]:[act]);
   }else return false;
  }
  if(created.length!==exp.created.length)return false;
  const byId=new Map(exp.byId);
  for(let i=0;i<created.length;i++){
   const sid=created[i],item=exp.created[i];
   if(item.sid!==null){if(sid!==item.sid)return false;}
   else{
    // Anonymous IDs are assigned by rpcd; do not associate them with old or
    // explicitly named sections. The full group must still match.
    if(exp.known.has(sid)||byId.has(sid))return false;
    byId.set(sid,item.group);
   }
  }
  if(byId.size!==groups.size)return false;
  for(const [sid,g] of groups){
   const e=byId.get(sid);
   if(!e||canonical(g.header)!==canonical(e.header)||g.options.size!==e.options.size)return false;
   for(const [key,delta] of g.options)if(!e.options.has(key)||canonical(delta)!==canonical(e.options.get(key)))return false;
  }
 }
 return Object.keys(actual).length>0;
}
// Use the native rollback endpoint and confirmation loop directly. Native
// ui.changes.apply(true) can stop for a second connectivity dialog *after*
// validating our draft; an unchecked option there also bypasses rollback.
// This page has already obtained explicit consent and disclosed that risk.
async function applyReviewed(expected,verify){
 if(!matchingDelta(expected,await pending()))throw Error('extra');
 if(!L.hasViewPermission())throw Error('permission');
 // No unrelated asynchronous operation between final delta check and request.
 // The native API is still two requests, not an atomic compare-and-apply.
 const apply=request.request(L.url('admin/uci','apply_rollback'),{method:'post',query:{sid:L.env.sessionid,token:L.env.token}});
 ui.hideModal();
 ui.changes.displayStatus('notice spinning',E('p',{},tr('正在应用配置…','Applying configuration…')));
 try{
  const response=await apply;
  if(response.status===200){
   const auth=response.json();
   if(!auth||typeof auth.token!=='string'||!auth.token)throw Error('token');
   const deadline=Date.now()+L.env.apply_rollback*1000;
   // A physical topology change must prove its native runtime state before
   // confirming. If validation or transport fails, leave the original native
   // rollback deadline active; no blind confirmation or unguarded apply.
   if(typeof verify==='function'){
    ui.changes.displayStatus('notice spinning',E('p',{},tr('正在核对已应用的网络配置…','Verifying the applied network configuration…')));
    let valid=false;try{valid=await verify();}catch(e){}
    if(!valid||Date.now()>=deadline){
     ui.changes.displayStatus('warning',E('p',{},tr('请保持有线管理连接，等待系统自动回滚后刷新。','Keep your wired management connection and refresh after automatic rollback.')));
     return;
    }
   }
   ui.changes.confirm(true,deadline,auth.token);
   return;
  }
  if(response.status===204){
   ui.changes.displayStatus('notice',E('p',{},tr('没有待应用更改。','There are no pending changes.')));
  }else throw Error('apply');
 }catch(e){
  ui.changes.displayStatus('warning',E('p',{},tr('请重新连接并检查配置。若连接中断，请等待自动回滚。','Check the result after reconnecting. If connection was lost, wait for automatic rollback.')));
 }
 window.setTimeout(()=>ui.changes.displayStatus(false),L.env.apply_display*1000);
}
function normalizedOperations(state,operations){
 const out=[];
 for(const op of operations){
  if(op.action!=='set'){out.push(clone(op));continue;}
  const old=state[op.config]?.find(s=>s['.name']===op.section);
  if(!old)throw Error('operation');
  const item=setOp(op.config,op.section,old,op.values);
  if(item)out.push(item);
 }
 return clone(out);
}
const fieldLabels={
 hardware_accounting:['硬件流量统计','Hardware traffic statistics'],
 ipaddr:['IPv4 管理地址','IPv4 management address'],netmask:['子网掩码','Subnet mask'],ip6addr:['IPv6 管理地址','IPv6 management address'],ip6ifaceid:['IPv6 接口后缀','IPv6 interface suffix'],ula_prefix:['IPv6 ULA 前缀','IPv6 ULA prefix'],dhcpv4:['DHCPv4 自动分配','DHCPv4 address assignment'],start:['DHCP 起始偏移','DHCP start offset'],limit:['DHCP 地址数量','DHCP lease count'],leasetime:['租约时间','Lease time'],force:['强制 DHCP','Force DHCP'],ignore:['忽略接口','Ignore interface'],ra:['IPv6 RA','IPv6 RA'],ra_slaac:['IPv6 SLAAC','IPv6 SLAAC'],mac:['MAC 地址','MAC address'],ip:['IP 地址','IP address'],
 server:['上游服务器','Upstream servers'],address:['固定域名解析','Fixed domain answers'],noresolv:['使用专用上游','Dedicated upstreams'],resolvfile:['解析配置文件','Resolver configuration file'],nohosts:['忽略 /etc/hosts','Ignore /etc/hosts'],dualstack_ip_selection:['IPv4 / IPv6 双栈择优','Dual-stack selection'],conf_files:['SmartDNS 配置文件','SmartDNS configuration files'],learned:['使用运营商 DNS','Use ISP DNS'],exclude:['排除的自动上游','Excluded learned resolvers'],presets_initialized:['初始化 DNS 预设','Initialize DNS presets'],domain:['域名','Domain'],target:['目标','Target'],kind:['规则类型','Rule type'],local_scope:['本地域名范围','Local domain scope'],proto:['协议','Protocol'],port:['端口','Port'],
 input:['入站策略','Input policy'],output:['出站策略','Output policy'],forward:['转发策略','Forward policy'],syn_flood:['SYN 洪泛保护（旧设置）','SYN flood protection (legacy setting)'],synflood_protect:['SYN 洪泛保护','SYN flood protection'],drop_invalid:['丢弃无效数据包','Drop invalid packets'],flow_offloading:['软件流量卸载','Software flow offloading'],flow_offloading_hw:['硬件 PPE/NPU 卸载','Hardware PPE/NPU offloading'],fullcone:['FullCone NAT','FullCone NAT'],fullcone6:['FullCone NAT6','FullCone NAT6'],masq:['IPv4 NAT','IPv4 NAT'],masq6:['IPv6 NAT','IPv6 NAT'],src:['来源区域','Source zone'],dest:['目标区域','Destination zone'],family:['地址族','Address family'],src_ip:['来源地址','Source address'],dest_ip:['目标地址','Destination address'],src_port:['来源端口','Source port'],src_dport:['外部端口','External port'],dest_port:['内网目标端口','Destination port'],reflection:['NAT 回流','NAT reflection'],
 hostname:['设备名称','Hostname'],zonename:['时区','Time zone'],timezone:['时区配置','Time zone configuration'],lang:['界面语言','Language'],enabled:['启用状态','Enabled'],enable_server:['本地 NTP 服务','Local NTP server'],use_dhcp:['使用 DHCP 提供的 NTP','Use DHCP NTP servers'],interface:['绑定接口','Interface'],name:['名称','Name'],alias:['设备别名','Device alias'],icon:['设备图标','Device icon'],hostid:['IPv6 固定后缀','IPv6 fixed suffix'],dhcpv6:['DHCPv6 地址分配','DHCPv6 address assignment'],device:['设备','Device'],username:['账号','Username'],password:['密码','Password'],
 ponwrt_vpn:['VPN 类型','VPN type'],ponwrt_name:['隧道名称','Tunnel name'],ponwrt_endpoint:['公网连接地址','Public endpoint'],ponwrt_lan:['允许访问局域网','Allow LAN access'],ponwrt_full:['IPv4 全流量转发','Route all IPv4 traffic'],ponwrt_public_key:['本机公钥','Local public key'],private_key:['私钥','Private key'],preshared_key:['预共享密钥','Preshared key'],public_key:['对端公钥','Peer public key'],listen_port:['监听端口','Listen port'],addresses:['隧道地址','Tunnel addresses'],allowed_ips:['允许的地址或网段','Allowed addresses or networks'],route_allowed_ips:['设置对应路由','Install routes'],persistent_keepalive:['保持连接间隔（秒）','Keepalive interval (seconds)'],endpoint_host:['对端地址','Peer endpoint'],endpoint_port:['对端端口','Peer port'],description:['设备名称','Device name'],disabled:['启用状态','Enabled'],network:['关联接口','Assigned interfaces'],mtu:['MTU','MTU']
};
const boolKeys=new Set(['hardware_accounting','force','ignore','ra_slaac','noresolv','nohosts','dualstack_ip_selection','learned','presets_initialized','syn_flood','synflood_protect','drop_invalid','flow_offloading','flow_offloading_hw','fullcone','fullcone6','masq','masq6','reflection','enabled','enable_server','use_dhcp','ponwrt_lan','ponwrt_full','route_allowed_ips']);
function fieldLabel(k){return present(fieldLabels,k)?tr(...fieldLabels[k]):k;}
function safePreviewValue(k,v){
 if(v===undefined||v===null||v===''||Array.isArray(v)&&!v.length)return tr('未显式设置','Not explicitly set');
 if(/(?:password|passwd|username|secret|token|credential|auth|private.?key|preshared.?key|psk|api.?key|access.?key|pin)/i.test(k))return '••••••';
 if(Array.isArray(v))return v.map(x=>safePreviewValue(k,x)).join('、');
 if(k==='disabled'&&['1','0'].includes(v))return v==='0'?tr('开启','Enabled'):tr('关闭','Disabled');
 if(k==='ponwrt_vpn'&&['home','client'].includes(v))return v==='home'?tr('家庭 VPN','Home VPN'):tr('连接远端 VPN','Remote VPN client');
 if(boolKeys.has(k)&&['1','0'].includes(v))return v==='1'?tr('开启','Enabled'):tr('关闭','Disabled');
 if((k==='dhcpv4'||k==='ra')&&['server','disabled'].includes(v))return v==='server'?tr('开启','Enabled'):tr('关闭','Disabled');
 if(['input','output','forward','target'].includes(k)&&['ACCEPT','DROP','REJECT'].includes(v))return ({ACCEPT:tr('放行','Allow'),DROP:tr('丢弃','Drop'),REJECT:tr('拒绝','Reject')})[v];
 // Mask userinfo or query-bearing URLs as they may carry embedded tokens.
 return String(v).replace(/(\w+:\/\/)[^\s/@]+@/g,'$1••••••@').replace(/(\w+:\/\/[^\s?#]+)\?[^\s#]+/g,'$1?••••••');
}
function sectionLabel(conf,old,op){
 const type=old?.['.type']||op.type, sid=op.section||op.name, val={...old,...op.values};
 if(conf==='network'&&sid==='pw_vpn')return tr('VPN 隧道','VPN tunnel')+' · '+safePreviewValue('name',val.ponwrt_name||sid);
 if(conf==='network'&&type==='wireguard_pw_vpn')return tr('VPN 连接设备','VPN peer')+' · '+safePreviewValue('name',val.description||sid||'');
 if(conf==='firewall'&&/^pw_vpn_(?:zone|input|lan|out)$/.test(sid||''))return tr('VPN 防火墙','VPN firewall')+' · '+({pw_vpn_zone:tr('独立区域','Dedicated zone'),pw_vpn_input:tr('UDP 监听','UDP listener'),pw_vpn_lan:tr('局域网访问','LAN access'),pw_vpn_out:tr('互联网访问','Internet access')})[sid];
 if(conf==='network'&&sid==='lan')return tr('局域网地址','LAN addressing');
 if(conf==='network'&&type==='globals')return tr('IPv6 全局设置','Global IPv6 settings');
 if(conf==='dhcp'&&type==='dhcp')return tr('自动地址分配','Automatic addressing')+' · '+(val.interface||sid||'');
 if(conf==='dhcp'&&type==='host')return tr('固定地址绑定','Static lease')+' · '+safePreviewValue('name',old?.name||val.name||val.ip||sid);
 if(conf==='dhcp'&&type==='dnsmasq')return 'dnsmasq';
 if(conf==='smartdns'&&type==='ponwrt-upstream')return tr('DNS 上游','DNS upstream')+' · '+safePreviewValue('ip',val.ip);
 if(conf==='smartdns'&&type==='ponwrt-rule')return tr('域名规则','Domain rule')+' · '+safePreviewValue('domain',val.domain);
 if(conf==='smartdns'&&type==='server')return tr('原生 DNS 上游','Native DNS upstream')+' · '+safePreviewValue('ip',val.ip);
 if(conf==='smartdns')return 'SmartDNS';
 if(conf==='firewall'&&type==='defaults')return tr('防火墙通用设置','Firewall defaults');
 if(conf==='firewall'&&type==='zone')return (val.name||sid||'')+' · '+tr('防火墙区域','Firewall zone');
 if(conf==='firewall'&&['redirect','rule'].includes(type))return (type==='redirect'?tr('端口转发','Port forward'):tr('防火墙规则','Firewall rule'))+' · '+safePreviewValue('name',old?.name||val.name||sid);
 if(conf==='system'&&type==='timeserver')return tr('时间同步 NTP','NTP synchronization');
 if(conf==='system')return tr('系统设置','System settings');
 if(conf==='luci')return tr('界面设置','Interface settings');
 return conf+' · '+(sid||type||'');
}
function previewField(key,old,value,adding=false){
 const before=adding?null:safePreviewValue(key,old),after=safePreviewValue(key,value);
 return {key,label:fieldLabel(key),before,after:before==='••••••'&&after===before?tr('已更新（隐藏）','Updated (hidden)'):after};
}
// DNS owns and regenerates these anonymous declarative entries. Compare their
// user-visible content, rather than showing an equal entry as deleted + added.
// The original reviewed UCI operations are still validated exactly before Apply.
function managedDNSKey(type,v){
 if(type==='ponwrt-upstream')return [v.ip,v.proto||'udp',v.port||'53'].join('\\0');
 if(type==='ponwrt-rule')return v.domain;
 return null;
}
function managedDNSOptions(type,v){
 const out=Object.fromEntries(Object.entries(v).filter(([k])=>!k.startsWith('.')));
 if(type==='ponwrt-upstream'){out.proto=out.proto||'udp';out.port=out.port||'53';if(!out.name)delete out.name;}
 else if(type==='ponwrt-rule'){out.target=out.target||'';out.enabled=out.enabled==='1'?'1':'0';if(!out.local_scope)delete out.local_scope;}
 return out;
}
function previewRows(state,plan){
 const result=[],paired=new Map(),skip=new Set();
 const active=state.smartdns?.some(s=>s['.type']==='ponwrt-policy'&&s.enabled==='1')&&state.dhcp?.some(s=>s['.type']==='dnsmasq'&&s.noresolv==='1');
 // Only installed/managed SmartDNS replacement rows can be paired; a legacy
 // migration continues to show its real deletions and additions.
 if(active)for(const op of plan){
  if(op.config!=='smartdns'||op.action!=='add'||!['ponwrt-upstream','ponwrt-rule'].includes(op.type))continue;
  const key=managedDNSKey(op.type,op.values),candidates=plan.filter(x=>x.config==='smartdns'&&x.action==='remove'&&!skip.has(x));
  const found=candidates.filter(x=>{const old=state.smartdns.find(s=>s['.name']===x.section);return old?.['.type']===op.type&&managedDNSKey(op.type,old)===key;});
  if(found.length!==1)continue;
  const old=state.smartdns.find(s=>s['.name']===found[0].section);
  paired.set(op,{old,before:managedDNSOptions(op.type,old),after:managedDNSOptions(op.type,op.values)});skip.add(found[0]);
 }
 // Relative order of existing matched entries remains a real change if a
 // user removes/re-adds the same resolver or domain at a different position.
 for(const type of ['ponwrt-upstream','ponwrt-rule']){
  const matched=[...paired.entries()].filter(([op])=>op.type===type),ids=matched.map(([,m])=>m.old['.name']);
  const before=state.smartdns?.filter(s=>ids.includes(s['.name']))||[];
  if(canonical(before.map(s=>s['.name']))!==canonical(ids)){
   const label=type==='ponwrt-upstream'?tr('DNS 上游顺序','DNS resolver order'):tr('域名规则顺序','Domain rule order');
   const rowText=v=>type==='ponwrt-upstream'?safePreviewValue('ip',v.ip)+' ('+(v.proto||'udp')+':'+(v.port||'53')+')':safePreviewValue('domain',v.domain);
   result.push({label:'SmartDNS',action:'set',fields:[{key:'order',label,before:before.map(rowText).join('、'),after:matched.map(([op])=>rowText(op.values)).join('、')}]});
  }
 }
 for(const op of plan){
  if(skip.has(op))continue;
  const match=paired.get(op),old=match?.old||state[op.config]?.find(s=>s['.name']===op.section),label=sectionLabel(op.config,old,op);
  if(op.action==='remove'){result.push({label,action:'remove',fields:[]});continue;}
  if(match){
   const fields=[...new Set([...Object.keys(match.before),...Object.keys(match.after)])].filter(k=>canonical(match.before[k])!==canonical(match.after[k])).map(k=>previewField(k,match.before[k],match.after[k]));
   if(fields.length)result.push({label,action:'set',fields});
   continue;
  }
  const fields=Object.entries(op.values||{}).filter(([k,v])=>{
   if(op.action==='add')return v!==null&&v!==''&&!(Array.isArray(v)&&!v.length);
   // Explicit defaults in the existing DNS save workflow have no effect on
   // the user's setting; avoid a misleading preview for representation only.
   if(active&&op.config==='smartdns'&&old?.['.type']==='ponwrt-policy'&&old[k]==null&&((k==='presets_initialized'||k==='learned')&&v==='1'))return false;
   if(active&&op.config==='smartdns'&&old?.['.type']==='smartdns'&&old[k]==null&&k==='dualstack_ip_selection'&&v==='1')return false;
   if(active&&op.config==='dhcp'&&old?.['.type']==='dnsmasq'&&old[k]==null&&k==='nohosts'&&v==='0')return false;
   if(active&&['server','address','exclude','conf_files'].includes(k)&&canonical(list(old?.[k]))===canonical(list(v)))return false;
   return true;
  }).map(([key,v])=>previewField(key,old?.[key],v,op.action==='add'));
  if(op.config==='dhcp'&&old?.['.type']==='dhcp'&&old.interface==='lan'&&fields.some(f=>['start','limit'].includes(f.key))){
   const lan=state.network?.find(s=>s['.name']==='lan'),lanOp=plan.find(s=>s.config==='network'&&s.section==='lan'&&s.action==='set'),a=lanAddress(lan),b=lanAddress(lan?{...lan,...lanOp?.values}:null),prevStart=Number(old.start??'100'),prevLimit=Number(old.limit??'150'),nextStart=Number(op.values.start??old.start??'100'),nextLimit=Number(op.values.limit??old.limit??'150');
   if(a&&b&&[prevStart,prevLimit,nextStart,nextLimit].every(x=>Number.isInteger(x)&&x>0)&&prevStart+prevLimit-1<a.size&&nextStart+nextLimit-1<b.size){
    for(let i=fields.length-1;i>=0;i--)if(['start','limit'].includes(fields[i].key))fields.splice(i,1);
    for(const [key,l,oldIP,newIP] of [['start',tr('分配起始地址','First assigned address'),a.base+prevStart,b.base+nextStart],['limit',tr('分配结束地址','Last assigned address'),a.base+prevStart+prevLimit-1,b.base+nextStart+nextLimit-1]])if(oldIP!==newIP)fields.push({key,label:l,before:format4(oldIP),after:format4(newIP)});
   }
  }
  if(op.action==='add'||fields.length)result.push({label,action:op.action,fields});
 }
 return result;
}
function previewList(rows){
 return E('ul',{class:'pg-basic-change-list'},rows.map(row=>E('li',{class:'pg-basic-change-group'},[
  E('strong',{},(row.action==='add'?tr('新增：','Add: '):row.action==='remove'?tr('删除：','Remove: '):'')+row.label),
  row.fields.length?E('ul',{},row.fields.map(f=>E('li',{'data-option':f.key},[E('span',{},f.label+'：'),E('span',{},(row.action==='add'?'':f.before+' → ')+f.after)]))):null
 ])));
}
function stage(data,configs,operations,descriptions,opts={}){
 if(!allowed(data,configs))return ui.addNotification(null,E('p',{},tr('当前会话无写入权限。','This session has no write permission.')));
 let plan,rows;
 try{
  plan=normalizedOperations(data.state,operations);
  expectedDelta(data.state,configs,plan);
  rows=previewRows(data.state,plan);
 }catch(e){return ui.addNotification(null,E('p',{},tr('本次修改校验失败，请重新读取配置后重试。','Refresh the configuration to review these changes.')));}
 if((!plan.length||!rows.length)&&!(opts.sideOnly===true&&typeof opts.beforeSave==='function'&&!plan.length))return ui.addNotification(null,E('p',{},tr('没有需要修改的设置。','No settings need changing.')));
 const baseline=changes(data,configs),scope=configs.slice(),ack=E('input',{type:'checkbox'}),extra=(opts.extraConfirm||[]).map(text=>({text,input:E('input',{type:'checkbox'})})),msg=E('p',{'aria-live':'polite'});let busy=false;
 const proceed=button(tr('确认并应用','Confirm & apply'),async()=>{
  if(busy||!ack.checked||extra.some(x=>!x.input.checked)||!L.hasViewPermission())return;busy=true;proceed.disabled=true;
  try{
   if(Object.keys(await pending()).length||(await transactionStatus().catch(()=>null))?.pending)throw Error('pending');
   // Do not silently apply another tab's changes or stale form snapshots.
   for(const c of scope)uci.unload(c);
   const now=await load(scope);if(!allowed(now,scope)||canonical(changes(now,scope))!==canonical(baseline))throw Error('stale');
   if(opts.preflight&&!(await opts.preflight(now)))throw Error('stale');
   const expected=expectedDelta(now.state,scope,plan);
   if(Object.keys(await pending()).length)throw Error('pending');
   // Optional display-only side transaction (topology revision save).
   // It executes only after consent, refreshed config and full preflight.
   if(opts.beforeSave){await opts.beforeSave();if(Object.keys(await pending()).length)throw Error('pending');}
   if(!plan.length){ui.hideModal();ui.addNotification(null,E('p',{},tr('设备记录已清理。','Device record cleared.')));return;}
   for(const op of plan){if(!scope.includes(op.config)||!now.perms[op.config])throw Error('permission');
    if(op.action==='add'){const sid=uci.add(op.config,op.type,op.name);for(const [k,v] of Object.entries(op.values))uci.set(op.config,sid,k,v);}
    else if(op.action==='remove')uci.remove(op.config,op.section);
    else if(op.action==='set'){for(const [k,v] of Object.entries(op.values))if(v===null)uci.unset(op.config,op.section,k);else uci.set(op.config,op.section,k,v);}
    else throw Error('operation');
   }
   await uci.save();
   // On mismatch leave all pending modifications for the user to review.
   await applyReviewed(expected,opts.verify);
  }catch(e){if(e.message==='extra'||e.message==='pending')Promise.resolve(ui.changes.init()).catch(()=>{});dom.content(msg,E('span',{},e.message==='pending'?tr('已有未应用更改，请先在顶部更改指示器处理。','Resolve existing unapplied changes using the changes indicator first.'):e.message==='extra'||e.message==='unverified'?tr('请先在顶部更改指示器核对待应用修改。','Review pending changes using the changes indicator before applying.'):e.message==='stale'?tr('配置已变化或权限不足，请刷新本页后重试。','Configuration changed or permission was lost. Refresh before retrying.'):tr('保存未完成，未发起应用。请检查原生待应用更改和权限。','Save did not complete; no Apply was initiated. Check pending native changes and permissions.')));}finally{busy=false;proceed.disabled=false;}
 },true);
 ui.showModal(tr('预览更改','Review changes'),[previewList(rows),E('p',{},opts.warning||tr('应用采用原生连接检查与回滚。请保留有线管理连接，不要同时应用其他设置。','Apply uses the native connectivity check and rollback. Keep a wired management connection; do not apply concurrent changes.')),E('label',{class:'pg-basic-check'},[ack,tr(' 我已核对以上变更并同意应用。',' I reviewed these changes and agree to apply.')]),...extra.map(x=>E('label',{class:'pg-basic-check'},[x.input,x.text])),plan.some(op=>op.config==='network'&&(op.action!=='set'||Object.keys(op.values).some(k=>['ipaddr','ip6addr','netmask','device','proto','disabled'].includes(k))))?E('p',{class:'pg-muted'},tr('管理地址或连接方式可能更改。失去连接时，请使用新的管理地址重新连接；未能确认时系统将自动回滚。','The management address or connection may change. Reconnect at the new address; unconfirmed changes roll back automatically.')):null,msg,E('div',{class:'pg-toolbar-row'},[button(tr('取消','Cancel'),ui.hideModal),proceed])]);
}
function setOp(config,section,old,values){
 const out={};
 for(const [k,v] of Object.entries(values)){
  if(canonical(old[k])===canonical(v))continue;
  if(v===null||v===''||Array.isArray(v)&&v.length===0){if(present(old,k))out[k]=null;}else out[k]=v;
 }
 return Object.keys(out).length?{action:'set',config,section,values:out}:null;
}
function addOp(config,type,values,name){return {action:'add',config,type,values,name};}
function removeOp(config,section){return {action:'remove',config,section};}
function ip4(s){if(typeof s!=='string'||!/^\d{1,3}(?:\.\d{1,3}){3}$/.test(s))return null;const p=s.split('.');if(p.some(x=>Number(x)>255||x.length>1&&x[0]==='0'))return null;return p.reduce((n,x)=>n*256+Number(x),0);}
function format4(n){return [24,16,8,0].map(i=>Math.floor(n/2**i)%256).join('.');}
function prefix(mask){const m=ip4(mask);if(m==null)return null;const b=m.toString(2).padStart(32,'0');return /^1*0*$/.test(b)?b.indexOf('0')<0?32:b.indexOf('0'):null;}
function subnet(addr,bits){const a=ip4(addr),n=Number(bits);if(a==null||!Number.isInteger(n)||n<1||n>30)return null;const size=2**(32-n),base=Math.floor(a/size)*size,last=base+size-1;return {a,base,last,size,prefix:n,mask:format4(2**32-size)};}
function lanAddress(section){if(!section||section.proto!=='static')return null;const raw=Array.isArray(section.ipaddr)?section.ipaddr.length===1?section.ipaddr[0]:null:section.ipaddr;if(typeof raw!=='string')return null;const part=raw.split('/');if(part.length>2)return null;const bits=part.length===2?Number(part[1]):prefix(section.netmask),net=subnet(part[0],bits);if(!net||net.a===net.base||net.a===net.last)return null;return {...net,ip:part[0],cidr:part.length===2,list:Array.isArray(section.ipaddr)};}
function validMac(s){return typeof s==='string'&&/^(?:[0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(s)&&!(parseInt(s.slice(0,2),16)&1)&&s.toLowerCase()!=='00:00:00:00:00:00';}
function list(v){return Array.isArray(v)?v:typeof v==='string'&&v.length?v.split(/\s+/):[];}
 // odhcpd stores DHCPv6 host identifiers as hexadecimal suffixes, not fixed prefixes.
 function hostId(v){
  if(typeof v!=='string')return null;v=v.trim().toLowerCase();if(!v)return '';
  if(v.startsWith('::')){const p=v.slice(2).split(':');if(p.length>4||p.some(x=>!/^([0-9a-f]{1,4})$/.test(x)))return null;v=p.map(x=>x.padStart(4,'0')).join('');}
  if(!/^[0-9a-f]{1,16}$/.test(v))return null;v=v.replace(/^0+/,'');return v||null;
 }
 function hostIdLabel(v){const x=hostId(v);if(!x)return '';const groups=x.padStart(Math.ceil(x.length/4)*4,'0').match(/.{4}/g).map(y=>y.replace(/^0+(?=.)/,''));return '::'+groups.join(':');}
 function hostEditable(h){return !!h&&list(h.mac).length===1&&validMac(list(h.mac)[0])&&(h.ip==null||h.ip===''||ip4(h.ip)!=null)&&(h.hostid==null||hostId(h.hostid)!==null)&&(!list(h.interface).length||list(h.interface).join(',')==='lan')&&list(h.duid).length<=1;}
 function hostClearOp(h,keys){const values=Object.fromEntries(keys.map(k=>[k,null]));const fields=Object.keys(h).filter(k=>!k.startsWith('.')&&k!=='mac'&&!keys.includes(k)&&h[k]!=null&&h[k]!=='');return fields.length?setOp('dhcp',h['.name'],h,values):removeOp('dhcp',h['.name']);}
return baseclass.extend({load,sections,unique,allowed,input,select,field,check,button,warn,stage,setOp,addOp,removeOp,ip4,format4,prefix,subnet,lanAddress,validMac,list,hostId,hostIdLabel,hostEditable,hostClearOp,canonical,expectedDelta,matchingDelta,normalizedOperations,previewRows,safePreviewValue});
