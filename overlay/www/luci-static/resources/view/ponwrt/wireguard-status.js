'use strict';
'require view';
'require rpc';
'require poll';
'require ui';
'require ponwrt.page as page';
'require ponwrt.icons as icons';
'require ponwrt.controls as controls';

const wg=rpc.declare({object:'luci.wireguard',method:'getWgInstances',reject:true});
const net=rpc.declare({object:'network.interface',method:'dump',expect:{interface:[]},reject:true});
const devices=rpc.declare({object:'luci-rpc',method:'getNetworkDevices',expect:{'':{}},reject:true});
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const zh=/^zh/i.test(document.documentElement.lang||'');
const tr=(a,b)=>zh?a:_(b);
const txt=v=>document.createTextNode(String(v??'—'));
const el=(tag,attrs,...children)=>E(tag,attrs,children);
const n=v=>{const x=Number(v);return Number.isFinite(x)&&x>=0?x:0;};
const valid=v=>typeof v==='string'&&v!==''&&v!=='(none)'&&v!=='off';
function bytes(v){let x=n(v),i=0;const unit=['B','KiB','MiB','GiB','TiB'];while(x>=1024&&i<unit.length-1){x/=1024;i++;}return (i===0?Math.round(x):x.toFixed(x>=100?0:1))+' '+unit[i];}
const rate=v=>v==null?'—':bytes(v)+'/s';
function age(s){const t=n(s);if(!t)return tr('未连接','Never connected');const d=Math.max(0,Math.floor(Date.now()/1000-t));return d<60?d+tr(' 秒前','s ago'):d<3600?Math.floor(d/60)+tr(' 分钟前','m ago'):d<86400?Math.floor(d/3600)+tr(' 小时前','h ago'):Math.floor(d/86400)+tr(' 天前','d ago');}
function uptime(s){let d=Math.floor(n(s));return Math.floor(d/3600)+'h '+Math.floor(d%3600/60)+'m';}
function handshake(p){return n(p.latest_handshake)>0&&Math.max(0,Date.now()/1000-n(p.latest_handshake))<=180;}
const badge=(label,good)=>el('span',{class:'pg-wg-badge'},el('i',{class:'pg-wg-dot'+(good?' good':'')}),txt(label));
const title=(icon,label,...after)=>el('span',{class:'pg-wg-title'},icons.node(icon),txt(label),...after);
const manageURL=()=>L.url('admin/network/network');
function manageLink(label,icon='edit',primary=false){return page.action(label,manageURL(),icon,primary);}
function metric(icon,label,value,foot){return el('div',{class:'pg-metric-tile'},icons.node(icon),el('div',{class:'pg-metric-content'},el('span',{class:'pg-metric-label'},txt(label)),el('strong',{class:'pg-metric-number'},txt(value)),el('span',{class:'pg-metric-foot'},txt(foot))));}
function shortKey(k){return valid(k)?k.length>16?k.slice(0,6)+'…'+k.slice(-6):k:'—';}
function pair(p){return {rx:n(p.transfer_rx),tx:n(p.transfer_tx)};}
function sum(peers){return peers.reduce((a,p)=>{const b=pair(p);a.rx+=b.rx;a.tx+=b.tx;return a;},{rx:0,tx:0});}
function bar(rx,tx){const total=rx+tx;return el('div',{class:'pg-wg-dualbar','aria-hidden':'true'},el('i',{class:'rx',style:'width:'+(total?100*rx/total:0)+'%'}),el('i',{class:'tx',style:'width:'+(total?100*tx/total:0)+'%'}));}
function normalized(data,interfaces,devs){
 if(!data||typeof data!=='object'||Array.isArray(data))throw Error(tr('读取 WireGuard 状态失败','Unable to read WireGuard status'));
 const result=new Map();
 for(const [key,item] of Object.entries(data)){
  if(!item||typeof item!=='object'||!Array.isArray(item.peers))continue;
  // Project only documented public/runtime fields. Private or preshared keys
  // never enter the view, saved data, markup or history.
  const name=typeof item.name==='string'&&item.name?item.name:key;
  result.set(name,{name,kernel:true,public_key:valid(item.public_key)?item.public_key:null,listen_port:n(item.listen_port),fwmark:valid(item.fwmark)?item.fwmark:null,
   peers:item.peers.filter(p=>p&&typeof p==='object').map(p=>({name:valid(p.name)?p.name:null,public_key:valid(p.public_key)?p.public_key:null,endpoint:valid(p.endpoint)?p.endpoint:null,allowed_ips:Array.isArray(p.allowed_ips)?p.allowed_ips.filter(valid):[],latest_handshake:n(p.latest_handshake),transfer_rx:n(p.transfer_rx),transfer_tx:n(p.transfer_tx),persistent_keepalive:n(p.persistent_keepalive)}))});
 }
 for(const row of Array.isArray(interfaces)?interfaces:[]){
  if(row?.proto!=='wireguard')continue;const id=row.l3_device||row.device||row.interface;if(typeof id!=='string'||!id)continue;
  const found=result.get(id)||result.get(row.interface)||{name:row.interface||id,kernel:false,peers:[],public_key:null,listen_port:0,fwmark:null};
  found.logical=String(row.interface||id);found.up=row.up===true;found.uptime=n(row.uptime);found.mtu=n(devs?.[id]?.mtu??row.mtu);
  found.addresses=[...(Array.isArray(row['ipv4-address'])?row['ipv4-address']:[]),...(Array.isArray(row['ipv6-address'])?row['ipv6-address']:[])].filter(x=>valid(x?.address)&&Number.isInteger(x.mask)).map(x=>x.address+'/'+x.mask);
  result.set(result.has(id)?id:result.has(row.interface)?row.interface:found.name,found);
 }
 return [...result.values()].sort((a,b)=>a.name.localeCompare(b.name));
}
function online(a){return a.kernel&&a.up!==false;}
async function get(){const [data,ifaces,devs]=await Promise.all([wg(),net().catch(()=>[]),devices().catch(()=>({}))]);return normalized(data,ifaces,devs);}
function copyKey(key){if(!valid(key))return;if(!navigator.clipboard?.writeText){ui.addNotification(null,el('p',{},txt(tr('请选中公钥手动复制','Select the public key to copy'))),'warning');return;}return navigator.clipboard.writeText(key).then(()=>ui.addNotification(null,el('p',{},txt(tr('已复制公钥','Public key copied'))),'info')).catch(()=>ui.addNotification(null,el('p',{},txt(tr('请选中公钥手动复制','Select the public key to copy'))),'warning'));}
function value(label,v){return el('div',{class:'pg-wg-fact'},el('small',{},txt(label)),el('strong',{},txt(v)));}
function details(iface,p,canManage){const fields=p?[[tr('节点名称','Name'),p.name||tr('未命名节点','Untitled peer')],[tr('公钥','Public key'),p.public_key||'—'],[tr('对端地址','Endpoint'),p.endpoint||'—'],[tr('允许网段','Allowed IPs'),p.allowed_ips.join(', ')||'—'],[tr('最近握手','Last handshake'),p.latest_handshake?new Date(p.latest_handshake*1000).toLocaleString()+' · '+age(p.latest_handshake):tr('未连接','Never connected')],[tr('保持连接','Keepalive'),p.persistent_keepalive?p.persistent_keepalive+' s':'—'],[tr('累计接收','Received'),bytes(p.transfer_rx)],[tr('累计发送','Sent'),bytes(p.transfer_tx)]]:[[tr('隧道名称','Tunnel'),iface.name],[tr('公钥','Public key'),iface.public_key||'—'],[tr('监听端口','Listen port'),iface.listen_port||'—'],[tr('隧道地址','Addresses'),iface.addresses?.join(', ')||'—'],[tr('MTU','MTU'),iface.mtu||'—'],[tr('防火墙标记','Firewall mark'),iface.fwmark||'—']];
 ui.showModal(p?tr('对端详情','Peer details'):tr('隧道详情','Tunnel details'),[el('div',{class:'pg-wg-details'},...fields.map(([k,v])=>value(k,v))),el('div',{class:'right'},valid((p||iface).public_key)?controls.button(tr('复制公钥','Copy public key'),{kind:'secondary',onClick:()=>copyKey((p||iface).public_key)}):null,canManage?manageLink(tr('编辑网络接口','Edit network interface')):null,controls.button(tr('关闭','Close'),{kind:'secondary',onClick:ui.hideModal}))]);
}
function chart(series,which){
 const color=which==='rx'?'rx':'tx',current=series[series.length-1]?.[which]??null,peak=series.some(v=>v[which]!=null)?Math.max(0,...series.map(v=>v[which]??0)):null,max=Math.max(1,peak??0);
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 580 94');svg.setAttribute('preserveAspectRatio','none');svg.setAttribute('class','pg-wg-spark '+color);svg.setAttribute('aria-hidden','true');
 function elem(name,attr){const k=document.createElementNS(ns,name);Object.entries(attr).forEach(([a,b])=>k.setAttribute(a,b));svg.append(k);return k;}
 [12,43,74].forEach(y=>elem('line',{x1:60,x2:575,y1:y,y2:y,class:'grid'}));
 const at=series.at(-1)?.at??performance.now();
 // Missing samples and paused intervals never imply continuous traffic.
 const segments=[];let part=[],last=null;
 for(const v of series){
  if(v[which]==null||(last!=null&&v.at-last>6000)){if(part.length)segments.push(part);part=[];}
  if(v[which]!=null){part.push([60+515*Math.max(0,Math.min(1,1-(at-v.at)/60000)),74-62*n(v[which])/max]);last=v.at;}else last=null;
 }
 if(part.length)segments.push(part);
 for(const plot of segments){const points=plot.map(p=>p.join(',')).join(' ');if(plot.length>1){elem('polygon',{points:plot[0][0]+',74 '+points+' '+plot.at(-1)[0]+',74',class:'area'});elem('polyline',{points,class:'line',fill:'none'});}else elem('circle',{cx:plot[0][0],cy:plot[0][1],r:2.5,class:'tip'});}
 if(current!=null&&segments.length){const tip=segments.at(-1).at(-1);elem('circle',{cx:tip[0],cy:tip[1],r:2.5,class:'tip'});}
 const axis=el('div',{class:'pg-wg-axis'},...['-60s','-45s','-30s','-15s',tr('现在','Now')].map(x=>el('span',{},txt(x))));
 return el('div',{class:'pg-wg-chart'},el('div',{class:'pg-wg-charthead'},el('span',{},el('i',{class:'pg-wg-dot '+color}),txt(which==='rx'?tr('下行速率 (RX)','Receive rate (RX)'):tr('上行速率 (TX)','Transmit rate (TX)'))),el('span',{},el('strong',{},txt(rate(current))),el('small',{},txt(tr('峰值 ','Peak ')+rate(peak))))),el('div',{class:'pg-wg-plot'},el('div',{class:'pg-wg-yaxis'},...([bytes(max),bytes(max/2),'0'].map(x=>el('span',{},txt(x))))),svg),axis);
}
function peerIcon(p){return p.name&&icons.infer?icons.infer(p.name)||'devices':'devices';}
function peerTable(iface,canManage){
 const headers=[tr('节点名称 / 公钥','Peer / public key'),tr('对端地址','Endpoint'),tr('允许网段','Allowed IPs'),tr('最近握手','Last handshake'),tr('接收 / 发送','Received / sent'),tr('操作','Actions')];
 const rows=iface.peers.map(p=>{const r=pair(p);return el('tr',{},el('td',{},el('div',{class:'pg-wg-peer'},icons.node(peerIcon(p)),el('div',{},el('strong',{},txt(p.name||tr('未命名节点','Untitled peer')),el('i',{class:'pg-wg-dot'+(handshake(p)?' good':'')})),el('small',{},txt(shortKey(p.public_key))))),),el('td',{},txt(p.endpoint||'—')),el('td',{},txt(p.allowed_ips.join(', ')||'—')),el('td',{},badge(age(p.latest_handshake),handshake(p)),el('small',{class:'pg-wg-keep'},txt(tr('保持连接 ','Keepalive ')+(p.persistent_keepalive?p.persistent_keepalive+'s':'—')))),el('td',{},el('div',{class:'pg-wg-pair'},el('span',{},txt('↓ '+bytes(r.rx))),el('span',{},txt('↑ '+bytes(r.tx)))),bar(r.rx,r.tx)),el('td',{},controls.button(tr('详情','Details'),{kind:'secondary',onClick:()=>details(iface,p,canManage)})));});
 return el('div',{class:'pg-wg-table-scroll'},el('table',{class:'table pg-wg-table'},el('thead',{},el('tr',{},...headers.map(h=>el('th',{scope:'col'},txt(h))))),el('tbody',{},...(rows.length?rows:[el('tr',{},el('td',{colspan:'6',class:'pg-wg-empty'},txt(tr('暂无对端节点','No peers configured'))))]))));
}
function interfaceCard(iface,canManage){const totals=sum(iface.peers),total=totals.rx+totals.tx;
 const label=title('shield',tr('隧道接口','Tunnel interface'),el('code',{class:'pg-wg-ifname'},txt(iface.name)),badge(online(iface)?tr('在线','Online'):tr('停用','Offline'),online(iface)),iface.uptime?el('small',{},txt(tr('接口运行 ','Uptime ')+uptime(iface.uptime))):null);
 const pub=el('input',{type:'text',readonly:'readonly','aria-label':tr('本机公钥','Public key'),value:iface.public_key||'—'});pub.addEventListener('focus',()=>pub.select());
 const info=el('div',{class:'pg-wg-interface-grid'},el('div',{class:'pg-wg-panel'},el('label',{},txt(tr('本机公钥','Public key'))),el('div',{class:'pg-wg-keyrow'},pub,valid(iface.public_key)?controls.button(tr('复制','Copy'),{kind:'secondary',onClick:()=>copyKey(iface.public_key)}):null,controls.button(tr('详情','Details'),{kind:'secondary',onClick:()=>details(iface,null,canManage)})),el('div',{class:'pg-wg-facts'},value(tr('监听端口','Listen port'),iface.listen_port||'—'),value(tr('隧道地址','Tunnel addresses'),iface.addresses?.join(' · ')||'—'),value('MTU',iface.mtu||'—'))),el('div',{class:'pg-wg-panel'},el('small',{},txt(tr('接口流量分布','Interface traffic distribution'))),el('div',{class:'pg-wg-distribution'},value(tr('↓ 接收','↓ Received'),bytes(totals.rx)),value(tr('↑ 发送','↑ Sent'),bytes(totals.tx))),bar(totals.rx,totals.tx),el('div',{class:'pg-wg-pair pg-wg-percent'},el('span',{},txt('↓ '+(total?Math.round(100*totals.rx/total):0)+'%')),el('span',{},txt((total?Math.round(100*totals.tx/total):0)+'% ↑')))));
 return [page.card(label,null,info,canManage?[manageLink(tr('接口设置','Interface settings'))]:[]),page.card(title('devices',tr('对端节点','Peers'),el('small',{},txt(iface.peers.length+tr(' 个',' peers')))),null,peerTable(iface,canManage),canManage?[manageLink(tr('管理对端','Manage peers'),'edit')]:[])];
}
return view.extend({
 async load(){const [state,canManage]=await Promise.all([get().then(ifaces=>({ifaces})).catch(error=>({ifaces:[],error})),access('uci','network','write').catch(()=>false)]);return {...state,canManage:canManage===true&&L.hasViewPermission()===true};},
 render(d){
  let ifaces=d.ifaces||[],previous=null,busy=false,mounted=false,error=d.error||null;
  const history=[],body=el('div',{class:'pg-wg-body'}),state=el('span'),notice=el('p',{class:'pg-wg-notice',role:'status'}),totals=el('div',{class:'pg-home-metrics pg-metrics-group pg-wg-metrics'}),graphs=el('div',{class:'pg-wg-charts'}),interfaces=el('div',{class:'pg-wg-interfaces'});
  const snapshot=()=>{const map=new Map();for(const iface of ifaces)for(const p of iface.peers)if(valid(p.public_key))map.set(iface.name+'|'+p.public_key,pair(p));return {at:performance.now(),map};};
  function remember(at,rx,tx){history.push({at,rx,tx});while(history.length>1&&history[0].at<at-60000)history.shift();}
  function sample(){const current=snapshot();let rx=null,tx=null;if(previous){const dt=(current.at-previous.at)/1000;if(dt<.25)return;if(dt<15){rx=0;tx=0;for(const [key,p] of current.map){const old=previous.map.get(key);if(old&&p.rx>=old.rx&&p.tx>=old.tx){rx+=(p.rx-old.rx)/dt;tx+=(p.tx-old.tx)/dt;}}}}remember(current.at,rx,tx);previous=current;}
  function draw(){
   const onlineCount=ifaces.filter(online).length,peers=ifaces.flatMap(a=>a.peers),live=peers.filter(handshake).length,total=sum(peers),current=history.at(-1)||{};
   state.replaceChildren(badge(error?tr('读取失败','Read error'):onlineCount?tr('运行中','Running'):tr('未运行','Not running'),!error&&onlineCount>0));
   totals.replaceChildren(metric('shield',tr('隧道在线','Online tunnels'),error?'—':onlineCount+' / '+ifaces.length,ifaces.filter(online).map(a=>a.name+(a.listen_port?' · UDP '+a.listen_port:'')).join(', ')||tr('暂无隧道','No tunnels')),metric('devices',tr('活跃对端','Active peers'),error?'—':live+' / '+peers.length,tr('最近 3 分钟有握手','Handshake in last 3 min')),metric('download',tr('累计接收','Total received'),error?'—':bytes(total.rx),tr('当前 ','Now ')+rate(current.rx)),metric('activity',tr('累计发送','Total sent'),error?'—':bytes(total.tx),tr('当前 ','Now ')+rate(current.tx)));
   graphs.replaceChildren(chart(history,'rx'),chart(history,'tx'));
   if(error||!interfaces.contains(document.activeElement)||document.activeElement.tagName!=='INPUT')interfaces.replaceChildren(...(ifaces.length?ifaces.flatMap(a=>interfaceCard(a,d.canManage)):[page.card(title('shield',tr('隧道接口','Tunnel interfaces')),null,el('div',{class:'pg-wg-emptystate'},icons.node('shield'),el('strong',{},txt(error?tr('无法读取隧道状态','Unable to read tunnel status'):tr('尚未配置 WireGuard 隧道','No WireGuard tunnels configured'))),el('p',{},txt(error?tr('重新读取以查看最新状态。','Refresh to view the latest status.'):tr('在网络接口中创建 WireGuard 隧道，即可在这里查看状态和流量。','Create a WireGuard interface to view its status and traffic.'))),d.canManage?manageLink(tr('网络接口','Network interfaces'),'plus',true):null))]));
   notice.textContent=error?tr('读取失败，请重新读取。','Read failed; refresh to retry.'):'';
  }
  async function refresh(){if(busy)return;busy=true;try{ifaces=await get();error=null;sample();}catch(e){error=e;ifaces=[];previous=null;remember(performance.now(),null,null);}finally{busy=false;draw();}}
  if(!error)sample();draw();
  body.append(totals,page.card(title('activity',tr('实时双向流量','Realtime bidirectional traffic')),null,graphs,[el('small',{class:'pg-wg-sampler'},txt(tr('最近 60 秒 · 每 3 秒采样','Last 60 seconds · sampled every 3 s')))]),notice,interfaces);
  const head=page.header(el('h2',{class:'pg-wg-heading'},icons.node('shield'),txt(tr('WireGuard 隧道','WireGuard tunnels')),state),tr('查看加密隧道、连接对端及实时传输状态。','View encrypted tunnels, peer connectivity and realtime transfer.'),[controls.button(tr('重新读取','Refresh'),{kind:'secondary',icon:'refresh',onClick:refresh}),d.canManage?manageLink(tr('管理隧道','Manage tunnels'),'plus',true):null].filter(Boolean));
  const root=el('div',{class:'pg-wg'},el('link',{rel:'stylesheet',href:L.resource('ponwrt/wireguard-status.css')+'?v='+encodeURIComponent(L.env.resource_version||'1')}),head,body);
  const tick=()=>{if(!root.isConnected){if(mounted)poll.remove(tick);return;}mounted=true;if(!document.hidden)return refresh();};poll.add(tick,3);return root;
 },handleSave:null,handleSaveApply:null,handleReset:null
});
