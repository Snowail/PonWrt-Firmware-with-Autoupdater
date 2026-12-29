// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require network';
'require ponwrt.basic.service as b';
const read=rpc.declare({object:'ponwrt.local',method:'usb_status',reject:true});
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 async load(){const [cfg,dev,lan]=await Promise.all([b.config('p910nd'),read().catch(()=>null),network.getNetwork('lan').catch(()=>null)]);let ip=lan?.getIPAddr?.();if(typeof ip==='string')ip=ip.split('/')[0];return {cfg,dev,ip:b.ipv4(ip)?ip:null};},
 render({cfg,dev,ip}){
 if(cfg===null)return b.layout('USB 打印机共享','使用局域网客户端和对应驱动打印。不要开放到公网。',[b.card('配置不可用',null,[b.empty('无法读取打印机共享配置。请重新读取后重试。')])],[b.button('重新读取',b.reload)]);
 const devices=Array.isArray(dev?.printers)?dev.printers.filter(x=>typeof x==='string'&&/^\/dev\/usb\/lp[0-9]+$/.test(x)):null;
 const shares=b.sections(cfg,'p910nd'),write=b.W()&&!!cfg;
 const rows=shares.map(s=>{
  const sid=b.idOf(s),on=b.yes(s.enabled),safe=ip&&devices?.includes(s.device)&&b.integer(String(s.port??'0'),0,2)&&!b.yes(s.runas_root);
  return b.row(s.device||sid,(s.bind||'未绑定')+':'+(9100+Number(s.port||0)),[b.switchAction('打印机共享',on,()=>{
   const values={enabled:on?'0':'1'};
   if(!on){if(!safe)b.fail('必须插入实际打印机并绑定 LAN，且不得使用 root 权限。');values.bind=ip;}
   return b.change('p910nd',cfg,[{op:'set',sid,values}],on?'停用该打印机共享。':'仅在当前 LAN IPv4 '+ip+' 上启用打印机共享。确认打印机与客户端可信。');
  },write&&(on||safe))],{icon:'printer',status:b.flagPill(on,'已启用','关闭')});
 });
 const select=b.choose((devices||[]).map(x=>[x,x]),devices?.[0]),port=b.choose([['0','9100'],['1','9101'],['2','9102']],'0');
 const add=b.button('添加共享',()=>{
  const device=select.value,p=port.value;if(!ip||!devices?.includes(device)||shares.some(s=>s.device===device||String(s.port||'0')===p))b.fail('请选择未使用的打印机、可用 LAN IPv4 和端口。');
  return b.change('p910nd',cfg,[{op:'add',sid:b.newId(cfg,'print'),type:'p910nd',values:{device,port:p,bind:ip,enabled:'0',bidirectional:'1',runas_root:'0',mdns:'0'}}],
   '创建默认停用、非 root 并仅绑定 LAN 的打印机。确认后再选择启用共享。');
 },true,write&&!!ip&&!!devices?.length);
 return b.layout('USB 打印机共享','使用局域网客户端和对应驱动打印。不要开放到公网。',[
  b.card('当前状态',null,[b.facts([['打印机',devices?devices.length:'—'],['监听 LAN',ip||'不可用']])]),
  b.card('共享列表',null,rows.length?rows:[b.empty('暂无共享配置。')]),
  b.card('添加打印机',null,devices?.length?[b.fields(b.field('实际打印机',select),b.field('端口',port)),add]:[b.empty('未识别到 USB 打印机。检查设备和驱动后重新检测。')]),
  b.card('客户端连接',null,[b.textNote(ip?'在电脑上安装对应驱动，添加标准 TCP/IP 打印机，地址 '+ip+'，RAW 端口 9100–9102（取决于共享配置）。':'先确认 LAN 地址。')])],[b.button('重新检测',b.reload)]);
 }
});
