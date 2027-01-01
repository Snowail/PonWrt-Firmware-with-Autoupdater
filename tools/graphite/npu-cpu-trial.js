// Above-stock maximum is the native, boot-lifetime cpufreq policy. The old
// raw PLL RPCs remain removed from the page and release-gated in the backend.
function renderOcControls(st) {
 var zh=/^zh/i.test(document.documentElement?.lang||'');
 var t=function(c,e){return zh?c:e;};
 var latest=st||{},busy=false,dirty=false;
 var range=E('input',{type:'range',id:'anpu-oc-input',min:'1200',max:'1400',step:'50',value:'1200','aria-label':t('CPU 最大频率','CPU maximum frequency')});
 range.value='1200';
 var value=E('strong',{'class':'pg-metric-number','id':'anpu-oc-selection'},'1200 MHz');
 var temp=E('strong',{'id':'anpu-oc-temperature'},'—'),
     actual=E('strong',{'id':'anpu-oc-current-max'},'—'),
     state=E('span',{'class':'pg-state-chip','data-tone':'warn'},[E('i',{'class':'pg-state-dot'}),E('span',{'id':'anpu-oc-state'},t('试用暂未开放','Trial not available'))]);
 var statetext=state.children[1];
 var limits=E('div',{'class':'pg-cpu-trial-ticks'},[1200,1250,1300,1350,1400].map(function(n){return E('small',{},String(n));}));
 var caption=E('div',{'class':'pg-cpu-trial-label'},[E('label',{'for':'anpu-oc-input','class':'pg-field-label'},t('CPU 最大频率','CPU maximum frequency')),value]);
 var explanation=E('p',{'class':'pg-muted'});
 var action=E('button',{'id':'anpu-oc-apply','type':'button','class':'anpu-btn'},t('应用','Apply'));
 var recovery=E('span',{'class':'pg-state-chip','data-tone':'good'},[E('i',{'class':'pg-state-dot'}),t('重启恢复默认','Resets on reboot')]);
 var detail=E('div',{'id':'anpu-advanced-oc','class':'pg-cpu-trial'},[
   E('div',{'class':'pg-section-head'},[E('h3',{},[pgIcons.node('chip'),t('CPU 超频控制','CPU overclock control')]),state]),
   explanation,
   E('div',{'class':'pg-cpu-trial-grid'},[
     E('div',{'class':'pg-cpu-trial-control'},[caption,range,limits,E('div',{'class':'pg-control-row'},[action])]),
     E('div',{'class':'pg-cpu-trial-facts'},[
       E('div',{'class':'pg-control-row'},[E('span',{'class':'pg-field-label'},t('当前频率上限','Current frequency limit')),actual]),
       E('div',{'class':'pg-control-row'},[E('span',{'class':'pg-field-label'},t('CPU 温度','CPU temperature')),temp]),
       E('div',{'class':'pg-control-row'},[E('span',{'class':'pg-field-label'},t('恢复机制','Recovery')),recovery])
     ])
   ])
 ]);
 function eligible(now){return now?.oc_available===true&&now.oc_min_mhz===1200&&now.oc_max_mhz===1400&&now.oc_step_mhz===50&&(now.oc_active===true||now.oc_active===false);}
 function selected(){var n=Number(range.value);return Number.isSafeInteger(n)&&n>=1200&&n<=1400&&n%50===0?n:0;}
 function safeTemp(now){return typeof now?.cpu_temp==='number'&&now.cpu_temp>=10&&now.cpu_temp<=65;}
 function valid(now){var n=selected();return writePermission()&&eligible(now)&&n>0&&(n===1200||safeTemp(now));}
 function controls(){
   var n=selected();value.textContent=String(n||1200)+' MHz';
   range.disabled=busy||!writePermission()||!eligible(latest);
   action.disabled=busy||!valid(latest)||(!latest.oc_active&&n===1200&&latest.cpu_max_freq===1200000)||(latest.oc_active===true&&n*1000===latest.cpu_max_freq);
   action.textContent=n===1200?t('恢复默认','Restore default'):t('应用超频','Apply boost');
 }
 function sync(now){
   latest=now||{};
   var mhz=latest.cpu_max_freq,c=latest.cpu_temp;
   actual.textContent=Number.isFinite(mhz)&&mhz>0?String(Math.round(mhz/1000))+' MHz':'—';
   temp.textContent=Number.isFinite(c)&&c>0&&c<=125?String(c)+' °C':'—';
   if(eligible(latest)){
     statetext.textContent=latest.oc_active?t('超频已启用','Boost enabled'):t('默认频率','Default frequency');
     explanation.textContent=t('默认 1200 MHz，每档 50 MHz。开启后仅本次开机生效，恢复 1200 MHz 或重启可退出超频。CPU 温度在 10–65℃ 时可提高上限。','Default 1200 MHz, 50 MHz steps. Boost lasts until reboot; restore 1200 MHz or reboot to exit. Raise the limit at 10–65°C.');
     if(!dirty&&Number.isFinite(mhz)&&mhz>=1200000&&mhz<=1400000)range.value=String(Math.round(mhz/1000));
   }else{
     statetext.textContent=t('暂未开放','Unavailable');
     explanation.textContent=t('标准 Nokia MD 安装匹配的 Graphite U-Boot 与支持超频的固件后可配置。','Requires the matching Graphite U-Boot and boost-capable firmware on standard Nokia MD.');
   }
   controls();
 }
 function apply(n){
   if(!valid(latest)||n!==selected()||busy)return;
   busy=true;controls();
   callSetMaxFreq(n*1000).then(ensureOk).then(function(){
     dirty=false;
     ui.addNotification(null,E('p',{},n===1200?t('已恢复 1200 MHz','Restored 1200 MHz'):t('最高频率已设置为 ','Maximum frequency set to ')+n+' MHz'),'info');
   }).catch(cpuError).then(refreshCpuNow).finally(function(){busy=false;controls();});
 }
 range.addEventListener('input',function(){dirty=true;controls();});
 action.addEventListener('click',function(){
  if(action.disabled||!valid(latest))return;
  var n=selected();
  if(n===1200){apply(n);return;}
  ui.showModal(t('确认超频','Confirm boost'),[
    E('p',{},t('将本次开机的 CPU 最高频率设为 ','Set the maximum CPU frequency for this boot to ')+n+' MHz。'),
    E('p',{},t('重启后恢复默认 1200 MHz。','Reboot restores the default 1200 MHz.')),
    E('div',{'class':'right'},[
      E('button',{'class':'btn','click':function(){ui.hideModal();}},t('取消','Cancel')),
      E('button',{'class':'btn cbi-button-action','click':function(){ui.hideModal();apply(n);}},t('确定','Confirm'))
    ])
  ]);
 });
 detail._anpuSync=sync;sync(st);
 return detail;
}
