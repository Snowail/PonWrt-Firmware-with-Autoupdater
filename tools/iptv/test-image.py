#!/usr/bin/env python3
"""Check actual test firmware and exercise ARM64 IPTV binaries in loopback only."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

repo=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('web',repo/'tools/apk-proxy/test-web-image.py')
web=importlib.util.module_from_spec(spec);spec.loader.exec_module(web)

def stop_process(proc):
    try:os.killpg(proc.pid,signal.SIGTERM)
    except ProcessLookupError:pass
    try:proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        proc.wait(timeout=5)
    # An accepted udpxy stream may have its own forked child.
    try:os.killpg(proc.pid,signal.SIGKILL)
    except ProcessLookupError:pass

def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]

def ready(proc,p):
    for _ in range(100):
        assert proc.poll() is None,'IPTV fixture terminated before binding'
        try:return socket.create_connection(('127.0.0.1',p),.2)
        except OSError:time.sleep(.05)
    raise RuntimeError('IPTV fixture listener never bound')

def udp_http(run,work):
    tcp=port()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as reserve:
        reserve.bind(('127.0.0.1',0));udp=reserve.getsockname()[1]
    group='239.55.66.77';label=b'PONWRT-IPTV-FIXTURE'
    packet=bytes([0x47])+label+bytes(188-1-len(label))
    stop=threading.Event()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP) as sender,(work/'udpxy.log').open('wb') as log:
        sender.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton('127.0.0.1'))
        sender.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_LOOP,1)
        proc=subprocess.Popen(run+['/usr/bin/udpxy','-T','-a','127.0.0.1','-p',str(tcp),'-m','127.0.0.1'],stdout=log,stderr=log,start_new_session=True)
        t=None
        try:
            with ready(proc,tcp) as c:
                c.settimeout(12);c.sendall(f'GET /udp/{group}:{udp} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n'.encode())
                def send():
                    while not stop.is_set():
                        sender.sendto(packet*7,(group,udp));stop.wait(.03)
                t=threading.Thread(target=send,daemon=True);t.start()
                data=b''
                while len(data)<128*1024:
                    x=c.recv(8192)
                    if not x:break
                    data+=x
                    if label in data:break
                assert b'HTTP/1.1 200 OK' in data and label in data,data[:200]
                assert b'Content-Type:application/octet-stream' in data,data[:200]
                print('PASS real ARM64 udpxy synthetic multicast UDP TS to HTTP 200 (loopback only)')
        finally:
            stop.set()
            if t:t.join(timeout=2)
            stop_process(proc)

def main(out):
    assert os.getuid()==0
    out=Path(out);m=json.loads((out/'version.json').read_text())
    cfg=json.loads((repo/'tools/iptv/inputs.json').read_text())
    manifest,=out.glob('*.manifest');lines=set(manifest.read_text().splitlines())
    for p in cfg['packages']:assert p['name']+' - '+p['version'] in lines,p
    image=out/m['file']
    with image.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==m['sha256']
    subprocess.run(['ip','link','set','lo','up'],check=True)
    subprocess.run(['ip','link','set','lo','multicast','on'],check=True)
    with tempfile.TemporaryDirectory(prefix='ponwrt-iptv-image-') as d:
        work=Path(d);root=work/'root';web.extract_image(image,work,root)
        for dir in ('tmp','dev'): (root/dir).mkdir(exist_ok=True)
        for name,minor in (('null',3),('urandom',9)):
            p=root/'dev'/name
            if not p.exists():os.mknod(p,0o20666,os.makedev(1,minor))
        for service in ('igmpproxy','udpxy'):
            assert (root/'etc/init.d'/service).is_file()
            assert not list((root/'etc/rc.d').glob('S*'+service)),service
        assert not re.search(r'^\s*config\s+phyint\b',(root/'etc/config/igmpproxy').read_text(),re.M)
        assert re.search(r"^\s*option\s+disabled\s+['\"]?1", (root/'etc/config/udpxy').read_text(),re.M)
        run=['chroot',str(root)]
        for rel in ('usr/sbin/igmpproxy','usr/bin/udpxy'):
            h=(root/rel).read_bytes()[:20];assert h[:4]==b'\x7fELF' and int.from_bytes(h[18:20],'little')==183,rel
        res=subprocess.run(run+['/usr/sbin/igmpproxy','-h'],capture_output=True,timeout=8)
        assert b'igmpproxy 0.4' in res.stdout+res.stderr
        print('PASS real ARM64 igmpproxy 0.4 CLI; upstream/downstream unconfigured; both IPTV services startup-disabled')
        page=web.check_resource(root,'www/luci-static/resources/view/udpxy.js')
        assert (root/'usr/lib/lua/luci/i18n/udpxy.zh-cn.lmo').stat().st_size>0
        assert (root/'usr/share/luci/menu.d/luci-app-udpxy.json').is_file()
        p=port()
        with (work/'uhttpd.log').open('wb') as log:
            proc=subprocess.Popen(run+['/usr/sbin/uhttpd','-f','-h','/www','-p',f'127.0.0.1:{p}'],stdout=log,stderr=log,start_new_session=True)
            try:
                ready(proc,p).close();status,body=web.http_get(p,'/luci-static/resources/view/udpxy.js')
                assert status==200 and body==page.read_bytes()
                print('PASS actual ARM64 uhttpd LuCI udpxy HTTP 200 and Chinese translation')
            finally:stop_process(proc)
        udp_http(run,work)
        print('PASS actual test firmware IPTV package identity, disabled startup and real ARM64 UDP→HTTP')
if __name__=='__main__':main(sys.argv[1])
