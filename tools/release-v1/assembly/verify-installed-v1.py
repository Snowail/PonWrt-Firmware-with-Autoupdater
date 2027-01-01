#!/usr/bin/env python3
'''1.0 r4: verify the final FIT normal kernel and *actual installed* native modules
whose file hashes exactly match the independently attested r4 APKs.
'''
import hashlib,importlib.util,json,os,re,stat,struct,subprocess,sys,tempfile
from pathlib import Path
base,ib,root,out=map(Path,sys.argv[1:5]);expected=sys.argv[5]
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(p):
 return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
p=base/'local-v6-base-proof.json';assert sha(p)==expected
proof=json.loads(p.read_text());inv=base/'local-package-inventory.json';assert sha(inv)==proof['inventory_sha256']
rows=json.loads(inv.read_text());apk=ib/'staging_dir/host/bin/apk'
manifest,=out.glob('*.manifest')
installed=dict(l.split(' - ',1) for l in manifest.read_text().splitlines())
abi=proof['kernel_abi'];assert installed['kernel']==abi
meta=json.loads((out/'version.json').read_text())
image=out/meta['file'];assert sha(image)==meta['sha256']
repo=Path(__file__).resolve().parents[3]
lock=json.loads((Path(__file__).with_name('approved-r4.json')).read_text())
spec=importlib.util.spec_from_file_location('parts',Path(__file__).with_name('fit-profile.py'));parts=importlib.util.module_from_spec(spec);spec.loader.exec_module(parts)
soc=meta['target'];device=meta['device'];assert proof['soc']==soc and proof['kernel_source_sha']=='a3b2f066d88df1c36e398c60d4e8ea3d380c5c73' and expected==lock[soc]['proof']
blob=parts.image_kernel(image);ct,kernel_blob,fdt,raw=parts.fit_parts(blob);assert hashlib.sha256(raw).hexdigest()==proof['kernel_image_sha256']
kdir,=ib.glob('build_dir/target-*/linux-airoha_'+soc);profile=proof['native_profiles'][device];assert profile['name']==device and profile['decompressed_sha256']==proof['kernel_image_sha256']
dtb=kdir/profile['dtb_filename'];ki=kdir/profile['kernel_intermediate_filename']
assert fdt==dtb.read_bytes() and parts.sha(dtb)==profile['dtb_sha256'] and dtb.stat().st_size==profile['dtb_bytes']
assert parts.sha(ki)==profile['kernel_intermediate_sha256'] and ki.stat().st_size==profile['kernel_intermediate_bytes']
factory_proof=None
if device=='nokia_xg-040g-mf':
 assert image.suffix=='.bin' and ct==b'lzma\0' and blob==ki.read_bytes() and len(blob)<=8*1024*1024
 fk,=out.glob('*-factory-kernel.bin');fr,=out.glob('*-factory-rootfs.bin');assert fk.read_bytes()==blob, 'stock MF factory vs sysupgrade kernel mismatch'
 assert fr.stat().st_size>0 and fr.open('rb').read(4)==b'UBI#','stock MF factory rootfs must be native UBI image'
 factory_proof=parts.verify_stock_factory_rootfs(image,fr);print('PASS stock MF UBI factory rootfs actual volume CRC and exact TAR SquashFS',factory_proof)
