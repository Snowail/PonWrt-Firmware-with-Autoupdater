#!/usr/bin/env python3
"""V4: package independent simple task views + unchanged first-party local backends.
The native professional UI packages retain real owners, ACLs, hooks and file
content. Called after the signed upstream DAE/light/IPTV/native routes stages.
No upstream provider replacement, negative dependencies or fake Provides.
"""
import hashlib, json, os, shutil, stat, subprocess, sys, tempfile
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE.parent/'service-ui/inputs.json').read_text())
# Graphite's unified controller now owns the relay. These original archives
# remain staged inputs for old branch proofs, not selected runtime providers.
for old in ('luci-app-udpxy','luci-i18n-udpxy-zh-cn'):
    LOCK['packages'].pop(old,None)
LOCK['local_dependencies']=[x for x in LOCK['local_dependencies'] if x!='udpxy']+['rtp2httpd','omcproxy']
for name in ('luci-app-ponwrt-iptv','luci-i18n-ponwrt-iptv-zh-cn'):
    spec=LOCK['packages'][name];spec['version']='0.1.0-r9'
    spec['depends']=[('rtp2httpd' if x=='udpxy' else 'luci-app-ponwrt-iptv=0.1.0-r9' if x=='luci-app-ponwrt-iptv=0.1.0-r6' else x) for x in spec['depends']]
    if name=='luci-app-ponwrt-iptv':spec['depends'].append('omcproxy')

NAME,VERSION='ponwrt-ui-services','3.2.0-r11'
RES='www/luci-static/resources/'
VIEW=RES+'view/'
MENU='usr/share/luci/menu.d/'
ACL='usr/share/rpcd/acl.d/'
SERVICE_VIEWS=['channels','dae','ddns','gameblock','iptv','natmap','upnp','wol','xfrpc','zerotier','vpn']
SYSTEM_VIEWS=['printer','usb']
LOCAL_FILES=['usr/libexec/ponwrt-geodata.lua','usr/libexec/rpcd/ponwrt.geodata',ACL+'luci-app-ponwrt-geodata.json','lib/upgrade/keep.d/ponwrt-geodata','usr/lib/lua/luci/ponwrt_dae_guard.lua','usr/libexec/rpcd/ponwrt.dae_guard',RES+'ponwrt/dae-guard.js','usr/lib/lua/luci/ponwrt_ztplan.lua','usr/libexec/ponwrt-zerotier.lua','usr/libexec/rpcd/ponwrt.zerotier','etc/uci-defaults/55-ponwrt-zerotier',ACL+'luci-app-ponwrt-zerotier.json','usr/lib/lua/luci/ponwrt_gameblock.lua','usr/lib/lua/luci/ponwrt_gameblock_matrix.lua','usr/lib/lua/luci/ponwrt_gameblock_dns.lua','usr/lib/lua/luci/ponwrt_gameblock_runtime.lua','usr/libexec/ponwrt-gameblock.lua','etc/init.d/ponwrt-gameblock','etc/uci-defaults/58-ponwrt-gameblock','lib/upgrade/keep.d/ponwrt-gameblock',
    'usr/libexec/rpcd/ponwrt.gameblock','usr/libexec/rpcd/ponwrt.local','usr/libexec/ponwrt-iphone-tether','etc/init.d/ponwrt-iphone',
    MENU+'luci-app-ponwrt-gameblock.json',MENU+'luci-app-ponwrt-local.json',
    ACL+'luci-app-ponwrt-gameblock.json',ACL+'luci-app-ponwrt-local.json',
    VIEW+'network/gameblock.js',VIEW+'ponwrt/wol.js',VIEW+'system/ponwrt-usb.js']
