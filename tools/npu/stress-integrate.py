#!/usr/bin/env python3
"""Integrate bounded test controls without changing the existing PLL map."""
from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
def once(s,old,new):
    if s.count(old)!=1: raise ValueError("Unexpected NPU source anchor: "+old[:100])
    return s.replace(old,new)
def integrate(source):
    source=Path(source)
    rpc=source/'root/usr/libexec/rpcd/luci.airoha_npu'
    s=rpc.read_text()
    anchor=' nokia,xg-040g-mf)\n'
    mfubi=""" nokia,xg-040g-mf-ubi)
  [ "$compat" = 'nokia,xg-040g-mf-ubi
airoha,an7583
airoha,en7583' ] || return 1
  OC_SOC=an7583; OC_HIR=16; OC_MAGIC=128; OC_PCW=0x1fa202ac; OC_CHG=0x1fa202b0; OC_POS=0x1fa202b8; OC_SHIFT=18 ;;
"""
    s=once(s,anchor,mfubi+anchor)
    s=once(s,'set_overclock() {',(HERE/'stress.sh').read_text()+'\nset_overclock() {')
    s=once(s,' if ! oc_mux 3 || ! oc_protect unlock || ! oc_program "$target"; then',
           ''' if [ "${2:-}" = stress ]; then
  if ! stress_prepare; then
   if oc_restore_gov "$old"; then rm -f "$oc_state/oc-active"; fi
   oc_error "Stress preparation failed; no PLL write"; return
  fi
  stress_guard "$old"
 fi
 if ! oc_mux 3 || ! oc_protect unlock || ! oc_program "$target"; then''')
    for reason in ('PLL programming failed','Exact PLL/mux/protection/temperature readback failed'):
        s=once(s,f'  oc_fail_attempt "$old" "{reason}"; return',
               f'  if [ "${{2:-}}" = stress ]; then stress_abort "{reason}"; else oc_fail_attempt "$old" "{reason}"; fi; return')
    s=once(s,' # Marker remains until reboot. No UCI persistence, voltage changes or',
           ''' if [ "${2:-}" = stress ]; then stress_run "$target"; return; fi
 # Marker remains until reboot. No UCI persistence, voltage changes or''')
    s=once(s,'"setOverclock":{"freq_mhz":"int","token":"str"}}',
           '"setOverclock":{"freq_mhz":"int","token":"str"},"testOverclock":{"freq_mhz":"int","token":"str"},"getStressStatus":{},"stopStressTest":{},"getBootProfile":{},"confirmBootProfile":{"confirm":"bool"}}')
    s=once(s,'   setGovernor|setMinFreq|setMaxFreq|resetCpuFreq|armOverclock|setOverclock)',
           '''   getBootProfile) npu_runtime_dir && profile_status || oc_error "Unsafe state";;
   getStressStatus) npu_runtime_dir && stress_status || oc_error "Unsafe state";;
   stopStressTest) npu_runtime_dir && stress_stop || oc_error "Unsafe state";;
   setGovernor|setMinFreq|setMaxFreq|resetCpuFreq|armOverclock|setOverclock|testOverclock|confirmBootProfile)''')
    s=once(s,'      setOverclock) set_overclock "$input";;',
           '      setOverclock) set_overclock "$input";;\n      testOverclock) set_overclock "$input" stress;;\n      confirmBootProfile) confirm_profile "$input";;')
    rpc.write_text(s)
    acl=source/'root/usr/share/rpcd/acl.d/luci-app-airoha-npu.json'
    d=json.loads(acl.read_text()); app=d['luci-app-airoha-npu']; app['read']['ubus']['luci.airoha_npu']+=['getStressStatus','getBootProfile']
    app['write']['ubus']['luci.airoha_npu']+=['testOverclock','stopStressTest','confirmBootProfile']
    acl.write_text(json.dumps(d,separators=(',',':'))+'\n')
    js=source/'htdocs/luci-static/resources/view/airoha_npu/status.js'
    s=js.read_text()
    anchor="var callSetOverclock = rpc.declare({ object: 'luci.airoha_npu', method: 'setOverclock', params: ['freq_mhz', 'token'] });"
    s=once(s,anchor,anchor+"\nvar callTestOverclock = rpc.declare({ object: 'luci.airoha_npu', method: 'testOverclock', params: ['freq_mhz', 'token'] });\nvar callStressStatus = rpc.declare({ object: 'luci.airoha_npu', method: 'getStressStatus' });\nvar callStopStress = rpc.declare({ object: 'luci.airoha_npu', method: 'stopStressTest' });\nvar callBootProfile = rpc.declare({ object: 'luci.airoha_npu', method: 'getBootProfile' });\nvar callConfirmBootProfile = rpc.declare({ object: 'luci.airoha_npu', method: 'confirmBootProfile', params: ['confirm'] });")
    s=once(s,'function renderOcControls(st) {',(HERE/'stress-view.js').read_text()+'\nfunction renderOcControls(st) {')
    s=once(s,"reason=E('p',{'id':'anpu-oc-reason','class':'anpu-muted'});",
           "reason=E('p',{'id':'anpu-oc-reason','class':'anpu-muted'}), stress=renderStressPanel();")
    s=once(s,"No voltage change is made and the setting is not saved for reboot.","No voltage change is made. The optional eight-second correctness and temperature test restores stock clocks when responsive; no setting is saved for reboot.")
    button="""E('button',{'type':'button','class':'cbi-button cbi-button-action','click':function(){
                        if(settled)return;settled=true;ui.hideModal();
                        if(Date.now()>=expires||!unlock.checked||!validOc(String(mhz),ocLimits(cpuStatus()))) {
                            cpuError(new Error(_('Authorization expired or hardware conditions changed. No overclock was applied.')));finish();return;
                        }
                        stress.begin(mhz,a.token).then(function(r){
                            if(r.result!=='passed'||r.rollback_verified!==true)throw new Error(_('Stress test stopped or failed; inspect the result and reboot if rollback is unverified.'));
                            ui.addNotification(null,E('p',{},_('Light CPU test passed; stock clock and governor restored.')),'info');
                        }).catch(cpuError).then(finish);
                    }},_('Confirm and run bounded CPU test')),' ',
                    """
    anchor="E('button',{'type':'button','class':'cbi-button cbi-button-negative','click':function(){\n\t\t\t\t\t\tif(settled)return;settled=true;ui.hideModal();"
    s=once(s,anchor,button+anchor)
    s=once(s,"reason,E('label',{},[unlock,' ',_('I understand the risk and want to enable advanced controls.')]),","reason,E('label',{},[unlock,' ',_('I understand the risk and want to enable advanced controls.')]),stress.node,")
    js.write_text(s)
    make=source/'Makefile';make.write_text(once(make.read_text(),'PKG_RELEASE:=2','PKG_RELEASE:=3'))
if __name__=='__main__': integrate(sys.argv[1])
