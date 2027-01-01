'use strict';
'require baseclass';
'require ponwrt.basic.config as cfg';
'require ponwrt.basic.dns-model as dns';
const dmzPrefix='pw_dmz_',rulePrefix='pw_rule_';
const dmzName=n=>'PonWrt DMZ IPv4 '+n;
const allowed=(row,keys)=>Object.keys(row).every(k=>k.startsWith('.')||keys.includes(k));
const range=v=>{if(typeof v!=='string')return null;const m=v.match(/^([1-9]\d{0,4})(?:[:-]([1-9]\d{0,4}))?$/);if(!m)return null;const a=+m[1],b=+(m[2]||m[1]);return a<=b&&b<=65535?[a,b]:null;};
const canonicalRange=r=>r[0]===r[1]?String(r[0]):r[0]+'-'+r[1];
const names=(row)=>String(row?.['.name']||'');
const isDmz=r=>names(r).startsWith(dmzPrefix);
const isRule=r=>names(r).startsWith(rulePrefix);
function managementPorts(rowsA,rowsB){if(!Array.isArray(rowsA)||!Array.isArray(rowsB)||!rowsA.some(x=>x['.type']==='dropbear')||!rowsB.some(x=>x['.type']==='uhttpd'))return null;
 const ports=new Set([22,80,443]);function add(v){if(!/^[1-9]\d{0,4}$/.test(String(v))||Number(v)>65535)return false;ports.add(Number(v));return true;}
 for(const x of rowsA.filter(r=>r['.type']==='dropbear'))for(const n of cfg.list(x.Port||'22'))if(!add(n))return null;
 for(const x of rowsB.filter(r=>r['.type']==='uhttpd'))for(const v of [...cfg.list(x.listen_http),...cfg.list(x.listen_https)]){const m=String(v).match(/^(?:[^\s]{1,128}:)?([1-9]\d{0,4})$/);if(!m||!add(m[1]))return null;}
 return ports.size<=24?[...ports].sort((a,b)=>a-b):null;
}
function ranges(ports){if(!Array.isArray(ports)||ports.some(p=>!Number.isInteger(p)||p<1||p>65535))return [];let start=1;const out=[];for(const p of [...new Set(ports)].sort((a,b)=>a-b)){if(start<p)out.push([start,p-1]);start=p+1;}if(start<=65535)out.push([start,65535]);return out;}
function protocols(r){const p=cfg.list(r.proto);return p.length?p:['tcp','udp'];}
function plainForward(r){return r.src==='wan'&&r.dest==='lan'&&(!r.target||String(r.target).toUpperCase()==='DNAT')&&(!r.family||['ipv4','any'].includes(r.family))&&cfg.ip4(r.dest_ip)!=null&&!!range(r.src_dport)&&(!r.dest_port||!!range(r.dest_port))&&protocols(r).every(p=>['tcp','udp'].includes(p))&&allowed(r,['name','src','dest','target','family','proto','src_dport','dest_ip','dest_port','enabled','reflection']);}
const dmzKeys=['name','src','dest','target','family','proto','src_dport','dest_ip','enabled','reflection'];
function ownedRow(r,i){return r['.name']===dmzPrefix+String(i+1).padStart(2,'0')&&r.name===dmzName(i+1)&&r.src==='wan'&&r.dest==='lan'&&r.target==='DNAT'&&r.family==='ipv4'&&cfg.canonical(cfg.list(r.proto))===cfg.canonical(['tcp','udp'])&&!!range(r.src_dport)&&cfg.ip4(r.dest_ip)!=null&&r.enabled==='1'&&r.reflection==='0'&&allowed(r,dmzKeys);}
function dmzStatus(rows,ports){const own=rows.filter(isDmz),others=rows.filter(r=>!isDmz(r)&&r.enabled!=='0'&&(r.src==='wan'||r.src==='*'||!r.src));const expect=ranges(ports).map(canonicalRange);const valid=own.length>0&&own.every((r,i)=>ownedRow(r,i)&&r.dest_ip===own[0].dest_ip)&&own.every((r,i)=>i===0||range(own[i-1].src_dport)[1]<range(r.src_dport)[0]);const same=valid&&!!ports&&cfg.canonical(own.map(r=>r.src_dport))===cfg.canonical(expect);
 const first=own.length?rows.indexOf(own[0]):rows.length,priority=others.every(r=>rows.indexOf(r)<first);
 const safeOthers=!!ports&&others.every(r=>plainForward(r)&&!ports.some(p=>{const a=range(r.src_dport);return p>=a[0]&&p<=a[1];}));
 return {own,active:own.length>0,valid,same,priority,safeOthers,target:valid?own[0].dest_ip:'',expect};
}
function dmzRules(ports,target){return ranges(ports).map((r,i)=>({section:dmzPrefix+String(i+1).padStart(2,'0'),values:{name:dmzName(i+1),src:'wan',dest:'lan',target:'DNAT',family:'ipv4',proto:['tcp','udp'],src_dport:canonicalRange(r),dest_ip:target,enabled:'1',reflection:'0'}}));}
function validTarget(s,lan){const n=cfg.ip4(s);return n!=null&&lan&&n>lan.base&&n<lan.last&&n!==lan.a;}
function validZone(s,zones){return typeof s==='string'&&/^[A-Za-z0-9_]{1,24}$/.test(s)&&zones.includes(s);}
function validAddress(s,family){if(!s)return true;const a=s.split('/');if(a.length>2)return false;const ip=dns.address(a[0]);if(!ip||ip.family!==(family==='ipv4'?4:6))return false;return a.length===1||/^(?:0|[1-9]\d{0,2})$/.test(a[1])&&Number(a[1])<=(ip.family===4?32:128);}
function validRule(v,zones,ports){const ps=cfg.list(v.proto);if(!v.name||v.name.length>64||/[\x00-\x1f\x7f]/.test(v.name)||!validZone(v.src,zones)||v.dest&&!validZone(v.dest,zones)||!['ipv4','ipv6'].includes(v.family)||!['ACCEPT','REJECT','DROP'].includes(v.target)||!['0','1'].includes(v.enabled))return false;
 if(!ps.length||ps.length>2||!(ps.length===2?ps[0]==='tcp'&&ps[1]==='udp':['tcp','udp','icmp','icmpv6','all'].includes(ps[0])))return false;
 if(ps.includes('icmpv6')&&v.family!=='ipv6'||ps.includes('icmp')&&v.family!=='ipv4'||!validAddress(v.src_ip||'',v.family)||!validAddress(v.dest_ip||'',v.family))return false;
 const p=ps.every(x=>['tcp','udp'].includes(x));if((v.src_port||v.dest_port)&&!p||v.src_port&&!range(v.src_port)||v.dest_port&&!range(v.dest_port))return false;
 // Do not risk blocking management from LAN in the ordinary UI. Profile
 // custom management ports must be known for local-device blocking.
 if(v.enabled==='1'&&v.src==='lan'&&!v.dest&&v.target!=='ACCEPT'){
  const x=range(v.dest_port);if(!ports||!x||ports.some(n=>n>=x[0]&&n<=x[1]))return false;
 }
 return true;
}
const ruleKeys=['name','src','dest','family','proto','target','enabled','src_ip','dest_ip','src_port','dest_port'];
function ownRule(r,zones,ports){return /^pw_rule_[1-9]\d{0,4}$/.test(names(r))&&allowed(r,ruleKeys)&&validRule(r,zones,ports);}
function nextRule(rows){const used=new Set(rows.map(names));for(let i=1;i<=10000;i++){const n=rulePrefix+i;if(!used.has(n))return n;}return null;}
return baseclass.extend({range,isDmz,isRule,managementPorts,ranges,dmzStatus,dmzRules,validTarget,validRule,ownRule,nextRule});
