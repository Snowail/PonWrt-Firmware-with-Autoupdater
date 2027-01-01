'use strict';
'require view';
'require rpc';
'require ui';
'require dom';
'require ponwrt.page as page';
'require ponwrt.network-page as net';
'require ponwrt.basic.config as cfg';
'require ponwrt.controls as controls';
const tr=net.tr;
const state=rpc.declare({object:'ponwrt.tls',method:'status',expect:{'':{}}}),
 publicCA=rpc.declare({object:'ponwrt.tls',method:'ca_public',expect:{'':{}}}),
 enable=rpc.declare({object:'ponwrt.tls',method:'enable',params:['accept'],expect:{'':{}}}),
 renew=rpc.declare({object:'ponwrt.tls',method:'renew',params:['accept'],expect:{'':{}}}),
 redirect=rpc.declare({object:'ponwrt.tls',method:'redirect',params:['enable','accept'],expect:{'':{}}}),
 access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const errorText={time:tr('请先联网并确认系统时间正确，再签发证书。','Connect to the network and check the system time before issuing certificates.'),
 topology:tr('LAN 网络隔离待核对，请检查网络布局后启用 HTTPS。当前仍可使用 HTTP。','Check the LAN network isolation before enabling HTTPS. HTTP remains available.'),
 lan:tr('请先配置家庭 LAN 的管理地址（IPv4 及可选的 ULA IPv6）。','Configure the LAN management addresses (IPv4 and optional ULA IPv6).'),
 port_in_use:tr('TCP 443 已被其他服务使用，请释放端口后重试。','TCP port 443 is in use. Free the port and try again.'),
 guard:tr('无法核验本机管理 HTTPS 的 LAN-only 防火墙保护，已停止启用。','LAN-only HTTPS ingress protection could not be verified; enabling is blocked.'),
 custom:tr('检测到自定义 HTTPS 证书，请在专业模式管理。','Custom HTTPS certificates are configured. Manage them in Professional mode.'),
 pending:tr('证书配置正在恢复，请稍候并保持设备开机。','Certificate configuration is recovering. Please wait and keep the device powered on.'),
 ca_expiry:tr('根 CA 剩余有效期不足一年。不要自动替换信任根；请先安排所有客户端安全换根。','CA validity is less than one year. Do not automatically replace a trusted root. Plan a controlled trust migration for all clients.'),
 listener:tr('新的本机 HTTPS 握手未通过检查，保留/恢复旧配置。','The new local HTTPS handshake was not verified; the original configuration was retained/restored.'),
 rollback_failed:tr('恢复结果待核对，请通过本地 SSH 检查 uhttpd 或等待自动恢复。','Recovery needs verification. Check uhttpd through local SSH or wait for automatic recovery.'),
 busy:tr('已有证书任务，稍后重新读取。','A certificate task is already running. Read again shortly.'),
 stale:tr('地址、主机名或配置已改变，请刷新后再试。','Address, hostname or configuration changed. Refresh before retrying.')};
