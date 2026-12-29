'use strict';
'require view';
'require fs';
'require ponwrt.maintenance as m';
const {tr:t,el,button,card,header,layout,writable,confirm,failure,success}=m;
const dir='/etc/apk/keys/';
const protectedName=/^(?:daeuniverse\.pem|immortalwrt-snapshots\.pem|openwrt(?:-snapshots|-\d+(?:\.\d+)+)?\.pem|local-public-key\.pem|public-key\.pem|ponwrt-lucky-v1\.pem|d310c6f2833e97f7)$/i;
function pem(text){
 const match=text.trim().match(/^-----BEGIN PUBLIC KEY-----\s+([A-Za-z0-9+/=\r\n]+)\s+-----END PUBLIC KEY-----$/);
 if(!match||text.length>8192)return null;
 try{let b=atob(match[1].replace(/\s/g,''));if(b.length<32||b.charCodeAt(0)!==0x30)return null;
 // Verify strict DER envelope length. APK enforces the actual asymmetric signature.
 let len=b.charCodeAt(1),off=2;if(len&128){let n=len&127;if(!n||n>3||b.length<off+n)return null;len=0;while(n--)len=len*256+b.charCodeAt(off++);}
 if(off+len!==b.length)return null;return '-----BEGIN PUBLIC KEY-----\n'+btoa(b).match(/.{1,64}/g).join('\n')+'\n-----END PUBLIC KEY-----\n';
 }catch(e){return null;}
}
async function get(){
 let entries=await fs.list(dir);if(!Array.isArray(entries))throw new Error(t('密钥目录不可读。','Key directory unavailable.'));
 return Promise.all(entries.filter(e=>e.type==='file'&&/^[A-Za-z0-9_.-]{1,128}$/.test(e.name)&&e.name!=='..'&&e.name!=='.').map(async e=>({name:e.name,body:await fs.read(dir+e.name)})));
}
return view.extend({
 async load(){return get().then(keys=>({keys})).catch(error=>({error}));},
 render(d){
  let keys=d.keys??[],busy=false;
  const list=el('div',{}),status=el('p',{role:'status',class:'pg-muted'});
  const input=el('textarea',{rows:6,class:'pg-maint-code','aria-label':t('软件源 PEM 公钥','Repository PEM public key'),placeholder:'-----BEGIN PUBLIC KEY-----',disabled:!writable()||!!d.error||null});
  const importKey=el('input',{type:'file',accept:'.pem,.pub,text/plain','aria-label':t('导入软件源公钥','Import repository public key'),disabled:!writable()||!!d.error||null});
  const norm=s=>s.replace(/\s+/g,'');
  function draw(){
   list.replaceChildren(...keys.map(k=>el('div',{class:'pg-maint-key'},el('div',{},el('strong',{},k.name),el('small',{class:'pg-maint-sub'},protectedName.test(k.name)?t('固件内置信任，不可移除','Built-in trust; protected'):t('用户添加的信任','User-added trust')),
    el('details',{},el('summary',{},t('显示公钥','Show public key')),el('pre',{class:'pg-maint-code'},k.body))),button(t('移除','Remove'),()=>confirm(t('移除公钥？','Remove public key?'),t('由该密钥签名的软件包可能将无法验证。','Packages signed by this key may no longer verify.')+' '+k.name,async()=>{
      if(protectedName.test(k.name)||!writable()||busy)return;busy=true;try{const fresh=await get(),actual=fresh.find(x=>x.name===k.name);if(!actual||actual.body!==k.body)throw new Error(t('密钥列表已改变。','Key list changed.'));
      await fs.remove(dir+k.name);keys=await get();draw();}finally{busy=false;}
     }),false,protectedName.test(k.name)||!writable()||busy))));
   status.textContent=d.error?t('无法读取密钥；不允许修改。','Unable to read keys; editing disabled.'):String(keys.length)+t(' 个信任密钥',' trust keys');
  }
  importKey.addEventListener('change',async()=>{try{const f=importKey.files[0];if(!f)return;if(f.size>8192)throw new Error(t('文件过大。','File too large.'));input.value=await f.text();}catch(e){failure(e);}});
  const add=button(t('审核并导入','Review and import'),()=>{
   const key=pem(input.value);if(!key)return failure(new Error(t('仅接受有效 DER 外封装的 PEM PUBLIC KEY，不接受私钥、证书或 URL。','Use a PEM PUBLIC KEY with a valid DER envelope; do not provide a private key, certificate, or URL.')));
   return confirm(t('添加新的软件源信任？','Add a new repository trust key?'),t('以后使用此公钥校验的包可能以 root 安装。请从可信供应商独立核对密钥指纹。','Packages signed by the corresponding key may install as root. Independently verify its fingerprint with the trusted vendor.'),async()=>{
    if(d.error||busy||!writable())return;busy=true;try{const fresh=await get();if(fresh.some(k=>norm(k.body)===norm(key)))throw new Error(t('相同公钥已存在。','Duplicate public key.'));
     const rnd=crypto.getRandomValues(new Uint8Array(12));const filename='user-'+Array.from(rnd,x=>x.toString(16).padStart(2,'0')).join('')+'.pem';
     if(fresh.some(k=>k.name===filename))throw new Error('Key filename conflict');
     await fs.write(dir+filename,key,384);if(await fs.read(dir+filename)!==key)throw new Error(t('回读验证失败。','Read-back check failed.'));
     keys=await get();input.value='';importKey.value='';draw();success(t('公钥已导入。','Public key imported.'));
    }finally{busy=false;}
   });
  },true,!!d.error||!writable());
  draw();return layout(header(t('软件源公钥','Repository public keys'),t('APK 仍强制验证软件包签名。这里只管理当前信任的公钥。','APK signature verification remains mandatory. This page only manages trusted public keys.')),
   card(t('信任清单','Trusted keys'),t('内置信任不能在此删除。用户添加的信任可以显式删除。','Built-in trust cannot be removed here; user-added trust may be removed explicitly.'),[status,list]),
   card(t('导入供应商公钥','Import vendor key'),t('从可信来源获得公钥后选择 PEM 文件或粘贴内容；不会自动访问输入的 URL。','Choose a PEM file or paste a key from a trusted vendor. No input URL is fetched automatically.'),[importKey,input,add]));
 },handleSave:null,handleSaveApply:null,handleReset:null
});
