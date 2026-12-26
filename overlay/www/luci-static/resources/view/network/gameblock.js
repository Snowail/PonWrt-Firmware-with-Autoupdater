// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
var status=rpc.declare({object:'ponwrt.gameblock',method:'status',expect:{'':{}}});
var preview=rpc.declare({object:'ponwrt.gameblock',method:'preview',params:['request'],expect:{'':{}}});
var apply=rpc.declare({object:'ponwrt.gameblock',method:'apply',params:['request'],expect:{'':{}}});
var rollback=rpc.declare({object:'ponwrt.gameblock',method:'rollback',expect:{'':{}}});
return view.extend({
 load:status,
 render:function(s){
  var select=E('select'), strategy=E('select'), whole=E('input',{type:'checkbox'}), mode=E('select'), macs=E('textarea',{rows:3,placeholder:'每行一个直接连接 LAN 的 MAC 地址'}), domains=E('textarea',{rows:5,placeholder:'每行一个经验证的完整域名'}), details=E('pre',{'style':'white-space:pre-wrap;overflow-wrap:anywhere'}), msg=E('p',{'role':'status'}), candidates=E('div'), daeExport=E('textarea',{readonly:true,rows:8,style:'width:100%'}), saved=null;
  [['dns','DNS-only（全本地 DNS 客户端，可与 PPE 共存）'],['nft','按设备 MAC 严格转发（仅规则预览）'],['dae','DAE 按设备域名规则（仅导出）']].forEach(function(x){strategy.appendChild(E('option',{value:x[0]},[x[1]]));});strategy.value='dns';
  ['Switch','PlayStation','Xbox','Steam','Epic','Custom'].forEach(function(x){select.appendChild(E('option',{value:x},[x]));});
  [['update','更新'],['store','商店'],['online','游戏联网'],['all','全部路由联网（不含本地 LAN）']].forEach(function(x){mode.appendChild(E('option',{value:x[0]},[x[1]]));});
  function button(label,fn){var b=E('button',{type:'button','class':'btn cbi-button'},[label]);b.addEventListener('click',fn);return b;}
  function request(){return {profile:select.value,mode:mode.value,strategy:strategy.value,whole_lan:whole.checked===true,macs:strategy.value==='dns'?[]:macs.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean),domains:mode.value==='all'?[]:domains.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)};}
  function report(x){daeExport.value=x.policy&&x.policy.dae||'';msg.textContent=x.ok===false?x.error:(x.reason||x.warning||(x.active?'已启动试行规则':'当前未启用'));candidates.textContent='当前 br-lan 邻居：'+Object.keys(x.devices||{}).map(m=>m+' ('+x.devices[m]+')').join(' · ');details.textContent=x.policy?JSON.stringify(x.policy,null,2)+(x.counters?'\n'+x.counters:''):'';}
  function refresh(){status().then(report);}
  [select,strategy,whole,mode,macs,domains].forEach(function(x){x.addEventListener('input',function(){saved=null;});});
  function sync(){macs.disabled=strategy.value==='dns';whole.disabled=strategy.value!=='dns';domains.disabled=mode.value==='all';}strategy.addEventListener('change',sync);mode.addEventListener('change',sync);sync();
  report(s||{});
  return E('div',{'class':'cbi-map'},[
   E('h2',{},['游戏机屏蔽']),
   E('p',{},['仅用于自己管理的 LAN。默认关闭。DNS-only 可配合 PPE，但仅影响通过本机 DNS 进行的新解析，必须明确同意所有本地 DNS 客户端；不能阻断直连 IP、既有缓存/连接或 DoH/DoT。严格 MAC 模式控制 IPv4 和 IPv6 转发，不修改其他设备的 DNS。游戏平台标签仅用于分类，更新、商店和联网域名必须由您核实后填写，不承诺完全屏蔽。域名动态变化、共享 CDN、DNS 缓存、DoH/DoT、代理或卸载可导致失效。']),
   E('p',{},['全联网模式阻止指定设备从 br-lan 向其他接口路由转发（包含跨 VLAN），不阻止同 LAN 访问。严格模式仅供规则预览，未通过实际 PPE 设备流量测试前不会执行；DNS-only 可继续使用 PPE，但 DAE 或透明代理运行时拒绝启动。本试行策略重启失效。']),
   E('label',{},['匹配方式']),strategy,E('br'),E('label',{},[whole,' 明确同意影响所有使用本机 DNS 的局域网客户端（非按 MAC；包括使用此 DNS 的其他局域网段）']),E('br'),
   E('label',{},['游戏平台']),select,E('br'),
   E('label',{},['屏蔽范围']),mode,E('br'),
   E('label',{},['设备 MAC']),macs,E('br'),
   E('label',{},['自定义域名']),domains,E('br'),
   E('p',{},['参考官方网络文档：']),
   E('a',{href:'https://help.steampowered.com/zh-cn/faqs/view/2EA8-4D75-DA21-31EB',target:'_blank',rel:'noopener noreferrer'},['Steam']), ' · ',
   E('a',{href:'https://www.epicgames.com/help/c-36624475/a15422130',target:'_blank',rel:'noopener noreferrer'},['Epic Games']),
   E('p',{},['仅引用服务连接资料，不自动导入整域或共享 CDN。DNS 域名模式可能需要短时重启 dnsmasq。']),
   button('填入 Steam 官方连接域名候选',function(){
    select.value='Steam';domains.value='steamcontent.com';saved=null;
    msg.textContent='来自 Steam 官方网络连接要求；并非唯一更新域名，请核对用途。';
   }), ' ',
   button('填入 Epic 官方连接域名候选',function(){
    select.value='Epic';domains.value=['account-public-service-prod03.ol.epicgames.com','launcherwaitingroom-public-service-prod06.ol.epicgames.com','launcher-public-service-prod06.ol.epicgames.com','www.epicgames.com','launcher-website-prod07.ol.epicgames.com','tracking.epicgames.com'].join('\n');saved=null;
    msg.textContent='来自 Epic 官方连接白名单，可能同时影响账户、商城或游戏，不能按类别精确区分；请审阅。';
   }),
   button('预览',function(){var r=request();preview(JSON.stringify(r)).then(function(x){saved=x.ok&&!x.readonly?r:null;report(x);});}), ' ',
   button('确认并启用 DNS-only 试行规则',function(){if(strategy.value!=='dns'){msg.textContent='严格 MAC 或 DAE 模式仅可预览／导出';return;}if(!saved||JSON.stringify(saved)!==JSON.stringify(request())){msg.textContent='请先预览当前选择。';return;}if(!confirm('确认启用目标设备屏蔽？域名模式会短暂重启 DNS。'))return;saved.confirmed=true;apply(JSON.stringify(saved)).then(function(x){saved=null;report(x);if(x.ok)refresh();});}), ' ',
   button('撤销当前规则',function(){if(confirm('撤销仅游戏设备屏蔽的当前试行规则？'))rollback().then(function(x){report(x);if(x.ok)refresh();});}), ' ',
   button('刷新状态及计数',refresh),msg,candidates,details, E('h3',{},['DAE 规则导出']), E('p',{},['预览后复制到您现有 DAE routing{}，放在通用 direct 和 fallback 前。不会自动写入 DAE 配置；已绑定 PPE/无法识别域名的流量可能绕过。']),daeExport,button('复制 DAE 规则',function(){if(daeExport.value){daeExport.select();if(navigator.clipboard)navigator.clipboard.writeText(daeExport.value).catch(function(){});}})
  ]);
 },
 handleSaveApply:null,handleSave:null,handleReset:null
});
