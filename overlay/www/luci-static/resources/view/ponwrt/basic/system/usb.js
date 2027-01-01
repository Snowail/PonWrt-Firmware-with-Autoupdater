// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require poll';
'require ponwrt.basic.service as b';
const status=rpc.declare({object:'ponwrt.local',method:'usb_status',expect:{'':{}},reject:true});
const apply=rpc.declare({object:'ponwrt.local',method:'usb_apply',params:['mode'],reject:true});
function items(x){return Array.isArray(x)?x:x&&typeof x==='object'&&!Object.keys(x).length?[]:null;}
function transport(m){return ({ipheth:'iPhone USB',rndis_host:'Android / RNDIS',cdc_ncm:'USB NCM',cdc_ether:'USB ECM',r8152:'Realtek USB Ethernet',ax88179_178a:'ASIX Gigabit USB Ethernet',asix:'ASIX USB Ethernet',qmi:'4G/5G QMI',mbim:'4G/5G MBIM'})[m.driver]||String(m.proto||'未知');}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:()=>status().catch(()=>null),
 render(data){
 const network=E('div',{}),peripheralBox=E('div',{}),spare=E('div',{}),modeText=E('div',{});
 const openMultiwan=b.button('前往多线路上网',()=>{location.href=L.url('admin','ponwrt','basic','network','multiwan');},true);
 // Legacy pre-release USB-primary users need a dedicated recovery action.
 const restore=b.button('恢复旧 PON 宽带',()=>b.confirm('恢复旧 PON 宽带？','恢复此前保存的 PON 宽带设置，并停止旧 USB 线路。',async()=>{
   await b.clean();const r=await apply('off');if(!r?.ok)b.fail(r?.message||'连接设置失败，请重新检测。');b.notice(r.message||'连接设置已保存');b.reload();
 }),true,false);
 spare.append(modeText,E('div',{class:'pg-basic-actions'},[openMultiwan,restore]));
 const states={detecting:['正在识别','unknown','解锁手机并开启个人热点。'],waiting_trust:['等待信任','warn','在 iPhone 上选择「信任」并输入手机密码。'],unlock:['等待解锁','warn','请解锁 iPhone 并确认信任提示。'],trusted:['已配对','live','开启个人热点后，USB 网络就绪时会显示链路状态。'],denied:['已拒绝信任','off','如果希望连接，请重新插拔数据线后选择信任。'],timeout:['等待超时','warn','请解锁 iPhone 后重新插拔数据线。'],error:['配对不可用','unknown','检查配对工具、数据线和供电，重新插拔后重试。']};
 function update(next){
  const list=items(next?.modems),usb=items(next?.usb);
  const pairs=(items(next?.iphone_pairs)||[]).filter(x=>typeof x?.path==='string'&&/^\d+-\d+(?:\.\d+)*$/.test(x.path)&&states[x.phase]);
  const matched=new Set();
  const carrier=m=>!m.available?b.pill('缺少驱动/协议','unknown'):m.carrier==='up'?b.pill('链路已上','live'):m.carrier==='down'?b.pill('链路未上','off'):b.pill('已识别');
  const rows=pairs.map(x=>{
   const links=(list||[]).filter(m=>m.driver==='ipheth'&&m.usb_path===x.path);
   links.forEach(m=>matched.add(m));const state=states[x.phase];
   return b.row('iPhone / iPad · USB '+x.path,links.length?'网络接口：'+links.map(m=>m.device).join('、'):'等待 USB 网络接口',
     links.map(carrier),{icon:'phone',note:x.phase==='trusted'&&links.length?null:state[2],status:b.pill(state[0],state[1])});
  });
  rows.push(...(list||[]).filter(m=>!matched.has(m)).map(m=>b.row(m.device+' · '+transport(m),'USB 网络接口',[],{icon:m.driver==='ipheth'||m.driver==='rndis_host'?'phone':'usb',status:carrier(m)})));
  network.replaceChildren(...(rows.length?rows:list===null?[b.empty('设备状态不可用。')]:[b.empty('尚未检测到 USB 网络设备。请检查数据线、供电或驱动。')]));
  const peripherals=(usb||[]).filter(x=>x&&typeof x.path==='string'&&/^\d+-\d+(?:\.\d+)*$/.test(x.path)).map(x=>{
   const label=String(x.product||x.manufacturer||(x.storage?'USB 存储设备':'USB 外设')).slice(0,160);
   return b.row(label,'USB '+x.path+' · '+String(x.id||'—').slice(0,32),[],{icon:x.storage?'box':'usb',note:x.storage?'请在「存储与挂载」中管理此设备。':null,status:b.pill(x.storage?'存储设备':'已连接','neutral')});
  });
  peripheralBox.replaceChildren(...(usb===null?[b.empty('USB 外设状态不可用。')]:peripherals.length?peripherals:[b.empty('未检测到外接 USB 设备。')]));
  const mode=next?.uplink||'off',up=!!next?.usb_up,addr=next?.usb_address||'尚未分配地址';
  const configured=!!next?.usb_prepared,active=mode==='standby'&&next?.multiwan_enabled&&next?.multiwan_member;
  const detected=(list||[]).some(x=>x.available&&typeof x.device==='string'&&['dhcp','qmi','mbim'].includes(x.proto));
  if(next?.draft)modeText.replaceChildren(b.row(next?.usb_device||'USB 备用接口',up?'IPv4：'+addr:'等待 USB 网络',[],
    {icon:'network',status:b.pill(mode==='legacy'?'旧版手动线路':active?(up?'WAN2 已连接':'WAN2 · 等待连接'):configured?'已保存 · 停用':'待配置',active?(up?'live':'warn'):'off')}),
    b.textNote(mode==='legacy'?'请先恢复旧 PON 宽带，再配置多线路。':active?'USB 已作为 WAN2 使用，可前往多线路上网管理。':'前往多线路上网选择 USB 作为 WAN2，并配置选路方式。'));
  else modeText.replaceChildren(b.row('USB 备用线路',detected?'已识别网络设备':'连接手机或 USB 网卡后即可配置',[],{icon:'network',status:b.pill(detected?'可配置':'待接入',detected?'live':'neutral')}),b.textNote('前往多线路上网，选择 USB 作为 WAN2。'));
  restore.hidden=mode!=='legacy';
  restore.disabled=!b.W()||!!next?.multiwan_enabled;

 }
 const guide=E('div',{class:'pg-usb-guide'},[E('p',{},'Android：解锁，通过数据线连接，并开启「USB 网络共享」。识别 RNDIS/NCM/ECM 后，前往多线路上网选择 USB。'),
  E('p',{},'iPhone：解锁，打开「个人热点 → 允许其他人加入」，用数据线连接。首次连接自动发起配对；在手机上选择「信任」并完成密码验证。配对和 USB 网络状态会自动更新。'),
  b.textNote('连接手机后自动启动配对服务；配对完成后可在多线路上网配置 USB 线路。')]);
 const page=b.layout('USB 移动网络','识别手机和 USB 上网设备，查看配对与连接状态。',[
  b.card('USB 网络设备',null,[network]),
  b.card('备用接口',null,[spare]),
  b.card('已连接的 USB 外设',null,[peripheralBox]),
  b.card('接入指南',null,[guide,b.textNote('存储与打印机请使用本页对应标签。USB 上网目前使用 IPv4；在多线路上网选择 WAN2 和选路方式。')])],[b.button('重新检测',b.reload)]);
 const grid=page.querySelector('.pg-basic-service-grid'),cards=Array.from(grid.children);
 grid.classList.add('pg-usb-mobile-columns');
 grid.replaceChildren(E('div',{class:'pg-usb-mobile-column'},cards.slice(0,3)),E('div',{class:'pg-usb-mobile-column'},cards.slice(3)));
 update(data);
 let mounted=false;const refresh=()=>{if(!page.isConnected){if(mounted)poll.remove(refresh);return Promise.resolve();}mounted=true;return status().then(update).catch(()=>{});};
 poll.add(refresh,5);
 return page;
 }
});
