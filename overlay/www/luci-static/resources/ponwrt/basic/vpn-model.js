// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require ponwrt.basic.config as cfg';
const IF='pw_vpn',MODE='ponwrt_vpn',PEER='wireguard_'+IF;
const F={zone:'pw_vpn_zone',input:'pw_vpn_input',lan:'pw_vpn_lan',out:'pw_vpn_out'};
const clean=s=>Object.fromEntries(Object.entries(s||{}).filter(([k])=>!k.startsWith('.')));
const sid=s=>s?.['.name'];
const list=cfg.list,enabled=s=>s?.disabled!=='1';
const fail=message=>{throw new Error(message);};
const equal=(a,b)=>cfg.canonical(a)===cfg.canonical(b);
function key(s){return typeof s==='string'&&/^[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=$/.test(s)&&s!=='AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=';}
function name(s){return typeof s==='string'&&s.trim()===s&&s.length>=1&&s.length<=48&&!/[\x00-\x1f\x7f\[\]#]/.test(s);}
function port(v){return typeof v==='string'&&/^\d{1,5}$/.test(v)&&+v>=1&&+v<=65535?String(+v):null;}
function ipv6(s){
 if(typeof s!=='string'||!/^[a-f0-9:]+$/i.test(s)||s.length>39)return null;
 const p=s.split('::');if(p.length>2)return null;
 let a=p[0]?p[0].split(':'):[],b=p.length===2&&p[1]?p[1].split(':'):[];
 if([...a,...b].some(x=>!/^([a-f0-9]{1,4})$/i.test(x))||p.length===1&&a.length!==8||p.length===2&&a.length+b.length>=8)return null;
 a=[...a,...Array(8-a.length-b.length).fill('0'),...b];return a.reduce((n,x)=>(n<<16n)+BigInt(parseInt(x,16)),0n);
}
function host(s){
 if(typeof s!=='string'||s.length<1||s.length>253||s.trim()!==s)return false;
 if(cfg.ip4(s)!==null)return s!=='0.0.0.0'&&s!=='255.255.255.255';
 const v=ipv6(s);if(v!==null)return v!==0n&&v!==1n&&(v>>120n)!==255n;
 return s.includes('.')&&!/^[0-9.]+$/.test(s)&&s.split('.').every(x=>/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(x));
}
function endpoint(s){
 if(typeof s!=='string')return null;
 let m=/^\[([^\]]+)\]:(\d+)$/.exec(s);if(m&&ipv6(m[1])===null)return null;
 if(!m)m=/^([^:]+):(\d+)$/.exec(s);
 return m&&host(m[1])&&port(m[2])?{host:m[1],port:port(m[2])}:null;
}
function endText(h,p){return (ipv6(h)!==null?'['+h+']':h)+':'+p;}
function cidr(s,mask){
 if(typeof s!=='string')return null;
 const p=s.split('/');if(p.length>2||p.length===2&&!/^\d{1,2}$/.test(p[1]))return null;
 const a=cfg.ip4(p[0]);let bits=p.length===2?+p[1]:cfg.prefix(mask);if(a===null||bits===null||bits<0||bits>32)return null;
 const size=2**(32-bits),base=Math.floor(a/size)*size;
 return {a,bits,base,last:base+size-1,size,ip:cfg.format4(a),net:cfg.format4(base)+'/'+bits};
}
function overlap(a,b){return a.base<=b.last&&b.base<=a.last;}
function privateRange(n){return [[0x0a000000,0x0affffff],[0xac100000,0xac1fffff],[0xc0a80000,0xc0a8ffff]].some(([a,b])=>n.base>=a&&n.last<=b);}
function gateway(s){const n=cidr(s);return n&&n.bits>=16&&n.bits<=30&&privateRange(n)&&n.a>n.base&&n.a<n.last?n:null;}
function localRanges(state,live){
 const out=[];
 for(const x of state.network||[]){
  if(sid(x)===IF)continue;
  if(x['.type']==='interface')for(const v of list(x.ipaddr).concat(list(x.addresses))){const n=cidr(v,x.netmask);if(n)out.push(n);}
  if(x['.type']==='route'&&x.interface!==IF){const n=cidr(x.target,x.netmask);if(n&&n.bits>0)out.push(n);}
 }
 for(const x of live?.interface||[]){
  if(x.interface===IF||x.device===IF||x.l3_device===IF)continue;
  for(const a of x['ipv4-address']||[]){const n=cidr(a.address+'/'+a.mask);if(n)out.push(n);}
  for(const a of x.route||[]){if(+a.mask>0){const n=cidr(a.target+'/'+a.mask);if(n)out.push(n);}}
 }
 return out;
}
function runtimeKnown(live){return !!live&&Array.isArray(live.interface);}
function zone(state,n){const v=(state.firewall||[]).filter(x=>x['.type']==='zone'&&x.name===n);return v.length===1?v[0]:null;}
const subset=(o,ks)=>Object.keys(clean(o)).every(k=>ks.includes(k));
const ifkeys=['proto','private_key','listen_port','addresses','disabled',MODE,'ponwrt_name','ponwrt_endpoint','ponwrt_lan','ponwrt_full','ponwrt_public_key','mtu'];
const peerkeys=['description','public_key','private_key','preshared_key','allowed_ips','route_allowed_ips','persistent_keepalive','endpoint_host','endpoint_port','disabled'];
function fwDesired(mode,settings){
 const run=settings.enabled?'1':'0',lan=settings.lan?'1':'0',full=settings.full?'1':'0';
 const items={};
 items[F.zone]={type:'zone',values:{name:IF,network:[IF],input:'REJECT',output:'ACCEPT',forward:'REJECT',masq:mode==='client'?'1':'0'}};
 if(mode==='home'){
  items[F.input]={type:'rule',values:{name:'PonWrt WireGuard UDP',src:'wan',proto:'udp',dest_port:settings.port,target:'ACCEPT',enabled:run}};
  items[F.lan]={type:'forwarding',values:{src:IF,dest:'lan',enabled:settings.enabled&&lan==='1'?'1':'0'}};
  items[F.out]={type:'forwarding',values:{src:IF,dest:'wan',enabled:settings.enabled&&full==='1'?'1':'0'}};
 }else items[F.lan]={type:'forwarding',values:{src:'lan',dest:IF,enabled:settings.enabled&&lan==='1'?'1':'0'}};
 return items;
}
function settings(x){return {mode:x?.[MODE]||'home',name:x?.ponwrt_name||'家庭 VPN',address:list(x?.addresses)[0]||'10.66.66.1/24',endpoint:x?.ponwrt_endpoint||'',port:x?.listen_port||'51820',enabled:!!x&&enabled(x),lan:x?.ponwrt_lan==='1',full:x?.ponwrt_full==='1',publicKey:x?.ponwrt_public_key||''};}
function own(state){
 if(!Array.isArray(state.network)||!Array.isArray(state.firewall))return {safe:false,error:'无法读取网络或防火墙配置。',iface:null,peers:[],others:[]};
 const all=state.network,fw=state.firewall;
 const other=all.filter(x=>x['.type']==='interface'&&x.proto==='wireguard'&&sid(x)!==IF);
 const iface=all.find(x=>sid(x)===IF),peers=all.filter(x=>x['.type']===PEER);
 const reserved=fw.filter(x=>Object.values(F).includes(sid(x))||x.name===IF);
 const refs=fw.filter(x=>!Object.values(F).includes(sid(x))&&(list(x.network).includes(IF)||x.src===IF||x.dest===IF));
 const netrefs=all.filter(x=>x!==iface&&x['.type']!==PEER&&(x.device===IF||x.interface===IF||x.device==='@'+IF||list(x.ports).includes(IF)));
 const bad=msg=>({safe:false,error:msg,iface,peers,others:other});
 if(!iface){
  if(peers.length||reserved.length||refs.length||netrefs.length)return bad('预留接口或防火墙名称已被使用，请在专业模式管理。');
  return {safe:true,iface:null,peers:[],others:other};
 }
 if(iface['.type']!=='interface'||iface.proto!=='wireguard'||!['home','client'].includes(iface[MODE])||!subset(iface,ifkeys)||!key(iface.private_key)||list(iface.addresses).length!==1||!cidr(list(iface.addresses)[0]))return bad('此接口使用专业配置，请在专业模式继续管理。');
 const s=settings(iface);
 if(!name(s.name)||!key(s.publicKey)||!['0','1'].includes(iface.disabled)||!['0','1'].includes(iface.ponwrt_lan)||!['0','1'].includes(iface.ponwrt_full))return bad('此接口配置需在专业模式核对。');
 if(refs.length||netrefs.length)return bad('已有其他网络或防火墙引用此接口，请在专业模式管理。');
 const wanted=fwDesired(s.mode,s);
 for(const n of Object.values(F)){
  const x=fw.find(y=>sid(y)===n),v=wanted[n];
  if(!v){if(x)return bad('存在其他模式的防火墙规则，请在专业模式核对。');continue;}
  if(!x||x['.type']!==v.type||!equal(clean(x),v.values))return bad('VPN 防火墙已被专业设置修改，请在专业模式管理。');
 }
 if(peers.some(p=>!subset(p,peerkeys)||!key(p.public_key)||p.private_key&&!key(p.private_key)||p.preshared_key&&!key(p.preshared_key)||p.disabled&&!['0','1'].includes(p.disabled)))return bad('此接口含专业对端配置，请在专业模式管理。');
 if(s.mode==='home'){
  const g=gateway(s.address),seen=new Set(),keys=new Set();
  if(!g||!port(s.port)||!host(s.endpoint)&&s.enabled)return bad('家庭 VPN 地址或端口需在专业模式核对。');
  for(const p of peers){const a=list(p.allowed_ips),n=a.length===1?cidr(a[0]):null;
   if(!n||n.bits!==32||n.a<=g.base||n.a>=g.last||n.a===g.a||seen.has(n.a)||keys.has(p.public_key)||p.public_key===iface.ponwrt_public_key||p.endpoint_host||p.endpoint_port||p.route_allowed_ips!=='1'||!name(p.description||'设备')||!/^\d{1,5}$/.test(String(p.persistent_keepalive??'25'))||+(p.persistent_keepalive??25)>65535)return bad('对端包含自定义路由或地址冲突，请在专业模式管理。');
   seen.add(n.a);keys.add(p.public_key);
  }
 }else if(peers.length!==1||!clientPeerSafe(peers[0]))return bad('导入的连接已使用专业对端设置。');
 return {safe:true,iface,peers,others:other};
}
function clientPeerSafe(p){return !!p&&p.disabled!=='1'&&key(p.public_key)&&host(p.endpoint_host)&&!!port(p.endpoint_port)&&p.route_allowed_ips==='1'&&list(p.allowed_ips).length>0&&list(p.allowed_ips).every(v=>{const n=cidr(v);return !!n&&n.bits>=8&&privateRange(n);});}
function checkHost(state,live,s,existing){
 if(!name(s.name))fail('请输入有效的 VPN 名称（1–48 字）。');
 const g=gateway(s.address);if(!g)fail('请选择独立的私有 IPv4 网段，例如 10.66.66.1/24。');
 const pt=port(s.port);if(!pt)fail('UDP 监听端口须为 1–65535。');
 if(s.endpoint&&!host(s.endpoint)||s.enabled&&!host(s.endpoint))fail('请输入公网 IPv4、IPv6 地址或 DDNS 域名，不含端口。');
 if(!zone(state,'wan')||(s.lan&&!zone(state,'lan')))fail('未找到唯一的 LAN / WAN 防火墙区域，请先检查专业设置。');
 if(s.enabled&&s.full&&zone(state,'wan')?.masq!=='1')fail('家庭 IPv4 出口需要 WAN 区域启用源地址转换，请先核对专业防火墙设置。');
 const changing=!existing||s.address!==settings(existing).address||pt!==settings(existing).port||s.enabled;
 if(changing&&!runtimeKnown(live))fail('当前无法读取实际网络地址，请刷新后保存。');
 if(changing&&localRanges(state,live).some(n=>overlap(n,g)))fail('VPN 网段与现有接口或路由重叠，请更换。');
 if((state.network||[]).some(x=>x!==existing&&x.proto==='wireguard'&&port(x.listen_port)===pt))fail('该 UDP 端口已由其他 WireGuard 接口使用。');
 if((state.firewall||[]).some(x=>!Object.values(F).includes(sid(x))&&x['.type']==='redirect'&&x.enabled!=='0'&&x.src==='wan'&&list(x.proto).some(v=>v==='udp'||v==='tcpudp'||v==='all')&&String(x.src_dport||'').split(/\s+/).some(v=>{const k=v.split(/[:-]/);return k.length===1?+k[0]===+pt:+k[0]<=+pt&&+k[1]>=+pt;})))fail('该端口已用于 WAN 端口转发，请更换。');
 return g;
}
function nextPeer(inspection,address){const g=gateway(address);if(!g)return '';const used=new Set(inspection.peers.map(p=>cidr(list(p.allowed_ips)[0])?.a));for(let n=g.base+1;n<g.last&&n<g.base+65536;n++)if(n!==g.a&&!used.has(n))return cfg.format4(n);return '';}
function fwOps(state,want){
 const result=[];
 for(const n of Object.values(F)){const prior=state.firewall.find(x=>sid(x)===n),v=want[n];if(v)result.push(prior?cfg.setOp('firewall',n,prior,v.values):cfg.addOp('firewall',v.type,v.values,n));else if(prior)result.push(cfg.removeOp('firewall',n));}
 return result.filter(Boolean);
}
function planHome(data,live,s,pair){
 const state=data.state,o=own(state);if(!o.safe||o.iface&&settings(o.iface).mode!=='home')fail(o.error||'请先移除当前 VPN 配置。');
 const g=checkHost(state,live,s,o.iface);s={...s,port:port(s.port)};
 if(o.peers.some(p=>{const a=cidr(list(p.allowed_ips)[0]);return a.a<=g.base||a.a>=g.last||a.a===g.a;}))fail('现有设备地址不在新网段，请先移除或修改设备地址。');
 if(pair&&o.peers.length)fail('重新生成本机密钥将使现有设备失效，请先移除现有设备。');
 if((!o.iface||pair)&&(!key(pair?.priv)||!key(pair?.pub)))fail('未获得有效的 WireGuard 密钥。');
 const val={proto:'wireguard',addresses:[s.address],listen_port:port(s.port),disabled:s.enabled?'0':'1',[MODE]:'home',ponwrt_name:s.name,ponwrt_endpoint:s.endpoint||null,ponwrt_lan:s.lan?'1':'0',ponwrt_full:s.full?'1':'0'};
 if(pair){val.private_key=pair.priv;val.ponwrt_public_key=pair.pub;}
 if(!o.iface&&val.ponwrt_endpoint===null)delete val.ponwrt_endpoint;
 const n=o.iface?cfg.setOp('network',IF,o.iface,val):cfg.addOp('network','interface',val,IF);
 return {ops:[n,...fwOps(state,fwDesired('home',s))].filter(Boolean),enabled:s.enabled};
}
function planPeer(data,p,values){
 const o=own(data.state);if(!o.safe||!o.iface||settings(o.iface).mode!=='home')fail(o.error||'请先创建家庭 VPN。');
 const g=gateway(settings(o.iface).address),a=cfg.ip4(values.address);
 if(!name(values.name))fail('请输入有效的设备名称。');
 if(a===null||a<=g.base||a>=g.last||a===g.a)fail('设备 IPv4 地址须位于 VPN 网段，且不能使用网关地址。');
 if(!key(values.pub)||values.pub===o.iface.ponwrt_public_key||values.priv&&!key(values.priv)||values.psk&&!key(values.psk))fail('设备密钥无效。');
 if(o.peers.some(x=>sid(x)!==sid(p)&&(x.public_key===values.pub||cidr(list(x.allowed_ips)[0])?.a===a)))fail('此设备公钥或地址已经使用。');
 const val={description:values.name,public_key:values.pub,allowed_ips:[values.address+'/32'],route_allowed_ips:'1',persistent_keepalive:String(values.keep??25),disabled:values.enabled?'0':'1'};
 if(!/^\d+$/.test(val.persistent_keepalive)||+val.persistent_keepalive>65535)fail('保持连接间隔无效。');
 if(values.priv!==undefined)val.private_key=values.priv||null;
 if(values.psk!==undefined)val.preshared_key=values.psk||null;
 if(!p)for(const k of Object.keys(val))if(val[k]===null)delete val[k];
 return {ops:[p?cfg.setOp('network',sid(p),p,val):cfg.addOp('network',PEER,val)].filter(Boolean),enabled:settings(o.iface).enabled};
}
function deletePeer(data,p){
 const o=own(data.state);if(!o.safe||!o.peers.some(x=>sid(x)===sid(p))||settings(o.iface).mode!=='home')fail('设备记录已变化，请刷新。');
 return {ops:[cfg.removeOp('network',sid(p))],enabled:settings(o.iface).enabled};
}
function deleteVPN(data){
 const o=own(data.state);if(!o.safe||!o.iface)fail(o.error||'当前没有可移除的 VPN。');
 return {ops:[...o.peers.map(p=>cfg.removeOp('network',sid(p))),cfg.removeOp('network',IF),...fwOps(data.state,{})],enabled:false};
}
function parseImport(text){
 if(typeof text!=='string'||text.length<1||text.length>8192||/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(text))fail('配置文件无效或超过 8 KB。');
 const conf={interface:{},peer:{}};let section='',seen=new Set();
 for(let row of text.split(/\r?\n/)){
  row=row.trim();if(!row||row.startsWith('#')||row.startsWith(';'))continue;
  const h=/^\[(Interface|Peer)\]$/i.exec(row);
  if(h){section=h[1].toLowerCase();if(seen.has(section))fail('普通模式仅导入单对端配置。');seen.add(section);continue;}
  const p=/^([A-Za-z]+)\s*=\s*(.+)$/.exec(row);if(!p||!section)fail('配置格式有误。');
  const k=p[1].toLowerCase(),v=p[2].trim();
  if(!({interface:['privatekey','address','listenport','mtu','dns'],peer:['publickey','presharedkey','endpoint','allowedips','persistentkeepalive']}[section]).includes(k)||conf[section][k]!=null)fail('配置含重复或专业选项，请在专业模式导入。');
  conf[section][k]=v;
 }
 const i=conf.interface,p=conf.peer,e=endpoint(p.endpoint),a=cidr(i.address),routes=(p.allowedips||'').split(',').map(x=>x.trim());
 if(seen.size!==2||!key(i.privatekey)||!key(p.publickey)||p.presharedkey&&!key(p.presharedkey)||!e||!a||!privateRange(a)||a.bits<8||a.bits>32||routes.length>32||routes.some(v=>{const n=cidr(v);return !n||n.bits<8||!privateRange(n)||n.a!==n.base;}))fail('普通模式支持单对端私有 IPv4 分流配置；全局出口、IPv6 路由和其他高级选项可在专业模式设置。');
 const endpointIP=cfg.ip4(e.host);if(endpointIP!==null&&routes.some(v=>{const x=cidr(v);return endpointIP>=x.base&&endpointIP<=x.last;}))fail('远端连接地址位于 VPN 分流路由内，请核对连接地址。');
 if(i.listenport&&!port(i.listenport)||i.mtu&&(!/^\d+$/.test(i.mtu)||+i.mtu<576||+i.mtu>9000)||p.persistentkeepalive&&(!/^\d+$/.test(p.persistentkeepalive)||+p.persistentkeepalive>65535))fail('端口、MTU 或保持连接间隔无效。');
 if(i.dns&&i.dns.split(',').some(s=>cfg.ip4(s.trim())===null&&ipv6(s.trim())===null))fail('DNS 地址格式无效。');
 return {privateKey:i.privatekey,address:i.address,listenPort:i.listenport?port(i.listenport):null,mtu:i.mtu||null,dns:i.dns||null,publicKey:p.publickey,psk:p.presharedkey||null,endpoint:e.host,port:e.port,routes:[...new Set(routes)],keep:p.persistentkeepalive||'25'};
}
function importedValid(state,live,a,routes){
 if(!runtimeKnown(live))fail('当前无法核对实际网络地址，请刷新。');
 const local=localRanges(state,live);
 if([cidr(a),...routes.map(cidr)].some(n=>!n||local.some(x=>overlap(n,x))))fail('远端 VPN 地址或路由与本地网络重叠。');
}
function planImport(data,live,parsed,label,pub){
 const o=own(data.state);if(!o.safe||o.iface)fail(o.error||'已有 VPN，请先移除后再导入。');
 if(!name(label)||!key(pub)||pub===parsed.publicKey)fail('名称或密钥无效。');
 importedValid(data.state,live,parsed.address,parsed.routes);
 const p={proto:'wireguard',private_key:parsed.privateKey,addresses:[parsed.address],disabled:'1',[MODE]:'client',ponwrt_name:label,ponwrt_public_key:pub,ponwrt_lan:'0',ponwrt_full:'0'};
 if(parsed.listenPort)p.listen_port=parsed.listenPort;if(parsed.mtu)p.mtu=parsed.mtu;
 const peer={description:'远端 WireGuard',public_key:parsed.publicKey,allowed_ips:parsed.routes,route_allowed_ips:'1',endpoint_host:parsed.endpoint,endpoint_port:parsed.port,persistent_keepalive:parsed.keep,disabled:'0'};
 if(parsed.psk)peer.preshared_key=parsed.psk;
 return {ops:[cfg.addOp('network','interface',p,IF),cfg.addOp('network',PEER,peer),...fwOps(data.state,fwDesired('client',{enabled:false,lan:false}))],enabled:false};
}
function planClient(data,live,s){
 const o=own(data.state);if(!o.safe||!o.iface||settings(o.iface).mode!=='client')fail(o.error||'没有导入的 VPN。');
 if(!name(s.name))fail('请输入有效 VPN 名称。');
 if(s.enabled){if(s.lan&&!zone(data.state,'lan'))fail('未找到唯一的 LAN 防火墙区域。');importedValid(data.state,live,settings(o.iface).address,list(o.peers[0].allowed_ips));}
 return {ops:[cfg.setOp('network',IF,o.iface,{ponwrt_name:s.name,ponwrt_lan:s.lan?'1':'0',disabled:s.enabled?'0':'1'}),...fwOps(data.state,fwDesired('client',s))].filter(Boolean),enabled:s.enabled};
}
function exportClient(state,iface,p,serverPub,peerPub,dns=''){
 const s=settings(iface),g=gateway(s.address);
 if(s.mode!=='home'||!g||!host(s.endpoint)||!port(s.port)||!key(serverPub)||serverPub!==s.publicKey||!key(p.private_key)||!key(peerPub)||peerPub!==p.public_key)fail('此设备无可用的私钥或连接地址；请在设备端配置，或重新添加设备。');
 const addr=list(p.allowed_ips)[0],n=cidr(addr);if(!n||n.bits!==32||n.a<=g.base||n.a>=g.last||n.a===g.a)fail('设备地址无效。');
 const routes=[g.net];
 if(s.lan){const lan=(state.network||[]).find(x=>sid(x)==='lan'),ln=cfg.lanAddress(lan);if(!ln)fail('LAN 地址无法识别，请在专业模式确认网络后导出。');routes.push(cfg.format4(ln.base)+'/'+ln.prefix);}
 const dnses=dns.trim()?dns.split(',').map(x=>x.trim()):[];
 if(dnses.length>4||dnses.some(x=>cfg.ip4(x)===null&&ipv6(x)===null))fail('DNS 须为 IPv4 / IPv6 地址，多个地址以逗号分隔。');
 const lines=['[Interface]','PrivateKey = '+p.private_key,'Address = '+addr];
 if(dnses.length)lines.push('DNS = '+dnses.join(', '));
 lines.push('','[Peer]','PublicKey = '+serverPub);
 if(p.preshared_key){if(!key(p.preshared_key))fail('预共享密钥无效。');lines.push('PresharedKey = '+p.preshared_key);}
 lines.push('AllowedIPs = '+(s.full?'0.0.0.0/0':[...new Set(routes)].join(', ')),'Endpoint = '+endText(s.endpoint,s.port),'PersistentKeepalive = '+(p.persistent_keepalive||25));
 return lines.join('\n')+'\n';
}
function safeRuntime(r){
 if(!r||typeof r!=='object'||Array.isArray(r))return null;
 const out=Object.create(null);for(const [n,d] of Object.entries(r)){
  if(!/^[A-Za-z0-9_-]{1,15}$/.test(n)||!d||!Array.isArray(d.peers))continue;
  out[n]={name:n,public_key:key(d.public_key)?d.public_key:null,listen_port:port(String(d.listen_port)),peers:d.peers.filter(p=>key(p.public_key)).map(p=>({public_key:p.public_key,latest_handshake:String(p.latest_handshake||'0'),transfer_rx:String(p.transfer_rx??''),transfer_tx:String(p.transfer_tx??'')}))};
 }
 return out;
}
const counter=x=>/^\d{1,20}$/.test(x)?BigInt(x):null;
function recent(p,now=Date.now()/1000){const t=Number(p?.latest_handshake);return Number.isFinite(t)&&t>0&&now>=t&&now-t<=180;}
function formatBytes(n){if(n==null)return '—';let x=Number(n),u='B';for(const v of ['KiB','MiB','GiB','TiB','PiB']){if(x<1024)break;x/=1024;u=v;}return (u==='B'?Math.round(x).toString():x.toFixed(x>=100?0:1))+' '+u;}
function sample(runtime,configured,prior,now=Date.now()){
 if(runtime===null)return {running:null,total:configured.length,recent:null,peers:configured.reduce((n,x)=>n+x.peers,0),rx:null,tx:null,rxRate:null,txRate:null,snapshot:null};
 let rx=0n,tx=0n,n=0,ok=true,rxRate=null,txRate=null,seen={};
 for(const d of configured){for(const p of runtime[d.name]?.peers||[]){const a=counter(p.transfer_rx),b=counter(p.transfer_tx);if(a===null||b===null){ok=false;continue;}rx+=a;tx+=b;seen[d.name+'/'+p.public_key]=[a,b];if(recent(p,now/1000))n++;}}
 const dt=prior?(now-prior.at)/1000:0;
 if(ok&&prior&&dt>=1&&dt<=30&&equal(Object.keys(seen).sort(),Object.keys(prior.seen).sort())){
  let ra=0n,ta=0n,valid=true;for(const [k,[a,b]] of Object.entries(seen)){const [x,y]=prior.seen[k];if(a<x||b<y){valid=false;break;}ra+=a-x;ta+=b-y;}
  if(valid){rxRate=Number(ra)/dt;txRate=Number(ta)/dt;}
 }
 return {running:configured.filter(d=>!!runtime[d.name]).length,total:configured.length,recent:n,peers:configured.reduce((n,x)=>n+x.peers,0),rx:ok?rx:null,tx:ok?tx:null,rxRate,txRate,snapshot:ok?{at:now,seen}:null};
}
return baseclass.extend({IF,PEER,MODE,F,key,name,host,port,endpoint,cidr,gateway,own,settings,nextPeer,planHome,planPeer,deletePeer,deleteVPN,parseImport,planImport,planClient,exportClient,safeRuntime,recent,formatBytes,sample,runtimeKnown});
