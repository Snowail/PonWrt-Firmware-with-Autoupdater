#!/usr/bin/env python3
"""Native rtp2httpd isolated IPv4/IPv6 HTTP relay, no real stream or network."""
import os, pathlib, subprocess as sp, socket, sys, tempfile, time, json, threading, urllib.request, urllib.error
def ip(*a): sp.run(['ip',*a],check=True,stdout=sp.DEVNULL)
def ts(mark): return (b'\x47\x1f\xff\x10'+bytes([mark])*184)*7
def prod():
    sockets=[]
    for dev,mark,addr in [('peer',65,'198.18.1.2'),('wrongpeer',66,'198.18.2.2')]:
        v4=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        v4.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton(addr))
        v6=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)
        idx=socket.if_nametoindex(dev)
        v6.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_MULTICAST_IF,idx)
        sockets.extend([(v4,('239.4.5.6',12345),mark),(v6,('ff3e::1234',12345,0,idx),mark+10)])
    while True:
        for s,g,m in sockets: s.sendto(ts(m),g)
        time.sleep(.01)
if sys.argv[1]=='producer':prod();sys.exit()
assert {x['ifname'] for x in json.loads(sp.check_output(['ip','-j','link'],text=True))}=={'lo'},'refuses a non-isolated namespace'
assert os.geteuid()==0
for k in list(os.environ):
    if k.lower().endswith('_proxy'):os.environ.pop(k,None)
binary=sys.argv[1]
ip('link','set','lo','up')
ip('link','add','lan0','type','dummy');ip('addr','add','192.0.2.1/24','dev','lan0');ip('link','set','lan0','up')
peer=sp.Popen(['unshare','-n','--','sleep','60'])
with tempfile.TemporaryDirectory(prefix='iptv-relay-test-') as tmp:
    p=None;prod_p=None
    try:
        time.sleep(.2)
        for local,remote,n in [('upstream','peer',1),('wrong','wrongpeer',2)]:
            ip('link','add',local,'type','veth','peer','name',remote);ip('link','set',remote,'netns',str(peer.pid));ip('link','set',local,'up')
            ip('addr','add',f'198.18.{n}.1/24','dev',local)
            ip('-6','addr','add',f'2001:db8:{n}::1/64','dev',local,'nodad')
            def nip(*a):sp.run(['nsenter','-t',str(peer.pid),'-n','ip',*a],check=True)
            nip('link','set',remote,'up');nip('addr','add',f'198.18.{n}.2/24','dev',remote);nip('-6','addr','add',f'2001:db8:{n}::2/64','dev',remote,'nodad')
            nip('-6','route','add','ff00::/8','dev',remote,'metric',str(n))
        ip('route','add','239.0.0.0/8','dev','wrong');ip('-6','route','add','ff00::/8','dev','wrong','metric','5')
        prod_p=sp.Popen(['nsenter','-t',str(peer.pid),'-n',sys.executable,__file__,'producer'])
        conf=pathlib.Path(tmp)/'relay.conf'
        conf.write_text('[global]\nverbosity = 1\nworkers = 1\nmaxclients = 4\nbuffer-pool-max-size = 4096\nupstream-interface-multicast = upstream\nudpxy = yes\nhdhomerun = no\ndlna-dms = no\ndlna-dmc = no\nvideo-snapshot = no\n[bind]\n192.0.2.1 4022\n')
        log=open(pathlib.Path(tmp)/'relay.log','wb')
        p=sp.Popen([binary,'-c',str(conf),'--pid-file',str(pathlib.Path(tmp)/'relay.pid')],stdout=log,stderr=log)
        time.sleep(.6);assert p.poll() is None and prod_p.poll() is None
        base='http://192.0.2.1:4022'
        for path,mark in [('/udp/239.4.5.6:12345',65),('/udp/[ff3e::1234]:12345',75),('/udp/[ff3e:0:0:0:0:0:0:1234]:12345',75)]:
            with urllib.request.urlopen(base+path,timeout=4) as r:
                assert r.status==200 and r.read(1316)==ts(mark),path
        for path in ['/udp/[2001:db8::1]:12345','/udp/[ff02::1]:12345','/udp/[ff0f::1]:12345','/udp/[ff3e::1234]:0','/udp/[ff3e::1234]:12345?r2h-ifname=wrong','/udp/[ff3e::1234%25wrong]:12345','/udp/[ff3e:::1]:12345','/status','/http/198.18.2.2:80/x']:
            try: urllib.request.urlopen(base+path,timeout=2)
            except urllib.error.HTTPError as e: assert e.code in (400,404),path
            else: raise AssertionError('accepted unsafe endpoint '+path)
        print('PASS actual IPv4/IPv6 UDP multicast HTTP relay, exact interface despite wrong default, canonical/abbreviated group, 9 negative endpoints')
    finally:
        for proc in (p,prod_p,peer):
            if proc and proc.poll() is None:proc.terminate();proc.wait(timeout=5)
        if p and p.returncode not in (0,-15): print((pathlib.Path(tmp)/'relay.log').read_text()[-3000:])
