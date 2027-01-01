#!/usr/bin/env python3
from pathlib import Path
import hashlib,subprocess,tempfile,sys,os
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1])
base=repo/'tools/release-v1/native/firewall4'
files={}
for line in (base/'native-fw4.sha256').read_text().splitlines():
 sha,rel=line.split();src=(root/rel.removeprefix('root/')).read_bytes()
 assert hashlib.sha256(src).hexdigest()==sha;files[rel]=src
with tempfile.TemporaryDirectory() as tmp:
 t=Path(tmp);p=t/'root/sbin/fw4'
 for rel,src in files.items():
  f=t/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(src)
 subprocess.run(['patch','--fuzz=0','-p1','-i',str(base/'996-graphite-mwan-guard.patch')],cwd=t,check=True)
 subprocess.run(['bash','-n',str(p)],check=True)
 assert 'graphite_policy: getenv("PONWRT_MWAN_FORCE_SOFTWARE") == "1"' in (t/'root/usr/share/firewall4/main.uc').read_text()
 assert 'graphite_policy ? [] : fw4.resolve_offload_devices()' in (t/'root/usr/share/firewall4/templates/ruleset.uc').read_text()
 # Native ARM64 ucode executes exactly this gate expression, proving
 # the native flowtable selector isn't evaluated in managed state.
 qemu=Path('/usr/bin/qemu-aarch64-static')
 if qemu.exists():
  code='let policy=getenv("PONWRT_MWAN_FORCE_SOFTWARE") == "1"; let fw4={resolve_offload_devices:()=>["eth0"]}; print(length(policy ? [] : fw4.resolve_offload_devices()));'
  for flag,expected in [('1','0'),('','1')]:
   out=subprocess.check_output([str(qemu),'-L',str(root),str(root/'usr/bin/ucode'),'-e',code],env={**os.environ,'PONWRT_MWAN_FORCE_SOFTWARE':flag},text=True)
   assert out==expected,out
 board=t/'board';board.write_text('nokia,xg-040g-md-ubi\n')
 engine=t/'engine';engine.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\nexit 23\n');engine.chmod(0o755)
 s=p.read_text().replace('/tmp/sysinfo/board_name',str(board)).replace('/usr/libexec/ponwrt-multiwan-engine',str(engine))
 s=s.replace('/etc/ponwrt-multiwan/offload-transaction.json',str(t/'journal')).replace('/tmp/ponwrt-multiwan-ppe-owned',str(t/'scope')).replace('/tmp/ponwrt-multiwan-owned',str(t/'policy')).replace('/tmp/ponwrt-multiwan-ppe-ethernet-route',str(t/'route'))
 p.write_text(s)
 for op in ['start','reload','stop','flush','restart','reload-sets']:
  out=subprocess.run(['bash',str(p),'-q','-v',op],text=True,capture_output=True)
  assert out.returncode==23 and out.stdout.splitlines()==['fw4-mutate',op,'q','v'],out
 v=subprocess.check_output(['bash',str(p),'graphite-mwan-guard-version'],text=True)
 assert v.strip()=='graphite-fw4-mwan-guard-v1'
 # Deliberately missing guard implementation, with active ownership:
 engine.unlink();out=subprocess.run(['bash',str(p),'reload'],capture_output=True,text=True)
 assert out.returncode!=0 and 'guard is unavailable' in out.stderr
 print('PASS exact native fw4 patch, all mutation verbs, CLI options, missing guard fail-closed')
