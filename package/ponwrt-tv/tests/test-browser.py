#!/usr/bin/env python3
"""Actual ARM64 uhttpd+Lua CGI / Chromium via private local CA and synthetic media.
No real multicast hardware, router, WAN, NPU, production credentials, or firmware.
Only the isolated fixture substitutes root-owned path, mock LAN/route/udpxy state,
and loopback address eligibility. Negative CGI tests keep production LAN checks.
"""
import argparse, base64, hashlib, json, os, pathlib, re, shlex, shutil, signal
import ssl, subprocess as sp, tempfile, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright
P=pathlib.Path(__file__).resolve().parents[1]
SRC=P/'root/usr/libexec/ponwrt-tv.lua'
OTT=P/'root/usr/libexec/ponwrt-tv-ott.lua'
WWW=P/'root/usr/share/ponwrt-tv/www'
HOST='tv.localhost'
PROD_HOST='tv.router.lan'
KEY='83'*32 # synthetic fixture only
M3U='#EXTM3U\n'+''.join(f'#EXTINF:-1 group-title="{g}",{n}\nudp://@239.12.0.{i}:1234\n' for i,(n,g) in enumerate([('CCTV-1 综合','中央频道'),('CCTV-5 体育','中央频道'),('东方卫视','地方频道'),('江苏卫视','地方频道'),('自然纪实','纪录片'),('城市音乐','音乐频道')],1))
def run(*a,**kw):return sp.run(list(map(str,a)),check=True,**kw)
def write(p,text,mode=0o644):p.write_text(text);p.chmod(mode)
def esc(p):return shlex.quote(str(p))
def fixture(w,root,qemu):
    for name in ('private','private/tls','runtime','playlist','bin','www','media','home'):
        (w/name).mkdir(mode=0o700,parents=True,exist_ok=True)
    write(w/'playlist/channels.json',json.dumps({'raw':M3U,'token':'a'*64},ensure_ascii=False),0o600)
    cfg={'addr':'127.0.0.1','mask':8,'host':HOST,'port':8443}
    write(w/'runtime/listener.json',json.dumps(cfg),0o600)
    # Generate trust anchor and separate leaf, signed for DNS only.
    run('openssl','req','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes','-days','3','-subj','/CN=PonWrt TV QA Root','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign','-keyout',w/'ca.key','-out',w/'ca.pem',stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    run('openssl','req','-new','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes','-subj','/CN='+HOST,'-keyout',w/'private/tls/key.pem','-out',w/'leaf.csr',stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    write(w/'leaf.ext','basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:'+HOST+'\n')
    run('openssl','x509','-req','-in',w/'leaf.csr','-CA',w/'ca.pem','-CAkey',w/'ca.key','-CAcreateserial','-days','2','-extfile',w/'leaf.ext','-out',w/'private/tls/leaf.pem',stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    (w/'private/tls/key.pem').chmod(0o600);(w/'private/tls/leaf.pem').chmod(0o644);(w/'ca.pem').chmod(0o600)
    db=w/'home/.pki/nssdb';db.mkdir(parents=True)
    run('certutil','-N','-d','sql:'+str(db),'--empty-password',stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    run('certutil','-A','-d','sql:'+str(db),'-n','PonWrt TV QA Root','-t','C,,','-i',w/'ca.pem')
    # Production checks read only commands; mock exact target output for isolated fixture.
    write(w/'bin/uci','#!/bin/sh\ncase "$*" in "-q get ponwrt_tv.main.access") cat '+esc(w/'access')+';; "-q get ponwrt_tv.main.enabled") cat '+esc(w/'enabled')+';; "-q get ponwrt_tv.main.hostname") echo '+HOST+';; *) exit 2;; esac\n',0o755)
    write(w/'enabled','1\n');write(w/'access','lan\n')
    write(w/'bin/ubus','#!/bin/sh\n[ "$*" = "call network.interface.lan status" ] || exit 2\ncat '+esc(w/'lan.json')+'\n',0o755)
    write(w/'bin/ip','#!/bin/sh\n[ "$1 $2 $3" = "-4 route get" ] || exit 2\nprintf "%s dev %s src 127.0.0.1\\n" "$4" "$(cat '+esc(w/'route-device')+')"\n',0o755)
    write(w/'route-device','br-lan\n')
    write(w/'lan.json',json.dumps({'up':True,'l3_device':'br-lan','ipv4-address':[{'address':'127.0.0.1','mask':8}]}))
    write(w/'bin/tls-control','#!/usr/bin/python3\nimport json,sys,pathlib\nassert sys.argv[1:]==["tv-check-lan"]\nt=json.loads(pathlib.Path('+repr(str(w/'lan.json'))+').read_text());assert t["up"] and t["l3_device"]=="br-lan";a=t["ipv4-address"][0];print(json.dumps({"ok":True,"addr":a["address"],"mask":a["mask"]}))\n',0o755)
    write(w/'bin/dig','#!/bin/sh\ncase "$1" in @*) [ "$5" != A ] || echo "$1" | cut -c2-;; *) exit 2;; esac\n',0o755)
    write(w/'guard.json','{"nftables":[{"table":{"family":"inet","name":"ponwrt_tv"}}]}\n')
    write(w/'runtime/guard.sha',hashlib.sha256((w/'guard.json').read_bytes()).hexdigest()+'\n',0o600)
    write(w/'bin/nft','#!/bin/sh\n[ "$*" = "-j list table inet ponwrt_tv" ] || exit 2\ncat '+esc(w/'guard.json')+'\n',0o755)
    write(w/'bin/iptv-status','#!/bin/sh\n[ "$*" = "call status" ] || exit 2\ncat '+esc(w/'status.json')+'\n',0o755)
    write(w/'status.json',json.dumps({'state':{'mode':'http','downstream':'lan','listen_addr':'127.0.0.1','port':8402},'services':{'udpxy':{'running':True}}}))
    # Preserve all production request checks except the named environment substitution.
    src=SRC.read_text().replace('/usr/libexec/ponwrt-tv-ott.lua',str(OTT)).replace('/usr/libexec/ponwrt-tls-control',str(w/'bin/tls-control')).replace('/usr/lib/lua/luci/ponwrt_tls_lan.lua',str(w/'native-lan.lua')).replace('/etc/ponwrt-tls/ca/ca.crt',str(w/'ca.pem')).replace('local DIR="/etc/ponwrt-tv"',f'local DIR="{w}/private"').replace('local PL="/etc/ponwrt-iptv-playlist"',f'local PL="{w}/playlist"').replace('local RUN="/var/run/ponwrt-tv"',f'local RUN="{w}/runtime"').replace('s.uid==0',f's.uid=={os.getuid()}').replace('st.uid==0',f'st.uid=={os.getuid()}').replace('before.uid==0',f'before.uid=={os.getuid()}').replace('/usr/libexec/rpcd/ponwrt.iptv',str(w/'bin/iptv-status'))
    write(w/'guard.lua',src)
    # Only browser's loopback fixture substitutes eligibility checks; actual
    # production IPv4/subnet check tested separately with private synthetic endpoints.
    loop=src.replace('local RECHECK_SECONDS=30','local RECHECK_SECONDS=2').replace('%.lan$','%.localhost$').replace('h=="tv.router.lan"','h=="tv.localhost"').replace('c.host=="tv.router.lan"','c.host=="tv.localhost"').replace('local PORT=8443','local PORT=8443\nP.private4=function(s) return s=="127.0.0.1" end\nP.same_subnet=function(peer,addr,mask) return peer=="127.0.0.1" and addr==peer and mask==8 end')
    write(w/'browser.lua',loop)
    shutil.copytree(WWW,w/'www',dirs_exist_ok=True)
    lua_env={'LUA_PATH':f'{root}/usr/lib/lua/?.lua;{root}/usr/lib/lua/?/init.lua;;','LUA_CPATH':f'{root}/usr/lib/lua/?.so;;','PATH':str(w/'bin')+':/usr/bin:/bin'}
    # Real ARM64 CGI wrapper uses exact production Lua source except above fixture paths.
    wrapper='#!/bin/sh\n'+''.join('export '+k+'='+esc(v)+'\n' for k,v in lua_env.items())+'exec '+esc(qemu)+' -L '+esc(root)+' '+esc(root/'usr/bin/lua5.1')+' '+esc(w/'browser.lua')+' cgi\n'
    write(w/'www/cgi-bin/tv-api',wrapper,0o755)
    env={**os.environ,**lua_env}
    # Exact Lua setup TLS file validation with real OpenSSL/CA.
    result=run(qemu,'-L',root,root/'usr/bin/lua5.1',w/'browser.lua','prepare',env=env,stdout=sp.PIPE,text=True)
    assert result.stdout.strip()=='127.0.0.1 127.0.0.0/8',result.stdout
    run(qemu,'-L',root,root/'usr/bin/lua5.1',w/'browser.lua','check-runtime',env=env)
    g=(w/'guard.json').read_text();write(w/'guard.json','{}\n');assert sp.run([qemu,'-L',root,root/'usr/bin/lua5.1',w/'browser.lua','check-runtime'],env=env).returncode!=0;write(w/'guard.json',g)
    ca=(w/'ca.pem').read_bytes();write(w/'ca.pem','not a trusted root\n',0o600)
    assert sp.run([qemu,'-L',root,root/'usr/bin/lua5.1',w/'browser.lua','check-runtime'],env=env).returncode!=0
    assert sp.run([qemu,'-L',root,root/'usr/bin/lua5.1',w/'browser.lua','prepare'],env=env,capture_output=True).returncode!=0
    (w/'ca.pem').write_bytes(ca);(w/'ca.pem').chmod(0o600)
    write(w/'enabled','0\n')
    reject=sp.run([qemu,'-L',root,root/'usr/bin/lua5.1',w/'browser.lua','prepare'],env=env,capture_output=True)
    assert reject.returncode!=0
    write(w/'enabled','1\n')
    return env
def install_native_lan(w):
    """Run the actual shared native validator in the ARM64 CGI.
    Only kernel inventory/ubus and root identity are disposable fixtures.
    UCI uses genuine libuci in a private config/savedir; topology/spec checks
    remain production code. The loopback address relaxation is test-only.
    """
    config=w/'native-config';config.mkdir()
    delta=w/'native-delta';delta.mkdir()
    write(config/'system',"config system\n option hostname router\n")
    write(config/'dhcp',"config dnsmasq\n option domain lan\n option local /lan/\n option expandhosts 1\n")
    write(config/'network',"config device 'br'\n option type bridge\n option name br-lan\n list ports lan1\nconfig interface lan\n option device br-lan\n option proto static\nconfig interface wan\n option device pon0.81\n option proto pppoe\n")
    write(config/'firewall',"config zone\n option name lan\n list network lan\nconfig zone\n option name wan\n list network wan\n")
    write(w/'native-uid','0');write(w/'native-member','lan1');write(w/'native-vlan','0')
    shared=P.parents[1]/'overlay/usr/lib/lua/luci/ponwrt_tls_lan.lua'
    lua=r"""
local realF,realU,J,N,M=require('nixio.fs'),require('uci'),require('luci.jsonc'),require('nixio'),require('luci.ponwrt_tls')
local function need(v)assert(v);return v end
local function contents(n)return need(realF.readfile(FIXTURE..'/'..n)) end
local F=setmetatable({}, {__index=realF})
F.readfile=function(p)
 if p=='/etc/board.json' then return '{"network":{"lan":{"ports":["lan1"]},"wan":{"device":"pon0"}}}' end
 if p=='/sys/class/net/br-lan/bridge/vlan_filtering' then return contents('native-vlan') end
 if p=='/sys/class/net/lan1/type' then return '1' end
 return realF.readfile(p)
end
F.readlink=function(p)
 if p:match('^/sys/class/net/') then return '../../devices/platform/fixture/net/'..p:match('[^/]+$') end
 return realF.readlink(p)
end
F.stat=function(p,k)
 if p=='/sys/class/net/br-lan/bridge' then return k=='type' and 'dir' or {} end
 if p:match('^/sys/class/net/') then return nil end
 return realF.stat(p,k)
end
F.dir=function(p)
 if p=='/sys/class/net/br-lan/brif' then
  local v=contents('native-member'):match('^%S+$')
  return function()local n=v;v=nil;return n end
 end
 return realF.dir(p)
end
local function interface()
 local r=need(J.parse(contents('lan.json')))
 r.interface='lan';r.device='br-lan'
 return r
end
local B={connect=function()return {close=function()end,call=function(_,key,method)
 if key=='network.interface.lan' and method=='status' then return interface() end
 if key=='network.interface' and method=='dump' then return {interface={interface(),{interface='wan',device='pon0.81',l3_device='pppoe-wan'}}} end
 if key=='network.wireless' and method=='status' then return {} end
 error('unexpected fixture ubus call')
end}end}
local U={cursor=function()return realU.cursor(FIXTURE..'/native-config',FIXTURE..'/native-delta') end}
local function wrapped(f)
 local oldF,oldU,oldB=package.loaded['nixio.fs'],package.loaded.uci,package.loaded.ubus
 local oldUID,oldIP=N.getuid,M.ip4
 package.loaded['nixio.fs']=F;package.loaded.uci=U;package.loaded.ubus=B
 N.getuid=function()return tonumber(contents('native-uid')) end
 M.ip4=function(v)if v=='127.0.0.1' then return v end return oldIP(v) end
 local ok,a,b=pcall(f)
 package.loaded['nixio.fs']=oldF;package.loaded.uci=oldU;package.loaded.ubus=oldB
 N.getuid=oldUID;M.ip4=oldIP
 if not ok then error(a,0) end
 return a,b
end
local validator=wrapped(function()return dofile(SHARED)end)
return {tv_lan=function()return wrapped(validator.tv_lan)end}
"""
    lua=lua.replace('FIXTURE',json.dumps(str(w))).replace('SHARED',json.dumps(str(shared)))
    write(w/'native-lan.lua',lua,0o644)
    # Once the native module exists, any accidental CLI fallback is recorded
    # and denied, even though the legacy fixture above succeeded.
    write(w/'bin/tls-control',"#!/bin/sh\nprintf 'fallback\n' >> "+esc(w/'native-fallback.log')+"\nexit 93\n",0o755)

def negative_guard(w,root,qemu,env):
    # Actual production guard (no loopback relaxation); synthetic netifd.
    write(w/'lan.json',json.dumps({'up':True,'l3_device':'br-lan','ipv4-address':[{'address':'192.168.40.1','mask':24}]}))
    write(w/'runtime/listener.json',json.dumps({'addr':'192.168.40.1','mask':24,'host':PROD_HOST,'port':8443}),0o600)
    write(w/'status.json',json.dumps({'state':{'mode':'http','downstream':'lan','listen_addr':'192.168.40.1','port':8402},'services':{'udpxy':{'running':True}}}))
    fixed={'REQUEST_METHOD':'GET','PATH_INFO':'/channels','QUERY_STRING':'','SERVER_ADDR':'192.168.40.1','REMOTE_ADDR':'192.168.40.8','HTTP_HOST':PROD_HOST+':8443','HTTPS':'on','HTTP_COOKIE':'ponwrt_tv='+KEY}
    def call(**replace):
        return sp.run([qemu,'-L',root,root/'usr/bin/lua5.1',w/'guard.lua','cgi'],env={**env,**fixed,**replace},capture_output=True,check=True).stdout.decode()
    ok=call();assert '200 OK' in ok and 'CCTV-1' in ok and '"relayReady":true' in ok,ok
    for kw in ({'REMOTE_ADDR':'8.8.8.8'},{'REMOTE_ADDR':'192.168.41.8'},{'SERVER_ADDR':'192.168.40.2'},{'HTTP_HOST':'evil.lan:8443'},{'HTTPS':'off'},{'HTTP_ORIGIN':'https://evil.lan'},{'HTTP_X_FORWARDED_FOR':'192.168.40.8'},{'PATH_INFO':'/stream','QUERY_STRING':'url=http://127.0.0.1/ubus'},{'PATH_INFO':'/stream','QUERY_STRING':'id=udp-239-12-0-77-1234'}):
        out=call(**kw);assert '403 Forbidden' in out, (kw,out)
    orig_guard=(w/'guard.json').read_text();write(w/'guard.json','{}\n');assert '403 Forbidden' in call();write(w/'guard.json',orig_guard)
    assert '200 OK' in call(HTTP_COOKIE='') # no viewing credential
    for bad in ({'REMOTE_ADDR':'fd00::20'},{'REMOTE_ADDR':'::ffff:192.168.40.8'},{'REMOTE_ADDR':'192.168.40.1'},{'HTTP_SEC_FETCH_SITE':'cross-site'},{'HTTP_SEC_FETCH_SITE':'same-site'},{'REQUEST_METHOD':'POST','PATH_INFO':'/login'},{'REQUEST_METHOD':'POST','PATH_INFO':'/logout'}):assert '403 Forbidden' in call(**bad),bad
    write(w/'access','legacy\n');assert '403 Forbidden' in call();write(w/'access','lan\n')
    write(w/'route-device','pon0\n');assert '403 Forbidden' in call();write(w/'route-device','br-lan\n')
    write(w/'status.json',json.dumps({'state':{'mode':'http','downstream':'lan','listen_addr':'192.168.40.1','port':8402},'pending':True,'services':{'udpxy':{'running':True}}}))
    assert '"relayReady":false' in call()
    # Newly selected catalogue multicast channels enter the same native
    # whitelist, deduplicated with existing sources. A corrupt optional
    # catalogue file must not hide valid user-imported content.
    region=w/'playlist/subscription-catalog-bj-cu.json'
    bad_source=w/'playlist/subscription-catalog-cq-cu.json'
    write(region,json.dumps({'id':'catalog-bj-cu','auto':False,'token':'b'*64,'raw':'#EXTM3U\n#EXTINF:-1,Region fixture\nrtp://@239.1.2.3:1234\n'+M3U.split('\n',1)[1]},ensure_ascii=False),0o600)
    write(bad_source,json.dumps({'id':'catalog-cq-cu','auto':False,'token':'c'*64,'raw':'#EXTM3U\n#EXTINF:-1,Foreign fixture\nhttps://media.example.test/forbidden.m3u8\n'}),0o600)
    result=call()
    assert '200 OK' in result and 'Region fixture' in result and 'Foreign fixture' not in result and 'CCTV-1' in result and result.count('udp-239-12-0-1-1234')==1,result
    assert 'b'*64 not in result and 'c'*64 not in result
    region.unlink();bad_source.unlink()
    # No client credential is reflected in API payloads.
    assert KEY not in ok and 'a'*64 not in ok
    # Restore browser loopback fixture.
    write(w/'lan.json',json.dumps({'up':True,'l3_device':'br-lan','ipv4-address':[{'address':'127.0.0.1','mask':8}]}))
    write(w/'runtime/listener.json',json.dumps({'addr':'127.0.0.1','mask':8,'host':HOST,'port':8443}),0o600)
    write(w/'status.json',json.dumps({'state':{'mode':'http','downstream':'lan','listen_addr':'127.0.0.1','port':8402},'services':{'udpxy':{'running':True}}}))
    print('PASS actual ARM64 Lua CGI credentialless private LAN/IPv6/Host/HTTPS/Origin/Sec-Fetch-Site/route/whitelist/transaction guards')
def generate_media(w):
    # Original synthetic test picture; no music, audio, public TV or copyrighted video.
    # Static color pattern with a moving test circle is sufficient for decoder evidence.
    run('ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc2=size=640x360:rate=25','-t','12','-an','-c:v','libx264','-threads','2','-preset','ultrafast','-profile:v','baseline','-pix_fmt','yuv420p','-g','25','-sc_threshold','0','-f','mpegts',w/'media/signal.ts')
    run('ffmpeg','-hide_banner','-loglevel','error','-i',w/'media/signal.ts','-an','-c','copy','-f','hls','-hls_time','2','-hls_list_size','0','-hls_segment_filename',w/'media/hls-%03d.ts',w/'media/signal.m3u8')
class Relay(BaseHTTPRequestHandler):
    hits=[]
    def log_message(self,*args):pass
    def do_GET(self):
        self.hits.append(self.path)
        if self.path not in [f'/udp/239.12.0.{i}:1234' for i in range(1,7)]:
            self.send_error(404);return
        self.send_response(200);self.send_header('Content-Type','video/mp2t');self.end_headers()
        proc=sp.Popen(['ffmpeg','-hide_banner','-loglevel','error','-re','-stream_loop','-1','-i',str(self.server.media/'signal.ts'),'-an','-c','copy','-f','mpegts','pipe:1'],stdout=sp.PIPE,stderr=sp.DEVNULL)
        try:
            while True:
                data=proc.stdout.read(188*64)
                if not data:break
                self.wfile.write(data);self.wfile.flush()
        except (BrokenPipeError,ConnectionResetError,OSError):pass
        finally:
            proc.terminate()
            try:proc.wait(timeout=3)
            except sp.TimeoutExpired:proc.kill();proc.wait()
class HLSFixture(BaseHTTPRequestHandler):
    hits=[]
    def log_message(self,*args):pass
    def do_GET(self):
        self.hits.append(self.path)
        path=self.path.split('?',1)[0]
        if not re.fullmatch(r'/signal\.m3u8|/hls-\d{3}\.ts',path):
            self.send_error(404);return
        data=(self.server.media/path[1:]).read_bytes();self.send_response(200)
        self.send_header('Content-Type','application/vnd.apple.mpegurl' if path.endswith('.m3u8') else 'video/mp2t')
        self.send_header('Access-Control-Allow-Origin','https://'+HOST+':8443')
        self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
def server(cls,port,media,ctx=None):
    s=ThreadingHTTPServer(('127.0.0.1',port),cls);s.daemon_threads=True;s.media=media
    if ctx:s.socket=ctx.wrap_socket(s.socket,server_side=True)
    threading.Thread(target=s.serve_forever,daemon=True).start();return s
def wait_js(page,code,timeout=10000):
    deadline=time.monotonic()+timeout/1000
    while time.monotonic()<deadline:
        if page.evaluate(code):return
        page.wait_for_timeout(200)
    detail=page.evaluate("({status:document.getElementById('playback-state')?.textContent, message:document.getElementById('screen-desc')?.textContent, video:{ready:document.querySelector('video')?.readyState,t:document.querySelector('video')?.currentTime,w:document.querySelector('video')?.videoWidth,error:document.querySelector('video')?.error?.message}, mse:window.mpegts?.getFeatureList()})")
    raise AssertionError(f"wait failed: {code} -- {detail}")

def tests(w,root,qemu,chrome,env,screens):
    relay=server(Relay,8402,w/'media')
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(w/'private/tls/leaf.pem',w/'private/tls/key.pem')
    hls=server(HLSFixture,9443,w/'media',ctx)
    log=(w/'uhttpd.log').open('wb')
    cmd=[qemu,'-L',root,root/'usr/sbin/uhttpd','-f','-c','/dev/null','-s','127.0.0.1:8443','-C',w/'private/tls/leaf.pem','-K',w/'private/tls/key.pem','-h',w/'www','-S','-D','-R','-I','index.html','-x','/cgi-bin','-n','6','-W','2','-N','16','-t','15','-T','15','-k','5','-A','10']
    proc=sp.Popen(list(map(str,cmd)),env=env,stdout=log,stderr=log)
    try:
      # Actual TLS request using host trusted explicit CA, no verification bypass.
      for _ in range(80):
        if proc.poll() is not None:raise RuntimeError('uhttpd stopped: '+(w/'uhttpd.log').read_text())
        check=sp.run(['curl','-q','--noproxy','*','--cacert',str(w/'ca.pem'),'--resolve',HOST+':8443:127.0.0.1','-sf','https://'+HOST+':8443/'],capture_output=True)
        if check.returncode==0:break
        time.sleep(.1)
      else:raise RuntimeError('uhttpd TLS unavailable: '+(w/'uhttpd.log').read_text())
      assert b'PonWrt TV' in check.stdout
      # Confirm actual uhttpd PATH_INFO/HTTPS/Origin/cookie support.
      base=['curl','-q','--noproxy','*','--cacert',str(w/'ca.pem'),'--resolve',HOST+':8443:127.0.0.1','-sS','-i']
      def curl(path,*extra):return run(*base,*extra,'https://'+HOST+':8443/cgi-bin/tv-api'+path,stdout=sp.PIPE).stdout.decode()
      channels=curl('/channels')
      assert '200 OK' in channels and 'CCTV-1' in channels and '"relayReady":true' in channels and 'Set-Cookie:' not in channels,channels
      assert '403 Forbidden' in curl('/login','-H','Origin: https://'+HOST+':8443','-H','Content-Type: application/json','-d','{}')
      # Stock uhttpd exports Origin, but not Sec-Fetch-Site, to CGI.
      assert '403 Forbidden' in curl('/channels','-H','Origin: https://other.example')
      assert '403 Forbidden' in curl('/stream?id=udp-239-12-0-99-1234')
      assert not Relay.hits
      print('PASS actual ARM64 uhttpd HTTPS/CGI no viewing credential, cross-site/post/whitelist rejection')
      # Revoke an already-running stream, not only a new request. Fixture
      # accelerates revalidation to 2s; production checks every 30s.
      live=sp.Popen(['curl','-q','--noproxy','*','--cacert',str(w/'ca.pem'),'--resolve',HOST+':8443:127.0.0.1','-sS','-N','https://'+HOST+':8443/cgi-bin/tv-api/stream?id=udp-239-12-0-1-1234'],stdout=(w/'revoked-stream.ts').open('wb'),stderr=sp.DEVNULL)
      try:
        for _ in range(100):
          if (w/'revoked-stream.ts').stat().st_size>188*16:break
          time.sleep(.1)
        else:raise AssertionError('authorized stream did not start')
        write(w/'enabled','0\n')
        live.wait(timeout=12)
        assert '403 Forbidden' in curl('/channels')
        print('PASS active credentialless HTTPS stream revoked when admin disables TV')
      finally:
        if live.poll() is None:live.terminate();live.wait(timeout=5)
        write(w/'enabled','1\n')
      screens.mkdir(parents=True,exist_ok=True)
      with sync_playwright() as pw:
        browser_env={**os.environ,'HOME':str(w/'home')}
        args=['--no-sandbox','--disable-dev-shm-usage','--no-proxy-server','--host-resolver-rules=MAP tv.localhost 127.0.0.1','--autoplay-policy=no-user-gesture-required','--disable-quic','--disable-http2']
        context=pw.chromium.launch_persistent_context(str(w/'chromium-profile'),executable_path=str(chrome),headless=True,args=args,env=browser_env,viewport={'width':1440,'height':900},ignore_https_errors=False)
        page=context.pages[0];errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m: print('browser',m.type,m.text[:160]) if m.type=='error' else None)
        # Model the exact old SW's URL-equality behavior with a synthetic
        # stale login shell (no credential). Management opens /?v=10, and
        # versioned assets must bypass the previously controlling SW before
        # it has activated its replacement.
        static={n:(w/'www'/n).read_bytes() for n in ('index.html','app.js','app.css','sw.js')}
        try:
            write(w/'www/index.html','<!doctype html><meta charset="utf-8"><div id="legacy-stale">old shell fixture</div><script>navigator.serviceWorker.register("./sw.js")</script>')
            write(w/'www/app.js','// legacy static fixture only')
            write(w/'www/app.css','/* legacy fixture */')
            write(w/'www/sw.js',"const CACHE='ponwrt-tv-shell-legacy-fixture',names=['./','./index.html','./app.css','./app.js'];const urls=new Set(names.map(n=>new URL(n,self.registration.scope).href));self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(names)).then(()=>self.skipWaiting())));self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||!urls.has(e.request.url))return;e.respondWith(caches.open(CACHE).then(c=>c.match(e.request)))})")
            page.goto('https://'+HOST+':8443/',wait_until='domcontentloaded',timeout=30000);wait_js(page,'!!navigator.serviceWorker.controller',timeout=15000)
            assert page.locator('#legacy-stale').is_visible()
            assert page.evaluate("(async()=>{let r=await caches.match(new URL('/',location.origin).href);return (await r.text()).includes('legacy-stale')})()"),'old root cache fixture not active'
        finally:
            for n,data in static.items():(w/'www'/n).write_bytes(data)
        page.goto('https://'+HOST+':8443/?v=10',wait_until='domcontentloaded',timeout=30000)
        assert page.locator('#legacy-stale').count()==0
        assert page.evaluate("document.querySelector('script[src*=\"app.js?v=13\"]')!==null")
        print('PASS versioned management launch bypasses actual previously controlling stale SW and JS cache')
        assert page.evaluate('window.isSecureContext') and page.evaluate('location.protocol')=='https:'
        assert page.locator('#login-dialog').count()==0 and page.locator('#viewer-key').count()==0
        page.get_by_role('button',name='播放 CCTV-1 综合',exact=True).wait_for(timeout=20000)
        page.locator('#search').fill('体育')
        assert page.locator('.channel-tile').count()==1
        page.locator('#search').fill('')
        page.locator('#groups').select_option('地方频道');assert page.locator('.channel-tile').count()==2
        page.locator('#groups').select_option('')
        page.get_by_role('button',name='收藏 CCTV-5 体育',exact=True).click()
        page.locator('[data-filter=favorites]').click();assert page.locator('.channel-tile').count()==1
        page.locator('[data-filter=all]').click()
        page.get_by_role('button',name='播放 CCTV-1 综合',exact=True).click()
        wait_js(page,"document.querySelector('#video').currentTime > 0.5 && document.querySelector('#video').videoWidth===640 && document.querySelector('#video').videoHeight===360",timeout=30000)
        print('PASS actual browser decoded original no-audio H.264 MPEG-TS through HTTPS same-origin CGI; currentTime',page.locator('#video').evaluate('(v)=>v.currentTime'))
        # Real 16:9 wide and short desktop viewport: title and source inline,
        # controls/footer in the visible viewport, and no outer scrollbar.
        for width,height in [(1920,1080),(1920,900),(1440,900),(1366,768),(1024,768)]:
            page.set_viewport_size({'width':width,'height':height})
            geo=page.evaluate("""()=>{const a=document.querySelector('#now-name').getBoundingClientRect(),b=document.querySelector('#now-meta').getBoundingClientRect(),u=document.querySelector('.underbar').getBoundingClientRect(),s=document.querySelector('.screen').getBoundingClientRect();return {title:a.top,meta:b.top,inline:b.left>=a.right,footer:u.bottom,view:innerHeight,scroll:document.documentElement.scrollHeight,screen:s.height}}""")
            assert geo['inline'] and geo['footer']<=height+1 and geo['scroll']<=height+1 and geo['screen']>160,(width,height,geo)
        page.set_viewport_size({'width':1440,'height':900})
        print('PASS desktop title inline and entire player/footer fits 1920/1440/1366/1024 without page scrollbar')
        page.screenshot(path=str(screens/'tv-desktop-playing.png'))
        assert Relay.hits[-1]=='/udp/239.12.0.1:1234'
        # Test real keyboard/D-pad, focus retention and channel switch.
        page.locator('#search').focus();page.keyboard.press('m');assert page.locator('#search').input_value()=='m';page.locator('#search').fill('');page.keyboard.press('ArrowDown');assert page.evaluate('document.activeElement.id')!='search'
        page.locator('#next').focus();page.keyboard.press('PageDown')
        wait_js(page,"document.querySelector('#now-name').textContent==='CCTV-5 体育' && document.querySelector('#video').currentTime>0.3",timeout=30000)
        page.locator('#next').focus();page.keyboard.press('ArrowLeft');assert page.evaluate("document.activeElement.id")!='next'
        page.locator('#fullscreen').click();wait_js(page,'document.fullscreenElement!==null',timeout=10000);page.keyboard.press('Escape')
        # Browser PiP support is platform-specific; only test when exposed.
        if page.evaluate('document.pictureInPictureEnabled===true && !!document.querySelector("video").requestPictureInPicture'):
            page.locator('#pip').click();wait_js(page,'!!document.pictureInPictureElement',timeout=10000);print('PASS picture-in-picture entered')
        else:assert page.locator('#pip').is_disabled();print('PiP unavailable in headless Chromium; no false availability')
        # Actual SW caches verify exact static-only paths after streaming.
        page.evaluate('navigator.serviceWorker.ready')
        wait_js(page,"navigator.serviceWorker.controller?.scriptURL.endsWith('/sw.js?v=13')===true",timeout=20000)
        cache=page.evaluate("(async()=>{let out=[];for(const k of await caches.keys())for(const r of await (await caches.open(k)).keys())out.push(new URL(r.url).pathname);return out})()")
        assert len(cache)==9 and all('/cgi-bin/' not in x and '.ts' not in x and '.m3u8' not in x for x in cache),cache
        exact_cache=page.evaluate("(async()=>{let out=[];for(const k of await caches.keys())for(const r of await (await caches.open(k)).keys())out.push(new URL(r.url).pathname+new URL(r.url).search);return out})()")
        assert '/app.js?v=13' in exact_cache and '/app.css?v=7' in exact_cache and '/app.js' not in exact_cache
        # Exact new cached root and /index.html must match installed bytes,
        # not merely be present under the new cache name. A stale browser
        # HTTP cache must never be reimported by the worker update.
        cached=page.evaluate("(async()=>{let a={};for(const path of ['/','/index.html']){let r=await caches.match(new URL(path,location.origin).href);let t=await r.text();let h=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(t))),x=>x.toString(16).padStart(2,'0')).join('');a[path]={status:r.status,legacy:t.includes('legacy-stale'),current:t.includes('connection-label'),sha256:h}}return a})()")
        expected=__import__('hashlib').sha256(static['index.html']).hexdigest()
        assert all(v=={'status':200,'legacy':False,'current':True,'sha256':expected} for v in cached.values()),cached
        print('PASS upgraded service worker precaches exact current root/index bytes, not previous HTTP cache',flush=True)
        cdp=context.new_cdp_session(page);manifest=cdp.send('Page.getAppManifest');assert manifest.get('url','').endswith('/manifest.webmanifest') and not manifest.get('errors'),manifest
        parsed=json.loads(manifest['data']);assert parsed['name']=='PonWrt TV' and parsed['display']=='standalone' and {i['sizes'] for i in parsed['icons']}=={'192x192','512x512'},manifest
        try:
            install=cdp.send('Page.getInstallabilityErrors');print('Installability:',install);assert not install.get('installabilityErrors'),install
        except Exception as e:
            if 'wasn\'t found' in str(e) or 'not supported' in str(e):print('Headless CDP installability unavailable:',e)
            else:raise
        # Import a local list with a legal direct HTTPS HLS and unknown/disallowed sources.
        content='#EXTM3U\n#EXTINF:-1 group-title="测试",直接 HTTPS 测试\nhttps://'+HOST+':9443/signal.m3u8\n#EXTINF:-1,合法组播\nudp://239.12.0.1:1234\n#EXTINF:-1,未知组播\nudp://239.12.0.99:1234\n#EXTINF:-1,不安全\nhttp://'+HOST+':9443/signal.m3u8\n'
        page.locator('#file').set_input_files({'name':'private-fixture.m3u','mimeType':'audio/x-mpegurl','buffer':content.encode()})
        page.locator('#import-dialog').wait_for(state='visible')
        assert '2 个可用频道' in page.locator('#import-summary').inner_text()
        assert not HLSFixture.hits
        page.locator('#confirm-import').click();assert page.locator('.channel-tile').count()==2
        page.get_by_role('button',name='播放 直接 HTTPS 测试',exact=True).click()
        wait_js(page,"document.querySelector('#video').currentTime>0.3 && document.querySelector('#video').videoWidth===640",timeout=30000)
        assert any(x.startswith('/signal.m3u8') for x in HLSFixture.hits)
        print('PASS actual browser direct HTTPS HLS CORS playback, no fetch at import, no router arbitrary proxy')
        # Mobile responsive layout and genuine flow from persisted local preferences.
        page.set_viewport_size({'width':390,'height':844});page.reload(wait_until='domcontentloaded');page.get_by_role('button',name='播放 CCTV-1 综合',exact=True).wait_for(timeout=15000)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert page.locator('#count-favorites').inner_text()=='1'
        page.get_by_role('button',name='播放 CCTV-1 综合',exact=True).click();wait_js(page,"document.querySelector('#video').currentTime>0.3",timeout=30000)
        page.screenshot(path=str(screens/'tv-mobile-playing.png'))
        page.locator('#help').click();page.screenshot(path=str(screens/'tv-mobile-help.png'))
        page.locator('#close-help').click()
        assert not errors,errors
        # Reload app when offline: shell available, APIs do not fall back to cache.
        response=page.goto('https://'+HOST+':8443/',wait_until='domcontentloaded')
        assert response.status==200 and page.locator('#legacy-stale').count()==0
        page.locator('#connection-label').wait_for()
        wait_js(page,"navigator.serviceWorker.controller?.scriptURL.endsWith('/sw.js?v=13')===true",timeout=20000)
        assert page.evaluate("(async()=>!!(await caches.match(location.href)))()")
        context.set_offline(True)
        response=page.reload(wait_until='domcontentloaded');assert response.status==200
        page.locator('#connection-label').wait_for()
        wait_js(page,"document.querySelector('#connection-label').textContent==='服务离线'",timeout=10000)
        assert page.locator('.channel-tile').count()==0
        context.set_offline(False);context.close()
      print('PASS desktop/mobile viewport, favorites/search/group, keyboard, fullscreen, reload, static-only offline shell')
    finally:
      proc.terminate()
      try:proc.wait(timeout=5)
      except sp.TimeoutExpired:proc.kill();proc.wait()
      log.close()
      relay.shutdown();hls.shutdown()
def main():
    p=argparse.ArgumentParser();p.add_argument('--rootfs',type=pathlib.Path,required=True);p.add_argument('--qemu',type=pathlib.Path,required=True);p.add_argument('--chromium',type=pathlib.Path,required=True);p.add_argument('--work',type=pathlib.Path,required=True);p.add_argument('--guard-only',action='store_true')
    a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=False)
    env=fixture(w,a.rootfs.resolve(),a.qemu.resolve());negative_guard(w,a.rootfs.resolve(),a.qemu.resolve(),env)
    if not a.guard_only:generate_media(w);tests(w,a.rootfs.resolve(),a.qemu.resolve(),a.chromium.resolve(),env,w/'screens')
if __name__=='__main__':main()
