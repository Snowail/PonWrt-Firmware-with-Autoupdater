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
    self.put('backend',text)
    self.put('bin/curl','''#!/usr/bin/env python3
import os,pathlib,sys
p=pathlib.Path(os.environ['FIXTURE']);a=sys.argv[1:]
assert a[0]=='-q' and a[a.index('--proto')+1]=='=https' and a[a.index('--proto-redir')+1]=='=https'
url=next(x for x in a if x.startswith('https://'))
assert url.startswith('https://github.com/Snowail/PonWrt-Firmware-with-Autoupdater/releases/download/uboot-fixture/')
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
    p=subprocess.run(['sh',str(self.p/'backend'),arg],env=self.env,text=True,capture_output=True,timeout=20)
    if ok:self.assertEqual(p.returncode,0,p.stderr+p.stdout)
    else:self.assertNotEqual(p.returncode,0,p.stdout)
    return json.loads(p.stdout)
 def openssl(self,*args):
    subprocess.run(['openssl',*map(str,args)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 def enroll(self,blob=None,board=None,digest=None):
    blob=fip() if blob is None else blob
    self.openssl('genpkey','-algorithm','Ed25519','-out',self.p/'private')
    self.openssl('pkey','-in',self.p/'private','-pubout','-out',self.p/'base/ed25519-public.pem')
    pub=hash_bytes((self.p/'base/ed25519-public.pem').read_bytes())
    self.put('base/trust.conf',f'enabled=1\ntag=uboot-fixture\npubkey_sha256={pub}\npatch_sha256={"a"*64}\n')
    manifest=(f'schema=1\nprovider=Snowail/PonWrt-Firmware-with-Autoupdater\ntag=uboot-fixture\nboard={board or self.b}\nsoc={self.soc}\nlayout=spi-nand-ubi-v1\nsource={SOURCE}\npatch_sha256={"a"*64}\nsize={len(blob)}\nsha256={digest or hash_bytes(blob)}\nasset={self.a}\n')
    rel=self.p/'remote'/self.a
    rel.write_bytes(blob);(rel.parent/(rel.name+'.manifest')).write_text(manifest)
    self.openssl('pkeyutl','-sign','-inkey',self.p/'private','-rawin','-in',str(rel)+'.manifest','-out',str(rel)+'.manifest.sig')
 def test_disabled_and_layout(self):
    r=self.call('--status');self.assertTrue(r['supported']);self.assertTrue(r['capabilities']['backup']);self.assertFalse(r['capabilities']['flash']);self.assertEqual(r['current_version'],'unknown')
    self.assertEqual(self.call('--verify',False)['error'],'no_trusted_assets');self.assertFalse((self.p/'curl.log').exists())
    self.put('dt/chosen/ponwrt,uboot-source',(SOURCE+'+ponwrt-oc-v1\0').encode());self.put('dt/chosen/ponwrt,oc-profile-abi',b'1\0')
    self.assertEqual(self.call('--status')['current_version'],'4686fb7f+ponwrt-oc-v1')
    self.board('mf');self.assertTrue(self.call('--status')['supported'])
    self.put('board','nokia,xg-040g-mf\n');self.assertFalse(self.call('--status')['supported'])
    self.assertEqual(self.call('--backup',False)['error'],'layout_unverified')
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
