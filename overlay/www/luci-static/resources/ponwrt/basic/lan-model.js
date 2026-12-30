'use strict';
'require baseclass';
'require ponwrt.basic.config as cfg';
const isScalar=v=>v==null||typeof v==='string';
function ipv6(s){
 if(typeof s!=='string'||!/^[a-f0-9:]+$/i.test(s)||s.length>39)return null;
 const parts=s.split('::');if(parts.length>2)return null;
 const parse=t=>t?t.split(':'):[];let a=parse(parts[0]),b=parts.length===2?parse(parts[1]):[];
 if([...a,...b].some(x=>!/^([0-9a-f]{1,4})$/i.test(x)))return null;
 if(parts.length===1&&a.length!==8||parts.length===2&&a.length+b.length>=8)return null;
 a=[...a,...Array(8-a.length-b.length).fill('0'),...b];return a.reduce((n,x)=>(n<<16n)+BigInt(parseInt(x,16)),0n);
}
function ulaPrefix(s){const m=s.match(/^([^/]+)\/(4[89]|5[0-9]|6[0-4])$/);if(!m)return false;const v=ipv6(m[1]);return v!==null&&(v>>120n)===253n&&(v&((1n<<BigInt(128-Number(m[2])))-1n))===0n;}
function address6(s){const m=s.match(/^([^/]+)\/([1-9]|[1-9][0-9]|1[01][0-9]|12[0-8])$/);if(!m)return false;const v=ipv6(m[1]);return v!==null&&((v>>125n)===1n||(v>>121n)===126n)&&(v&((1n<<64n)-1n))!==0n;}
function suffix6(s){const v=ipv6(s);return v!==null&&v>0n&&v<(1n<<64n);}
function pool(first,last,a){const lo=cfg.ip4(first),hi=cfg.ip4(last);if(!a||lo===null||hi===null||lo<=a.base||hi>=a.last||lo>hi||a.a>=lo&&a.a<=hi)return null;return {start:lo-a.base,limit:hi-lo+1};}
function snapshot(l,d,g,a){
 const st=d.start??'100',lim=d.limit??'150';
 const n=Number(st),lmt=Number(lim),safe=/^\d+$/.test(String(st))&&/^\d+$/.test(String(lim))&&n>0&&lmt>0&&n+lmt-1<a.size-1;
 const enabled=d.ignore!=='1'&&d.dhcpv4==='server';
 const raw=Array.isArray(l.ip6addr)?l.ip6addr.length===1?l.ip6addr[0]:l.ip6addr.length===0?'':null:l.ip6addr??'';
 const sfx=l.ip6ifaceid||'::1',ula=g?.ula_prefix??'';
 const ra=d.ra||'disabled',dv6=d.dhcpv6||'disabled';
 return {start:safe?cfg.format4(a.base+n):'',end:safe?cfg.format4(a.base+n+lmt-1):'',lease:d.leasetime||'12h',enabled,force:d.force==='1',ra:d.ignore!=='1'&&ra==='server',slaac:d.ra_slaac!=='0',dhcp6:d.ignore!=='1'&&dv6==='server'&&d.dhcpv6_na!=='0',simple4:(!d.dhcpv4||['server','disabled'].includes(d.dhcpv4))&&/^\d+$/.test(String(st))&&/^\d+$/.test(String(lim))&&d.dynamicdhcp!=='0'&&d.dynamicdhcpv4!=='0',simple6:['server','disabled'].includes(ra)&&['server','disabled'].includes(dv6)&&(!d.ndp||d.ndp==='disabled')&&!(d.ignore==='1'&&(ra==='server'||dv6==='server')),ula:isScalar(ula)?ula:'',simpleULA:!!g&&isScalar(ula)&&(!ula||ulaPrefix(ula)),ip6:raw??'',simpleIP6:raw!==null&&isScalar(raw)&&(!raw||address6(raw)),suffix:sfx,simpleSuffix:typeof sfx==='string'&&suffix6(sfx)};
}
function plan(l,d,g,old,hosts,s,v){
 const bits=cfg.prefix(v.mask),a=bits===null?null:cfg.subnet(v.ip,bits);if(!a||a.a===a.base||a.a===a.last||a.a<2**24||a.a>=224*2**24||Math.floor(a.a/2**24)===127)return {error:'address'};
 const subnetChanged=a.base!==old.base||a.prefix!==old.prefix,ipChanged=a.a!==old.a||a.prefix!==old.prefix;
 if(subnetChanged&&!s.simple4)return {error:'complex'};
 if(ipChanged&&hosts.some(h=>{const i=cfg.ip4(h.ip);return i!=null&&(i<=a.base||i>=a.last||i===a.a);}))return {error:'host'};
 const ln={},dn={},gn={};
 if(ipChanged){const value=old.cidr?v.ip+'/'+a.prefix:v.ip;ln.ipaddr=old.list?[value]:value;if(!old.cidr)ln.netmask=a.mask;}
 if(s.simple4){
  if(v.enabled&&(v.start!==s.start||v.end!==s.end||v.enabled!==s.enabled||ipChanged)){const p=pool(v.start,v.end,a);if(!p)return {error:'pool'};dn.start=String(p.start);dn.limit=String(p.limit);}
  if(v.enabled&&v.lease!==s.lease){if(!/^([1-9]\d{0,5})([smhdw])$|^infinite$/.test(v.lease))return {error:'lease'};dn.leasetime=v.lease;}
  if(v.force!==s.force&&v.enabled)dn.force=v.force?'1':'0';
  if(v.enabled!==s.enabled){dn.dhcpv4=v.enabled?'server':'disabled';if(v.enabled&&d.ignore==='1'){if(!s.simple6)return {error:'complex'};dn.ignore='0';}}
 }
 if(s.simple6){
  if(v.ra!==s.ra){dn.ra=v.ra?'server':'disabled';if(v.ra&&d.ignore==='1'){if(!s.simple4)return {error:'complex'};dn.ignore='0';if(!s.enabled&&!v.enabled)dn.dhcpv4='disabled';}}
  if(v.ra&&v.slaac!==s.slaac)dn.ra_slaac=v.slaac?'1':'0';
  // Only the explicit DHCPv6 toggle changes this service. Keep RA/SLAAC independent.
  if(typeof v.dhcp6==='boolean'&&v.dhcp6!==s.dhcp6){
   dn.dhcpv6=v.dhcp6?'server':'disabled';
   if(v.dhcp6&&d.dhcpv6_na==='0')dn.dhcpv6_na='1';
   if(v.dhcp6&&d.ignore==='1'){if(!s.simple4)return {error:'complex'};dn.ignore='0';if(!s.enabled&&!v.enabled)dn.dhcpv4='disabled';}
   if(v.ra){
    const flags=cfg.list(d.ra_flags??['other-config']).filter(x=>x!=='none'&&x!=='managed-config');
    if(v.dhcp6)flags.push('managed-config');dn.ra_flags=flags.length?flags:['none'];
   }
  }
 }
 if(s.simpleULA&&v.ula!==s.ula){if(v.ula&&!ulaPrefix(v.ula))return {error:'ula'};gn.ula_prefix=v.ula||null;}
 if(s.simpleIP6&&v.ip6!==s.ip6){if(v.ip6&&!address6(v.ip6))return {error:'ip6'};ln.ip6addr=v.ip6?(Array.isArray(l.ip6addr)?[v.ip6]:v.ip6):null;}
 if(s.simpleSuffix&&v.suffix!==s.suffix){if(v.suffix&&!suffix6(v.suffix))return {error:'suffix'};ln.ip6ifaceid=v.suffix||null;}
 return {addr:{...a,ip:v.ip},lan:ln,dhcp:dn,globals:gn};
}
return baseclass.extend({ipv6,ulaPrefix,address6,suffix6,pool,snapshot,plan});
