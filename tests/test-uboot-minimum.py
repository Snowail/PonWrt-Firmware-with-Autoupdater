#!/usr/bin/env python3
"""Native validation/include regression fixtures; no actual sysupgrade writes.
Set GRAPHITE_NATIVE_ROOT to the built target root for actual BusyBox ash,
OpenWrt include(), jshn, fwtool and jsonfilter AArch64/QEMU coverage.
"""
import json,os,shlex,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
HOOK=ROOT/'overlay/lib/upgrade/ponwrt-uboot-requirement.sh'
VALIDATOR=ROOT/'overlay/usr/libexec/validate_firmware_image'
NATIVE=os.getenv('GRAPHITE_NATIVE_ROOT')
QEMU=os.getenv('GRAPHITE_QEMU','qemu-aarch64-static')
# Exact upstream include() uses its own positional arguments.
INCLUDE='''include() {
 local file
 for file in $(ls $1/*.sh 2>/dev/null); do
  . $file
 done
}'''
# Minimal host JSON fixture only when no built root is supplied. The native
# integration suite uses real libubox JSON functions and binaries instead.
JSHN='''json_set_namespace() { [ "$#" = 2 ] && eval "$2=fixture"; return 0; }
json_init() { rm -f "$FIXTURE/tests"; }
json_add_object() { JSON_IN_TESTS=1; }
json_close_object() { JSON_IN_TESTS=0; }
json_add_boolean() { echo "$JSON_IN_TESTS $1 $2" >> "$FIXTURE/tests"; }
json_dump() {
 python3 -c 'import json,os; d={"tests":{}}; [ (d["tests"] if a=="1" else d).__setitem__(k,v=="1") for a,k,v in (l.split() for l in open(os.environ["FIXTURE"]+"/tests")) ]; print(json.dumps(d))'
}
'''
class Minimum(unittest.TestCase):
 def setUp(self):
    self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=Path(self.t.name)
    b=self.p/'bin';b.mkdir()
    u=self.p/'upgrade';u.mkdir()
    self.env={**os.environ,'FIXTURE':str(self.p),'PATH':str(b)+':'+os.environ['PATH']}
    self.native=Path(NATIVE) if NATIVE else None
    self.runner=['/bin/sh']
    if self.native:
      self.runner=[QEMU,'-L',str(self.native),str(self.native/'bin/busybox'),'ash']
      for name in ('fwtool','jsonfilter','jshn'):
        cmd=shlex.join([QEMU,'-L',str(self.native),str(self.native/'usr/bin'/name)])
        self.put('bin/'+name,'#!/bin/sh\nexec '+cmd+' "$@"\n')
      self.put('functions',(self.native/'lib/functions.sh').read_text())
      self.put('jshn',(self.native/'usr/share/libubox/jshn.sh').read_text())
    else:
      self.put('functions',INCLUDE+'\n')
      self.put('jshn',JSHN)
      self.put('bin/fwtool','#!/bin/sh\n[ "$1" = -q ] && [ "$2" = -i ] || exit 1\ncp "$4" "$3"\n')
      self.put('bin/jsonfilter','#!/usr/bin/env python3\nimport json,sys\nv=json.load(open(sys.argv[2])).get("minimum_uboot")\nif isinstance(v,str):print(v)\n')
    self.put('system','')
    self.put('bin/uboot','#!/bin/sh\n[ "$1" = --require-version ] && [ "$2" = 1.2.0 ] && [ ! -e "$FIXTURE/unknown" ]\n')
    self.put('lock','ponwrt_maintenance_lock(){ [ ! -e "$FIXTURE/busy" ]; }\n')
    for f in b.iterdir():f.chmod(0o755)
    h=HOOK.read_text().replace('/usr/sbin/ponwrt-uboot',str(b/'uboot')).replace('/usr/libexec/ponwrt-maintenance-lock',str(self.p/'lock')).replace('/etc/ponwrt-uboot-interrupted',str(self.p/'interrupted'))
    self.put('upgrade/ponwrt-uboot-requirement.sh',h)
    self.put('upgrade/platform.sh','''fwtool_check_signature(){ [ ! -e "$FIXTURE/badsig" ]; }
fwtool_check_image(){ [ ! -e "$FIXTURE/wrongboard" ]; }
platform_check_image(){
 [ "$#" = 1 ] && [ -f "$1" ] || return 74
 notify_firmware_test_result fixture_platform 1
 [ ! -e "$FIXTURE/broken" ] || return 74
 [ ! -e "$FIXTURE/invalid" ]
}
''')
    self.put('sysupgrade','#!/bin/sh\n. "$FIXTURE/functions"\nIMAGE="$1"; include "$FIXTURE/upgrade"\necho native-write-would-continue\n')
    v=VALIDATOR.read_text().replace('/lib/functions/system.sh',str(self.p/'system')).replace('/lib/functions.sh',str(self.p/'functions')).replace('/usr/share/libubox/jshn.sh',str(self.p/'jshn')).replace('include /lib/upgrade','include '+str(u))
    self.put('validate_firmware_image',v)
    for n in ('sysupgrade','validate_firmware_image'):(self.p/n).chmod(0o755)
 def put(self,n,s):(self.p/n).write_text(s)
 def run_script(self,cmd,path,extra=None):
    return subprocess.run([*self.runner,str(self.p/cmd),str(path)],env={**self.env,**(extra or {})},capture_output=True,text=True)
 def call(self,cmd,meta,extra=None):
    self.put('metadata',meta if isinstance(meta,str) else json.dumps(meta))
    if self.native:
      self.put('image','test fixture binary\n')
      subprocess.run([str(self.p/'bin/fwtool'),'-I',str(self.p/'metadata'),str(self.p/'image')],check=True,env=self.env,capture_output=True)
    else:
      self.put('image',(self.p/'metadata').read_text())
    return self.run_script(cmd,self.p/'image',extra)
 def validate(self,meta,extra=None):
    r=self.call('validate_firmware_image',meta,extra)
    self.assertEqual(r.returncode,0,r.stderr)
    result=json.loads(r.stdout)
    self.assertTrue(result['tests']['fixture_platform'],r.stderr)
    return result
 def test_legacy_and_equal(self):
    for m in ({},{'other':'value'},{'minimum_uboot':'1.2.0'}):
      self.assertEqual(self.call('sysupgrade',m).returncode,0)
      result=self.validate(m)
      self.assertTrue(result['valid'])
      self.assertTrue(result['tests']['ponwrt_minimum_uboot'])
 def test_minimum_force_unavailable(self):
    for m in ({'minimum_uboot':'1.10.0'},{'minimum_uboot':None},{'minimum_uboot':[]},{'minimum_uboot':'01.2.0'},'{"minimum_uboot":"1.2.0","minimum_uboot":"1.2.0"}'):
      r=self.call('sysupgrade',m,{'FORCE':'1'});self.assertNotEqual(r.returncode,0)
      result=self.validate(m,{'FORCE':'1'});self.assertFalse(result['valid']);self.assertFalse(result['forceable']);self.assertFalse(result['tests']['ponwrt_minimum_uboot'])
    self.put('unknown','x');self.assertNotEqual(self.call('sysupgrade',{'minimum_uboot':'1.2.0'}).returncode,0)
    self.assertFalse(self.validate({'minimum_uboot':'1.2.0'})['forceable'])
 def test_interrupt_and_backup(self):
    for state in ('interrupted','busy'):
      self.put(state,'x')
      self.assertNotEqual(self.call('sysupgrade',{}, {'FORCE':'1'}).returncode,0)
      self.assertEqual(self.call('sysupgrade',{}, {'CONF_BACKUP':'config.tgz'}).returncode,0)
      self.assertEqual(self.call('sysupgrade',{}, {'CONF_RESTORE':'config.tgz'}).returncode,0)
      self.assertEqual(self.call('sysupgrade',{}, {'CONF_BACKUP_LIST':'1'}).returncode,0)
      result=self.validate({}, {'FORCE':'1'})
      self.assertFalse(result['valid']);self.assertFalse(result['forceable']);self.assertFalse(result['tests']['ponwrt_uboot_maintenance'])
      (self.p/state).unlink()
    (self.p/'interrupted').symlink_to(self.p/'missing')
    self.assertFalse(self.validate({})['forceable'])
 def test_original_native_results_are_preserved(self):
    for state,test,forceable in (('badsig','fwtool_signature',True),('wrongboard','fwtool_device_match',True),('invalid',None,True),('broken',None,False)):
      self.put(state,'x');result=self.validate({})
      self.assertFalse(result['valid']);self.assertEqual(result['forceable'],forceable)
      if test:self.assertFalse(result['tests'][test])
      (self.p/state).unlink()
 def test_no_metadata_and_bad_path(self):
    self.put('image','legacy binary\n')
    if self.native:
      r=self.run_script('validate_firmware_image',self.p/'image')
      self.assertTrue(json.loads(r.stdout)['tests']['ponwrt_minimum_uboot'])
    r=self.run_script('validate_firmware_image',self.p/'upgrade')
    result=json.loads(r.stdout);self.assertFalse(result['valid']);self.assertFalse(result['forceable'])
 def test_exact_built_candidate_when_supplied(self):
    image=os.getenv('GRAPHITE_TEST_IMAGE')
    if not self.native or not image:self.skipTest('requires built native root and candidate ITB')
    result=json.loads(self.run_script('validate_firmware_image',image).stdout)
    self.assertTrue(result['valid']);self.assertTrue(result['tests']['ponwrt_minimum_uboot'])
if __name__=='__main__':unittest.main(verbosity=2)
