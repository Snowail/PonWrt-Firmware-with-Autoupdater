'use strict';
'require view';
'require fs';
'require rpc';
'require poll';
'require uci';
'require dom';
'require ponwrt.page as page';
'require ponwrt.network-page as net';

const tr=net.tr;
const setup=rpc.declare({object:'ponwrt.setup',method:'status',expect:{'':{}}});
const board=rpc.declare({object:'system',method:'board',expect:{'':{}}});
const modeLabels={'gpon':'GPON','xgpon':'XG-PON','xgspon':'XGS-PON','epon-1g':'EPON 1G/1G','epon-10g-1g':'10G-EPON 10G/1G','epon-10g-10g':'10G-EPON 10G/10G','none':tr('未启用','Not active')};
const lifecycle={'stopped':tr('已停止','Stopped'),'wait-optical-signal':tr('等待光信号','Waiting for optical signal'),'pma-configured':tr('PMA 已配置','PMA configured'),'wait-line-sync':tr('等待线路同步','Waiting for synchronization'),'protocol-activating':tr('注册中','Registering'),'operational':tr('运行中','Operational'),'error':tr('异常','Error')};
const onu={'O1':tr('O1 · 初始','O1 · Initial'),'O2_3':tr('O2–3 · 序列号','O2–3 · Serial number'),'O4':tr('O4 · 测距','O4 · Ranging'),'O5':tr('O5 · 运行','O5 · Operational'),'O7':tr('O7 · 紧急停止','O7 · Emergency stop')};
const mpcp={wait:tr('等待发现','Waiting for discovery'),registering:tr('等待 Discovery Gate','Waiting for Discovery Gate'),'register-request':tr('已发送注册申请','Registration request sent'),'register-pending':tr('等待 ACK','ACK pending'),registered:tr('已注册','Registered'),denied:tr('注册被拒绝','Registration denied')};
const sync={hunt:tr('搜寻','Hunt'),'pre-sync':tr('预同步','Pre-sync'),'in-sync':tr('已同步','Synchronized'),'re-sync':tr('重新同步','Re-synchronizing'),'not-applicable':tr('不适用','Not applicable')};
const calibration={ready:tr('驱动已加载（非原件核验）','Loaded by driver (not provenance verification)'),missing:tr('缺失','Missing'),invalid:tr('格式异常','Invalid'),'not-required':tr('不需要','Not required'),unknown:tr('未知','Unknown')};
const auth={'not-requested':tr('OLT 未请求认证','OLT did not request authentication'),pending:tr('等待','Pending'),'not-reported':tr('未报告','Not reported'),'not-authenticated':tr('未认证','Not authenticated'),accepted:tr('已接受','Accepted'),'loid-not-found':tr('LOID 不存在','LOID not found'),'password-mismatch':tr('密码不匹配','Password mismatch'),'loid-conflict':tr('LOID 冲突','LOID conflict'),'reserved-status':tr('保留状态','Reserved state')};
function safeName(s){return typeof s==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,31}$/.test(s);}
function safe(data){return data&&typeof data==='object'&&!Array.isArray(data)?data:{};}
function yes(x){return x===true||x===1||x==='1'?tr('是','Yes'):x===false||x===0||x==='0'?tr('否','No'):'—';}
function measure(data,k,u){if(data.error||data[k]===null||data[k]===undefined||!Number.isFinite(Number(data[k])))return '—';return Number(data[k]).toFixed(2)+' '+u;}
function list(v){return Array.isArray(v)&&v.length?v.join(', '):'—';}
function status(section,path,args,check){if(args.some(x=>!safeName(x)&&!['--device','--json','--line'].includes(x))||!safeName(path==='/usr/sbin/ponctl'?args[1]:args[2]))return Promise.resolve({section,error:true});return fs.exec_direct(path,args).then(out=>{const data=JSON.parse(out);if(!check(data))throw Error('schema');return{section,data};}).catch(()=>({section,error:true}));}
function fetchStatus(){
 const lines=uci.sections('pon','xpon'),configured=Object.fromEntries(lines.map(s=>[s['.name'],s.mode||'']));
 return Promise.all([Promise.all(lines.map(s=>status(s,'/usr/sbin/ponctl',['--device',s.device||'','status','--json'],d=>d.schema_version===1&&d.line))),Promise.all(uci.sections('pon','omci').filter(s=>!(configured[s.line]||'').startsWith('epon-')).map(s=>status(s,'/usr/bin/pondctl',['status','--line',s.line||''],d=>d&&typeof d==='object'))),Promise.all(uci.sections('pon','oam').filter(s=>(configured[s.line]||'').startsWith('epon-')).map(s=>status(s,'/usr/bin/pondctl',['status','--line',s.line||''],d=>d&&typeof d==='object')))]);
}
function details(title,key,items){return E('details',{class:'pg-guidance','data-pon-detail':key},[E('summary',{},title),net.facts(items)]);}
function lineCard(it,wanBinding){const d=safe(it.data),l=safe(d.line),f=safe(d.frontend),reg=safe(d.registration),dp=safe(d.datapath),cnt=safe(d.counters);const configured=l.configured_mode||it.section.mode||'', active=l.active_mode==='none'?'':l.active_mode||'', mode=active||configured,epon=mode.startsWith('epon-'),registered=epon?reg.mpcp_state==='registered':reg.onu_state==='O5';
 const state=it.error?tr('读取失败','Read failed'):epon?mpcp[reg.mpcp_state]||reg.mpcp_state||'—':onu[reg.onu_state]||reg.onu_state||'—';
 const title=(it.section.device||it.section['.name']||'PON');const metrics=net.summary([['fiber',tr('光纤注册','Registration'),state,registered?tr('运营商已注册','Registered with OLT'):tr('注册状态','Registration state'),registered?'ok':it.error?'warn':'neutral'],['activity',tr('接收光功率','Receive optical power'),measure(f,'rx_power_dbm','dBm')],['activity',tr('发送光功率','Transmit optical power'),measure(f,'tx_power_dbm','dBm')]]);
 const main=net.facts([[tr('光路状态','Optical line'),net.badge(it.error?tr('读取失败','Read failed'):lifecycle[l.lifecycle]||l.lifecycle,registered?'ok':'')],[tr('当前 / 配置制式','Active / configured mode'),(modeLabels[active]||active||'—')+' / '+(modeLabels[configured]||configured||'—')],[tr('配置状态','Configuration state'),!active?tr('线路未启动','Line stopped'):l.mode_pending?tr('重启接口后生效','Applies after interface restart'):tr('已应用','Applied')],[tr('物理光口','Physical optical port'),title],[tr('实际接入设备','Configured WAN device'),title==='pon0'&&wanBinding&&wanBinding!=='unknown'?wanBinding:'—'],[tr('光信号','Optical signal'),yes(l.optical_signal)],[tr('光模块温度','Optical temperature'),measure(f,'temperature_celsius','°C')],[tr('校准数据','Calibration'),calibration[f.calibration]||'—']]);
 const fields=epon?[[tr('PCS 同步','PCS sync'),yes(l.pcs_sync)],[tr('LLID0','LLID0'),reg.llid_valid===true?reg.llid:'—']]:[[tr('PHY 就绪','PHY ready'),yes(l.phy_ready)],[mode==='gpon'?tr('GTC 状态','GTC state'):tr('XGTC 状态','XGTC state'),sync[l.xgtc_sync]||l.xgtc_sync],[tr('ONU-ID','ONU-ID'),reg.onu_id_valid===true?reg.onu_id:'—'],[tr('业务就绪','Service ready'),yes(dp.service_ready)]];
 fields.push([tr('数据通路配置','Data path configured'),yes(dp.data_path_configured)],[tr('上行突发 TX 就绪','Upstream burst TX ready'),yes(reg.upstream_tx_armed)],[tr('最近启动错误','Last start error'),l.last_start_error],[tr('TX gate','TX gate'),yes(f.tx_gate_enabled)]);
 if(epon)fields.push([tr('PCS 配置','PCS profile'),l.pcs_profile_valid?l.pcs_profile:'—']);
 const counterLabels={rx_start_count:tr('接收启动计数','Receiver activations'),sync_losses:tr('同步丢失','Synchronization losses'),recoveries:tr('恢复次数','Recovery attempts'),full_reinitializations:tr('PMA 完全重新初始化','PMA full reinitializations'),discovery_gates:'Discovery Gates',register_requests:'Register requests',register_messages:'Register messages',register_acks:'Register ACKs',register_nacks:'Register NACKs',mpcp_timeouts:'MPCP timeouts',mac_errors:'MAC errors',xgtc_rx:'Downstream transport frames',ploamd_rx:'PLOAMd',xgem_rx:'Downstream GEM',upstream_bursts_tx:'Upstream bursts',ploamu_tx:'PLOAMu',xgem_tx:'Upstream GEM'};
 for(const key of Object.keys(counterLabels))if(Object.prototype.hasOwnProperty.call(cnt,key))fields.push([counterLabels[key],cnt[key]]);
 return E('div',{class:'pg-network-line'},[metrics,net.section('fiber',tr('光纤状态','Optical status')+' · '+title,null,[main,details(tr('详细线路与计数器','Line details and counters'),title,fields)])]);}
