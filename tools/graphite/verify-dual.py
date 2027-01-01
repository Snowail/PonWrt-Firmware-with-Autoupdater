#!/usr/bin/env python3
"""V5 final image gate: complete native package ownership plus independent
Basic tasks / shared UI, with intentional same-owner hardening accounted for."""
import hashlib,json,re,stat,sys
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
spec=spec_from_file_location('legacy_verify',Path(__file__).with_name('verify-first-party.py'));v=module_from_spec(spec);spec.loader.exec_module(v)
root,manifest,staged,*dirs=map(Path,[x for x in sys.argv[1:] if x!='--final-image'])
final='--final-image' in sys.argv[1:]
rows=dict(l.split(' - ',1) for l in manifest.read_text().splitlines())
db=v.package_db(root/'lib/apk/db/installed')
retired=v.files(staged/'usr/share/ponwrt/retired-ui-packages.txt')
assert (root/'usr/share/ponwrt/retired-ui-packages.txt').read_bytes()==(staged/'usr/share/ponwrt/retired-ui-packages.txt').read_bytes()
assert not retired & (set(rows)|set(db)), retired & (set(rows)|set(db))
assert set(retired)=={'luci-theme-argon','luci-theme-aurora','luci-i18n-argon-config-zh-cn','ponwrt-ui-hardware'}
owners={};retained={};overrides={}
for d in dirs:
    name,version=(d/'pin.txt').read_text().strip().split('=',1)
    assert rows.get(name)==version=='3.2.0-r11',name
    owned=v.files(d/'owned.txt');assert owned==db[name],(name,owned^db[name])
    for rel in owned:
        target=root/rel;source=next((p/rel for p in (d/'payload',d/'root',staged) if (p/rel).is_file()),None)
        assert target.is_file() and not target.is_symlink() and source is not None,rel
        assert v.digest(target)==v.digest(source) and stat.S_IMODE(target.stat().st_mode)==stat.S_IMODE(source.stat().st_mode),(name,rel)
        if final:assert (target.stat().st_uid,target.stat().st_gid)==(0,0),rel
    for other,pathset in db.items():
        if other!=name:assert not owned & pathset,(name,other,owned&pathset)
    owners[name]=len(owned)
    f=d/'retained.txt'
    if f.exists():
        for pin in f.read_text().split():
            n,ver=pin.split('=',1);assert n not in retained or retained[n]==ver
            retained[n]=ver
    f=d/'native-overrides.json'
    if f.exists():
        for rel,meta in json.loads(f.read_text()).items():
            assert rel not in overrides;overrides[rel]=meta
assert set(owners)=={'ponwrt-ui','ponwrt-ui-network','ponwrt-ui-services','ponwrt-ui-system'},owners
assert all(rows.get(n)==ver and n in db for n,ver in retained.items()),retained
for rel,meta in overrides.items():
    p=root/rel
    assert {name for name,owned in db.items() if rel in owned}=={meta['owner']},rel
    assert p.is_file() and not p.is_symlink() and v.digest(p)==meta['sha256'] and stat.S_IMODE(p.stat().st_mode)==int(meta['mode'],8),rel
for rel in ('www/luci-static/argon','www/luci-static/aurora','etc/uci-defaults/30_luci-theme-argon','etc/uci-defaults/30_luci-theme-aurora','www/luci-static/resources/view/iptv/player.js','www/luci-static/resources/iptv/mpegts-1.8.0.js','usr/share/luci/menu.d/ponwrt-remote-access.json','usr/share/luci/menu.d/luci-app-ponwrt-maintenance.json'):
    assert not (root/rel).exists(),rel
assert 'PonWrt=/luci-static/ponwrt' in (root/'etc/uci-defaults/99-ponwrt-graphite').read_text()
assert 'class="pg-brand-text">PonWrt<small>Graphite</small>' in (root/'usr/share/ucode/luci/template/themes/ponwrt/header.ut').read_text()
# All original native paths retain real APK owners; none are rewritten by a
# duplicate Basic package. Validate actual dispatcher route declarations.
routes={}
for p in sorted((root/'usr/share/luci/menu.d').glob('*.json')):
    for path,action in json.loads(p.read_text()).items():
        if path.startswith('admin/ponwrt/basic/'):
            assert path not in routes,(path,p.name)
        if path in routes and not path.startswith('admin/ponwrt/basic/'):
            continue
        routes[path]=action
