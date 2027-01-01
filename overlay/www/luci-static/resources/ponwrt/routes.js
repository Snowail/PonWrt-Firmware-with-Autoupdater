'use strict';
'require baseclass';

// Interface mode is a navigation preference only. Both kinds of URL are
// independently dispatched and authorized by LuCI. Never use localStorage
// to grant access or weaken a backend ACL.
const B='admin/ponwrt/basic/';
const HOME='admin/status/ponwrt-home';
const SHARED=[HOME,'admin/pon/status','admin/pon/connection-diagnostics','admin/pon/connections','admin/status/npu','admin/network/switch-ports','admin/network/terminals'];
const pairs=[
 [B+'network/wan','admin/network/network'],
 [B+'network/multiwan','admin/network/multiwan'],
 [B+'network/lan','admin/network/dhcp'],
 [B+'network/dns','admin/network/dns'],
 [B+'network/firewall','admin/network/firewall'],
 [B+'services/dae','admin/services/dae'],
 [B+'services/remote-access/ddns','admin/services/ddns'],
 [B+'services/remote-access/natmap','admin/services/natmap'],
 [B+'services/remote-access/xfrpc','admin/services/xfrpc'],
 [B+'services/remote-access/zerotier','admin/vpn/zerotier'],
 [B+'services/remote-access/vpn','admin/status/wireguard'],
 [B+'services/remote-access','admin/services/ddns'],
 [B+'services/iptv/config','admin/network/iptv/config'],
 [B+'services/iptv/channels','admin/network/iptv/channels'],
 [B+'services/iptv/client','admin/network/iptv/client'],
 [B+'services/iptv','admin/network/iptv'],
 [B+'services/gameblock','admin/network/gameblock'],
 [B+'services/wol','admin/services/ponwrt_wol'],
 [B+'services/upnp','admin/services/upnp'],
 [B+'system/general','admin/system/system'],
 [B+'system/security/password','admin/system/admin/password'],
 [B+'system/security/sshkeys','admin/system/admin/sshkeys'],
 [B+'system/security/tls','admin/system/admin/tls'],
 [B+'system/security','admin/system/admin'],
 [B+'system/backup','admin/system/flash'],
 [B+'system/usb/mobile','admin/system/usb/devices'],
 [B+'system/usb/storage','admin/system/usb/mounts'],
 [B+'system/usb/printer','admin/system/usb/printer'],
 [B+'system/usb/shares','admin/system/usb/shares'],
 [B+'system/usb','admin/system/usb'],
 [B+'system/reboot','admin/system/reboot'],
 ['admin/pon/setup','admin/network/network']
];
const oldAliases=[
 ['admin/pon/broadband',B+'network/wan'],
 ['admin/services/remote-access/ddns',B+'services/remote-access/ddns'],
 ['admin/services/remote-access/natmap',B+'services/remote-access/natmap'],
 ['admin/services/remote-access/xfrpc',B+'services/remote-access/xfrpc'],
 ['admin/services/remote-access/zerotier',B+'services/remote-access/zerotier'],
 ['admin/services/remote-access',B+'services/remote-access'],
 ['admin/services/udpxy',B+'services/iptv'],
 ['admin/network/iptv/advanced',B+'services/iptv'],
 ['admin/system/mounts',B+'system/usb/storage'],
 ['admin/services/smartdns',B+'network/dns'],
 ['admin/system/usb',B+'system/usb'],
 ['admin/system/admin',B+'system/security'],
 ['admin/network/diagnostics','admin/pon/connection-diagnostics'],
];
const isUnder=(path,root)=>path===root||path.startsWith(root+'/');
const isBasic=path=>isUnder(path,B.slice(0,-1))||isUnder(path,'admin/pon/setup');
const isShared=path=>SHARED.some(r=>isUnder(path,r));
function lookup(tree,path){let n=tree;for(const k of path.split('/')){n=n?.children?.[k];if(!n||!n.satisfied)return null;}return n;}
function dispatchable(n,seen=new Set()){
 if(!n||!n.satisfied||seen.has(n))return false;
 if(n.action?.type!=='firstchild')return true;
 seen.add(n);return Object.values(n.children||{}).some(c=>c&&!c.firstchild_ineligible&&dispatchable(c,seen));
}
const visible=(tree,path)=>dispatchable(lookup(tree,path));
function longest(path,table,from,to){
 const found=table.filter(x=>isUnder(path,x[from])).sort((a,b)=>b[from].length-a[from].length)[0];
 return found?.[to]??null;
}
function directMode(path,stored,tree){
 if(isShared(path)||(!visible(tree,HOME)&&path==='admin/status/overview'))return stored;
 return isBasic(path)?'ordinary':'pro';
}
function fallback(tree,mode){
 const choices=mode==='pro'?[HOME,'admin/status/overview','admin/network/network']: [HOME,B+'network/wan',B+'network/lan','admin/status/overview'];
 return choices.find(p=>visible(tree,p))||null;
}
function target(tree,mode,path){
 if(isShared(path))return visible(tree,path)?path:fallback(tree,mode);
 if(mode==='pro'){
  if(!isBasic(path)&&visible(tree,path))return path;
  let p=longest(path,pairs,0,1);
  if(p&&visible(tree,p))return p;
  // Consolidated Basic parents may exist without every native service.
  if(isUnder(path,B+'services/remote-access'))for(const q of ['admin/services/ddns','admin/services/natmap','admin/services/xfrpc','admin/vpn/zerotier','admin/status/wireguard'])if(visible(tree,q))return q;
 }else{
  if(isBasic(path)&&visible(tree,path))return path;
  const p=longest(path,pairs,1,0)||longest(path,oldAliases,0,1);
  if(p&&visible(tree,p))return p;
 }
 return fallback(tree,mode);
}
return baseclass.extend({B,HOME,pairs,SHARED,lookup,visible,isUnder,isBasic,isShared,directMode,target,fallback});