function protoCard(it,epon){const d=safe(it.data),s=it.section||{}; const fields=[[tr('通道在线','Channel online'),yes(d.channel_available)],[tr('本地 LOID 已配置','Local LOID configured'),yes(d.loid_configured)],[tr('LOID 认证','LOID authentication'),auth[d.authentication_meaning||d.authentication_status]||d.authentication_meaning||d.authentication_status]];
 if(epon) fields.push([tr('IEEE OAM 发现','IEEE OAM discovery'),yes(d.ieee_discovery_completed)],[tr('配置协议','Configured profile'),d.operator],[tr('CTC 发现状态','CTC discovery'),d.ctc_discovery_state],[tr('CTC 协商版本','CTC version'),d.ctc_version],[tr('CTC VLAN 模式','CTC VLAN mode'),d.vlan_mode],[tr('CTC VLAN','CTC VLAN IDs'),list(d.vlan_ids)]);
 else fields.push(['OLT Vendor ID',d.olt_vendor_id],['OLT Equipment ID',d.olt_equipment_id],['OLT Version',d.olt_version],[tr('数据通路','Data path'),d.backend_state],['Alloc-ID',d.active_alloc_id],['GEM-ID',d.active_gem_id],['OMCI VLAN',d.data_path_all_vlans===true?tr('透明传输','Transparent'):list(d.vlan_ids)],[tr('组播 VLAN','Multicast VLAN'),list(d.multicast_vlan_ids)],[tr('IGMP 上行 VLAN','IGMP upstream VLAN'),list(d.igmp_upstream_vlan_ids)],[tr('IGMP 上行标记','IGMP upstream tag control'),list(d.igmp_upstream_tag_controls)],[tr('广播密钥索引','Broadcast key indexes'),d.enhanced_security?list(d.broadcast_key_indexes):tr('增强安全未启用','Enhanced security disabled')]);
 fields.push([tr('接收消息','Received messages'),d.rx_messages],[tr('解析错误','Parse errors'),d.parse_errors]);return net.section('terminal',(epon?'EPON OAM':'OMCI')+' · '+(s.device||s['.name']||''),null,[it.error?E('p',{},tr('读取失败','Read failed')):net.facts(fields)]);}
