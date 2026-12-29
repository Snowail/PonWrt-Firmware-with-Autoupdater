#!/usr/bin/env python3
"""Exercise the exact same-owner native uhttpd HTTPS block with isolated
config/procd/guard boundary fixtures. No host service changes."""
import argparse,subprocess,tempfile
from pathlib import Path
def main():
 p=argparse.ArgumentParser();p.add_argument('patched_init',type=Path);a=p.parse_args()
 s=a.patched_init.read_text()
 block=s[s.index('\tconfig_get https "$cfg" listen_https\n\t# A PonWrt-owned'):s.index('\n\tconfig_get json_script "$cfg" json_script')]
 with tempfile.TemporaryDirectory(prefix='tls-init-fixture-')as t:
  d=Path(t)
  (d/'ssl').touch();(d/'cert').write_text('fixture cert');(d/'key').write_text('fixture key')
  (d/'helper').write_text('#!/bin/sh\ncase "$1" in start-check) [ "$PASS_GUARD" = 1 ];; redirect-check) [ "$PASS_REDIRECT" = 1 ];; *) exit 1;; esac\n');(d/'helper').chmod(0o755)
  b=block.replace('/usr/libexec/ponwrt-tls-control',str(d/'helper')).replace('/lib/libustream-ssl.so',str(d/'ssl'))
  # Existing native config getter and procd append behavior is represented
  # only by exact argument capture, so no uhttpd daemon is started here.
  script='''#!/bin/sh
config_get() {
 local value=
 case "$3" in
 listen_https) value='10.0.0.1:443 [fd00::1]:443';;
 ponwrt_tls_owner) value="$OWNER";;
 key) value="$FIX/key";;
 cert) value="$FIX/cert";;
 redirect_https) value="$WANT_REDIRECT";;
 esac
 eval "$1=\\"$value\\""
}
config_get_bool() { config_get "$@"; }
append_arg() { printf 'arg:%s:%s\\n' "$2" "$3"; }
append_bool() { [ "$WANT_REDIRECT" != 1 ] || printf 'flag:%s\\n' "$3"; }
procd_append_param() { [ "$1" = command ] && printf '%s:%s\\n' "$2" "$3" || :; }
config_foreach() { echo 'generated fallback'; }
cfg=main
execute() {
'''+b+'\nreturn 0\n}\nexecute\n'
  f=d/'run.sh';f.write_text(script)
  cases=[('',0,0,1,True,True),('v1',0,1,1,False,False),('v1',1,0,1,True,False),('v1',1,1,1,True,True),('v1',1,1,0,True,False)]
  import os
  for owner,guard,red,want,listen,redirect in cases:
   env={**os.environ,'OWNER':owner,'PASS_GUARD':str(guard),'PASS_REDIRECT':str(red),'WANT_REDIRECT':str(want),'FIX':str(d)}
   out=subprocess.check_output(['sh',f],env=env,text=True)
   assert ('-s:10.0.0.1:443' in out)==listen,(owner,guard,out)
   assert ('-s:[fd00::1]:443' in out)==listen
   assert ('flag:-q' in out or '-q:' in out)==redirect,(owner,guard,red,want,out)
   assert 'generated fallback' not in out
  # Managed helper succeeds, but key files vanish between guard check and
  # native -s branch: DO NOT fall back to generic self-signed generation.
  (d/'key').write_text('')
  out=subprocess.check_output(['sh',f],env={**os.environ,'OWNER':'v1','PASS_GUARD':'1','PASS_REDIRECT':'0','WANT_REDIRECT':'0','FIX':str(d)},text=True)
  assert 'generated fallback' not in out and '-s:' not in out
  (d/'key').write_text('fixture key')
  # Managed helper absent: exact native HTTPS branch must fail closed.
  (d/'helper').unlink()
  out=subprocess.check_output(['sh',f],env={**os.environ,'OWNER':'v1','PASS_GUARD':'1','PASS_REDIRECT':'1','WANT_REDIRECT':'1','FIX':str(d)},text=True)
  assert '-s:' not in out and 'generated fallback' not in out
 print('PASS exact patched native init HTTPS/redirect gating, preserves unmarked custom behavior, fails closed with missing helper and no generic selfsigned fallback.')
if __name__=='__main__':main()
