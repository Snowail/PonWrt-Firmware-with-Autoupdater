#!/usr/bin/env python3
"""Real target UCI on disposable files; physical port sysfs and runtime mocked."""
import argparse, pathlib, subprocess, tempfile, shlex, os
p=argparse.ArgumentParser()
p.add_argument('--rootfs',type=pathlib.Path,required=True)
p.add_argument('--qemu',default='/usr/bin/qemu-aarch64-static')
a=p.parse_args()
root=pathlib.Path(__file__).resolve().parents[1]
code=(root/'overlay/usr/libexec/rpcd/ponwrt.local').read_text().replace('. /usr/share/libubox/jshn.sh',':',1).split('case "$1:$2" in')[0]
net="""config device 'lan_bridge'
 option type 'bridge'
 option name 'br-lan'
 list ports 'lan1'
 list ports 'lan2'
 list ports 'lan3'
 list ports 'lan4'
config interface 'lan'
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
 code=code.replace('/etc/config/',str(cfg)+'/').replace('/etc/init.d/firewall',str(firewall)).replace('/tmp/ponwrt-mirror-state',str(d/'mirror-state-legacy')).replace('/tmp/ponwrt-mirror/state',str(d/'mirror-state'))
 code=code.replace('/etc/ponwrt-multiwan/offload-transaction.json',str(d/'journal')).replace('/tmp/ponwrt-multiwan-owned',str(d/'owner')).replace('/tmp/ponwrt-multiwan-ppe-owned',str(d/'ppe-owned')).replace('/tmp/ponwrt-multiwan-ppe-ethernet-route',str(d/'eth-owned'))
 uci=[a.qemu,'-L',str(a.rootfs),str(a.rootfs/'sbin/uci'),'-c',str(cfg),'-t',str(saved)]
 def get(key):
  x=subprocess.run(uci+['-q','get',key],capture_output=True,text=True);return x.stdout.strip() if x.returncode==0 else None
 def setconf(key,val):subprocess.run(uci+['set',key+'='+val],check=True);subprocess.run(uci+['commit',key.split('.')[0]],check=True)
 mock=r'''
uci(){ UCI_BIN -c CONFIG -t DELTA "$@"; }
json_get_var(){ case "$2" in action) eval "$1=\$ACTION";; port) eval "$1=\$PORT";; proto) eval "$1=\$PROTO";; username) eval "$1=\$USERNAME";; password) eval "$1=\$PASSWORD";; vlan) eval "$1=\$VLAN";; esac; }
reply(){ echo "$1:$2"; exit 0; }
wired_load_profile(){ :; }
wired_profile(){ case "$1" in management) echo lan1;; wan2) printf '%s\n' ${CANDIDATES:-lan2 lan3 lan4};; auxiliary) printf '%s\n' $AUX;; esac; }
wired_board_ports(){ printf '%s\n' $PORTS; }
wired_carrier(){ case " $LINKS " in *" $1 "*) echo 1;; *) echo 0;; esac; }
wired_runtime_vlan(){ echo "$BRVLAN"; }
jsonfilter(){ case "$*" in *source*) echo lan2;; *dest*) echo lan1;; *) return 1;; esac; }
wired_member(){ case " $(uci -q get network.lan_bridge.ports) " in *" $1 "*) return 0;; *) return 1;; esac; }
fw4(){ [ "$FAIL" != 1 ]; }
ubus(){ printf '%s\n' "$*" >> LOG; return 0; }
'''.replace('UCI_BIN',shlex.join(uci[:4])).replace('CONFIG',str(cfg)).replace('DELTA',str(saved)).replace('LOG',str(log))
 def apply(action,port,proto='',username='',password='',vlan='',ok=True,links='',ports='lan1 lan2 lan3 lan4',brvlan='0',fail=False,candidates='lan2 lan3 lan4',aux=''):
  env=dict(os.environ,ACTION=action,PORT=port,PROTO=proto,USERNAME=username,PASSWORD=password,VLAN=vlan,PORTS=ports,LINKS=links,BRVLAN=brvlan,FAIL=str(int(fail)),CANDIDATES=candidates,AUX=aux)
  r=subprocess.run(['sh','-c',code+'\n'+mock+'\nwired_apply'],env=env,capture_output=True,text=True)
  assert r.returncode==0 and r.stdout.startswith('1:' if ok else '0:'),(action,port,r.stdout,r.stderr)
  print(action,port,r.stdout.strip())
 def snapshot():return [(cfg/f).read_bytes() for f in ('network','firewall','ponwrt_multiwan')]
 def members():return get('network.lan_bridge.ports').split()
 def capacity(ports='lan1 lan2 lan3 lan4'):
  env=dict(os.environ,PORTS=ports,LINKS='',BRVLAN='0')
  r=subprocess.run(['sh','-c',code+'\n'+mock+'\nwired_capacity "$(wired_bridge)"'],env=env,capture_output=True,text=True)
  assert r.returncode==0
  return int(r.stdout.strip())
 assert capacity()==1
 original=snapshot()
 (d/'journal').write_text('pending');apply('add','lan2','dhcp',ok=False);(d/'journal').unlink();assert snapshot()==original
 apply('add','lan1','dhcp',ok=False)
 apply('add','lan2','dhcp',ok=False,links='lan2')
 apply('add','lan5','dhcp',ok=False)
 apply('add','lan2','dhcp',vlan='4095',ok=False)
 apply('add','lan2','pppoe',username='user',password='bad\npass',ok=False)
 apply('add','lan2','dhcp',ok=False,brvlan='1')
 assert snapshot()==original
 apply('add','lan2','dhcp',fail=True,ok=False)
 assert snapshot()==original
 apply('add','lan2','dhcp')
 assert members()==['lan1','lan3','lan4']
 assert get('network.wan_lan2.device')=='lan2'
 assert get('network.wan_lan2.metric')=='620'
 assert get('network.wan_lan2.ipv6')=='0'
 assert get('network.wan6.auto')=='1'
 assert get('network.wan.password')=='fixture-only'
 assert 'wan_lan2' in get('firewall.@zone[1].network').split()
 assert capacity()==0
 assert get('network.wan_lan2.auto')=='0' and get('network.wan_lan2.defaultroute')=='0'
 apply('add','lan3','dhcp',ok=False)
 apply('add','lan4','dhcp',ok=False)
 apply('remove','lan2')
 assert capacity()==1
 apply('add','lan3','pppoe',username='a b',password="x'$; &",vlan='81')
 assert get('network.wan_lan3.device')=='lan3.81'
 assert get('network.graphite_wan_lan3_vlan.type')=='8021q'
 assert get('network.graphite_wan_lan3_vlan.ifname')=='lan3'
 assert get('network.graphite_wan_lan3_vlan.vid')=='81'
 assert get('network.wan_lan3.password')=="x'$; &"
 assert capacity()==0 and set(members())=={'lan1','lan2','lan4'}
 apply('add','lan4','dhcp',ok=False)
 apply('add','lan1','dhcp',ok=False)
 apply('remove','lan3',ok=False,links='lan3')
 (cfg/'ponwrt_multiwan').write_text("config global main\n option enabled 1\nconfig link link1\n option interface wan_lan3\n")
 apply('remove','lan3',ok=False)
 (cfg/'ponwrt_multiwan').write_text("config global main\n option enabled 0\n option mode weighted\nconfig link link0\n option interface wan\n option weight 4\nconfig link link1\n option interface wan_lan3\n option weight 2\n")
 saved_policy=(cfg/'ponwrt_multiwan').read_bytes()
 apply('remove','lan3',fail=True,ok=False)
 assert (cfg/'ponwrt_multiwan').read_bytes()==saved_policy
 assert get('network.wan_lan3.device')=='lan3.81'
 apply('remove','lan3')
 assert get('ponwrt_multiwan.main.mode')=='weighted' and get('ponwrt_multiwan.link0.weight')=='4' and get('ponwrt_multiwan.link1') is None
 assert set(members())=={'lan1','lan2','lan3','lan4'}
 assert get('network.wan_lan3') is None and get('network.graphite_wan_lan3_vlan') is None
 assert capacity()==1
 # Synthesize a historical pre-release two-port conversion; both remain removable.
 (cfg/'network').write_text(net.replace(" list ports 'lan2'\n",'').replace(" list ports 'lan3'\n",'')+
  "config interface wan_lan2\n option proto dhcp\n option device lan2\n option graphite_port lan2\n option graphite_bridge lan_bridge\n option graphite_vlan ''\n option auto 0\n option defaultroute 0\n"+
  "config interface wan_lan3\n option proto dhcp\n option device lan3\n option graphite_port lan3\n option graphite_bridge lan_bridge\n option graphite_vlan ''\n option auto 0\n option defaultroute 0\n")
 (cfg/'firewall').write_text(fire.replace(" list network 'wan6'"," list network 'wan6'\n list network 'wan_lan2'\n list network 'wan_lan3'"))
 assert capacity()==0
 apply('add','lan4','dhcp',ok=False)
 apply('remove','lan3')
 assert capacity()==0
 apply('remove','lan2')
 assert set(members())=={'lan1','lan2','lan3','lan4'} and capacity()==1
 assert get('network.wan.password')=='fixture-only' and get('network.wan6.auto')=='1'
 assert 'network.interface.wan ' not in log.read_text() and 'network.interface.wan6 ' not in log.read_text()
 # Independent two-port board, dynamic physical limit.
 (cfg/'network').write_text(net.replace(" list ports 'lan3'\n",'').replace(" list ports 'lan4'\n",''))
 (cfg/'firewall').write_text(fire)
 assert capacity('lan1 lan2')==1
 apply('add','lan2','dhcp',ports='lan1 lan2')
 assert capacity('lan1 lan2')==0
 apply('add','lan1','dhcp',ok=False,ports='lan1 lan2')
 apply('remove','lan2',ports='lan1 lan2')
 assert set(members())=={'lan1','lan2'}
 (d/'mirror-state').write_text('fixture')
 apply('add','lan2','dhcp',ok=False,ports='lan1 lan2')
 (d/'mirror-state').unlink()
 # Custom native device referencing physical LAN port is a conflict.
 with (cfg/'network').open('a') as f:f.write("config interface custom\n option device lan2.99\n option proto static\n")
 apply('add','lan2','dhcp',ok=False,ports='lan1 lan2')
 print('PASS native UCI: board capacity, last wired LAN protection, no linked-port conversion, DHCP/VLAN PPPoE, rollback, policy reference, exact original membership, no PON mutation')

 # AN4475 fifth copper LAN is eligible; a CT USB-backed alias is not.
 (cfg/'network').write_text(net.replace(" list ports 'lan4'"," list ports 'lan4'\n list ports 'lan5'"));(cfg/'firewall').write_text(fire);(cfg/'ponwrt_multiwan').write_text("config global main\n option enabled 0\n")
 apply('add','lan5','dhcp',ports='lan1 lan2 lan3 lan4 lan5',candidates='lan2 lan3 lan4 lan5')
 assert 'lan1' in members() and get('network.wan_lan5.device')=='lan5'
 apply('remove','lan5',ports='lan1 lan2 lan3 lan4 lan5',candidates='lan2 lan3 lan4 lan5')
 apply('add','lan5','dhcp',ports='lan1 lan2 lan3 lan4',candidates='lan2 lan3 lan4',aux='lan5',ok=False)
 apply('add','lan2','dhcp',ports='lan1 lan2 lan3 lan4',candidates='lan2 lan3 lan4',aux='lan5')
 assert 'lan1' in members() and 'lan5' in members()
