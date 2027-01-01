'use strict';
'require view';
'require ponwrt.page as page';
'require ponwrt.network-page as net';
'require ponwrt.basic.access as wan';
return view.extend({handleSave:null,handleSaveApply:null,handleReset:null,load(){return wan.load().catch(()=>[{},{}]);},render(data){return E('div',{class:'pg-basic-network'},[net.styles(),page.header(net.tr('宽带接入','Broadband'),net.tr('设置运营商上网参数，保留现有局域网与光路注册。','Configure ISP internet access while retaining LAN and optical registration.')),net.section('network',net.tr('上网设置','Internet settings'),null,[wan.render(data,{inlineRegistration:true})])]);}});
