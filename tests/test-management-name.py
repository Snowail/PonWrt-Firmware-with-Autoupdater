#!/usr/bin/env python3
"""Actual target UCI migration and native dnsmasq host-generation fixture."""
import argparse,os,pathlib,shutil,subprocess,tempfile,socket,struct,time,shlex
P=pathlib.Path
p=argparse.ArgumentParser();p.add_argument('rootfs',type=P);p.add_argument('qemu',type=P);p.add_argument('--require-query',action='store_true');a=p.parse_args();root=a.rootfs.resolve();q=a.qemu.resolve()
repo=P(__file__).resolve().parents[1]
source=(repo/'tools/uci-defaults/91-ponwrt-router-name').read_text();dhcp=(root/'etc/config/dhcp').read_text()
assert "hostname='ponwrt'" in (root/'bin/config_generate').read_text()
assert all(x in dhcp for x in ("'/lan/'","'lan'","'/tmp/resolv.conf.d/resolv.conf.auto'","expandhosts"))
with tempfile.TemporaryDirectory(prefix='ponwrt-management-name-') as td:
 t=P(td);cfg=t/'config';cfg.mkdir();delta=t/'delta';delta.mkdir();override=t/'override';override.mkdir();bin=t/'bin';bin.mkdir()
 u=bin/'uci';args=[str(q),'-L',str(root),str(root/'sbin/uci'),'-c',str(cfg),'-C',str(override),'-t',str(delta)]
 u.write_text('#!/bin/sh\nexec '+ ' '.join(map(shlex.quote,args))+' "$@"\n');u.chmod(0o755)
 env={**os.environ,'PATH':str(bin)+':'+os.environ['PATH']}
 hosts=t/'hosts';conf=t/'dnsmasq.conf';script=t/'migration.sh'
 script.write_text(source.replace('/etc/hosts',str(hosts)).replace('/etc/dnsmasq.conf',str(conf)))
 def call(*args):return subprocess.check_output([u,'-q',*args],text=True,env=env).strip()
 def setup(host='ponwrt',opts=(),extra='',hostfile='',conftext=''):
  for d in (cfg,delta):
   for f in d.iterdir():f.unlink()
  (cfg/'system').write_text("config system\n option hostname '"+host+"'\n option timezone 'GMT0'\nconfig timeserver 'ntp'\n option enabled '1'\n")
  (cfg/'network').write_text("config interface 'lan'\n option proto 'static'\n option device 'br-lan'\n option ipaddr '10.0.0.1'\n option netmask '255.255.255.0'\nconfig interface 'wan'\n option proto 'pppoe'\n option device 'pon0.81'\n")
  (cfg/'dhcp').write_text(dhcp+extra);hosts.write_text('127.0.0.1 localhost\n'+hostfile);conf.write_text('# native default\n'+conftext)
  for x in opts:call('set',x)
  for n in ('system','network','dhcp'):call('commit',n)
 def check(expected,changed=False):
  before={f.name:f.read_bytes() for f in cfg.iterdir()}
  subprocess.run(['sh',str(script)],env=env,check=True)
  assert call('get','system.@system[0].hostname')==expected
  after={f.name:f.read_bytes() for f in cfg.iterdir()}
  assert before['dhcp']==after['dhcp'] and before['network']==after['network']
  assert (before['system']!=after['system'])==changed
  assert call('get','system.ntp.enabled')=='1'
  subprocess.run(['sh',str(script)],env=env,check=True)
  assert {f.name:f.read_bytes() for f in cfg.iterdir()}==after
 for old in ('ponwrt','PonWrt','ImmortalWrt','immortalwrt'):
  setup(old);check('router',True)
 setup('mygateway');check('mygateway')
 for change in ('network.lan.ipaddr=192.0.2.1','network.lan.netmask=255.255.0.0','network.lan.device=br-custom',
   'dhcp.@dnsmasq[0].domain=home','dhcp.@dnsmasq[0].local=/other/','dhcp.@dnsmasq[0].expandhosts=0',
   'dhcp.@dnsmasq[0].add_local_hostname=0','dhcp.@dnsmasq[0].port=6053','dhcp.@dnsmasq[0].server=192.0.2.2',
   'dhcp.@dnsmasq[0].address=/router.lan/192.0.2.3','dhcp.lan.dns=2001:db8::1','dhcp.lan.dhcp_option=6,192.0.2.4'):
  setup(opts=[change]);check('ponwrt')
 for extra in ("\nconfig dnsmasq\n option domain 'lan'\n","\nconfig host\n option name 'Router'\n option ip '10.0.0.2'\n",
               "\nconfig domain\n option name 'router.lan'\n option ip '10.0.0.2'\n"):
  setup(extra=extra);check('ponwrt')
 setup(hostfile='192.0.2.42 Router.Lan\n');check('ponwrt')
 setup(conftext='address=/router.lan/192.0.2.42\n');check('ponwrt')
 setup(extra="\nconfig host\n option name 'unrelated-fixture'\n option ip '10.0.0.2'\n");check('router',True)
 print('PASS native ARM64 UCI: recognized four old labels/fresh, custom hostname/IP/netmask/device/DNS/reservation/hosts and duplicate dnsmasq preserved; only system.hostname changed; idempotent',flush=True)
 # Exact extracted target dnsmasq functions build the router host file from
 # actual UCI. Only network runtime observation is substituted by fixture.
 d=(root/'etc/init.d/dnsmasq').read_text()
 def fn(name):
  start=d.index(name+'() {');end=d.index('\n}',start)+2;return d[start:end]
 hostgen=fn('dhcp_this_host_add').replace('/etc/os-release',str(root/'etc/os-release'))
 domainfn=fn('dhcp_domain_add')
 outfile=t/'router-hosts';outfile.touch()
 program=f'''
uci_get() {{ uci -q get "$1.$2.$3" || printf '%s\\n' "$4"; }}
config_get() {{ printf -v "$1" '%s' "$4"; }}
network_get_ipaddr() {{ printf -v "$1" '%s' "$(uci -q get network.lan.ipaddr)"; }}
network_get_ipaddrs6() {{ printf -v "$1" '%s' ''; }}
HOSTFILE_TMP="{outfile}"
{hostgen}
{domainfn}
dhcp_this_host_add lan br-lan 1
'''
 subprocess.run(['bash','-c',program],env=env,check=True)
 assert outfile.read_text().strip()=='10.0.0.1 router'
 dns=[str(q),'-L',str(root),str(root/'usr/sbin/dnsmasq'),'--conf-file=/dev/null','--no-resolv','--no-hosts','--domain=lan','--expand-hosts','--local=/lan/',f'--addn-hosts={outfile}']
 subprocess.run(dns+['--test'],check=True)
 print('PASS actual native dnsmasq host generator reads router hostname and real fixture address; DNS config syntax',flush=True)
 try:
  with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 except PermissionError:
  if a.require_query:raise
  print('SKIP loopback DNS packet test: sandbox denies UDP socket; source function & native config syntax passed')
 else:
  import pwd,grp
  proc=subprocess.Popen(dns+[f'--port={port}','--no-daemon','--listen-address=127.0.0.1','--bind-interfaces','--no-poll','--user='+pwd.getpwuid(os.getuid()).pw_name,'--group='+grp.getgrgid(os.getgid()).gr_name],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  try:
   query=struct.pack('!HHHHHH',1234,0x100,1,0,0,0)+b'\x06router\x03lan\x00\x00\x01\x00\x01'
   with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
    s.settimeout(.3);reply=None
    for _ in range(30):
     if proc.poll() is not None:break
     s.sendto(query,('127.0.0.1',port))
     try:reply=s.recv(4096);break
     except TimeoutError:pass
   if reply is None:
    if proc.poll() is not None:
     error=proc.stderr.read().decode();assert not a.require_query and ('Operation not permitted' in error or 'Permission denied' in error),error
     print('SKIP loopback DNS packet test: actual sandbox denied dnsmasq network access; parsed native host evidence retained')
    else:raise AssertionError('dnsmasq loopback query timed out')
   else:
    assert struct.unpack('!6H',reply[:12])[0]==1234 and struct.unpack('!6H',reply[:12])[3]>=1 and socket.inet_aton('10.0.0.1') in reply
    print('PASS actual ARM64 dnsmasq responds router.lan A 10.0.0.1 on isolated loopback fixture')
  finally:
   if proc.poll() is None:proc.terminate()
   try:proc.communicate(timeout=5)
   except subprocess.TimeoutExpired:proc.kill();proc.communicate(timeout=5)