BASIC_FILES=[RES+'ponwrt/basic/vpn-model.js',RES+'ponwrt/basic/vpn.css',RES+'ponwrt/wireguard-status.css',VIEW+'ponwrt/wireguard-status.js',RES+'ponwrt/basic/gameblock-matrix.js',RES+'ponwrt/basic/gameblock-legacy.js',RES+'ponwrt/basic/service.js',RES+'ponwrt/basic/service.css',MENU+'ponwrt-basic-services.json']+[VIEW+'ponwrt/basic/services/'+v+'.js' for v in SERVICE_VIEWS]+[VIEW+'ponwrt/basic/system/'+v+'.js' for v in SYSTEM_VIEWS]
# Same native app owner in the image; never claim or replace ownership.
OVERRIDES={'etc/uci-defaults/40_luci-zerotier':'luci-app-zerotier','etc/hotplug.d/usb/40-usbmuxd':'usbmuxd','etc/init.d/usbmuxd':'usbmuxd'}
DEPS=sorted(set(LOCK['local_dependencies']+['libc','libuci-lua','luci-lib-jsonc','luci-lib-nixio','luci-lib-ip','lua','firewall4','coreutils-timeout','flock','libubus-lua','luci-proto-wireguard','luci-mod-network','luci-lib-uqr','wireguard-tools','kmod-wireguard']+list(LOCK['packages'])))
def check(v,m):
    if not v: raise RuntimeError(m)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def regular(p):return p.is_file() and not p.is_symlink()
def dump(apk,p):return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
def paths(d):return {row['name'].rstrip('/')+'/'+f['name'] if row.get('name') else f['name'] for row in d['paths'] for f in row.get('files',[])}
def copy(files,payload,rel):
    src=files/rel;check(regular(src),'missing/nonregular overlay '+rel)
    dst=payload/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst);dst.chmod(stat.S_IMODE(src.stat().st_mode));return dst
POST='''#!/bin/sh
[ "${IPKG_NO_SCRIPT}" = "1" ] && exit 0
[ -s "${IPKG_INSTROOT}/lib/functions.sh" ] || exit 0
. "${IPKG_INSTROOT}/lib/functions.sh"
export root="${IPKG_INSTROOT}"
export pkgname="ponwrt-ui-services"
add_group_and_user
default_postinst
[ -n "${IPKG_INSTROOT}" ] || {
 rm -f /tmp/luci-indexcache.*
 rm -rf /tmp/luci-modulecache/
 /etc/init.d/rpcd reload 2>/dev/null
}
exit 0
'''
PRE='''#!/bin/sh
[ -s "${IPKG_INSTROOT}/lib/functions.sh" ] || exit 0
. "${IPKG_INSTROOT}/lib/functions.sh"
export root="${IPKG_INSTROOT}"
export pkgname="ponwrt-ui-services"
default_prerm
'''
def wireguard_provider(apk,base,retained,native_paths):
    wg_name='luci-proto-wireguard'
    wg_ver='26.302.04020~df794c7'
    wg_base=base/(wg_name+'-'+wg_ver+'.apk')
    check(regular(wg_base) and sha(wg_base)=='78af185fd04490cb61adc5c03968ffabf911f80ac3153052f3e3057d7bd5d03a','pinned WireGuard provider drift')
    wg_dump=dump(apk,wg_base);wg_info=wg_dump['info']
    check((wg_info['name'],wg_info['version'],wg_info['arch'],wg_info['license'])==(wg_name,wg_ver,'noarch','Apache-2.0'),'WireGuard provider identity')
    check(set(wg_info['depends'])=={'libc','luci-lib-uqr','resolveip','ucode','wireguard-tools'},'WireGuard provider dependencies')
    retained[wg_name]=wg_ver
    for rel in paths(wg_dump):
        check(rel not in native_paths,'duplicate WireGuard native provider path '+rel)
        native_paths[rel]=wg_name
    return wg_name,wg_base

def wireguard_menu(apk,wg_base,wg_name,files,native_paths,owned):
    overrides={}
    # Preserve the native route, ACL, actual protocol configuration and APK
    # owner. Substitute only the status view action using the exact signed input.
    wg_rel=MENU+'luci-proto-wireguard.json'
    check(native_paths.get(wg_rel)==wg_name and wg_rel not in owned,'WireGuard menu ownership')
    with tempfile.TemporaryDirectory() as td:
        src=Path(td)/wg_rel
        subprocess.run([str(apk),'--allow-untrusted','extract','--no-chown','--destination',td,str(wg_base)],check=True,stdout=subprocess.DEVNULL)
        old_sha=sha(src)
        check(old_sha=='ae5aa5d603308c245df2fc03012fb7f732f8e0982c6cb89cf18a1d0ececb6659','pinned WireGuard menu drift')
        menu=json.loads(src.read_text());node=menu['admin/status/wireguard']
        check(node['action']=={'type':'view','path':'wireguard/status'} and node['depends']=={'acl':['luci-proto-wireguard'],'uci':{'network':True}},'WireGuard native route changed')
        node['action']['path']='ponwrt/wireguard-status'
        out=files/wg_rel;out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(json.dumps(menu,ensure_ascii=False,indent=2)+'\n');out.chmod(0o644)
        overrides[wg_rel]={'owner':wg_name,'source_sha256':old_sha,'sha256':sha(out),'mode':'0644'}
    return overrides

