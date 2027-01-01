#!/usr/bin/env python3
"""Final installed-image verification, not an APK Provides/hidden-menu check."""
import json,re,stat,sys
from pathlib import Path
from stage import APP,LOCK,NAME,VERSION,VIEW_IDS,check,sha,regular

def installed(root):
    packages={}
    p=root/'lib/apk/db/installed'
    for b in p.read_text().split('\n\n'):
        name=None;current=None;rel=[]
        for line in b.splitlines():
            k,_,v=line.partition(':')
            if k=='P':name=v
            if k=='F':current=v
            if k=='R':rel.append(current+'/'+v)
        if name:packages[name]=set(rel)
    return packages

def verify(root,manifest):
    rows=dict(l.split(' - ',1) for l in manifest.read_text().splitlines())
    check(rows.get(NAME)==VERSION,'replacement package missing')
    check(not set(rows)&set(LOCK['packages']),'duplicate legacy UI APK installed')
    check(all(x in rows for x in ('dae','ddns-scripts','natmap','xfrpc','zerotier','miniupnpd-nftables','p910nd','udpxy','igmpproxy','etherwake','usbmuxd','uqmi','umbim','luci-proto-qmi','luci-proto-mbim')),'service daemon or protocol missing')
    att_rel='usr/share/ponwrt/service-ui.json'; att=json.loads((root/att_rel).read_text())
    check((att['name'],att['version'])==(NAME,VERSION),'bad service attestation')
    check(set(att['packages'])==set(LOCK['packages']),'incomplete migrated source manifest')
    check(att['depends']==LOCK['depends'] and not att['old_legacy_ui_provides'],'dependency/Provides mismatch')
    owned=installed(root)
    new=owned[NAME]
    expected=set(att['ownership'])|{att_rel,f'lib/apk/packages/{NAME}.list'}
    check(new==expected, 'actual APK DB ownership differs: '+str(new^expected))
    # The hardened USB hotplug shim deliberately overlays the daemon-owned
    # path. Do not claim it in the service APK (would collide with usbmuxd).
    repo=Path(__file__).resolve().parents[2]
    for rel in ('etc/hotplug.d/usb/40-usbmuxd','etc/init.d/usbmuxd'):
        check(rel in owned['usbmuxd'] and rel not in new,'native usbmuxd override owner')
        check(sha(root/rel)==sha(repo/'overlay'/rel) and stat.S_IMODE((root/rel).stat().st_mode)==0o755,'private selective usbmuxd override missing')
    check({'usr/libexec/ponwrt-iphone-tether','etc/init.d/ponwrt-iphone'} <= new,'iOS pairing worker/boot service owner missing')
    check(sha(root/'etc/init.d/ponwrt-iphone')==sha(repo/'overlay/etc/init.d/ponwrt-iphone') and stat.S_IMODE((root/'etc/init.d/ponwrt-iphone').stat().st_mode)==0o755,'iOS late boot service missing')
    check((root/'etc/rc.d/S99ponwrt-iphone').is_symlink(),'iOS late boot service not enabled')
    for other,paths in owned.items():
        if other!=NAME:check(not paths&expected,'duplicate package ownership '+other)
    changed={APP+v for v in VIEW_IDS}|{'usr/libexec/daeuniverse-pkg','www/luci-static/resources/daeuniverse/service.js'}
    for name,spec in LOCK['packages'].items():
        for rel,meta in spec['files'].items():
            if rel.startswith('lib/apk/packages/') or rel.startswith('etc/uci-defaults/'):continue
            check(rel in att['ownership'],f'not migrated: {name} {rel}')
            check(att['ownership'][rel]['source']==name,'incorrect old ownership '+rel)
            if rel not in changed:check(att['ownership'][rel]['installed_sha256']==meta['sha256'],'backend/ACL/translation/config mutated '+rel)
    for rel,record in att['ownership'].items():
        p=root/rel
        check(regular(p) and sha(p)==record['installed_sha256'] and stat.S_IMODE(p.stat().st_mode)==int(record['mode'],8),'installed artifact mismatch '+rel)
    for rel in ('etc/uci-defaults/40_luci-zerotier',APP+'iptv/player.js','www/luci-static/resources/iptv/mpegts-1.8.0.js'):
        check(not (root/rel).exists(),'retired unsafe or duplicate file '+rel)
    for rel in VIEW_IDS:
        s=(root/(APP+rel)).read_text()
        check('require ponwrt.services as servicePage' in s,'missing integrated entrypoint '+rel)
    # Existing old authorized aliases are intentionally retained; no duplicate
    # route registration and the retired browser player does not return.
    routes={}
    for p in (root/'usr/share/luci/menu.d').glob('*.json'):
        for k in json.loads(p.read_text()):
            if k.startswith(('admin/services/remote-access','admin/network/iptv','admin/system/usb','admin/services/dae')) or 'gameblock' in k:
                check(k not in routes,'duplicate service route '+k);routes[k]=p
    check(not any('iptv-player' in k for k in routes),'browser IPTV route reintroduced')
    check('luci-app-' not in (root/'usr/libexec/daeuniverse-pkg').read_text(),'legacy DAE UI updater reintroduced')
    check((root/'etc/init.d/ponwrt-iptv-recovery').is_file() and (root/'etc/rc.d/S18ponwrt-iptv-recovery').is_symlink(),'IPTV boot recovery not enabled')
    print('PASS actual first-party APK ownership:',len(new),'files;',len(LOCK['packages']),'legacy UI packages absent; ACLs, daemon configs and IPTV guards preserved')
if __name__=='__main__':verify(*map(Path,sys.argv[1:]))
