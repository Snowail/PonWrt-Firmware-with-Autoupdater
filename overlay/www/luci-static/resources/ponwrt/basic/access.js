'use strict';
'require baseclass';
'require dom';
'require rpc';
'require poll';
'require ponwrt.network-page as net';
'require ponwrt.basic.wan as wan';
'require ponwrt.basic.registration as registration';
'require ponwrt.basic.bridge as bridge';
'require ponwrt.basic.config as cfg';
const tr=net.tr;
const dial=rpc.declare({object:'ponwrt.wanvlan',method:'dial_status',expect:{'':{}}});
function describe(s){
 const p=s?.proto==='pppoe',names={
  up:[p?tr('拨号成功','Dial connected'):tr('已连接','Connected'),'ok'],
  pending:[p?tr('正在拨号','Dialing'):tr('正在获取地址','Obtaining address'),'neutral'],
  failed:[p?tr('拨号失败','Dial failed'):tr('连接失败','Connection failed'),'warn'],
  unavailable:[tr('上游设备未就绪','Uplink unavailable'),'warn'],
  down:[tr('尚未连接','Not connected'),'neutral'],
  stopped:[tr('已停止','Stopped'),'neutral'],
  bridge:[tr('透明桥接','Transparent bridge'),'neutral'],
  custom:[tr('自定义接入','Custom access'),'neutral'],
  unknown:[tr('状态暂不可用','Status unavailable'),'neutral']
 };
 const [label,tone]=names[s?.state]||names.unknown;
 let hint='';
 if(s?.state==='bridge')hint=tr('由下级路由器拨号或获取地址。','The downstream router dials or obtains an address.');
 else if(s?.state==='unavailable')hint=tr('检查光纤状态及上网 VLAN。','Check optical status and internet VLAN.');
 else if(s?.state==='down')hint=tr('等待连接，或检查光纤状态与上网设置。','Wait for connection or check optical status and access settings.');
 else if(s?.state==='failed'){
  const hints={
   AUTH_TOPEER_FAILED:tr('运营商认证失败，请检查宽带账号、密码及账号状态。','ISP authentication failed. Check account, password and account status.'),
   PEER_AUTH_FAILED:tr('对端身份认证失败，请检查运营商认证设置。','Peer authentication failed. Review ISP authentication settings.'),
   CONNECT_FAILED:tr('连接阶段失败，请检查光纤、VLAN 和运营商接入服务。','Connection setup failed. Check optical link, VLAN and ISP access service.'),
   NEGOTIATION_FAILED:tr('PPP 协商失败，请检查接入参数或联系运营商。','PPP negotiation failed. Check access settings or contact the ISP.'),
   NO_DEVICE:tr('上游设备未找到，请检查上网线路及 VLAN。','Uplink device missing. Check the internet line and VLAN.'),
   DEVICE_CLAIM_FAILED:tr('接口设备无法启用，请检查接口配置。','Unable to activate the uplink device. Review interface settings.'),
   OPTION_ERROR:tr('拨号参数有误，请核对宽带设置。','Invalid PPP options. Review broadband settings.'),
   PEER_DEAD:tr('运营商对端未响应，请检查光纤及线路。','ISP peer did not respond. Check the optical link and line.'),
   HANGUP:tr('连接已断开，请检查线路并等待重连。','Connection dropped. Check the line and wait for reconnect.'),
   INVALID_ADDRESS:tr('地址配置无效，请核对协议设置。','Invalid address settings. Review protocol configuration.'),
   INVALID_GATEWAY:tr('网关配置无效，请核对协议设置。','Invalid gateway settings. Review protocol configuration.')
  };
  hint=hints[s.code]||tr('请检查上网设置，或打开连接诊断进一步排查。','Review access settings or open Connection diagnostics.');
 }
 return {label,tone,hint,code:s?.state==='failed'&&typeof s.code==='string'&&/^[A-Z_]{1,32}$/.test(s.code)?s.code:'',number:Number.isInteger(s?.exit_code)?s.exit_code:null};
}
function dialIndicator(){
 const node=E('div',{class:'pg-wan-dial','role':'status','aria-live':'polite','aria-atomic':'true'});let previous='',mounted=false;
 function show(s){const v=describe(s),key=JSON.stringify(v);if(key===previous)return;previous=key;dom.content(node,[E('div',{class:'pg-wan-dial-head'},[net.icon('network'),E('strong',{},tr('上网连接状态','Internet connection status')),net.badge(v.label,v.tone)]),v.code?E('div',{class:'pg-wan-dial-code'},[E('small',{},tr('最近错误','Last error')),E('code',{},(v.number==null?'':v.number+' · ')+v.code)]):null,v.hint?E('small',{class:'pg-muted pg-wan-dial-hint'},v.hint):null]);}
 function update(){if(!node.isConnected){if(mounted)poll.remove(update);return;}mounted=true;if(document.hidden)return;return dial().then(show,()=>show(null));}
 show(null);poll.add(update,3);
 // Immediate read after attachment; polling stops when leaving the page.
 window.setTimeout(update,0);return node;
}
const load=()=>Promise.all([wan.load().catch(()=>({ok:false})),bridge.load()]);
return baseclass.extend({load,render(initial,opts={}){
 const root=E('div',{class:'pg-basic-access'}),selector=E('div',{class:'pg-access-modes'}),content=E('div');let data=initial,busy=false,mode='route';
 const buttons=[],registrationPanel=opts.inlineRegistration?registration.render(null):null;
 function disabled(){buttons.forEach((b,i)=>b.disabled=busy||i===0&&data?.[1]?.mode==='bridge');opts.onBusy?.(busy);}
 function way(m){if(busy||mode===m||m==='route'&&data?.[1]?.mode==='bridge')return;mode=m;opts.onResult?.({kind:'draft'});draw();}
 function btn(m,icon,title,caption){const b=E('button',{type:'button',class:'pg-access-mode',click:()=>way(m)},[net.icon(icon),E('div',{},[E('strong',{},title),E('small',{},caption)])]);buttons.push(b);return b;}
 const route=btn('route','router',tr('路由模式','Router mode'),tr('本机拨号 / DHCP，管理内网','Router handles PPPoE/DHCP and LAN')),
  b=btn('bridge','route',tr('透明桥接','Transparent bridge'),tr('专用 LAN 口透传给下级路由器','Dedicated LAN port to downstream router'));
 selector.append(route,b);
 function draw(){route.classList.toggle('active',mode==='route');b.classList.toggle('active',mode==='bridge');route.setAttribute('aria-pressed',String(mode==='route'));b.setAttribute('aria-pressed',String(mode==='bridge'));
  const m=mode,module=m==='route'?wan:bridge,childopts={...opts,registrationPanel:m==='route'?registrationPanel:null,onBusy(v){if(mode!==m)return;busy=!!v;disabled();},onResult(e){if(mode===m)opts.onResult?.(e);},onState(x){if(mode!==m)return;data=data||[null,null];if(m==='bridge'){if(data[1]?.mode!==x?.mode)data[0]=null;data[1]=x;}else data[0]=x;disabled();}};
  if(m==='bridge')registrationPanel?.restoreOpticalControl();
  dom.content(content,[m==='bridge'?registrationPanel:null,module.render(data?.[mode==='route'?0:1]||null,childopts)].filter(Boolean));disabled();
 }
 async function refresh(){if(busy)return;busy=true;disabled();try{data=await load();mode=data?.[1]?.mode==='bridge'?'bridge':'route';draw();}catch(e){draw();}finally{busy=false;disabled();}}
 root.append(selector,dialIndicator(),content);
 if(initial){mode=data[1]?.mode==='bridge'?'bridge':'route';draw();}else void refresh();
 return root;
}});
