// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require ponwrt.basic.service as b';
const status=rpc.declare({object:'ponwrt.local',method:'usb_status',expect:{'':{}},reject:true});
const draft=rpc.declare({object:'ponwrt.local',method:'draft',params:['device','proto','apn'],reject:true});
function items(x){return Array.isArray(x)?x:x&&typeof x==='object'&&!Object.keys(x).length?[]:null;}
function transport(m){return ({ipheth:'iPhone USB',rndis_host:'Android / RNDIS',cdc_ncm:'USB NCM',cdc_ether:'USB ECM',qmi:'4G/5G QMI',mbim:'4G/5G MBIM'})[m.driver]||String(m.proto||'未知');}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:()=>status().catch(()=>null),
 render(data){
 const list=items(data?.modems),usb=items(data?.usb),ready=(list||[]).filter(x=>x.available&&typeof x.device==='string'&&['dhcp','qmi','mbim'].includes(x.proto));
 const rows=(list||[]).map(m=>b.row(m.device+' · '+transport(m),'USB 网络接口',[],{icon:m.driver==='ipheth'||m.driver==='rndis_host'?'phone':'usb',status:!m.available?b.pill('缺少驱动/协议','unknown'):m.carrier==='up'?b.pill('链路已上','live'):m.carrier==='down'?b.pill('链路未上','off'):b.pill('已识别')}));
 const peripherals=(usb||[]).filter(x=>typeof x?.path==='string'&&/^\d+-\d+(?:\.\d+)*$/.test(x.path)).map(x=>{
  const label=String(x.product||x.manufacturer||(x.storage?'USB 存储设备':'USB 外设')).slice(0,160);
  return b.row(label,'USB '+x.path+' · '+String(x.id||'—').slice(0,32),[],{icon:x.storage?'box':'usb',note:x.storage?'请在「存储与挂载」中管理此设备。':null,status:b.pill(x.storage?'存储设备':'已连接','neutral')});
 });
 const select=b.choose(ready.map((m,i)=>[String(i),m.device+' · '+transport(m)]),'0'),apn=b.input('','运营商 APN');
 select.disabled=!b.W();
 const apnField=b.field('APN',apn,'仅 QMI / MBIM 需要；手机共享不需要 APN。');
 function sync(){const m=ready[Number(select.value)];apnField.hidden=!m||m.proto==='dhcp';apn.disabled=!b.W()||!m||m.proto==='dhcp';}
 select.addEventListener('change',sync);sync();
 const save=b.button('创建备用连接',()=>{
  const m=ready[Number(select.value)];if(!m||data.draft)b.fail('设备尚未识别或备用接口已存在。');
  const value=m.proto==='dhcp'?'':apn.value.trim();if(m.proto!=='dhcp'&&!/^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/.test(value))b.fail('请输入有效 APN。');
  return b.confirm('创建禁用的备用接口？','仅保存备用连接，不启用、不替换 WAN、DNS、默认路由或防火墙。',async()=>{
    await b.clean();const r=await draft(m.device,m.proto,value);if(!r?.ok)b.fail('未能创建备用连接；请重新检测设备。');b.notice('已建立禁用的备用接口，请在专业模式核对连接、防火墙后再启用。');b.reload();
  });
 },true,b.W()&&ready.length>0&&!data?.draft);
 const guide=E('div',{class:'pg-usb-guide'},[E('p',{},'Android：解锁，通过数据线连接，并开启「USB 网络共享」。识别 RNDIS/NCM/ECM 后直接选择设备。'),
  E('p',{},'iPhone：打开个人热点并用数据线连接；仅信任自己的光猫。首次配对需要在专业 SSH 中显式启动 usbmuxd 和 idevicepair pair。完成后重新检测；配对记录属于私有资料。'),
  b.textNote('配对工具是否已安装：'+(data?.apple_tools?'是':data?'未检测到':'未知')+'。本页不会自动配对。')]);
 const page=b.layout('USB 移动网络','连接手机或移动上网卡，准备备用线路。',[
  b.card('USB 网络设备',null,list===null?[b.empty('设备状态不可用。')]:rows.length?rows:[b.empty('尚未检测到 USB 网络设备。请检查数据线、供电或驱动。')]),
  b.card('备用接口',null,data?.draft?[b.textNote('已有 ponwrt_cellular 备用接口，不会覆盖。')]:ready.length?[b.fields(b.field('USB 网络设备',select),apnField),save]:[b.empty('识别可用设备后即可创建。')]),
  b.card('已连接的 USB 外设',null,usb===null?[b.empty('USB 外设状态不可用。')]:peripherals.length?peripherals:[b.empty('未检测到外接 USB 设备。')]),
  b.card('接入指南',null,[guide,b.textNote('存储与打印机请使用本页对应标签。SIM PIN、IPv6、备用线路切换在专业模式配置。')])],[b.button('重新检测',b.reload)]);
 const grid=page.querySelector('.pg-basic-service-grid'),cards=Array.from(grid.children);
 grid.classList.add('pg-usb-mobile-columns');
 grid.replaceChildren(E('div',{class:'pg-usb-mobile-column'},cards.slice(0,3)),E('div',{class:'pg-usb-mobile-column'},cards.slice(3)));
 return page;
 }
});
