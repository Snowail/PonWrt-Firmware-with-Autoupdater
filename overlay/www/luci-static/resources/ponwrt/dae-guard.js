'use strict';
'require baseclass';
'require rpc';
'require ui';
const check=rpc.declare({object:'ponwrt.dae_guard',method:'check',params:['path'],expect:{'':{}}});
const draft=rpc.declare({object:'ponwrt.dae_guard',method:'draft',params:['text'],expect:{'':{}}});
const message='DAE 必须在主配置 routing { ... } 首条有效路由规则中包含无条件的 pname(smartdns) -> must_direct；不能仅匹配 53 端口，也不能放在可能抢先匹配的规则后。';
const rule='pname(smartdns) -> must_direct';
async function verify(result){let r;try{r=await result;}catch(e){}if(r?.ok===true)return true;ui.showModal('SmartDNS 绕行规则检查未通过',[E('p',{},message),E('p',{},'请复制下列规则到主配置 routing 部分开头，再保存。不会自动改写现有规则。'),E('textarea',{readonly:true,rows:2,style:'width:100%'},rule),E('div',{class:'right'},E('button',{class:'btn cbi-button','click':ui.hideModal},'返回检查'))]);return false;}
return baseclass.extend({check:path=>verify(check(path)),draft:text=>verify(draft(text)),rule});
