#!/usr/bin/env python3
"""Read native menu files only from the verified matching base APK set."""
import subprocess,tempfile,sys
from layout import *

def stage(apk,base,files,extra,native_pro=False):
    lock=json.loads(LOCK.read_text());native={}
    for name,spec in lock['packages'].items():
        filename=name+'-'+spec['version']+'.apk'
        # IPTV imported APKs live in the separate ephemeral signed repo.
        candidates=[p for p in (extra/filename,base/filename) if p.is_file() and not p.is_symlink()]
        check(candidates,'missing pinned native owner '+name);p=candidates[0]
        info=json.loads(subprocess.check_output([apk,'adbdump','--format','json',str(p)]))['info']
        check((info['name'],info['version'],info['arch'])==(name,spec['version'],spec['arch']),'incorrect native owner '+name)
        with tempfile.TemporaryDirectory() as td:
            dest=Path(td);subprocess.run([apk,'--allow-untrusted','extract','--no-chown','--destination',str(dest),str(p)],check=True)
            m=dest/spec['menu'];check(m.is_file() and not m.is_symlink() and sha(m)==spec['sha256'],'native menu changed '+name)
            native[name]=json.loads(m.read_text())
    out=derive(native['luci-app-pon'],native['luci-app-udpxy'])
    for rel,value in out.items():
        b=encode(value);check(hashlib.sha256(b).hexdigest()==lock['menu_sha256'][rel],'derived menu hash changed '+rel)
        if native_pro:
            if rel.endswith('/luci-app-pon.json'):
                # Preserve all original advanced view routes and gates. Only
                # shared status is replaced by the new first-party overview.
                value['admin/pon/status']['action']['path']='ponwrt/optical-status'
                b=encode(value)
            elif rel.endswith('/luci-app-udpxy.json'):
                # Original native advanced relay editor available in Pro.
                b=encode(native['luci-app-udpxy'])
        p=files/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);p.chmod(0o644)
    for rel,h in lock['menu_sha256'].items():
        if rel in out or rel.endswith('luci-app-ponwrt-iptv.json'):continue
        check((files/rel).is_file() and sha(files/rel)==h,'local UI menu mismatch '+rel)
    print('PASS native optical and udpxy menu staging; unchanged views and ACLs')
if __name__=='__main__':stage(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]),"--native" in sys.argv[5:])