basic={k:s for k,s in routes.items() if k.startswith('admin/ponwrt/basic/') and s.get('action',{}).get('type')=='view'}
assert len(basic)==27,len(basic)
for path in ('admin/ponwrt/basic/network/multiwan','admin/network/multiwan'):
    assert routes[path]['action']=={'type':'view','path':'ponwrt/basic/network/multiwan'}
    assert routes[path]['depends']['acl']==['luci-app-ponwrt-multiwan']
tvbasic='admin/ponwrt/basic/services/iptv/client'
tvpro='admin/network/iptv/client'
assert rows.get('ponwrt-tv')=='0.1.0-r13' and 'ponwrt-tv' in db
for path in (tvbasic,tvpro):
    assert routes[path]['action']=={'type':'view','path':'ponwrt/tv-client'}
    assert routes[path]['depends']['acl']==['luci-app-ponwrt-tv']
    assert routes[path]['title']=='客户端'
for path in ('admin/ponwrt/basic/services/iptv/channels','admin/network/iptv/channels'):
    assert routes[path]['title']=='频道'
assert routes['admin/ponwrt/basic/services/remote-access/vpn']['title']=='VPN'
assert routes['admin/ponwrt/basic/services/remote-access/vpn']['action']=={'type':'view','path':'ponwrt/basic/services/vpn'}
assert routes['admin/ponwrt/basic/services/remote-access/vpn']['depends']['acl']==['luci-proto-wireguard','luci-mod-network-config']
assert routes['admin/status/wireguard']['action']=={'type':'view','path':'ponwrt/wireguard-status'}
assert routes['admin/status/wireguard']['depends']=={'acl':['luci-proto-wireguard'],'uci':{'network':True}}
assert overrides['usr/share/luci/menu.d/luci-proto-wireguard.json']['owner']=='luci-proto-wireguard'
assert all(n in rows and n in db for n in ('luci-proto-wireguard','wireguard-tools','kmod-wireguard','luci-lib-uqr'))
assert 'admin/ponwrt/basic/system/packages' not in routes
assert routes['admin/ponwrt/basic/system/security']['action']=={'type':'firstchild'}
assert routes['admin/ponwrt/basic/system/security/password']['action']=={'type':'view','path':'ponwrt/basic/system/password'}
assert 'luci-app-ponwrt-account' in routes['admin/ponwrt/basic/system/security/password']['depends']['acl']
assert json.loads((root/'usr/share/rpcd/acl.d/luci-app-ponwrt-account.json').read_text())['luci-app-ponwrt-account']=={
    'description':'PonWrt own authenticated account only','read':{'ubus':{'ponwrt.account':['status']}},'write':{'ubus':{'ponwrt.account':['alias','password']}}}
assert not (root/'etc/config/ponwrt_account').exists() and not (root/'etc/config/ponwrt_account').is_symlink()
assert overrides['usr/share/ucode/luci/dispatcher.uc']['owner']=='luci-base'
assert not (root/'www/luci-static/resources/view/ponwrt/basic/system/security.js').exists()
assert (root/'www/luci-static/resources/ponwrt/controls.js').is_file()

for r in ('mobile','storage','printer','shares'):
    assert 'admin/ponwrt/basic/system/usb/'+r in basic,r
assert not (root/'www/luci-static/resources/view/ponwrt/basic/system/packages.js').exists()
for path in ('admin/ponwrt/basic/system/security/tls','admin/system/admin/tls'):
    assert routes[path]['action']=={'type':'view','path':'ponwrt/basic/system/tls'}
    assert routes[path]['depends']['acl']==['luci-app-ponwrt-tls']
