#!/usr/bin/env python3
"""Real target UCI against disposable files; network and firewall calls mocked."""
import argparse, pathlib, subprocess, tempfile, shlex, os
p=argparse.ArgumentParser()
p.add_argument('--rootfs',type=pathlib.Path,required=True)
p.add_argument('--qemu',default='/usr/bin/qemu-aarch64-static')
a=p.parse_args()
root=pathlib.Path(__file__).resolve().parents[1]
code=(root/'overlay/usr/libexec/rpcd/ponwrt.local').read_text().replace('. /usr/share/libubox/jshn.sh',':',1).split('case "$1:$2" in')[0]
net="""config interface 'lan'
 option device 'br-lan'
 option proto 'static'
config interface 'wan'
 option proto 'pppoe'
 option device 'pon0.81'
 option username 'fixture'
 option password 'fixture-only'
 option ipv6 'auto'
config interface 'wan6'
 option proto 'dhcpv6'
 option device '@wan'
 option auto '1'
config interface 'ponwrt_cellular'
 option proto 'dhcp'
 option device 'eth9'
 option auto '0'
 option defaultroute '0'
 option peerdns '0'
 option metric '500'
"""
fire="""config zone
 option name 'lan'
 option input 'ACCEPT'
 list network 'lan'
config zone
 option name 'wan'
 option input 'REJECT'
 option output 'ACCEPT'
 option forward 'REJECT'
 option masq '1'
 list network 'wan'
 list network 'wan6'
config forwarding
 option src 'lan'
 option dest 'wan'
"""
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d); cfg=d/'config';cfg.mkdir();saved=d/'delta';saved.mkdir(); (d/'init').mkdir()
 log=d/'calls';log.write_text('')
 firewall=d/'init/firewall';firewall.write_text('#!/bin/sh\nexit 0\n');firewall.chmod(0o755)
 (cfg/'network').write_text(net);(cfg/'firewall').write_text(fire);(cfg/'ponwrt_multiwan').write_text('config global main\n option enabled 0\n')
 # Explicitly replace ALL paths that write to configs or invoke network service.
 code=code.replace('/etc/config/',str(cfg)+'/').replace('/etc/init.d/firewall',str(firewall))
 code=code.replace('/etc/ponwrt-multiwan/offload-transaction.json',str(d/'journal')).replace('/tmp/ponwrt-multiwan-owned',str(d/'owner')).replace('/tmp/ponwrt-multiwan-ppe-owned',str(d/'ppe-owned')).replace('/tmp/ponwrt-multiwan-ppe-ethernet-route',str(d/'eth-owned'))
 uci=[a.qemu,'-L',str(a.rootfs),str(a.rootfs/'sbin/uci'),'-c',str(cfg),'-t',str(saved)]
 def get(key):
  x=subprocess.run(uci+['-q','get',key],capture_output=True,text=True);return x.stdout.strip() if x.returncode==0 else None
 def setconf(key,val):subprocess.run(uci+['set',key+'='+val],check=True);subprocess.run(uci+['commit',key.split('.')[0]],check=True)
 mock=r'''
uci(){ UCI_BIN -c CONFIG -t DELTA "$@"; }
json_get_var(){ eval "$1=\$MODE"; }
reply(){ echo "$1:$2"; exit 0; }
modem_type(){ [ "$PLUG" = 1 ] && [ "$1" = eth9 ] && echo dhcp; }
mode_available(){ return 0; }
net_status(){ [ "$READY" = 1 ] && echo status; }
jsonfilter(){ cat >/dev/null; case "$*" in *up*) echo true;; *) echo 172.20.10.5;; esac; }
fw4(){ [ "$FAIL" != 1 ]; }
ubus(){ printf '%s\n' "$*" >> LOG; return 0; }
'''.replace('UCI_BIN',shlex.join(uci[:4])).replace('CONFIG',str(cfg)).replace('DELTA',str(saved)).replace('LOG',str(log))
 def apply(mode,ok=True,plug=True,ready=True,fail=False):
  env=dict(os.environ,MODE=mode,PLUG=str(int(plug)),READY=str(int(ready)),FAIL=str(int(fail)))
  r=subprocess.run(['sh','-c',code+'\n'+mock+'\nusb_apply'],env=env,capture_output=True,text=True)
  assert r.returncode==0 and r.stdout.startswith('1:' if ok else '0:'),(mode,r.stdout,r.stderr)
  print(mode,r.stdout.strip())
 apply('usb',False)
 apply('standby',False,plug=False)
 before=[(cfg/f).read_bytes() for f in ('network','firewall')]
 apply('standby',False,fail=True)
 assert before==[(cfg/f).read_bytes() for f in ('network','firewall')]
 apply('standby')
 assert get('network.ponwrt_cellular.auto')=='0' and get('network.wan.auto') is None
 assert get('network.ponwrt_cellular.defaultroute')=='0'
 assert get('network.ponwrt_cellular.peerdns')=='0'
 assert get('network.ponwrt_cellular.metric')=='600'
 assert get('network.wan6.auto')=='1'
 assert get('network.ponwrt_cellular.ipv6')=='0' and get('network.ponwrt_cellular.delegate')=='0'
 assert get('firewall.@zone[1].network')=='wan wan6 ponwrt_cellular'
 apply('usb',False,ready=True)
 apply('off',False)
 assert get('network.wan.password')=='fixture-only' and get('network.wan.username')=='fixture'
 assert get('network.wan.ipv6')=='auto'
 assert get('network.wan.auto') is None and get('network.wan6.auto')=='1'
 assert 'network.interface.wan ' not in log.read_text()
 assert 'network.interface.wan6 ' not in log.read_text()
 assert 'network.interface.ponwrt_cellular up' not in log.read_text()
 setconf('network.wan.metric','700')
 apply('standby',False)
 setconf('network.wan.metric','0')
 setconf('firewall.@zone[1].masq','0')
 apply('standby',False)
 setconf('firewall.@zone[1].masq','1')
 setconf('network.lan.device','eth9')
 apply('standby',False)
 assert get('network.ponwrt_cellular.auto')=='0'
 setconf('network.lan.device','br-lan')
 # Old pre-release manually switched USB primary can restore PON exactly.
 setconf('network.ponwrt_cellular.metric','500')
 for key,value in [('network.ponwrt_cellular.auto','1'),('network.ponwrt_cellular.defaultroute','1'),('network.ponwrt_cellular.peerdns','1'),
   ('network.ponwrt_cellular.graphite_primary','1'),('network.ponwrt_cellular.graphite_wan_auto','absent'),
   ('network.ponwrt_cellular.graphite_wan6_auto','1'),('network.wan.auto','0'),('network.wan6.auto','0')]:
  setconf(key,value)
 apply('standby',False)
 apply('off',plug=False)
 assert get('network.wan.auto') is None and get('network.wan6.auto')=='1'
 assert get('network.ponwrt_cellular.graphite_primary') is None
 assert get('network.ponwrt_cellular.auto')=='0' and get('network.ponwrt_cellular.defaultroute')=='0'
 assert get('firewall.@zone[1].network')=='wan wan6 ponwrt_cellular'
 assert 'network.interface.wan up' in log.read_text()
 assert 'network.interface.wan6 up' in log.read_text()
 # Deliberately prepared interface may be removed offline only when policy
 # stopped; preserve PON settings, other links, and rollback all three files.
 (cfg/'ponwrt_multiwan').write_text("config global main\n option enabled 1\n option mode weighted\nconfig link link0\n option interface wan\n option weight 4\nconfig link link1\n option interface ponwrt_cellular\n option weight 2\n")
 apply('remove',False,plug=False,ready=False)
 setconf('ponwrt_multiwan.main.enabled','0')
 (d/'journal').write_text('pending');apply('remove',False,plug=False,ready=False);(d/'journal').unlink()
 apply('remove',False,plug=False,ready=True)
 setconf('network.ponwrt_cellular.graphite_managed','0')
 apply('remove',False,plug=False,ready=False)
 setconf('network.ponwrt_cellular.graphite_managed','1')
 setconf('network.ponwrt_cellular.custom','preserve')
 apply('remove',False,plug=False,ready=False)
 subprocess.run(uci+['delete','network.ponwrt_cellular.custom'],check=True);subprocess.run(uci+['commit','network'],check=True)
 before=[(cfg/f).read_bytes() for f in ('network','firewall','ponwrt_multiwan')]
 apply('remove',False,plug=False,ready=False,fail=True)
 assert before==[(cfg/f).read_bytes() for f in ('network','firewall','ponwrt_multiwan')]
 apply('remove',plug=False,ready=False)
 assert get('network.ponwrt_cellular') is None and get('ponwrt_multiwan.link1') is None
 assert get('ponwrt_multiwan.link0.weight')=='4' and get('ponwrt_multiwan.main.mode')=='weighted'
 assert get('firewall.@zone[1].network')=='wan wan6'
 assert get('network.wan.password')=='fixture-only' and get('network.wan6.auto')=='1'
 print('PASS native UCI: USB candidate remains disabled, legacy primary restoration, no competing route owner')
