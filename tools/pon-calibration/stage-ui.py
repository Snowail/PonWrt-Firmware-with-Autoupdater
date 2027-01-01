#!/usr/bin/env python3
"""Replace ONLY the legacy raw-partition editor, from hash-pinned native views.
   stage-ui.py <ib-apk> <base-apks> <overlay> [extra-apks]
"""
from pathlib import Path
import hashlib, subprocess, tempfile, sys, json, os

CFG='www/luci-static/resources/view/pon/config.js'
HW='www/luci-static/resources/view/pon/hardware.js'
ACL='usr/share/rpcd/acl.d/luci-app-pon.json'
H={CFG:'d1dd66e71340d1731937f4164eba0a44eb277a65d74723217cab3a04a59bb71d',HW:'e85d3bbc978cbe4fb99dd469a3fbc96baca331674f30ddfb956335c5f4a02dbe',ACL:'3d7580e1c37116932718566604043c10612ca87262cb97c8db68357d6805e0eb'}
def stage(src,out):
    for k,d in H.items():
        p=src/k
        if not p.is_file() or p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=d:
            raise ValueError('native PON source changed: '+k)

    config=(src/CFG).read_text()
    start=config.index('function formatStorageSize('); form=config.index("m=new form.Map('pon'")
    end=config.index('return m.render().then(L.bind(')
    config=config[:start]+"return view.extend({render:function(){var m,s,o;"+config[form:end]+"return m.render();}});\n"
    hardware=(src/HW).read_text()
    start=hardware.index('m.readonly=');end=hardware.index('Object.keys(identity.layout.targets',start)
    hardware=hardware[:start]+'m.readonly=true;'+hardware[end:]
    start=hardware.index('return m.render();},handleSave:')
    hardware=hardware[:start]+"return m.render();},handleSave:null,handleSaveApply:null,handleReset:null});\n"
    for k,s in [(CFG,config),(HW,hardware)]:
        if ('Upload and write' in s or 'handleBoardDataUpload' in s or 'pon-board-data.bin' in s or "['write'" in s):raise ValueError('legacy writer remained')
        p=out/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s);p.chmod(0o644)
    old=json.loads((src/ACL).read_text());new=json.loads((out/ACL).read_text());w=old['luci-app-pon']['write']
    del w['cgi-io'];w['ubus']['file']=['exec'];w['file']={k:v for k,v in w['file'].items() if k.startswith('/usr/libexec/airoha-pon-debug ')}
    if old!=new:raise ValueError('unexpected native PON permission drift')
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--extracted':
        stage(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        apk,base,out,*extra=sys.argv[1:];name='luci-app-pon-0.1.0-r3.apk'
        receipt=os.environ.get('PONWRT_NATIVE_COMPONENT_RECEIPT')
        if receipt:
            v=json.loads(Path(receipt).read_text())['packages']['luci-app-pon']['version'];assert v=='0.1.0-r4';name='luci-app-pon-'+v+'.apk'
        p=next((p/name for p in map(Path,[base,*extra]) if (p/name).is_file() and not (p/name).is_symlink()),None)
        if not p:raise ValueError('missing '+name)
        with tempfile.TemporaryDirectory() as td:
            subprocess.run([apk,'--allow-untrusted','extract','--no-chown','--destination',td,str(p)],check=True)
            stage(Path(td),Path(out))
    print('PASS native PON form preserved, old raw upload and identity mutation removed')