const err=r=>errorText[r?.error]||errorText[r?.reason]||tr('操作未完成，请重新读取状态。','Operation incomplete. Read status again.')+(r?.error?' ['+r.error+']':'');
function url(ip){return 'https://'+(ip.indexOf(':')>=0?'['+ip+']':ip)+'/';}
function summary(s){const p=s.profile||s.candidate;return p?net.facts([[tr('本机管理域名','Management names'),p.names?.join(', ')||tr('未检测到有效的本地域名','No verified local domain')],[tr('本机管理地址','Management addresses'),p.ips?.join(', ')||'—'],[tr('HTTPS 监听','HTTPS listeners'),p.listeners?.join(', ')||'—']]):E('p',{class:'pg-muted'},tr('等待实际 LAN 与 DNS 配置可用。','Waiting for actual LAN and DNS configuration.'));}
function download(pem,fingerprint){
 if(typeof pem!=='string'||pem.length>32768||!/^-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----\s*$/.test(pem)||!/^([0-9A-F]{2}:){31}[0-9A-F]{2}$/.test(fingerprint))throw Error('public certificate');
 const b64=pem.replace(/-----BEGIN CERTIFICATE-----|-----END CERTIFICATE-----|\s/g,'');
 const bytes=Uint8Array.from(atob(b64),c=>c.charCodeAt(0));const blob=new Blob([bytes],{type:'application/x-x509-ca-cert'}),link=E('a',{download:'PonWrt-Management-CA.cer',href:URL.createObjectURL(blob)});
 document.body.append(link);link.click();setTimeout(()=>{URL.revokeObjectURL(link.href);link.remove();},1000);
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load(){return Promise.all([state().catch(()=>({ok:false})),...['enable','renew','redirect'].map(m=>access('ubus','ponwrt.tls',m).catch(()=>false))]);},
 render(data){
  const root=E('div',{class:'pg-network-page pg-basic-network'}),body=E('div'),message=E('p',{'aria-live':'polite',class:'pg-network-notice pg-muted'});
  let s=data[0],busy=false,perms={enable:!!data[1],renew:!!data[2],redirect:!!data[3]};
  const say=t=>message.textContent=t;
  async function read(){if(busy)return;busy=true;draw();try{s=await state();}catch(e){s={ok:false};}finally{busy=false;draw();}}
  async function work(kind,arg){if(busy||!L.hasViewPermission()||!perms[kind])return;busy=true;say(tr('正在应用，管理页面可能短时断开，请稍候。','Applying settings. Management may briefly disconnect.'));draw();
   try{const r=await (kind==='enable'?enable(true):kind==='renew'?renew(true):redirect(arg,true));
    say(r.ok?tr('已完成。正在重新读取实际服务状态。','Completed. Reading actual service state.'):err(r));
   }catch(e){say(tr('HTTPS 服务正在重载，请重新打开管理页面。','HTTPS is reloading. Reopen the management page.'));}
   finally{busy=false;try{s=await state();}catch(e){s={ok:false};}draw();}
  }
  function review(kind,arg){
   if(busy||!L.hasViewPermission()||!perms[kind])return;
   const ack=E('input',{type:'checkbox'});
   const title=kind==='enable'?tr('生成本机独立 CA 与管理证书','Generate this device’s CA and management certificate'):kind==='renew'?tr('重新签发服务器证书','Renew server certificate'):arg?tr('启用 HTTP 自动跳转','Enable HTTP redirect'):tr('关闭 HTTP 自动跳转','Disable HTTP redirect');
   const text=kind==='enable'?tr('为本机管理地址签发独立证书。签发前确认系统时间正确；建议通过有线网络核对并导入根证书。','Issue a unique certificate for this device. Check the system time first, and verify and import the CA certificate over a wired local connection.'):
    kind==='renew'?tr('签发新的服务器证书，保留同一个根 CA。管理服务会短时重载。失败会保留原证书并恢复 HTTP 安全入口。','Issue a new server certificate under the same CA. Management briefly reloads. Failure retains the previous certificate and safe HTTP access.'):
    arg?tr('先在浏览器导入本机根证书，确认 HTTPS 可正常访问，再启用跳转。','Import the device CA into your browser and verify HTTPS before enabling redirect.'):tr('保留现有 HTTPS，同时恢复直接 HTTP 访问。','Retain HTTPS while allowing direct HTTP access again.');
   ui.showModal(title,[E('p',{},text),E('label',{class:'pg-basic-check'},[ack,tr(' 我已确认以上范围，并通过本地有线网络管理。',' I confirm this scope and am managing over local wired access.')]),
    E('div',{class:'pg-toolbar-row'},[cfg.button(tr('取消','Cancel'),ui.hideModal),cfg.button(tr('确认','Confirm'),()=>{if(!ack.checked||busy)return;ui.hideModal();void work(kind,arg);},true)])]);
  }
  async function getCA(){if(busy||!s?.ca)return;busy=true;draw();try{const r=await publicCA();if(!r.ok)throw Error('public');download(r.pem,r.fingerprint);say(tr('仅已下载 CA 公钥证书。请核对界面展示的 SHA-256 指纹。','Downloaded only the public CA certificate. Verify the displayed SHA-256 fingerprint.'));}catch(e){say(tr('证书下载未完成，请重新读取并重试。','Public certificate download failed. Read status and retry.'));}finally{busy=false;draw();}}
  const permission=m=>!busy&&L.hasViewPermission()&&perms[m];
  function draw(){
   const mode=s?.mode,managed=mode==='managed',available=mode==='available',pending=!!s?.pending;
   const blocks=[];
   if(!s?.ok)blocks.push(net.section('info',tr('状态不可读','Status unavailable'),null,[E('p',{},err(s))]));
   else{
    blocks.push(net.summary([['shield',tr('HTTPS 托管','Managed HTTPS'),managed?tr('已生成','Generated'):available?tr('尚未启用','Not enabled'):tr('非托管 / 异常','External / unavailable')],['clock',tr('系统时钟','System clock'),s.time?tr('NTP 已确认','NTP confirmed'):tr('等待同步','Waiting for synchronization'),s.clock||''],['network',tr('入口保护','Ingress protection'),managed?(s.guard?tr('已核验','Verified'):tr('异常','Unavailable')):tr('未配置','Not configured')]]));
    blocks.push(net.section('network',tr('本机管理入口','Local management endpoint'),tr('适用于本机 LAN 管理地址；PonWrt TV 使用独立服务器证书。','Certificates cover LAN management addresses. PonWrt TV uses its own server certificate.'),[summary(s),
     s.candidate_error?E('p',{class:'alert-message warning'},err({error:s.candidate_error})):null,
     managed&&!s.changed&&s.guard&&s.listener_ready?E('div',{class:'pg-toolbar-row'},(s.profile?.ips||[]).map(ip=>E('a',{class:'btn',href:url(ip),target:'_blank',rel:'noopener noreferrer'},url(ip)))):null,
     managed&&!s.listener_ready&&!s.changed?E('p',{class:'pg-muted'},tr('证书已保存，正在检查 HTTPS 服务。当前仍可使用 HTTP。','Certificates are saved and HTTPS is being checked. HTTP remains available.')):null,
     s.changed?E('p',{class:'alert-message warning'},tr('当前 LAN 地址或域名已变化，旧 HTTPS 将暂停。可信时间和安全拓扑可用后自动更新服务器证书，HTTP 仍可用。','LAN address or name changed. Old HTTPS is suspended; automatic renewal resumes when time and topology are safe. HTTP remains available.')):null,
     pending?E('p',{class:'alert-message warning'},errorText.pending):null,
     available?E('p',{class:'pg-muted'},tr('生成本机独立的 HTTPS 证书，用于安全访问管理页面。','Generate a unique certificate to securely access the management page.')):null,
     !available&&!managed?E('p',{class:'alert-message warning'},mode==='external'?errorText.custom:err(s)):null],
     available?[cfg.button(tr('生成并启用本机 HTTPS','Generate & enable local HTTPS'),()=>review('enable'),true,!permission('enable')||!s.time||!s.eligible||pending)]:[]));
    if(!managed&&s.ca){
     blocks.push(net.section('shield',tr('设备根 CA 与信任','Device CA & trust'),tr('导入本机根证书后，即可信任已启用的管理 HTTPS 与 PonWrt TV。','Import the device CA to trust enabled management HTTPS and PonWrt TV.'),[
      net.facts([[tr('有效期至','Expires'),s.ca.expires||'—'],['SHA-256',s.ca.fingerprint||'—']]),
      s.ca_renewable===false?E('p',{class:'alert-message warning'},errorText.ca_expiry):null,
      E('p',{class:'pg-muted'},tr('下载根证书公钥，按下方指引核对指纹后导入。','Download the root CA certificate, verify its fingerprint below and import it.'))],
      [cfg.button(tr('下载根公钥 .cer','Download public root .cer'),getCA,false,busy)]));
    }
    if(managed){
     blocks.push(net.section('shield',tr('证书与信任','Certificates & trust'),tr('本机独立 CA；服务器证书有效期 365 天，剩余 30 天时自动续签。','Device-specific CA. Server certificates last 365 days and renew within 30 days of expiration.'),[
      E('div',{class:'pg-basic-lease-grid'},[
       E('article',{class:'pg-basic-lease'},[E('strong',{},tr('根 CA','Root CA')),net.facts([[tr('有效期至','Expires'),s.ca?.expires||'—'],['SHA-256',s.ca?.fingerprint||'—']])]),
       E('article',{class:'pg-basic-lease'},[E('strong',{},tr('服务器证书','Server certificate')),net.facts([[tr('有效期至','Expires'),s.leaf?.expires||'—'],['SHA-256',s.leaf?.fingerprint||'—']])])
      ]),
      s.ca_renewable===false?E('p',{class:'alert-message warning'},errorText.ca_expiry):null,
      s.fault?E('p',{class:'alert-message warning'},tr('最近检测到时钟、拓扑、续签或防火墙异常。安全检查会暂停跳转或 HTTPS；请核对本页。','A clock, topology, renewal or firewall anomaly was detected. Safe gating suspends redirect or HTTPS; review this page.')):null,
      E('p',{class:'pg-muted'},tr('将根证书导入自己的设备；私钥与设备备份请妥善保管。','Import the root certificate on your own devices. Keep private keys and device backups secure.'))],
      [cfg.button(tr('下载根公钥 .cer','Download public root .cer'),getCA,false,busy||!s.ca),cfg.button(tr('手动续签服务器证书','Renew server certificate'),()=>review('renew'),false,!permission('renew')||!s.time||!s.eligible||s.ca_renewable===false||pending)]));
     const secure=location.protocol==='https:';
     blocks.push(net.section('link',tr('HTTP 自动跳转','HTTP redirect'),tr('默认关闭。只有通过受信任 HTTPS 管理时才建议开启；系统检查异常时保留 HTTP 回退。','Off by default. Enable only after successful trusted HTTPS access. Safety checks preserve HTTP on anomalies.'),[
      net.facts([[tr('配置状态','Configured'),s.redirect?tr('开启（可能因安全检查暂停）','Enabled (may be suspended)'):tr('关闭','Off')]]),
      !secure&&!s.redirect?E('p',{class:'pg-muted'},tr('先下载并核对 CA，在客户端导入信任，再通过上面的 HTTPS 地址登录。','Download and verify the CA, import it into the client trust store, then sign in over the HTTPS address above.')):null,
      E('details',{},[E('summary',{},tr('无法进入管理网页？本地 SSH 回退','Cannot open the web interface? Local SSH recovery')),E('pre',{style:'white-space:pre-wrap;overflow-wrap:anywhere'},'uci set uhttpd.main.redirect_https=0\nuci commit uhttpd\n/etc/init.d/uhttpd restart'),E('p',{class:'pg-muted'},tr('不要删除或复制 CA 私钥。若固件升级后托管证书文件缺失，原生启动保护会禁止管理 HTTPS，但保留 HTTP。','Do not delete or copy the CA private key. If managed certificate files are missing after an upgrade, native startup gating blocks managed HTTPS but retains HTTP.'))])],
      [page.isPro()?cfg.button(s.redirect?tr('关闭自动跳转','Disable redirect'):tr('启用自动跳转','Enable redirect'),()=>review('redirect',!s.redirect),true,!permission('redirect')||pending||(!s.redirect&&(!secure||!s.time||!s.guard||!s.listener_ready||s.changed))):controls.toggle(!!s.redirect,{label:tr('HTTP 自动跳转','HTTP redirect'),disabled:!permission('redirect')||pending||(!s.redirect&&(!secure||!s.time||!s.guard||!s.listener_ready||s.changed)),onChange:(next,e,sw)=>{sw.checked=!!s.redirect;review('redirect',next);}})]));
    }
   }
   blocks.push(net.section('info',tr('在客户端导入信任','Trust this device on clients'),tr('请通过可信的本机管理连接下载根证书，并核对指纹后导入。','Download the root certificate over a trusted local management connection, verify its fingerprint and import it.'),[
    E('pre',{style:'white-space:pre-wrap;overflow-wrap:anywhere'},'openssl x509 -in /etc/ponwrt-tls/ca/ca.crt -noout -fingerprint -sha256'),
    E('ul',{},[
     E('li',{},tr('Windows：打开 .cer → 安装证书 → 选择“受信任的根证书颁发机构”；按需选择当前用户。','Windows: open the .cer → Install certificate → Trusted Root Certification Authorities; choose Current User when appropriate.')),
     E('li',{},tr('macOS：钥匙串访问导入 .cer，核对指纹后设为信任（仅自己的设备 CA）。','macOS: import the .cer in Keychain Access, verify the fingerprint, then trust only this device CA.')),
     E('li',{},tr('iPhone / iPad：安装下载的证书，设置 > 通用 > 关于本机 > 证书信任设置，核验后启用完全信任。','iPhone/iPad: install the downloaded certificate; Settings > General > About > Certificate Trust Settings; verify then enable full trust.')),
     E('li',{},tr('Android：设置 > 安全 / 凭据 > 安装 CA 证书（系统版本菜单略有差异）。部分应用不信任用户证书。','Android: Settings > Security / Credentials > Install CA certificate (menus vary). Some apps do not trust user-added CAs.'))
    ]),E('p',{class:'pg-muted'},tr('退役或换根后，在客户端移除旧 CA。请勿把陌生设备的 CA 加入全局信任。','Remove the old CA from client trust stores when decommissioning or changing roots. Never globally trust an unknown device CA.'))]));
   dom.content(body,blocks);
  }
  root.append(net.styles(),page.header(tr('HTTPS 与证书','HTTPS & certificates'),tr('管理光猫自己的 HTTPS、设备专用信任根与安全回退。','Manage this router’s HTTPS, device-specific trust root and safe fallback.'),[cfg.button(tr('重新读取','Read again'),read,false)]),message,body);
  draw();return root;
 }
});
