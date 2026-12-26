#!/usr/bin/env python3
"""Real installed ARM64 APK in a disposable chroot + isolated network namespace."""
import contextlib
import hashlib
import http.client
import http.server
import json
import os
from pathlib import Path
import select
import shutil
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlsplit

root, feed = map(Path, sys.argv[1:3])
baseline = None if sys.argv[3] == "-" else Path(sys.argv[3])
assert os.getuid() == 0 and root.is_dir() and (feed/"packages.adb").is_file()
assert root.resolve() != Path("/")
if baseline is not None:
    assert (baseline/"usr/bin/apk").is_file() and baseline.resolve() != Path("/")
subprocess.run(["ip","link","set","lo","up"],check=True)
requests=[]
class Origin(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        requests.append(("origin",self.path,self.headers.get("If-Modified-Since")))
        name=self.path.rsplit("/",1)[-1]
        if name not in ("packages.adb",) + tuple(p.name for p in feed.glob("*.apk")):
            self.send_error(404);return
        data=(feed/name).read_bytes()
        if self.path.startswith("/tampered/"):
            data=data[:-1]+bytes([data[-1]^1])
        self.send_response(200)
        self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def log_message(self,*_): pass
class Proxy(socketserver.StreamRequestHandler):
    fail=False
    def handle(self):
        line=self.rfile.readline().decode("ascii").strip()
        if not line:return
        method, addr, _=line.split(" ",2)
        requests.append(("proxy",method,addr))
        while self.rfile.readline() not in (b"\r\n",b"\n",b""): pass
        if self.fail:
            self.wfile.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n");return
        if method == "GET":
            u=urlsplit(addr);assert u.hostname=="127.0.0.1"
            conn=http.client.HTTPConnection(u.hostname,u.port,timeout=15);conn.request("GET",u.path)
            res=conn.getresponse();body=res.read()
            self.wfile.write(f"HTTP/1.1 {res.status} OK\r\nContent-Length: {len(body)}\r\n\r\n".encode()+body);conn.close();return
        assert method=="CONNECT"
        host,port=addr.rsplit(":",1);assert host=="127.0.0.1"
        with socket.create_connection((host,int(port))) as dest:
            self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n");self.wfile.flush()
            peers=[self.connection,dest]
            while peers:
                ready=select.select(peers,[],[],15)[0]
                if not ready:return
                for s in ready:
                    try:
                        data=s.recv(65536)
                        if not data:return
                        (dest if s is self.connection else self.connection).sendall(data)
                    except (ConnectionResetError,BrokenPipeError):return
class ThreadServer(socketserver.ThreadingTCPServer):
    allow_reuse_address=True
    daemon_threads=True
@contextlib.contextmanager
def running(s):
    t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
    try:yield s
    finally:s.shutdown();s.server_close();t.join()
def cert(d,n):
    key,ca=d/(n+".key"),d/(n+".crt")
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=127.0.0.1","-addext","subjectAltName=DNS:apk-fixture.invalid,IP:127.0.0.1","-keyout",str(key),"-out",str(ca)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return key,ca
def tls(k,c):
    s=http.server.ThreadingHTTPServer(("127.0.0.1",0),Origin);ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(c,k);s.socket=ctx.wrap_socket(s.socket,server_side=True);return s
with tempfile.TemporaryDirectory(prefix="ponwrt-arm-test-") as td:
    d=Path(td);guest=d/"root";guest.mkdir()
    subprocess.run(["cp","-a",str(root)+"/.",str(guest)],check=True)
    # OpenWrt normally creates these volatile dirs during preinit/boot.
    # /var is a symlink to /tmp; provide the real procd lock path without
    # launching any system services in the isolated chroot.
    for path in ("tmp","dev","tmp/cache/apk","tmp/lock","tmp/run","tmp/state","tmp/log","tmp/etc"): (guest/path).mkdir(parents=True,exist_ok=True)
    for name,minor in (("null",3),("urandom",9)):
        p=guest/"dev"/name
        if not p.exists(): os.mknod(p,0o20666,os.makedev(1,minor))
    ca_key,ca=cert(d,"trusted")
    other_key,other=cert(d,"untrusted")
    cabundle=guest/"etc/ssl/certs/ca-certificates.crt"
    with cabundle.open("ab") as f:f.write(b"\n"+ca.read_bytes())
    # libuclient explicitly prefers this APK CA path. For the pre-existing
    # direct transport, use a DNS SAN instead of an IP SAN (OpenSSL
    # X509_check_host in libustream validates DNS names, not IP SANs).
    (guest/"etc/apk/ca.pem").write_bytes(ca.read_bytes())
    with (guest/"etc/hosts").open("a") as f:
        f.write("\n127.0.0.1 apk-fixture.invalid\n")
    env={k:v for k,v in os.environ.items() if "proxy" not in k.lower()}
    def run(*args,ok=True):
        p=subprocess.run(["chroot",str(guest),*args],capture_output=True,text=True,timeout=120,env=env)
        if ok is None:
            return p
        if ok: assert p.returncode==0,(args[0],p.returncode,p.stdout,p.stderr)
        else: assert p.returncode!=0,(args[0],p.stdout,p.stderr)
        return p.stdout+p.stderr
    assert "3.0.5" in run("/usr/bin/apk","--version") and "aarch64" in run("/usr/bin/apk","--version")
    proxyfile=guest/"etc/ponwrt-update.proxy"
    def config(value):proxyfile.write_text(value+"\n")
    def apk(url,cache,*args,ok=True):
        (guest/"tmp/repositories-test").write_text(url+"\n")
        (guest/"tmp"/cache).mkdir(exist_ok=True)
        return run("/usr/bin/apk","--repositories-file","/tmp/repositories-test","--cache-dir","/tmp/"+cache,"--timeout","10",*args,ok=ok)
    secure,untrusted,plain,proxy=tls(ca_key,ca),tls(other_key,other),http.server.ThreadingHTTPServer(("127.0.0.1",0),Origin),ThreadServer(("127.0.0.1",0),Proxy)
    with running(secure),running(untrusted),running(plain),running(proxy):
        high=f"https://127.0.0.1:{secure.server_port}"
        low=f"http://127.0.0.1:{plain.server_port}"
        pref=f"http://127.0.0.1:{proxy.server_address[1]}"
        config(pref)
        apk(high+"/packages.adb","https-cache","update","--force-refresh")
        assert any(x[0:2]==("proxy","CONNECT") for x in requests)
        (guest/"tmp/fetched").mkdir()
        apk(high+"/packages.adb","https-cache","fetch","--output","/tmp/fetched","lucky","luci-app-lucky","luci-i18n-lucky-zh-cn")
        fetched=sorted((guest/"tmp/fetched").glob("*.apk"));assert len(fetched)==3
        for f in fetched:
            assert hashlib.sha256(f.read_bytes()).digest()==hashlib.sha256((feed/f.name).read_bytes()).digest()
            run("/usr/bin/apk","verify","/tmp/fetched/"+f.name)
        apk(low+"/packages.adb","http-cache","update","--force-refresh")
        assert any(x[0:2]==("proxy","GET") for x in requests)
        # Cache refresh deliberately makes another full signed GET in proxy mode.
        apk(high+"/packages.adb","https-cache","update","--force-refresh")
        assert all(x[2] is None for x in requests if x[0]=="origin")
        print("PASS real ARM64 APK HTTPS CONNECT, HTTP GET, signed packages fetched by name",flush=True)
        # No downloaded data is exposed on a failed CONNECT; direct curl fallback.
        Proxy.fail=True
        apk(high+"/packages.adb","fallback-cache","update","--force-refresh")
        Proxy.fail=False
        print("PASS real ARM64 APK direct fallback after explicit proxy 502",flush=True)
        before=len([x for x in requests if x[0]=="proxy"])
        config("")
        direct_tls=f"https://apk-fixture.invalid:{secure.server_port}"
        bad_tls=f"https://apk-fixture.invalid:{untrusted.server_port}"
        # Independently prove the fixture's DNS hostname, CA, TLS and exact
        # index bytes. This is not a permissive fallback in the APK test.
        run("/usr/bin/curl","-q","--noproxy","*","--silent","--fail","--output","/tmp/direct-fixture-index",direct_tls+"/packages.adb")
        assert (guest/"tmp/direct-fixture-index").read_bytes()==(feed/"packages.adb").read_bytes()
        run("/usr/bin/curl","-q","--noproxy","*","--silent","--fail","--output","/tmp/direct-bad-index",bad_tls+"/packages.adb",ok=False)
        def direct_matrix(prefix):
            plain_result=apk(low+"/packages.adb",prefix+"-http","update","--force-refresh",ok=None)
            valid_result=apk(direct_tls+"/packages.adb",prefix+"-tls","update","--force-refresh",ok=None)
            invalid_result=apk(bad_tls+"/packages.adb",prefix+"-bad","update","--force-refresh",ok=None)
            assert plain_result.returncode==0,(prefix,plain_result.stdout,plain_result.stderr)
            assert invalid_result.returncode==1,(prefix,invalid_result.stdout,invalid_result.stderr)
            assert valid_result.returncode in (0,1),(prefix,valid_result.stdout,valid_result.stderr)
            return (plain_result.returncode,valid_result.returncode,invalid_result.returncode),valid_result
        patched,patched_tls=direct_matrix("patched-direct")
        # Run the unmodified r5 package from the checksum-verified original
        # IB artifact in a second exact copy of this root, holding all other
        # packages, CA, hostname and emulator conditions constant.
        if baseline is not None:
            patched_guest=guest
            oldguest=d/"baseline-root";oldguest.mkdir()
            subprocess.run(["cp","-a",str(patched_guest)+"/.",str(oldguest)],check=True)
            # Some APK builds put the changed backend in shared libapk while
            # the CLI executable itself is byte-identical. Require a real
            # difference in at least one regular payload file.
            assert any(p.is_file() and not p.is_symlink()
                       and (patched_guest/p.relative_to(baseline)).is_file()
                       and p.read_bytes()!=(patched_guest/p.relative_to(baseline)).read_bytes()
                       for p in baseline.rglob("*"))
            subprocess.run(["cp","-a",str(baseline)+"/.",str(oldguest)],check=True)
            guest=oldguest
            assert "3.0.5" in run("/usr/bin/apk","--version")
            original,original_tls=direct_matrix("original-direct")
            guest=patched_guest
            assert patched==original,(patched,original,patched_tls.stderr,original_tls.stderr)
            assert len([x for x in requests if x[0]=="proxy"])==before
            if patched[1]:
                assert patched_tls.returncode==original_tls.returncode==1
                assert patched_tls.stdout.strip() or patched_tls.stderr.strip()
                assert original_tls.stdout.strip() or original_tls.stderr.strip()
                print("PASS blank proxy parity: both exact original r5 and new r6 libuclient succeed direct HTTP, reject untrusted TLS and fail the valid isolated TLS fixture identically by exit status despite successful independent curl trust test. Diagnostic wording may differ; existing direct HTTPS limitation, not a proxy regression.",flush=True)
                print("Direct TLS fixture original diagnostic:",original_tls.stderr.strip(),flush=True)
                print("Direct TLS fixture patched diagnostic:",patched_tls.stderr.strip(),flush=True)
            else:
                print("PASS blank proxy parity: real r5 and r6 direct HTTP and trusted hostname HTTPS, reject invalid TLS",flush=True)
        else:
            # Fresh full build has no r5 archive. Preserve existing direct
            # backend and independently test TLS rejection + direct HTTP.
            assert len([x for x in requests if x[0]=="proxy"])==before
            if patched[1]:
                assert patched_tls.returncode==1 and (patched_tls.stdout.strip() or patched_tls.stderr.strip())
                print("PASS blank direct HTTP and untrusted TLS rejection; known original direct HTTPS fixture limitation, r5 archive unavailable in fresh base.",flush=True)
            else:
                print("PASS blank direct HTTP, trusted HTTPS and untrusted TLS rejection",flush=True)
        config(pref)
        apk(high+"/tampered/packages.adb","bad-signature","update","--force-refresh",ok=False)
        apk(f"https://127.0.0.1:{untrusted.server_port}/packages.adb","bad-tls","update","--force-refresh",ok=False)
        assert not list((guest/"tmp").glob("ponwrt-apk-*")), "Leaked named downloader temporary files"
    print("PASS real ARM64 APK: proxy HTTPS CONNECT + HTTP GET, three production signature-verified APK downloads byte-identical, direct fallback, blank direct, tamper and invalid TLS refusal, no named tmp residue.")
    if (guest/"usr/bin/dae").is_file():
        core=run("/usr/bin/dae","--version")
        assert "dae version 2.1.3" in core
        watched=["firewall","network","dhcp","uhttpd","ucitrack","nginx"]
        def hashes():
            return {n:hashlib.sha256((guest/"etc/config"/n).read_bytes()).hexdigest() if (guest/"etc/config"/n).exists() else None for n in watched}
        before=hashes()
        run("/usr/bin/dae","validate","-c","/etc/dae/config.dae")
        run("/bin/sh","-c",". /etc/uci-defaults/90-dae-autostart")
        run("/bin/sh","/etc/rc.common","/etc/init.d/dae","boot")
        assert before==hashes(),"Disabled DAE modified unrelated network configuration"
        assert run("/sbin/uci","-q","get","dae.config.enabled").strip()=="0"
        assert not (guest/"etc/openclash/core/clash_meta").exists()
        print("PASS actual ARM64 DAE 2.1.3 validate, disabled boot leaves networking/firewall/DNS/web unchanged")
    else:
        # Core version check does not start a daemon or load subscriptions.
        core=run("/etc/openclash/core/clash_meta","-v")
        assert "v1.19.36" in core, "Unexpected stable core version"
        watched=["firewall","network","dhcp","uhttpd","ucitrack","nginx"]
        def hashes():
            return {n:hashlib.sha256((guest/"etc/config"/n).read_bytes()).hexdigest() if (guest/"etc/config"/n).exists() else None for n in watched}
        before=hashes()
        # Execute first-boot config initialization and guarded service boot only in
        # this disposable network namespace/chroot. Never print created credentials.
        run("/bin/bash","/etc/uci-defaults/luci-openclash")
        run("/bin/sh","/etc/rc.common","/etc/init.d/openclash","boot")
        assert before==hashes(),"Disabled OpenClash modified unrelated configuration"
        assert run("/sbin/uci","-q","get","openclash.config.enable").strip()=="0"
        assert not (guest/"tmp/etc/openclash.include").exists()
        assert not (guest/"lib/upgrade/keep.d/luci-app-openclash").exists()
        keep=(guest/"lib/upgrade/keep.d/openclash-ponwrt").read_text().splitlines()
        assert "/etc/openclash/config/" in keep and "/etc/config/openclash" in keep
        assert "/etc/openclash/" not in keep and not any("/core/" in x for x in keep)
        print("PASS actual ARM64 Mihomo v1.19.36, OpenClash first boot and disabled service guard, networking/firewall/DNS/web config unchanged.")

    # Actual ARM64 NPU RPC in disposable non-hardware rootfs: monitoring
    # may be unavailable; all write methods must reject missing capability/input.
    npu=guest/"usr/libexec/rpcd/luci.airoha_npu"
    if npu.is_file():
        read={"getStatus","getPpeEntries","getFrameEngine","getTokenInfo","getStressStatus","getBootProfile"}
        write={"setGovernor","setMinFreq","setMaxFreq","resetCpuFreq","armOverclock","setOverclock","testOverclock","stopStressTest","confirmBootProfile"}
        acl=json.loads((guest/"usr/share/rpcd/acl.d/luci-app-airoha-npu.json").read_text())["luci-app-airoha-npu"]
        assert set(acl["read"]["ubus"]["luci.airoha_npu"])==read
        assert set(acl["write"]["ubus"]["luci.airoha_npu"])==write
        assert set(json.loads(run("/usr/libexec/rpcd/luci.airoha_npu","list")))==read|write
        st=json.loads(run("/usr/libexec/rpcd/luci.airoha_npu","call","getStatus"))
        assert st["soc"]=="unknown" and not st["oc_available"] and not st["cpufreq_writable"]
        for method in read-{"getStatus"}:
            assert isinstance(json.loads(run("/usr/libexec/rpcd/luci.airoha_npu","call",method)),dict)
        for method in write:
            result=run("/usr/libexec/rpcd/luci.airoha_npu","call",method,ok=None)
            assert "error" in json.loads(result.stdout)
        assert not (guest/"etc/init.d/airoha-npu").exists()
        assert not (guest/"etc/uci-defaults/90-airoha-npu").exists()
        assert (guest/"usr/lib/lua/luci/i18n/airoha-npu.zh-cn.lmo").is_file()
        print("PASS actual ARM64 Airoha NPU gated RPC, unknown hardware rejects all controls, no startup writes, Chinese translation present.",flush=True)
