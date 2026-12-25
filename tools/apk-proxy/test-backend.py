#!/usr/bin/env python3
"""Native helper regression using actual curl/TLS and a local CONNECT proxy."""
import contextlib
import http.server
import os
from pathlib import Path
import select
import socket
import socketserver
import ssl
import subprocess
import tempfile
import threading

HERE = Path(__file__).resolve().parent
PAYLOAD = b"verified transport fixture\n" * 71
log = []
class Origin(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        log.append(("origin", self.path, self.headers.get("If-Modified-Since")))
        if self.path == "/404": self.send_error(404); return
        if self.path == "/304":
            self.send_response(304); self.end_headers(); return
        if self.path == "/redirect":
            self.send_response(302); self.send_header("Location", "http://127.0.0.1:1/downgrade"); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Length", str(len(PAYLOAD))); self.end_headers(); self.wfile.write(PAYLOAD)
    def log_message(self, *_): pass
class Proxy(socketserver.StreamRequestHandler):
    mode = "normal"
    def handle(self):
        line = self.rfile.readline().decode("ascii").strip()
        if not line: return
        method, addr, _ = line.split(" ", 2)
        log.append(("proxy", method, addr))
        while self.rfile.readline() not in (b"\r\n", b"\n", b""): pass
        if self.mode == "fail":
            self.wfile.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n"); return
        if method == "GET":
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: "+str(len(PAYLOAD)).encode()+b"\r\n\r\n"+PAYLOAD); return
        assert method == "CONNECT"
        host, port = addr.rsplit(":", 1)
        assert host in ("localhost","127.0.0.1")
        with socket.create_connection((host, int(port))) as dest:
            self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n"); self.wfile.flush()
            peers=[self.connection,dest]
            while peers:
                for ready in select.select(peers, [], [], 5)[0]:
                    try: data=ready.recv(65536)
                    except (ConnectionResetError, BrokenPipeError): return
                    if not data: return
                    (dest if ready is self.connection else self.connection).sendall(data)
class ThreadServer(socketserver.ThreadingTCPServer):
    allow_reuse_address=True
    daemon_threads=True
@contextlib.contextmanager
def running(server):
    t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
    try: yield server
    finally: server.shutdown();server.server_close();t.join()
with tempfile.TemporaryDirectory() as td:
    d=Path(td); cfg=d/"config"
    # Actual C code, not a Python simulation. APK-specific errors/logging stubbed.
    harness=d/"harness.c"
    harness.write_text(f'''
#define _GNU_SOURCE
#include <fcntl.h>
#define PONWRT_PROXY_FILE "{cfg}"
#define APKE_TLS_SERVER_CERT_UNTRUSTED 99
struct apk_out {{int dummy;}};
static void apk_warn(struct apk_out *o, const char *m) {{(void)o; (void)m;}}
static int uclient_http_error(int status) {{return -status;}}
#include "{HERE/'backend.inc'}"
int main(int argc, char **argv) {{
 char p[1024] = {{0}}; int rc = ponwrt_read_proxy(p);
 if (rc <= 0) {{ printf("config=%d\\n",rc); return rc<0?1:0; }}
 int fd = ponwrt_proxy_download(argv[1], p);
 if(fd<0) {{fprintf(stderr,"failure=%d\\n",fd);return 1;}}
 char b[4096]; ssize_t n; while((n=read(fd,b,sizeof b))>0) if(write(1,b,n)!=n) return 3;
 close(fd); return n<0?4:0;
}}
''')
    subprocess.run(["gcc","-std=c11","-Wall","-Wextra","-Werror","-Wno-unused-parameter",str(harness),"-o",str(d/"harness")],check=True)
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost,IP:127.0.0.1","-keyout",str(d/"key"),"-out",str(d/"ca")],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Origin)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(d/"ca",d/"key");server.socket=ctx.wrap_socket(server.socket,server_side=True)
    proxy=ThreadServer(("127.0.0.1",0),Proxy)
    with running(server),running(proxy):
        base=f"https://localhost:{server.server_port}"
        env={**os.environ,"CURL_CA_BUNDLE":str(d/"ca"),"NO_PROXY":"*","no_proxy":"*"}
        def run(url, good=True, trust=True):
            e=env.copy()
            if not trust: e.pop("CURL_CA_BUNDLE")
            p=subprocess.run([str(d/"harness"),url],env=e,capture_output=True,timeout=20)
            if good: assert p.returncode==0 and p.stdout==PAYLOAD,p
            else: assert p.returncode!=0 and not p.stdout,p
            return p
        cfg.write_text(f"http://127.0.0.1:{proxy.server_address[1]}\n")
        run(base+"/signed");assert any(x[0:2]==("proxy","CONNECT") for x in log)
        run("http://localhost:12345/signed");assert any(x[0:2]==("proxy","GET") for x in log)
        Proxy.mode="fail"
        run(base+"/fallback");assert ("origin","/fallback",None) in log
        Proxy.mode="normal"
        run(base+"/404",False);run(base+"/304",False);run(base+"/redirect",False);run(base+"/untrusted",False,False)
        cfg.write_text("\n")
        p=subprocess.run([str(d/"harness"),base],env=env,capture_output=True)
        assert p.stdout==b"config=0\n"
        cfg.write_text("invalid\n");p=subprocess.run([str(d/"harness"),base],env=env,capture_output=True);assert p.returncode==1
        assert not any(x[0]=="origin" and x[2] is not None for x in log)
print("PASS: actual native curl CONNECT/TLS, HTTP proxy, explicit proxy despite NO_PROXY, direct fallback, HTTP errors/unsolicited 304 fail closed, TLS downgrade/cert rejection, blank/invalid config.")
