#!/usr/bin/env python3
"""Explicit restore raw-link proof: no host networking commands are allowed."""
import os,pathlib,subprocess,tempfile
R=pathlib.Path(__file__).resolve().parents[1]
code=(R/'overlay/usr/libexec/rpcd/ponwrt.local').read_text().replace('. /usr/share/libubox/jshn.sh',':',1).split('case "$1:$2" in')[0]
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);log=d/'log';counter=d/'counter'
 mock=r'''
wired_can_probe(){ [ "$PROBE" = 1 ]; }
wired_carrier(){
 n=$(cat "$COUNTER"); n=$((n+1)); echo "$n" > "$COUNTER"
 if [ "$MODE" = known ]; then echo "$KNOWN"
 elif [ "$n" -eq 1 ]; then echo ""
 elif [ "$MODE" = linked ] && [ "$n" -ge 4 ]; then echo 1
 elif [ "$MODE" = unknown ]; then echo ""
 else echo 0;fi
}
ip(){ echo "$*" >>"$LOG"; }
sleep(){ :; }
'''
 def run(mode,expected,probe=True,known='0'):
  counter.write_text('0');log.write_text('')
  e=dict(os.environ,COUNTER=str(counter),LOG=str(log),MODE=mode,PROBE=str(int(probe)),KNOWN=known)
  result=subprocess.run(['sh','-c',code+'\n'+mock+'\nwired_prove_unplugged lan2'],env=e)
  assert result.returncode==expected
  calls=log.read_text().splitlines()
  if mode=='known' or not probe:assert not calls
  else:assert calls==['link set dev lan2 up','link set dev lan2 down']
 run('known',0)
 run('known',1,known='1')
 run('clear',0)
 run('clear',1,probe=False)
 run('linked',1)
 run('unknown',1)
 print('PASS explicit restore link proof: known state no mutation, detached port probe always returns down, rejects linked/unknown state')
