#!/usr/bin/env python3
"""Real isolated network fixture. Run on CI privileged runner:
sudo unshare --net python3 tests/test-smartdns-managed-network.py ROOTFS QEMU
No public network route is installed. Requires iproute2 plus exact ARM64 tools.
"""
from pathlib import Path
import sys,subprocess,os,socket,struct,threading,tempfile,time,signal
root=Path(sys.argv[1]).resolve();q=Path(sys.argv[2]).resolve();repo=Path(__file__).resolve().parents[1]
if [x['ifname'] for x in __import__('json').loads(subprocess.check_output(['ip','-json','link','show'],text=True))]!=['lo']:
 raise SystemExit('refusing fixture without isolated loopback-only network namespace')
def run(*cmd):return subprocess.run(list(map(str,cmd)),check=True,capture_output=True,text=True)
run('ip','link','set','lo','up')
for address in ('192.0.2.53/32','192.0.2.54/32','192.0.2.55/32','119.29.29.29/32','114.114.114.114/32','223.5.5.5/32'):run('ip','address','add',address,'dev','lo')
run('ip','-6','address','add','2001:db8::53/128','dev','lo','nodad')
arm=lambda exe,*args:[str(q),'-L',str(root),str(root/exe),*map(str,args)]
env={**os.environ,'LUA_PATH':f'{root}/usr/lib/lua/?.lua;{repo}/overlay/usr/lib/lua/?.lua;;','LUA_CPATH':f'{root}/usr/lib/lua/?.so;;'}
seen=[];socks=[];stop=threading.Event()
def fixture(bind,port,answer):
 fam=socket.AF_INET6 if ':' in bind else socket.AF_INET;s=socket.socket(fam,socket.SOCK_DGRAM);s.bind((bind,port));s.settimeout(.2);socks.append(s)
 def loop():
  while not stop.is_set():
   try:data,src=s.recvfrom(4096)
   except (TimeoutError,OSError):continue
   pos=12;name=[]
   while pos<len(data) and data[pos]:
    n=data[pos];pos+=1;name.append(data[pos:pos+n].decode());pos+=n
   pos+=1
   if len(data)<pos+4:continue
   typ,cls=struct.unpack('!HH',data[pos:pos+4]);domain='.'.join(name);seen.append((bind,port,domain,typ))
   # Benchmark addresses are synthetic response data only (never bound or
   # connected to). dnsmasq 2.93 rightly rejects TEST-NET and 2001:db8 as
   # rebind answers; retain a real private-address rejection below.
   a4='192.168.1.55' if domain=='private.answer' else answer
   val=socket.inet_pton(socket.AF_INET6 if typ==28 else socket.AF_INET,a4 if typ==1 else '2001:2::42') if typ in (1,28) else b''
   rr=(b'\xc0\x0c'+struct.pack('!HHIH',typ,1,30,len(val))+val) if val else b''
   msg=data[:2]+struct.pack('!HHHHH',0x8180,1,int(bool(rr)),0,0)+data[12:pos+4]+rr
   s.sendto(msg,src)
 threading.Thread(target=loop,daemon=True).start()
fixture('192.0.2.53',53,'198.18.0.10');fixture('192.0.2.54',5353,'198.18.0.88');fixture('192.0.2.55',53,'198.18.0.20');fixture('2001:db8::53',53,'198.18.0.10');fixture('119.29.29.29',53,'198.18.0.10');fixture('114.114.114.114',53,'198.18.0.10');fixture('223.5.5.5',53,'198.18.0.99');fixture('127.0.0.1',1,'198.18.0.66')
def dig(domain,expected,typ='A'):
 out=run(*arm('usr/bin/dig','@127.0.0.1','-p','53',domain,typ,'+short','+time=3','+tries=1')).stdout.strip()
 assert expected in out.splitlines(),(domain,typ,out,seen)
