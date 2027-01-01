#!/usr/bin/env python3
"""Exercise the actual integrated PLL+stress source with isolated register,
temp, clock/CPU fixtures. Never accesses real router hardware.

Optional diagnostic: python3 tests/test-npu-stress.py RPC_SOURCE --fast-fixture
uses a compiled equivalent JSON mock for devmem/jsonfilter on hosts where
spawning many Python processes triggers the real sensor timing guard. All
production timer limits, assertions, real time and defaults remain unchanged."""
import importlib.util,json,os,pathlib,subprocess,sys,time,unittest,shutil,tempfile,ctypes.util,re
ROOT=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('advanced_fixture',ROOT/'test-npu-advanced.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
FAST_BINARY=None
if '--fast-fixture' in sys.argv:
 sys.argv.remove('--fast-fixture')
 cc=shutil.which('cc');lib=ctypes.util.find_library('json-c')
 if not cc or not lib or not re.fullmatch(r'[A-Za-z0-9._+\-]+',lib):
    raise SystemExit('--fast-fixture requires a local C compiler and shared libjson-c; default fixture does not.')
 FAST_TOOLS=tempfile.TemporaryDirectory(prefix='ponwrt-npu-fast-')
 FAST_BINARY=pathlib.Path(FAST_TOOLS.name)/'fixture'
 subprocess.run([cc,'-O2','-Wall','-Wextra','-Wno-sign-compare','-o',str(FAST_BINARY),str(ROOT/'fixtures/npu-fast-mock.c'),'-l:'+lib],check=True)
SOURCE=pathlib.Path(sys.argv.pop(1)).read_text()
class Stress(unittest.TestCase):
 def setUp(self):
    self.a=mod.Advanced();self.a.setUp();self.p=self.a.p
    (self.p/'chosen').mkdir()
    start=SOURCE.index('oc_state=/tmp/ponwrt-airoha-npu')
    end=SOURCE.index('# devmem prints',start)
    src=SOURCE[start:end]
    # Only the local fake-MMIO fixture exercises mechanics beyond release gate.
    src=re.sub(r"(?m)^.*# GRAPHITE_PLL_RELEASE_GATE$", "", src)
    for a,b in {'/tmp/ponwrt-airoha-npu':'state','/sys/devices/system/cpu/cpufreq/policy0':'policy','/tmp/sysinfo/board_name':'sysinfo/board_name','/proc/device-tree/compatible':'compatible','/proc/device-tree/chosen':'chosen','/sys/class/thermal':'thermal','/sys/devices/system/cpu/cpufreq/boost':'policy/boost'}.items():src=src.replace(a,str(self.p/b))
    self.a.write('test.sh','#!/bin/sh\njson_escape(){ printf "%s" "$1"; }\n'+src+'\ncase "$1" in arm) arm_overclock "$2";; set) set_overclock "$2" stress;; stop) stress_stop;; status) stress_status;; profile) profile_status;; confirm) confirm_profile "$2";; esac\n')
    jf=self.p/'bin/jsonfilter';jf.write_text(jf.read_text().replace('if isinstance(v,(str,int)) and not isinstance(v,bool): print(v)','if isinstance(v,bool): print(str(v).lower())\n elif isinstance(v,(str,int)): print(v)'))
    self.a.write('bin/nice','#!/bin/sh\nshift 2\nsleep 0.05\nif [ -e "$FIXTURE/fail-check" ]; then printf "bad  input\\n"; else "$@"; fi\n')
    (self.p/'bin/nice').chmod(0o755)
    if FAST_BINARY is not None:
        for name in ('devmem','jsonfilter'):
            shutil.copy2(FAST_BINARY,self.p/'bin'/name)
 def tearDown(self):self.a.tearDown()
 def arm(self):
    return self.a.call('arm',{'freq_mhz':1250})['token']
 def run_test(self,token):
    return self.a.call('set',{'freq_mhz':1250,'token':token})
 def assert_stock(self):
    q=json.loads((self.p/'registers').read_text())
    self.assertEqual(q['0x1fa202b4']>>24,24)
    self.assertEqual((self.p/'policy/scaling_governor').read_text().strip(),'schedutil')
    self.assertFalse((self.p/'state/oc-active').exists())
    self.assertFalse((self.p/'state/stress-run').exists())
 def test_pass(self):
    self.assertFalse(self.a.call('profile')['candidate'])
    self.a.write('chosen/ponwrt,oc-profile-abi',b'1\0')
    self.a.write('chosen/ponwrt,uboot-source',b'4686fb7f71d7a5f22a223b854fb0e5c291b48b48+ponwrt-oc-v1\0')
    self.a.write('chosen/ponwrt,oc-request',('v1:trial:1250:'+'a'*32+'\0').encode())
    self.assertFalse(self.a.call('profile')['tested'])
    self.assertIn('error',self.a.call('confirm',{'confirm':True}))
    r=self.run_test(self.arm())
    self.assertEqual(r['result'],'passed',r)
    self.assertTrue(r['rollback_verified']);self.assertFalse(r['persistent'])
    self.assertGreaterEqual(len(r['samples']),4)
    self.assertTrue((self.p/'state/stress-last').is_file());self.assert_stock()
    self.assertTrue(self.a.call('profile')['tested'])
    self.assertIn('error',self.a.call('confirm',{'confirm':False}))
    self.assertEqual(self.a.call('confirm',{'confirm':True}),{'result':'confirmed','persistent':False})
    self.assertTrue(self.a.call('profile')['confirmed'])
    self.a.write('chosen/ponwrt,oc-request',('v1:trial:1250:'+'b'*32+'\0').encode())
    self.assertFalse(self.a.call('profile')['tested'])
    self.assertIn('error',self.a.call('confirm',{'confirm':True}))
 def test_wrong_hash(self):
    self.a.write('fail-check','x')
    r=self.run_test(self.arm());self.assertEqual(r['result'],'correctness_failure',r);self.assertTrue(r['rollback_verified']);self.assert_stock()
    self.assertFalse((self.p/'state/stress-last').exists())
 def running(self):
    token=self.arm()
    proc=subprocess.Popen(['sh',str(self.p/'test.sh'),'set',json.dumps({'freq_mhz':1250,'token':token})],
             env={**os.environ,'PATH':str(self.p/'bin')+':'+os.environ['PATH'],'FIXTURE':str(self.p)},stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    path=self.p/'state/stress-samples'
    for _ in range(100):
        if path.exists() and path.stat().st_size:break
        if proc.poll() is not None:self.fail(proc.communicate())
        time.sleep(.1)
    else:proc.kill();self.fail('test did not start')
    return proc
 def test_stop(self):
    proc=self.running();self.assertEqual(self.a.call('stop')['result'],'stop_requested')
    out,err=proc.communicate(timeout=15);r=json.loads(out)
    self.assertEqual(r['result'],'stopped',r);self.assertTrue(r['rollback_verified']);self.assert_stock()
 def test_thermal(self):
    proc=self.running();self.a.write('thermal/thermal_zone0/temp','70000\n')
    out,err=proc.communicate(timeout=15);r=json.loads(out)
    self.assertEqual(r['result'],'thermal_or_sensor',r);self.assertTrue(r['rollback_verified']);self.assert_stock()
if __name__=='__main__':unittest.main(verbosity=2)
