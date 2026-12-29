// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require rpc';
var status=rpc.declare({object:'ponwrt.gameblock',method:'status',expect:{'':{}}});
var catalog=rpc.declare({object:'ponwrt.gameblock',method:'catalog',params:['profile'],expect:{'':{}}});
var preview=rpc.declare({object:'ponwrt.gameblock',method:'preview',params:['request'],expect:{'':{}}});
var apply=rpc.declare({object:'ponwrt.gameblock',method:'apply',params:['request'],expect:{'':{}}});
var resume=rpc.declare({object:'ponwrt.gameblock',method:'resume',expect:{'':{}}});
var rollback=rpc.declare({object:'ponwrt.gameblock',method:'rollback',expect:{'':{}}});
return baseclass.extend({
 load:status,
 render:function(s){
  var select=E('select'), strategy=E('select'), whole=E('input',{type:'checkbox'}), mode=E('select'), macs=E('textarea',{rows:3,placeholder:'每行一个直接连接 LAN 的 MAC 地址'}), domains=E('textarea',{rows:5,placeholder:'每行一个经验证的完整域名'}), details=E('pre',{'style':'white-space:pre-wrap;overflow-wrap:anywhere'}), msg=E('p',{'role':'status'}), candidates=E('div'), daeExport=E('textarea',{readonly:true,rows:8,style:'width:100%'}), saved=null, current={}, busy=false;
  var writable=typeof L.hasViewPermission==='function'?L.hasViewPermission():false;
  var toggle, stateText=E('p',{'role':'status'}), presetText=E('p');
  [['dns','DNS-only（全本地 DNS 客户端，可与 PPE 共存）'],['nft','按设备 MAC 严格转发（仅规则预览）'],['dae','DAE 按设备域名规则（仅导出）']].forEach(function(x){strategy.appendChild(E('option',{value:x[0]},[x[1]]));});strategy.value='dns';
  ['Switch','PlayStation','Xbox','Steam','Epic','Custom'].forEach(function(x){select.appendChild(E('option',{value:x},[x]));});
  [['platform','平台服务（域名）'],['update','更新'],['store','商店'],['online','游戏联网'],['all','全部路由联网（不含本地 LAN）']].forEach(function(x){mode.appendChild(E('option',{value:x[0]},[x[1]]));});
  function button(label,fn){var b=E('button',{type:'button','class':'btn cbi-button'},[label]);b.addEventListener('click',fn);return b;}
  function request(){return {profile:select.value,mode:mode.value,strategy:strategy.value,whole_lan:whole.checked===true,macs:strategy.value==='dns'?[]:macs.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean),domains:mode.value==='all'?[]:domains.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)};}
  function report(x){daeExport.value=x.policy&&x.policy.dae||'';msg.textContent=x.ok===false?x.error:(x.reason||x.warning||(x.active?'已启动试行规则':'当前未启用'));candidates.textContent='当前 br-lan 邻居：'+Object.keys(x.devices||{}).map(m=>m+' ('+x.devices[m]+')').join(' · ');details.textContent=x.policy?JSON.stringify(x.policy,null,2)+(x.counters?'\n'+x.counters:''):'';}
  function showState(x){
   current=x||{};var p=current.preset;
   stateText.textContent=current.ok===false?'状态读取失败 / Status unavailable':current.active?(current.compatible?'规则已启用 / Enabled':'规则存在，当前兼容性未确认 / Rule present; compatibility unavailable'):current.pending?'需撤销或检查 / Recovery needed':'已停用 / Disabled';
   presetText.textContent=current.preset_error?'已保存规则不可读，禁止一键启用 / Saved policy unavailable':p?'上次确认的 DNS-only 规则 / Last confirmed DNS-only policy: '+p.profile+' · '+p.mode+' · '+(p.domains||[]).join(', '):'尚无已确认规则，先预览并首次启用。 / No confirmed preset. Preview and enable once.';
   toggle.textContent=current.active||current.pending?'一键停用当前规则 / Disable': '一键启用已确认规则 / Enable saved policy';
   toggle.disabled=!writable||busy||current.ok===false||!(current.active||current.pending);
   report(current);
  }
  function refresh(){return status().then(showState).catch(function(){showState({ok:false,error:'状态读取失败 / Status unavailable'});});}
  function quick(){if(toggle.disabled||busy)return;busy=true;toggle.disabled=true;var op=current.active||current.pending?rollback:resume, failure='';op().then(function(x){if(!x.ok)failure=x.error||'操作失败 / Operation failed';return refresh();}).catch(function(){failure='操作失败 / Operation failed';return refresh();}).finally(function(){busy=false;showState(current);if(failure)msg.textContent=failure;});}
  toggle=button('一键启用已确认规则 / Enable saved policy',quick);
  [select,strategy,whole,mode,macs,domains].forEach(function(x){x.addEventListener('input',function(){saved=null;});});
  function sync(){macs.disabled=strategy.value==='dns';whole.disabled=strategy.value!=='dns';domains.disabled=mode.value==='all';if(macRow)macRow.hidden=macs.disabled;if(wholeRow)wholeRow.hidden=whole.disabled;if(domainRow)domainRow.hidden=domains.disabled;}strategy.addEventListener('change',sync);mode.addEventListener('change',sync);sync();
  function row(label,control,hint){return E('div',{'class':'cbi-value'},[E('label',{'class':'cbi-value-title'},[label]),E('div',{'class':'cbi-value-field'},[control,hint?E('p',{'class':'cbi-value-description'},[hint]):''])]);}
  var importSeq=0;
  [select,strategy,mode,domains].forEach(function(x){x.addEventListener('input',function(){++importSeq;});});
  function importDomains(){
   if(!writable||mode.value==='all')return;
   var selected=select.value,seq=++importSeq;
   if(selected==='Custom'){msg.textContent='请选择游戏平台，再载入域名。';return;}
   catalog(selected).then(function(x){
    if(seq!==importSeq||select.value!==selected||mode.value==='all')return;
    if(!x||!x.ok||x.mode!=='platform'||!Array.isArray(x.domains)||!x.domains.length||x.domains.length>64||x.domains.some(d=>typeof d!=='string'||!/^([a-z0-9-]+\.)+[a-z0-9-]+$/.test(d))){
     msg.textContent='GeoSite 平台域名暂不可用；现有列表已保留。';return;
    }
    saved=null;mode.value='platform';domains.value=x.domains.join('\n');sync();
    msg.textContent='MetaCubeX · '+x.category+' · 已载入 '+x.domains.length+' 个平台服务域名。请核对后预览。';
   }).catch(function(){msg.textContent='GeoSite 平台域名暂不可用；现有列表已保留。';});
  }
  var importButton=button('从 GeoSite 载入平台域名',importDomains);importButton.disabled=!writable;
  var macRow=row('设备 MAC',macs,'仅严格/DAE 策略需要目标设备。'),wholeRow=row('影响范围',E('label',{},[whole,' 明确同意影响使用本机 DNS 的全部局域网客户端'])),domainRow=row('自定义域名',domains,'填写已验证的完整域名。');sync();
  showState(s||{});
  return E('div',{'class':'cbi-map'},[
   E('h2',{},['游戏机屏蔽']),
   E('div',{'class':'cbi-section'},[E('h3',{},['快速开关 / Quick toggle']),stateText,presetText,toggle,E('p',{},['首次须预览并确认全本地 DNS 范围；再次启停无需重填，仅复用上次确认的规则，每次启用重新检查 DAE、DNS 和防火墙。重启设备后规则及本次会话预设清空。 / Confirm first use; later reuse the same policy with safety checks. Reboot clears both.'])]),
   E('div',{'class':'cbi-section'},[
   E('h3',{},['规则配置']),E('p',{},['仅用于自己管理的 LAN。DNS-only 会影响全部使用本机 DNS 的终端，不能阻断直连 IP、缓存或 DoH/DoT。严格 MAC/DAE 模式只预览，不会自动应用。']),
   row('匹配方式',strategy),wholeRow,row('游戏平台',select),row('屏蔽范围',mode),macRow,domainRow,importButton,E('p',{},['GeoSite 平台服务范围包含商店、下载、联网等域名；也可能影响电脑和手机上的同平台服务。']),
   E('details',{'class':'pg-guidance'},[E('summary',{},['兼容性、PPE 与影响范围说明']),
   E('p',{},['仅用于自己管理的 LAN。默认关闭。DNS-only 可配合 PPE，但仅影响通过本机 DNS 进行的新解析，必须明确同意所有本地 DNS 客户端；不能阻断直连 IP、既有缓存/连接或 DoH/DoT。严格 MAC 模式控制 IPv4 和 IPv6 转发，不修改其他设备的 DNS。可从 GeoSite 载入已核对的平台服务域名；需要单项屏蔽时请编辑列表。域名动态变化、共享 CDN、DNS 缓存、DoH/DoT、代理或卸载可导致失效。']),
   E('p',{},['全联网模式阻止指定设备从 br-lan 向其他接口路由转发（包含跨 VLAN），不阻止同 LAN 访问。严格模式仅供规则预览，未通过实际 PPE 设备流量测试前不会执行；DNS-only 可继续使用 PPE，但 DAE 或透明代理运行时拒绝启动。本试行策略重启失效。'])]),
   E('p',{},['参考官方网络文档：']),
   E('a',{href:'https://help.steampowered.com/zh-cn/faqs/view/2EA8-4D75-DA21-31EB',target:'_blank',rel:'noopener noreferrer'},['Steam']), ' · ',
   E('a',{href:'https://www.epicgames.com/help/c-36624475/a15422130',target:'_blank',rel:'noopener noreferrer'},['Epic Games']),
   E('p',{},['仅引用服务连接资料，不自动导入整域或共享 CDN。DNS 域名模式可能需要短时重启 dnsmasq。']),
   button('填入 Steam 官方连接域名候选',function(){
    ++importSeq;select.value='Steam';mode.value='update';domains.value='steamcontent.com';saved=null;sync();
    msg.textContent='来自 Steam 官方网络连接要求；并非唯一更新域名，请核对用途。';
   }), ' ',
   button('填入 Epic 官方连接域名候选',function(){
    ++importSeq;select.value='Epic';mode.value='platform';domains.value=['account-public-service-prod03.ol.epicgames.com','launcherwaitingroom-public-service-prod06.ol.epicgames.com','launcher-public-service-prod06.ol.epicgames.com','www.epicgames.com','launcher-website-prod07.ol.epicgames.com','tracking.epicgames.com'].join('\n');saved=null;sync();
    msg.textContent='来自 Epic 官方连接白名单，可能同时影响账户、商城或游戏，不能按类别精确区分；请审阅。';
   }),
   ]),E('div',{'class':'cbi-section'},[E('h3',{},['预览与确认']),
   button('预览',function(){var r=request();preview(JSON.stringify(r)).then(function(x){saved=x.ok&&!x.readonly?r:null;report(x);});}), ' ',
   button('确认并启用 DNS-only 试行规则',function(){if(!writable||busy)return;if(strategy.value==='dns'){msg.textContent='新规则请在上方平台表中应用。';return;}if(strategy.value!=='dns'){msg.textContent='严格 MAC 或 DAE 模式仅可预览／导出';return;}if(!saved||JSON.stringify(saved)!==JSON.stringify(request())){msg.textContent='请先预览当前选择。';return;}if(!confirm('确认影响所有使用本机 DNS 的局域网客户端？可能短暂重启 DNS。 / Confirm all local DNS clients; DNS may restart.'))return;saved.confirmed=true;apply(JSON.stringify(saved)).then(function(x){saved=null;report(x);if(x.ok)refresh();});}), ' ',
   button('撤销当前规则',function(){if(writable&&!busy&&confirm('撤销仅游戏设备屏蔽的当前试行规则？'))rollback().then(function(x){report(x);if(x.ok)refresh();});}), ' ',
   button('刷新状态及计数',refresh),msg,candidates,details, E('h3',{},['DAE 规则导出']), E('p',{},['预览后复制到您现有 DAE routing{}，放在通用 direct 和 fallback 前。不会自动写入 DAE 配置；已绑定 PPE/无法识别域名的流量可能绕过。']),daeExport,button('复制 DAE 规则',function(){if(daeExport.value){daeExport.select();if(navigator.clipboard)navigator.clipboard.writeText(daeExport.value).catch(function(){});}})])
  ]);
 },
 handleSaveApply:null,handleSave:null,handleReset:null
});