def stage(ib,files,feed,work):
    host=ib/'staging_dir/host';apk=host/'bin/apk';base=ib/'packages'
    work.mkdir();payload=work/'payload';payload.mkdir();retained={};native_paths={}
    for name,spec in LOCK['packages'].items():
        filename=name+'-'+spec['version']+'.apk'
        candidates=[p for p in (feed/filename,base/filename) if regular(p)]
        check(candidates,'missing exact native provider '+filename)
        d=dump(apk,candidates[0]);i=d['info']
        check((i['name'],i['version'],i['arch'])==(name,spec['version'],spec['arch']),'native identity mismatch '+name)
        check(set(i.get('depends',[]))==set(spec['depends']) and i.get('license','')==spec['license'],'native dependencies/license mismatch '+name)
        retained[name]=spec['version']
        for rel in paths(d):
            check(rel not in native_paths,'duplicate native provider path '+rel)
            native_paths[rel]=name
    wg_name,wg_base=wireguard_provider(apk,base,retained,native_paths)
    owned=set(BASIC_FILES+LOCAL_FILES)
    check(not owned.intersection(native_paths),'new view ownership overlaps native packages: '+str(owned.intersection(native_paths)))
    for rel in sorted(owned):
        p=copy(files,payload,rel);check(not (stat.S_IMODE(p.stat().st_mode)&0o022),'unsafe source permissions '+rel)
        if p.suffix=='.js': subprocess.run(['node','--check',str(p)],check=True)
    overrides={}
    overrides.update(wireguard_menu(apk,wg_base,wg_name,files,native_paths,owned))
    for rel,owner in OVERRIDES.items():
        src=files/rel;check(regular(src),'missing deliberate native safety overlay '+rel)
        if owner=='luci-app-zerotier': check(native_paths.get(rel)==owner,'ZeroTier default native ownership changed')
        else:
            matches=list(base.glob(owner+'-*.apk'));check(len(matches)==1,'missing exact USB mux daemon APK')
            check(rel in paths(dump(apk,matches[0])),'USB mux hotplug ownership changed')
        check(rel not in owned and stat.S_IMODE(src.stat().st_mode)==0o755,'bad safety override path/mode '+rel)
        content=src.read_text();commands=[l.strip() for l in content.splitlines() if l.strip() and not l.lstrip().startswith('#')]
        if owner=='luci-app-zerotier':
            check(content.startswith('#!/bin/sh\n') and commands==['exit 0'],'expected ZeroTier safety override '+rel)
        elif rel=='etc/hotplug.d/usb/40-usbmuxd':
            check('/usr/libexec/ponwrt-iphone-tether event "$ACTION" "$DEVPATH" "$PRODUCT"' in content,'selective iOS hotplug override missing')
        else:
            check('umask 077; exec /usr/sbin/usbmuxd --systemd --no-preflight' in content,'private single-pairing daemon override missing')
        overrides[rel]={'owner':owner,'sha256':sha(src),'mode':'0755'}
    # DAE signed original sources are verified by dae-preinstall before the
    # deterministic guard transformations. Preserve original package owners.
    att_path=files/'usr/share/ponwrt/dae-packages.json';att=json.loads(att_path.read_text())
    spec=spec_from_file_location('dae_guard_patch',HERE.parent/'dae-preinstall/guard_patch.py');mod=module_from_spec(spec);spec.loader.exec_module(mod)
    guard_overrides={}
    for rel,(owner,transform) in mod.OVERRIDES.items():
        src=files/rel;original=att['payload_sha256'][rel]
        check(native_paths.get(rel)==owner and regular(src) and sha(src)==original and stat.S_IMODE(src.stat().st_mode)==0o644,'DAE signed source drift '+rel)
        check(rel not in owned,'DAE guard native ownership overlap '+rel)
        src.write_text(transform(src.read_text()))
        if src.suffix=='.js':subprocess.run(['node','--check',str(src)],check=True)
        meta={'owner':owner,'source_sha256':original,'sha256':sha(src),'mode':'0644'}
        overrides[rel]=meta;guard_overrides[rel]=meta
    att['guard_overrides']=guard_overrides
    att_path.write_text(json.dumps(att,indent=2,sort_keys=True)+'\n')
    # Auditable actual owners, not an assertion of package substitution.
    for rel in sorted(owned):check((payload/rel).is_file(),'incomplete basic source '+rel)
    manifest='usr/share/ponwrt/service-ui.json';p=payload/manifest;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps({'name':NAME,'version':VERSION,'mode':'dual-native','native_providers':retained,'depends':DEPS,'native_overrides':overrides,'owned':sorted(owned)},ensure_ascii=False,indent=2,sort_keys=True)+'\n');owned.add(manifest)
    # Retain MIT notice for first-party implementation (native providers keep theirs).
    lic='usr/share/licenses/'+NAME+'/PonWrt-LICENSE';p=payload/lic;p.parent.mkdir(parents=True,exist_ok=True)
    source=HERE.parent/'service-ui/licenses/PonWrt-LICENSE';check(sha(source)==LOCK['licenses']['PonWrt-LICENSE'],'license hash mismatch');shutil.copyfile(source,p);owned.add(lic)
    lstrel='lib/apk/packages/'+NAME+'.list';lst=payload/lstrel;lst.parent.mkdir(parents=True,exist_ok=True);lst.write_text('\n'.join('/'+p for p in sorted(owned))+'\n');owned.add(lstrel)
    scripts=[]
    for kind,src in [('post-install',POST),('post-upgrade',POST.replace('#!/bin/sh\n','#!/bin/sh\nexport PKG_UPGRADE=1\n',1)),('pre-deinstall',PRE)]:
        p=work/(kind+'.sh');p.write_text(src);scripts+=['-s',f'{kind}:{p}']
    out=feed/f'{NAME}-{VERSION}.apk';check(not out.exists(),'duplicate V4 bundle')
    args=[host/'bin/fakeroot','--',apk,'mkpkg','-I',f'name:{NAME}','-I',f'version:{VERSION}','-I','arch:noarch','-I','depends:'+' '.join(DEPS),'-I','license:MIT','-I','description:PonWrt standalone basic service views and local hardware backends','-I',f'origin:{NAME}','-I','url:https://github.com/Snowail/PonWrt-Graphite',*scripts,'-F',payload,'-o',out]
    subprocess.run([str(v) for v in args],check=True,env=dict(os.environ,STAGING_DIR_HOST=str(host)))
    d=dump(apk,out);i=d['info'];check((i['name'],i['version'],i['arch'])==(NAME,VERSION,'noarch'),'new package identity');check(set(i['depends'])==set(DEPS) and not i.get('provides'),'dependency metadata changed')
    check(paths(d)==owned,'package paths differ from inventory')
    for row in d['paths']:
        for ent in [row]+row.get('files',[]):
            a=ent['acl'];check(a['user']=='root' and a['group']=='root' and not (a['mode']&0o022),'non-root/world-writable service payload')
    (work/'removed.txt').write_text('')
    (work/'pin.txt').write_text(NAME+'='+VERSION+'\n')
    (work/'retained.txt').write_text(''.join(n+'='+v+'\n' for n,v in sorted(retained.items())))
    (work/'owned.txt').write_text(''.join(p+'\n' for p in sorted(owned)))
    (work/'native-overrides.json').write_text(json.dumps(overrides,indent=2,sort_keys=True)+'\n')
    print('PASS V4 services:',NAME,VERSION,len(owned),'owned files;',len(retained),'exact native providers retained; no Provides/conflicts; safety overlays accounted for')
if __name__=='__main__':stage(*(Path(v).resolve() for v in sys.argv[1:]))
