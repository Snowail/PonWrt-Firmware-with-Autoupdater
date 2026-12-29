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
const errorText={time:tr('尚未确认系统时间已完成 NTP 同步。请先联网，在系统设置确认正确的时间和 NTP。','NTP synchronization has not been confirmed. Connect to the network and check the system clock and NTP.'),
 topology:tr('不能确认 br-lan 与公网、透传或其他网络独立。管理 HTTPS 已禁止启动，HTTP 保持可用。','Could not confirm that br-lan is isolated from uplink/other networks. Managed HTTPS will not start; HTTP remains available.'),
 lan:tr('没有确认标准 LAN 管理地址。仅支持唯一的实际 RFC1918 IPv4 和可选唯一 ULA IPv6。','No verified standard LAN management address. One actual RFC1918 IPv4 and optionally one ULA IPv6 are supported.'),
 port_in_use:tr('本机 TCP 443 已被其他服务占用，不会覆盖或替换现有服务。','TCP port 443 is already in use; existing services will not be replaced.'),
 guard:tr('无法核验本机管理 HTTPS 的 LAN-only 防火墙保护，已停止启用。','LAN-only HTTPS ingress protection could not be verified; enabling is blocked.'),
 custom:tr('检测到已有自定义 HTTPS 或证书配置，不会覆盖。','Existing custom HTTPS or certificate settings were detected and will not be overwritten.'),
 pending:tr('存在尚未完成的证书事务。请等待恢复，勿断电或重复签发。','A certificate transaction is pending. Wait for recovery; do not power off or issue again.'),
 ca_expiry:tr('根 CA 剩余有效期不足一年。不要自动替换信任根；请先安排所有客户端安全换根。','CA validity is less than one year. Do not automatically replace a trusted root. Plan a controlled trust migration for all clients.'),
 listener:tr('新的本机 HTTPS 握手未通过检查，保留/恢复旧配置。','The new local HTTPS handshake was not verified; the original configuration was retained/restored.'),
 rollback_failed:tr('未确认恢复结果，请勿继续操作。通过本地 SSH 检查 uhttpd，或等待守护进程恢复原配置。','Rollback is not confirmed. Do not continue. Check uhttpd over local SSH or wait for the guardian to recover the original configuration.'),
 busy:tr('已有证书任务，稍后重新读取。','A certificate task is already running. Read again shortly.'),
 stale:tr('地址、主机名或配置已改变，请刷新后再试。','Address, hostname or configuration changed. Refresh before retrying.')};
