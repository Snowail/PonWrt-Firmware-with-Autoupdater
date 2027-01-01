#!/usr/bin/env python3
"""Actual POSIX shell procd wrapper TERM handling, isolated fake engine.
All subprocesses are our own local test processes; no daemon/network/disk actions."""
import os,pathlib,signal,subprocess,tempfile,time
repo=pathlib.Path(__file__).resolve().parents[1]
source=(repo/'overlay/usr/libexec/ponwrt-fileshare-run').read_text()
assert "trap stop_share TERM INT" in source
with tempfile.TemporaryDirectory() as td:
 d=pathlib.Path(td);engine=d/'engine';wrapper=d/'run';log=d/'log';stop=d/'stop'
 engine.write_text(f'''#!/bin/sh
case "$1" in
 supervise)
   echo "start:$2" >> "{log}"
   if [ "${{FAIL:-0}}" = 1 ];then exit 1;fi
   while [ ! -e "{stop}" ];do sleep 0.05;done
   echo "engine-cleanup:$2" >> "{log}"
   exit 0;;
 stop) echo "stop:$2" >> "{log}"; touch "{stop}";;
 recover) echo "recover:$2" >> "{log}";;
 *) exit 1;;esac
''');engine.chmod(0o755)
 wrapper.write_text(source.replace('/usr/libexec/ponwrt-fileshare-engine',str(engine)));wrapper.chmod(0o755)
 for proto in ('ftp','smb'):
  log.write_text('');stop.unlink(missing_ok=True)
  proc=subprocess.Popen([str(wrapper),proto],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  deadline=time.monotonic()+5
  while 'start:' not in log.read_text() and time.monotonic()<deadline:time.sleep(.05)
  assert 'start:'+proto in log.read_text()
  proc.send_signal(signal.SIGTERM)
  assert proc.wait(timeout=10)==0
  assert log.read_text().splitlines()==[f'start:{proto}',f'stop:{proto}',f'engine-cleanup:{proto}',f'recover:{proto}'],log.read_text()
 log.write_text('');stop.unlink(missing_ok=True)
 p=subprocess.run([str(wrapper),'ftp'],env=dict(os.environ,FAIL='1'),capture_output=True,timeout=5)
 assert p.returncode==1 and log.read_text().splitlines()==['start:ftp','recover:ftp']
 assert subprocess.run([str(wrapper),'evil'],capture_output=True).returncode!=0
print('PASS actual shell TERM stop marker and graceful cleanup, crash cleanup-only, fixed protocol dispatch; no live services')
