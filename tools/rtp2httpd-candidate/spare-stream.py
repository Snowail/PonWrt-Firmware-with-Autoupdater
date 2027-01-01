#!/usr/bin/env python3
"""Finite synthetic TS input. Use only on dedicated isolated VM NIC."""
import argparse,ipaddress,socket,time,threading,urllib.request,urllib.error
from http.server import BaseHTTPRequestHandler,HTTPServer
p=argparse.ArgumentParser()
p.add_argument('--source',required=True)
p.add_argument('--relay',required=True)
p.add_argument('--seconds',type=int,default=45)
p.add_argument('--mode',choices=['serve','check'],required=True)
a=p.parse_args()
src=str(ipaddress.IPv4Address(a.source)); relay=str(ipaddress.IPv4Address(a.relay))
assert ipaddress.ip_address(src).is_private and ipaddress.ip_address(relay).is_private and 5<=a.seconds<=120
def ts(tag):return (bytes([0x47,0x1f,0xff,0x10])+bytes([tag])*184)*7
if a.mode=='serve':
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path!='/stream.ts':
                self.send_error(404);return
            payload=ts(67)*64
            self.send_response(200);self.send_header('Content-Type','video/mp2t');self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload)
        def log_message(self,*args):pass
    srv=HTTPServer((src,18080),Handler)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton(src))
        s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,1)
        end=time.monotonic()+a.seconds
        while time.monotonic()<end:
            s.sendto(ts(65),('239.123.4.5',12345));time.sleep(.002)
    srv.shutdown();srv.server_close()
else:
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base=f'http://{relay}:14022'
    for path,tag in [('/udp/239.123.4.5:12345',65),('/SyntheticHTTP',67)]:
        begin=time.monotonic()
        with op.open(base+path,timeout=5) as r:
            assert r.status==200
            data=r.read(1316)
            assert data==ts(tag),(len(data),data[:30])
        print('PASS',path,'first packet ms',round((time.monotonic()-begin)*1000,1))
    for path in [f'/http/{src}:18080/stream.ts',f'/rtsp/{src}:554/a',f'/udp/{src}:12345','/udp/224.0.0.1:12345','/udp/239.123.4.5:0','/udp/239.123.4.5:12345?r2h-ifname=lo','/udp/239.123.4.5:12345%3Fr2h-ifname=lo','/status','/status/api/logs','/playlist.m3u','/cast/1','/SyntheticHTTP?r2h-ifname=lo']:
        try:op.open(base+path,timeout=2)
        except urllib.error.HTTPError as e:assert e.code in [400,404],e.code
        else:raise AssertionError('accepted unexpected endpoint '+path)
    print('PASS all 12 rejected endpoints')
