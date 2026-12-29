// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require ponwrt.basic.service as b';
const hints=rpc.declare({object:'luci-rpc',method:'getHostHints',reject:true});
const wake=rpc.declare({object:'ponwrt.local',method:'wol',params:['mac','zone'],reject:true});
function valid(mac){return /^[0-9a-f][02468ace](:[0-9a-f]{2}){5}$/i.test(mac)&&mac!=='00:00:00:00:00:00';}
const KEY='ponwrt-wol-favorites-v1';
function getSaved(){try{return Object.assign(Object.create(null),Object.fromEntries(Object.entries(JSON.parse(localStorage.getItem(KEY)||'{}')).filter(([m,n])=>valid(m)&&typeof n==='string').slice(0,128)));}catch(e){return Object.create(null);}}
function save(s){try{localStorage.setItem(KEY,JSON.stringify(s));return true;}catch(e){return false;}}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,load:()=>hints().catch(()=>null),
 render(hosts){
 const favorites=getSaved(),list=E('div'),mac=b.input('','00:11:22:33:44:55','text',17);
 async function send(addr){if(!b.W()||!valid(addr))b.fail('请输入合法单播 MAC 地址。');const r=await wake(addr,'lan');if(!r?.ok)b.fail('唤醒请求未成功。请确认 LAN 配置与目标设备。');b.notice('已发送局域网唤醒请求，请稍后检查目标设备。');}
 function redraw(){
  const rows=Object.create(null);
  for(const [m,h] of Object.entries(hosts||{}))if(valid(m))rows[m.toLowerCase()]={name:h?.name||'未知设备',ip:(h?.ipaddrs||[]).join(', ')};
  for(const [m,n] of Object.entries(favorites))rows[m]={...(rows[m]||{}),name:n||(rows[m]||{}).name||m};
  list.replaceChildren(...Object.entries(rows).map(([addr,row])=>b.row(row.name,addr+' · '+(row.ip||'离线或地址未知'),[
   b.button('唤醒',()=>send(addr),true,b.W()),b.button(Object.hasOwn(favorites,addr)?'取消收藏':'收藏',()=>{
    if(Object.hasOwn(favorites,addr))delete favorites[addr];else{if(Object.keys(favorites).length>=128)b.fail('收藏已满');favorites[addr]=row.name;}
    if(!save(favorites))b.fail('无法保存浏览器收藏');redraw();
   },false,true)],{icon:'devices'})));
  if(!list.children.length)list.append(b.empty(hosts?'暂无已知或收藏设备。':'邻居状态不可用。'));
 }
 redraw();
 const go=b.button('唤醒此设备',()=>send(mac.value.trim().toLowerCase()),true,b.W());
 const add=b.button('收藏该 MAC',()=>{const a=mac.value.trim().toLowerCase();if(!valid(a))b.fail('MAC 地址无效');if(!Object.hasOwn(favorites,a)&&Object.keys(favorites).length>=128)b.fail('收藏已满');favorites[a]=a;if(!save(favorites))b.fail('无法保存浏览器收藏');redraw();},false,b.W());
 return b.layout('网络唤醒 WoL','仅向本地 LAN 发送唤醒包。目标设备需开启 WoL。',[b.card('已知与收藏设备',null,[list]),b.card('手动唤醒',null,[b.fields(b.field('目标 MAC 地址',mac)),b.actions(go,add),b.textNote('收藏仅保存在当前浏览器，不写入固件。')])],[b.button('刷新设备',b.reload)]);
 }
});