else:assert image.suffix=='.itb' and ct==b'gzip\0' and kernel_blob==ki.read_bytes()
fdt_sha=hashlib.sha256(fdt).hexdigest()
assert abi==proof['kernel_abi']==lock[soc]['abi'] and abi.endswith('-r4')
assert proof['kernel_image_sha256']==lock[soc]['kernel']
print('PASS final profile FIT exact native Image/DTB and stock TAR/factory kernel if applicable',soc,device,fdt_sha)
btf=base/'vmlinux.btf';assert sha(btf)==proof['btf_sha256'] and btf.read_bytes() in raw
modules={};package_count=0
for n,version in sorted(installed.items()):
 if n=='kernel' or n.startswith('kmod-'):
  row=rows[n];assert version==row['version'],n
  f=ib/'packages'/row['filename'];assert sha(f)==row['sha256'],n
  d=dump(f);assert d['info']['name']==n and d['info']['version']==version and (n=='kernel' or 'kernel='+abi in d['info']['depends']),n
  package_count+=1
  for path in d['paths']:
   for v in path.get('files',[]):
    rel='/'.join(filter(None,(path.get('name',''),v['name']))).lstrip('/')
    if re.search(r'\.ko(?:\.zst)?$',rel):
     actual=root/rel;assert actual.is_file() and not actual.is_symlink() and sha(actual)==v['hash'],(n,rel)
     if rel in modules:
      # The exact reviewed native recipes intentionally both contain the
      # identical nf_conntrack_bridge module. Allow this one known case
      # only with same complete hash and exactly these two native owners.
      old=modules[rel]
      assert rel==f'lib/modules/{abi.split("~")[0]}/nf_conntrack_bridge.ko' and old['sha256']==v['hash'] and old['mode']==v['acl']['mode'] and set(old['owners']+[n])=={'kmod-nf-conntrack-bridge','kmod-nft-bridge'} and len(old['owners'])==1,(n,rel)
      old['owners'].append(n);old['owners'].sort()
     else:
      assert v['acl']['user']==v['acl']['group']=='root' and not (v['acl']['mode']&0o022),(n,rel)
      modules[rel]={'owners':[n],'sha256':v['hash'],'mode':v['acl']['mode']}
assert modules
required={'kmod-airoha-xpon','kmod-airoha-pon-frontend','kmod-fs-ksmbd','kmod-usb-net-rtl8152','kmod-usb-net-asix-ax88179','kmod-usb-net-asix','kmod-net-selftests','kmod-mdio-devres','kmod-phy-ax88796b','kmod-phylink','tc-tiny','r8152-firmware'}
prof=json.loads((base/'base-profiles.json').read_text())['profiles'][device]['device_packages']
# Native profiles may append explicit -package removals to the common
# target device package list (TF is a real example). Verify only effective
# positive requirements; every actually installed module still checked above.
removed={n[1:] for n in prof if n.startswith('-')};positive={n for n in prof if n.startswith('kmod-')};required|=positive-removed
if positive&removed:print('PASS exact native explicit profile removals (all actual installed modules still verified)',sorted(positive&removed))

required|={'kmod-sched-core','kmod-sched-bpf','kmod-veth','kmod-xdp-sockets-diag','vmlinux-btf-builtin'}
previous=json.loads((repo/'tools/dae-kernel/previous-manifests.json').read_text()).get(device)
if previous:
 assert previous['soc']==soc and abi!=previous['old_kernel_abi']
 required|=set(previous['kmods'])-removed
for name in sorted(required):assert name in installed and name in rows and installed[name]==rows[name]['version'],name
found={f.relative_to(root).as_posix() for f in (root/'lib/modules').rglob('*') if f.is_file() and re.search(r'\.ko(?:\.zst)?$',str(f))}
assert found==set(modules),(found-set(modules),set(modules)-found)
features={}
for n in ('tc-tiny','r8152-firmware'):
 row=rows[n]; f=ib/'packages'/row['filename'];assert sha(f)==row['sha256'] and installed[n]==row['version']
 for path in dump(f)['paths']:
  for v in path.get('files',[]):
   rel='/'.join(filter(None,(path.get('name',''),v['name']))).lstrip('/')
   if rel=='usr/libexec/tc-tiny' or re.search(r'^lib/firmware/rtl_nic/rtl815[36].*',rel):
    p=root/rel;assert p.is_file() and not p.is_symlink() and sha(p)==v['hash'],(n,rel)
    features[rel]=v['hash']
