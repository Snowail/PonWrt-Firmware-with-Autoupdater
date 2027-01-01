#!/usr/bin/env python3
"""Isolated IGMPv3/MLDv2 routing via the exact source build of native omcproxy."""
import os,socket,struct,sys,subprocess as sp,time,select,json,tempfile,pathlib
GROUP4='239.4.5.6';GROUP6='ff3e::4321';PORT=12346
def rx():
    a=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);a.bind(('0.0.0.0',PORT));a.setsockopt(socket.IPPROTO_IP,socket.IP_ADD_MEMBERSHIP,socket.inet_aton(GROUP4)+socket.inet_aton('198.18.2.2'))
    b=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM);b.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1);b.bind(('::',PORT));b.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_JOIN_GROUP,socket.inet_pton(socket.AF_INET6,GROUP6)+struct.pack('@I',socket.if_nametoindex('peer')))
    finish=time.monotonic()+20;seen=set();both=None
    while time.monotonic()<finish:
        for f in select.select([a,b],[],[],.2)[0]:
            data,addr=f.recvfrom(2048)
            if data in (b'BAD4',b'BAD6'):raise AssertionError('foreign source forwarded')
            if data in (b'GOOD4',b'GOOD6'):seen.add(data)
        if len(seen)==2:
            if both is None:both=time.monotonic()
            elif time.monotonic()-both>=2:print('IGMP+MLD good payloads');sys.exit(0)
    raise AssertionError(f'missing payloads {seen}')
def tx():
    idx=socket.if_nametoindex('peer')
    socks=[]
    for addr,mark in [('198.18.1.2',b'GOOD4'),('198.18.1.3',b'BAD4')]:
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.bind((addr,0));s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton(addr));s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,8);socks.append((s,(GROUP4,PORT),mark))
    for addr,mark in [('2001:db8:1::2',b'GOOD6'),('2001:db8:1::3',b'BAD6')]:
        s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM);s.bind((addr,0));s.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_MULTICAST_IF,idx);s.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_MULTICAST_HOPS,8);socks.append((s,(GROUP6,PORT,0,idx),mark))
    while True:
        for s,a,m in socks:s.sendto(m,a)
        time.sleep(.05)
if sys.argv[1]=='rx':rx()
if sys.argv[1]=='tx':tx()
assert os.geteuid()==0 and {x['ifname'] for x in json.loads(sp.check_output(['ip','-j','link'],text=True))}=={'lo'},'requires fresh isolated namespace'
binary=sys.argv[1]
processes=[]
def ip(*a):sp.run(['ip',*a],check=True)
def ns(pid,*a):sp.run(['nsenter','-t',str(pid),'-n','ip',*a],check=True)
def start(*a,**kw):
 p=sp.Popen(a,**kw);processes.append(p);return p
try:
 ip('link','set','lo','up')
 sp.run(['sysctl','-qw','net.ipv4.ip_forward=1','net.ipv4.conf.all.rp_filter=0','net.ipv4.conf.default.rp_filter=0','net.ipv6.conf.all.forwarding=1'],check=True)
 for dev,n in [('upstream',1),('downstream',2)]:
    p=start('unshare','-n','--','sleep','60')
    time.sleep(.1)
    ip('link','add',dev,'type','veth','peer','name','peer');ip('link','set','peer','netns',str(p.pid));ip('link','set',dev,'up')
    ip('addr','add',f'198.18.{n}.1/24','dev',dev);ip('-6','addr','add',f'2001:db8:{n}::1/64','dev',dev,'nodad')
    ns(p.pid,'link','set','lo','up');ns(p.pid,'link','set','peer','up')
    ns(p.pid,'addr','add',f'198.18.{n}.2/24','dev','peer');ns(p.pid,'-6','addr','add',f'2001:db8:{n}::2/64','dev','peer','nodad')
    ns(p.pid,'route','add','224.0.0.0/4','dev','peer');ns(p.pid,'-6','route','add','ff00::/8','dev','peer')
    if n==1:
        up=p;ns(p.pid,'addr','add','198.18.1.3/24','dev','peer');ns(p.pid,'-6','addr','add','2001:db8:1::3/64','dev','peer','nodad')
    else:
        down=p;ns(p.pid,'route','add','198.18.1.0/24','via','198.18.2.1')
 ip('route','add','224.0.0.0/4','dev','upstream');ip('-6','route','add','ff00::/8','dev','upstream')
 time.sleep(1.2)
 with tempfile.TemporaryFile() as log:
    omc=start(binary,'-v','upstream,downstream,scope=realm,altnet=198.18.1.2/32,altnet=2001:db8:1::2/128,query_interval=2',stdout=log,stderr=log)
    time.sleep(.6)
    try:
        assert omc.poll() is None,'proxy failed to start'
        consumer=start('nsenter','-t',str(down.pid),'-n',sys.executable,__file__,'rx')
        producer=start('nsenter','-t',str(up.pid),'-n',sys.executable,__file__,'tx')
        assert consumer.wait(timeout=25)==0,'no routed payloads'
        print('PASS omcproxy exact dualstack source networks and minimum multicast scope')
    except BaseException:
        log.seek(0);print(log.read().decode(errors='replace')[-8000:]);raise
finally:
 for p in reversed(processes):
  if p.poll() is None:p.terminate();p.wait(timeout=5)
