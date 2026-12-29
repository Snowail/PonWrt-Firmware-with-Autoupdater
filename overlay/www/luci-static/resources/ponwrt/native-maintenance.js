'use strict';
'require baseclass';
'require ui';
'require ponwrt.page as page';
'require ponwrt.maintenance as m';
// Reviewed native controller methods, map instances, validation and modal callbacks
// remain authoritative. The root and direct section nodes are moved, never cloned.
const {tr:t,el,header,card,layout,actions,authorizedAction:link}=m;
const designs={
 system:{title:['系统与时间','System & time'],desc:['管理设备身份、时间同步和本地 NTP；高级日志与语言设置独立成组。','Manage device identity, time synchronization and local NTP; advanced logging and language have separate groups.'],tasks:[['设备、时间与环境','Identity, time and environment','普通模式与专业模式共享配置；本地 NTP 重定向需要先保存经过核验的接口。','Basic and Pro share the same configuration. Save a validated LAN binding before enabling NTP redirection.']],links:[['查看系统日志','System logs','admin/status/logs','log']]},
 password:{title:['修改登录密码','Change login password'],desc:['更新管理账户的密码。保留原生账户选择、当前密码校验及密码策略。','Change the administration account password, with native account selection, current-password verification and password policy.'],tasks:[['安全修改凭据','Change credentials securely','新凭据会影响后续管理登录。','New credentials affect future management sign-ins.']],links:[['管理与安全','Administration & security','admin/system/admin','shield']]},
 pwpolicy:{title:['密码策略','Password policy'],desc:['为管理账户设置原生密码规则。','Set the native password rules for administration accounts.'],tasks:[['密码要求','Password requirements','','']],links:[['修改密码','Change password','admin/system/admin/password','shield']]},
 dropbear:{title:['SSH 访问','SSH access'],desc:['管理 SSH 实例及监听范围。先验证替代连接，再改变现有监听或认证。','Manage SSH instances and listeners. Verify another access method before editing listeners or authentication.'],tasks:[['SSH 服务实例','SSH service instances','谨防关闭管理通路。','Avoid locking out your management access.']],links:[['授权密钥','Authorized keys','admin/system/admin/sshkeys','shield']]},
 uhttpd:{title:['Web 管理访问','Web administration access'],desc:['配置 Web 访问设置；重新配置监听或协议可能中断会话。','Configure Web management settings; listener or protocol changes may interrupt the session.'],tasks:[['HTTP / HTTPS','HTTP / HTTPS','','']],links:[['管理与安全','Administration & security','admin/system/admin','shield']]},
 mounts:{title:['存储与挂载','Storage & mounts'],desc:['查看实际块设备和挂载点，管理 fstab 与文件系统挂载。','Inspect actual block devices and mount points, and manage fstab and filesystem mounts.'],tasks:[['存储状态','Storage status','',''],['挂载配置','Mount configuration','不要卸载正作为系统 overlay 使用的设备。','Do not unmount a device providing the system overlay.']],links:[['USB 扩展','USB & storage','admin/system/usb','usb']]},
 leds:{title:['指示灯管理','LEDs'],desc:['仅呈现设备实际可用的 LED 与触发器。','Only available hardware LEDs and triggers are shown.'],tasks:[['LED 触发器','LED triggers','','']],links:[]},
 flash:{title:['备份与更新','Backup & update'],desc:['优先查看安全更新；备份、恢复、上传固件和引导区维护保持独立。','Discover safe updates first; keep backup, restore, firmware upload and bootloader maintenance separate.'],tasks:[['配置备份、恢复与手动刷写','Backup, restore and manual firmware','请先备份重要配置；上传和恢复仍使用原生校验、确认与回滚保护。','Back up important configuration; upload and restore retain native checks and confirmation.'],['备份文件清单','Backup file selection','','']],links:[['软件包管理','Package manager','admin/system/package-manager','box']]},
 packages:{title:['软件包','Packages'],desc:['查看真实 flash /overlay 空间及安装状态。更新索引与安装个别签名软件包；不执行整机滚动升级。','Inspect actual overlay space and package state. Update indexes and install individually signed packages; do not perform rolling system upgrades.'],tasks:[['空间与软件源','Space and repositories','软件包和固件更新复用同一个 HTTP 代理。','Package and firmware updates use the same HTTP proxy.'],['软件包目录','Package catalog','','']],links:[['软件源公钥','Repository public keys','admin/system/admin/repokeys','shield'],['界面兼容性','UI compatibility','admin/system/compatibility','box']]}
};
async function adapt(node,kind){
 const spec=designs[kind];
 if(!node||!spec)throw new Error('Unsupported integrated system page');
 const tree=await ui.menu.load().catch(()=>null);
 const links=actions(...(spec.links||[]).map(([z,e,path,ico])=>tree?link(tree,t(z,e),path,ico):null));
 // A fragment must be retained temporarily as an element for layout.
 const map=node.nodeType===11?el('div',{},node):node;
 const title=map.querySelector(':scope > h2, :scope > h1');
 if(title)title.remove();
 const descr=map.querySelector(':scope > .cbi-map-descr');
 if(descr)descr.remove();
 if(kind==='flash'){
  const update=map.querySelector(':scope > #ponwrt-update'),boot=map.querySelector(':scope > #ponwrt-uboot');
  if(update){const n=card(t('在线固件更新','Online firmware update'),t('根据匹配机型、固定版本和签名校验获取更新。','Retrieve a board-matched, versioned, verified firmware update.'),update);map.insertBefore(n,map.firstChild);}
  // The U-Boot implementation renders a guarded status/backup (never a fake flash button).
  if(boot)map.append(card(t('引导程序保护','Bootloader protection'),t('按严格的设备和分区识别决定是否允许备份。','Backup is available only after strict board and partition identification.'),boot));
 }
 if(kind==='packages'){
  // Keep native tab selectors adjacent to package tables and preserve callback wiring.
  const tab=map.querySelector(':scope > ul.mode');
  const sections=Array.from(map.children).filter(x=>x.matches('.cbi-section'));
  const place=document.createComment('package controls slot');
  if(sections[0])sections[0].replaceWith(place);
  if(sections[0]){
   const task=spec.tasks[0],box=card(t(task[0],task[1]),t(task[2],task[3]),sections[0]);
   if(place.parentNode)place.replaceWith(box);else map.insertBefore(box,tab||map.firstChild);
  }
  if(sections[1]&&tab){const group=card(t('软件包目录','Package catalog'),'',[tab,sections[1]]);map.append(group);}
 }else{
  const sections=Array.from(map.children).filter(n=>n.matches('.cbi-section,.cbi-section-node'));
  sections.forEach((s,i)=>{
   const v=spec.tasks[Math.min(i,spec.tasks.length-1)];
   const marker=document.createComment('integrated task section');s.replaceWith(marker);
   marker.replaceWith(card(t(v[0],v[1]),i===0?t(v[2],v[3]):'',s));
  });
 }
 return layout(header(t(spec.title[0],spec.title[1]),t(spec.desc[0],spec.desc[1]),links),map);
}
function present(spec,kind){
 if(typeof spec.render!=='function')throw new Error('Expected native view render');
 const render=spec.render;
 spec.render=async function(...args){return adapt(await render.apply(this,args),kind);};
 return spec;
}
return baseclass.extend({present,adapt});
