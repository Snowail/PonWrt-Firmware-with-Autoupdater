'use strict';
'require view';
'require ui';
'require rpc';
'require ponwrt.page as pg';
'require ponwrt.controls as controls';
'require ponwrt.maintenance as maintenance';
const tr=maintenance.tr;
const status=rpc.declare({object:'ponwrt.account',method:'status'});
const alias=rpc.declare({object:'ponwrt.account',method:'alias',params:['alias','old']});
const password=rpc.declare({object:'ponwrt.account',method:'password',params:['old','new','confirm']});
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const text=x=>document.createTextNode(String(x??''));
const message={
 invalid:tr('请求无效。','Invalid request.'),
 session:tr('当前登录会话已失效，请重新登录。','Your session expired; sign in again.'),
 reauth:tr('当前密码不正确。','The current password is incorrect.'),
 unsupported:tr('该账号不支持此操作，请使用专业模式。','This account type cannot be managed here. Use Professional mode.'),
 collision:tr('用户名格式无效或与现有账号冲突。','Invalid or already used management name.'),
 policy:tr('新密码不一致、与当前相同或未满足密码安全要求。','Passwords differ, match the old password, or fail the password policy.'),
 conflict:tr('别名配置已变更或不安全，请重新读取。','The alias configuration changed or is unsafe. Refresh first.'),
 busy:tr('有另一项账号操作正在进行。','Another account operation is in progress.'),
 password_failed:tr('密码未能更新，原账户仍保留。','Password could not be changed; the original account is retained.'),
 rollback_failed:tr('无法确认密码更新或回滚结果。请保留当前管理会话，并通过本地管理确认密码，不要退出。','Unable to verify password update or rollback. Keep this session open and check credentials locally.'),
 internal:tr('无法完成安全账号操作。','Unable to complete the secure account operation.')
};
function input(id,type,disabled,auto,value=''){
 const n=E('input',{id,type,autocomplete:auto,disabled:disabled?true:null,maxlength:type==='password'?512:32});
 n.value=value;return n;
}
return view.extend({handleSave:null,handleSaveApply:null,handleReset:null,
 load(){return Promise.all([status().catch(()=>({ok:false,error:'session'})),access('ubus','ponwrt.account','alias').catch(()=>false),access('ubus','ponwrt.account','password').catch(()=>false)]);},
 render([state,canAlias,canPassword]){
  let data=state||{},busy=false;
  const root=E('div',{class:'pg-account-view'},[E('link',{rel:'stylesheet',href:L.resource('ponwrt/maintenance.css')+'?v='+encodeURIComponent(L.env.resource_version||'3')}),pg.header(tr('我的账号','My account'),tr('只管理当前登录的账号。系统用户、UID 与其他账号不会被改动。','Manage only the currently signed-in account. System users, UIDs and other accounts are not renamed.'))]);
  if(!data.ok){root.append(pg.card(tr('账号信息不可用','Account unavailable'),null,[E('p',{class:'alert-message warning'},message[data.error]||message.internal)]));return root;}
  const user=E('span',{class:'pg-metric'},[text(data.alias||data.username)]);
  const identity=pg.card(tr('当前登录账号','Current account'),null,[user,E('p',{class:'pg-muted'},data.username==='root'?tr('管理别名仅用于网页登录，系统 root 身份与 root 救援登录始终保留。','The management alias only changes web login; native root identity and root recovery login remain available.'):tr('使用当前已认证的原生账号，不操作其他用户。','Uses the native authenticated account, never another user.'))]);
  root.append(identity);
  const aliasWrite=!!L.hasViewPermission()&&canAlias===true&&data.aliasSupported===true;
  const pwWrite=!!L.hasViewPermission()&&canPassword===true&&data.passwordSupported===true;
  const an=input('pg-account-alias','text',!aliasWrite,'username',data.alias||data.username);
  an.spellcheck=false;an.autocapitalize='none';an.maxLength=32;
  const ao=input('pg-account-alias-old','password',!aliasWrite,'current-password');
  const po=input('pg-account-old','password',!pwWrite,'current-password');
  const np=input('pg-account-new','password',!pwWrite,'new-password');
  const cp=input('pg-account-confirm','password',!pwWrite,'new-password');
  np.maxLength=128;cp.maxLength=128;
  const result=E('p',{role:'status','aria-live':'polite',class:'pg-muted'});
  const say=(msg,good)=>{result.textContent=msg;result.className=good?'alert-message success':'alert-message warning';};
  let ab,pb;
  async function submit(which){
   if(busy||!L.hasViewPermission()||(which==='alias'?!aliasWrite:!pwWrite))return;
   if(which==='alias'&&!/^[a-z][a-z0-9_-]{2,31}$/.test(an.value)){say(message.collision,false);return;}
   if(which==='password'&&(np.value!==cp.value||np.value===po.value||new TextEncoder().encode(np.value).length<8||new TextEncoder().encode(np.value).length>128)){say(message.policy,false);return;}
   busy=true;ab.disabled=pb.disabled=true;
   try{
    let pending;
    if(which==='alias'){const old=ao.value;ao.value='';pending=alias(an.value,old);}
    else {const old=po.value,pw=np.value,confirm=cp.value;po.value=np.value=cp.value='';pending=password(old,pw,confirm);}
    const res=await pending;
    if(!res||res.ok!==true){say(message[res?.error]||message.internal,false);return;}
    if(which==='alias'){user.textContent=res.alias;an.value=res.alias;say(tr('管理用户名已更新。可以使用新别名或 root 登录，密码保持不变。','Management name updated. Sign in with the alias or root; your password is unchanged.'),true);}
    else say(tr('密码已验证更新。当前会话保留；下次登录使用新密码。','Password updated and verified. This session remains active; use the new password at next sign-in.'),true);
   }catch(e){say(message.internal,false);}
   finally{busy=false;ab.disabled=!aliasWrite;pb.disabled=!pwWrite;}
  }
  ab=controls.button(tr('更新管理用户名','Update management name'),{kind:'primary',disabled:!aliasWrite,onClick:()=>submit('alias')});
  pb=controls.button(tr('更新我的密码','Update my password'),{kind:'primary',disabled:!pwWrite,onClick:()=>submit('password')});
  const aliasCard=pg.card(tr('管理用户名','Management name'),tr('3–32 位小写字母、数字、下划线或短横线，以字母开头；填 root 恢复默认。','3–32 lowercase letters, numbers, underscores or hyphens, beginning with a letter. Enter root to restore default.'),[
   controls.field(tr('网页登录用户名','Web login username'),an),
   controls.field(tr('当前密码','Current password'),ao,{hint:tr('若设备此前未设置密码，可留空。','Leave blank only if this device has no existing password.')}),
   data.aliasConflict?E('p',{class:'alert-message warning'},tr('已保存的别名不可用或与原生账户冲突；原生 root 登录仍可用。','The saved alias is unsafe or collides with a native account; root login is still available.')):null,
   !data.aliasSupported?E('p',{class:'pg-muted'},tr('当前账号不支持修改管理别名。','Management alias is unavailable for this account.')):null,
   E('div',{class:'pg-toolbar-row'},ab)].filter(Boolean));
  const pwCard=pg.card(tr('修改我的密码','Change my password'),tr('至少 8 个字符，仍须满足设备现有密码策略。不要与其他账号共用密码。','At least 8 characters and the device password policy still applies.'),[
    controls.field(tr('当前密码','Current password'),po),controls.field(tr('新密码','New password'),np),controls.field(tr('再次确认新密码','Confirm new password'),cp),
    !data.passwordSupported?E('p',{class:'alert-message warning'},tr('此原生账号使用其他认证方式，普通模式不修改其密码。请使用专业模式。','This native account uses another authentication method; use Professional mode.')):null,
    E('div',{class:'pg-toolbar-row'},pb)].filter(Boolean));
  root.append(E('div',{class:'pg-grid pg-account-grid'},[aliasCard,pwCard]),result);return root;
 }
});