assert 'usr/libexec/tc-tiny' in features and any(x.startswith('lib/firmware/rtl_nic/') for x in features)
for rel in [
 'etc/config/ponwrt_multiwan','etc/init.d/ponwrt-multiwan','etc/uci-defaults/97-ponwrt-multiwan','lib/upgrade/keep.d/ponwrt-multiwan',
 'usr/lib/lua/luci/ponwrt_multiwan.lua','usr/lib/lua/luci/ponwrt_mwan_ethernet_ppe.lua','usr/lib/lua/luci/ponwrt_mwan_ethernet_runtime.lua','usr/libexec/ponwrt-multiwan-engine','usr/libexec/ponwrt-multiwan-loop','usr/libexec/rpcd/ponwrt.multiwan',
 'usr/share/luci/menu.d/luci-app-ponwrt-multiwan-menu.json','usr/share/rpcd/acl.d/luci-app-ponwrt-multiwan.json',
 'www/luci-static/resources/view/ponwrt/basic/network/multiwan.js','usr/share/ponwrt/multiwan/mobile.cidr','usr/share/ponwrt/multiwan/unicom.cidr','usr/share/ponwrt/multiwan/telecom.cidr',
 'usr/lib/lua/luci/ponwrt_board_ports.lua','usr/libexec/ponwrt-board-port-profile','usr/share/ponwrt/board-ports.json','usr/lib/lua/luci/ponwrt_mirror.lua','usr/libexec/rpcd/ponwrt.mirror','usr/share/luci/menu.d/luci-app-ponwrt-mirror.json','usr/share/rpcd/acl.d/luci-app-ponwrt-mirror.json','www/luci-static/resources/ponwrt/port-mirror.js',
 'usr/libexec/rpcd/ponwrt.local','usr/libexec/ponwrt-iphone-tether','etc/init.d/ponwrt-iphone','etc/hotplug.d/usb/40-usbmuxd','www/luci-static/resources/view/ponwrt/basic/system/usb.js',
 'etc/uci-defaults/94-ponwrt-first-setup','etc/uci-defaults/95-ponwrt-migration-handoff','lib/upgrade/keep.d/ponwrt-first-setup',
 'usr/lib/lua/luci/ponwrt_cal_migration.lua','usr/libexec/ponwrt-migration-handoff','usr/libexec/ponwrt-durable-handoff','usr/libexec/ponwrt-provisioning-guard','etc/init.d/ponwrt-migration','lib/upgrade/ponwrt-provisioning-guard.sh','usr/libexec/ponwrt-migration-stat.lua','usr/sbin/ponwrt-migration-receipt','www/cgi-bin/graphite-install-proof','usr/libexec/rpcd/ponwrt.setup','www/luci-static/resources/view/system/ponwrt-setup.js']:
 p=root/rel;src=repo/'overlay'/rel;assert p.is_file() and src.is_file() and not p.is_symlink() and sha(p)==sha(src),rel
 assert (p.stat().st_mode&0o111)==(src.stat().st_mode&0o111),rel
 features[rel]=sha(p)
# Independent final relay proof, including actual package lock and disabled startup.
assert installed.get('omcproxy')=='2026.10.28~5f4dbd73-r1'
assert not list((root/'etc/rc.d').glob('S*omcproxy'))
assert installed.get('rtp2httpd')=='3.19.0_git20261231-r2'
assert installed.get('luci-app-ponwrt-iptv')=='0.1.0-r9'
assert installed.get('luci-i18n-ponwrt-iptv-zh-cn')=='0.1.0-r9'
assert not {'udpxy','luci-app-udpxy','luci-i18n-udpxy-zh-cn'} & set(installed)
assert not (root/'usr/bin/udpxy').exists() and not (root/'etc/init.d/udpxy').exists()
assert not list((root/'etc/rc.d').glob('S*rtp2httpd'))
assert sha(root/'usr/bin/rtp2httpd')=='67350034f7f3143dee2a66529e48be3bf40cd57f556f105d644db1192ea9beda'
assert sha(root/'usr/share/licenses/rtp2httpd/LICENSE')=='32b1062f7da84967e7019d01ab805935caa7ab7321a7ced0e30ebe75e5df1670'
for rel in ['usr/bin/rtp2httpd','usr/share/licenses/rtp2httpd/LICENSE']:
 features[rel]=sha(root/rel)
for src in sorted((repo/'package/rtp2httpd/root').rglob('*')):
 if src.is_file():
  rel=src.relative_to(repo/'package/rtp2httpd/root').as_posix()
  assert (root/rel).is_file() and not (root/rel).is_symlink() and sha(root/rel)==sha(src),rel
  features[rel]=sha(root/rel)
