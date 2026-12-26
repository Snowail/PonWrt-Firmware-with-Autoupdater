"""Offline test of experimental NPU OC shell fragment. No real MMIO/system writes."""
import json, os, pathlib, subprocess, tempfile, unittest
SOURCE = pathlib.Path(__file__).resolve().parents[2]/"modified/advanced.sh"
if not SOURCE.exists():
    SOURCE = pathlib.Path(__file__).resolve().parents[1]/"tools/npu/advanced.sh"
MOCK = r'''#!/usr/bin/env python3
import json, pathlib, os, sys
p=pathlib.Path(os.environ['FIXTURE']); a=sys.argv[1:]
state=p/'registers'; q=json.loads(state.read_text())
# Model BL31 changing to stock PLL if governor switches to performance.
gov=(p/'policy/scaling_governor').read_text().strip()
if gov=='performance' and not q.get('transition'):
 q['transition']=True
 pcw=q['pcw_addr'];q[pcw]=(q[pcw]&0xffffff)|(q['stock']//50<<24)
 state.write_text(json.dumps(q))
addr=a[0].lower()
with (p/'mmio.log').open('a') as f:f.write(('W' if len(a)==3 else 'R')+' '+addr+' '+(' '.join(a[2:]))+'\n')
if addr not in q: sys.exit(1)
if len(a)==3:
 if q.get('fail_addr')==addr:
  if q.get('fail_once'): q.pop('fail_addr');state.write_text(json.dumps(q))
  sys.exit(1)
 value=int(a[2],16)
 q[addr]=value
 state.write_text(json.dumps(q))
else:
 if q.get('bad_read')==addr:print("malformed");sys.exit(0)
 print(hex(q[addr]))
'''
JSONFILTER=r'''#!/usr/bin/env python3
import json,sys
try:
 x=json.load(sys.stdin);v=x[sys.argv[-1][2:]]
 if isinstance(v,(str,int)) and not isinstance(v,bool): print(v)
except Exception:pass
'''
class Advanced(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.p=pathlib.Path(self.tmp.name)
  for d in ['policy','thermal/thermal_zone0','state','sysinfo','bin']:(self.p/d).mkdir(parents=True)
  self.write('sysinfo/board_name','nokia,xg-040g-md-ubi\n')
  self.write('compatible',b'nokia,xg-040g-md-ubi\0airoha,an7581\0airoha,en7581\0')
  for k,v in {'cpuinfo_max_freq':'1200000','scaling_max_freq':'1200000','scaling_min_freq':'500000','scaling_available_frequencies':'500000 1000000 1200000','scaling_governor':'schedutil','scaling_available_governors':'schedutil performance','boost':'0'}.items():self.write('policy/'+k,v+'\n')
  self.write('thermal/thermal_zone0/type','cpu-thermal\n');self.write('thermal/thermal_zone0/temp','45000\n')
  self.write('uptime','1000.20 0.0\n')
  self.reg={'pcw_addr':'0x1fa202b4','stock':1200,'0x1fb00064':14<<16,'0x1fa201e0':1,'0x1efbe640':18,'0x1efbe7c0':1<<9,'0x1fa20268':0,'0x1fa202b4':20<<24,'0x1fa202b8':0}
  self.save()
  for n,s in [('devmem',MOCK),('jsonfilter',JSONFILTER),('hexdump',"#!/bin/sh\nprintf '%064d' 1\n")]:
   self.write('bin/'+n,s);(self.p/'bin'/n).chmod(0o755)
  src=SOURCE.read_text();subs={'/tmp/ponwrt-airoha-npu':'state','/sys/devices/system/cpu/cpufreq/policy0':'policy','/tmp/sysinfo/board_name':'sysinfo/board_name','/proc/device-tree/compatible':'compatible','/sys/class/thermal':'thermal','/sys/devices/system/cpu/cpufreq/boost':'policy/boost','/proc/uptime':'uptime'}
  for a,b in subs.items():src=src.replace(a,str(self.p/b))
  self.write('test.sh','#!/bin/sh\njson_escape(){ printf "%s" "$1"; }\n'+src+'\ncase "$1" in probe) oc_probe; printf \'{"available":%s,"reason":"%s","min":%d,"max":%d,"active":%s}\\n\' "$OC_AVAILABLE" "$OC_REASON" "$OC_MIN" "$OC_MAX" "$OC_ACTIVE";; arm) arm_overclock "$2";; set) set_overclock "$2";; esac\n')
 def tearDown(self):self.tmp.cleanup()
 def write(self,n,v):
  p=self.p/n;p.write_bytes(v if isinstance(v,bytes) else v.encode())
 def save(self):self.write('registers',json.dumps(self.reg))
 def call(self,op,data={}):
  out=subprocess.run(['sh',str(self.p/'test.sh'),op,json.dumps(data)],env={**os.environ,'PATH':str(self.p/'bin')+':'+os.environ['PATH'],'FIXTURE':str(self.p)},capture_output=True,text=True,check=True)
  return json.loads(out.stdout)
 def writes(self):return [i for i in self.log() if i.startswith('W')]
 def log(self):return (self.p/'mmio.log').read_text().splitlines() if (self.p/'mmio.log').exists() else []
 def token(self,target=1250):return self.call('arm',{'freq_mhz':target})['token']
 def test_unsupported_never_read(self):
  self.write('sysinfo/board_name','nokia,xg-040g-md-ubi-usb-sfp\n')
  self.assertFalse(self.call('probe')['available']);self.assertEqual([],self.log())
 def test_wrong_compatible_never_read(self):
  self.write('compatible',b'nokia,xg-040g-md-ubi\0airoha,an7583\0')
  self.assertFalse(self.call('probe')['available']);self.assertEqual([],self.log())
 def test_bad_temp_never_read(self):
  self.write('thermal/thermal_zone0/temp','66000\n')
  self.assertFalse(self.call('probe')['available']);self.assertEqual([],self.log())
 def test_wrong_chip_id_no_write(self):
  self.reg['0x1fb00064']=16<<16;self.save()
  self.assertFalse(self.call('probe')['available']);self.assertEqual(['R 0x1fb00064 '],self.log())
 def test_no_headroom(self):
  self.write('policy/cpuinfo_max_freq','1600000\n');self.write('policy/scaling_max_freq','1600000\n');self.write('policy/scaling_available_frequencies','1000000 1600000\n')
  self.assertFalse(self.call('probe')['available']);self.assertEqual([],self.log())
 def test_read_only_and_range(self):
  self.assertEqual(1250,self.call('probe')['min']);self.assertEqual([],self.writes())
  self.assertIn('error',self.call('arm',{'freq_mhz':1251}));self.assertEqual([],self.writes())
 def test_token_expiry(self):
  t=self.token();self.write('uptime','1031.0 0.0\n')
  self.assertIn('error',self.call('set',{'freq_mhz':1250,'token':t}));self.assertEqual([],self.writes())
  self.assertFalse((self.p/'state/oc-token').exists())
 def test_success_and_one_use(self):
  t=self.token();self.assertEqual([],self.writes())
  self.assertIn('error',self.call('set',{'freq_mhz':1250,'token':'f'*64}));self.assertEqual([],self.writes())
  v=self.call('set',{'freq_mhz':1250,'token':t});self.assertEqual(1250,v['actual_mhz'])
  self.assertTrue((self.p/'state/oc-active').exists())
  self.assertTrue(self.call('probe')['active'])
  self.assertIn('error',self.call('set',{'freq_mhz':1250,'token':t}))
  q=json.loads((self.p/'registers').read_text());self.assertEqual(25,q['0x1fa202b4']>>24);self.assertEqual(0,q['0x1fa20268']);self.assertEqual(1,(q['0x1efbe7c0']>>9)&3)
  self.assertNotIn('error',v)
 def test_verified_rollback_uses_post_governor_snapshot(self):
  self.reg['fail_addr']='0x1fa202b4';self.reg['fail_once']=True;self.save()
  t=self.token();v=self.call('set',{'freq_mhz':1250,'token':t})
  self.assertEqual('verified',v.get('rollback'))
  q=json.loads((self.p/'registers').read_text());self.assertEqual(24,q['0x1fa202b4']>>24)
  self.assertEqual('schedutil',(self.p/'policy/scaling_governor').read_text().strip())
  self.assertFalse((self.p/'state/oc-active').exists())
  self.assertIn('error',self.call('arm',{'freq_mhz':1250}))
 def test_unverified_rollback_blocks(self):
  self.reg['fail_addr']='0x1fa202b4';self.save()
  t=self.token();v=self.call('set',{'freq_mhz':1250,'token':t})
  self.assertEqual('unverified',v.get('rollback'));self.assertTrue((self.p/'state/oc-active').exists())
 def test_missing_temp_rechecked_before_set(self):
  t=self.token();self.write('thermal/thermal_zone0/temp','99999\n')
  self.assertIn('error',self.call('set',{'freq_mhz':1250,'token':t}));self.assertEqual([],self.writes())
 def test_mf_variant(self):
  self.write('sysinfo/board_name','nokia,xg-040g-mf\n');self.write('compatible',b'nokia,xg-040g-mf\0airoha,an7583\0airoha,en7583\0')
  self.reg['0x1fb00064']=16<<16;self.reg['pcw_addr']='0x1fa202ac';self.reg['0x1fa202ac']=20<<24;self.reg['0x1fa202b0']=0;self.save()
  t=self.token();v=self.call('set',{'freq_mhz':1250,'token':t});self.assertEqual(1250,v['actual_mhz'])
  self.assertFalse(any('0x1fa202b4' in l for l in self.writes()))
if __name__=='__main__':unittest.main(verbosity=2)
