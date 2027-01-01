#!/usr/bin/env python3
"""No real device/network access. Exact production shell with isolated sysfs,
fake volume regular files, fake HTTPS transport; real Ed25519 and Lua parser."""
import hashlib,json,os,pathlib,shutil,struct,subprocess,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
SRC=ROOT/'overlay/usr/sbin/ponwrt-uboot'
BASE=ROOT/'overlay/usr/share/ponwrt/uboot'
SOURCE='4686fb7f71d7a5f22a223b854fb0e5c291b48b48'
BL31=bytes.fromhex('47d4086d4cfe98469b952950cbbd5a00')
BL33=bytes.fromhex('d6d0eea7fcead54b97829934f234b6e4')
def fip(a=BL31,b=BL33,off2=2048):
    return (struct.pack('<IIQ',0xaa640001,0,0)+
            struct.pack('<16sQQQ',a,1024,512,0)+
            struct.pack('<16sQQQ',b,off2,512,0)+
            struct.pack('<16sQQQ',bytes(16),4096,0,0)).ljust(4096,b'\0')
def hash_bytes(b): return hashlib.sha256(b).hexdigest()
class Backend(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory(); self.p=pathlib.Path(self.tmp.name)
    for d in ['sys/mtd/mtd0','sys/mtd/mtd1','sys/ubi/ubi0','dt/chosen','dev','tmp','bin','base','remote']:
        (self.p/d).mkdir(parents=True)
    self.p.joinpath('base/trust.conf').write_text('enabled=0\n')
    shutil.copy(BASE/'verify-fip.lua',self.p/'base/verify-fip.lua')
    self.board('md')
    for n,name,size in [(0,'bl2',131072),(1,'ubi',268304384)]:
       for k,v in [('name',name),('size',size),('type','nand')]: self.put(f'sys/mtd/mtd{n}/{k}',str(v)+'\n')
    self.put('sys/ubi/ubi0/mtd_num','1\n')
    self.put('sys/mtd/mtd1/erasesize','131072\n'); self.put('sys/ubi/ubi0/ro_mode','0\n'); self.put('sys/ubi/ubi0/eraseblock_size','126976\n')
    for n,name,t,bytes_,r in [(0,'fip','static',4096,9),(1,'ubootenv','dynamic',126976,1),(2,'ubootenv2','dynamic',126976,1)]:
       d=self.p/f'sys/ubi/ubi0_{n}';d.mkdir()
       for k,v in [('name',name),('type',t),('data_bytes',bytes_),('reserved_ebs',r),('usable_eb_size',126976),('corrupted',0),('upd_marker',0)]:self.put(f'sys/ubi/ubi0_{n}/{k}',str(v)+'\n')
       self.put(f'dev/ubi0_{n}',fip() if n==0 else bytes([n])*bytes_)
    self.originals={x.name:hash_bytes(x.read_bytes()) for x in (self.p/'dev').iterdir()}
    text=SRC.read_text()
    for a,b in {'BASE=/usr/share/ponwrt/uboot':'BASE=base','SYS=/sys/class':'SYS=sys','DT=/proc/device-tree':'DT=dt','BOARD_FILE=/tmp/sysinfo/board_name':'BOARD_FILE=board','DEV=/dev':'DEV=dev','TMP=/tmp':'TMP=tmp'}.items():
       assert text.count(a)==1
       k,v=b.split('=',1);text=text.replace(a,k+'='+str(self.p/v))
    text=text.replace('/etc/ponwrt-update.proxy',str(self.p/'proxy')).replace('[ -c "$v" ]','[ -f "$v" ]')
    # Mock privilege check *only* in fixture, actual production source has
    # exact root gate and root-owned lock directory.
    text=text.replace('root_only() { [ "$(id -u)" = 0 ] || die root_required; }','root_only() { :; }').replace('[ "$3" = 0 ]',f'[ "$3" = {os.getuid()} ]')
    # Fixtures never call real updater/reboot/guard or write host /etc.
    text=text.replace('/etc/ponwrt-uboot-interrupted',str(self.p/'interrupted'))
    text=text.replace('/usr/libexec/ponwrt-provisioning-guard',str(self.p/'bin/guard'))
    text=text.replace('/usr/libexec/ponwrt-maintenance-lock',str(self.p/'lock'))
    text=text.replace('/usr/bin/lua5.1 /usr/libexec/ponwrt-migration-stat.lua',str(self.p/'bin/devcheck'))
    self.put('lock','ponwrt_maintenance_lock() { return 0; }\n')
    self.put('bin/guard','#!/bin/sh\n[ ! -e "$FIXTURE/block-guard" ]\n')
    self.put('bin/devcheck','#!/bin/sh\n[ ! -e "$FIXTURE/block-dev" ]\n')
    self.put('bin/reboot','#!/bin/sh\n: > "$FIXTURE/rebooted"\n')
    self.put('bin/sync','#!/bin/sh\nexit 0\n')
    self.put('bin/ubiupdatevol','#!/bin/sh\n[ "$1" = "$FIXTURE/dev/ubi0_0" ] || exit 99\n[ ! -e "$FIXTURE/block-write" ] || exit 1\ncp "$2" "$1"\nwc -c < "$2" > "$FIXTURE/sys/ubi/ubi0_0/data_bytes"\n')
    for n in ('guard','devcheck','reboot','sync','ubiupdatevol'):(self.p/'bin'/n).chmod(0o755)
    self.put('backend',text)
    self.put('bin/curl','''#!/usr/bin/env python3
import os,pathlib,sys
p=pathlib.Path(os.environ['FIXTURE']);a=sys.argv[1:]
assert a[0]=='-q' and a[a.index('--proto')+1]=='=https' and a[a.index('--proto-redir')+1]=='=https'
url=next(x for x in a if x.startswith('https://'))
assert url.startswith(('https://github.com/Snowail/Graphite-U-Boot/releases/download/uboot-fixture/','https://github.com/Snowail/PonWrt-Graphite/releases/download/uboot-fixture/'))
name=url.rsplit('/',1)[1]
assert '/' not in name
f=(p/'remote'/name).read_bytes()
if len(f)>int(a[a.index('--max-filesize')+1]):sys.exit(1)
pathlib.Path(a[a.index('-o')+1]).write_bytes(f)
with (p/'curl.log').open('a') as h:h.write(name+'\\n')
''')
    (self.p/'bin/curl').chmod(0o755)
    lua=os.environ.get('TEST_LUA') or shutil.which('lua5.1') or shutil.which('lua')
    if not lua: self.fail('Set TEST_LUA to a trusted Lua 5.1 host interpreter')
    (self.p/'bin/lua5.1').symlink_to(lua)
    self.env={**os.environ,'FIXTURE':str(self.p),'PATH':str(self.p/'bin')+':'+os.environ['PATH']}
 def tearDown(self):
    self.assertEqual(self.originals,{x.name:hash_bytes(x.read_bytes()) for x in (self.p/'dev').iterdir()})
    self.tmp.cleanup()
 def put(self,p,s):
    f=self.p/p; f.write_bytes(s if isinstance(s,bytes) else s.encode())
 def board(self,v):
    soc='an7581' if v=='md' else 'an7583';en='en7581' if v=='md' else 'en7583'
    self.b=f'nokia,xg-040g-{v}-ubi';self.soc=soc
    self.a=f'{soc}-nokia-xg-040g-{v}-bl31-u-boot.fip'
    self.put('board',self.b+'\n');self.put('dt/compatible',(self.b+'\0airoha,'+soc+'\0airoha,'+en+'\0').encode())
 def call(self,arg,ok=True):
    p=subprocess.run([*__import__('shlex').split(os.environ.get('TEST_SHELL','sh')),str(self.p/'backend'),*(arg if isinstance(arg,list) else [arg])],env=self.env,text=True,capture_output=True,timeout=20)
    if ok:self.assertEqual(p.returncode,0,p.stderr+p.stdout)
    else:self.assertNotEqual(p.returncode,0,p.stdout)
    return json.loads(p.stdout) if p.stdout else None
 def openssl(self,*args):
    subprocess.run(['openssl',*map(str,args)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 def enroll(self,blob=None,board=None,digest=None):
    blob=fip() if blob is None else blob
    self.openssl('genpkey','-algorithm','Ed25519','-out',self.p/'private')
    self.openssl('pkey','-in',self.p/'private','-pubout','-out',self.p/'base/ed25519-public.pem')
    pub=hash_bytes((self.p/'base/ed25519-public.pem').read_bytes())
    self.put('base/trust.conf',f'enabled=1\ntag=uboot-fixture\npubkey_sha256={pub}\npatch_sha256={"a"*64}\n')
    manifest=(f'schema=1\nprovider=Snowail/Graphite-U-Boot\ntag=uboot-fixture\nboard={board or self.b}\nsoc={self.soc}\nlayout=spi-nand-ubi-v1\nsource={SOURCE}\npatch_sha256={"a"*64}\nsize={len(blob)}\nsha256={digest or hash_bytes(blob)}\nasset={self.a}\n')
    rel=self.p/'remote'/self.a
    rel.write_bytes(blob);(rel.parent/(rel.name+'.manifest')).write_text(manifest)
    self.openssl('pkeyutl','-sign','-inkey',self.p/'private','-rawin','-in',str(rel)+'.manifest','-out',str(rel)+'.manifest.sig')
 def enroll_v2(self, target='1.10.0', from_version='1.2.0', board=None):
    # Real Ed25519 and canonical manifest, only fixture data; target changes a
    # payload byte while preserving structural FIP metadata.
    new=bytearray(fip());new[1025]=7;new=bytes(new)
    self.enroll(blob=new)
    self.put('dt/chosen/ponwrt,uboot-source',(SOURCE+'+ponwrt-oc-v1\0').encode())
    self.put('dt/chosen/ponwrt,oc-profile-abi',b'1\0')
    self.put('dt/chosen/ponwrt,uboot-release',(from_version+'\0').encode())
    marker='b'*40+'+ponwrt-release-v2'
    trust=(self.p/'base/trust.conf').read_text()
    trust+=f'update_enabled=1\nboard={self.b}\nfrom_version={from_version}\ntarget_version={target}\nfrom_fip_sha256={hash_bytes(fip())}\ntarget_fip_sha256={hash_bytes(new)}\nruntime.{from_version}.source={SOURCE}+ponwrt-oc-v1\nruntime.{target}.source={marker}\n'
    self.put('base/trust.conf',trust)
    manifest=(f'schema=2\nprovider=Snowail/Graphite-U-Boot\ntag=uboot-fixture\nboard={board or self.b}\nsoc={self.soc}\nlayout=spi-nand-ubi-v1\nfrom_version={from_version}\nfrom_fip_sha256={hash_bytes(fip())}\nversion={target}\nsource_marker={marker}\npatch_sha256={"a"*64}\nsize={len(new)}\nsha256={hash_bytes(new)}\nasset={self.a}\n')
    rel=self.p/'remote'/self.a
    self.put('remote/'+self.a+'.manifest',manifest)
    self.openssl('pkeyutl','-sign','-inkey',self.p/'private','-rawin','-in',str(rel)+'.manifest','-out',str(rel)+'.manifest.sig')
    return target,hash_bytes(new),new,marker
 def enroll_v3(self,blob,provider='Snowail/Graphite-U-Boot',board=None):
    self.enroll_v2()
    target='1.10.0';from_version='1.2.0';marker=SOURCE+'+ponwrt-oc-v1';build='c'*40
    self.put('dt/chosen/ponwrt,uboot-build',b'a'*40+b'\0')
    trust=(self.p/'base/trust.conf').read_text()
    trust=trust.replace('runtime.'+target+'.source='+'b'*40+'+ponwrt-release-v2','runtime.'+target+'.source='+marker)
    trust=trust.replace('target_fip_sha256='+hash_bytes((self.p/'remote'/self.a).read_bytes()),'target_fip_sha256='+hash_bytes(blob))
    trust+='target_fip_format=md-lan1-phy-v1\nruntime.'+from_version+'.build='+'a'*40+'\nruntime.'+target+'.build='+build+'\n'
    if provider!='Snowail/Graphite-U-Boot':trust+='provider='+provider+'\n'
    self.put('base/trust.conf',trust)
    manifest=(f'schema=3\nprovider={provider}\ntag=uboot-fixture\nboard={board or self.b}\nsoc={self.soc}\nlayout=spi-nand-ubi-v1\nfrom_version={from_version}\nfrom_fip_sha256={hash_bytes(fip())}\nversion={target}\nsource_marker={marker}\nsource_build={build}\nformat=md-lan1-phy-v1\npatch_sha256={"a"*64}\nsize={len(blob)}\nsha256={hash_bytes(blob)}\nasset={self.a}\n')
    rel=self.p/'remote'/self.a;rel.write_bytes(blob)
    self.put('remote/'+self.a+'.manifest',manifest)
    self.openssl('pkeyutl','-sign','-inkey',self.p/'private','-rawin','-in',str(rel)+'.manifest','-out',str(rel)+'.manifest.sig')
    return target,hash_bytes(blob),marker,build
 def test_v3_gate_and_reject_wrong_phy(self):
    # Synthetic payload exercises signature and child parser but intentionally
    # cannot match the actual Airoha firmware digest.
    phy=bytes.fromhex('74f94f85a8044f218572be03a2a41101')
    blob=(struct.pack('<IIQ',0xaa640001,0,0)+
       struct.pack('<16sQQQ',BL31,1024,512,0)+struct.pack('<16sQQQ',BL33,2048,512,0)+
       struct.pack('<16sQQQ',phy,4096,147456,0)+struct.pack('<16sQQQ',bytes(16),151552,0,0)).ljust(151552,b'\0')
    self.enroll_v3(blob)
    self.assertEqual(self.call('--check',False)['error'],'fip_invalid')
    self.put('dt/chosen/ponwrt,uboot-build',b'x'*40+b'\0')
    self.assertEqual(self.call('--check',False)['error'],'running_version_unknown')
    self.assertEqual(self.call(['--require-version','1.2.0'],False)['error'],'minimum_uboot_required')
    self.enroll_v3(blob,provider='Snowail/PonWrt-Graphite')
    self.assertEqual(self.call('--check',False)['error'],'invalid_trust')
    self.board('mf');self.enroll_v3(blob)
    self.assertEqual(self.call('--check',False)['error'],'running_version_unknown')
 def test_v3_actual_fip_and_mutations(self):
    path=os.environ.get('TEST_MD_PHY_FIP')
    if not path:self.skipTest('Set TEST_MD_PHY_FIP to the independently built standard MD asset')
    blob=pathlib.Path(path).read_bytes()
    self.assertIn(hash_bytes(blob),{'eacccaba9e365dc453a5dc159c9d98f65bd660c2fe9cf001c375d605592e3202','0e750f568259549d4cd8acba6a270f748f8051fcda468c26731171f85ee6ebad'})
    v,d,marker,build=self.enroll_v3(blob)
    self.assertEqual(self.call('--check')['sha256'],d)
    self.assertEqual(self.call(['--install',v+':'+'c'*64],False)['error'],'candidate_changed')
    # Simulate the actual shell write using fixture regular files only.
    try:
      r=self.call(['--install',v+':'+d]);self.assertEqual(r['state'],'rebooting')
      self.put('sys/ubi/ubi0_0/data_bytes',str(len(blob))+'\n')
      self.put('dt/chosen/ponwrt,uboot-source',(marker+'\0').encode());self.put('dt/chosen/ponwrt,uboot-release',(v+'\0').encode())
      self.assertEqual(self.call('--finalize',False)['error'],'previous_update_unresolved')
      self.put('dt/chosen/ponwrt,uboot-build',(build+'\0').encode());__import__('time').sleep(2.2);self.call('--finalize')
      self.assertEqual(self.call('--check')['state'],'current')
    finally:
      self.put('dev/ubi0_0',fip());self.put('sys/ubi/ubi0_0/data_bytes','4096\n')
    # A valid signature on changed bytes is insufficient for invalid format.
    for index in (96,112,120,176,len(blob)-1):
      mutated=bytearray(blob);mutated[index]^=1;self.enroll_v3(bytes(mutated))
      self.assertEqual(self.call('--check',False)['error'],'fip_invalid')
    self.enroll(blob=blob)
    self.assertEqual(self.call('--verify',False)['error'],'manifest_invalid')
 def test_v2_explicit_legacy_provider(self):
    self.enroll()
    p=self.p/'base/trust.conf';p.write_text(p.read_text()+'provider=Snowail/PonWrt-Graphite\n')
    rel=self.p/'remote'/self.a
    p=pathlib.Path(str(rel)+'.manifest');p.write_text(p.read_text().replace('Snowail/Graphite-U-Boot','Snowail/PonWrt-Graphite'))
    self.openssl('pkeyutl','-sign','-inkey',self.p/'private','-rawin','-in',p,'-out',str(rel)+'.manifest.sig')
    self.assertTrue(self.call('--verify')['verified'])
 def test_v2_unsigned_and_wrong_board(self):
    self.assertEqual(self.call('--check',False)['error'],'no_trusted_assets')
    self.assertFalse((self.p/'curl.log').exists())
    self.enroll_v2(board='nokia,xg-040g-mf-ubi')
    self.assertEqual(self.call('--check',False)['error'],'manifest_invalid')
    self.assertEqual(len((self.p/'curl.log').read_text().splitlines()),2)
 def test_v2_version_and_explicit_confirm(self):
    v,d,new,marker=self.enroll_v2()
    self.assertEqual(self.call('--status')['current_version'],'1.2.0')
    self.call(['--require-version','1.2.0'])
    self.assertEqual(self.call(['--require-version','1.10.0'],False)['error'],'minimum_uboot_required')
    self.assertEqual(self.call(['--require-version','01.2.0'],False)['error'],'invalid_minimum')
    r=self.call('--check');self.assertEqual(r['state'],'ready');self.assertEqual(r['sha256'],d)
    self.assertEqual(self.call(['--install',v+':'+'c'*64],False)['error'],'candidate_changed')
    self.put('block-guard','x')
    self.assertEqual(self.call(['--install',v+':'+d],False)['error'],'unresolved_provisioning')
    (self.p/'block-guard').unlink()
    self.put('block-dev','x')
    self.assertEqual(self.call(['--install',v+':'+d],False)['error'],'layout_changed')
    (self.p/'block-dev').unlink()
    self.assertFalse((self.p/'interrupted').exists())
    self.assertEqual((self.p/'dev/ubi0_0').read_bytes(),fip())
    # Simulated successful write only to fixture regular file.
    try:
      r=self.call(['--install',v+':'+d]);self.assertEqual(r['state'],'rebooting')
      self.assertEqual((self.p/'dev/ubi0_0').read_bytes(),new)
      self.assertTrue((self.p/'interrupted').exists())
      self.assertEqual(self.call('--finalize',False)['error'],'previous_update_unresolved')
      self.put('dt/chosen/ponwrt,uboot-source',(marker+'\0').encode());self.put('dt/chosen/ponwrt,uboot-release',(v+'\0').encode())
      __import__('time').sleep(2.2)
      self.call('--finalize');self.assertFalse((self.p/'interrupted').exists())
      self.call(['--require-version',v]);self.assertEqual(self.call('--check')['state'],'current')
    finally:self.put('dev/ubi0_0',fip())
 def test_v2_invalid_stage_and_variant(self):
    v,d,new,marker=self.enroll_v2();self.call('--check')
    self.put('tmp/ponwrt-uboot-state/ready/asset',fip())
    self.assertEqual(self.call(['--install',v+':'+d],False)['error'],'asset_invalid')
    self.put('dt/variant','usb-sfp');self.assertFalse(self.call('--status')['capabilities']['download'])
    self.assertEqual(self.call(['--require-version','1.2.0'],False)['error'],'minimum_uboot_required')
 def test_disabled_and_layout(self):
    r=self.call('--status');self.assertTrue(r['supported']);self.assertTrue(r['capabilities']['backup']);self.assertFalse(r['capabilities']['flash']);self.assertEqual(r['current_version'],'unknown')
    self.assertEqual(self.call('--verify',False)['error'],'no_trusted_assets');self.assertFalse((self.p/'curl.log').exists())
    self.put('dt/chosen/ponwrt,uboot-source',(SOURCE+'+ponwrt-oc-v1\0').encode());self.put('dt/chosen/ponwrt,oc-profile-abi',b'1\0')
    self.assertEqual(self.call('--status')['current_version'],'4686fb7f+ponwrt-oc-v1')
    self.board('mf');self.assertTrue(self.call('--status')['supported'])
    self.put('board','nokia,xg-040g-mf\n');self.assertFalse(self.call('--status')['supported'])
    self.assertEqual(self.call('--backup',False)['error'],'layout_unverified')
 def test_known_native_release_without_update_enrollment(self):
    self.put('dt/chosen/ponwrt,uboot-source',(SOURCE+'+ponwrt-oc-v1\0').encode())
    self.put('dt/chosen/ponwrt,oc-profile-abi',b'1\0')
    self.put('dt/chosen/ponwrt,uboot-release',b'1.0.0\0')
    self.put('dt/chosen/ponwrt,uboot-build',b'8b7cb4ea7e9186ecf7551ada7b84393cb396be19\0')
    r=self.call('--status')
    self.assertEqual(r['current_version'],'1.0.0');self.assertFalse(r['capabilities']['download']);self.assertFalse(r['capabilities']['flash'])
    self.put('dt/chosen/ponwrt,uboot-release',b'1.0\0.0')
    self.assertEqual(self.call('--status')['current_version'],'4686fb7f+ponwrt-oc-v1')
    self.put('dt/chosen/ponwrt,uboot-release',b'1.0.0\0')
    self.put('dt/variant',b'usb-sfp\0')
    self.assertEqual(self.call('--status')['current_version'],'4686fb7f+ponwrt-oc-v1')
 def test_invalid_geometry(self):
    self.put('sys/ubi/ubi0_2/upd_marker','1\n');self.assertFalse(self.call('--status')['supported'])
    self.assertEqual(self.call('--backup',False)['error'],'layout_unverified')
 def test_backup(self):
    r=self.call('--backup');self.assertTrue(r['backup']);p=pathlib.Path(r['private_path'])
    self.assertEqual(p.stat().st_mode&0o777,0o700)
    self.assertEqual((p/'fip.bin').read_bytes(),fip());self.assertEqual((p/'ubootenv.bin').read_bytes(),bytes([1])*126976)
    subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=p,check=True,stdout=subprocess.DEVNULL)
    for f in p.iterdir():self.assertEqual(f.stat().st_mode&0o777,0o600)
 def test_signed_good(self):
    self.enroll();r=self.call('--verify');self.assertTrue(r['verified']);self.assertFalse(r['flash']);self.assertEqual(r['sha256'],hash_bytes(fip()))
    self.assertEqual(len((self.p/'curl.log').read_text().splitlines()),3)
    self.assertFalse(list((self.p/'tmp').glob('ponwrt-uboot-verify.*')))
 def test_signed_wrong_board(self):
    self.enroll(board='nokia,xg-040g-mf-ubi');self.assertEqual(self.call('--verify',False)['error'],'manifest_invalid')
    self.assertEqual(len((self.p/'curl.log').read_text().splitlines()),2)
 def test_wrong_signature(self):
    self.enroll();self.put(f'remote/{self.a}.manifest.sig',bytes(64));self.assertEqual(self.call('--verify',False)['error'],'signature_invalid')
 def test_wrong_hash(self):
    self.enroll(digest='b'*64);self.assertEqual(self.call('--verify',False)['error'],'asset_invalid')
 def test_duplicate_or_overlap_fip(self):
    for invalid in [fip(b=BL31),fip(off2=1030),fip(a=bytes(16))]:
       self.enroll(invalid);self.assertEqual(self.call('--verify',False)['error'],'fip_invalid')
 def test_no_flash(self):
    self.assertEqual(self.call('--flash',False)['error'],'unsupported_command')
if __name__=='__main__':unittest.main(verbosity=2)
