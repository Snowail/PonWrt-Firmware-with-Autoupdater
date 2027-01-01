#!/usr/bin/env python3
"""Explicit loopback-only visual/interactive demo. No router/credentials/network source."""
import argparse, json, mimetypes, pathlib, re, time, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
BASE=pathlib.Path(__file__).resolve().parent
WWW=BASE/'www'
SAMPLE=BASE/'signal.ts'
ROWS=[{'id':f'udp-239-12-0-{i}-1234','name':name,'group':group} for i,(name,group) in enumerate([
 ('测试信号 A','综合演示'),('测试信号 B','综合演示'),('测试信号 C','体育演示'),('测试信号 D','体育演示'),('测试信号 E','纪录演示'),('测试信号 F','地方演示')],1)]
ALLOWED={x.relative_to(WWW).as_posix() for x in WWW.rglob('*') if x.is_file() and 'cgi-bin' not in x.parts}
ALLOWED_TYPES={'.webmanifest':'application/manifest+json','.js':'application/javascript; charset=utf-8','.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.png':'image/png'}
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def host_ok(self):
        return self.headers.get('Host') in {'127.0.0.1:'+str(self.server.server_port),'localhost:'+str(self.server.server_port)}
    def result(self,value,status=200):
        data=json.dumps(value,ensure_ascii=False).encode('utf-8')
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if not self.host_ok():self.send_error(403);return
        url=urllib.parse.urlsplit(self.path)
        if url.path=='/cgi-bin/tv-api/channels' and not url.query:
            self.result({'ok':True,'channels':ROWS,'relayReady':True});return
        if url.path=='/cgi-bin/tv-api/stream':
            m=re.fullmatch(r'id=(udp-239-12-0-[1-6]-1234)',url.query)
            if not m:self.send_error(403);return
            self.send_response(200);self.send_header('Content-Type','video/mp2t');self.send_header('Cache-Control','no-store');self.end_headers()
            try:
                with SAMPLE.open('rb') as f:
                    # Finite original synthetic signal. No loop or arbitrary URL.
                    while True:
                        data=f.read(188*96)
                        if not data:break
                        self.wfile.write(data);self.wfile.flush();time.sleep(.08)
            except (BrokenPipeError,ConnectionResetError):pass
            return
        name=url.path.lstrip('/') or 'index.html'
        if name not in ALLOWED or url.query:self.send_error(404);return
        data=(WWW/name).read_bytes();self.send_response(200);self.send_header('Content-Type',ALLOWED_TYPES.get((WWW/name).suffix,mimetypes.guess_type(name)[0] or 'application/octet-stream'));self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_POST(self):
        if not self.host_ok():self.send_error(403);return
        self.send_error(404)
def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);p.add_argument('--no-open',action='store_true');a=p.parse_args()
    if not WWW.is_dir() or not SAMPLE.is_file():p.error('Run extracted demo ZIP; www/ and signal.ts must be present')
    with ThreadingHTTPServer(('127.0.0.1',a.port),Handler) as s:
        s.daemon_threads=True
        url=f'http://127.0.0.1:{a.port}/';print('Local demo only:',url,'(Ctrl+C to stop)',flush=True)
        if not a.no_open:webbrowser.open(url)
        try:s.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()
