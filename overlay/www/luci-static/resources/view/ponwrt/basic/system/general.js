'use strict';
'require view';
'require poll';
'require ui';
'require rpc';
'require ponwrt.page as pg';
'require ponwrt.controls as controls';
'require ponwrt.maintenance as maintenance';
'require ponwrt.basic.config as cfg';
'require ponwrt.ntp as ntpLocal';
const tr=maintenance.tr;
const unix=rpc.declare({object:'luci',method:'getUnixtime',expect:{result:0}});
const timezoneList=rpc.declare({object:'luci',method:'getTimezones',expect:{'':{}}});
const clockSet=rpc.declare({object:'luci',method:'setLocaltime',params:['localtime'],expect:{result:0}});
const rcList=rpc.declare({object:'rc',method:'list',params:['name'],expect:{'':{}}});
const rcInit=rpc.declare({object:'rc',method:'init',params:['name','action'],expect:{result:false}});
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const notify=(msg,kind='info')=>ui.addNotification(null,E('p',{},[document.createTextNode(msg)]),kind);
const safeHost=x=>typeof x==='string'&&/^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/.test(x);
function validServer(s){
 if(!s||s.length>253||/[\s/\[\]@?#]/.test(s))return false;
 if(s.includes(':')){try{return !!new URL('http://['+s+']/').hostname;}catch(e){return false;}}
 if(/^\d+(\.\d+){3}$/.test(s))return cfg.ip4(s)!=null;
 return s.replace(/\.$/,'').split('.').every(safeHost);
}
function confirm(title,body,fn){
 const btn=controls.button(tr('确认','Confirm'),{kind:'primary',onClick:async()=>{btn.disabled=true;try{await fn();ui.hideModal();}catch(e){notify(tr('操作失败，请重新读取状态。','Operation failed; refresh status.'),'danger');ui.hideModal();}}});
 ui.showModal(title,[E('p',{},body),E('div',{class:'pg-toolbar-row'},[controls.button(tr('取消','Cancel'),{onClick:ui.hideModal}),btn])]);
}
return view.extend({handleSave:null,handleSaveApply:null,handleReset:null,
 load(){return Promise.all([cfg.load(['system','luci']),timezoneList().catch(()=>({})),unix().catch(()=>null),ntpLocal.status(),rcList('sysntpd').catch(()=>({})),access('ubus','luci','setLocaltime').catch(()=>false),access('ubus','rc','init').catch(()=>false)]);},
 render([data,zones,epoch,localNtp,rc,clockPermission,rcPermission]){
  const sys=cfg.unique(cfg.sections(data,'system','system'));const ntps=cfg.sections(data,'system','timeserver');const ntp=ntps.find(x=>x['.name']==='ntp');
  const core=cfg.unique(cfg.sections(data,'luci','core').filter(x=>x['.name']==='main'));
  const langs=cfg.sections(data,'luci','core').find(x=>x['.name']==='languages');
  const writable=cfg.allowed(data,['system','luci']),canNtp=L.hasSystemFeature('sysntpd')===true;
  const ntpReady=typeof localNtp?.running==='boolean'&&typeof localNtp.server==='boolean'&&typeof localNtp.active==='string'&&typeof localNtp.bound==='string'&&Array.isArray(localNtp.interfaces);
  const ntpSimple=ntpReady&&(!ntps.length||ntps.length===1&&!!ntp)&&(!data.state.system?.some(x=>x['.name']==='ntp')||!!ntp);
  const root=E('div',{class:'pg-basic-system-v56'},[E('link',{rel:'stylesheet',href:L.resource('ponwrt/maintenance.css')+'?v='+encodeURIComponent(L.env.resource_version||'3')}),pg.header(tr('系统与时间','System and time'),tr('管理设备名称、时区和时间同步；保留其他专业设置。','Manage device name, time zone and time synchronization. Advanced settings remain intact.'))]);
  if(!sys||!core){root.append(pg.card(tr('配置不可用','Configuration unavailable'),null,[cfg.warn(tr('系统配置不完整或存在多个定义，请使用专业模式。','The system configuration is missing or ambiguous. Use Professional mode.'))]));return root;}
  const edit=controls.field, row=controls.row;
  const hostname=cfg.input('text',sys.hostname||'',{maxlength:63,disabled:!writable?true:null,id:'pg-system-hostname'});
  const zoneName=sys.zonename||'UTC',choices=Object.keys(zones||{}).sort();if(!choices.includes('UTC'))choices.unshift('UTC');
  if(!choices.includes(zoneName))choices.unshift(zoneName);
  const zone=cfg.select(choices.map(z=>[z,z]),zoneName);zone.id='pg-system-timezone';zone.disabled=!writable||!Object.keys(zones||{}).length;
  const langChoices=[['auto',tr('自动','Automatic')],...Object.entries(langs||{}).filter(([k,v])=>!k.startsWith('.')&&typeof v==='string').map(([k,v])=>[k,v])];
  if(!langChoices.some(([k])=>k===(core.lang||'auto')))langChoices.push([core.lang,core.lang]);
  const lang=cfg.select(langChoices,core.lang||'auto');lang.id='pg-system-language';lang.disabled=!writable;
  const clock=E('span',{class:'pg-metric',id:'pg-system-clock'},'—');
  function renderTime(value){
   if(!Number.isFinite(Number(value))||Number(value)<=0){clock.textContent=tr('时间不可用','Time unavailable');return;}
   try{clock.textContent=new Intl.DateTimeFormat(/^zh/i.test(document.documentElement.lang||'')?'zh-CN':undefined,{dateStyle:'medium',timeStyle:'medium',hourCycle:'h23',timeZone:(zoneName||'UTC').replaceAll(' ','_')}).format(new Date(Number(value)*1000));}
   catch(e){clock.textContent=new Date(Number(value)*1000).toISOString();}
  }
  renderTime(epoch);poll.add(()=>unix().then(v=>{epoch=v;renderTime(v);}).catch(()=>{}),5);
  const flag=(id,label,value)=>{const n=controls.toggle(value,{label,disabled:!writable||!ntpSimple});n.id=id;return n;};
  const client=flag('pg-ntp-enabled',tr('启用时间同步','Enable NTP client'),!!ntp&&ntp.enabled!=='0');
  const server=flag('pg-ntp-server',tr('提供本地 NTP 服务','Provide local NTP service'),ntp?.enable_server==='1');
  const dhcp=flag('pg-ntp-dhcp',tr('使用 DHCP 提供的 NTP 上游','Use DHCP NTP servers'),ntp?.use_dhcp!=='0');
  const interfaces=Array.from(new Set(Array.isArray(localNtp.interfaces)?localNtp.interfaces:[])),bound=ntp?.interface||'';
  const bind=cfg.select([['',tr('请选择 LAN/guest 接口','Choose LAN/guest interface')],...interfaces.map(x=>[x,x]),...(bound&&!interfaces.includes(bound)?[[bound,bound+' ('+tr('现有','Existing')+')']]:[])],bound);bind.id='pg-ntp-bind';
  const initialServers=cfg.list(ntp?.server),upstream=E('textarea',{id:'pg-ntp-upstream',rows:3,maxlength:4096,placeholder:'pool.ntp.org'});upstream.value=initialServers.join('\n');
  const startup=!!rc?.sysntpd?.enabled;
  const state=E('div',{class:'pg-toolbar-row'},[
   maintenance.statusBadge(localNtp.running?tr('进程运行中','Process running'):tr('进程未运行 / 未知','Process stopped / unknown'),localNtp.running?'good':'unknown'),
   maintenance.statusBadge(localNtp.server?tr('本地服务已配置','Local service configured'):tr('本地服务未启用','Local service disabled'),localNtp.server?'good':'unknown'),
   maintenance.statusBadge(startup?tr('开机启动已启用','Starts at boot'):tr('开机启动未启用','Not enabled at boot'),startup?'good':'unknown')]);
  const syncBrowser=controls.button(tr('与浏览器时间同步','Sync with browser'),{disabled:!writable||!clockPermission,onClick:()=>confirm(tr('确认修改系统时间','Confirm system time change'),tr('修改本地系统时钟可能影响 TLS 证书和服务；仅在时间确实不正确时使用。','Changing system time can affect TLS and services. Use only if necessary.'),async()=>{await clockSet(Math.floor(Date.now()/1000));renderTime(await unix());})});
  const syncNtp=controls.button(tr('请求重新同步 NTP','Request NTP resync'),{disabled:!writable||!rcPermission||!canNtp||!ntp||ntp.enabled==='0'||!startup,onClick:()=>confirm(tr('重新启动 NTP','Restart NTP'),tr('重启时间同步服务后，请核对当前本地时间。','Restart the time sync service, then check the current local time.'),async()=>{const ok=await rcInit('sysntpd','restart');if(!ok)throw Error();notify(tr('已请求重新同步。','Resync requested.'));})});
  const save=controls.button(tr('预览并应用系统设置','Review & apply settings'),{kind:'primary',disabled:!writable,onClick:()=>{
   if(!writable)return;
   const ops=[],desc=[];const patch={};
   if(hostname.value!==sys.hostname){if(!safeHost(hostname.value))return notify(tr('请输入有效的设备名称。','Enter a valid hostname.'),'danger');patch.hostname=hostname.value;desc.push(tr('设备名称：','Hostname: ')+hostname.value);}
   if(zone.value!==zoneName){const z=zone.value,tz=zones?.[z]?.tzstring||(z==='UTC'?'UTC0':null);if(!choices.includes(z)||!tz)return notify(tr('时区无效。','Invalid timezone.'),'danger');patch.zonename=z;patch.timezone=tz;desc.push(tr('时区：','Time zone: ')+z);}
   const sop=cfg.setOp('system',sys['.name'],sys,patch);if(sop)ops.push(sop);
   if(lang.value!==(core.lang||'auto')&&langChoices.some(([v])=>v===lang.value)){const op=cfg.setOp('luci',core['.name'],core,{lang:lang.value});if(op)ops.push(op);desc.push(tr('界面语言：','Language: ')+lang.value);}
   if(canNtp&&ntpSimple){
    const enable=client.checked,local=server.checked,peer=dhcp.checked,selected=bind.value,raw=upstream.value.split(/\s+/).filter(Boolean),servers=[...new Set(raw)];
    const oldEnabled=!!ntp&&ntp.enabled!=='0',oldLocal=ntp?.enable_server==='1',oldPeer=ntp?.use_dhcp!=='0';
    if(localNtp.active&&((enable!==oldEnabled&& !enable)||(local!==oldLocal&&!local)||selected!==bound&&selected!==localNtp.bound))return notify(tr('请先关闭已有的 NTP 重定向，再停用或更改绑定。','Disable existing NTP redirection before disabling or changing its binding.'),'danger');
    const changes={};
    if(enable!==oldEnabled)changes.enabled=enable?'1':'0';
    if(enable){
     if(local!==oldLocal)changes.enable_server=local?'1':'0';
     if(peer!==oldPeer)changes.use_dhcp=peer?'1':'0';
     if(local&&(local!==oldLocal||selected!==bound||enable!==oldEnabled)&&!interfaces.includes(selected))return notify(tr('本地 NTP 服务必须绑定已验证的 LAN/guest 接口。','A local NTP server must bind a verified LAN/guest interface.'),'danger');
     if(local&&selected!==bound)changes.interface=selected;
     if(cfg.canonical(servers)!==cfg.canonical(initialServers)){if(servers.length>16||servers.some(x=>!validServer(x)))return notify(tr('NTP 上游格式无效，最多 16 个。','Invalid NTP servers; maximum 16.'),'danger');changes.server=servers.length?servers:null;}
     if(!ntp&&!servers.length){changes.server=['0.openwrt.pool.ntp.org','1.openwrt.pool.ntp.org','2.openwrt.pool.ntp.org','3.openwrt.pool.ntp.org'];}
    }
    if(Object.keys(changes).length){
     const op=ntp?cfg.setOp('system','ntp',ntp,changes):cfg.addOp('system','timeserver',Object.fromEntries(Object.entries({enabled:'1',...changes}).filter(([,v])=>v!==null)),'ntp');
     if(op){ops.push(op);desc.push(tr('时间同步与本地 NTP 服务设置','Time synchronization and local NTP service settings'));}
    }
   }
   cfg.stage(data,['system','luci'],ops,desc,{preflight:async()=>{if(!ops.some(op=>op.config==='system'&&(op.section==='ntp'||op.name==='ntp')))return true;const current=await ntpLocal.status();return typeof current.active==='string'&&typeof current.bound==='string'&&current.active===localNtp.active&&current.bound===localNtp.bound&&(!client.checked||!server.checked||Array.isArray(current.interfaces)&&current.interfaces.includes(bind.value));}});
  }});
  root.append(E('div',{class:'pg-grid pg-system-v56-top'},[
   pg.card(tr('设备与时区','Device and time zone'),null,[edit(tr('设备名称','Hostname'),hostname),edit(tr('时区','Timezone'),zone),edit(tr('界面语言','Language'),lang)]),
   pg.card(tr('当前本地时间','Current local time'),tr('查看设备当前时间，可手动校时或请求 NTP 重新同步。','View the device clock, set it manually or request NTP resynchronization.'),[clock,E('div',{class:'pg-toolbar-row'},[syncBrowser,syncNtp])])]));
  if(canNtp){
   if(!ntpSimple)root.append(pg.card(tr('自定义 NTP 配置','Custom NTP configuration'),null,[cfg.warn(tr('已有复杂时间同步配置；普通模式不覆盖，请使用专业模式。','An advanced time-sync configuration exists; Basic mode will not overwrite it.'))]));
   else{
    function deps(){
     server.disabled=dhcp.disabled=upstream.disabled=!writable||!client.checked;
     bind.disabled=!writable||!client.checked||!server.checked;
    }
    client.addEventListener('change',deps);server.addEventListener('change',deps);deps();
    const boot=controls.button(tr('启用 NTP 开机启动','Enable NTP at boot'),{disabled:!writable||!rcPermission||startup,onClick:()=>confirm(tr('启用 NTP 开机启动','Enable NTP at boot'),tr('只启用原生服务的启动链接，保留当前上游及配置。','Enable the native service startup link without changing its configuration.'),async()=>{if(!await rcInit('sysntpd','enable'))throw Error();notify(tr('已启用。重新读取后可请求同步。','Enabled. Refresh to request synchronization.'));boot.disabled=true;})});
    root.append(E('div',{class:'pg-grid pg-system-v56-ntp'},[
     pg.card(tr('时间同步','Time synchronization'),null,[state,row(tr('启用 NTP 客户端','Enable NTP client'),client),row(tr('自动使用 DHCP 提供的 NTP 上游','Use DHCP-advertised NTP servers'),dhcp),edit(tr('NTP 上游服务器','NTP upstream servers'),upstream,{hint:tr('每行一个域名、IPv4 或 IPv6 地址。','One hostname, IPv4 or IPv6 address per line.')}),!startup?boot:null].filter(Boolean)),
     pg.card(tr('局域网时间服务','LAN time service'),tr('不在 WAN 监听。','Never listen on WAN.'),[row(tr('启用本地 NTP 服务','Provide local NTP server'),server),edit(tr('绑定 LAN/guest 接口','Bind LAN/guest interface'),bind),E('p',{class:'pg-muted'},tr('若需要重定向客户端的 UDP 123，请先保存并应用有效的本地 NTP 绑定。','Save and apply a valid local NTP binding before redirecting client UDP 123.'))])]));
    root.append(pg.card(tr('本地 NTP 重定向','Local NTP redirection'),null,[ntpLocal.render(localNtp)]));
   }
  }
  root.querySelector('.pg-page-actions').append(save);return root;
 }
});
