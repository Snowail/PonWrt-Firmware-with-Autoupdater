#!/usr/bin/env python3
"""Native SmartDNS 48.5 loopback-only no-upstream regression (no netns required).
Special local sentinel is substituted with a monitored ephemeral port solely in
this fixture. Native full-chain CI binds the actual sentinel port separately.
"""
from pathlib import Path
import subprocess,socket,struct,threading,time,tempfile,sys
root=Path(sys.argv[1]).resolve();q=Path(sys.argv[2]).resolve();repo=Path(__file__).resolve().parents[1]
seen=[];stop=threading.Event()
def responder(ip):
 s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.bind(('127.0.0.1',0));s.settimeout(.1);port=s.getsockname()[1]
 def loop():
  while not stop.is_set():
   try:d,a=s.recvfrom(4096)
   except (TimeoutError,OSError):continue
   i=12;names=[]
   while i<len(d) and d[i]:n=d[i];i+=1;names.append(d[i:i+n].decode());i+=n
   i+=1;qt,cl=struct.unpack('!HH',d[i:i+4]);seen.append((port,'.'.join(names),qt))
   v=socket.inet_pton(socket.AF_INET,ip) if qt==1 else b'';r=d[:2]+struct.pack('!HHHHH',0x8180,1,int(bool(v)),0,0)+d[12:i+4]
   if v:r+=b'\xc0\x0c'+struct.pack('!HHIH',1,1,30,len(v))+v
   s.sendto(r,a)
 threading.Thread(target=loop,daemon=True).start();return s,port
wan,wan_port=responder('203.0.113.10');sentinel,sentinel_port=responder('203.0.113.66')
arm=lambda exe,*args:[str(q),'-L',str(root),str(root/exe),*map(str,args)]
with tempfile.TemporaryDirectory() as td:
 t=Path(td);sent=t/'sentinel.conf';sent.write_text((repo/'overlay/etc/ponwrt-smartdns-failclosed.conf').read_text().replace('127.0.0.1:1 ',f'127.0.0.1:{sentinel_port} '))
 empty=t/'resolv';empty.write_text('# empty\n');conf=t/'smartdns.conf';port=16083;procs=[]
 def start(up):
  conf.write_text(f'bind 127.0.0.1:{port}\nbind-tcp 127.0.0.1:{port}\ncache-size 0\nspeed-check-mode none\ndualstack-ip-selection no\nlog-level info\nlog-file {t/"smartdns.log"}\nresolv-file {empty}\nconf-file {sent}\n'+(f'server 127.0.0.1:{wan_port}\n' if up else ''))
  log=open(t/'stdout','a');p=subprocess.Popen(arm('usr/sbin/smartdns','-x','-f','-p','-','-c',conf),stdout=log,stderr=subprocess.STDOUT);procs.append(p);time.sleep(.8);assert p.poll() is None;return p
 def close(p):
  p.terminate()
  try:p.wait(5)
  except subprocess.TimeoutExpired:p.kill();p.wait()
 def query(domain,typ,expected):
  out=subprocess.check_output(arm('usr/bin/dig','@127.0.0.1','-p',str(port),domain,typ,'+time=2','+tries=1','+noall','+comments','+answer'),text=True);assert expected in out,(out,seen)
 try:
  p=start(True);query('baseline.example','A','203.0.113.10');close(p)
  p=start(False)
  for typ in ('A','AAAA','TXT','MX','HTTPS'):query('wan-down.example',typ,'status: SERVFAIL')
  assert not any(n=='wan-down.example' for _,n,_ in seen),seen;close(p)
  p=start(True);query('wan-restored.example','A','203.0.113.10');close(p)
  assert not any(p==sentinel_port for p,_,_ in seen),seen
  print('PASS actual ARM64 SmartDNS: WAN loss returns SERVFAIL for A/AAAA/TXT/MX/HTTPS; no packet to any fake upstream or monitored sentinel, reconnect restores DNS')
 finally:
  for p in procs:
   if p.poll() is None:close(p)
  stop.set();wan.close();sentinel.close()