return view.extend({handleSave:null,handleSaveApply:null,handleReset:null,
 load(){return Promise.all([uci.load('pon').then(fetchStatus),setup().catch(()=>({})),board().catch(()=>({}))]);},
 render([initial,identity,device]){const content=E('div'),stamp=E('span',{class:'pg-muted','aria-live':'polite'});let pending=false;
  const draw=d=>{const opened=new Set(Array.from(content.querySelectorAll('details[open]')).map(n=>n.dataset.ponDetail));const rows=d[0].map(x=>lineCard(x,identity?.wan?.device));if(!rows.length)rows.push(net.section('fiber',tr('未配置 PON 线路','No PON line configured'),null,[E('p',{},tr('请核对板型与配置向导。','Check your board and setup wizard.'))]));if(page.isPro()){
   const active=Object.fromEntries(d[0].map(x=>[x.section['.name'],x.data?.line?.active_mode&&x.data.line.active_mode!=='none'?x.data.line.active_mode:x.data?.line?.configured_mode||x.section.mode||'']));
   rows.push(...d[1].filter(x=>!String(active[x.section.line]||'').startsWith('epon-')).map(x=>protoCard(x,false)),...d[2].filter(x=>String(active[x.section.line]||'').startsWith('epon-')).map(x=>protoCard(x,true)));
  }dom.content(content,rows);content.querySelectorAll('details').forEach(n=>n.open=opened.has(n.dataset.ponDetail));stamp.textContent=new Date().toLocaleTimeString();};
  const refresh=()=>{if(pending)return Promise.resolve();pending=true;return Promise.all([fetchStatus(),setup().catch(()=>identity)]).then(([v,info])=>{identity=info||{};draw(v);}).finally(()=>pending=false);};
  const reload=net.button(tr('重新检测','Refresh status'),refresh);draw(initial);poll.add(refresh,5);
  return E('div',{class:'pg-network-page'},[net.styles(),page.header(tr('光纤状态','Optical status'),tr('先查看光路和运营商注册，再定位上网问题。','Check the optical path and OLT registration before troubleshooting internet access.'),[reload]),content,net.section('chip',tr('设备身份','Device identity'),tr('当前设备检测信息。原机校准请在「校准与身份恢复」中核对。','Device information as currently detected. Review original-device calibration in Calibration and identity recovery.'),[net.facts([[tr('设备型号','Device model'),device?.model],[tr('机型标识','Board profile'),identity?.profile||device?.board_name],[tr('处理器','SoC'),identity?.soc],[tr('当前固件','Current firmware'),device?.release?.description||device?.release?.version]])]),stamp]);
 }
});
