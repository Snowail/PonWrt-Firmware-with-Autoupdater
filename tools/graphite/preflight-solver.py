#!/usr/bin/env python3
"""Whole-profile signed APK3 dependency and file ownership gate.
The same ImageBuilder computes exact profile and ABI-suffixed package roots;
APK runs a simulated install with its verified base and private signed feed.
Do not generate firmware or mutate the user router. Never use fake Provides.
"""
import argparse,json,os,re,shutil,subprocess,tempfile
from pathlib import Path
import firmware_lock
PARSER=argparse.ArgumentParser()
PARSER.add_argument('ib',type=Path);PARSER.add_argument('feed',type=Path);PARSER.add_argument('files',type=Path)
PARSER.add_argument('work',type=Path);PARSER.add_argument('device');PARSER.add_argument('packages');PARSER.add_argument('dirs',type=Path,nargs='+');PARSER.add_argument('--dual',action='store_true');PARSER.add_argument('--tv-work',type=Path);PARSER.add_argument('--doona-work',type=Path);PARSER.add_argument('--stage-lock',type=Path);PARSER.add_argument('--verify-lock',type=Path)
def run(args,**kw):
    return subprocess.run([str(x) for x in args],check=True,text=True,**kw)
def dump(apk,path):
    return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(path)]))
def owned(data):
    return {'/'.join(x for x in (row.get('name',''),f['name']) if x)
            for row in data.get('paths',[]) for f in row.get('files',[])}
