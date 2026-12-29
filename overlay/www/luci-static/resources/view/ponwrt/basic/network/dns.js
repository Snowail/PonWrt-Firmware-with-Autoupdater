'use strict';
'require view';
'require rpc';
'require fs';
'require ui';
'require dom';
'require uci';
'require ponwrt.page as page';
'require ponwrt.network-page as net';
'require ponwrt.basic.config as cfg';
'require ponwrt.basic.dns-model as model';
'require ponwrt.controls as controls';
const tr=net.tr,configs=['smartdns','dhcp','network'];
const svc=rpc.declare({object:'service',method:'list',params:['name'],expect:{'':{}}}),devices=rpc.declare({object:'luci-rpc',method:'getNetworkDevices',expect:{'':{}}}),inventory=rpc.declare({object:'network.interface',method:'dump',expect:{'':{}}}),status=rpc.declare({object:'ponwrt.smartdns',method:'status',expect:{'':{}}}),probe=rpc.declare({object:'ponwrt.smartdns',method:'probe',expect:{'':{}}});
// Endpoint references and supplied vector artwork provenance: docs-dns-presets.md.
const providers=[
 {name:tr('阿里云 · AliDNS','Alibaba Cloud · AliDNS'),brand:'aliyun',v4:['223.5.5.5','223.6.6.6'],v6:['2400:3200::1','2400:3200:baba::1']},
 {name:tr('腾讯云 · DNSPod','Tencent Cloud · DNSPod'),brand:'tencent',v4:['119.29.29.29'],v6:['2402:4e00::','2402:4e00:1::']},
 {name:'114 DNS',brand:'114',v4:['114.114.114.114','114.114.115.115'],v6:[]},
 {name:'Cloudflare · 1.1.1.1',brand:'cloudflare',v4:['1.1.1.1','1.0.0.1'],v6:['2606:4700:4700::1111','2606:4700:4700::1001']}
];
// Monochrome geometry from owner-supplied SVGs; no SVG markup, source styles,
// external assets or executable content. The 114 clover is our own symbol.
const presetIcons={
 'aliyun':{"viewBox":"0 0 59.79 37.28","geometry":[["rect",{"x":"19.94","y":"16.3","width":"19.92","height":"4.49"}],["path",{"d":"M49.84,0H36.66l3.18,4.5,9.61,3a4.15,4.15,0,0,1,2.9,4V25.84h0a4.17,4.17,0,0,1-2.9,4l-9.61,2.94-3.18,4.5H49.84a9.94,9.94,0,0,0,9.95-10V10A10,10,0,0,0,49.84,0Z"}],["path",{"d":"M10,0H23.14L20,4.5l-9.61,3a4.16,4.16,0,0,0-2.91,4V25.84h0a4.18,4.18,0,0,0,2.91,4L20,32.78l3.18,4.5H10a10,10,0,0,1-10-10V10A10,10,0,0,1,10,0Z"}]]},
 'tencent':{"viewBox":"0 3 24 18","geometry":[["path",{"d":"M20.0483 17.1416C19.6945 17.4914 18.987 18.0161 17.7488 18.0161C17.2182 18.0161 16.5991 18.0161 16.3338 18.0161C15.98 18.0161 13.3268 18.0161 10.143 18.0161C12.4424 15.8298 14.3881 13.9932 14.565 13.8183C14.7419 13.6434 15.1841 13.2061 15.6263 12.8563C16.5107 12.0692 17.2182 11.9817 17.8373 11.9817C18.7217 11.9817 19.4292 12.3316 20.0483 12.8563C21.2864 13.9932 21.2864 16.0047 20.0483 17.1416ZM21.5518 11.457C20.6674 10.495 19.3408 9.88281 17.9257 9.88281C16.6875 9.88281 15.6263 10.3201 14.6534 11.0197C14.2997 11.3695 13.769 11.7194 13.3268 12.2441C12.9731 12.5939 5.36719 19.9401 5.36719 19.9401C5.80939 20.0276 6.34003 20.0276 6.78223 20.0276C7.22443 20.0276 16.0685 20.0276 16.4222 20.0276C17.1298 20.0276 17.6604 20.0276 18.191 19.9401C19.3408 19.8527 20.4905 19.4154 21.4633 18.5409C23.4975 16.6168 23.4975 13.381 21.5518 11.457Z"}],["path",{"d":"M9.1701 10.9323C8.19726 10.2326 7.22442 9.88281 6.07469 9.88281C4.65965 9.88281 3.33304 10.495 2.44864 11.457C0.502952 13.4685 0.502952 16.6168 2.53708 18.6283C3.42148 19.4154 4.30589 19.8527 5.36717 19.9401L7.4013 18.0161C7.04754 18.0161 6.60533 18.0161 6.25157 18.0161C5.10185 17.9287 4.39433 17.5789 3.95212 17.1416C2.71396 15.9172 2.71396 13.9932 3.86368 12.7688C4.48277 12.1566 5.19029 11.8943 6.07469 11.8943C6.60533 11.8943 7.4013 11.9817 8.19726 12.7688C8.55102 13.1186 9.52386 13.8183 9.87763 14.1681H9.96607L11.2927 12.8563V12.7688C10.6736 12.1566 9.70075 11.3695 9.1701 10.9323Z"}],["path",{"d":"M18.4564 8.74536C17.4836 6.12171 14.9188 4.28516 12.0003 4.28516C8.5511 4.28516 5.80945 6.82135 5.27881 9.96973C5.54413 9.96973 5.80945 9.88228 6.16321 9.88228C6.51697 9.88228 6.95917 9.96973 7.31294 9.96973C7.75514 7.78336 9.70082 6.20917 12.0003 6.20917C13.946 6.20917 15.6263 7.34608 16.4223 9.00773C16.4223 9.00773 16.5107 9.09518 16.5107 9.00773C17.1298 8.92027 17.8373 8.74536 18.4564 8.74536C18.4564 8.83282 18.4564 8.83282 18.4564 8.74536Z"}]]},
 'cloudflare':{"viewBox":"0 140.2 512 231.6","geometry":[["path",{"d":"M352.7 357.9c3.2-10.6 2.1-21.2-3.2-27.6s-12.7-10.6-22.3-11.7l-184.8-2.1c-1.1 0-2.1-1.1-3.2-1.1-1.1-1.1-1.1-2.1 0-3.2 1.1-2.1 2.1-3.2 4.2-3.2l185.9-2.1c22.3-1.1 45.7-19.1 54.2-40.4l10.6-27.6c0-1.1 1.1-2.1 0-3.2-11.7-54.2-60.5-94.5-117.9-94.5-53.1 0-98.8 34-114.7 81.8-10.6-7.4-23.4-11.7-38.2-10.6-25.5 2.1-45.7 23.4-48.9 48.9-1.1 6.4 0 12.7 1.1 19.1-41.5 1-75.5 35-75.5 77.5 0 4.2 0 7.4 1.1 11.7 0 2.1 2.1 3.2 3.2 3.2h341c2.1 0 4.3-1.1 4.3-3.2z","transform":"translate(0 -1)"}],["path",{"d":"M411.1 238.9h-5.3c-1.1 0-2.1 1.1-3.2 2.1l-7.4 25.5c-3.2 10.6-2.1 21.2 3.2 27.6s12.7 10.6 22.3 11.7L460 308c1.1 0 2.1 1.1 3.2 1.1 1.1 1.1 1.1 2.1 0 3.2-1.1 2.1-2.1 3.2-4.2 3.2l-40.4 2.1c-22.3 1.1-45.7 19.1-54.2 40.4l-2.1 9.6c-1.1 1.1 0 3.2 2.1 3.2h140.2c2.1 0 3.2-1.1 3.2-3.2 2.1-8.5 4.2-18.1 4.2-27.6 0-55.4-45.7-101.1-100.9-101.1","transform":"translate(0 -1)"}]]},
 '114':{"viewBox":"0 0 24 24","geometry":[["path",{"d":"M12.4 11.4C11.3 8.5 11.2 5.1 13.1 3.8C15 2.4 17.5 3.6 17.4 5.8C19.6 5.5 21.1 7.9 19.7 9.8C18.2 11.7 15 12 12.4 11.4Z"}],["path",{"d":"M12.4 11.4C11.3 8.5 11.2 5.1 13.1 3.8C15 2.4 17.5 3.6 17.4 5.8C19.6 5.5 21.1 7.9 19.7 9.8C18.2 11.7 15 12 12.4 11.4Z","transform":"rotate(90 12 12)"}],["path",{"d":"M12.4 11.4C11.3 8.5 11.2 5.1 13.1 3.8C15 2.4 17.5 3.6 17.4 5.8C19.6 5.5 21.1 7.9 19.7 9.8C18.2 11.7 15 12 12.4 11.4Z","transform":"rotate(180 12 12)"}],["path",{"d":"M12.4 11.4C11.3 8.5 11.2 5.1 13.1 3.8C15 2.4 17.5 3.6 17.4 5.8C19.6 5.5 21.1 7.9 19.7 9.8C18.2 11.7 15 12 12.4 11.4Z","transform":"rotate(270 12 12)"}],["path",{"d":"M12.3 13C13 17.2 15.3 20.4 18 21.5L17.3 22.5C14.1 21 11.9 18.2 11 14Z"}]]}
};
function presetIcon(key){
 const icon=presetIcons[key],ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
 svg.setAttribute('class','dns-preset-mark');svg.setAttribute('viewBox',icon.viewBox);svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');svg.setAttribute('fill','currentColor');
 for(const [tag,attrs] of icon.geometry){const node=document.createElementNS(ns,tag);for(const [attr,value] of Object.entries(attrs))node.setAttribute(attr,value);svg.append(node);}
 return svg;
}
// Interpret native WAN UCI exactly as Basic broadband: an enabled explicit
// DHCPv6 child, or unambiguous PPP auto IPv6. Custom/conflicting state is
// preserved and uses only IPv4 quick-add, while manual IPv6 remains available.
function wanIPv6(interfaces){
 const w=interfaces.find(v=>v['.name']==='wan'),v6=interfaces.find(v=>v['.name']==='wan6');
 if(!w||w.disabled==='1'||w.auto==='0'||!['pppoe','dhcp'].includes(w.proto))return false;
 if(v6)return v6.proto==='dhcpv6'&&['@wan',w.device].includes(v6.device)&&!v6.ifname&&v6.disabled!=='1'&&v6.auto!=='0'&&!(w.proto==='pppoe'&&w.ipv6==='0');
 return w.proto==='pppoe'&&w.ipv6==='auto';
}
function running(x,n){return x==null?null:Object.values(x[n]?.instances||{}).some(y=>y.running===true);}
async function extra(){const [s,d,dev,state,clean,dump]=await Promise.all([svc('smartdns').catch(()=>null),svc('dae').catch(()=>null),devices().catch(()=>null),status().catch(()=>({})),Promise.all(['/etc/smartdns/custom.conf','/etc/smartdns/address.conf','/etc/smartdns/blacklist-ip.conf','/etc/smartdns/domain-forwarding.list','/etc/smartdns/domain-block.list'].map(p=>fs.read(p))).then(a=>a.every(s=>typeof s==='string'&&model.lines(s).every(x=>x.startsWith('#')))).catch(()=>false),inventory().catch(()=>null)]);return {smart:running(s,'smartdns'),dae:running(d,'dae'),dev,state,clean,dump};}
function notify(s){ui.addNotification(null,E('p',{},s));}
const btn=(s,f,o={})=>controls.button(s,{kind:o.kind||'secondary',onClick:f,disabled:o.disabled,icon:o.icon});
function rows(data,c,t){return cfg.sections(data,c,t);}
return view.extend({handleSave:null,handleSaveApply:null,handleReset:null,
 load(){return Promise.all([cfg.load([...configs,'dae']),extra()]);},
 render([data,x]){
 const d=cfg.unique(rows(data,'dhcp','dnsmasq')),r=data.state.smartdns||[],sm=model.smartRows(r),s=sm?.main||cfg.unique(rows(data,'smartdns','smartdns')),p=cfg.unique(rows(data,'smartdns','ponwrt-policy'));
 const local=model.blockedKeys(x.dev,rows(data,'network','interface').find(i=>i['.name']==='lan'),x.dump);
 const managed=!!sm&&model.managed(s,d,r)&&sm.servers.length===0;
 const daeActive=x.dae!==false||data.state.dae===null||rows(data,'dae','dae').some(v=>v.enabled==='1');
 const legacy=!managed&&sm&&model.legacy(d,sm,local),w=cfg.allowed(data,configs)&&x.clean&&x.dev!=null&&x.dump!=null&&(managed||!!legacy&&!daeActive);
 const simpleNative=rows(data,'smartdns','server').filter(v=>model.address(v.ip)&&['udp','tcp'].includes(v.type||'udp')&&(!v.port||(/^\d+$/.test(v.port)&&+v.port>0&&+v.port<=65535)));
 const nativeAdvanced=rows(data,'smartdns','server').length-simpleNative.length;
 const nativeUpstreams=managed?rows(data,'smartdns','ponwrt-upstream').length:rows(data,'smartdns','server').filter(v=>v.enabled!=='0').length;
 const haveStatus=managed&&Array.isArray(x.state.servers);
 const hostWrite=!!d&&cfg.allowed(data,['dhcp']),dualWrite=!!sm&&x.clean&&cfg.allowed(data,['smartdns']);
 const root=E('div',{class:'pg-basic-network pg-dns-page'},[net.styles(),E('style',{},`
.pg-dns-page .dns-pills{display:flex;flex-wrap:wrap;gap:8px;padding-top:4px;margin-bottom:16px}
.pg-dns-page .dns-pill{display:inline-flex;align-items:center;gap:7px;min-height:34px;max-width:100%;background:var(--pg-surface2);border:1px solid var(--pg-stroke);border-radius:999px;padding:4px 7px 4px 12px;overflow-wrap:anywhere}
.pg-dns-page .dns-pill strong{display:inline;color:var(--pg-fg);font-family:var(--pg-mono,monospace);font-size:13px;font-weight:600}
.pg-dns-page .dns-pill small{display:inline;color:var(--pg-dim);font-size:11px;line-height:1.3}
.pg-dns-page .dns-pill .dns-x{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;min-width:24px;border:0;border-radius:50%;background:var(--pg-stroke);color:var(--pg-muted);cursor:pointer;font-size:16px;line-height:1;padding:0}
.pg-dns-page .dns-pill .dns-x:hover,.pg-dns-page .dns-pill .dns-x:focus-visible{background:var(--pg-accent);color:var(--on-primary-color)}
.pg-dns-page .dns-presets,.pg-dns-page .dns-inputline{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0}
.pg-dns-page .dns-preset-mark{width:22px;height:17px;color:var(--pg-muted);display:block;flex:none}
.pg-dns-page .dns-preset-button{gap:8px;min-height:36px;max-width:100%}.pg-dns-page .dns-preset-button:hover:not(:disabled) .dns-preset-mark,.pg-dns-page .dns-preset-button:focus-visible .dns-preset-mark{color:inherit}
.pg-dns-page .dns-inputline{max-width:680px}.pg-dns-page .dns-inputline input{min-width:100px;max-width:100%;flex:1}
.pg-dns-page .dns-rule{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;align-items:center;gap:12px;padding:14px 0;border-bottom:1px solid var(--pg-stroke)}
.pg-dns-page .dns-rule strong,.pg-dns-page .dns-rule small{display:block;overflow-wrap:anywhere}
.pg-dns-page .dns-actions{display:flex;align-items:center;justify-content:flex-end;gap:10px}
@media(max-width:620px){.pg-dns-page .dns-rule{grid-template-columns:1fr auto}.pg-dns-page .dns-target{grid-column:1;grid-row:2}.pg-dns-page .dns-actions{grid-column:2;grid-row:1 / span 2}.pg-dns-page .dns-inputline{flex-wrap:nowrap}}
`),page.header(tr('DNS 设置','DNS settings'),tr('SmartDNS 负责公网域名解析；dnsmasq 保留 DHCP、本地名称与安全保护。','SmartDNS resolves public names; dnsmasq retains DHCP, local names and safeguards.'))]);
 const state=x.smart===true?tr('运行中','Running'):tr('未运行或未知','Stopped or unknown');
 root.append(net.summary([['shield','SmartDNS',state,tr('解析后端','Resolver backend'),x.smart?'ok':'warn'],['route',tr('本机转发','Local forwarding'),managed?'127.0.0.1:6053':legacy?tr('待接管','Ready to migrate'):tr('原生配置','Native configuration'),tr('dnsmasq 上游','dnsmasq upstream')],['network',haveStatus?tr('有效上游','Active resolvers'):tr('配置上游','Configured resolvers'),haveStatus?x.state.servers.length:nativeUpstreams,haveStatus?tr('实时配置','Actual configuration'):tr('当前原生配置','Current native configuration')]]));
 if(!w){
  const reasons=[];
  if(!sm)reasons.push(tr('SmartDNS 含专业选项或多个实例','SmartDNS has advanced options or multiple instances'));
  if(!managed&&!legacy)reasons.push(tr('dnsmasq 具有无法安全迁移的高级规则','dnsmasq has rules that cannot safely be migrated'));
  if(!x.clean)reasons.push(tr('SmartDNS 自定义文件存在内容或无法读取','SmartDNS custom files contain content or cannot be read'));
  if(!managed&&daeActive)reasons.push(tr('DAE 正在运行或状态未知','DAE is running or its state is unknown'));
  if(x.dev==null||x.dump==null)reasons.push(tr('运行时网络信息暂不可用','Live interface information is unavailable'));
  if(!cfg.allowed(data,configs))reasons.push(tr('当前会话缺少完整写权限','This session lacks complete write permissions'));
  root.append(net.section('info',tr('保留现有配置','Existing configuration preserved'),tr('仅限制可能覆盖专业配置的操作；仍可查看现有设置，也可独立修改安全字段。','Only operations that could overwrite professional configuration are restricted; existing settings remain visible and safe fields can be edited separately.'),[E('ul',{class:'pg-muted'},reasons.map(v=>E('li',{},v)))]));
 }else if(!managed)root.append(net.section('info',tr('现有配置可安全迁移','Existing configuration can be migrated safely'),tr('先核对现有上游与域名规则；应用后 dnsmasq 只将公网查询交给 SmartDNS，本地固定解析、不转发域名仍由 dnsmasq 处理；兼容条件转发迁入 SmartDNS。不会自动恢复出厂预设覆盖你的配置。','Review the existing resolvers and domain rules. On Apply, dnsmasq sends public queries only to SmartDNS; local fixed answers and local-only domains remain in dnsmasq; compatible forwards move to SmartDNS. Factory presets do not overwrite your settings.'),[]));
 if(managed&&x.state.no_upstream===true)root.append(net.section('info',tr('DNS 上游暂不可用','DNS upstreams unavailable'),tr('当前没有可用的通用 DNS。SmartDNS 不会向系统默认 DNS、专用域名服务器或其他公共地址回退；添加通用服务器或等待 WAN 恢复。','No general DNS is available. SmartDNS does not fall back to system DNS, dedicated groups or other public addresses. Add a general resolver or wait for WAN recovery.'),[]));
 if(managed&&daeActive)root.append(net.section('info',tr('DAE 正在运行或状态未知','DAE running or unknown'),tr('请在专业模式确认 SmartDNS 上游查询绕开 DAE DNS 劫持，不要形成循环。当前配置不被自动改写。','Confirm in Professional mode that upstream requests bypass DAE DNS interception to avoid a loop. Existing policy is not automatically rewritten.'),[]));
 const manual=managed?rows(data,'smartdns','ponwrt-upstream').map(v=>({ip:v.ip,proto:v.proto||'udp',port:v.port||'53',...(v.name?{name:v.name}:{})})):legacy?legacy.servers.map(v=>({...v})):simpleNative.filter(v=>v.enabled!=='0').map(v=>({ip:v.ip,proto:v.type||'udp',port:v.port||'53'}));
 const nativeInv=model.addressInventory(d);
 const rules=managed?rows(data,'smartdns','ponwrt-rule').map(v=>({kind:v.kind,domain:v.domain,target:v.target,enabled:v.enabled==='1',scope:v.local_scope||null})):legacy?legacy.rules.map(v=>({...v})):nativeInv.rules.map(v=>({...v}));
 const importedAddresses=[],importedScopes=[],importedForwards=[];
 if(managed){
  for(const v of nativeInv.rules)if(!rules.some(r=>model.domainsOverlap(r.domain,v.domain))){rules.push(v);if(v.kind==='address')importedAddresses.push(model.addressText(v));if(model.rawScope(v))importedScopes.push(model.rawScope(v));}
  for(const raw of cfg.list(d.server)){const v=model.scopedForward(raw,local);if(v&&!rules.some(r=>model.domainsOverlap(r.domain,v.domain))&&!cfg.list(d.address).some(a=>model.domainsOverlap(a.split('/')[1],v.domain))&&!cfg.list(d.server).some(a=>model.domainsOverlap(model.localScope(a),v.domain))){rules.push(v);importedForwards.push(raw);}}
 }
 const ownedAddresses=managed?rules.filter(v=>v.kind==='address'&&v.enabled).map(model.addressText):legacy?.ownedAddresses||[];
 const ownedScopes=managed?rules.filter(v=>v.enabled).map(model.rawScope).filter(Boolean):legacy?.ownedScopes||[];
 const retainedAddresses=cfg.list(d?.address).filter(v=>!ownedAddresses.includes(v)&&!(legacy==null&&!managed&&nativeInv.owned.includes(v)));
 const ownedForwards=managed?rules.filter(v=>v.kind==='forward'&&v.enabled).map(model.forwardText).filter(v=>cfg.list(d?.server).includes(v)):[];
 const retainedForwards=cfg.list(d?.server).filter(v=>model.scopedForward(v)&&!ownedForwards.includes(v));
 const retainedScopes=cfg.list(d?.server).filter(v=>model.localScope(v)&&!ownedScopes.includes(v)&&!(legacy==null&&!managed&&nativeInv.ownedScopes.includes(v)));
 let excluded=cfg.list(p?.exclude).slice();
 const learned=controls.toggle(managed?p.learned!=='0':legacy?legacy.learned:d?.noresolv!=='1',{label:tr('自动使用运营商 DNS','Automatically use ISP DNS'),disabled:!w,onChange:renderPills});
 const dual=controls.toggle(s?.dualstack_ip_selection!=='0',{label:tr('IPv4 / IPv6 双栈择优','Dual-stack selection'),disabled:!(w||dualWrite)});
 const hosts=controls.toggle(d?.nohosts==='1',{label:tr('忽略 /etc/hosts','Ignore /etc/hosts'),disabled:!(w||hostWrite)});
 const pills=E('div',{class:'dns-pills'}),clear=btn(tr('清除运营商排除列表','Reset ISP exclusions'),()=>{excluded=[];renderPills();},{disabled:!w}),input=E('input',{type:'text',placeholder:tr('IP、tcp://IP、tls://主机或 https://…','IP, tcp://IP, tls://host, https://…'),spellcheck:'false',disabled:!w||null});
 function key(v){return model.address(v)?.key;}
 function eligibleLearned(dump,loc){return model.learned(dump,loc).filter(a=>!excluded.some(v=>key(v)===key(a))&&!rules.some(v=>v.enabled&&v.kind==='forward'&&key(v.target)===key(a)));}
 function renderPills(){const visible=[];const present=new Set();
  const item=(a,label,remove,identity=a)=>{if(!a||present.has(identity))return;present.add(identity);visible.push(E('div',{class:'dns-pill'},[E('strong',{},a),E('small',{},label),remove&&w?E('button',{class:'dns-x',type:'button','aria-label':tr('移除 ','Remove ')+a,click:remove},'×'):null]));};
  for(const a of manual)item(model.resolverText(a),tr('手动 · ','Manual · ')+a.proto.toUpperCase(),()=>{manual.splice(manual.indexOf(a),1);if(a.proto==='udp'&&(a.port||'53')==='53'&&!excluded.some(v=>key(v)===key(a.ip)))excluded.push(a.ip);renderPills();},model.resolverKey(a));
  if(learned.checked&&(managed||legacy))for(const a of(eligibleLearned(x.dump,local)))if(!manual.some(v=>v.proto==='udp'&&(v.port||'53')==='53'&&key(v.ip)===key(a)))item(a,tr('运营商 · 自动','ISP · Automatic'),()=>{excluded.push(a);renderPills();});
  if(!visible.length)visible.push(E('p',{class:'pg-muted','role':'status'},tr('没有可用的通用上游。请添加至少一个可用 DNS，已删除的预设不会自动恢复。','No usable general upstream. Add at least one usable DNS; deleted presets are not restored.')));
  dom.content(pills,visible);clear.hidden=!excluded.length;
 }
 function addMany(addrs){const next=[];const seen=new Set(manual.map(model.resolverKey));for(const addr of addrs){const parsed=model.resolver(addr,local);if(!parsed)return notify(tr('请输入有效的 IPv4/IPv6、tcp://、tls:// 或 https:// 地址。加密域名需要普通数字 IP 上游引导。','Enter a valid IPv4/IPv6, tcp://, tls:// or https:// resolver. Encrypted hostnames need a numeric bootstrap upstream.'));const k=model.resolverKey(parsed);if(!seen.has(k)){next.push(parsed);seen.add(k);}}
  if(manual.length+next.length>16)return notify(tr('最多 16 个手动服务器，请先移除不需要的地址。','At most 16 manual servers; remove unused addresses first.'));
  for(const {ip,proto,port} of next){manual.push({ip,proto,port});if(model.address(ip))excluded=excluded.filter(v=>key(v)!==key(ip));}if(next.length)renderPills();
 }
 const add=addr=>addMany([addr]);
 const useV6=wanIPv6(rows(data,'network','interface'));
 const preset=E('div',{class:'dns-presets'},providers.map(({name,brand,v4,v6})=>{const ips=useV6?[...v4,...v6]:v4;const b=controls.button(name,{onClick:()=>addMany(ips),disabled:!w,ariaLabel:name,title:ips.join(' · ')});b.classList.add('dns-preset-button');b.prepend(presetIcon(brand));return b;}));
 const presetHint=E('p',{class:'pg-muted'},useV6?tr('WAN 已启用 IPv6，快捷添加同时选择服务商的 IPv4 与 IPv6 地址；114 DNS 仅提供已核实的 IPv4。','WAN IPv6 is enabled. Presets include the provider’s IPv4 and IPv6 addresses; 114 DNS only has verified IPv4.'):tr('WAN IPv6 未开启或为高级配置，快捷添加仅选择 IPv4；仍可手动添加 IPv6 地址。','WAN IPv6 is off or custom. Presets add IPv4 only; manual IPv6 remains available.'));
 function addInput(){const v=input.value.trim();if(v){add(v);if(model.resolver(v,local))input.value='';}}
 input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();addInput();}});
 renderPills();
 root.append(net.section('route',tr('上游 DNS','Upstream DNS'),tr('自动加入 WAN 下发的 DNS，手动地址也由 SmartDNS 统一使用。删除自动地址会记住排除项。','SmartDNS combines WAN-provided and manual resolvers. Removing an automatic resolver remembers the exclusion.'),[pills,nativeAdvanced?E('p',{class:'pg-muted'},tr('另有 ','Additional ')+nativeAdvanced+tr(' 条高级原生上游，保留原样。',' advanced native upstreams preserved.')):null,preset,presetHint,E('div',{class:'dns-inputline'},[input,btn(tr('添加地址','Add address'),addInput,{kind:'add',disabled:!w})]),controls.row(tr('自动使用运营商 DNS','Use ISP DNS automatically'),learned),clear,controls.row(tr('IPv4 / IPv6 双栈择优','Dual-stack selection'),dual,{hint:tr('同时解析 IPv4 与 IPv6，优先选择更快的地址。','Prefer the faster address family.')})]));
 const ruleBox=E('div',{});
 function renderRules(){dom.content(ruleBox,rules.length?rules.map(v=>E('div',{class:'dns-rule'},[E('div',{},[E('strong',{},v.domain),E('small',{class:'pg-muted'},v.kind==='local'?tr('仅本地域名 · 不转发','Local-only domain · no forwarding'):v.kind==='address'?(model.rawScope(v)?tr('固定解析 · 仅本地域名','Fixed address · local only'):tr('固定解析','Fixed address')):tr('指定上游 · 含子域名','Dedicated upstream · includes subdomains'))]),E('div',{class:'dns-target'},v.kind==='local'?[E('small',{class:'pg-muted'},tr('保留本地回答','Retain local replies')),E('strong',{},tr('不转发至公网','Do not forward externally'))]:[E('small',{class:'pg-muted'},v.kind==='address'?tr('解析为','Resolve to'):tr('转发到','Forward to')),E('strong',{},v.target)]),E('div',{class:'dns-actions'},[controls.toggle(v.enabled,{label:tr('启用规则 ','Enable rule ')+v.domain,disabled:!w,onChange:n=>{v.enabled=n;renderPills();}}),btn(tr('删除','Delete'),()=>{rules.splice(rules.indexOf(v),1);renderRules();renderPills();},{kind:'danger',disabled:!w})])])):[E('p',{class:'pg-muted'},tr('还没有自定义规则。','No custom rules yet.'))]);}
 function addRule(){const dInput=E('input',{type:'text',placeholder:'example.com'}),tInput=E('input',{type:'text',placeholder:'192.168.1.10 / 2001:db8::1'}),kind=cfg.select([['address',tr('解析为指定地址','Resolve to address')],['forward',tr('转发到指定上游','Forward to upstream')],['local',tr('仅本地域名 · 不转发','Local-only domain')]],'address'),msg=E('p',{'aria-live':'polite'});
  ui.showModal(tr('添加域名规则','Add domain rule'),[controls.field(tr('规则类型','Type'),kind),controls.field(tr('域名（含子域名）','Domain (including subdomains)'),dInput),controls.field(tr('固定 IP 或 DNS 地址/DoT/DoH URI','Fixed IP or DNS/DoT/DoH URI'),tInput),msg,E('div',{class:'pg-toolbar-row'},[btn(tr('取消','Cancel'),()=>ui.hideModal()),btn(tr('添加规则','Add rule'),()=>{const n=model.domain(dInput.value.trim()),v=tInput.value.trim(),t=kind.value==='local'?'':kind.value==='address'?(model.address(v)?v:null):(model.resolver(v,local)?model.resolverText(model.resolver(v,local)):null);if(!n||(kind.value!=='local'&&!t)||(kind.value==='forward'&&model.resolver(t,local)?.hostname&&model.domainsOverlap(n,model.resolver(t,local).host))||rules.some(r=>model.domainsOverlap(r.domain,n))||(retainedAddresses.some(a=>a.startsWith('/')&&model.domainsOverlap(a.split('/')[1],n))||retainedScopes.some(a=>model.domainsOverlap(model.localScope(a),n))||retainedForwards.some(a=>model.domainsOverlap(model.scopedForward(a)?.domain,n)))){msg.textContent=tr('域名或地址无效，或域名规则已经存在。','Invalid domain/address or duplicate rule.');return;}if(rules.length>=64){msg.textContent=tr('最多 64 条规则。','At most 64 rules.');return;}rules.push({domain:n,target:t,kind:kind.value,enabled:true,...(kind.value==='local'?{scope:'/'+n+'/'}:{})});ui.hideModal();renderRules();renderPills();},{kind:'add'})])]);
 }
 renderRules();root.append(net.section('network',tr('自定义域名解析','Custom domain resolution'),tr('条件 DNS 转发由 SmartDNS 处理；本地固定解析和不转发域名仍由 dnsmasq 提供，保留原有本地语义。','Conditional forwarding is handled by SmartDNS; dnsmasq preserves fixed local answers and local-only semantics.'),[ruleBox,retainedScopes.length?E('div',{class:'pg-muted'},[E('strong',{},tr('仅本地域名（保留）','Local-only domains (preserved)')),E('ul',{},retainedScopes.map(v=>E('li',{},v)))]):null,retainedForwards.length?E('div',{class:'pg-muted'},[E('strong',{},tr('专业条件转发（保留）','Native conditional forwards (preserved)')),E('ul',{},retainedForwards.map(v=>E('li',{},v)))]):null,retainedAddresses.length?E('div',{class:'pg-muted'},[E('strong',{},tr('高级地址规则（保留）','Advanced address rules (preserved)')),E('ul',{},retainedAddresses.map(v=>E('li',{},v)))]):null,!w&&!managed&&cfg.list(d?.server).filter(v=>v!==model.endpoint&&!model.localScope(v)).length?E('p',{class:'pg-muted'},tr('其他专业转发规则保留原样，需在专业模式检查。','Other advanced forwarding rules are preserved; review them in Professional mode.')):null,controls.row(tr('忽略 /etc/hosts','Ignore /etc/hosts'),hosts)],btn(tr('添加规则','Add rule'),addRule,{kind:'add',disabled:!w})));
 function save(){const ops=[],addOp=(type,values,name)=>ops.push(cfg.addOp('smartdns',type,values,name));const put=(c,sec,values)=>{const op=cfg.setOp(c,sec['.name'],sec,values);if(op)ops.push(op);};
  if(!w)return;
  if(!manual.length&&(!learned.checked||!eligibleLearned(x.dump,local).length))return notify(tr('请保留至少一个可用的通用 DNS 上游。','Keep at least one available general DNS upstream.'));
  const bootstrap=manual.some(v=>['udp','tcp'].includes(v.proto))||(learned.checked&&eligibleLearned(x.dump,local).length>0);
  if(!bootstrap&&(manual.some(v=>model.resolver(v.ip,local,v.proto,v.port)?.hostname)||rules.some(v=>v.enabled&&v.kind==='forward'&&model.resolver(v.target,local)?.hostname)))return notify(tr('DoT/DoH 域名需要至少一个通用数字 IP DNS 作为引导。','DoT/DoH hostnames need at least one numeric general DNS for bootstrap.'));
  const localAddressRules=model.mergeOwned(d.address,ownedAddresses,rules.filter(v=>v.enabled&&v.kind==='address').map(model.addressText));
  const serverOwned=managed?[model.endpoint,...ownedScopes,...ownedForwards]:[...cfg.list(d.server).filter(v=>!model.localScope(v)),...ownedScopes];
  const serverRules=model.mergeOwned(d.server,serverOwned,[model.endpoint,...rules.filter(v=>v.enabled).map(model.rawScope).filter(Boolean)]);
  if(!model.managedServerList(serverRules))return notify(tr('存在不兼容的原生上游，请前往专业模式核对。','An incompatible native upstream remains; review it in Professional mode.'));
  put('smartdns',s,{enabled:'1',dualstack_ip_selection:dual.checked?'1':'0',conf_files:['/etc/ponwrt-smartdns-failclosed.conf','/tmp/ponwrt-dns/managed.conf']});
  put('dhcp',d,{server:serverRules,noresolv:'1',resolvfile:'/etc/ponwrt-smartdns-empty.resolv',nohosts:hosts.checked?'1':'0',address:localAddressRules.length?localAddressRules:null});
  const policy={enabled:'1',learned:learned.checked?'1':'0',presets_initialized:'1'},ex=excluded.slice(0,64);if(ex.length)policy.exclude=ex;else if(p)policy.exclude=null;
  if(p)put('smartdns',p,policy);else addOp('ponwrt-policy',policy,'ponwrt_policy');
  for(const a of [...sm.servers,...rows(data,'smartdns','ponwrt-upstream'),...rows(data,'smartdns','ponwrt-rule')])ops.push(cfg.removeOp('smartdns',a['.name']));
  manual.forEach(v=>addOp('ponwrt-upstream',v));rules.forEach(v=>addOp('ponwrt-rule',{domain:v.domain,target:v.target,kind:v.kind,enabled:v.enabled?'1':'0',...(model.rawScope(v)?{local_scope:model.rawScope(v)}:{})}));
  cfg.stage(data,configs,ops,[tr('SmartDNS 启用；dnsmasq 固定转发到 127.0.0.1:6053。','Enable SmartDNS; dnsmasq forwards public queries only to 127.0.0.1:6053.'),tr('手动上游：','Manual upstreams: ')+manual.map(model.resolverText).join(', '),tr('域名规则：','Domain rules: ')+rules.map(v=>v.domain+' → '+v.target+(v.enabled?'':' (off)')).join('; '),tr('保持 DHCP、重绑定保护、DAE 配置及未被修改的本地地址/域名规则。','Retain DHCP, rebind protection, DAE configuration and other local address rules.')],{warning:tr('应用将短暂重新启动 DNS。DAE 必须绕开 SmartDNS 本机出站 DNS 流量；保留的原生专业条件转发需单独确认绕行。已删除的预设不会自动恢复；若没有可用通用 DNS，解析将不可用。','Applying briefly reloads DNS. DAE must exempt SmartDNS egress; any retained native conditional forward requires its own bypass review. Deleted presets are not restored. Resolution will be unavailable if there is no usable general DNS.'),preflight:async()=>{const y=await extra();if(!y.clean||!y.dev||!y.dump||!managed&&y.dae!==false)return false;const lk=model.blockedKeys(y.dev,null,y.dump);return (manual.length||learned.checked&&eligibleLearned(y.dump,lk).length)&&manual.every(v=>!!model.resolver(v.ip,lk,v.proto,v.port))&&rules.every(v=>v.kind==='address'||v.kind==='local'||!!model.resolver(v.target,lk));}});
 }
 function saveIndependent(){
  const ops=[],names=[];
  if(hostWrite&&hosts.checked!==(d.nohosts==='1')){const op=cfg.setOp('dhcp',d['.name'],d,{nohosts:hosts.checked?'1':'0'});if(op){ops.push(op);names.push('dhcp');}}
  if(dualWrite&&dual.checked!==(s.dualstack_ip_selection!=='0')){const op=cfg.setOp('smartdns',s['.name'],s,{dualstack_ip_selection:dual.checked?'1':'0'});if(op){ops.push(op);names.push('smartdns');}}
  if(!ops.length)return notify(tr('没有可独立应用的更改。','No independently writable changes.'));
  return cfg.stage(data,names,ops,[tr('仅修改所选安全开关，不接管 DNS 或重写其他配置。','Only the selected safe switches change; do not adopt DNS or rewrite other settings.')],{preflight:async()=>!names.includes('smartdns')||(await extra()).clean});
 }
 const result=E('span',{class:'pg-muted','aria-live':'polite'});root.append(E('div',{class:'pg-toolbar-row'},[btn(tr('验证本地解析','Test local resolver'),async()=>{const r=await probe().catch(()=>({}));result.textContent=r.ok?tr('查询成功','Query succeeded'):tr('查询未成功','Query failed');},{disabled:(!managed&&!legacy)||!x.smart}),result,w?btn(managed?tr('预览并应用','Review & apply'):tr('预览迁移至 SmartDNS','Review SmartDNS migration'),save,{kind:'primary'}):btn(tr('仅应用安全设置','Apply safe settings only'),saveIndependent,{kind:'primary',disabled:!(hostWrite||dualWrite)})]));
 return root;
 }
});
