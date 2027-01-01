// Bounded test and live measurements; no persistence or arbitrary CPU load.
function renderStressPanel() {
 var running=false, timer=null, pending=false;
 var note=E('p',{'class':'anpu-muted'},_('Optional eight-second CPU correctness test; no persistent clock change.'));
 var canvas=E('canvas',{'width':480,'height':120,'style':'max-width:100%;height:auto','hidden':true});
 var rows=E('div',{'aria-live':'polite'});
 var profileNote=E('p',{'aria-live':'polite'},_('U-Boot profile: check local boot handoff. Persistence is not enabled.'));
 var profileCurrent=null,profileBusy=false;
 var confirm=E('button',{'type':'button','class':'cbi-button cbi-button-action','click':function(){
  if(profileBusy||!profileCurrent||profileCurrent.tested!==true||!writePermission())return;
  ui.showModal(_('Confirm this boot profile test'),[
   E('p',{},_('Confirm the successful local test after stock clock restoration. This records a RAM-only acknowledgement; no U-Boot environment is written and clocks will not be replayed.')),
   E('button',{'type':'button','class':'cbi-button','click':function(){ui.hideModal();}},_('Cancel')),
   E('button',{'type':'button','class':'cbi-button cbi-button-action','click':function(){
    if(profileBusy||!profileCurrent||profileCurrent.tested!==true||!writePermission())return;
    profileBusy=true;confirm.disabled=true;ui.hideModal();
    callConfirmBootProfile(true).then(function(r){
      if(!r||r.result!=='confirmed'||r.persistent!==false)throw new Error(_('Boot confirmation failed.'));
      return checkProfile();
    }).catch(cpuError).finally(function(){profileBusy=false;});
   }},_('Confirm local test only'))
  ]);
 }},_('Confirm local boot test'));
 confirm.disabled=true;
 function checkProfile() {
  confirm.disabled=true;profileCurrent=null;
  return callBootProfile().then(function(r){
   if(!r||r.persistent!==false||typeof r.candidate!=='boolean')throw new Error(_('Boot profile unavailable.'));
   if(!r.candidate){profileNote.textContent=_('No supported U-Boot trial request. Runtime controls only.');return;}
   if(!Number.isInteger(r.target_mhz)||r.target_mhz<1050||r.target_mhz>1600||typeof r.tested!=='boolean'||typeof r.confirmed!=='boolean')throw new Error(_('Boot profile unavailable.'));
   profileCurrent=r;profileNote.textContent=_('Candidate: %d MHz.').format(r.target_mhz)+' '+(r.confirmed?_('Local test acknowledged in RAM.'):r.tested?_('Verified local test available for confirmation.'):_('Matching local test required.'));
   confirm.disabled=!r.tested||r.confirmed||!writePermission();
  }).catch(function(){profileNote.textContent=_('Boot profile unavailable.');confirm.disabled=true;});
 }
 var check=E('button',{'type':'button','class':'cbi-button','click':checkProfile},_('Check U-Boot profile'));
 var stop=E('button',{'type':'button','class':'cbi-button cbi-button-negative','click':function(){
  if(!running||pending||!writePermission())return;
  pending=true;stop.disabled=true;
  callStopStress().then(function(r){
   if(!r||r.result!=='stop_requested')throw new Error(_('Stop request not acknowledged.'));
   note.textContent=_('Stop requested; waiting for stock clock restoration.');
  }).catch(cpuError).finally(function(){pending=false;stop.disabled=!running||!writePermission();});
 }},_('Stop CPU test'));
 stop.disabled=true;
 function renderSamples(samples) {
  if(!Array.isArray(samples)||samples.length>16)return;
  samples=samples.filter(function(p){return p&&Number.isInteger(p.second)&&p.second>=0&&p.second<=12&&Number.isInteger(p.temp_c)&&p.temp_c>=10&&p.temp_c<=65&&Number.isInteger(p.freq_mhz)&&p.freq_mhz>=1050&&p.freq_mhz<=1600;});
  canvas.hidden=samples.length===0;
  rows.replaceChildren(E('p',{},samples.map(function(p){return '%ds: %d°C / %d MHz'.format(p.second,p.temp_c,p.freq_mhz);}).join(' · ')));
  if(typeof canvas.getContext!=='function')return;
  var c=canvas.getContext('2d');if(!c)return;
  c.clearRect(0,0,480,120); c.strokeStyle='#999';c.strokeRect(25,8,445,100);
  [['temp_c',0,70,'#d35b39'],['freq_mhz',1000,1600,'#2879c7']].forEach(function(m){
   c.strokeStyle=m[3];c.beginPath();samples.forEach(function(p,i){
    var x=25+(p.second/12)*445,y=108-(p[m[0]]-m[1])/(m[2]-m[1])*100;
    if(i)c.lineTo(x,y);else c.moveTo(x,y);
   });c.stroke();
  });
 }
 function refresh(){return callStressStatus().then(function(r){if(r&&Array.isArray(r.samples))renderSamples(r.samples);}).catch(function(){});}
 function begin(mhz,token) {
  running=true;pending=false;stop.disabled=!writePermission();note.textContent=_('Testing CPU correctness and temperature; stop if necessary.');
  if(typeof setInterval==='function')timer=setInterval(refresh,1000);
  return callTestOverclock(mhz,token).then(function(r){
   if(!r||typeof r.result!=='string'||typeof r.rollback_verified!=='boolean')throw new Error(_('CPU test result unavailable.'));
   renderSamples(r.samples);
   var states={passed:_('Light CPU test passed; stock clock and governor restored.'),stopped:_('CPU test stopped.'),thermal_or_sensor:_('CPU test stopped: temperature or sensor unavailable.'),frequency_mismatch:_('CPU test stopped: frequency changed.'),correctness_failure:_('CPU test stopped: correctness check failed.'),incomplete:_('CPU test incomplete.'),rollback_unverified:_('Stock clock restoration could not be verified; reboot.'),clock_unavailable:_('Clock unavailable.'),deadline_invalid:_('Test deadline invalid.'),sensor_sample_gap:_('Sensor sampling delayed; test stopped.'),evidence_unavailable:_('Test evidence unavailable.')};
   note.textContent=(states[r.result]||_('CPU test did not complete.'))+' '+(r.rollback_verified?_('Stock restoration verified.'): _('Stock restoration unverified; reboot before any further CPU control.'));
   return r;
  }).finally(function(){running=false;stop.disabled=true;if(timer!==null&&typeof clearInterval==='function')clearInterval(timer);timer=null;});
 }
 return {node:E('div',{'class':'cbi-section','id':'ponwrt-oc-stress'},[note,E('p',{},_('Temperature (red) and frequency (blue). This short test is not proof of long-term stability.')),canvas,rows,stop,E('hr',{}),profileNote,check,' ',confirm]),begin:begin};
}
