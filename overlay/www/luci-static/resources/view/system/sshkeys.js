'use strict';
'require view';
'require ui';
'require ponwrt.maintenance as m';
// A public key manager which never rewrites or discards comments/restricted/unknown existing keys.
const {tr:t,el,button,confirm,card,taskTitle,statusBadge,header,layout,read,compareWrite,writable,failure,success,display}=m;
const path='/etc/dropbear/authorized_keys';
const KEY=/^(ssh-rsa|ssh-ed25519|ecdsa-sha2-nistp(?:256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com)\s+([A-Za-z0-9+/]+={0,2})(?:[ \t]+([^\r\n]*))?$/;
function decode(line){
 const match=line.match(KEY); if(!match||line.length>8192||/[\x00-\x1f\x7f]/.test(line.replace(/\t/g,'')))return null;
 let b;try{b=atob(match[2]);}catch(_){return null;}let pos=0;
 const chunk=()=>{if(pos+4>b.length)throw 0;let n=b.charCodeAt(pos)*16777216+b.charCodeAt(pos+1)*65536+b.charCodeAt(pos+2)*256+b.charCodeAt(pos+3);pos+=4;if(!n||n>b.length-pos)throw 0;const s=b.slice(pos,pos+n);pos+=n;return s;};
 try{
  const type=chunk();if(type!==match[1])return null;
  if(type==='ssh-rsa'){const e=chunk(),n=chunk();if(e.length>8||n.length<128)return null;}
  else if(type.includes('ecdsa-sha2-')){const curve=chunk(),point=chunk(),n={nistp256:65,nistp384:97,nistp521:133}[curve];if(!type.includes(curve)||!n||point.length!==n||point.charCodeAt(0)!==4)return null;if(type.startsWith('sk-'))chunk();}
  else {if(chunk().length!==32)return null;if(type.startsWith('sk-'))chunk();}
  if(pos!==b.length)return null;
  return {line,type,id:match[1]+' '+btoa(b),note:match[3]||''};
 }catch(_){return null;}
}
return view.extend({
 async load(){try{return {raw:await read(path,'')};}catch(e){return{error:e};}},
 render(d){
  const input=el('textarea',{rows:4,class:'pg-maint-code','aria-label':t('SSH 公钥','SSH public keys'),placeholder:'ssh-ed25519 AAAA… user@computer',disabled:!writable()||!!d.error||null});
  const chooser=el('input',{type:'file',accept:'.pub,text/plain','aria-label':t('导入公钥文件','Import public key file'),disabled:!writable()||!!d.error||null});
  const items=el('div',{}),note=el('p',{class:'pg-muted',role:'status'});let raw=d.raw??'',busy=false;
  function lines(){return raw.split('\n');}
  function renderKeys(){
   const all=lines(),entries=all.map((line,i)=>({line,i,key:decode(line.trim())})).filter(x=>x.line.trim()&&!x.line.trimStart().startsWith('#'));
   items.replaceChildren(...entries.map(({line,i,key})=>
    el('div',{class:'pg-maint-key'},el('div',{},el('b',{},key?.note||key?.type||t('原有受限或未识别的行','Existing restricted or unrecognized entry')),
      el('small',{class:'pg-maint-sub'},key?.type||t('原样保留','Preserved as-is')),el('code',{},line)),
      button(t('移除','Remove'),()=>confirm(t('移除公钥','Remove key'),t('确认移除此行，其他行保持不变？请确保仍能登录。','Remove this entry only? Ensure another login method remains.'),async()=>{
         const next=lines();if(next[i]!==line)throw new Error(t('列表已变化。','The list changed.'));
         next.splice(i,1);await save(next.join('\n'));
      }),false,!writable()||busy))));
   const label=d.error?t('公钥读取失败','Unable to read keys'):entries.length?t('已授权条目：','Authorized entries: ')+entries.length:t('尚无公钥','No authorized keys');
   note.replaceChildren(statusBadge(label,d.error?'warn':'unknown'));
   if(d.error)note.append(el('span',{},t(' 已禁用修改。',' Editing is disabled.')));
  }
  async function save(next){
   if(d.error||busy||!writable())return;busy=true;
   try{if(next.length>131072)throw new Error(t('公钥文件过大。','Authorized keys file too large.'));await compareWrite(path,raw,next,384);raw=next;success(t('已保存并核对。','Saved and verified.'));}
   finally{busy=false;renderKeys();}
  }
  function add(){
   const src=input.value.trim();if(!src||src.length>65536)return failure(new Error(t('需要小于 64 KiB 的 OpenSSH 公钥。','Supply OpenSSH public keys under 64 KiB.')));
   const incoming=src.split(/\r?\n/).filter(x=>x.trim()&&!x.trimStart().startsWith('#')).map(x=>decode(x.trim()));
   if(!incoming.length||incoming.some(x=>!x))return failure(new Error(t('公钥无效。不接受私钥或新带限制选项的行。','Invalid public key. Private keys or new restricted lines are not accepted.')));
   const existing=new Set(lines().map(x=>decode(x.trim())?.id).filter(Boolean));
   // Check public blob even on existing lines with authorized_keys options so we do not
   // add the same restricted public key again with wider privileges.
   for(const line of lines())for(const key of incoming)if(line.includes(key.id))existing.add(key.id);
   if(incoming.some(x=>{if(existing.has(x.id))return true;existing.add(x.id);return false;}))return failure(new Error(t('存在相同公钥，未修改文件。','A duplicate public key exists; nothing was changed.')));
   return confirm(t('授权公钥','Authorize public keys'),t('将允许持有相应私钥的用户登录路由器。现有受限行和注释保留。','Holders of the matching private keys may log in. Existing restricted entries and comments remain.'),async()=>{
    await save(raw+(raw&&!raw.endsWith('\n')?'\n':'')+incoming.map(x=>x.line).join('\n')+'\n');input.value='';chooser.value='';
   },t('授权','Authorize'));
  }
  chooser.addEventListener('change',async()=>{try{const f=chooser.files[0];if(!f)return;if(f.size>65536)throw new Error(t('文件大于 64 KiB。','File exceeds 64 KiB.'));input.value=await f.text();}catch(e){failure(e);}});
  renderKeys();
  return layout(header(t('SSH 公钥','SSH public keys'),t('添加或移除明确选择的公钥。私钥始终留在你的设备上。','Add or remove selected public keys. Keep the private key on your own device.')),
   card(taskTitle('shield',t('已授权的密钥','Authorized keys')),t('不要在验证新登录前删除最后一个可用的公钥。','Do not remove the last working key until a new login is verified.'),[note,items]),
   card(taskTitle('terminal',t('新增授权','Add authorization')),t('可粘贴 OpenSSH 公钥或选择 .pub 文件；导入只填入预览，确认后才写入。','Paste OpenSSH public keys or choose a .pub file; importing only fills the preview until confirmed.'),[chooser,input,button(t('检查并授权','Review and authorize'),add,true,!!d.error||!writable())]));
 },handleSave:null,handleSaveApply:null,handleReset:null
});