def solve(a):
    ib=a.ib.resolve();feed=a.feed.resolve();apk=ib/'staging_dir/host/bin/apk';work=a.work.resolve();work.mkdir(parents=True,exist_ok=False)
    retired=set((a.files/'usr/share/ponwrt/retired-ui-packages.txt').read_text().split())
    expected={};retained={};overrides={}
    for d in a.dirs:
        name,version=(d/'pin.txt').read_text().strip().split('=',1)
        paths=set((d/'owned.txt').read_text().split())
        assert paths and not expected.keys() & paths,(name,expected.keys()&paths)
        expected.update({p:name for p in paths})
        if a.dual:
            r=d/'retained.txt'
            if r.exists():
                for pin in r.read_text().split():
                    n,v=pin.split('=',1);assert n not in retained or retained[n]==v
                    retained[n]=v
            r=d/'native-overrides.json'
            if r.exists():
                for rel,spec in json.loads(r.read_text()).items():
                    assert rel not in overrides and rel not in expected
                    overrides[rel]=spec['owner']
    tv_pin=None
    if a.tv_work:
        assert a.dual,'TV is scoped only to this dual-mode candidate'
        n,v=(a.tv_work/'pin.txt').read_text().strip().split('=',1);assert n=='ponwrt-tv' and re.fullmatch(r'[0-9][a-z0-9~.+-]*',v)
        paths=set((a.tv_work/'owned.txt').read_text().split())
        assert paths and not set(expected)&paths and not set(overrides)&paths
        assert all(x and not x.startswith('/') and '..' not in Path(x).parts for x in paths)
        expected.update({p:n for p in paths});tv_pin=v
    if a.doona_work:
        assert a.dual
        owners=json.loads((a.doona_work/'owners.json').read_text())
        assert set(owners)=={'doona','ponwrt-doona-runtime'}
        for n,rows in owners.items():
            paths=set(rows);assert paths and len(paths)==len(rows) and not set(expected)&paths and not set(overrides)&paths
            assert all(x and not x.startswith('/') and '..' not in Path(x).parts for x in paths)
            expected.update({p:n for p in paths})
    # Rebuild trusted local base index in this disposable builder, identical to
    # real package_reload except no target package extraction or hardware write.
    qa_root=work/'empty-index-root';qa_root.mkdir()
    run(['make','-C',ib,'--no-print-directory','-s','_check_keys'])
    # Generate the signed base index without re-applying any package database
    # left in an ImageBuilder's target root from an earlier run.
    run(['make','-C',ib,'--no-print-directory','-s','package_index','TARGET_DIR='+str(qa_root)])
    run([apk,'--usermode','--root',qa_root,'--arch','aarch64_cortex-a53','--no-network','--no-scripts','--initdb','add'])
    base_index=ib/'packages/packages.adb'
    for idx in (base_index,feed/'packages.adb'):
        run([apk,'--keys-dir',ib/'keys','verify',idx])
    mk=work/'exact-package-roots.mk'
    mk.write_text(".PHONY: ponwrt-print-profile ponwrt-print-roots\nponwrt-print-profile:\n\t@printf '%s\\n' $(PROFILE_FILTER)\nponwrt-print-roots:\n\t@printf '%s\\n' $(call FormatPackages,$(BUILD_PACKAGES))\n")
    chosen=run(['make','-C',ib,'--no-print-directory','-s','-f','Makefile','-f',mk,'PROFILE='+a.device,'ponwrt-print-profile'],capture_output=True).stdout.strip()
    assert chosen in (a.device,'DEVICE_'+a.device) and ' ' not in chosen,chosen
    roots=run(['make','-C',ib,'--no-print-directory','-s','-f','Makefile','-f',mk,
        'USER_PROFILE='+chosen,'USER_PACKAGES='+a.packages,'TARGET_DIR='+str(qa_root),'ponwrt-print-roots'],capture_output=True).stdout.splitlines()
    roots=[x.strip() for x in roots if x.strip()]
    assert roots and all(re.fullmatch(r'[a-zA-Z0-9_.+-]+(?:=[a-zA-Z0-9~_.+-]+)?',r) for r in roots),roots
    (work/'roots.txt').write_text('\n'.join(roots)+'\n')
    assert not retired & {n.split('=',1)[0] for n in roots}
    with tempfile.TemporaryDirectory(dir=work) as td:
        # apk --simulate intentionally does not create a new DB; initialize an
        # empty unprivileged database first, with zero packages and no scripts.
        run([apk,'--usermode','--root',td,'--arch','aarch64_cortex-a53','--no-network','--no-scripts','--initdb','add'])
        cmd=[apk,'--usermode','--root',td,'--keys-dir',ib/'keys','--repository',base_index,'--repository',feed/'packages.adb','--arch','aarch64_cortex-a53','--no-network','--no-scripts','add','--simulate',*roots]
        res=subprocess.run([str(x) for x in cmd],capture_output=True,text=True)
        log=res.stdout+res.stderr;(work/'solver.log').write_text(log)
        assert res.returncode==0,log[-12000:]
    selected=dict(re.findall(r'\) Installing ([^\s]+) \(([^\s)]+)\)',log))
    req={'ponwrt-ui','ponwrt-ui-network','ponwrt-ui-services','ponwrt-ui-system','kernel','dae','zerotier','usbmuxd'}
    req.add('luci-app-airoha-npu' if a.dual else 'ponwrt-ui-hardware')
    if tv_pin:
        req.add('ponwrt-tv');assert selected.get('ponwrt-tv')==tv_pin
    if a.dual:
        assert all(selected.get(n)==v for n,v in retained.items()),{n:v for n,v in retained.items() if selected.get(n)!=v}
        req.update({'luci-mod-system','luci-mod-admin-full','luci-app-firewall','luci-app-package-manager','luci-app-pon','luci-app-ponwrt-update','smartdns','luci-app-smartdns','luci-i18n-smartdns-zh-cn','vsftpd','ksmbd-server','kmod-fs-ksmbd','libnl-core200','libnl-genl200','libopenssl-legacy','openssl-util'})
    receipt=os.environ.get('PONWRT_NATIVE_COMPONENT_RECEIPT')
    if receipt:
        expected_native={n:r['version'] for n,r in json.loads(Path(receipt).read_text())['packages'].items()}
        # Derive first-party relay/UI revision from exact staged pins, not a
        # permanently hard-coded local trial revision.
        for pinfile in (feed.parent/'iptv-ui/pins.txt',feed.parent/'rtp2httpd/pin.txt'):
            if pinfile.is_file():expected_native.update(dict(x.split('=',1) for x in pinfile.read_text().split()))
        assert all(selected.get(n)==v for n,v in expected_native.items()),{n:(v,selected.get(n)) for n,v in expected_native.items() if selected.get(n)!=v}
    fw4_receipt=os.environ.get('PONWRT_NATIVE_FIREWALL4_RECEIPT')
    if fw4_receipt:
        fw4=json.loads(Path(fw4_receipt).read_text())['package']
        assert fw4['name']=='firewall4' and selected.get('firewall4')==fw4['version'],('native firewall4 pin',selected.get('firewall4'))
    assert len(selected)>100 and req<=set(selected),(len(selected),log[-1000:])
    assert not retired & set(selected),retired&set(selected)
    if a.device=='nokia_xg-040g-md-ubi':
        assert {'kmod-airoha-en7572','kmod-phy-airoha-en8811h','kmod-usb-storage','block-mount','fitblk','fit-check-sign'}<=set(selected),'Nokia MD device profile packages omitted'
    rows={}; selected_packages={}
    for name,version in selected.items():
        candidates=[d/f'{name}-{version}.apk' for d in (feed,ib/'packages') if (d/f'{name}-{version}.apk').is_file()]
        assert candidates,(name,version)
        # Feed versions have distinct exact identities. If an identical named
        # candidate exists in both indexes it must have byte-identical payload.
        data=dump(apk,candidates[0]);info=data['info']
        assert (info['name'],info['version'])==(name,version),(name,version,info['name'],info['version'])
        paths=owned(data);collision={p for p in paths & expected.keys() if expected[p]!=name}
        assert not collision,(name,collision)
        if name.startswith('ponwrt-ui') or name=='ponwrt-tv' and tv_pin:
            assert paths=={p for p,x in expected.items() if x==name},(name,paths^{p for p,x in expected.items() if x==name})
            assert not info.get('provides'),(name,info.get('provides'))
            for row in data.get('paths',[]):
                for ent in [row]+row.get('files',[]):
                    acl=ent['acl'];assert acl['user']==acl['group']=='root' and not(acl['mode']&0o022),(name,ent)
        if a.doona_work and name in ('doona','ponwrt-doona-runtime'):
            assert paths=={p for p,x in expected.items() if x==name}
            assert name!='ponwrt-doona-runtime' or not info.get('provides')
            for row in data.get('paths',[]):
                for ent in [row]+row.get('files',[]):
                    acl=ent['acl'];assert acl['user']==acl['group']=='root' and not(acl['mode']&0o022),(name,ent)
        if a.dual:
            own_override={p for p,o in overrides.items() if o==name}
            assert own_override<=paths,(name,own_override-paths)
            assert not (paths & overrides.keys())-own_override,(name,paths&overrides.keys())
        rows[name]=version
        selected_packages[name]=data
    if a.stage_lock:
        assert not a.verify_lock and a.dual
        firmware_lock.stage(ib,feed,a.files,a.stage_lock,rows,selected_packages,set(expected.values()),overrides)
    if a.verify_lock:
        assert not a.stage_lock and a.dual
        firmware_lock.verify(ib,feed,a.verify_lock,rows,selected_packages)
    (work/'selected-manifest.txt').write_text(''.join(n+' - '+rows[n]+'\n' for n in sorted(rows)))
    print('PASS signed whole-profile solver and actual selected APK file ownership:',len(rows),'packages;',len(expected),'first-party files;',len(retired),'retired names absent')
if __name__=='__main__':solve(PARSER.parse_args())
