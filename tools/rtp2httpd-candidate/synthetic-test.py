#!/usr/bin/env python3
"""Run ONLY in isolated disposable network namespace; all streams generated locally."""
import os, sys, socket, struct, subprocess as sp, time, tempfile, json, urllib.request, urllib.error, signal, threading
from pathlib import Path
q=Path(sys.argv[1]); arm=Path(sys.argv[2]); udpxy=Path(sys.argv[3]); root=Path(sys.argv[4])
def run(*args,**kw):return sp.run(args,check=True,**kw)
def ts(tag):return (bytes([0x47,0x1f,0xff,0x10])+bytes([tag])*184)*7
def producer():
    from http.server import HTTPServer,BaseHTTPRequestHandler
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header('Content-Type','video/mp2t');self.send_header('Content-Length',str(len(ts(67))*16));self.end_headers();self.wfile.write(ts(67)*16)
        def log_message(self,*args):pass
    threading.Thread(target=lambda:HTTPServer(('198.18.2.2',8080),Handler).serve_forever(),daemon=True).start()
    sockets=[]
    for addr,tag in [('198.18.1.2',65),('198.18.2.2',66)]:
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton(addr));s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,1);sockets.append((s,tag))
    while True:
        for s,tag in sockets:s.sendto(ts(tag),('239.123.4.5',12345))
        time.sleep(.002) # ~5.3Mbps payload per VLAN, not real media
if len(sys.argv)>5 and sys.argv[5]=='producer':producer();sys.exit()
arm_http_only=os.environ.get('GRAPHITE_ARM_HTTP_ONLY')=='1'
assert os.geteuid()==0
# Outer namespace MUST contain only loopback. Refuse on host.
assert {x['ifname'] for x in json.loads(sp.check_output(['ip','-j','link'],text=True))}=={'lo'}
pids=[]
def start(args,log):
    f=open(log,'wb');p=sp.Popen(args,stdout=f,stderr=sp.STDOUT,start_new_session=True);pids.append(p);f.close();return p
def stop(p):
    if p.poll() is None:
        os.killpg(p.pid,signal.SIGTERM)
        try:p.wait(timeout=4)
        except sp.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=4)
def ip(*args):run('ip',*args)
def nip(pid,*args):run('nsenter','-t',str(pid),'-n','ip',*args)
def command(binary):
    return [str(binary)] if 'build-x86' in str(binary) else ['qemu-aarch64-static','-L',str(root),str(binary)]
def request(url,n=1316,timeout=3):
    begin=time.monotonic()
    with urllib.request.urlopen(url,timeout=timeout) as r:
        data=r.read(n)
        return r.status,data,round((time.monotonic()-begin)*1000,1)
def reject(url):
    try:request(url,1,1)
    except urllib.error.HTTPError as e:assert e.code in (400,404),e.code;return e.code
    raise AssertionError('unexpected accepted '+url)
