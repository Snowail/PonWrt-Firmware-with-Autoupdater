#!/usr/bin/env python3
"""Actual browser / native ARM64 CGI OTT approval and safe same-origin relay.
All origin content is locally generated, no external OTT traffic. DNS/WAN
routing and socket binding are isolated fixtures; curl pin args are asserted
before mapping the one mock origin IP to loopback. No router/QoS/firewall writes.
"""
import argparse, importlib.util, json, os, pathlib, re, shlex, ssl, subprocess as sp, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
P=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('base_tv_tests',P/'test-browser.py')
B=importlib.util.module_from_spec(spec);spec.loader.exec_module(B)
HOST=B.HOST
ORIGIN='ott.example.net'
EDGES=['edge1.example.net','edge2.example.net','edge3.example.net']
ROWS=[
 ('原始 HTTP TS','http://'+ORIGIN+':8403/channel/live.ts'),
 ('原始 HTTP HLS','http://'+ORIGIN+':8403/channel/index.m3u8?opaque=EXPLICIT_SYNTHETIC_TEST'),
 ('合成高码率长分片','http://'+ORIGIN+':8403/channel/large-index.m3u8'),
 ('合成超限分片','http://'+ORIGIN+':8403/channel/oversize-index.m3u8'),
 ('原始 HTTP HLS 滚动直播','http://'+ORIGIN+':8403/channel/sliding-index.m3u8'),
 ('授权时间边界','http://'+ORIGIN+':8403/channel/boundary-index.m3u8'),
 ('拒绝重定向','http://'+ORIGIN+':8403/channel/redirect.m3u8'),
 ('拒绝私网分片','http://'+ORIGIN+':8403/channel/cross.m3u8'),
 ('拒绝非法路径','http://'+ORIGIN+':8403/channel/escape.m3u8'),
 ('拒绝私网 DNS','http://private.example.net:8403/channel/index.m3u8'),
 ('拒绝管理路径','http://routebad.example.net:8403/channel/index.m3u8'),
 ('动态 CDN 测试','http://'+ORIGIN+':8403/channel/cdn-live.m3u8'),
 ('动态 CDN 直播 TS','http://'+ORIGIN+':8403/channel/cdn-live.ts'),
 ('拒绝跳转循环','http://'+ORIGIN+':8403/channel/cdn-loop.m3u8'),
 ('拒绝超限跳转','http://'+ORIGIN+':8403/channel/cdn-limit.m3u8'),
 ('拒绝超时跳转','http://'+ORIGIN+':8403/channel/cdn-slow.m3u8'),
]
RAW='#EXTM3U x-tvg-url="https://epg.example.net/ignored.xml"\n'+''.join(f'#EXTINF:-1 tvg-name="fixture, ignored" group-title="OTT 合成演示",{n}\n{u}\n' for n,u in ROWS)
class Origin(BaseHTTPRequestHandler):
    hits=[]
    host_hits=[]
    cdn=0
    chain=False
    live_started=None
    live_sequences=[]
    before_redirect=None
    large_gate=None
    large_partial=None
    large_completed=None
    def log_message(self,*_):pass
    def do_GET(self):
        p=urlsplit(self.path).path
        self.hits.append(p)
        # Browser never directly fetches this host; the native relay uses only pinned HTTP.
        host=self.headers.get('Host');assert host in [x+':8403' for x in [ORIGIN,*EDGES]],self.headers
        self.host_hits.append((host,p))
        assert not self.headers.get('Cookie') and not self.headers.get('Authorization') and not self.headers.get('Origin')
        def location(target):
            self.send_response(302);self.send_header('Location',target);self.send_header('Content-Length','0');self.end_headers()
        if host==ORIGIN+':8403' and p=='/channel/cdn-live.m3u8':
            # Test-only concurrent owner update during an ongoing CGI request.
            callback=type(self).before_redirect;type(self).before_redirect=None
            if callback:callback()
            location('http://'+EDGES[type(self).cdn]+':8403/edge/a/entry?private=SYNTHETIC_REDIRECT_SECRET');return
        if host==ORIGIN+':8403' and p=='/channel/cdn-live.ts':
            location('http://'+EDGES[type(self).cdn]+':8403/edge/a/ts-entry');return
        if host!=ORIGIN+':8403' and p=='/edge/a/ts-entry':
            location('../channel/live.ts');return
        if host==ORIGIN+':8403' and p=='/channel/cdn-loop.m3u8':
            location('./cdn-loop.m3u8');return
        if host==ORIGIN+':8403' and (p=='/channel/cdn-limit.m3u8' or re.fullmatch(r'/channel/hop-\d+\.m3u8',p)):
            n=int(re.search(r'hop-(\d+)',p).group(1))+1 if 'hop-' in p else 1
            location('/channel/hop-'+str(n)+'.m3u8');return
        if host==ORIGIN+':8403' and p=='/channel/cdn-slow.m3u8':
            location('http://'+EDGES[0]+':8403/edge/slow');return
        if host!=ORIGIN+':8403' and p!='/edge/channel/live.ts':
            assert p.startswith('/edge/'),p
            edge=(EDGES.index(host.split(':')[0])+1)%len(EDGES)
            if p=='/edge/slow':
                time.sleep(16);return
            if p=='/edge/a/entry':
                assert urlsplit(self.path).query=='private=SYNTHETIC_REDIRECT_SECRET'
                location('../channel/cdn-live.m3u8?private=SYNTHETIC_REDIRECT_SECRET');return
            if p=='/edge/channel/cdn-live.m3u8':
                assert urlsplit(self.path).query=='private=SYNTHETIC_REDIRECT_SECRET'
                data=('#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=2000000\nhttp://'+EDGES[edge]+':8403/edge/media/alias?private=SYNTHETIC_REDIRECT_SECRET\n').encode()
            elif p=='/edge/media/alias':
                assert urlsplit(self.path).query=='private=SYNTHETIC_REDIRECT_SECRET'
                location('//'+EDGES[edge]+':8403/edge/channel/cdn-media.m3u8?private=SYNTHETIC_REDIRECT_SECRET');return
            elif p=='/edge/channel/cdn-media.m3u8':
                assert urlsplit(self.path).query=='private=SYNTHETIC_REDIRECT_SECRET'
                text=(self.server.media/'signal.m3u8').read_text()
                text=re.sub(r'^hls-(\d{3})\.ts$',lambda m:'../channel/segment-'+m[1]+'?private=SYNTHETIC_REDIRECT_SECRET',text,flags=re.M)
                # Replicate the observed Jiangsu operator manifest structure:
                # CRLF + media EXTINF duration with no mandatory empty-title
                # comma. No actual broadcaster URLs or media are used.
                text=re.sub(r'^(#EXTINF:[0-9.]+),[^\r\n]*$',r'\1',text,flags=re.M)
                assert re.search(r'^#EXTINF:[0-9.]+$',text,re.M)
                data=text.replace('\n','\r\n').encode()
            elif re.fullmatch(r'/edge/channel/segment-\d{3}',p):
                assert urlsplit(self.path).query=='private=SYNTHETIC_REDIRECT_SECRET'
                location('./hls-'+p.rsplit('-',1)[1]+'.ts?private=SYNTHETIC_REDIRECT_SECRET');return
            elif re.fullmatch(r'/edge/channel/hls-\d{3}\.ts',p):
                data=(self.server.media/p.rsplit('/',1)[1]).read_bytes()
            else:self.send_error(404);return
            self.send_response(200);self.send_header('Content-Type','application/vnd.apple.mpegurl' if p.endswith('.m3u8') else 'video/mp2t');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
        if p in ('/channel/live.ts','/edge/channel/live.ts'):
            self.send_response(200);self.send_header('Content-Type','video/mp2t');self.end_headers()
            proc=sp.Popen(['ffmpeg','-hide_banner','-loglevel','error','-re','-stream_loop','-1','-i',str(self.server.media/'signal.ts'),'-an','-c','copy','-f','mpegts','pipe:1'],stdout=sp.PIPE,stderr=sp.DEVNULL)
            try:
                while True:
                    d=proc.stdout.read(188*64)
                    if not d:break
                    self.wfile.write(d);self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError,OSError):pass
            finally:
                proc.terminate()
                try:proc.wait(timeout=3)
                except sp.TimeoutExpired:proc.kill();proc.wait()
            return
        if p=='/channel/index.m3u8':data=b'#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=2000000\nmedia.m3u8\n'
        elif p in ('/channel/media.m3u8','/channel/media2.m3u8'):data=(self.server.media/'signal.m3u8').read_bytes()
        elif p=='/channel/large-index.m3u8':
            # Real carrier shape: 3 x 10-second MPEG-TS, missing EXTINF comma.
            data=('#EXTM3U\r\n#EXT-X-VERSION:4\r\n#EXT-X-TARGETDURATION:10\r\n#EXT-X-MEDIA-SEQUENCE:0\r\n'+''.join(f'#EXTINF:10\r\nlarge-{n:03d}.ts\r\n' for n in range(3))).encode()
        elif re.fullmatch(r'/channel/large-\d{3}\.ts',p):
            data=(self.server.media/p.rsplit('/',1)[1]).read_bytes()
        elif p=='/channel/oversize-index.m3u8':
            data=b'#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\noversize.ts\n#EXT-X-ENDLIST\n'
        elif p=='/channel/oversize.ts':
            # Reject solely on a truthful-to-test-bound header; do not
            # generate or transfer an oversized synthetic media body.
            self.send_response(200);self.send_header('Content-Type','video/mpeg');self.send_header('Content-Length',str(33554433));self.end_headers();return
        elif p=='/channel/boundary-index.m3u8':
            data=b'#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=2000000\nmedia.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=1800000\nmedia2.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=1600000\nredirect.m3u8\n'
        elif p=='/channel/sliding-index.m3u8':
            data=b'#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=2000000\nsliding-media.m3u8\n'
        elif p=='/channel/sliding-media.m3u8':
            # Original synthetic continuous PTS segments; simulate a real rolling
            # window without ENDLIST. Same relative path scope as production.
            cls=type(self)
            if cls.live_started is None:cls.live_started=time.monotonic()
            seq=min(84,int((time.monotonic()-cls.live_started)/2))
            cls.live_sequences.append(seq)
            data=('#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:2\n#EXT-X-MEDIA-SEQUENCE:'+str(seq)+'\n'+''.join(f'#EXTINF:2.000,\nlive-hls-{n:03d}.ts\n' for n in range(seq,seq+4))).encode()
        elif p=='/channel/redirect.m3u8':
            self.send_response(302);self.send_header('Location','http://169.254.169.254/latest/meta-data/');self.send_header('Content-Length','0');self.end_headers();return
        elif p=='/channel/cross.m3u8':data=b'#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\nhttp://127.0.0.1:8403/channel/hls-000.ts\n'
        elif p=='/channel/escape.m3u8':data=b'#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\n../../hls-000.ts\n'
        elif re.fullmatch(r'/channel/(?:live-)?hls-\d{3}\.ts',p):data=(self.server.media/p.rsplit('/',1)[1]).read_bytes()
        else:self.send_error(404);return
        self.send_response(200);self.send_header('Content-Type','application/vnd.apple.mpegurl' if p.endswith('.m3u8') else 'video/mp2t')
        self.send_header('Content-Length',str(len(data)));self.end_headers()
        try:
            cls=type(self)
            if p.startswith('/channel/large-') and p.endswith('.ts') and cls.large_gate is not None:
                # Deliver ~2.4 seconds of a 10s valid TS, then hold the tail.
                # Small keepalive data prevents upstream low-speed timeout.
                gate=cls.large_gate;partial=cls.large_partial;completed=cls.large_completed
                offset=188*(4*1024*1024//188)
                self.wfile.write(data[:offset]);self.wfile.flush();partial.set()
                deadline=time.monotonic()+20
                while not gate.wait(.2) and time.monotonic()<deadline:
                    end=min(offset+188*8,len(data))
                    self.wfile.write(data[offset:end]);self.wfile.flush();offset=end
                self.wfile.write(data[offset:]);completed.set()
            else:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass # browser channel switch / close
def setup(w,root,qemu,mixed=False):
    env=B.fixture(w,root,qemu)
    B.install_native_lan(w)
    # Token clock control exists ONLY in this private fixture copy. Production
    # code retains its real os.time(), 120s idle, and 7200s absolute cap.
    B.write(w/'token-clock','')
    script=(w/'browser.lua').read_text()
    marker='local function ott_now() return os.time() end'
    assert marker in script
    script=script.replace(marker,'local function ott_now() local f=assert(io.open("'+str(w/'token-clock')+'","r"));local x=f:read("*a");f:close();return tonumber(x) or os.time() end')
    B.write(w/'browser.lua',script)
    if mixed:
        raw='#EXTM3U\n#EXTINF:-1 group-title="未审批",未审批 HTTP 行\nhttp://unapproved.example.net/channel/index.m3u8\n'
        B.write(w/'playlist/preset-jsyd.json',json.dumps({'id':'jsyd','raw':raw,'token':'a'*64,'auto':False},ensure_ascii=False),0o600)
    B.write(w/'wan.json',json.dumps({'up':True,'l3_device':'pppoe-wan'}))
    B.write(w/'bin/ubus','#!/bin/sh\ncase "$*" in "call network.interface.lan status") cat '+B.esc(w/'lan.json')+';; "call network.interface.wan status") cat '+B.esc(w/'wan.json')+';; *) exit 2;; esac\n',0o755)
    B.write(w/'bin/ip','#!/bin/sh\n[ "$1 $2 $3" = "-4 route get" ] || exit 2\ncase "$4" in 93.184.216.34) echo "$4 dev pppoe-wan src 93.184.216.40";; 93.184.216.35) echo "$4 dev br-lan src 192.168.1.1";; *) printf "%s dev %s src 127.0.0.1\\n" "$4" "$(cat '+B.esc(w/'route-device')+')";; esac\n',0o755)
    B.write(w/'dns-public','93.184.216.34\n');B.write(w/'edge-dns','93.184.216.34\n')
    B.write(w/'bin/dig','#!/bin/sh\ncase "$1" in @*) [ "$5" != A ] || echo "$1" | cut -c2-; exit 0;; esac\ncase "$5" in ott.example.net) cat '+B.esc(w/'dns-public')+';; edge1.example.net|edge2.example.net|edge3.example.net) cat '+B.esc(w/'edge-dns')+';; private.example.net) printf "93.184.216.34\\n169.254.169.254\\n";; routebad.example.net) echo 93.184.216.35;; *) exit 2;; esac\n',0o755)
    # curl fixture intercepts only the pinned synthetic origin. It preserves
    # all security flags and request URL, verifies WAN bind, then maps exactly
    # one fake public address to local test port; any mismatch cannot escape.
    wrapper='''#!/usr/bin/python3
import os,sys,pathlib
a=sys.argv[1:]
if '--resolve' not in a:
    if not a[-1].startswith('http://127.0.0.1:8402/'):sys.exit(93)
else:
    i=a.index('--resolve');j=a.index('--interface')
    host=a[i+1].split(':')[0]
    assert host in ('ott.example.net','edge1.example.net','edge2.example.net','edge3.example.net') and a[i+1]==host+':8403:93.184.216.34',a
    assert a[j+1]=='if!pppoe-wan',a
    assert a[-1].startswith('http://'+host+':8403/'+('channel/' if host=='ott.example.net' else 'edge/')),a
    assert ('--max-redirs' in a and a[a.index('--max-redirs')+1]=='0' and '--location' not in a and '--noproxy' in a and a[a.index('--noproxy')+1]=='*' and '--request' in a and a[a.index('--request')+1]=='GET'),a
    with open(LOG,'a') as f:f.write(a[-1].split('?')[0]+'\n')
    a[i+1]=host+':8403:127.0.0.1'
    del a[j:j+2]
os.execv('/usr/bin/curl',['curl']+a)
'''.replace('LOG',repr(str(w/'origin-requests.log'))).replace("+'\n')","+'\\n')")
    B.write(w/'bin/curl',wrapper,0o755)
    # Real native channel library import (admin RPC), then explicit TV
    # preview/commit from the same saved source. No media/DNS fetch at import.
    manager=(P.parents[1]/'ponwrt-iptv-ui/root/usr/libexec/ponwrt-iptv-playlist.lua').read_text()
    manager=manager.replace('local dir="/etc/ponwrt-iptv-playlist"',f'local dir="{w}/playlist"').replace('s.uid==0',f's.uid=={os.getuid()}').replace('st.uid==0',f'st.uid=={os.getuid()}').replace('f.uid==0',f'f.uid=={os.getuid()}').replace('/usr/libexec/rpcd/ponwrt.iptv',str(w/'bin/iptv-status'))
    B.write(w/'playlist-manager.lua',manager)
    data={'m3u':RAW+B.M3U.split('\n',1)[1],'ubus_rpc_session':'a'*32}
    saved=sp.run([qemu,'-L',root,root/'usr/bin/lua5.1',w/'playlist-manager.lua','save'],env=env,input=json.dumps(data),check=True,capture_output=True,text=True)
    assert json.loads(saved.stdout)['ok'],saved.stdout
    def admin(method,params):
        out=sp.run([qemu,'-L',root,root/'usr/bin/lua5.1',w/'browser.lua','rpc',method],env=env,input=json.dumps({'ubus_rpc_session':'b'*32,**params}),check=True,capture_output=True,text=True)
        return json.loads(out.stdout)
    preview=admin('ott_preview',{'source':'personal'})
    assert preview['ok'] and preview['approvedCount']==len(ROWS) and len(preview['origins'])==3,preview
    assert 'EXPLICIT_SYNTHETIC_TEST' not in json.dumps(preview)
    assert not (w/'origin-requests.log').exists()
    assert not admin('ott_commit',{'token':'5'*64})['ok']
    result=admin('ott_commit',{'token':preview['approvalToken']});assert result['ok'] and result['count']==len(ROWS),result
    assert not (w/'origin-requests.log').exists()
    private=json.loads((w/'private/ott-approved.json').read_text());ids={x['name']:x['id'] for x in private['rows']}
    import hashlib
    assert all(x['fingerprint']==hashlib.sha256(x['url'].encode()).hexdigest() and x['owner']=='personal' and len(x['ownerToken'])==64 for x in private['rows'])
    assert len(ids)==len(ROWS) and (w/'private/ott-approved.json').stat().st_mode&0o777==0o600
    print('PASS actual ARM64 annotated M3U native import→explicit admin TV approval and private fingerprints; zero source fetch at import')
    return env,ids
def run(w,root,qemu,chrome,env,ids,manifest_compat_only=False,index_benchmark=False):
    B.generate_media(w)
    # A fully valid original H.264 test pattern with TS mux-rate padding,
    # similar to the real observed 10s / >8MiB carrier segment. No real TV
    # media, no external network, and no synthesized music/audio.
    B.run('ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc2=size=640x360:rate=25','-t','30','-an','-c:v','libx264','-threads','2','-preset','ultrafast','-profile:v','baseline','-pix_fmt','yuv420p','-g','250','-keyint_min','250','-sc_threshold','0','-f','segment','-segment_time','10','-segment_format','mpegts','-segment_format_options','muxrate=14000000','-reset_timestamps','0',w/'media/large-%03d.ts')
    assert len(list((w/'media').glob('large-*.ts')))==3
    assert all(8388608<p.stat().st_size<33554432 for p in (w/'media').glob('large-*.ts'))
    # 180 seconds of continuous-PTS H.264 no-audio synthetic media, cut at
    # the original keyframes. The server reveals only a sliding 4-segment window.
    B.run('ffmpeg','-hide_banner','-loglevel','error','-stream_loop','14','-i',w/'media/signal.ts','-an','-c','copy','-f','hls','-hls_time','2','-hls_list_size','0','-hls_segment_filename',w/'media/live-hls-%03d.ts',w/'media/sliding-full.m3u8')
    assert len(list((w/'media').glob('live-hls-*.ts')))>=88
    origin=B.server(Origin,8403,w/'media')
    log=(w/'uhttpd.log').open('wb')
    cmd=[qemu,'-L',root,root/'usr/sbin/uhttpd','-f','-c','/dev/null','-s','127.0.0.1:8443','-C',w/'private/tls/leaf.pem','-K',w/'private/tls/key.pem','-h',w/'www','-S','-D','-R','-I','index.html','-x','/cgi-bin','-n','6','-W','2','-N','16','-t','15','-T','15','-k','5','-A','10']
    proc=sp.Popen(list(map(str,cmd)),env=env,stdout=log,stderr=log)
    try:
      base=['curl','-q','--noproxy','*','--cacert',str(w/'ca.pem'),'--resolve',HOST+':8443:127.0.0.1','-sS','-i']
      def curl(path,*extra):return sp.run([*base,*extra,'https://'+HOST+':8443/cgi-bin/tv-api'+path],check=True,capture_output=True).stdout
      for _ in range(80):
        if proc.poll() is not None:raise RuntimeError((w/'uhttpd.log').read_text())
        try:
            channels=curl('/channels')
            if b'200 OK' in channels:break
        except sp.CalledProcessError:pass
        time.sleep(.2)
      else:raise AssertionError('Native HTTPS not ready')
      assert b'ott-hls' in channels and b'ott-ts' in channels and b'EXPLICIT_SYNTHETIC_TEST' not in channels and b'ott.example.net' not in channels and b'unapproved.example.net' not in channels and '未审批 HTTP 行'.encode() not in channels
      assert not Origin.hits
      # Native module is actually used; reject root, bridge/VLAN and corrupt
      # module cases without invoking the previously working legacy CLI.
      for field,bad,good in [('native-uid','1000','0'),('native-member','pon0','lan1'),('native-vlan','1','0')]:
       B.write(w/field,bad)
       assert b'403 Forbidden' in curl('/channels'),field
       B.write(w/field,good)
       assert b'200 OK' in curl('/channels'),field
      native=w/'native-lan.lua';module_before=native.read_text()
      native.chmod(0o666)
      assert b'403 Forbidden' in curl('/channels')
      B.write(native,'return error("broken native module")',0o644)
      assert b'403 Forbidden' in curl('/channels')
      B.write(native,module_before,0o644)
      assert b'200 OK' in curl('/channels')
      assert not (w/'native-fallback.log').exists(),'Existing invalid native proof must not fall back'
      print('PASS actual shared ARM64 LAN proof in CGI; root, PON bridge, VLAN, module mode and load failure denied without fallback')
      cachefile=w/'runtime/ott-eligible.json'
      assert cachefile.is_file() and cachefile.stat().st_mode&0o777==0o600 and cachefile.stat().st_nlink==1
      index=json.loads(cachefile.read_text())
      assert index['schema']=='ott-eligible-v1-r11' and len(index['eligible'])==len(ROWS) and set(index['owners'])=={'personal'}
      # An independent CGI must use the existing root-private index without
      # republishing it. Warm/cold timing includes actual native HTTPS, guard,
      # source lookup, local origin and manifest registry (not a Lua-only mock).
      ident=(cachefile.stat().st_ino,cachefile.stat().st_mtime_ns)
      assert b'200 OK' in curl('/channels')
      assert (cachefile.stat().st_ino,cachefile.stat().st_mtime_ns)==ident
      if index_benchmark:
        import statistics
        route='/ott-manifest?id='+ids['原始 HTTP HLS']
        cold=[];warm=[]
        for _ in range(4):
            cachefile.unlink()
            start=time.perf_counter();assert b'200 OK' in curl(route);cold.append((time.perf_counter()-start)*1000)
            ident=(cachefile.stat().st_ino,cachefile.stat().st_mtime_ns)
            start=time.perf_counter();assert b'200 OK' in curl(route);warm.append((time.perf_counter()-start)*1000)
            assert (cachefile.stat().st_ino,cachefile.stat().st_mtime_ns)==ident
        print('ARM64 HTTPS 210 approved rows root manifest cold ms', [round(v,1) for v in cold], 'warm ms', [round(v,1) for v in warm], 'median',round(statistics.median(cold),1),round(statistics.median(warm),1))
      # A non-private cache must be ignored and atomically replaced. Invalid
      # schema cannot grant access; a concurrent refresh while warm is tested
      # below via the old token and in-flight redirect regression.
      cachefile.chmod(0o644)
      assert b'200 OK' in curl('/channels') and cachefile.stat().st_mode&0o777==0o600
      damaged=json.loads(cachefile.read_text());damaged['schema']='untrusted'
      B.write(cachefile,json.dumps(damaged),0o600)
      assert b'200 OK' in curl('/channels') and json.loads(cachefile.read_text())['schema']=='ott-eligible-v1-r11'
      # Concurrent cold readers can both rebuild, but publish only one fully
      # written private file; neither reader can admit a nonapproved channel.
      cachefile.unlink()
      with ThreadPoolExecutor(max_workers=2) as pool:
        both=list(pool.map(curl,['/channels','/channels']))
      assert all(b'200 OK' in r and b'unapproved.example.net' not in r for r in both)
      assert cachefile.stat().st_mode&0o777==0o600 and json.loads(cachefile.read_text())['schema']=='ott-eligible-v1-r11'
      print('PASS cross-CGI verified private index reuse, corrupt/mode fallback and concurrent atomic cold rebuild')
      for name in ('拒绝重定向','拒绝私网分片','拒绝非法路径','拒绝私网 DNS','拒绝管理路径'):
        before=len(Origin.hits)
        result=curl('/ott-manifest?id='+ids[name]);assert b'403 Forbidden' in result,(name,result)
        if name in ('拒绝私网 DNS','拒绝管理路径'):assert len(Origin.hits)==before
        else:assert len(Origin.hits)==before+1
      assert '/channel/target.m3u8' not in Origin.hits
      for q in ('/ott-stream?id=ott-'+'f'*24,'/ott-stream?url=http://127.0.0.1/ubus','/ott-resource?key='+'a'*64+'&n=1'):
        before=len(Origin.hits);assert b'403 Forbidden' in curl(q);assert len(Origin.hits)==before
      result=curl('/ott-manifest?id='+ids['原始 HTTP HLS'])
      assert b'200 OK' in result and b'EXPLICIT_SYNTHETIC_TEST' not in result and b'ott.example.net' not in result,result[:400]
      variant=re.search(rb'/cgi-bin/tv-api(/ott-resource\?key=([0-9a-f]{64})&n=1)',result)
      assert variant
      # Valid token must not fetch if DNS now rebinds after initial request.
      B.write(w/'dns-public','127.0.0.1\n');before=len(Origin.hits)
      assert b'403 Forbidden' in curl(variant[1].decode());assert len(Origin.hits)==before
      B.write(w/'dns-public','93.184.216.34\n')
      media=curl(variant[1].decode());assert b'200 OK' in media,media[:300]
      seg=re.search(rb'/cgi-bin/tv-api(/ott-resource\?key=([0-9a-f]{64})&n=1)',media);assert seg
      segment=curl(seg[1].decode());assert b'200 OK' in segment and segment.split(b'\r\n\r\n',1)[1][0]==71
      # Expiry and changed source approval invalidate opaque resources.
      tokenfile=w/'runtime/ott-manifests-v2'/f'{seg[2].decode()}.json'
      t=json.loads(tokenfile.read_text())
      B.write(w/'token-clock',str(t['items'][0]['expires']))
      before=len(Origin.hits);assert b'403 Forbidden' in curl(seg[1].decode());assert len(Origin.hits)==before
      B.write(w/'token-clock','')
      approved=w/'private/ott-approved.json';old=approved.read_text();obj=json.loads(old);obj['rev']='c'*64;B.write(approved,json.dumps(obj),0o600)
      assert b'403 Forbidden' in curl(variant[1].decode());assert len(Origin.hits)==before
      B.write(approved,old,0o600)
      assert b'200 OK' in curl('/ott-manifest?id='+ids['原始 HTTP HLS'])
      source_path=w/'playlist/channels.json';source_before=source_path.read_text();edited=json.loads(source_before)
      exact='http://'+ORIGIN+':8403/channel/index.m3u8?opaque=EXPLICIT_SYNTHETIC_TEST'
      # Preserve the owner token and replace only the original source URL.
      edited['raw']=edited['raw'].replace(exact,exact+'&revoked=1')
      B.write(w/'playlist/channels.changed',json.dumps(edited,ensure_ascii=False),0o600)
      os.replace(w/'playlist/channels.changed',source_path)
      before=len(Origin.hits)
      try:
        assert b'403 Forbidden' in curl('/ott-manifest?id='+ids['原始 HTTP HLS'])
        assert b'403 Forbidden' in curl(variant[1].decode())
        assert len(Origin.hits)==before
        changed=json.loads(cachefile.read_text());assert ids['原始 HTTP HLS'] not in changed['eligible']
      finally:
        B.write(w/'playlist/channels.reset',source_before,0o600)
        os.replace(w/'playlist/channels.reset',source_path)
      assert b'200 OK' in curl('/ott-manifest?id='+ids['原始 HTTP HLS'])
      print('PASS cached root and previously minted token revoked by exact owner byte change with unchanged generation')
      print('PASS actual ARM64 native HTTP→HTTPS: whitelist, unapproved redirects denied, private/invalid URI/DNS/WAN route rejection, DNS rebind, token expiration/approval revision, actual TS segment')
      def clock(n=None):
        B.write(w/'token-clock.next','' if n is None else str(n));os.replace(w/'token-clock.next',w/'token-clock')
      def links(result):
        return [(x[0].decode(),x[1].decode(),int(x[2])) for x in re.findall(rb'/cgi-bin/tv-api(/ott-resource\?key=([a-f0-9]{64})&n=([0-9]+))',result)]
      def record(key):return json.loads((w/'runtime/ott-manifests-v2'/f'{key}.json').read_text())
      large=curl('/ott-manifest?id='+ids['合成高码率长分片'])
      segments=links(large);assert len(segments)==3 and b'#EXTINF:10,\n' in large
      first=curl(segments[0][0]);assert b'200 OK' in first
      body=first.split(b'\r\n\r\n',1)[1];assert len(body)>8388608 and body==(w/'media/large-000.ts').read_bytes()
      oversized=links(curl('/ott-manifest?id='+ids['合成超限分片']))[0]
      denied=curl(oversized[0]);assert b'403 Forbidden' in denied and b'segment_size' in denied,denied[:512]
      print('PASS actual ARM64 exact valid MPEG-TS high-bitrate segment bytes',len(body),'; 32MiB+1 header rejected')

      def expired(path):
        hits=len(Origin.hits);assert b'403 Forbidden' in curl(path);assert len(Origin.hits)==hits
      # Exact native per-index idle lease, sibling independence and genuine
      # simultaneous renewals through two native CGI children.
      t0=int(time.time())
      clock(t0)
      variant_links=links(curl('/ott-manifest?id='+ids['授权时间边界']))
      assert len(variant_links)==3 and [x[2] for x in variant_links]==[1,2,3]
      master_key=variant_links[0][1];initial=record(master_key)
      assert initial['issued']==t0 and [x['expires'] for x in initial['items']]==[t0+120]*3
      clock(t0+30)
      neg=curl(variant_links[2][0]);assert b'403 Forbidden' in neg
      assert record(master_key)==initial and '/channel/target.m3u8' not in Origin.hits # failed redirect cannot renew
      clock(t0+50)
      fresh=links(curl(variant_links[0][0]));assert fresh
      one=record(master_key);assert [x['expires'] for x in one['items']]==[t0+170,t0+120,t0+120]
      segkey=fresh[0][1];seginitial=record(segkey);assert seginitial['issued']==t0+50 and seginitial['expires']==t0+170
      clock(t0+90)
      with ThreadPoolExecutor(max_workers=2) as pool:
        simultaneous=list(pool.map(curl,[variant_links[0][0],variant_links[1][0]]))
      assert all(b'200 OK' in x for x in simultaneous),simultaneous
      post=record(master_key);assert [x['expires'] for x in post['items']]==[t0+210,t0+210,t0+120],[x['expires'] for x in post['items']]
      clock(t0+121) # cross original master expiry while playlist renewal remains valid
      expired(variant_links[2][0])
      assert b'200 OK' in curl(variant_links[0][0])
      post=record(master_key);assert [x['expires'] for x in post['items']]==[t0+241,t0+210,t0+120]
      assert b'200 OK' in curl(fresh[0][0]) and record(segkey)==seginitial # no segment touch
      clock(t0+170);expired(fresh[0][0]) # exact fixed segment deadline
      # Idle-expired playlist cannot be resurrected by requests.
      clock(t0+300);idle=links(curl('/ott-manifest?id='+ids['授权时间边界']))[0]
      clock(t0+420);expired(idle[0])
      # Model a long already-renewed playlist near its production 2h cap;
      # no 2h wall-clock sleep or weakened production thresholds.
      long0=t0+500;clock(long0)
      longv=links(curl('/ott-manifest?id='+ids['授权时间边界']))[0]
      longfile=w/'runtime/ott-manifests-v2'/f'{longv[1]}.json';longrecord=record(longv[1])
      longrecord['items'][0]['expires']=long0+7190;longrecord['expires']=long0+7190
      B.write(longfile,json.dumps(longrecord),0o600)
      clock(long0+7100);assert b'200 OK' in curl(longv[0]);maxed=record(longv[1])
      assert maxed['items'][0]['expires']==long0+7200 and maxed['items'][1]['expires']==long0+120
      clock(long0+7200);expired(longv[0])
      clock();print('PASS actual ARM64 playlist exact-index renewal, concurrent siblings, original 120s cross, fixed segment, failed redirect, idle and absolute 2h no resurrection')
      # This non-time-sensitive CDN/decode phase uses a stable synthetic
      # token clock after the independent expiry assertions above. The later
      # live-reload test advances its own clock. Production time is unchanged.
      clock(int(time.time()))
      cdn='/ott-manifest?id='+ids['动态 CDN 测试']
      # The approved output is unchanged; the source owner now drops the
      # selected URL (even with the same source token) between redirect hops.
      # Cached validated maps must never allow the next destination.
      owner_file=w/'playlist/channels.json';owner_original=owner_file.read_text()
      owner_new=json.loads(owner_original)
      source_lines=json.loads(owner_original)['raw'].splitlines()
      replacement=[]
      for line in source_lines:
        if line=='http://'+ORIGIN+':8403/channel/cdn-live.m3u8':
            assert replacement[-1].startswith('#EXTINF:');replacement.pop()
        else:replacement.append(line)
      owner_new['raw']='\n'.join(replacement)+'\n'
      def revoke_owner():
        B.write(w/'playlist/channels.next',json.dumps(owner_new,ensure_ascii=False),0o600)
        os.replace(w/'playlist/channels.next',owner_file)
      Origin.before_redirect=revoke_owner;before=len(Origin.host_hits)
      try:
        denied=curl(cdn);assert b'403 Forbidden' in denied and len(Origin.host_hits)==before+1,denied[:512]
      finally:
        B.write(w/'playlist/channels.restore',owner_original,0o600)
        os.replace(w/'playlist/channels.restore',owner_file)
      print('PASS in-flight owner bytes change with same token revokes cached lookup before second redirect hop')
      def edge_hits(n):return sum(x[0]==EDGES[n]+':8403' for x in Origin.host_hits)
      for n in (0,1,2):
        Origin.cdn=n;before=edge_hits(n)
        master=curl(cdn);assert b'200 OK' in master and b'SYNTHETIC_REDIRECT_SECRET' not in master and edge_hits(n)==before+2
        scoped=links(master)[0];t=record(scoped[1])
        assert t['schema']==2 and t['root']==t['requested'] and len(t['chain'])==3 and t['chain'][-1]==t['manifest']
        assert t['items'][0]['url'].startswith('http://'+EDGES[(n+1)%3]+':8403/') and t['items'][0]['ref']==t['items'][0]['url']
        clean_media=curl(scoped[0]);assert b'200 OK' in clean_media and b'SYNTHETIC_REDIRECT_SECRET' not in clean_media
        assert re.search(rb'^#EXTINF:[0-9.]+,\n/cgi-bin/tv-api/ott-resource\?',clean_media,re.M),clean_media
        child=links(clean_media)[0];ct=record(child[1]);assert ct['root']==t['root'] and ct['requested']==t['items'][0]['url'] and len(ct['chain'])==2
        segment_reply=curl(child[0]);assert b'200 OK' in segment_reply,segment_reply[:512]
      # DNS rebind to private destination rejected before contacting edge;
      # even already minted absolute child tokens revalidate DNS on use.
      Origin.cdn=0;before=sum(edge_hits(i) for i in range(3));B.write(w/'edge-dns','127.0.0.1\n')
      blocked=curl(cdn);assert b'403 Forbidden' in blocked and b'network_policy' in blocked and sum(edge_hits(i) for i in range(3))==before
      blocked=curl(child[0]);assert b'403 Forbidden' in blocked and b'network_policy' in blocked and sum(edge_hits(i) for i in range(3))==before
      B.write(w/'edge-dns','93.184.216.34\n')
      # Exact declared URL capability: any ref/url mismatch fails before I/O.
      recordfile=w/'runtime/ott-manifests-v2'/f'{child[1]}.json';saved=recordfile.read_text();bad=json.loads(saved);bad['items'][0]['url']='http://edge1.example.net:8403/edge/other.ts';B.write(recordfile,json.dumps(bad),0o600)
      before=len(Origin.hits);assert b'403 Forbidden' in curl(child[0]) and len(Origin.hits)==before
      B.write(recordfile,saved,0o600)
      for name,why,max_hits in [('拒绝跳转循环',b'redirect_limit',1),('拒绝超限跳转',b'redirect_limit',6),('拒绝超时跳转',b'upstream_timeout',2)]:
        before=len(Origin.hits);r=curl('/ott-manifest?id='+ids[name])
        # In the focused compatibility test, assert the timed-out transport
        # remains denied. Whole-second elapsed-time classification under
        # slower QEMU may be either unavailable or timeout; the full suite
        # still requires its original exact diagnostic.
        timed_compat=manifest_compat_only and why==b'upstream_timeout' and b'upstream_unavailable' in r
        assert b'403 Forbidden' in r and (why in r or timed_compat),(name,r)
        assert len(Origin.hits)-before==max_hits,(name,len(Origin.hits)-before)
      assert '/channel/hop-6.m3u8' not in Origin.hits
      assert not (w/'private/ott-redirects.json').exists() and not (w/'runtime/ott-redirect-pending.json').exists()
      print('PASS actual ARM64 transparent dynamic public CDN: 3 distinct origins; nested/absolute/relative/scheme-relative playlist & segment redirects, private rebind, exact ref binding, loop/hop limit/timeout; no CDN approval state')
      # Actual browser with independent trusted local TLS, no certificate exception.
      with sync_playwright() as pw:
        context=pw.chromium.launch_persistent_context(str(w/'profile'),executable_path=str(chrome),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--no-proxy-server','--host-resolver-rules=MAP tv.localhost 127.0.0.1','--autoplay-policy=no-user-gesture-required','--disable-quic','--disable-http2'],env={**os.environ,'HOME':str(w/'home')},viewport={'width':1440,'height':900},ignore_https_errors=False)
        page=context.pages[0];requests=[];errors=[];responses=[]
        page.on('request',lambda r:requests.append(r.url));page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('response',lambda r:responses.append((r.url,r.status)))
        page.goto('https://'+HOST+':8443/',wait_until='domcontentloaded');assert page.evaluate('isSecureContext')
        assert page.locator('#login-dialog').count()==0 and page.locator('#viewer-key').count()==0
        page.get_by_role('button',name='播放 原始 HTTP HLS',exact=True).wait_for(timeout=20000)
        # The exact metadata-rich local HTTP file uses approved opaque IDs;
        # unapproved raw HTTP remains a local UI hint, not a network request.
        before=len(Origin.hits)
        local=RAW+'#EXTINF:-1,未批准本地频道\nhttp://unapproved.example.net/channel/other.m3u8\n'
        page.locator('#file').set_input_files({'name':'synthetic-annotated.m3u','mimeType':'audio/x-mpegurl','buffer':local.encode()})
        page.locator('#import-dialog').wait_for(state='visible')
        assert str(len(ROWS))+' 个已批准 OTT' in page.locator('#import-summary').inner_text()
        assert page.locator('#import-unapproved').is_visible() and page.locator('#import-unapproved-count').inner_text()=='1'
        assert len(Origin.hits)==before
        page.locator('#confirm-import').click();assert page.locator('.channel-tile').count()==len(ROWS)
        print('PASS actual browser imports metadata-rich approved HTTP M3U directly, unapproved HTTP never fetched')
        # Every different CDN target plays directly, with no new admin approval.
        page.wait_for_timeout(600)
        for n in (0,2):
          Origin.cdn=n
          page.get_by_role('button',name='播放 动态 CDN 测试',exact=True).click()
          B.wait_js(page,"document.querySelector('video').currentTime > .5 && document.querySelector('video').videoWidth===640 && document.querySelector('#playback-state').textContent==='直播中'",timeout=40000)
          page.screenshot(path=str(w/('ott-cdn-'+str(n)+'.png')))
          assert '审核' not in page.locator('#screen-action').inner_text()
          assert all(u.startswith('https://'+HOST+':8443/') or u.startswith('blob:') for u in requests),requests
        Origin.cdn=1
        page.get_by_role('button',name='播放 动态 CDN 直播 TS',exact=True).click()
        B.wait_js(page,"document.querySelector('video').currentTime > .5 && document.querySelector('video').videoWidth===640 && document.querySelector('#playback-state').textContent==='直播中'",timeout=40000)
        assert any(h==EDGES[1]+':8403' and p=='/edge/channel/live.ts' for h,p in Origin.host_hits)
        page.screenshot(path=str(w/'ott-cdn-ts.png'))
        print('PASS actual Chromium decoded redirected carrier-style comma-less CRLF HLS and root TS across varying public CDN origins, without destination approval')
        for name in ('原始 HTTP TS','原始 HTTP HLS'):
            page.get_by_role('button',name='播放 '+name,exact=True).wait_for(timeout=15000)
            page.get_by_role('button',name='播放 '+name,exact=True).click()
            B.wait_js(page,"document.querySelector('video').currentTime > .5 && document.querySelector('video').videoWidth===640 && document.querySelector('#playback-state').textContent==='直播中'",timeout=40000)
            page.screenshot(path=str(w/('ott-ts.png' if name.endswith('TS') else 'ott-hls.png')))
            print('PASS actual browser',name,'through credentialless trusted-LAN HTTPS; time',page.evaluate("document.querySelector('video').currentTime"))
        Origin.large_gate=threading.Event();Origin.large_partial=threading.Event();Origin.large_completed=threading.Event()
        started=time.monotonic()
        try:
            page.get_by_role('button',name='播放 合成高码率长分片',exact=True).click()
            B.wait_js(page,"document.querySelector('video').currentTime > .5 && document.querySelector('video').videoWidth===640 && document.querySelector('#playback-state').textContent==='直播中'",timeout=16000)
            assert Origin.large_partial.is_set() and not Origin.large_completed.is_set(),'First picture must decode before full 10s segment arrives'
            print('PASS progressive first picture before full 10s segment download, elapsed',round(time.monotonic()-started,2),'s (synthetic throttling)')
        finally:
            Origin.large_gate.set();Origin.large_gate=None
        assert any(p.startswith('/channel/large-') and p.endswith('.ts') for p in Origin.hits)
        page.screenshot(path=str(w/'ott-high-bitrate-segment.png'))
        print('PASS actual Chromium 3x10s >8MiB HLS segment playback through ARM64 OTT HTTPS')
        # Progressive HLS switches to Fetch (not just XHR). Verify that the
        # actual native reason header still reaches the current viewer.
        page.get_by_role('button',name='播放 合成超限分片',exact=True).click()
        B.wait_js(page,"document.querySelector('#screen-desc').textContent.includes('32 MiB') && !document.querySelector('#placeholder').hidden && !document.querySelector('#screen-action').hidden",timeout=20000)
        assert page.locator('#now-name').inner_text()=='合成超限分片'
        print('PASS progressive Fetch 403 exposes the native segment_size diagnosis and retry')
        if manifest_compat_only:
            assert all(u.startswith('https://'+HOST+':8443/') or u.startswith('blob:') for u in requests),requests
            assert not errors,errors
            page.wait_for_function("document.querySelector('script[src*=\"app.js?v=10\"]')!==null")
            context.close()
            print('PASS focused carrier EXTINF compatibility and ordinary TS/HLS browser playback; no actual media contacted')
            return
        # True browser HLS live reload, not manually requesting a static
        # manifest twice. Require two distinct refreshed media sequences and
        # real segment retrieval from newly minted manifest-bound opaque keys.
        # Close the previous finite VOD playback/session before beginning the
        # long live fixture so its aborted CGI slots cannot skew timing.
        page.reload(wait_until='domcontentloaded')
        page.get_by_role('button',name='播放 原始 HTTP HLS 滚动直播',exact=True).wait_for(timeout=20000)
        page.wait_for_timeout(600)
        start_requests=len(requests)
        livebase=int(time.time());clock(livebase)
        page.get_by_role('button',name='播放 原始 HTTP HLS 滚动直播',exact=True).click()
        try:B.wait_js(page,"document.querySelector('video').currentTime > .5 && document.querySelector('video').videoWidth===640 && document.querySelector('#playback-state').textContent==='直播中'",timeout=40000)
        except AssertionError:
            print('Live debugging responses',responses[-20:],'sequences',Origin.live_sequences,'origin tail',Origin.hits[-20:]);raise
        started=page.evaluate("document.querySelector('video').currentTime")
        observed_keys={}
        def refreshed_keys():
            # Keep proof already observed before normal expiry cleanup removes
            # old files from the private registry.
            keys=observed_keys
            for url in requests[start_requests:]:
                parsed=urlsplit(url)
                m=re.fullmatch(r'key=([0-9a-f]{64})&n=([0-9]+)',parsed.query)
                if not m or not parsed.path.endswith('/ott-resource'):continue
                f=w/'runtime/ott-manifests-v2'/f'{m[1]}.json'
                try:t=json.loads(f.read_text())
                except FileNotFoundError:continue # normal native registry cleanup
                idx=int(m[2])-1
                if t['channel']==ids['原始 HTTP HLS 滚动直播'] and idx<len(t['items']) and t['items'][idx]['kind']=='segment' and '/live-hls-' in t['items'][idx]['url']:keys[m[1]]=t['issued']
            return keys
        deadline=time.monotonic()+60;clockstep=0
        while time.monotonic()<deadline:
            page.wait_for_timeout(250)
            current=page.evaluate("document.querySelector('video').currentTime")
            playing=page.evaluate("document.querySelector('#playback-state').textContent==='直播中' && document.querySelector('video').videoWidth===640")
            fresh_count=len(refreshed_keys())
            # Advance test-layer token time only after the actual browser used
            # new segment tokens. By the fourth refresh we cross the original
            # 120s master lifetime, using real authenticated network requests.
            if clockstep<3 and any(v==livebase+50*clockstep for v in observed_keys.values()):
                clockstep+=1;clock(livebase+50*clockstep)
            if len(set(Origin.live_sequences))>=4 and fresh_count>=4 and any(v>=livebase+150 for v in observed_keys.values()) and current>=started+1.5 and playing and clockstep==3:break
        else:raise AssertionError({'live_sequences':Origin.live_sequences,'fresh_media_keys':len(refreshed_keys()),'start':started,'current':current,'playing':playing,'origin_tail':Origin.hits[-20:]})
        assert Origin.hits.count('/channel/sliding-index.m3u8')>=1
        assert Origin.hits.count('/channel/sliding-media.m3u8')>=4
        assert len(set(x for x in Origin.hits if '/live-hls-' in x))>=3
        page.screenshot(path=str(w/'ott-hls-sliding-refresh.png'))
        print('PASS actual native nested live HLS + Chromium crosses original 120s: distinct media sequences',sorted(set(Origin.live_sequences)), 'fresh segment-manifest tokens',len(refreshed_keys()), 'playback seconds',round(started,3),'→',round(current,3))
        # Actual expiry causes the existing explicit retry to regenerate only
        # this channel's already approved master (no alternate URL or grants).
        master_url='https://'+HOST+':8443/cgi-bin/tv-api/ott-manifest?id='+ids['原始 HTTP HLS 滚动直播']
        masters=requests.count(master_url);assert masters>=1
        # Observable MSE is preferred for administrator-approved OTT, even
        # when modern Chromium also reports native HLS support. Rejecting one
        # protected segment may precede the live variant reload, so attest
        # the exact server-minted resource kind before advancing the clock.
        assert page.evaluate("window.Hls.isSupported() && document.querySelector('video').currentSrc.startsWith('blob:')")
        resource_urls={}
        for f in (w/'runtime/ott-manifests-v2').glob('*.json'):
            try:t=json.loads(f.read_text())
            except FileNotFoundError:continue # native registry cleanup racing snapshot
            if t['channel']!=ids['原始 HTTP HLS 滚动直播']:continue
            for i,item in enumerate(t['items'],1):
                resource_urls['https://'+HOST+':8443/cgi-bin/tv-api/ott-resource?key='+f.stem+'&n='+str(i)]=item['kind']
        assert {'playlist','segment'}<=set(resource_urls.values()),'No actual live playlist/segment tokens'
        response_start=len(responses);clock(livebase+7200)
        try:
            B.wait_js(page,"document.querySelector('#screen-desc').textContent.includes('直播资源访问已被拒绝或到期') && !document.querySelector('#placeholder').hidden && !document.querySelector('#screen-action').hidden",timeout=45000)
        except AssertionError:
            print('Expiry debugging responses',responses[response_start:],'origin tail',Origin.hits[-20:]);raise
        denied=[resource_urls[url] for url,status in responses[response_start:] if status==403 and url in resource_urls]
        assert denied,responses[response_start:]
        page.locator('#screen-action').filter(has_text='重试').wait_for(state='visible',timeout=1000)
        print('PASS actual expired opaque resource HTTP 403 surfaced explicit retry, kind:',denied)
        assert page.locator('#now-name').inner_text()=='原始 HTTP HLS 滚动直播'
        # A viewer reads the explanation before retrying. Let canceled native
        # CGI slots drain in this slower emulation; no production timer change.
        page.wait_for_timeout(1800)
        retry_start=len(requests)
        page.locator('#screen-action').click()
        B.wait_js(page,"document.querySelector('video').currentTime > .5 && document.querySelector('video').videoWidth===640 && document.querySelector('#playback-state').textContent==='直播中'",timeout=40000)
        # HLS.js may request the master twice on attach; only this exact ID,
        # a small bounded batch, and renewed real decoded frames are permitted.
        retry_masters=[u for u in requests[retry_start:] if '/ott-manifest?id=' in u]
        assert 1<=len(retry_masters)<=3 and set(retry_masters)=={master_url},retry_masters
        page.screenshot(path=str(w/'ott-hls-same-channel-retry.png'))
        clock();print('PASS explicit retry on lifetime expiry reloads same approved master and decodes again; bounded master requests',len(retry_masters))
        assert all(u.startswith('https://'+HOST+':8443/') or u.startswith('blob:') for u in requests),requests
        assert '/channel/live.ts' in Origin.hits and '/channel/media.m3u8' in Origin.hits and any('/channel/hls-' in h for h in Origin.hits)
        assert not errors,errors
        context.close()
    finally:
      proc.terminate()
      try:proc.wait(timeout=5)
      except sp.TimeoutExpired:proc.kill();proc.wait()
      log.close();origin.shutdown()
def main():
    p=argparse.ArgumentParser();p.add_argument('--rootfs',type=pathlib.Path,required=True);p.add_argument('--qemu',type=pathlib.Path,required=True);p.add_argument('--chromium',type=pathlib.Path,required=True);p.add_argument('--work',type=pathlib.Path,required=True);p.add_argument('--r5',action='store_true',help='Exercise actual mixed r5 native channel library, with an unapproved HTTP row')
    p.add_argument('--manifest-compat-only',action='store_true',help='Focused real CDN/HLS/TS browser decode, without long token-clock live refresh tests')
    p.add_argument('--index-benchmark',action='store_true',help='Use 210 approved synthetic rows and measure warmed versus cold index HTTPS requests')
    a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True)
    if a.index_benchmark:
        global RAW
        ROWS.extend((f'合成预留频道{i:03d}',f'http://{ORIGIN}:8403/channel/dummy-{i:03d}.m3u8?local=synthetic') for i in range(210-len(ROWS)))
        RAW='#EXTM3U x-tvg-url="https://epg.example.net/ignored.xml"\n'+''.join(f'#EXTINF:-1 tvg-name="fixture, ignored" group-title="OTT 合成演示",{n}\n{u}\n' for n,u in ROWS)
    env,ids=setup(w,a.rootfs.resolve(),a.qemu.resolve(),a.r5);run(w,a.rootfs.resolve(),a.qemu.resolve(),a.chromium.resolve(),env,ids,a.manifest_compat_only,a.index_benchmark)
if __name__=='__main__':main()
