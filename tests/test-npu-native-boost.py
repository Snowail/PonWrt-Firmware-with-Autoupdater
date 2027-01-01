#!/usr/bin/env python3
"""Exercise actual generated native boost control against fake sysfs.
No hardware access; model Linux cpufreq boost_set_sw auto max=1400 on enable.
"""
import pathlib, tempfile, subprocess, json, sys, unittest
ROOT=pathlib.Path(__file__).resolve().parent
RPC=pathlib.Path(sys.argv.pop(1)).read_text()
SRC=RPC[RPC.index('native_boost=/sys/devices/system/cpu/cpufreq/boost'):RPC.index('oc_state=/tmp/ponwrt-airoha-npu')]
assert 'native_dispatch_max "$input"' in RPC and '# GRAPHITE_PLL_RELEASE_GATE' in RPC
STUB=r'''
cpu_uint(){ case "$1" in ''|0|0*|*[!0-9]*) return 1;; esac; [ "${#1}" -le 8 ]; }
cpu_word(){ case "$1" in ''|*[!A-Za-z0-9_-]*) return 1;; esac; }
cpu_member(){ local v;for v in $2;do [ "$v" = "$1" ]&&return 0;done;return 1; }
cpu_error(){ printf '{"error":"%s"}\n' "$1"; }
oc_reason(){ OC_REASON="$1";return 1; }
oc_active(){ [ -e "$NPU_STATE_DIR/oc-active" ]; }
oc_temperature(){ [ "$(cat "$F/temp")" -ge 10 ] && [ "$(cat "$F/temp")" -le 65 ]; }
native_fip(){ [ "$(cat "$F/fip-ok")" = 1 ]; }
# cpufreq write simulation. Boost necessarily raises max to 1400; this must
# occur only with measured powersave frequency <= stock. Record every write.
native_write(){
 local file="$1" value="$2" gov
 gov=$(cat "$native_policy/scaling_governor")
 printf '%s %s %s\n' "${file##*/}" "$value" "$gov" >> "$F/log"
 if [ -e "$F/fail-target" ] && [ "$file" = "$native_policy/scaling_max_freq" ] && [ "$value" = 1250000 ]; then return 1;fi
 printf '%s\n' "$value" > "$file"
 case "$file" in
 "$native_boost")
  [ "$gov" = powersave ] || { touch "$F/unsafe";return 1; }
  if [ "$value" = 1 ]; then
   printf '1400000\n' > "$native_policy/cpuinfo_max_freq"
   printf '1400000\n' > "$native_policy/scaling_max_freq"
   [ "$(cat "$native_policy/cpuinfo_cur_freq")" -le 1200000 ] || { touch "$F/unsafe";return 1; }
  else
   # Linux retains the cached hardware maximum after boost disable.
   printf '1200000\n' > "$native_policy/scaling_max_freq"
  fi;;
 "$native_policy/scaling_governor")
  if [ "$value" = powersave ];then cat "$native_policy/scaling_min_freq" > "$native_policy/cpuinfo_cur_freq"
  else cat "$native_policy/scaling_max_freq" > "$native_policy/cpuinfo_cur_freq";fi;;
 esac
}
'''
class Native(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.p=pathlib.Path(self.tmp.name);p=self.p
  for path in ['cpufreq/policy0','dt/chosen','sysinfo','state']:(p/path).mkdir(parents=True,exist_ok=True)
  self.put('sysinfo/board_name','nokia,xg-040g-md-ubi\n')
  self.put('dt/compatible',b'nokia,xg-040g-md-ubi\0airoha,an7581\0airoha,en7581\0')
  self.put('dt/chosen/ponwrt,oc-profile-abi',b'1\0')
  self.put('dt/chosen/ponwrt,uboot-release',b'1.0.0\0')
  self.put('dt/chosen/ponwrt,uboot-build',b'8b7cb4ea7e9186ecf7551ada7b84393cb396be19\0')
  self.put('dt/chosen/ponwrt,uboot-source',b'4686fb7f71d7a5f22a223b854fb0e5c291b48b48+ponwrt-oc-v1\0')
  self.put('cpufreq/boost','0\n')
  for f,v in {'scaling_min_freq':'500000','scaling_max_freq':'1200000','cpuinfo_max_freq':'1200000','cpuinfo_cur_freq':'900000','scaling_governor':'ondemand','scaling_available_governors':'ondemand powersave performance','scaling_available_frequencies':' '.join(map(str,range(500000,1200001,50000))),'scaling_boost_frequencies':'1250000 1300000 1350000 1400000'}.items():self.put('cpufreq/policy0/'+f,v+'\n')
  self.put('temp','55\n');self.put('fip-ok','1\n')
  src=SRC
  for a,b in {'/sys/devices/system/cpu/cpufreq':'cpufreq','/proc/device-tree':'dt','/tmp/sysinfo':'sysinfo'}.items():src=src.replace(a,str(p/b))
  self.put('run.sh','#!/bin/sh\nF='+str(p)+'\nNPU_STATE_DIR="$F/state"\n'+src+'\n'+STUB+'\ncase "$1" in probe) oc_native_probe; printf \'{"available":%s,"active":%s,"reason":"%s"}\\n\' "$OC_AVAILABLE" "$OC_ACTIVE" "$OC_REASON";; apply) native_apply_max "$2";; esac\n')
 def tearDown(self):self.tmp.cleanup()
 def put(self,k,v):
  p=self.p/k;p.write_bytes(v if isinstance(v,bytes) else v.encode())
 def read(self,k):return (self.p/k).read_text().strip()
 def call(self,*a):
  return json.loads(subprocess.run(['sh',str(self.p/'run.sh'),*map(str,a)],check=True,capture_output=True,text=True).stdout)
 def no_writes(self):self.assertFalse((self.p/'log').exists())
 def test_default_and_apply_restore(self):
  self.assertTrue(self.call('probe')['available']);self.assertFalse(self.call('probe')['active'])
  r=self.call('apply',1250000);self.assertEqual(r['result'],'ok',r)
  self.assertTrue(self.call('probe')['active'])
  self.assertEqual(self.read('cpufreq/policy0/scaling_max_freq'),'1250000')
  self.assertEqual(self.read('cpufreq/policy0/cpuinfo_cur_freq'),'1250000')
  self.assertFalse((self.p/'unsafe').exists())
  self.assertIn('boost 1 powersave',self.read('log'))
  r=self.call('apply',1200000);self.assertEqual(r['result'],'ok',r)
  self.assertEqual(self.read('cpufreq/boost'),'0');self.assertEqual(self.read('cpufreq/policy0/scaling_max_freq'),'1200000')
  self.assertEqual(self.read('cpufreq/policy0/scaling_governor'),'ondemand')
  self.assertEqual(self.read('cpufreq/policy0/cpuinfo_max_freq'),'1400000')
  self.assertTrue(self.call('probe')['available']);self.assertFalse(self.call('probe')['active'])
 def test_old_uboot(self):
  self.put('dt/chosen/ponwrt,uboot-release',b'0.9.9\0')
  self.assertFalse(self.call('probe')['available']);self.assertIn('error',self.call('apply',1250000));self.no_writes()
 def test_variant_and_malformed(self):
  self.put('dt/variant',b'usb-sfp\0');self.assertFalse(self.call('probe')['available']);self.no_writes()
  (self.p/'dt/variant').unlink();self.put('dt/chosen/ponwrt,uboot-release',b'1.0\0.0')
  self.assertFalse(self.call('probe')['available']);self.no_writes()
 def test_missing_table_fip_temperature(self):
  self.put('cpufreq/policy0/scaling_boost_frequencies','');self.assertFalse(self.call('probe')['available'])
  self.put('cpufreq/policy0/scaling_boost_frequencies','1250000 1300000 1350000 1400000\n')
  self.put('fip-ok','0');self.assertIn('error',self.call('apply',1250000));self.no_writes()
  self.put('fip-ok','1');self.put('temp','66');self.assertIn('error',self.call('apply',1250000));self.no_writes()
 def test_bad_targets_and_1400(self):
  for f in (1150000,1275000,1450000,0,'x'):
   self.assertIn('error',self.call('apply',f));self.no_writes()
  self.assertEqual(self.call('apply',1400000)['result'],'ok')
  self.assertEqual(self.read('cpufreq/policy0/scaling_max_freq'),'1400000')
  self.assertFalse((self.p/'unsafe').exists())
 def test_rollback_if_target_write_fails(self):
  self.put('fail-target','1')
  self.assertIn('default maximum restored',self.call('apply',1250000)['error'])
  self.assertEqual(self.read('cpufreq/boost'),'0');self.assertEqual(self.read('cpufreq/policy0/scaling_max_freq'),'1200000')
  self.assertEqual(self.read('cpufreq/policy0/scaling_governor'),'ondemand');self.assertFalse((self.p/'unsafe').exists())
if __name__=='__main__':unittest.main(verbosity=2)
