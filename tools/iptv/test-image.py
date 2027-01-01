#!/usr/bin/env python3
"""Check actual test firmware and exercise ARM64 IPTV binaries in loopback only."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import shutil
import stat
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
        proc=subprocess.Popen(run+['/usr/bin/udpxy','-T','-v','-a','127.0.0.1','-p',str(tcp),'-m','127.0.0.1'],stdout=log,stderr=log,start_new_session=True)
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
        except Exception:
            log.flush()
            print('udpxy isolated diagnostic:', (work/'udpxy.log').read_text(errors='replace')[-3000:],flush=True)
            raise
        finally:
            stop.set()
            if t:t.join(timeout=2)
            stop_process(proc)

def lucky_privacy(root,run,work):
    lucky=repo/'tools/lucky-test'
    cfg=json.loads((lucky/'inputs.json').read_text())
    original=work/'lucky-original';original.mkdir()
    for rel,entry in cfg['files'].items():
        f=root/rel;assert f.is_file() and not f.is_symlink()
        assert hashlib.sha256(f.read_bytes()).hexdigest()==entry['patched'],rel
        assert stat.S_IMODE(f.stat().st_mode)==int(entry['mode'],8),rel
        dest=original/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,dest)
    subprocess.run(['patch','--batch','--reverse','--fuzz=0','-d',str(original),'-p1','-i',str(lucky/'private-base-and-watchdog.patch')],check=True)
    for rel,entry in cfg['files'].items():assert hashlib.sha256((original/rel).read_bytes()).hexdigest()==entry['original']
    shutil.copyfile(original/'usr/lib/lua/luci/lucky_core.lua',root/'tmp/original-lucky-core.lua')
    shutil.copyfile(lucky/'test-lucky-privacy.lua',root/'tmp/test-lucky-privacy.lua')
    # Isolated fixture, not a live router. The Lua real memory gate reads this
    # minimal boot-proc stand-in; all path permissions and Nixio metadata remain real.
    (root/'proc').mkdir(exist_ok=True);(root/'proc/meminfo').write_text('MemAvailable: 1048576 kB\n')
    (root/'root/ponwrt-lucky-privacy-test').mkdir(mode=0o700)
    subprocess.run(run+['/usr/bin/lua5.1','/tmp/test-lucky-privacy.lua','/nonexistent','/root/ponwrt-lucky-privacy-test','/tmp/original-lucky-core.lua','/usr/lib/lua/luci/lucky_core.lua'],check=True,timeout=90)
    subprocess.run(['sh',str(lucky/'test-lucky-watchdog.sh'),str(root/'usr/libexec/lucky-watchdog')],check=True,timeout=30)
    print('PASS actual ARM64 Lucky Lua privacy boundary and stale cron reconciliation from final image')

def rtp2httpd_http(root,run,work):
    import http.server,threading,urllib.error,urllib.request
    payload=(bytes([0x47,0x1f,0xff,0x10])+b'X'*184)*7
    class Source(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path!='/stream.ts':self.send_error(404);return
            self.send_response(200);self.send_header('Content-Type','video/mp2t');self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload)
        def log_message(self,*args):pass
    serve=http.server.HTTPServer(('127.0.0.1',0),Source)
    th=threading.Thread(target=serve.serve_forever,daemon=True);th.start()
    tcp=port()
    conf=root/'tmp/rtp2httpd-fixture.conf'
    conf.write_text('[global]\nverbosity = 1\nworkers = 1\nupstream-interface-http = lo\nudpxy = yes\n[bind]\n127.0.0.1 %d\n[services]\n#EXTM3U\n#EXTINF:-1,SyntheticHTTP\nhttp://127.0.0.1:%d/stream.ts\n'%(tcp,serve.server_port))
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with (work/'rtp2httpd.log').open('wb') as log:
        proc=subprocess.Popen(run+['/usr/bin/rtp2httpd','-c','/tmp/rtp2httpd-fixture.conf'],stdout=log,stderr=log,start_new_session=True)
        try:
            ready(proc,tcp).close()
            base='http://127.0.0.1:%d/'%tcp
            with op.open(base+'SyntheticHTTP',timeout=5) as r:assert r.status==200 and r.read()==payload
            for suffix in ('http/127.0.0.1:%d/stream.ts'%serve.server_port,'rtsp/127.0.0.1:554/a','udp/127.0.0.1:1234','status','SyntheticHTTP?r2h-ifname=lo'):
                try:op.open(base+suffix,timeout=2)
                except urllib.error.HTTPError as e:assert e.code==404
                else:raise AssertionError('unexpected relay request accepted '+suffix)
        finally:stop_process(proc);serve.shutdown();serve.server_close()
    print('PASS actual ARM64 rtp2httpd named synthetic HTTP source, blocked dynamic endpoints; multicast tested separately on native Linux')

def main(out,iptv_qemu):
    assert os.getuid()==0
    out=Path(out);m=json.loads((out/'version.json').read_text())
    cfg=json.loads((repo/'tools/iptv/inputs.json').read_text())
    manifest,=out.glob('*.manifest');lines=set(manifest.read_text().splitlines())
    manifest_names=dict(row.split(' - ',1) for row in lines)
    first_party=manifest_names.get('ponwrt-ui-services')=='2.0.0-r1'
    replacement='rtp2httpd' in manifest_names
    retired_ui={'luci-app-udpxy','luci-i18n-udpxy-zh-cn'}
    if replacement:assert not (retired_ui|{'udpxy'}) & set(manifest_names)
    for p in cfg['packages']:
        if (first_party and p['name'] in retired_ui) or (replacement and p['name'] in retired_ui|{'udpxy'}):
            assert p['name'] not in manifest_names,p
        else:assert p['name']+' - '+p['version'] in lines,p
    assert "libopenssl3 - "+cfg["required_base_openssl"] in lines
    image=out/m['file']
    with image.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==m['sha256']
    subprocess.run(['ip','link','set','lo','up'],check=True)
    subprocess.run(['ip','link','set','lo','multicast','on'],check=True)
    with tempfile.TemporaryDirectory(prefix='ponwrt-iptv-image-') as d:
        work=Path(d);root=work/'root';web.extract_image(image,work,root)
        if first_party:
            # The old UI contents are migrated, not simply dropped or faked
            # with Provides. Prove the exact originating locked versions and
            # actual installed package ownership/file bytes/ACLs/translations.
            migrated=json.loads((root/'usr/share/ponwrt/service-ui.json').read_text())
            for p in cfg['packages']:
                if p['name'] in retired_ui:
                    original=migrated['packages'][p['name']]
                    assert all(original.get(k)==p[k] for k in ('version','arch','depends')),p
            subprocess.run([sys.executable,str(repo/'tools/service-ui/verify-root.py'),str(root),str(manifest)],check=True)
            print('PASS IPTV migrated udpxy first-party ownership and exact original UI identities; real daemon package pins unchanged')
        for dir in ('tmp','dev','tmp/run','tmp/lock','tmp/state','tmp/log'): (root/dir).mkdir(exist_ok=True)
        for name,minor in (('null',3),('urandom',9)):
            p=root/'dev'/name
            if not p.exists():os.mknod(p,0o20666,os.makedev(1,minor))
        for service in ('igmpproxy','rtp2httpd' if replacement else 'udpxy'):
            assert (root/'etc/init.d'/service).is_file()
            assert not list((root/'etc/rc.d').glob('S*'+service)),service
        assert not re.search(r'^\s*config\s+phyint\b',(root/'etc/config/igmpproxy').read_text(),re.M)
        assert re.search(r"^\s*option\s+disabled\s+['\"]?1", (root/'etc/config/udpxy').read_text(),re.M)
        run=['chroot',str(root)]
        for rel in ('usr/sbin/igmpproxy','usr/bin/rtp2httpd' if replacement else 'usr/bin/udpxy'):
            h=(root/rel).read_bytes()[:20];assert h[:4]==b'\x7fELF' and int.from_bytes(h[18:20],'little')==183,rel
        res=subprocess.run(run+['/usr/sbin/igmpproxy','-h'],capture_output=True,timeout=8)
        assert b'igmpproxy 0.4' in res.stdout+res.stderr
        print('PASS real ARM64 igmpproxy 0.4 CLI; upstream/downstream unconfigured; both IPTV services startup-disabled')
        if not replacement:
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
        else:
            assert not (root/'usr/bin/udpxy').exists()
            assert not (root/'usr/share/luci/menu.d/luci-app-udpxy.json').exists()
            assert hashlib.sha256((root/'usr/bin/rtp2httpd').read_bytes()).hexdigest()=='67350034f7f3143dee2a66529e48be3bf40cd57f556f105d644db1192ea9beda'
        openssl=subprocess.run(run+['/usr/bin/openssl','version'],capture_output=True,timeout=20,check=True,text=True)
        assert 'OpenSSL 3.5.10' in openssl.stdout and 'Library: OpenSSL 3.5.10' in openssl.stdout,openssl.stdout
        speed=subprocess.run(run+['/usr/bin/openssl','speed','-evp','aes-128-gcm','-aead','-seconds','1'],capture_output=True,timeout=90,check=True,text=True)
        assert 'AES-128-GCM' in speed.stdout and '16384 bytes' in speed.stdout,speed.stdout
        print('PASS actual ARM64 openssl version and AES-128-GCM AEAD 1-second speed; no performance claim')
        if (root/"usr/bin/lucky").exists():
            lucky_privacy(root,run,work)
        else:
            assert not (root/"usr/libexec/lucky-watchdog").exists()
            assert (root/"etc/apk/keys/ponwrt-lucky-v1.pem").is_file()
            print("PASS optional Lucky absent; independent signed source retained")
        # Older runner QEMU linux-user reports ENOPROTOOPT for the valid
        # IP_MULTICAST_IF call. Use precisely the newer static emulator already
        # verified locally; this does not change the image or test host kernel.
        qemu=Path(iptv_qemu);assert hashlib.sha256(qemu.read_bytes()).hexdigest()=="73cc2584f119f9e74c85c0a8549dbb6fd104ae3897a06a7500797f9e5b4d0943"
        shutil.copyfile(qemu,root/'tmp/qemu-iptv-aarch64');(root/'tmp/qemu-iptv-aarch64').chmod(0o755)
        if first_party:
            for name in ('luci-app-ponwrt-iptv','luci-i18n-ponwrt-iptv-zh-cn'):
                assert name not in manifest_names and migrated['packages'][name]['version']=='0.1.0-r6'
        else:
            assert manifest_names.get('luci-app-ponwrt-iptv')==('0.1.0-r9' if replacement else '0.1.0-r6')
            assert manifest_names.get('luci-i18n-ponwrt-iptv-zh-cn')==('0.1.0-r9' if replacement else '0.1.0-r6')
        assert not (root/'www/luci-static/resources/view/iptv/player.js').exists()
        assert not (root/'www/luci-static/resources/iptv/mpegts-1.8.0.js').exists()
        routes=json.loads((root/'usr/share/luci/menu.d/luci-app-ponwrt-iptv.json').read_bytes())
        assert 'admin/network/iptv-player' not in routes
        assert routes['admin/network/iptv/channels']['action']=={'type':'view','path':'iptv/channels'}
        shutil.copyfile(repo/'tests/test-iptv-subscription.lua',root/'tmp/test-iptv-subscription.lua')
        subprocess.run(run+['/tmp/qemu-iptv-aarch64','-L','/','/usr/bin/lua5.1','/tmp/test-iptv-subscription.lua','/','installed'],check=True,timeout=30)
        if replacement:rtp2httpd_http(root,run+['/tmp/qemu-iptv-aarch64','-L','/'],work)
        else:udp_http(run+['/tmp/qemu-iptv-aarch64','-L','/'],work)
        print('PASS actual test firmware IPTV package identity, disabled startup and real ARM64 relay')
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