with tempfile.TemporaryDirectory() as td:
 t=Path(td);lua=t/'gen.lua'
 lua.write_text("""
local m,ip=require('luci.ponwrt_dns'),require('luci.ip')
local dns=arg[1]=='new' and {'192.0.2.55'} or {'192.0.2.53','192.0.2.53','127.0.0.1','192.0.2.1'}
local dump={interface={{interface='wan',up=arg[1]~='down',l3_device='pppoe-wan',route={{target='0.0.0.0',nexthop='192.0.2.1'}},['dns-server']=dns},
  {interface='wan_6',up=arg[1]~='new' and arg[1]~='down',dynamic=true,l3_device='pppoe-wan',['dns-server']={'2001:db8::53'}}}}
local rows={
 {['.type']='ponwrt-rule',kind='forward',domain='forward.example',target='192.0.2.54#5353',enabled='1'},
 {['.type']='ponwrt-rule',kind='forward',domain='disabled.example',target='192.0.2.54#5353',enabled='0'}}
if arg[1]~='new' and arg[1]~='down' then
 table.insert(rows,{['.type']='ponwrt-upstream',ip='119.29.29.29',proto='udp',port='53'})
 table.insert(rows,{['.type']='ponwrt-upstream',ip='114.114.114.114',proto='udp',port='53'})
 table.insert(rows,{['.type']='ponwrt-rule',kind='forward',domain='taobao.com',target='223.5.5.5',enabled=arg[1]=='disabled' and '0' or '1'})
end
local conf=m.build({},rows,dump,ip,{'127.0.0.1'})
io.write(conf)
""")
 conf=t/'smartdns.conf';empty=t/'empty.resolv';empty.write_text('# no system resolvers\n')
 processes=[]
 def start(version):
  generated=subprocess.check_output(arm('usr/bin/lua5.1',lua,version),env=env,text=True)
  conf.write_text('bind 127.0.0.1:6053\nbind-tcp 127.0.0.1:6053\ncache-size 0\nspeed-check-mode none\ndualstack-ip-selection no\nlog-level info\nlog-file '+str(t/'smartdns.log')+ '\nresolv-file '+str(empty)+'\nconf-file '+str(repo/'overlay/etc/ponwrt-smartdns-failclosed.conf')+'\n'+generated)
  debug=open(t/'smartdns-output.log','a')
  p=subprocess.Popen(arm('usr/sbin/smartdns','-x','-f','-p','-','-c',conf),stdout=debug,stderr=subprocess.STDOUT);processes.append(p)
  time.sleep(.8);assert p.poll() is None,(t/'smartdns-output.log').read_text()
  return p
 def close(p):
  p.terminate()
  try:p.wait(4)
  except subprocess.TimeoutExpired:p.kill();p.wait()
 try:
  sd=start('old');dnslog=open(t/'dnsmasq.log','w')
  dns=subprocess.Popen(arm('usr/sbin/dnsmasq','--no-daemon','--conf-file=/dev/null','--port=53','--listen-address=127.0.0.1','--bind-interfaces','--no-resolv','--server=127.0.0.1#6053','--server=/local.example/','--stop-dns-rebind','--address=/local.example/192.168.1.42','--address=/local6.example/2001:db8::42','--no-hosts','--cache-size=0','--user=root','--group=root','--pid-file='+str(t/'dnsmasq.pid'),'--log-queries'),stdout=dnslog,stderr=subprocess.STDOUT);processes.append(dns)
  time.sleep(.8);assert dns.poll() is None,(t/'dnsmasq.log').read_text()
  dig('fresh.example','198.18.0.10');dig('ipv6.example','2001:2::42','AAAA')
  for domain in ('taobao.com','www.taobao.com','mobile.shop.taobao.com'):dig(domain,'198.18.0.99');assert any(x[2]==domain and x[0]=='223.5.5.5' for x in seen) and not any(x[2]==domain and x[0]!='223.5.5.5' for x in seen),seen
  for domain in ('nottaobao.com','taobao.example'):dig(domain,'198.18.0.10');assert not any(x[2]==domain and x[0]=='223.5.5.5' for x in seen),seen
  assert not any(x[2] in ('fresh.example','ipv6.example') and x[0]=='223.5.5.5' for x in seen),seen
  dig('forward.example','198.18.0.88');dig('disabled.example','198.18.0.10')
  dig('local.example','192.168.1.42');dig('local6.example','2001:db8::42','AAAA')
  # Existing dnsmasq address+local-only pair: other RR types MUST NOT leak.
  for typ in ('AAAA','TXT'):
   out=run(*arm('usr/bin/dig','@127.0.0.1','-p','53','local.example',typ,'+short','+time=3','+tries=1')).stdout.strip()
   assert not out,(typ,out,seen)

  # Prove the private A arrives through SmartDNS itself, then dnsmasq's real
  # rebind guard strips it. Neither fake answer is ever used as a route.
  through=run(*arm('usr/bin/dig','@127.0.0.1','-p','6053','private.answer','A','+short','+time=3','+tries=1')).stdout.strip()
  assert through=='192.168.1.55',(through,seen)
  before=sum(x[2]=='private.answer' for x in seen)
  blocked=run(*arm('usr/bin/dig','@127.0.0.1','-p','53','private.answer','A','+short','+time=3','+tries=1')).stdout.strip()
  assert not blocked and sum(x[2]=='private.answer' for x in seen)>before,(blocked,seen)
  assert 'possible DNS-rebind attack detected: private.answer' in (t/'dnsmasq.log').read_text(),'native dnsmasq did not report rejecting the private upstream A'
  assert any(x[2]=='forward.example' and x[0]=='192.0.2.54' for x in seen) and not any(x[2]=='forward.example' and x[0]!='192.0.2.54' for x in seen),seen
  assert any(x[2]=='disabled.example' and x[0]!='192.0.2.54' for x in seen) and not any(x[2]=='disabled.example' and x[0]=='192.0.2.54' for x in seen),seen
  assert not any(x[2] in ('local.example','local6.example') for x in seen),seen
  close(sd);sd=start('disabled');dig('disabled.taobao.com','198.18.0.10');assert not any(x[2]=='disabled.taobao.com' and x[0]=='223.5.5.5' for x in seen),seen
  close(sd);sd=start('down')
  for typ in ('A','AAAA','TXT','MX','HTTPS'):
   out=run(*arm('usr/bin/dig','@127.0.0.1','-p','53','failclosed.example',typ,'+time=3','+tries=1','+noall','+comments')).stdout
   assert 'status: SERVFAIL' in out,(typ,out,seen)
  assert not any(x[2]=='failclosed.example' or x[0]=='127.0.0.1' and x[1]==1 for x in seen),seen
  close(sd);sd=start('new');dig('updated.example','198.18.0.20');assert not any(x[2]=='updated.example' and x[0]!='192.0.2.55' for x in seen),seen
  print('PASS native ARM64 SmartDNS and dnsmasq real isolated fresh IPv4/IPv6 queries, exact dedicated forwarding + negative disabled/local leakage, private upstream rebind rejection, learned WAN replacement',flush=True)
 finally:
  for p in processes:
   if p.poll() is None:close(p)
  stop.set()
  for s in socks:s.close()
