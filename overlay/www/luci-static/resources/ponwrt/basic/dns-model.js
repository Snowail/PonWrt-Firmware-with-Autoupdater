'use strict';
'require baseclass';
'require validation';
'require ponwrt.basic.config as cfg';
const endpoint='127.0.0.1#6053';
function address(s){if(typeof s!=='string')return null;const n=cfg.ip4(s);if(n!=null)return {family:4,key:'4:'+n,n};const a=s.includes(':')&&validation.parseIPv6(s);return Array.isArray(a)&&a.length===8?{family:6,key:'6:'+a.map(Number).join(':'),a:a.map(Number)}:null;}
function unicast(s,locals=new Set(),upstream=false){const x=address(s);if(!x)return false;if(upstream&&locals.has(x.key))return false;if(x.family===4){const first=x.n>>>24;return first>0&&first!==127&&first<224&&!(first===169&&(x.n>>>16&255)===254);}
 const a=x.a;return !(a.every(v=>v===0)||a.slice(0,7).every(v=>v===0)&&a[7]===1||(a[0]&0xff00)===0xff00||(a[0]&0xffc0)===0xfe80||a.slice(0,5).every(v=>v===0)&&a[5]===65535);}
function split(values,locals=new Set()){const old=cfg.list(values),simple=x=>unicast(x,locals,true);return {old,plain:old.filter(simple),opaque:old.filter(x=>!simple(x)),smart:old.includes(endpoint)};}
function mergePlain(core,next){const out=[];let added=false;for(const x of core.old){if(core.plain.includes(x)){if(!added){out.push(...next);added=true;}}else out.push(x);}if(!added)out.push(...next);return out;}
function lines(s){return String(s||'').split(/\r?\n/).map(x=>x.trim()).filter(Boolean);}
function validAddresses(a,locals,upstream=false){const k=a.map(x=>address(x)?.key);return a.length<=8&&a.every(x=>unicast(x,locals,upstream))&&new Set(k).size===k.length;}
function dhcp4(values){const old=cfg.list(values),rows=old.filter(v=>/^6(?:,|$)/.test(v)),custom=old.some(v=>/^(?:tag:|set:|force:|vendor:|encap:)/.test(v)&&/(?:^|,)6(?:,|$)/.test(v));const nums=rows.length===1?rows[0].split(',').slice(1):[];return {old,rows,ips:nums,simple:!custom&&rows.length<=1&&nums.every(x=>address(x)?.family===4&&unicast(x))};}
function mergeDhcp4(info,next){const result=info.old.filter(v=>!/^6(?:,|$)/.test(v));if(next.length)result.push('6,'+next.join(','));return result;}
function smartRows(rows){if(!Array.isArray(rows))return null;const list=rows.filter(x=>x['.type']==='smartdns');if(list.length!==1)return null;const s=list[0],allowed=new Set(['enabled','port','auto_set_dnsmasq','old_auto_set_dnsmasq','old_port','old_enabled','bind_device','bind_device_name','ipv6_server','tcp_server','tls_server','doh_server','seconddns_server','ui','enable_auto_update','force_aaaa_soa','force_https_soa','cache_persist','dualstack_ip_selection','conf_files']);
 if(Object.keys(s).some(k=>!k.startsWith('.')&&!allowed.has(k))||s.port!=='6053'||s.auto_set_dnsmasq!=='0'||s.old_auto_set_dnsmasq==='1'||s.bind_device!=='1'||s.bind_device_name!=='br-lan'||s.ipv6_server!=='1'||s.tcp_server!=='1'||['tls_server','doh_server','seconddns_server','ui','enable_auto_update','cache_persist'].some(k=>s[k]&&s[k]!=='0')||s.old_port&&s.old_port!=='6053'&&s.old_port!=='0')return null;
 const servers=rows.filter(x=>x['.type']==='server');if(servers.some(x=>Object.keys(x).some(k=>!k.startsWith('.')&&!['enabled','name','ip','type','port'].includes(k))||x.enabled==='0'||!address(x.ip)||!['udp','tcp'].includes(x.type||'udp')||x.port&&(!/^\d+$/.test(x.port)||+x.port<1||+x.port>65535)))return null;
 if(rows.some(x=>!['smartdns','server','client-rule','domain-rule','ip-rule','ponwrt-policy','ponwrt-upstream','ponwrt-rule'].includes(x['.type'])||['client-rule','domain-rule','ip-rule'].includes(x['.type'])&&Object.keys(x).some(k=>!k.startsWith('.'))))return null;
 return {main:s,servers};
}
function smartLines(s,locals){const a=lines(s);if(a.length>8)return null;let out=[];for(const v of a){const m=v.match(/^(?:(udp|tcp):\/\/)?(.+)$/);if(!m||!unicast(m[2],locals,true))return null;out.push({type:m[1]||'udp',ip:m[2]});}if(new Set(out.map(x=>x.type+':'+address(x.ip).key)).size!==out.length)return null;return out;}
function localKeys(devices,lan){const set=new Set();function add(v){const x=address(String(v||'').split('/')[0]);if(x)set.add(x.key);}for(const d of Object.values(devices||{})){if(!d||typeof d!=='object')continue;for(const a of [...(Array.isArray(d.ipaddrs)?d.ipaddrs:[]),...(Array.isArray(d.ip6addrs)?d.ip6addrs:[])])add(a?.address||a);}if(lan)for(const k of ['ipaddr','ip6addr'])for(const v of cfg.list(lan[k]))add(v);return set;}
function blockedKeys(devices,lan,dump){const out=localKeys(devices,lan);for(const i of dump?.interface||[]) {for(const a of [...(i['ipv4-address']||[]),...(i['ipv6-address']||[])]){const k=address(a.address)?.key;if(k)out.add(k);}for(const r of i.route||[])if(r.target==='0.0.0.0'||r.target==='::'){const k=address(r.nexthop)?.key;if(k)out.add(k);}}return out;}
function learned(dump,blocked){const ifaces=dump?.interface||[],wan=i=>/^wan[\w_]*$/.test(i.interface||''),devices=new Set(ifaces.filter(wan).flatMap(i=>[i.device,i.l3_device]).filter(Boolean)),out=[],seen=new Set();for(const i of ifaces)if(i.up&&(wan(i)||i.dynamic&&devices.has(i.l3_device)))for(const a of i['dns-server']||[]){const k=address(a)?.key;if(unicast(a,blocked,true)&&!seen.has(k)){seen.add(k);out.push(a);}}return out;}
function domainsOverlap(a,b){if(typeof a!=='string'||typeof b!=='string')return false;a=a.toLowerCase();b=b.toLowerCase();return a===b||a.endsWith('.'+b)||b.endsWith('.'+a);}
function domain(v){if(typeof v!=='string'||v.length>253||!v.length||!v.split('.').every(x=>x.length<=63&&/^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/i.test(x)))return null;return v.toLowerCase();}
function target(v,loc){const m=String(v||'').match(/^(.*?)(?:#(\d+))?$/);if(!m||!unicast(m[1],loc,true)||m[2]&&(+m[2]<1||+m[2]>65535))return null;return m[1]+(m[2]&&+m[2]!==53?'#'+Number(m[2]):'');}
function resolver(v,loc=new Set(),proto='udp',port='53'){
 if(typeof v!=='string'||v.length>512)return null;const m=v.match(/^(tls|https):\/\/(.+)$/);
 if(m){const [scheme,rest]=[m[1],m[2]],cut=rest.indexOf('/'),authority=cut<0?rest:rest.slice(0,cut),path=cut<0?'':rest.slice(cut);
  if(scheme==='tls'&&path||scheme==='https'&&!/^\/[a-z0-9_.\/-]+$/i.test(path))return null;
  const h=authority.match(/^\[([^\]]+)\](?::(\d+))?$/)||authority.match(/^([^:]+)(?::(\d+))?$/);
  if(!h)return null;const host=h[1],p=Number(h[2]||(scheme==='tls'?853:443));if(!Number.isInteger(p)||p<1||p>65535)return null;
  const addr=address(host),hostname=!addr,n=hostname?domain(host):unicast(host,loc,true)?host:null;
  if(!n||hostname&&(/^[0-9.]+$/.test(n)||!n.includes('.')||/\.(lan|local|home\.arpa)$/.test(n)))return null;
  return {ip:scheme+'://'+(n.includes(':')?'['+n+']':n)+':'+p+path,proto:scheme,port:String(p),host:n,hostname};
 }
 const pref=v.match(/^(udp|tcp):\/\/(.+)$/);if(pref){proto=pref[1];v=pref[2];}
 const t=target(v,loc);if(!t)return null;const [ip,explicit]=t.split('#');const p=Number(explicit||port||53);if(!Number.isInteger(p)||p<1||p>65535)return null;
 return {ip,proto:proto==='tcp'?'tcp':'udp',port:String(p),hostname:false};
}
function resolverKey(r){return r.proto+':'+(address(r.ip)?.key||r.ip)+'#'+(r.port||'53');}
function resolverText(r){return ['tls','https'].includes(r.proto)?r.ip:(r.proto==='tcp'?'tcp://':'')+r.ip+(r.port&&r.port!=='53'?'#'+r.port:'');}
function localScope(v){const m=typeof v==='string'&&v.match(/^\/([^/]+)\/$/);return m?domain(m[1]):null;}
function scopedForward(v,loc=new Set()){const m=typeof v==='string'&&v.match(/^\/([^/]+)\/(.+)$/);return m&&domain(m[1])&&target(m[2],loc)?{kind:'forward',domain:m[1],target:m[2],enabled:true}:null;}
function forwardText(r){return '/'+r.domain+'/'+r.target;}
function managedServerList(values){const a=cfg.list(values);return a.filter(v=>v===endpoint).length===1&&a.every(v=>v===endpoint||!!localScope(v)||!!scopedForward(v));}
function fixedAddress(v){const m=typeof v==='string'&&v.match(/^\/([^/]+)\/([^/]+)$/);return m&&domain(m[1])&&address(m[2])?{domain:m[1],target:m[2],kind:'address',enabled:true}:null;}
function rawScope(r){return ['address','local'].includes(r.kind)&&localScope(r.scope)===domain(r.domain)?r.scope:null;}
function addressText(r){return '/'+r.domain+'/'+r.target;}
function managed(s,d,rows){return s?.enabled==='1'&&cfg.list(s.conf_files).slice().sort().join('|')==='/etc/ponwrt-smartdns-failclosed.conf|/tmp/ponwrt-dns/managed.conf'&&d?.noresolv==='1'&&d?.resolvfile==='/etc/ponwrt-smartdns-empty.resolv'&&managedServerList(d.server)&&!d.serversfile&&!cfg.list(d.rev_server).length&&(!d.port||d.port==='53')&&rows.filter(v=>v['.type']==='ponwrt-policy'&&v.enabled==='1').length===1;}
/* Convert only isolated native fixed-address rows that have no alias/duplicate
 * ambiguity. Their paired local-only scopes remain owned by the same rule,
 * so disabling/deleting a migrated row removes exactly its own two entries.
 * Everything else remains an immutable native rule, visible in Basic mode. */
function addressInventory(d){
 const old=cfg.list(d?.address),scopes=cfg.list(d?.server).filter(localScope),candidates=old.map(fixedAddress),rules=[],owned=[],ownedScopes=[];
 for(let i=0;i<candidates.length;i++){const r=candidates[i];if(!r)continue;
  if(old.some((v,j)=>j!==i&&v.startsWith('/')&&domainsOverlap(v.split('/')[1],r.domain)))continue;
  const related=scopes.filter(v=>domainsOverlap(localScope(v),r.domain));
  if(related.some(v=>localScope(v)!==domain(r.domain))||related.length>1)continue;
  if(related.length){r.scope=related[0];ownedScopes.push(related[0]);}
  rules.push(r);owned.push(old[i]);
 }
 for(const scope of scopes){if(ownedScopes.includes(scope))continue;
  const n=localScope(scope);if(domainsOverlap(n,localScope(d?.local))||old.some(v=>v.startsWith('/')&&domainsOverlap(n,v.split('/')[1]))||scopes.filter(v=>domainsOverlap(n,localScope(v))).length!==1)continue;
  rules.push({kind:'local',domain:scope.slice(1,-1),target:'',enabled:true,scope});ownedScopes.push(scope);
 }
 return {rules,owned,ownedScopes,retainedAddresses:old.filter(v=>!owned.includes(v)),retainedScopes:scopes.filter(v=>!ownedScopes.includes(v))};
}
function mergeOwned(original,owned,wanted){
 const a=cfg.list(original),remaining=new Set(wanted),out=[];
 for(const v of a){if(!owned.includes(v)||remaining.has(v)){out.push(v);remaining.delete(v);}}
 for(const v of wanted)if(remaining.has(v)){out.push(v);remaining.delete(v);}
 return out;
}
function legacy(d,smart,loc){
 if(!d||!smart||d.serversfile||cfg.list(d.rev_server).length||d.port&&d.port!=='53'||d.resolvfile&&!['/tmp/resolv.conf.d/resolv.conf.auto'].includes(d.resolvfile)||cfg.list(smart.main.conf_files).length)return null;
 const inv=addressInventory(d),servers=[],rules=inv.rules.slice(),seen=new Set(),domains=new Set(rules.map(r=>domain(r.domain)));
 const add=(v,proto='udp',port=53)=>{const t=target(v,loc);if(!t)return false;const [ip,p]=t.split('#');port=Number(p||port);if(port<1||port>65535)return false;const k=proto+':'+address(ip).key+'#'+port;if(!seen.has(k)){seen.add(k);servers.push({ip,proto,port:String(port)});}return true;};
 for(const r of smart.servers)if(!add(r.ip,r.type||'udp',r.port||53))return null;
 for(const v of cfg.list(d.server)){if(v===endpoint||localScope(v))continue;if(add(v))continue;const m=v.match(/^\/([^/]+)\/(.+)$/),n=m&&domain(m[1]),t=m&&target(m[2],loc);if(!n||!t||domains.has(n)||cfg.list(d.address).some(v=>v.startsWith('/')&&domainsOverlap(v.split('/')[1],n))||cfg.list(d.server).some(v=>localScope(v)&&domainsOverlap(localScope(v),n)))return null;domains.add(n);rules.push({domain:n,target:t,kind:'forward',enabled:true});}
 if(servers.length>16||rules.length>64)return null;
 const pristine=smart.main.enabled==='0'&&!servers.length&&!rules.length&&!cfg.list(d.server).length&&!cfg.list(d.address).length&&d.noresolv!=='1'&&(!d.local||d.local==='/lan/');
 if(pristine&&['119.29.29.29','114.114.114.114','223.5.5.5'].every(v=>unicast(v,loc,true))){
  for(const ip of ['119.29.29.29','114.114.114.114'])servers.push({ip,proto:'udp',port:'53'});
  rules.push({kind:'forward',domain:'taobao.com',target:'223.5.5.5',enabled:true});
 }
 return {servers,rules,learned:d.noresolv!=='1',ownedAddresses:inv.owned,ownedScopes:inv.ownedScopes,retainedAddresses:inv.retainedAddresses,retainedScopes:inv.retainedScopes};
}
return baseclass.extend({endpoint,address,unicast,split,mergePlain,lines,validAddresses,dhcp4,mergeDhcp4,smartRows,smartLines,localKeys,blockedKeys,learned,domainsOverlap,domain,target,resolver,resolverKey,resolverText,localScope,scopedForward,forwardText,managedServerList,fixedAddress,rawScope,addressText,addressInventory,mergeOwned,managed,legacy});