def pmetrics(p):
    def childids(pid):
        try:xs=Path(f'/proc/{pid}/task/{pid}/children').read_text().split()
        except FileNotFoundError:return []
        return [int(x) for x in xs]
    allp=[p.pid];allp+=childids(p.pid)
    rss=cpu=0
    for pid in allp:
        try:
            stat=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
            cpu+=int(stat[11])+int(stat[12]);rss+=int(Path(f'/proc/{pid}/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
        except FileNotFoundError:pass
    return rss,cpu
try:
    ip('link','set','lo','up')
    ip('link','add','name','lan0','type','dummy');ip('addr','add','192.0.2.1/24','dev','lan0');ip('link','set','lan0','up')
    peer=start(['unshare','-n','--','sleep','120'],q/'peer.log');time.sleep(.2);assert peer.poll() is None
    ip('link','add','name','upbase','type','veth','peer','name','peerbase')
    ip('link','set','peerbase','netns',str(peer.pid));ip('link','set','upbase','up')
    nip(peer.pid,'link','set','lo','up');nip(peer.pid,'link','set','peerbase','up')
    for tag,idx in [(101,1),(102,2)]:
        v=f'upbase.{tag}';w=f'peerbase.{tag}'
        ip('link','add','link','upbase','name',v,'type','vlan','id',str(tag));ip('addr','add',f'198.18.{idx}.1/24','dev',v);ip('link','set',v,'up')
        nip(peer.pid,'link','add','link','peerbase','name',w,'type','vlan','id',str(tag));nip(peer.pid,'addr','add',f'198.18.{idx}.2/24','dev',w);nip(peer.pid,'link','set',w,'up')
    ip('route','add','239.0.0.0/8','dev','upbase.102') # deliberately WRONG default multicast route
    src=start(['nsenter','-t',str(peer.pid),'-n',sys.executable,__file__,str(q),str(arm),str(udpxy),str(root),'producer'],q/'producer.log')
    conf=q/'synthetic.conf'
    conf.write_text('''[global]
verbosity = 1
workers = 1
maxclients = 4
buffer-pool-max-size = 4096
upstream-interface-multicast = upbase.101
upstream-interface-fcc = upbase.102
upstream-interface-rtsp = upbase.102
upstream-interface-http = upbase.102
udpxy = yes
hdhomerun = no
dlna-dms = no
dlna-dmc = no
video-snapshot = no
[bind]
192.0.2.1 4022
[services]
#EXTM3U
#EXTINF:-1,SyntheticHTTP
http://198.18.2.2:8080/stream.ts
''')
    env=dict(os.environ)
    # No proxy inherited from host.
    for k in list(env):
        if k.lower().endswith('_proxy'):env.pop(k,None)
    for k in list(os.environ):
        if k.lower().endswith('_proxy'):os.environ.pop(k,None)
    rtp=start(command(arm)+['-c',str(conf),'--pid-file',str(q/'rtp.pid')],q/'rtp.log');time.sleep(.6);assert rtp.poll() is None
    base='http://192.0.2.1:4022'
    if not arm_http_only:
        code,data,ttfb=request(base+'/udp/239.123.4.5:12345')
        assert code==200 and data==ts(65),(code,len(data),data[:30]) # VLAN 101, not VLAN102
        rtp_ttfb=ttfb
        # Two actual simultaneous clients consume the same exact source.
        barrier=threading.Barrier(2); failures=[]
        def client():
            try:
                with urllib.request.urlopen(base+'/udp/239.123.4.5:12345',timeout=4) as r:
                    barrier.wait(timeout=2)
                    for i in range(8): assert r.read(1316)==ts(65)
            except BaseException as e: failures.append(repr(e))
        clients=[threading.Thread(target=client) for _ in range(2)]
        for t in clients:t.start()
        for t in clients:t.join(timeout=5)
        assert not failures and not any(t.is_alive() for t in clients),failures
        print('PASS native concurrent same-source relay clients',flush=True)

    # Ensure no unsigned arbitrary HTTP/RTSP and no interface query override.
    denied={}
    for path in ['/http/198.18.2.2:8080/stream.ts','/rtsp/198.18.2.2:554/a','/udp/198.18.2.2:12345','/udp/224.0.0.1:12345','/udp/239.123.4.5:0','/udp/239.123.4.5:12345?r2h-ifname=upbase.102','/udp/239.123.4.5:12345%3Fr2h-ifname=upbase.102','/status','/status/api/logs','/playlist.m3u','/cast/1','/SyntheticHTTP?r2h-ifname=upbase.101']:
        denied[path]=reject(base+path)
    # Name is derived from administrator's M3U. Direct HTTP TS only.
    code,data,ttfb=request(base+'/SyntheticHTTP')
    assert code==200 and data==ts(67),(code,data[:20])
    http_ttfb=ttfb
    try:request('http://198.18.1.1:4022/udp/239.123.4.5:12345',1,1)
    except (urllib.error.URLError,TimeoutError):pass
    else:raise AssertionError('non-LAN bound listener')
    # Same stream 3 seconds, emulator-specific total RSS and CPU ticks.
    def sample(p,url):
        begin=time.monotonic();initial=pmetrics(p);total=0
        with urllib.request.urlopen(url,timeout=3) as r:
            while time.monotonic()-begin<3:total+=len(r.read(1316*4))
            final=pmetrics(p)
        return dict(bytes=total,seconds=round(time.monotonic()-begin,3),rss_bytes=final[0],cpu_ticks=final[1]-initial[1])
    if arm_http_only:
        stop(rtp);assert not (q/'rtp.pid').exists()
        print('PASS ARM64 musl HTTP named source VLAN102, LAN-only listener, 11 reject paths, pid cleanup')
        sys.exit(0)
    rtp_metrics=sample(rtp,base+'/udp/239.123.4.5:12345')
    stop(rtp);assert not (q/'rtp.pid').exists(),'pid file not cleaned'
    # Comparator uses same ARM64 ABI and same multicast VLAN.
    ud=start(command(udpxy)+['-T','-a','192.0.2.1','-p','4022','-m','198.18.1.1'],q/'udpxy.log');time.sleep(.3);assert ud.poll() is None
    code,data,ttfb=request(base+'/udp/239.123.4.5:12345');assert code==200 and data==ts(65)
    ud_metrics=sample(ud,base+'/udp/239.123.4.5:12345')
    stop(ud)
    # Rebind negative: named HTTP on incorrect VLAN should fail closed.
    wrong=q/'wrong.conf';wrong.write_text(conf.read_text().replace('upstream-interface-http = upbase.102','upstream-interface-http = no-such-if'))
    rtp=start(command(arm)+['-c',str(wrong)],q/'wrong.log');time.sleep(.4)
    try:request(base+'/SyntheticHTTP',1,1)
    except (urllib.error.URLError,TimeoutError,ConnectionError):pass
    else:raise AssertionError('HTTP interface fallback')
    stop(rtp)
    report=dict(multicast_vlan=101,http_vlan=102,negative_http_bind=True,non_lan_bind_rejected=True,blocked=denied,rtp2httpd=dict(first_packet_ms=rtp_ttfb,http_first_packet_ms=http_ttfb,**rtp_metrics),udpxy=dict(first_packet_ms=ttfb,**ud_metrics),units='Native x86 Linux test, not router CPU/RAM')
    (q/'synthetic-result.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
finally:
    for p in reversed(pids):stop(p)
