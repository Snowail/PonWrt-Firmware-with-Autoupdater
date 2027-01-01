// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require poll';
'require uci';
'require ui';
'require uqr';
'require ponwrt.page as page';
'require ponwrt.controls as controls';
'require ponwrt.icons as icons';
'require ponwrt.basic.service as b';
'require ponwrt.basic.config as cfg';
'require ponwrt.basic.vpn-model as M';
const getInstances=rpc.declare({object:'luci.wireguard',method:'getWgInstances',reject:true});
const gen=rpc.declare({object:'luci.wireguard',method:'generateKeyPair',reject:true});
const derive=rpc.declare({object:'luci.wireguard',method:'getPublicAndPrivateKeyFromPrivate',params:['privkey'],reject:true});
const genPsk=rpc.declare({object:'luci.wireguard',method:'generatePsk',reject:true});
const dump=rpc.declare({object:'network.interface',method:'dump',reject:true});
const CONFIG=['network','firewall'];
const readRuntime=async()=>{try{return M.safeRuntime(await getInstances());}catch(e){return null;}};
const readNetworks=()=>dump().catch(()=>null);
const sleep=ms=>new Promise(r=>window.setTimeout(r,ms));
const extraGlyphs={globe:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM2 12h20M12 2c-5 6-5 14 0 20m0-20c5 6 5 14 0 20',key:'M15 3a6 6 0 1 1-5 9l-7 7v-4l6-6a6 6 0 0 1 6-6zM16 7h.1',copy:'M7 7h13v14H7zM4 16H3V3h13v1',upload:'M12 16V4m-5 5 5-5 5 5M4 16v5h16v-5',check:'M5 12l4 4L19 6'};
function glyph(n){const x=b.icon(n);if(extraGlyphs[n]){x.querySelector('path').setAttribute('d',extraGlyphs[n]);x.setAttribute('data-pg-icon',n);}return x;}
const btn=(label,fn,kind='secondary',can=true,icon)=>{const v=controls.button(label,{kind,icon,disabled:!can,onClick:async e=>{const n=e.currentTarget;if(n.disabled)return;n.disabled=true;try{await fn();}catch(error){b.notice(error?.safe?error.message:'操作未完成，请刷新后重试。',true);}finally{if(n.isConnected)n.disabled=!can;}}});if(extraGlyphs[icon])v.querySelector('svg')?.replaceWith(glyph(icon));return v;};
function callError(e){if(e instanceof Error&&e.message&&/^[\u4e00-\u9fff]/.test(e.message))b.fail(e.message);b.fail('操作未完成，请刷新后重试。');}
async function makeKeys(){const k=(await gen())?.keys;if(!M.key(k?.priv)||!M.key(k?.pub))b.fail('未获得有效的 WireGuard 密钥。');return k;}
async function publicKey(priv){if(!M.key(priv))b.fail('密钥格式无效。');const k=(await derive(priv))?.keys;if(!M.key(k?.pub)||k.priv!==priv)b.fail('无法从私钥获取公钥。');return k.pub;}
async function psk(){const k=(await genPsk())?.psk;if(!M.key(k))b.fail('未获得有效的预共享密钥。');return k;}
function copyValue(s){if(!navigator.clipboard?.writeText)b.fail('浏览器未允许复制，请选择文字后复制。');return navigator.clipboard.writeText(s).then(()=>b.notice('已复制。'));}
function publicDisplay(k){return M.key(k)?k.slice(0,8)+'…'+k.slice(-8):'未生成';}
function hand(p){if(!p)return b.pill('未连接','off');return !Number(p.latest_handshake)?b.pill('等待首次连接','off'):M.recent(p)?b.pill('近期连接','live'):b.pill('近期未连接','off');}
function elapsed(p){const n=Math.floor(Date.now()/1000-Number(p?.latest_handshake));if(!p||!Number(p.latest_handshake)||n<0)return '等待首次连接';return '最近连接 '+(n<60?n+' 秒':n<3600?Math.floor(n/60)+' 分钟':n<86400?Math.floor(n/3600)+' 小时':Math.floor(n/86400)+' 天')+'前';}
function advanced(){try{localStorage.setItem('ponwrt.mode','pro');}catch(e){}window.location.href=L.url('admin/network/network');}
function card(title,icon,content,buttons=[],span=12){const n=page.card(E('span',{class:'pg-basic-card-title'},[glyph(icon),E('span',{},title)]),null,content,buttons);n.classList.add('pg-basic-card');n.style.setProperty('--pg-basic-span',span);return n;}
function line(icon,title,hint,node){return E('div',{class:'pg-vpn-line'},[E('div',{class:'pg-vpn-inline'},[glyph(icon),E('div',{},[E('strong',{},title),E('small',{},hint)])]),node]);}
function field(label,input,hint,icon){const w=b.field(label,input,hint),h=w.querySelector('.pg-field-label');if(h&&icon)h.prepend(glyph(icon));return w;}
function toggle(label,state,disabled){return controls.toggle(state,{label,disabled});}
function metric(label,number,foot,icon){return E('div',{class:'pg-metric-tile'},[glyph(icon),E('div',{class:'pg-metric-content'},[E('div',{class:'pg-metric-label'},label),E('div',{class:'pg-metric-number'},number),E('div',{class:'pg-metric-foot'},foot)])]);}
function download(s,n){const blob=new Blob([s],{type:'text/plain;charset=utf-8'}),url=URL.createObjectURL(blob),a=E('a',{href:url,download:n.replace(/[^\w\u4e00-\u9fff-]/g,'_')+'.conf'});document.body.append(a);a.click();a.remove();window.setTimeout(()=>URL.revokeObjectURL(url),1000);}
function validName(n){if(!M.name(n))b.fail('请输入有效的名称（1–48 字）。');}
function configPeerSet(data,ops){
 const p=(data.state.network||[]).filter(x=>x['.type']===M.PEER).map(x=>({...x}));
 for(const o of ops){if(o.config!=='network')continue;if(o.action==='remove'){const i=p.findIndex(x=>x['.name']===o.section);if(i>=0)p.splice(i,1);}else if(o.action==='set'){const y=p.find(x=>x['.name']===o.section);if(y)Object.assign(y,o.values);}else if(o.action==='add'&&o.type===M.PEER)p.push(o.values);}
 return p.filter(x=>x.disabled!=='1').map(x=>x.public_key).sort();
}
function expected(data,ops,key){const x=ops.find(y=>y.config==='network'&&(y.section===M.IF||y.name===M.IF)&&y.values?.[key]);return x?.values?.[key]||M.own(data.state).iface?.[key];}
async function verifiedRuntime(enabled,peers,pub,port){for(let i=0;i<12;i++){const r=await readRuntime(),v=r?.[M.IF];if(r!==null&&(!enabled?!v:!!v&&v.public_key===pub&&(!port||v.listen_port===port)&&cfg.canonical(v.peers.map(p=>p.public_key).sort())===cfg.canonical(peers)))return true;await sleep(1000);}return false;}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 async load(){const [data,runtime,live]=await Promise.all([cfg.load(CONFIG),readRuntime(),readNetworks()]);return {data,runtime,live};},
 render({data,runtime,live}){
 const detail=M.own(data.state),can=detail.safe&&cfg.allowed(data,CONFIG),own=detail.iface;
 const saved=M.settings(own),initial=own?saved:{...saved,lan:true,enabled:false},isHome=initial.mode==='home';
 let running=runtime,previous=null,drawing=false;
 const configured=(data.state.network||[]).filter(x=>x['.type']==='interface'&&x.proto==='wireguard').map(x=>({name:x['.name'],peers:(data.state.network||[]).filter(y=>y['.type']==='wireguard_'+x['.name']).length}));
 const metrics=E('div',{class:'pg-home-metrics pg-metrics-group'}),peers=E('div',{class:'pg-vpn-peer-list'}),modeStatus=E('div');
 function drawMetrics(){
  const v=M.sample(running,configured,previous);previous=v.snapshot;
  const counter=n=>n===null?'—':String(n),speed=n=>n===null?'等待下次采样':'当前 '+M.formatBytes(n)+'/s';
  metrics.replaceChildren(metric('运行中的 VPN',counter(v.running)+' / '+v.total,own?saved.name+' · '+M.IF:configured.length?'原生 WireGuard 接口':'尚未创建 VPN','shield'),metric('近期连接设备',counter(v.recent)+' / '+v.peers,'最近 3 分钟建立过连接','devices'),metric('累计接收',M.formatBytes(v.rx),v.running===0?'当前没有运行的 VPN':speed(v.rxRate),'download'),metric('累计发送',M.formatBytes(v.tx),v.running===0?'当前没有运行的 VPN':speed(v.txRate),'upload'));
  modeStatus.replaceChildren(running===null?b.pill('状态不可用','unknown'):running[M.IF]?b.pill('运行中','live'):own&&saved.enabled?b.pill('等待启动','warn'):b.pill(own?'已停用':'尚未创建','off'));
 }
 function reviewed(plan,preflight){
  if(!can)b.fail('当前配置或权限不支持普通模式写入。');
  const opens=plan.ops.some(o=>o.config==='firewall'&&(o.name===M.F.input||o.section===M.F.input)&&o.action!=='remove'&&(o.values?.enabled==='1'||('dest_port' in (o.values||{})&&saved.enabled)));
  cfg.stage(data,CONFIG,plan.ops,[],{warning:(opens?'家庭 VPN 将开放指定 WAN UDP 端口。':'')+'请保留本地管理连接；原生 LuCI 通过连接检查、运行状态核对与自动回滚应用。',preflight,verify:()=>verifiedRuntime(plan.enabled,configPeerSet(data,plan.ops),expected(data,plan.ops,'ponwrt_public_key'),expected(data,plan.ops,'listen_port'))});
 }
 function homeForm(){
  const n=b.input(initial.name,'例如 家庭 VPN','text',48),a=b.input(initial.address,'10.66.66.1/24','text',32),h=b.input(initial.endpoint,'公网 IP 或 DDNS','text',253),p=b.input(initial.port,'51820','text',5);
  const en=toggle('启用 VPN',initial.enabled,!can),lan=toggle('允许访问家庭局域网',initial.lan,!can),full=toggle('通过家庭宽带上网',initial.full,!can);
  for(const x of [n,a,h,p])x.disabled=!can;
  const pub=running?.[M.IF]?.public_key||initial.publicKey,keyLabel=E('code',{},publicDisplay(pub));
  const copy=btn('复制',async()=>{const fresh=running?.[M.IF]?.public_key||initial.publicKey;if(!M.key(fresh))b.fail('请先保存 VPN 配置。');await copyValue(fresh);},'secondary',!!own&&M.key(pub),'copy');
  const save=btn(own?'保存设置':'创建 VPN',async()=>{
   const s={mode:'home',name:n.value.trim(),address:a.value.trim(),endpoint:h.value.trim(),port:p.value.trim(),enabled:en.checked,lan:lan.checked,full:full.checked};
   try{const l=await readNetworks(),pair=own?null:await makeKeys(),plan=M.planHome(data,l,s,pair);reviewed(plan,async fresh=>{try{M.planHome(fresh,await readNetworks(),s,pair);return true;}catch(e){return false;}});}catch(e){callError(e);}
  },'primary',can,'check');
  const actions=[btn('高级设置',advanced,'secondary',true,'settings'),save];
  if(!own)actions.unshift(btn('导入已有配置',importDialog,'secondary',can,'upload'));
  if(own&&detail.peers.length===0)actions.unshift(btn('重新生成密钥',()=>ui.showModal('重新生成本机密钥',[E('p',{},'新密钥将替代当前身份。仅在尚无已添加设备时可重新生成。'),b.actions(btn('取消',()=>ui.hideModal()),btn('生成并预览',async()=>{try{const l=await readNetworks(),pair=await makeKeys();reviewed(M.planHome(data,l,saved,pair),async fresh=>{try{M.planHome(fresh,await readNetworks(),saved,pair);return true;}catch(e){return false;}});}catch(e){callError(e);}},'primary',can))]),'secondary',can,'refresh'));
  if(own)actions.unshift(btn('删除 VPN',deleteDialog,'danger',can,'trash'));
  return [line('home','家庭 VPN · WireGuard','让外出的手机、电脑连接家里',modeStatus),
   E('div',{class:'pg-vpn-settings-grid'},[field('VPN 名称',n,'','shield'),field('VPN 网关地址',a,'给 VPN 设备分配的独立 IPv4 网段','network'),field('连接地址',h,'公网 IPv4 / IPv6 地址或 DDNS 域名，不含端口','globe'),field('监听端口（UDP）',p,'默认 51820','link')]),
   line('power','启用 VPN','启动隧道，接受已添加设备的连接',en),
   line('home','允许访问家庭局域网','允许 VPN 设备访问家中 LAN 其他设备；路由器管理仍使用本地连接',lan),
   line('globe','通过家庭宽带上网','客户端 IPv4 全流量经家庭出口；IPv6 仍直接上网',full),
   line('key','本机公钥','设备用公钥确认身份',E('div',{class:'pg-vpn-key'},[keyLabel,copy])),b.actions(...actions)];
 }
 function clientForm(){
  const n=b.input(initial.name,'VPN 名称','text',48);n.disabled=!can;
  const en=toggle('启用 VPN',initial.enabled,!can),lan=toggle('允许家庭局域网访问远端',initial.lan,!can),peer=detail.peers[0];
  return [line('network','已导入 VPN · WireGuard','连接其他网络，使用导入的私有 IPv4 分流路由',modeStatus),
   E('div',{class:'pg-vpn-settings-grid'},[field('VPN 名称',n,'','shield'),b.facts([['隧道地址',initial.address],['远端',peer?.endpoint_host+':'+peer?.endpoint_port]])]),
   line('power','启用 VPN','仅按导入的远端私有网络路由转发',en),
   line('home','允许家庭局域网访问远端','启用 LAN 至 VPN 转发及 VPN 出口 IPv4 NAT',lan),
   line('key','本机公钥','此隧道的 WireGuard 公钥',E('div',{class:'pg-vpn-key'},[E('code',{},publicDisplay(running?.[M.IF]?.public_key||initial.publicKey)),btn('复制',()=>copyValue(running?.[M.IF]?.public_key||initial.publicKey),'secondary',M.key(initial.publicKey),'copy')])),
   b.textNote('远端网络：'+cfg.list(peer?.allowed_ips).join('、')),
   b.actions(btn('删除 VPN',deleteDialog,'danger',can,'trash'),btn('高级设置',advanced,'secondary',true,'settings'),btn('保存设置',async()=>{const s={name:n.value.trim(),enabled:en.checked,lan:lan.checked,full:false};try{reviewed(M.planClient(data,await readNetworks(),s),async fresh=>{try{M.planClient(fresh,await readNetworks(),s);return true;}catch(e){return false;}});}catch(e){callError(e);}},'primary',can,'check'))];
 }
 function importDialog(){
  if(!can||own)return;
  const n=b.input('','远端 VPN','text',48),area=b.area('','粘贴 WireGuard .conf 配置',8),file=E('input',{type:'file',accept:'.conf,text/plain'});
  file.addEventListener('change',async()=>{const f=file.files?.[0];if(!f)return;if(f.size>8192){b.notice('配置文件超过 8 KB。',true);return;}try{area.value=await f.text();}catch(e){b.notice('无法读取该文件。',true);}});
  ui.showModal('导入 WireGuard 配置',[b.textNote('导入单对端私有 IPv4 分流配置，默认停用，确认路由后再启用。全局出口、IPv6 路由及复杂配置可在专业模式设置。'),field('VPN 名称',n),field('配置文件',file),field('配置内容',area),b.textNote('本机 DNS 继续由 SmartDNS 处理。'),b.actions(btn('取消',()=>{area.value='';ui.hideModal();}),btn('预览导入',async()=>{
   try{const label=n.value.trim();validName(label);const parsed=M.parseImport(area.value),pub=await publicKey(parsed.privateKey),plan=M.planImport(data,await readNetworks(),parsed,label,pub);area.value='';reviewed(plan,async fresh=>{try{M.planImport(fresh,await readNetworks(),parsed,label,pub);return true;}catch(e){return false;}});}catch(e){callError(e);}
  },'primary',can,'check'))]);
 }
 function deleteDialog(){ui.showModal('删除 VPN',[E('p',{},'删除普通模式管理的接口、设备和对应防火墙规则。其他 WireGuard 接口不变；已导出的该 VPN 配置将无法继续连接。'),b.actions(btn('取消',()=>ui.hideModal()),btn('删除并预览',()=>{try{reviewed(M.deleteVPN(data));}catch(e){callError(e);}},'danger',can,'trash'))]);}
 function editPeer(p){
  if(!can||!own||!isHome)return;
  const n=b.input(p?.description||'','例如 iPhone','text',48),a=b.input(p?cfg.list(p.allowed_ips)[0].split('/')[0]:M.nextPeer(detail,initial.address),'设备 VPN IPv4','text',32),keep=b.input(p?.persistent_keepalive||'25','25','text',5);
  const pub=b.input(p?.public_key||'','粘贴已有设备公钥','text',44),en=toggle('启用设备',p?.disabled!=='1',false),shared=toggle('使用额外预共享密钥',!!p?.preshared_key,false);
  let generated=null;
  const keyHint=E('p',{class:'pg-basic-muted'},p?.private_key?'已保留设备私钥，可在连接配置中导出。':'留空时由路由器生成设备密钥；提供公钥时由设备自行管理私钥。');
  pub.addEventListener('input',()=>{generated=null;keyHint.textContent=pub.value?'使用提供的公钥；设备私钥不会自动生成。':'留空时由路由器生成设备密钥。';});
  ui.showModal(p?'编辑设备':'添加设备',[field('设备名称',n),field('设备 VPN IPv4',a,'独立 VPN 网段中的唯一地址'),field('公钥',pub),b.actions(btn('生成设备密钥',async()=>{generated=await makeKeys();pub.value=generated.pub;keyHint.textContent='已生成新设备密钥；保存后可扫码或导出连接配置。';},'secondary',can,'refresh')),keyHint,field('保持连接（秒）',keep,'移动设备建议 25 秒；0 表示停用'),line('power','启用设备','停用后保留配置和密钥',en),line('key','使用额外预共享密钥','由路由器安全生成，双方配置一致',shared),b.actions(btn('取消',()=>{generated=null;ui.hideModal();}),btn('预览配置',async()=>{
   try{
    const label=n.value.trim(),addr=a.value.trim(),k=keep.value.trim();validName(label);if(!/^\d{1,5}$/.test(k)||+k>65535)b.fail('保持连接间隔须为 0–65535 秒。');
    let keyval=pub.value.trim();if(!keyval){generated=await makeKeys();keyval=generated.pub;}
    if(!M.key(keyval))b.fail('公钥格式无效。');
    let priv=generated?.pub===keyval?generated.priv:(p&&p.public_key===keyval?undefined:null);
    if(!p&&priv===null)priv=undefined;
    if(shared.checked&&!priv&&!(p?.private_key&&p.public_key===keyval))b.fail('设备自行管理私钥时，请在专业模式配置预共享密钥。');
    const sharedKey=shared.checked?(p?.preshared_key||await psk()):null;
    const values={name:label,address:addr,pub:keyval,priv,psk:sharedKey,keep:+k,enabled:en.checked};
    reviewed(M.planPeer(data,p,values));
   }catch(e){callError(e);}
  },'primary',can,'check'))]);
 }
 function removePeer(p){ui.showModal('删除设备',[E('p',{},'删除 '+(p.description||'该设备')+' 的公钥和 VPN 地址，之后无法使用原配置连接。'),b.actions(btn('取消',()=>ui.hideModal()),btn('删除并预览',()=>{try{reviewed(M.deletePeer(data,p));}catch(e){callError(e);}},'danger',can,'trash'))]);}
 async function exportPeer(p){
  if(!can||!p.private_key)b.fail('此设备使用自身密钥，请在设备端配置；无法导出私钥。');
  const dns=b.input('','可选：客户端 DNS IP','text',160);
  ui.showModal('连接配置',[E('p',{},'配置包含此设备的私钥和预共享密钥。请只在对应的设备上使用，不要分享二维码。'),field('客户端 DNS（可选）',dns,'保持空白使用客户端自身 DNS 设置。'),b.actions(btn('取消',()=>ui.hideModal()),btn('显示配置和二维码',async()=>{
   try{
    await b.clean();uci.unload('network');uci.unload('firewall');const fresh=await cfg.load(CONFIG),inspect=M.own(fresh.state);
    if(!cfg.allowed(fresh,CONFIG)||!inspect.safe||!inspect.iface)b.fail('配置已变化，请刷新页面。');
    const cur=inspect.peers.find(x=>x['.name']===p['.name']&&x.public_key===p.public_key);
    if(!cur||!cur.private_key)b.fail('设备密钥已变化，请刷新。');
    const [serverPub,peerPub]=await Promise.all([publicKey(inspect.iface.private_key),publicKey(cur.private_key)]);
    const content=M.exportClient(fresh.state,inspect.iface,cur,serverPub,peerPub,dns.value),t=E('textarea',{rows:9,readonly:true,class:'cbi-input-text pg-vpn-secret',autocomplete:'off',spellcheck:'false'});t.value=content;
    const qr=E('div',{class:'pg-vpn-qr'});try{const e=E(uqr.renderSVG(content,{pixelSize:4,whiteColor:'white',blackColor:'black'}));e.style.width='100%';e.style.height='auto';qr.append(e);}catch(e){qr.append(b.textNote('二维码内容过长，请下载配置文件。'));}
    ui.showModal('连接配置 · '+(cur.description||'设备'),[E('p',{},'打开设备上的 WireGuard 客户端，扫描二维码或导入 .conf 文件。'),E('div',{class:'pg-vpn-export-grid'},[qr,t]),b.actions(btn('复制配置',()=>copyValue(content),'secondary',true,'copy'),btn('下载配置',()=>download(content,cur.description||'WireGuard'),'primary',true,'download'),btn('关闭',()=>{t.value='';qr.replaceChildren();ui.hideModal();},'secondary',true))]);
   }catch(e){callError(e);}
  },'primary',can,'key'))]);
 }
 function drawPeers(){
  peers.replaceChildren();
  if(!detail.safe){peers.append(b.textNote(detail.error));return;}
  if(!own){peers.append(b.empty('创建家庭 VPN 后添加第一台设备。'));return;}
  if(!isHome){const p=detail.peers[0],r=running?.[M.IF]?.peers.find(x=>x.public_key===p.public_key);peers.append(b.row('远端 WireGuard',p.endpoint_host+':'+p.endpoint_port+' · '+elapsed(r),[],{icon:'network',status:running===null?b.pill('状态不可用','unknown'):hand(r)}));return;}
  if(!detail.peers.length){peers.append(b.empty('尚未添加设备。请添加手机、电脑或其他 WireGuard 客户端。'));return;}
  for(const p of detail.peers){const r=running?.[M.IF]?.peers.find(x=>x.public_key===p.public_key),address=cfg.list(p.allowed_ips).join('、'),desc=address+' · '+elapsed(r)+(r?' · 接收 '+M.formatBytes(/^\d+$/.test(r.transfer_rx)?BigInt(r.transfer_rx):null)+' / 发送 '+M.formatBytes(/^\d+$/.test(r.transfer_tx)?BigInt(r.transfer_tx):null):'');
   peers.append(b.row(p.description||'设备',desc,[
    btn('连接配置',()=>exportPeer(p),'secondary',can&&!!p.private_key,'key'),
    btn('编辑',()=>editPeer(p),'secondary',can,'edit'),btn('删除',()=>removePeer(p),'danger',can,'trash')
   ],{icon:icons.infer(p.description)||'devices',status:running===null?b.pill('状态不可用','unknown'):p.disabled==='1'?b.pill('已停用','off'):hand(r)}));
  }
 }
 function guide(){return [
  b.row('选择连接方式','创建家庭 VPN 供外地设备接入，或者导入已有 WireGuard 配置。',[],{icon:'shield'}),
  b.row('准备连接地址','使用公网 IPv4 / IPv6 或动态域名。没有公网入口时，可使用 ZeroTier。',[],{icon:'globe'}),
  b.row('使用独立 VPN 网段','推荐 10.66.66.0/24，与家庭 LAN、远端网络错开。',[],{icon:'network'}),
  b.row('推荐仅访问家庭网络','默认让手机直接上网；需要家庭 IPv4 出口时再切换。',[],{icon:'home'}),
  b.row('移动设备保持连接','手机位于 NAT 后时，可在设备设置中使用 25 秒。',[],{icon:'clock'}),
  b.row('连接第一台设备','安装 WireGuard 客户端，扫描设备二维码或导入配置。',[],{icon:'phone'}),
  E('div',{class:'pg-vpn-steps'},[E('span',{},[E('i',{},'1'),'创建 VPN']),E('span',{},'›'),E('span',{},[E('i',{},'2'),'添加设备']),E('span',{},'›'),E('span',{},[E('i',{},'3'),'扫码连接'])])];}
 const css=E('link',{rel:'stylesheet',href:L.resource('ponwrt/basic/vpn.css')+'?v='+encodeURIComponent(L.env?.resource_version||'')});
 const cards=[card('常用配置','settings',detail.safe?(isHome?homeForm():clientForm()):[b.textNote(detail.error),b.actions(btn('高级设置',advanced,'secondary',true,'settings'))],[],7),card('推荐设置','info',guide(),[],5),card(isHome?'我的设备':'远端连接','devices',[peers],isHome?[btn('添加设备',()=>editPeer(null),'primary',can&&!!own,'add')]:[],12)];
 if(detail.others.length)cards.push(card('其他 WireGuard 接口','network',detail.others.map(x=>b.row(x['.name'],'专业模式独立配置 · '+cfg.list(x.addresses).join('、'),[],{icon:'shield',status:running===null?b.pill('状态不可用','unknown'):running[x['.name']]?b.pill('运行中','live'):b.pill('未运行','off')})),[btn('高级设置',advanced,'secondary',true,'settings')],12));
 const holder=E('div',{class:'pg-basic-service pg-vpn'},[E('link',{rel:'stylesheet',href:L.resource('ponwrt/basic/service.css')+'?v='+encodeURIComponent(L.env?.resource_version||'')}),css,page.header(E('h2',{class:'pg-basic-card-title'},[glyph('shield'),E('span',{},'VPN')]),'使用 WireGuard 连接家庭与远端网络。',[btn('刷新状态',async()=>{running=await readRuntime();drawMetrics();drawPeers();},'secondary',true,'refresh')]),!cfg.allowed(data,CONFIG)?b.textNote('当前会话仅有读取权限。'):null,metrics,E('div',{class:'pg-basic-service-grid pg-vpn-grid'},cards)].filter(Boolean));
 drawMetrics();drawPeers();
 poll.add(async()=>{if(!holder.isConnected||drawing||document.hidden)return;drawing=true;try{running=await readRuntime();drawMetrics();if(!document.body.classList.contains('modal-overlay-active'))drawPeers();}finally{drawing=false;}},5);
 return holder;
 }
});