lock=json.loads((root/'usr/share/ponwrt/firmware-lock.json').read_text())
assert any(p['name']=='rtp2httpd' and p['version']==installed['rtp2httpd'] for p in lock['packages'])
assert not any(p['name']=='udpxy' for p in lock['packages'])
assert not (root/'etc/ponwrt-calibration/migration-receipt.json').exists()
assert not (root/'etc/ponwrt-calibration/install-proof-v2').exists()
assert not (root/'tmp/graphite-install-proof').exists()
# An always-started cleanup loop keeps disabled state tidy; policy stays off.
assert re.search(r"(?m)^\s*option enabled '0'\s*$",(root/'etc/config/ponwrt_multiwan').read_text())
assert [p.name for p in (root/'etc/rc.d').glob('S*ponwrt-multiwan')]==['S98ponwrt-multiwan']
assert (root/'etc/rc.d/S98ponwrt-multiwan').is_symlink() and os.readlink(root/'etc/rc.d/S98ponwrt-multiwan')=='../init.d/ponwrt-multiwan'
engine=(root/'usr/libexec/ponwrt-multiwan-engine').read_text()
assert "if blocked then return 'flow-offload' end" in engine and "if not q.enabled then" in engine
assert 'ponwrt-multiwan-loop' in (root/'etc/init.d/ponwrt-multiwan').read_text()
assert not (root/'usr/libexec/graphite-route-ctl').exists()
# User-facing Graphite 1.0 label and explicitly separate test release.
assert meta.get('graphite_version')=='1.0.0'
# Independently bind all those files and the actual package database to the
# final SquashFS, not just ImageBuilder's extracted/install tree.
spec=importlib.util.spec_from_file_location('web_image',repo/'tools/apk-proxy/test-web-image.py')
web=importlib.util.module_from_spec(spec);spec.loader.exec_module(web)
tmp_root=tempfile.TemporaryDirectory(prefix='ponwrt-profile-root-');squash,offset=parts.squash_source(image,tmp_root.name,web.filesystem_offset)
options=['unsquashfs','-processors','2','-o',str(offset),'-no-wildcards']
listing=subprocess.check_output([*options,'-lln',str(squash)],text=True)
entries={}
for line in listing.splitlines():
 f=line.split(None,5)
 if len(f)==6 and f[5].startswith('squashfs-root/'):
  rel=f[5][len('squashfs-root/'):].split(' -> ',1)[0] if f[0].startswith('l') else f[5][len('squashfs-root/'):]
  assert rel not in entries
  entries[rel]=f[:2]
assert {r for r in entries if re.search(r'\.ko(?:\.zst)?$',r)}==set(modules)
for rel,e in modules.items():
 assert entries[rel]==[stat.filemode(stat.S_IFREG|e['mode']),'0/0'],(rel,entries[rel],e['mode'])
with tempfile.TemporaryDirectory(prefix='ponwrt-v1-squash-modules-') as td:
 d=Path(td)/'extract';db='lib/apk/db/installed'
 assert entries[db][0].startswith('-')
 subprocess.run([*options,'-no-xattrs','-no-progress','-d',str(d),str(squash),*sorted(modules),*sorted(features),db],check=True,stdout=subprocess.DEVNULL)
 for rel,e in modules.items():
  p=d/rel;assert p.is_file() and not p.is_symlink() and sha(p)==e['sha256'],rel
 for rel,h in features.items():
  assert (d/rel).is_file() and sha(d/rel)==h and entries[rel]==[stat.filemode(stat.S_IFREG|(root/rel).stat().st_mode&0o777),'0/0'],rel
 assert sha(d/db)==sha(root/db)
print('PASS final SquashFS module bytes, original UID/GID/modes and package DB match actual r4 archives')
att={'schema':'ponwrt-local-v1-r4-installed-v1','proof_sha256':expected,'image_sha256':sha(image),
 'kernel_image_sha256':proof['kernel_image_sha256'],'compressed_kernel_sha256':hashlib.sha256(kernel_blob).hexdigest(),'device_tree_sha256':fdt_sha,'btf_sha256':proof['btf_sha256'],'kernel_abi':abi,'kernel_archive_count':package_count,'module_count':len(modules),'modules':modules,'feature_payload_sha256':features,'final_squashfs_modules_checked':True,'final_squashfs_package_db_sha256':sha(root/'lib/apk/db/installed')}
if factory_proof is not None:att['stock_mf_factory_pair']=factory_proof
# Called at assembly and root QA; same outputs must byte match.
target=out/'local-v1-installed-proof.json';raw=json.dumps(att,indent=2,sort_keys=True)+'\n'
if target.exists():assert target.read_text()==raw
else:target.write_text(raw)
print('PASS actual r4 FIT exact normal Image/BTF and every installed native module file',package_count,'kernel archives',len(modules),'modules')