# Device keys are created only at runtime after local confirmation, never
# packaged. Native HTTP remains available by default; only the actual managed
# marker is gated by the same-owner patch. Do not package a shared CA.
for rel in ('etc/ponwrt-tls','etc/uhttpd.crt','etc/uhttpd.key'):
    p=root/rel;assert not p.exists() and not p.is_symlink(),rel
native_http=(root/'etc/config/uhttpd').read_text()
assert not re.search(r'(?m)^\s*(?:list|option)\s+listen_https\b',native_http)
assert re.search(r"""(?m)^\s*option\s+redirect_https\s+['"]?0['"]?\s*$""",native_http)
assert 'ponwrt_tls_owner' not in native_http
assert 'etc/init.d/uhttpd' in overrides and overrides['etc/init.d/uhttpd']['owner']=='uhttpd'
assert {n for n,owned in db.items() if 'usr/lib/lua/luci/ponwrt_tls_lan.lua' in owned}=={'ponwrt-ui-system'}
acl_tls=json.loads((root/'usr/share/rpcd/acl.d/luci-app-ponwrt-tls.json').read_text())['luci-app-ponwrt-tls']
assert acl_tls['read']=={'ubus':{'ponwrt.tls':['status','ca_public']}}
assert acl_tls['write']=={'ubus':{'ponwrt.tls':['enable','renew','redirect']}}
for path in ('admin/system/reboot','admin/ponwrt/basic/system/reboot'):
    assert routes[path]['action']=={'type':'view','path':'ponwrt/basic/system/reboot'}
    assert routes[path]['depends']['acl']==['luci-mod-system-reboot']
assert routes['admin/system/usb/mounts']['action']=={'type':'view','path':'system/mounts'}
for path in ('admin/system/usb/shares','admin/ponwrt/basic/system/usb/shares'):
    assert routes[path]['action']=={'type':'view','path':'ponwrt/basic/system/shares'}
    assert routes[path]['depends']['acl']==['luci-app-ponwrt-fileshare']
for n in ('vsftpd','ksmbd-server','kmod-fs-ksmbd','libnl-core200','libnl-genl200'):assert n in rows and n in db,n
assert not routes['admin/system/mounts'].get('title') and routes['admin/system/mounts']['action']=={'type':'alias','path':'admin/system/usb/mounts'}
assert routes['admin/pon/connections']['action']=={'type':'view','path':'ponwrt/connections'}
assert routes['admin/network/switch-ports']['action']=={'type':'view','path':'ponwrt/switch-ports'}
assert routes['admin/network/switch-ports']['depends']['acl']==['luci-app-ponwrt-switch-ports']
assert routes['admin/services/smartdns']['depends'].get('acl')
for n in ('smartdns','luci-app-smartdns','luci-i18n-smartdns-zh-cn'): assert n in rows and n in db,n
for path,s in basic.items():
    assert (s['action']['path'].startswith('ponwrt/basic/') or path==tvbasic) and s.get('depends',{}).get('acl'),path
    assert (root/'www/luci-static/resources/view'/(s['action']['path']+'.js')).is_file(),path
for route,view in {'admin/network/network':'network/interfaces','admin/network/dhcp':'network/dhcp','admin/network/dns':'network/dns','admin/system/flash':'system/flash','admin/system/package-manager':'package-manager','admin/pon/status':'ponwrt/optical-status','admin/pon/config':'pon/config','admin/pon/hardware':'pon/hardware'}.items():
    assert routes[route]['action']['path']==view,(route,routes.get(route))
print('PASS V5 Basic/native route split:',len(basic),'independent pages;',len(retained),'exact retained native owners;',len(overrides),'same-owner safety overrides;',owners)

assert 'rtp2httpd' in rows and 'udpxy' not in rows and 'luci-app-udpxy' not in rows
assert (root/'usr/bin/rtp2httpd').is_file() and not (root/'usr/bin/udpxy').exists()
assert routes['admin/services/udpxy']['action']=={'type':'alias','path':'admin/network/iptv/config'}
assert not (root/'www/luci-static/resources/view/udpxy.js').exists()
