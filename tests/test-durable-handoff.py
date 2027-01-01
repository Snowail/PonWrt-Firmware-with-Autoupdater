#!/usr/bin/env python3
"""Synthetic device fixture only. Optionally execute actual ARM64 ash/jsonfilter."""
import hashlib,json,os,shlex,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'overlay'
def sha(b):return hashlib.sha256(b).hexdigest()
def padded(b,n):return b+b'\xff'*(n-len(b))
class Durable(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=Path(self.t.name)
  self.env={**os.environ,'PATH':str(self.p/'bin')+':'+os.environ['PATH']}
  self.put('etc/ponwrt-setup.state','pending\n')
  self.put('tmp/sysinfo/board_name','nokia,xg-040g-md-ubi\n')
  self.put('proc/device-tree/compatible',b'nokia,xg-040g-md-ubi\0airoha,an7581\0airoha,en7581\0')
  self.put('etc/ponwrt-version','device=nokia_xg-040g-md-ubi\ntarget=an7581\n')
  self.put('etc/board.json',json.dumps({'model':{'id':'nokia,xg-040g-md-ubi'},'pon_data':{k:{'type':'ubi','parent':'ubi','size':262144} for k in ('bosa','ri')}}))
  for k,v in {'name':'ubi','size':268304384,'type':'nand','erasesize':131072}.items():self.put('sys/class/mtd/mtd2/'+k,str(v))
  for k,v in {'mtd_num':2,'ro_mode':0,'eraseblock_size':126976,'dev':'250:0'}.items():self.put('sys/class/ubi/ubi0/'+k,str(v))
  self.bosa=b'B'*262144;self.ri=b'R'*262144;self.fit=b'F'*100001;self.fip=b'I'*10000
  for i,(name,kind,blocks,data) in enumerate([('bosa','dynamic',3,padded(self.bosa,380928)),('ri','dynamic',3,padded(self.ri,380928)),('fit','dynamic',1,padded(self.fit,126976)),('fip','static',9,self.fip)]):
   self.vol(i,name,kind,blocks,data)
  self.token='a'*64;self.tx='b'*32
  self.record=self.make_record();self.vol(127,'provisioning','dynamic',2,padded(self.record,253952))
  self.put('sys/firmware/devicetree/base/chosen/ponwrt,install-handoff-v2',self.record.split(b'sha256=')[-1].strip()+b'\0')
  # All fixture paths are rewritten; a stub validates the exact action,
  # simulates the separately tested receipt writer and records sync order.
  p=str(self.p)
  self.exe('bin/statcheck',f'''#!/bin/sh
echo "$1 $2" >> {p}/calls
case "$1" in
 dev) [ -f "$2" ] || [ "$2" = "{p}/dev/ubi0" ];;
 dir) [ -d "$2" ] && [ ! -L "$2" ];;
 receipt|side|proof) [ -f "$2" ] && [ ! -L "$2" ] && [ "$(stat -c %a "$2")" = 600 ];;
 pair) [ ! -e {p}/fail-pair ];;
 sync) [ -e "$2" ] && [ ! -e {p}/fail-sync ];;
 *) exit 1;;
esac
''')
  self.exe('bin/writer',f'''#!/bin/sh
echo writer >> {p}/calls
cat > {p}/writer-input
[ ! -e {p}/fail-writer ] || exit 1
[ "$(wc -l < {p}/writer-input)" = 6 ] || exit 1
mkdir -p {p}/etc/ponwrt-calibration
chmod 700 {p}/etc/ponwrt-calibration
t={p}/etc/ponwrt-calibration/migration-receipt.json
if [ -e "$t" ]; then cmp -s "$t" {p}/writer-input; else cp {p}/writer-input "$t" && chmod 600 "$t"; fi
''')
  self.exe('bin/erase',f'''#!/bin/sh
[ "$1" = -t ] && [ "$2" = {p}/dev/ubi0_127 ] || exit 9
[ -f {p}/etc/ponwrt-calibration/migration-receipt.json ] &&
[ -f {p}/etc/ponwrt-calibration/install-proof-v2 ] || exit 9
echo erase >> {p}/calls
[ ! -e {p}/fail-erase ] || exit 1
python3 -c 'import sys;open(sys.argv[1],"wb").write(bytes([255])*253952)' "$2"
''')
  real=os.environ.get('PONWRT_TEST_JSONFILTER')
  self.exe('bin/jsonfilter',('#!/bin/sh\nexec '+shlex.quote(real)+' "$@"\n') if real else '''#!/usr/bin/env python3
import sys,json
try:
 d=json.load(open(sys.argv[2]))
 for k in sys.argv[4][2:].split('.'):d=d[k]
 print(d)
except Exception:sys.exit(1)
''')
  for src in ['ponwrt-durable-handoff','ponwrt-provisioning-guard']:
   s=(ROOT/'usr/libexec'/src).read_text()
   import re
   s=re.sub(r'(?<![A-Za-z0-9_.-])(?:/etc/|/tmp/|/proc/device-tree/|/sys/class/|/sys/firmware/|/dev/)',lambda m:p+m.group(),s)
   s=s.replace('/usr/bin/lua5.1 /usr/libexec/ponwrt-migration-stat.lua',p+'/bin/statcheck').replace('/usr/sbin/ponwrt-migration-receipt',p+'/bin/writer').replace('/usr/sbin/ubiupdatevol',p+'/bin/erase').replace('[ "$(id -u)" = 0 ]','true')
   self.put(src,s)
 def put(self,k,v):
  x=self.p/k;x.parent.mkdir(parents=True,exist_ok=True);x.write_bytes(v if isinstance(v,bytes) else v.encode())
 def exe(self,k,v):self.put(k,v);(self.p/k).chmod(0o700)
 def vol(self,i,name,kind,blocks,data):
  for k,v in dict(name=name,type=kind,reserved_ebs=blocks,usable_eb_size=126976,data_bytes=len(data),corrupted=0,upd_marker=0,dev='250:'+str(i+1)).items():self.put(f'sys/class/ubi/ubi0_{i}/'+k,str(v))
  self.put(f'dev/ubi0_{i}',data)
 def make_record(self):
  fields=dict(layout='1'*64,session='2'*32,token=self.token,transaction=self.tx,bosa=sha(self.bosa),bosa_full=sha(padded(self.bosa,380928)),ri=sha(self.ri),ri_full=sha(padded(self.ri,380928)),fit_bytes=len(self.fit),fit=sha(self.fit),fip_bytes=len(self.fip),fip=sha(self.fip))
  p=('GRAPHITE-MD-HANDOFF-V2\n'+''.join(f'{k}={v}\n' for k,v in fields.items())).encode()
  return p+f'sha256={sha(p)}\n'.encode()
 def runhelper(self,helper='ponwrt-durable-handoff'):
  shell=shlex.split(os.environ.get('PONWRT_TEST_ASH','bash'))
  return subprocess.run(shell+[str(self.p/helper)],env=self.env,capture_output=True,timeout=30)
 def receipt(self):return self.p/'etc/ponwrt-calibration/migration-receipt.json'
 def proof(self):return self.p/'tmp/ponwrt-install-proof'
 def provision(self):return self.p/'dev/ubi0_127'
 def marker(self):return self.p/'sys/firmware/devicetree/base/chosen/ponwrt,install-handoff-v2'
 def accept(self):
  r=self.runhelper();self.assertEqual(r.returncode,0,r.stderr)
 def refuse(self):
  r=self.runhelper();self.assertNotEqual(r.returncode,0,r.stdout)
 def test_reboot_receipt_and_proof(self):
  self.accept()
  self.assertEqual(self.proof().read_text(),self.token+'\n')
  self.assertEqual(self.provision().read_bytes(),b'\xff'*253952)
  log=(self.p/'calls').read_text().splitlines()
  erase=log.index('erase')
  self.assertTrue(any('sync ' in l and 'migration-receipt.json' in l for l in log[:erase]))
  self.assertTrue(any('sync ' in l and 'install-proof-v2' in l for l in log[:erase]))
  self.marker().unlink();self.proof().unlink()
  self.accept();self.assertEqual(self.proof().read_text(),self.token+'\n')
  self.assertEqual((self.p/'calls').read_text().count('erase\n'),1)
 def test_v2_proof_endpoint(self):
  self.accept()
  self.put('proc/uptime','10.0 0.0')
  cgi=(ROOT/'www/cgi-bin/graphite-install-proof').read_text()
  for original,local in [('/tmp/ponwrt-install-proof','tmp/ponwrt-install-proof'),('/proc/uptime','proc/uptime'),('/etc/ponwrt-setup.state','etc/ponwrt-setup.state')]:
   cgi=cgi.replace(original,str(self.p/local))
  cgi=cgi.replace('/usr/bin/lua5.1 /usr/libexec/ponwrt-migration-stat.lua',str(self.p/'bin/statcheck'))
  self.put('cgi',cgi)
  env={**self.env,'REQUEST_METHOD':'GET','SERVER_ADDR':'10.0.0.1','REMOTE_ADDR':'10.0.0.254'}
  def get():return subprocess.check_output(['sh',str(self.p/'cgi')],env=env)
  self.assertEqual(get().split(b'\r\n\r\n')[-1],(self.token+'\n').encode())
  self.marker().unlink();self.proof().unlink();self.accept()
  self.assertEqual(get().split(b'\r\n\r\n')[-1],(self.token+'\n').encode())
  self.put('proc/uptime','601.0 0.0');self.assertIn(b'404 Not Found',get())
  self.put('proc/uptime','10.0 0.0');self.put('etc/ponwrt-setup.state','complete');self.assertIn(b'404 Not Found',get())
 def test_crash_after_receipt_before_clear(self):
  self.put('fail-erase','')
  self.refuse();self.assertTrue(self.receipt().exists());self.assertFalse(self.proof().exists())
  self.assertEqual(self.provision().read_bytes(),padded(self.record,253952))
  (self.p/'fail-erase').unlink();self.accept()
 def test_sync_failure_no_clear(self):
  self.put('fail-sync','');self.refuse();self.assertEqual(self.provision().read_bytes(),padded(self.record,253952));self.assertFalse(self.proof().exists())
  (self.p/'fail-sync').unlink();self.accept()
 def test_invalid_tail_and_marker(self):
  self.provision().write_bytes(padded(self.record,253952)[:-1]+b'X');self.refuse();self.assertFalse(self.receipt().exists())
  self.provision().write_bytes(padded(self.record,253952));self.marker().write_bytes(b'0'*64+b'\0');self.refuse();self.assertFalse(self.receipt().exists())
 def test_mismatch_fit_fip(self):
  for k in ('dev/ubi0_2','dev/ubi0_3'):
   p=self.p/k;orig=p.read_bytes();p.write_bytes(b'X'+orig[1:]);self.refuse();self.assertFalse(self.receipt().exists());p.write_bytes(orig)
  p=self.p/'dev/ubi0_2';p.write_bytes(p.read_bytes()[:-1]+b'X');self.refuse()
 def test_pair_and_short_fit(self):
  self.put('fail-pair','');self.refuse();self.assertFalse(self.receipt().exists())
  (self.p/'fail-pair').unlink()
  p=self.p/'dev/ubi0_2';p.write_bytes(p.read_bytes()[:-1]);self.refuse()
  self.assertFalse(self.receipt().exists())
 def test_no_marker_or_existing_config(self):
  self.marker().unlink();self.refuse();self.assertFalse(self.receipt().exists())
  self.put('etc/ponwrt-setup.state','quiet');self.refuse()
 def test_stale_receipt_and_sidecar(self):
  self.accept();self.marker().unlink();self.proof().unlink()
  self.receipt().write_bytes(b'conflicting');self.refuse();self.assertFalse(self.proof().exists())
 def test_backup_hook(self):
  import re
  hook=(ROOT/'lib/upgrade/ponwrt-provisioning-guard.sh').read_text()
  guard=self.p/'ponwrt-provisioning-guard'
  hook=hook.replace('/usr/libexec/ponwrt-provisioning-guard','bash '+str(guard))
  path=self.p/'sysupgrade';self.exe('sysupgrade','#!/bin/bash\nsysupgrade_init_conffiles=original\n'+hook+'\nprintf "%s\\n" "$sysupgrade_init_conffiles"\nponwrt_filter_install_proof "$LIST"\n')
  files=self.p/'backup-list';files.write_text('/etc/ponwrt-calibration/install-proof-v2\netc/ponwrt-calibration/.install-proof-v2.abc\n/etc/ponwrt-calibration/migration-receipt.json\n')
  env={**self.env,'IMAGE':'image.itb','LIST':str(files)}
  self.assertNotEqual(subprocess.run([str(path)],env=env,capture_output=True).returncode,0)
  env['CONF_BACKUP']='config.tar.gz'
  self.assertEqual(subprocess.check_output([str(path)],env=env).strip(),b'original ponwrt_filter_install_proof')
  self.assertEqual(files.read_text(),'/etc/ponwrt-calibration/migration-receipt.json\n')
 def test_guard(self):
  self.assertNotEqual(self.runhelper('ponwrt-provisioning-guard').returncode,0)
  self.accept();self.assertEqual(self.runhelper('ponwrt-provisioning-guard').returncode,0)
  self.provision().write_bytes(b'\x00'*253952);self.assertNotEqual(self.runhelper('ponwrt-provisioning-guard').returncode,0)
  self.marker().unlink();__import__('shutil').rmtree(self.p/'sys/class/ubi/ubi0_127')
  self.assertEqual(self.runhelper('ponwrt-provisioning-guard').returncode,0)
if __name__=='__main__':unittest.main()
