// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require ui';
'require ponwrt.basic.service as b';

const codes=[12,60,61];
const arr=v=>Array.isArray(v)?v:[];
const names=v=>arr(v).map(r=>typeof r==='string'?r:r?.name);
function selectPon(rows,val){
 return b.choose([['','请选择'],...arr(rows).map(r=>typeof r==='string'?[r,r]:[r.name,r.device?r.name+'（'+r.device+'）':r.name])],val||(rows?.length===1?names(rows)[0]:''));
}
function cidr(raw){
 const a=raw.trim().split('/'),ip=b.ipv4(a[0]);
 if(a.length!==2||!ip||!b.integer(a[1],1,32))return null;
 const n=+a[1],value=ip.reduce((v,x)=>v*256+x,0),size=2**(32-n),net=Math.floor(value/size)*size;
 return [24,16,8,0].map(shift=>(net>>>shift)&255).join('.')+'/'+n;
}
function prefixes(label,current,write,minPrefix=1){
 let values=arr(current).filter(v=>typeof v==='string').slice();
 const body=E('div',{class:'pg-iptv-native-prefixes'}),note=E('div',{class:'pg-basic-muted','aria-live':'polite'});
 function render(){
  body.replaceChildren(...(values.length?values.map(v=>E('span',{class:'pg-iptv-native-prefix'},[E('span',{},v),E('button',{type:'button','aria-label':'删除 '+label+' '+v,disabled:!write||null,click:()=>{values=values.filter(x=>x!==v);render();}},'×')])):[b.empty('尚未添加地址')]));
  note.textContent=values.length?'已添加 '+values.length+' 个地址段':'';
 }
 const add=b.button('添加 / 粘贴'+label,()=>{
  const input=b.area('','每行一个 IPv4 CIDR，例如 192.0.2.0/24',5),error=E('p',{class:'pg-basic-muted',role:'alert'});
  const apply=b.button('添加',()=>{
   const entries=input.value.split(/[\s,，;；]+/).filter(Boolean),parsed=entries.map(cidr);
   if(!entries.length||parsed.some(x=>!x)){error.textContent='请输入有效 IPv4 CIDR，例如 192.0.2.0/24。';return;}
   const next=[...new Set([...values,...parsed])];
   if(next.some(v=>+v.split('/')[1]<minPrefix)){error.textContent='请填写 /'+minPrefix+' 或更精确的网段。';return;}
   if(next.length>8){error.textContent='最多添加 8 个地址段，请合并或删除多余网段。';return;}
   values=next;render();ui.hideModal();
  },true,write);
  ui.showModal('添加'+label,[b.field(label,input,'可一次粘贴多个地址段。'),error,b.actions(b.button('取消',()=>ui.hideModal()),apply)]);
 },'add',write);
 render();
 return {node:E('div',{class:'pg-iptv-native-list'},[body,note,b.actions(add)]),read:()=>values.slice()};
}
function options(current,write){
 const by=new Map(arr(current).map(o=>[Number(o.code),o]));
 let add;const values=new Map(),rows=E('div',{class:'pg-iptv-native-options'});
 function render(){
  rows.replaceChildren(...([...values.values()].map(o=>b.row('Option '+o.code,({12:'设备主机名',60:'厂商标识',61:'客户端标识'})[o.code]+' · '+(o.format==='hex'?'HEX':'文本'),[
   b.button('编辑',()=>edit(o.code),false,write),
   b.button('删除',()=>{values.delete(o.code);render();},'danger',write)
  ],{icon:'settings'}))));
  if(!values.size)rows.append(b.empty('未配置 DHCP 认证选项'));
  if(add)add.disabled=!write||values.size>=codes.length;
 }
 function edit(code){
  const old=values.get(code),available=codes.filter(c=>!values.has(c)||c===code);
  const type=b.choose(available.map(c=>[c,'Option '+c+' · '+({12:'主机名',60:'厂商标识',61:'客户端标识'})[c]]),code||available[0]);
  type.disabled=!write||!!code;
  const format=b.choose([['text','文本'],['hex','十六进制（HEX）']],old?.format||'text');
  const value=b.input(old?.value||'','运营商提供的认证内容','password',510);
  const error=E('p',{class:'pg-basic-muted',role:'alert'});
  const confirm=b.button('确定',()=>{
   const raw=value.value;
   if(!raw&&!(old&&!old.value&&format.value===old.format)){error.textContent='请输入认证内容。';return;}
   if(raw&&(format.value==='hex'?!/^(?:[0-9a-fA-F]{2}){1,255}$/.test(raw):!b.safeSecret(raw)||new TextEncoder().encode(raw).length>255)){error.textContent='请填写有效的文本或完整 HEX 字节（每字节两位）。';return;}
   const obj={code:+type.value,format:format.value,value:raw};
   values.set(+type.value,obj);render();ui.hideModal();
  },true,write);
  ui.showModal('DHCP 认证选项',[b.fields(b.field('DHCP 选项',type),b.field('内容格式',format)),b.field('认证内容',value,old&&!old.value?'留空保留已有配置。':'按运营商提供的内容填写。'),error,b.actions(b.button('取消',()=>ui.hideModal()),confirm)]);
 }
 for(const code of codes)if(by.has(code)){const old=by.get(code),o={code,format:old.format==='hex'?'hex':'text',value:typeof old.value==='string'?old.value:''};values.set(code,o);}
 add=b.button('添加 DHCP 选项',()=>edit(null),'add',write);
 render();
 return {node:E('div',{class:'pg-iptv-native-list'},[rows,b.actions(add)]),read:()=>[...values.values()].map(o=>({...o}))};
}
function build(st,write){
 const old=st.state?.native||{},pon=selectPon(st.eligible?.pon,old.pon),vid=b.input(old.vid||'','1–4094'),proto=b.choose([['dhcp','自动获取地址（DHCP）'],['pppoe','PPPoE 拨号'],['static','静态 IPv4']],old.proto||'dhcp');
 const ip=b.input(old.ipaddr||'','运营商分配的地址'),prefix=b.input(old.prefix||'','1–30'),gateway=b.input(old.gateway||'','运营商网关');
 const user=b.input(old.username||'','运营商提供的账号'),password=b.input('','运营商提供的密码','password',128);
 const mac=b.input(old.mac||'','例如 02:00:00:00:00:01');
 const dhcp=options(old.dhcp_options,write),dest=prefixes('专网地址',old.destinations,write,8);
 const dhcpFields=E('div',{},[E('h4',{},'DHCP 认证'),b.textNote('运营商要求设备认证时，添加对应的 DHCP 选项。'),dhcp.node]);
 const staticFields=b.fields(b.field('静态 IPv4',ip),b.field('前缀长度',prefix),b.field('网关',gateway));
 const pppFields=b.fields(b.field('PPPoE 账号',user,old.username_configured?'留空保留已有账号。':''),b.field('PPPoE 密码',password,old.password_configured?'留空保留已有密码。':''));
 const enabled=b.toggle('使用独立组播 VLAN',!!old.multicast,{hint:'运营商使用另一条 VLAN 提供组播直播时开启。'});
 const multi=old.multicast||{},mv=b.input(multi.vid||'','1–4094'),mp=b.choose([['dhcp','自动获取地址（DHCP）'],['static','静态 IPv4']],multi.proto||'dhcp'),mi=b.input(multi.ipaddr||'','运营商分配的地址'),ml=b.input(multi.prefix||'','1–30');
 const msrc=prefixes('组播源网络',multi.sources,write);
 const ms=b.fields(b.field('组播 IPv4',mi),b.field('组播前缀长度',ml));
 const mf=E('div',{},[b.fields(b.field('组播 VLAN',mv),b.field('地址获取方式',mp)),ms,msrc.node,b.textNote('组播源网络填写运营商源服务器的 IPv4 网段，而非频道组播地址。')]);
 function sync(){
  dhcpFields.hidden=proto.value!=='dhcp';staticFields.hidden=proto.value!=='static';pppFields.hidden=proto.value!=='pppoe';mf.hidden=!enabled.input.checked;ms.hidden=mp.value!=='static';
 }
 for(const n of [proto,mp,enabled.input])n.addEventListener('change',sync);sync();
 const node=E('div',{class:'pg-iptv-native'},[
  b.card('业务接入','填写运营商提供的 IPTV 专网接入参数。',[b.fields(b.field('PON 光口',pon),b.field('业务 VLAN',vid),b.field('接入协议',proto)),dhcpFields,pppFields,staticFields,b.field('IPTV 接口 MAC 地址',mac,'运营商绑定设备时，填写本机或本人机顶盒的 MAC 地址。')]),
  E('div',{class:'pg-iptv-native-side'},[b.card('运营商专网地址','将这里的目标地址经 IPTV 专网访问，其他流量沿用宽带。',[dest.node]),
  b.card('组播接入',null,[enabled.node,mf])])
 ]);
 function read(){
  if(!names(st.eligible?.pon).includes(pon.value)||!b.integer(vid.value,1,4094))b.fail('请选择 PON 光口并填写业务 VLAN（1–4094）。');
  const o={pon:pon.value,vid:vid.value,proto:proto.value,destinations:dest.read()};
  if(!o.destinations.length)b.fail('请添加至少一个运营商专网地址。');
  if(mac.value){if(!/^(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$/.test(mac.value)||parseInt(mac.value.slice(0,2),16)%2||mac.value==='00:00:00:00:00:00')b.fail('请输入有效 MAC 地址。');o.mac=mac.value;}
  if(proto.value==='dhcp')o.dhcp_options=dhcp.read();
  else if(proto.value==='pppoe'){
   if((!user.value&&!old.username_configured)||!b.safeSecret(user.value)||new TextEncoder().encode(user.value).length>128||(!password.value&&!old.password_configured)||!b.safeSecret(password.value)||new TextEncoder().encode(password.value).length>128)b.fail('请填写运营商提供的 PPPoE 账号和密码。');
   if(user.value)o.username=user.value;if(password.value)o.password=password.value;
  }else{
   if(!b.ipv4(ip.value)||!b.integer(prefix.value,1,30)||!b.ipv4(gateway.value))b.fail('请填写运营商提供的 IPv4 地址、前缀和网关。');
   Object.assign(o,{ipaddr:ip.value,prefix:prefix.value,gateway:gateway.value});
  }
  if(enabled.input.checked){
   if(!b.integer(mv.value,1,4094)||mv.value===vid.value)b.fail('请填写独立的组播 VLAN（1–4094）。');
   o.multicast={vid:mv.value,proto:mp.value,sources:msrc.read()};
   if(!o.multicast.sources.length)b.fail('请添加运营商提供的组播源网络。');
   if(mp.value==='static'){
    if(!b.ipv4(mi.value)||!b.integer(ml.value,1,30))b.fail('请填写组播 IPv4 和前缀。');
    Object.assign(o.multicast,{ipaddr:mi.value,prefix:ml.value});
   }
  }
  return o;
 }
 return {node,read};
}
return baseclass.extend({build,cidr});