const err=r=>errorText[r?.error]||errorText[r?.reason]||tr('操作未完成，原配置不会被静默替换。请重新读取状态。','The operation did not complete. Existing configuration is not silently replaced. Read the status again.')+(r?.error?' ['+r.error+']':'');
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
  async function work(kind,arg){if(busy||!L.hasViewPermission()||!perms[kind])return;busy=true;say(tr('正在应用。管理页面可能短时断开；不要断电或重复提交。','Applying. The management page may briefly disconnect; do not power off or submit again.'));draw();
   try{const r=await (kind==='enable'?enable(true):kind==='renew'?renew(true):redirect(arg,true));
    say(r.ok?tr('已完成。正在重新读取实际服务状态。','Completed. Reading actual service state.'):err(r));
   }catch(e){say(tr('请求连接可能因 HTTPS 服务重载而断开，结果未确认；请先重新读取，勿重复生成。','The connection may have closed during HTTPS reload. Outcome is not confirmed. Read status before retrying.'));}
   finally{busy=false;try{s=await state();}catch(e){s={ok:false};}draw();}
  }
  function review(kind,arg){
   if(busy||!L.hasViewPermission()||!perms[kind])return;
   const ack=E('input',{type:'checkbox'});
   const title=kind==='enable'?tr('生成本机独立 CA 与管理证书','Generate this device’s CA and management certificate'):kind==='renew'?tr('重新签发服务器证书','Renew server certificate'):arg?tr('启用 HTTP 自动跳转','Enable HTTP redirect'):tr('关闭 HTTP 自动跳转','Disable HTTP redirect');
   const text=kind==='enable'?tr('只为本机已验证的局域网管理地址生成证书与私钥，不改变现有 HTTP 或开放公网。签发前必须确认路由器时间正确。仅在本地有线网络验证并导入本机公钥。','Generate certificates and private keys only for verified local management addresses. Existing HTTP and public access are not changed. Confirm the clock before issuing. Verify and import the public CA over local wired access.'):
    kind==='renew'?tr('签发新的服务器证书，保留同一个根 CA。管理服务会短时重载。失败会保留原证书并恢复 HTTP 安全入口。','Issue a new server certificate under the same CA. Management briefly reloads. Failure retains the previous certificate and safe HTTP access.'):
    arg?tr('仅在当前浏览器已通过导入的根 CA 验证 HTTPS（无安全警告）时开启。地址/证书/时间异常会暂停跳转；SSH 始终是回退路径。','Enable only if this browser has verified HTTPS with the imported CA and no security warning. Address/certificate/clock problems suspend redirect; local SSH is the recovery path.'):tr('保留现有 HTTPS，同时恢复直接 HTTP 访问。','Retain HTTPS while allowing direct HTTP access again.');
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
    blocks.push(net.section('network',tr('本机管理入口','Local management endpoint'),tr('仅 LAN 管理地址。PonWrt TV 使用独立服务器证书；不提供任意域名签发。','LAN management addresses only. PonWrt TV uses an independent server certificate; arbitrary issuance is unavailable.'),[summary(s),
     s.candidate_error?E('p',{class:'alert-message warning'},err({error:s.candidate_error})):null,
     managed&&!s.changed&&s.guard&&s.listener_ready?E('div',{class:'pg-toolbar-row'},(s.profile?.ips||[]).map(ip=>E('a',{class:'btn',href:url(ip),target:'_blank',rel:'noopener noreferrer'},url(ip)))):null,
     managed&&!s.listener_ready&&!s.changed?E('p',{class:'pg-muted'},tr('证书已保存；安全启动检查尚未确认 HTTPS 入口，HTTP 仍可用。','Certificates are saved; safe startup has not confirmed HTTPS. HTTP remains available.')):null,
     s.changed?E('p',{class:'alert-message warning'},tr('当前 LAN 地址或域名已变化，旧 HTTPS 将暂停。可信时间和安全拓扑可用后自动更新服务器证书，HTTP 仍可用。','LAN address or name changed. Old HTTPS is suspended; automatic renewal resumes when time and topology are safe. HTTP remains available.')):null,
     pending?E('p',{class:'alert-message warning'},errorText.pending):null,
     available?E('p',{class:'pg-muted'},tr('默认 HTTP 可用。此页面只在你明确确认后生成每台设备独立的证书，不会预置共享私钥。','HTTP is available by default. This page generates a unique device certificate only on explicit confirmation; there is no preinstalled shared private key.')):null,
     !available&&!managed?E('p',{class:'alert-message warning'},mode==='external'?errorText.custom:err(s)):null],
     available?[cfg.button(tr('生成并启用本机 HTTPS','Generate & enable local HTTPS'),()=>review('enable'),true,!permission('enable')||!s.time||!s.eligible||pending)]:[]));
    if(!managed&&s.ca){
     blocks.push(net.section('shield',tr('设备根 CA 与信任','Device CA & trust'),tr('设备根 CA 与管理 HTTPS 状态独立；PonWrt TV 使用独立服务器证书，管理服务无需启用即可导入根信任。','The device CA is independent of management HTTPS. PonWrt TV uses its own server certificate; the root can be trusted without enabling management HTTPS.'),[
      net.facts([[tr('有效期至','Expires'),s.ca.expires||'—'],['SHA-256',s.ca.fingerprint||'—']]),
      s.ca_renewable===false?E('p',{class:'alert-message warning'},errorText.ca_expiry):null,
      E('p',{class:'pg-muted'},tr('仅下载 CA 公钥。请按下方指引独立核对指纹；不要复制或分享本机 CA 私钥。','Download only the public CA. Verify its fingerprint independently as described below; never copy or share the private CA key.'))],
      [cfg.button(tr('下载根公钥 .cer','Download public root .cer'),getCA,false,busy)]));
    }
    if(managed){
     blocks.push(net.section('shield',tr('证书与信任','Certificates & trust'),tr('本机独立 CA，服务器证书有效期 365 天，剩余 30 天内自动续签。不会自动换根。','Device-specific CA; server certificates last 365 days and renew within 30 days of expiration. The CA is not automatically rotated.'),[
      E('div',{class:'pg-basic-lease-grid'},[
       E('article',{class:'pg-basic-lease'},[E('strong',{},tr('根 CA','Root CA')),net.facts([[tr('有效期至','Expires'),s.ca?.expires||'—'],['SHA-256',s.ca?.fingerprint||'—']])]),
       E('article',{class:'pg-basic-lease'},[E('strong',{},tr('服务器证书','Server certificate')),net.facts([[tr('有效期至','Expires'),s.leaf?.expires||'—'],['SHA-256',s.leaf?.fingerprint||'—']])])
      ]),
      s.ca_renewable===false?E('p',{class:'alert-message warning'},errorText.ca_expiry):null,
      s.fault?E('p',{class:'alert-message warning'},tr('最近检测到时钟、拓扑、续签或防火墙异常。安全检查会暂停跳转或 HTTPS；请核对本页。','A clock, topology, renewal or firewall anomaly was detected. Safe gating suspends redirect or HTTPS; review this page.')):null,
      E('p',{class:'pg-muted'},tr('只下载 CA 公钥。不要把私钥分享给他人。受信任的 CA 被泄漏可危及客户端信任；标准导出备份不包含本管理证书的私钥。仅同机保留配置升级会保留私有证书数据。','Only the public CA is downloadable. Never share private keys. A compromised trusted CA can undermine client trust. Normal exported backups exclude the private management certificate files; only on-device keep-config upgrades preserve them.'))],
      [cfg.button(tr('下载根公钥 .cer','Download public root .cer'),getCA,false,busy||!s.ca),cfg.button(tr('手动续签服务器证书','Renew server certificate'),()=>review('renew'),false,!permission('renew')||!s.time||!s.eligible||s.ca_renewable===false||pending)]));
     const secure=location.protocol==='https:';
     blocks.push(net.section('link',tr('HTTP 自动跳转','HTTP redirect'),tr('默认关闭。只有通过受信任 HTTPS 管理时才建议开启；系统检查异常时保留 HTTP 回退。','Off by default. Enable only after successful trusted HTTPS access. Safety checks preserve HTTP on anomalies.'),[
      net.facts([[tr('配置状态','Configured'),s.redirect?tr('开启（可能因安全检查暂停）','Enabled (may be suspended)'):tr('关闭','Off')]]),
      !secure&&!s.redirect?E('p',{class:'pg-muted'},tr('先下载并核对 CA，在客户端导入信任，再通过上面的 HTTPS 地址登录。','Download and verify the CA, import it into the client trust store, then sign in over the HTTPS address above.')):null,
      E('details',{},[E('summary',{},tr('无法进入管理网页？本地 SSH 回退','Cannot open the web interface? Local SSH recovery')),E('pre',{style:'white-space:pre-wrap;overflow-wrap:anywhere'},'uci set uhttpd.main.redirect_https=0\nuci commit uhttpd\n/etc/init.d/uhttpd restart'),E('p',{class:'pg-muted'},tr('不要删除或复制 CA 私钥。若固件升级后托管证书文件缺失，原生启动保护会禁止管理 HTTPS，但保留 HTTP。','Do not delete or copy the CA private key. If managed certificate files are missing after an upgrade, native startup gating blocks managed HTTPS but retains HTTP.'))])],
      [page.isPro()?cfg.button(s.redirect?tr('关闭自动跳转','Disable redirect'):tr('启用自动跳转','Enable redirect'),()=>review('redirect',!s.redirect),true,!permission('redirect')||pending||(!s.redirect&&(!secure||!s.time||!s.guard||!s.listener_ready||s.changed))):controls.toggle(!!s.redirect,{label:tr('HTTP 自动跳转','HTTP redirect'),disabled:!permission('redirect')||pending||(!s.redirect&&(!secure||!s.time||!s.guard||!s.listener_ready||s.changed)),onChange:(next,e,sw)=>{sw.checked=!!s.redirect;review('redirect',next);}})]));
    }
   }
   blocks.push(net.section('info',tr('在客户端导入信任','Trust this device on clients'),tr('只导入你从本机已认证管理页获得的根公钥，并通过可信本地路径核对指纹。初次使用 HTTP 时尤其谨慎；建议有线直连，并凭 SSH 独立核对。','Trust only the public root from this authenticated device and verify its fingerprint over a trusted local path. Be especially careful with initial HTTP; wired access and independent SSH verification are recommended.'),[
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
