#!/usr/bin/env python3
"""Stage derived menu only after light APK staging and exact ZeroTier base proof."""
import json,shutil,subprocess,tempfile,sys
from pathlib import Path
from routes import *
def stage(apk,base,files,luci_pin,native=False):
    lock=json.loads(LOCK.read_text());check(luci_pin==lock['luci_pin'],'unexpected LuCI upstream pin')
    for rel,h in lock['light_original_sha256'].items():
        p=files/rel;check(p.is_file() and not p.is_symlink() and sha(p)==h,'light original payload mismatch '+rel)
    zp=lock['zerotier_package']
    matches=list(base.glob(zp['name']+'-*.apk'));check(len(matches)==1,'missing/ambiguous pinned ZeroTier LuCI APK')
    p=matches[0]
    i=json.loads(subprocess.check_output([apk,'adbdump','--format','json',str(p)]))['info']
    check((i['name'],i['version'],i['arch'])==(zp['name'],zp['version'],zp['arch']),'base ZeroTier LuCI version mismatch')
    # Caller proved exact ABI and SHA-checked base archive; extract only
    # the actual local package, never execute scripts or import outsiders.
    with tempfile.TemporaryDirectory() as td:
        t=Path(td);subprocess.run([apk,'--allow-untrusted','extract','--no-chown','--destination',str(t),str(p)],check=True)
        for rel,h in zp['original_payload_sha256'].items():
            src=t/rel;check(src.is_file() and not src.is_symlink() and sha(src)==h,'base ZeroTier payload does not match reviewed package '+rel)
            # Copy exact unmodified ACL and view bytes into overlay solely
            # to bind cache generation and final static HTTP checks.
            dst=files/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst);dst.chmod(0o644)
    original={n:json.loads((files/menu_path(n)).read_text()) for n in APPS}
    if native:
        (files/"usr/share/luci/menu.d/ponwrt-remote-access.json").unlink(missing_ok=True)
        print("PASS exact original native remote provider menus, views and ACL retained")
        return
    write(files,original)
    print('PASS exact native remote-access menu derivation, ACL/view bytes preserved')
if __name__=='__main__':stage(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4], "--native" in sys.argv[5:])
