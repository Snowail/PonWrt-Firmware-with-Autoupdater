#!/usr/bin/env python3
"""Strict final extracted-root proof of provider identity and safe defaults."""
import argparse,hashlib,json,pathlib,stat
p=argparse.ArgumentParser();p.add_argument('rootfs',type=pathlib.Path);p.add_argument('manifest',type=pathlib.Path);p.add_argument('--smb',action='store_true');a=p.parse_args();r=a.rootfs
rows=dict(x.strip().split(' - ',1) for x in a.manifest.read_text().splitlines() if ' - ' in x)
att=json.loads((r/'usr/share/ponwrt/fileshare-provider.json').read_text())
assert att['schema']==1 and att['smb']==a.smb
for name,val in att['providers'].items():assert rows.get(name)==val['version'],name
for name,val in att['native_pins'].items():assert rows.get(name)==val,name
helper=att['grant_helper'];assert rows[helper['name']]==helper['version']
f=r/'usr/libexec/ponwrt-fileshare-grant'
assert f.is_file() and not f.is_symlink() and stat.S_IMODE(f.stat().st_mode)==0o755
assert hashlib.sha256(f.read_bytes()).hexdigest()==helper['binary_sha256']

for rel,expected in att['daemon_sha256'].items():
 f=r/rel;assert f.is_file() and not f.is_symlink() and hashlib.sha256(f.read_bytes()).hexdigest()==expected,rel
for rel,info in att['native_overrides'].items():
 f=r/rel;assert f.is_file() and not f.is_symlink() and hashlib.sha256(f.read_bytes()).hexdigest()==info['sha256'],rel
 assert stat.S_IMODE(f.stat().st_mode)==int(info['mode'],8),rel
 assert 'ponwrt-fileshare-run' in f.read_text() if rel.startswith('etc/init.d/') else True
 assert '/'+rel in (r/'lib/apk/packages'/(info['owner']+'.list')).read_text().splitlines(),rel
assert (r/'usr/sbin/vsftpd').is_file() and not (r/'usr/sbin/vsftpd').is_symlink()
cfg=(r/'etc/config/vsftpd').read_text()
for s in ["option enable4 '0'","option enable6 '0'","option ipv4 '127.0.0.1'","option write '0'","option enabled '0'"]:assert s in cfg,s
assert "request.json" in (r/'etc/init.d/vsftpd').read_text()
assert "option autostart '0'" in (r/'etc/config/ponwrt_fileshare').read_text()
assert stat.S_IMODE((r/'etc/config/ponwrt_fileshare').stat().st_mode)==0o600
for line in (r/'etc/shadow').read_text().splitlines():
 if line.startswith('ponwrtshare:'):assert line.split(':')[1] in ('x','!','*','!!')
assert not (r/'etc/ponwrt-fileshare/smb.db').exists() and not (r/'etc/config/ponwrt_ftp_session').exists()
keep=r/'lib/upgrade/keep.d/ponwrt-fileshare'
assert keep.is_file() and not keep.is_symlink() and keep.read_bytes()==b'/etc/ponwrt-fileshare/smb.db\n'
assert stat.S_IMODE(keep.stat().st_mode)==0o644
assert '/lib/upgrade/keep.d/ponwrt-fileshare' in (r/'lib/apk/packages/ponwrt-ui-system.list').read_text().splitlines()

assert not any(r.glob('tmp/ponwrt-share-*'))
# The native executable paths may be symlinks; prove the actual installed
# multicall provider and matching kernel module are real.
if a.smb:
 assert (r/'usr/libexec/ksmbd.tools').is_file()
 assert (r/'usr/sbin/ksmbd.mountd').is_symlink() and str((r/'usr/sbin/ksmbd.mountd').readlink())=='/usr/libexec/ksmbd.tools'
 assert any(r.glob('lib/modules/*/ksmbd.ko')) or any(r.glob('lib/modules/*/ksmbd.ko.zst'))
 assert rows['kernel']==att['kernel_abi']
 assert 'ksmbd-server' in rows and 'libopenssl-legacy' in rows
 assert "ponwrt_fileshare.smb.autostart" in (r/'etc/init.d/ksmbd').read_text()
 assert not any(s.startswith('config share') for s in (r/'etc/config/ksmbd').read_text().splitlines())
else:
 assert 'ksmbd-server' not in rows and 'kmod-fs-ksmbd' not in rows
acl=json.loads((r/'usr/share/rpcd/acl.d/luci-app-ponwrt-fileshare.json').read_text())['luci-app-ponwrt-fileshare']
assert acl['read']=={'ubus':{'ponwrt.fileshare':['status']}} and acl['write']=={'ubus':{'ponwrt.fileshare':['start','stop','forget']}}
for rel in ('usr/libexec/ponwrt-fileshare-run','usr/libexec/ponwrt-fileshare-engine','usr/libexec/rpcd/ponwrt.fileshare','etc/uci-defaults/98-ponwrt-fileshare-user'):
 f=r/rel;assert f.is_file() and not f.is_symlink() and stat.S_IMODE(f.stat().st_mode)==0o755,rel
menu=json.loads((r/'usr/share/luci/menu.d/ponwrt-fileshare.json').read_text())
for path in ('admin/ponwrt/basic/system/usb/shares','admin/system/usb/shares'):
 assert menu[path]['action']=={'type':'view','path':'ponwrt/basic/system/shares'}
 assert menu[path]['depends']['acl']==['luci-app-ponwrt-fileshare']
 text=(r/'www/luci-static/resources/view/ponwrt/basic/system/shares.js').read_text()
 assert "type:'password'" in text and "pass.value=''" in text
print('PASS native file-sharing providers, actual matching module, exact same-owner guarded init/config, no baked credentials, narrow ACL and both USB routes; SMB',a.smb)
