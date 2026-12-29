#!/usr/bin/env python3
"""Test actual derived init/config and LuCI source without a router or network."""
import argparse,json,os,subprocess,tempfile,sys,shutil,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/light-services'))
import harden
p=argparse.ArgumentParser();p.add_argument('original',type=Path);p.add_argument('--qemu');p.add_argument('--rootfs');a=p.parse_args()
with tempfile.TemporaryDirectory() as td:
    t=Path(td);d=t/'patch';harden.make(a.original,d);L=harden.LOCK
    for rel,h in L['hardened_payload_sha256'].items():assert hashlib.sha256((d/rel).read_bytes()).hexdigest()==h
    ddns=(d/'etc/config/ddns').read_text();nat=(d/'etc/config/natmap').read_text();xf=(d/'etc/config/xfrpc').read_text()
    assert 'config service' not in ddns and 'stun_server' not in nat and "enable '0'" in nat
    assert "enabled '0'" in xf and 'server_addr' not in xf and 'config tcp' not in xf
    acl=json.loads((d/'usr/share/rpcd/acl.d/luci-app-ddns.json').read_text())['luci-app-ddns']
    assert not any('exec' in v for v in acl['read']['file'].values())
    assert set(acl['write']['file'])=={'/usr/bin/ddns service update','/usr/bin/ddns service install *','/etc/init.d/ddns restart *','/etc/init.d/ddns stop *'}
    # Test actual patched xfrpc init. Mocks only UCI/procd/paths; actual ARM
    # parser validation is optional and no real daemon is launched.
    script=(d/'etc/init.d/xfrpc').read_text().replace('/var/etc/',str(t)+'/').replace('mkdir -p /var/etc','mkdir -p '+str(t))
    mock=r'''
config_load(){ :; }
config_get(){
  case "$1" in
    common_host) v="${HOST:-127.0.0.1}"; [ "${MISSING_HOST:-0}" = 1 ] && v="";;
    common_port) v=7000;;
    type) v="${TYPE:-tcp}";;
  esac
  eval "$1=\$v"
}
uci_validate_section(){
  enabled="${ENABLED:-0}"; loglevel=5
  case "$3" in
    common) server_addr=127.0.0.1;server_port=7000;token=fixture-token;;
    proxy) enabled=1;service_type=;local_ip=127.0.0.1;local_port=9900;remote_port=9901;start_time=;end_time=;;
    disabled) enabled=0;;
  esac
  return 0
}
config_foreach(){
  f="$1"; ty="$2"; shift 2
  if [ "$ty" = xfrpc ]; then "$f" common "$@"; "$f" proxy "$@"; "$f" disabled "$@"; fi
}
procd_open_instance(){ :; }
procd_set_param(){ :; }
procd_close_instance(){ echo started; }
'''
    # Use target binary's real config verify if specified, else a pure
    # fixture (never run actual daemon commands).
    verifier=t/'verify'
    if a.qemu and a.rootfs:
        verifier.write_text('#!/bin/sh\nexec '+a.qemu+' -L '+a.rootfs+' '+a.rootfs+'/usr/bin/xfrpc "$@"\n')
    else:verifier.write_text('#!/bin/sh\n[ "$1" = verify ] && [ -s "$3" ]\n')
    verifier.chmod(0o755)
    init=t/'init'
    init.write_text(script+'\n'+mock+'\nPROG='+str(verifier)+'\nstart_service\n')
    def run(env):
        return subprocess.run(['sh',str(init)],env=os.environ|env,text=True,capture_output=True)
    assert run({}).returncode==0 and not (t/'xfrpc.ini').exists()
    res=run({'ENABLED':'1'});assert res.returncode==0 and 'started' in res.stdout,(res.stdout,res.stderr)
    conf=(t/'xfrpc.ini');s=conf.read_text()
    assert '[proxy]' in s and 'type = tcp' in s and '[disabled]' not in s
    assert conf.stat().st_mode&0o777==0o600
    orig=conf.read_bytes()
    for env in ({'ENABLED':'1','MISSING_HOST':'1'},{'ENABLED':'1','TYPE':'bad'}):
        res=run(env);assert res.returncode!=0 and conf.read_bytes()==orig and 'started' not in res.stdout,(res,env)
    # Actual patched DDNS helper functions, no real download.
    ds=(d/'usr/bin/ddns').read_text();assert '--no-check-certificate' not in ds
    ds=ds.replace('. /lib/functions.sh',':',1).replace('DDNS_PACKAGE_DIR="/usr/share/ddns"','DDNS_PACKAGE_DIR='+str(t/'ddns'))
    ds=ds.split('sub_service() {',1)[0]
    dst=t/'ddns/custom';dst.mkdir(parents=True)
    (dst/'provider.json').write_text('prior')
    dd=t/'run-ddns'
    dd.write_text(ds+r'''
config_load(){ :; }
config_get(){ case "$1" in url) url="${URL_FIX:-https://127.0.0.1/fixture}";; cacert) cacert=/etc/ssl/certs/ca-certificates.crt;; esac; }
action_install "${SERVICE:-provider}"
''')
    fake=t/'uclient-fetch'
    fake.write_text("""#!/bin/sh
[ "$1" = '--ca-certificate=/etc/ssl/certs/ca-certificates.crt' ] || exit 1
[ "$3" = -O ] || exit 1
printf verified > "$4"
[ "${FAIL_FETCH:-0}" = 0 ]
""")
    fake.chmod(0o755)
    localenv=os.environ|{'PATH':str(t)+':'+os.environ['PATH']}
    for env in ({'SERVICE':'../escape'},{'URL_FIX':'http://127.0.0.1/x'},{'FAIL_FETCH':'1'}):
        out=subprocess.run(['sh',str(dd)],env=localenv|env,capture_output=True)
        assert out.returncode!=0 and (dst/'provider.json').read_text()=='prior',out
    out=subprocess.run(['sh',str(dd)],env=localenv,capture_output=True);assert out.returncode==0 and (dst/'provider.json').read_text()=='verified',out
    subprocess.run(['sh','-n',str(d/'etc/init.d/xfrpc')],check=True)
    subprocess.run(['node','--check',str(d/'www/luci-static/resources/view/xfrpc.js')],check=True)
    print('PASS locked payload, disabled defaults, narrow ACL, actual xfrpc init private config/generic enable/invalid type guards, DDNS HTTPS/traversal/atomic failure tests')
