#!/usr/bin/env python3
"""Real authenticated LuCI shell/login on final ARM64 image.
Only callable from an isolated disposable extracted rootfs; no network or
real hardware bindings. Fixture credentials exist only in the temporary copy.
"""
import http.client,json,os,re,socket,ssl,subprocess,time,urllib.parse
from pathlib import Path
def run(root,*args,**kw):
    return subprocess.run(['chroot',str(root),*args],check=True,**kw)
def wait(check,procs,label):
    for _ in range(160):
        if any(p.poll() is not None for p in procs):raise RuntimeError(label+' process exited')
        if check():return
        time.sleep(.05)
    raise RuntimeError(label+' not ready')
def request(port,method,path,body=None,headers=None,tls_context=None):
    conn=(http.client.HTTPSConnection('127.0.0.1',port,timeout=30,context=tls_context) if tls_context else http.client.HTTPConnection('127.0.0.1',port,timeout=30))
    try:
        conn.request(method,path,body=body,headers=headers or {})
        res=conn.getresponse()
        return res.status,dict(res.getheaders()),res.read().decode('utf-8',errors='replace')
    finally:conn.close()
def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:proc.wait(timeout=8)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
# A detached root lacks the kernel devices, procd and netifd that serve these
# read-only measurements. Native authentication, ACL/menu, dispatcher, UCI,
# diagnostics and ALL writes are never intercepted. This is a browser-only
# unavailable-hardware fixture, not a change to the installed firmware.
MISSING_READS={
    ('system','board'),('system','info'),
    ('network.interface','dump'),('network.device','status'),('network.wireless','status'),
    # Native network.js preloads these runtime snapshots. No netifd, dnsmasq,
    # neighbor or wireless state exists inside the detached root.
    ('luci-rpc','getHostHints'),('luci-rpc','getNetworkDevices'),
    ('luci-rpc','getWirelessDevices'),('luci-rpc','getDHCPLeases'),
    ('ponwrt.setup','status'),
    ('luci.airoha_npu','getStatus'),('luci.airoha_npu','getPpeEntries'),
    ('luci.airoha_npu','getFrameEngine'),('luci.airoha_npu','getTokenInfo'),
    ('luci.airoha_npu','getStressStatus'),('luci.airoha_npu','getBootProfile'),
}
def local_ubus_url(url,port):
    # LuCI appends object/method path suffixes and request query parameters.
    # Only the exact isolated loopback origin and its ubus routes match.
    try:
        u=urllib.parse.urlsplit(url)
        return u.scheme=='http' and u.hostname=='127.0.0.1' and u.port==port and (u.path=='/ubus' or u.path.startswith('/ubus/'))
    except ValueError:return False

def hardware_unavailable(message):
    if not isinstance(message,dict) or message.get('method')!='call':return False
    p=message.get('params')
    if not isinstance(p,list) or len(p)!=4 or not isinstance(p[1],str) or not isinstance(p[2],str):return False
    if (p[1],p[2]) in MISSING_READS:return True
    arg=p[3]
    return p[1:3]==['file','read'] and isinstance(arg,dict) and isinstance(arg.get('path'),str) and arg['path'].startswith(('/proc/','/sys/'))

def seed_detached_firstboot_network(root):
    """Model only the UCI file produced by first boot, in the isolated guest.

    The actual SquashFS intentionally has no /etc/config/network until
    board.d runs. We do not run hardware initialization or bypass dispatcher
    UCI dependencies. Never overwrite a populated/retained configuration.
    """
    path=Path(root)/'etc/config/network'
    if path.exists() or path.is_symlink():
        assert path.is_file() and not path.is_symlink()
        return False
    assert path.parent.is_dir() and not path.parent.is_symlink()
    fixture="""config interface 'loopback'
	option device 'lo'
	option proto 'static'
	option ipaddr '127.0.0.1'
	option netmask '255.0.0.0'

config interface 'lan'
	option device 'br-lan'
	option proto 'static'
	option ipaddr '192.0.2.1'
	option netmask '255.255.255.0'
"""
    # Only this disposable file; no netifd invocation, no route or hardware.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:f.write(fixture)
    return True

# The actual manager status consults netifd plus the kernel's network/runtime
# tables. The offline guest has no netifd or physical interfaces. Register ONLY
# the missing read-only dump method through the genuine rpcd executable-plugin
# mechanism and expose empty synthetic sysfs/proc tables in the disposable
# root, not on the runner. Do not fake actual router connectivity or writes.
DETACHED_IPTV_DUMP={"interface":[]}
DETACHED_IPTV_PLUGIN='''#!/bin/sh
case "$1:$2" in
 list:) printf '%s\n' '{"dump":{}}' ;;
 call:dump) printf '%s\n' '{"interface":[]}' ;;
 *) exit 1 ;;
esac
'''
DETACHED_TCP_HEADER='  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n'

def seed_detached_iptv_runtime(root):
    root=Path(root)
    if not (root/'usr/libexec/rpcd/ponwrt.iptv').is_file() or not (root/'usr/libexec/ponwrt-rpc-args.lua').is_file():return False
    # Never change an existing provider/table or create links outside this root.
    plugin=root/'usr/libexec/rpcd/network.interface'
    sysnet=root/'sys/class/net';procnet=root/'proc/net'
    assert not plugin.exists() and not plugin.is_symlink()
    assert all((root/p).is_dir() and not (root/p).is_symlink() for p in ('sys','proc','usr/libexec/rpcd'))
    assert not (root/'sys/class').exists() and not (root/'sys/class').is_symlink()
    assert not procnet.exists() and not procnet.is_symlink()
    sysnet.mkdir(parents=True);procnet.mkdir()
    def exclusive(path,content,mode):
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
        with os.fdopen(fd,'w') as f:f.write(content)
    exclusive(plugin,DETACHED_IPTV_PLUGIN,0o755)
    for name in ('tcp','tcp6'):exclusive(procnet/name,DETACHED_TCP_HEADER,0o444)
    return True

# Diagnostics intentionally reveal only fixed field names, their types and
# an exact fixed error category. Never print response values, request data,
# secrets or session IDs, even for an unexpected native result.
RPC_SUMMARY_FIELDS={'ok','error','errors','message','state','mode','services','devices','interfaces','eligible','pending','conflict','counts','rows','preset','custom','enabled','running','lanSafe','url','approvedCount','readonly','required','managed','status','ready','inventory','mounts'}
RPC_SAFE_ERRORS={'invalid','request','args','Invalid request','无效参数','Unexpected request field','Invalid JSON request','Invalid request metadata','Cannot inspect system','Cannot inspect live interfaces','Unsafe or oversized IPTV file','Unsafe IPTV storage directory','Cannot inspect IPTV storage','Cannot create IPTV staging directory','Cannot create UCI staging directory','Cannot open private UCI cursor','Cannot isolate UCI override directory','Cannot inspect staged UCI','Cannot inspect local service','Missing config','Playlist operation failed'}
def rpc_response_summary(code,r):
    info={'http':code,'result_type':type(r).__name__}
    if not isinstance(r,list):return info
    info['result_length']=len(r)
    if r:info['ubus_status']=r[0] if type(r[0]) is int and 0<=r[0]<=255 else 'invalid-type-or-range'
    if len(r)<2:return info
    v=r[1];info['payload_type']=type(v).__name__
    if not isinstance(v,dict):return info
    info['fields']={k:type(v[k]).__name__ for k in sorted(RPC_SUMMARY_FIELDS & v.keys())}
    info['unlisted_fields']=len(v.keys()-RPC_SUMMARY_FIELDS)
    for k in ('error','message'):
        if k in v:info[k+'_class']=v[k] if isinstance(v[k],str) and v[k] in RPC_SAFE_ERRORS else 'unrecognized'
    if 'errors' in v:info['errors_class']=v['errors'][0] if isinstance(v['errors'],list) and len(v['errors'])==1 and isinstance(v['errors'][0],str) and v['errors'][0] in RPC_SAFE_ERRORS else 'unrecognized'
    return info

# Native IPTV/TV backends deliberately retain distinct JSON result schemas.
# Require their exact argument-validation messages, not arbitrary ok:false
# (which can instead indicate unavailable hardware or another operational error).
IPTV_RPC_OBJECTS={'ponwrt.iptv','ponwrt.iptv-playlist','ponwrt.tv'}
def invalid_rpc_response(r):
    if not isinstance(r,list) or len(r)<2 or r[0]!=0:return True
    v=r[1]
    return not isinstance(v,dict) or (v.get('ok') is False and (v.get('error') in ('invalid','request','args','Invalid request') or v.get('message')=='无效参数'))
def iptv_unknown_argument_rejected(obj,r):
    if not isinstance(r,list) or len(r)!=2 or type(r[0]) is not int or r[0]!=0 or not isinstance(r[1],dict):return False
    v=r[1]
    if obj=='ponwrt.iptv':
        return v=={'ok':False,'errors':['Unexpected request field'],'message':'Unexpected request field'} and v['ok'] is False
    if obj=='ponwrt.iptv-playlist':
        return v=={'ok':False,'error':'Invalid request'} and v['ok'] is False
    if obj=='ponwrt.tv':
        return v=={'ok':False,'error':'Unexpected request field'} and v['ok'] is False
    return False

def iptv_status_valid(obj,r):
    if invalid_rpc_response(r) or len(r)!=2 or type(r[0]) is not int:return False
    v=r[1]
    if obj=='ponwrt.iptv':
        # Manager status predates the ok flag and returns state/services.
        return (('ok' not in v or v['ok'] is True) and isinstance(v.get('state'),dict)
                and isinstance(v['state'].get('mode'),str) and isinstance(v.get('services'),dict)
                and isinstance(v.get('eligible'),dict) and all(isinstance(v.get(k),(dict,list)) for k in ('devices','interfaces'))
                and all(isinstance(v['services'].get(s),dict) and all(type(v['services'][s].get(k)) is bool for k in ('enabled','running')) for s in ('igmpproxy','udpxy')))
    if obj=='ponwrt.iptv-playlist':return v.get('ok') is True and isinstance(v.get('counts'),dict) and isinstance(v.get('rows'),(dict,list)) and isinstance(v.get('preset'),dict) and isinstance(v.get('custom'),dict)
    if obj=='ponwrt.tv':return v.get('ok') is True and all(type(v.get(k)) is bool for k in ('enabled','running','lanSafe')) and type(v.get('approvedCount')) is int
    return False

def check_ordinary_rpc_transport(root,port,cookie,home):
    """Use the actual authenticated native HTTP ubus path (no transport mock).
    The only mutation-shaped call below is a read-only, fixed-rule preview.
    Never print session IDs, request arguments or response payloads.
    """
    if not (root/'usr/libexec/ponwrt-rpc-args.lua').is_file():return
    match=re.search(r'"sessionid"\s*:\s*"([0-9a-fA-F]{32})"',home)
    sid=match.group(1) if match else cookie.split('=',1)[1]
    assert re.fullmatch('[0-9a-fA-F]{32}',sid),'No native session in authenticated fixture'
    def call(obj,method,args,authorized=True):
        message={'jsonrpc':'2.0','id':1,'method':'call','params':[sid if authorized else '0'*32,obj,method,args]}
        try:
            code,_,raw=request(port,'POST','/ubus/',json.dumps(message),{'Content-Type':'application/json','Cookie':cookie if authorized else ''})
            if code!=200:return code,None
            reply=json.loads(raw)
            return code,reply.get('result') if isinstance(reply,dict) else None
        except (OSError,http.client.HTTPException,ValueError):
            # An unavailable transport cannot pass its positive check. Still
            # exercise the remaining independent objects without logging raw IO.
            return None,None
    calls=[('ponwrt.storage','inventory',{}),('ponwrt.fileshare','status',{}),('ponwrt.zerotier','status',{}),('ponwrt.connections','snapshot',{'limit':1}),('ponwrt.tls','status',{}),('ponwrt.setup','intro',{}),('ponwrt.local','usb_status',{}),('ponwrt.local','ntp_status',{}),('ponwrt.diagnostics','tools',{}),('ponwrt.wanvlan','basic_status',{}),('ponwrt.calibration','status',{}),('ponwrt.gameblock','status',{}),('ponwrt.iptv','status',{}),('ponwrt.iptv-playlist','status',{}),('ponwrt.tv','status',{}),('ponwrt.smartdns','status',{}),('ponwrt.disks','inspect',{}),('ponwrt.dae_guard','check',{'path':'/etc/dae/config.dae'})]
    failures=[]
    def verify(ok,obj,method,phase,code,result):
        if not ok:failures.append((obj,method,phase,rpc_response_summary(code,result)))
    for obj,method,args in calls:
        if not (root/'usr/libexec/rpcd'/obj).is_file():
            if obj in IPTV_RPC_OBJECTS:failures.append((obj,method,'missing mandatory provider'))
            continue
        code,r=call(obj,method,args)
        verify(code==200 and (iptv_status_valid(obj,r) if obj in IPTV_RPC_OBJECTS else not invalid_rpc_response(r)),obj,method,'valid status',code,r)
        code,r=call(obj,method,{**args,'ponwrt_unknown_field':True})
        rejected=(code==200 and iptv_unknown_argument_rejected(obj,r)) if obj in IPTV_RPC_OBJECTS else (code!=200 or invalid_rpc_response(r))
        verify(rejected,obj,method,'unknown argument rejection',code,r)
        code,r=call(obj,method,args,False)
        verify(code!=200 or not isinstance(r,list) or (bool(r) and r[0]!=0),obj,method,'anonymous ACL rejection',code,r)
    # DAE export preview is intentionally inert: no UCI, service or firewall writes.
    before={p.name:p.read_bytes() for p in (root/'etc/config').glob('*') if p.is_file() and not p.is_symlink()}
    # QA-only DAE export needs at least one MAC; DNS-only alone accepts empty MAC/whole-LAN.
    bad={'request':json.dumps({'profile':'Steam','mode':'update','strategy':'dae','whole_lan':True,'macs':[],'domains':['steamcontent.com']})}
    code,r=call('ponwrt.gameblock','preview',bad)
    verify(code==200 and isinstance(r,list) and len(r)==2 and r[0]==0 and isinstance(r[1],dict) and r[1].get('ok') is False and r[1].get('error')=='选择 1–16 个直接连接的 LAN 设备','ponwrt.gameblock','preview','empty MAC rejection',code,r)
    args={'request':json.dumps({'profile':'Steam','mode':'update','strategy':'dae','whole_lan':False,'macs':['02:00:00:00:00:01'],'domains':['steamcontent.com']})}
    code,r=call('ponwrt.gameblock','preview',args)
    verify(code==200 and isinstance(r,list) and len(r)>=2 and r[0]==0 and isinstance(r[1],dict) and r[1].get('ok') is True and r[1].get('readonly') is True,'ponwrt.gameblock','preview','inert preview',code,r)
    code,r=call('ponwrt.gameblock','preview',{**args,'ponwrt_unknown_field':1});verify(code!=200 or invalid_rpc_response(r),'ponwrt.gameblock','preview','unknown argument rejection',code,r)
    code,r=call('ponwrt.gameblock','preview',args,False);verify(code!=200 or not isinstance(r,list) or (bool(r) and r[0]!=0),'ponwrt.gameblock','preview','anonymous ACL rejection',code,r)
    if (root/'usr/libexec/rpcd/ponwrt.dae_guard').is_file():
        draft={'text':'routing {\npname(smartdns) -> must_direct\nfallback: direct\n}'}
        code,r=call('ponwrt.dae_guard','draft',draft);verify(code==200 and isinstance(r,list) and len(r)>=2 and r[0]==0 and isinstance(r[1],dict) and r[1].get('ok') is True,'ponwrt.dae_guard','draft','inert preview',code,r)
        code,r=call('ponwrt.dae_guard','draft',{**draft,'ponwrt_unknown_field':1});verify(code!=200 or invalid_rpc_response(r),'ponwrt.dae_guard','draft','unknown argument rejection',code,r)
        code,r=call('ponwrt.dae_guard','draft',draft,False);verify(code!=200 or not isinstance(r,list) or (bool(r) and r[0]!=0),'ponwrt.dae_guard','draft','anonymous ACL rejection',code,r)
    after={p.name:p.read_bytes() for p in (root/'etc/config').glob('*') if p.is_file() and not p.is_symlink()}
    if before!=after:failures.append(('UCI','read/preview','configuration changed'))
    assert not failures,failures
    print('PASS real native authenticated HTTP ubus transport fields, status and inert preview, anonymous ACL and unknown arguments rejected; no UCI changes',flush=True)

def fixture_tls(root):
    # Disposable test CA/leaf inside the isolated extracted root only. Keys
    # are never baked into the image, emitted in logs, or copied to artifacts.
    d=root/'tmp/graphite-tls-fixture';d.mkdir(mode=0o700)
    guest='/tmp/graphite-tls-fixture'
    def openssl(*args):run(root,'/usr/bin/openssl',*args,capture_output=True)
    openssl('req','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes','-sha256','-days','2','-subj','/CN=Graphite isolated test CA','-addext','basicConstraints=critical,CA:TRUE,pathlen:0','-addext','keyUsage=critical,keyCertSign,cRLSign','-keyout',guest+'/ca.key','-out',guest+'/ca.crt')
    openssl('req','-new','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes','-subj','/CN=router.lan','-keyout',guest+'/server.key','-out',guest+'/server.csr')
    (d/'extensions').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:router.lan,IP:127.0.0.1\n')
    openssl('x509','-req','-in',guest+'/server.csr','-CA',guest+'/ca.crt','-CAkey',guest+'/ca.key','-set_serial','1','-days','1','-sha256','-extfile',guest+'/extensions','-out',guest+'/server.crt')
    for n in ('ca.key','server.key'):assert (d/n).stat().st_mode&0o077==0
    openssl('verify','-CAfile',guest+'/ca.crt','-purpose','sslserver',guest+'/server.crt')
    return guest,ssl.create_default_context(cafile=str(d/'ca.crt'))

def check(root,work,out=None):
    root=Path(root);work=Path(work)
    assert os.geteuid()==0 and root!=Path('/') and (root/'etc/ponwrt-version').is_file()
    # Require the caller's isolated netns and no non-loopback interfaces.
    assert {x['ifname'] for x in json.loads(subprocess.check_output(['ip','-j','link']))}=={'lo'},'Must run in the isolated fixture netns'
    assert (root/'var').is_symlink() and os.readlink(root/'var')=='tmp'
    for name in ('var/run/ubus','var/run/rpcd','var/lock','tmp/.uci'):
        (root/name).mkdir(parents=True,exist_ok=True)
    for name,minor in [('null',3),('random',8),('urandom',9)]:
        dst=root/'dev'/name
        if not dst.exists():os.mknod(dst,0o20666,os.makedev(1,minor))
    # All writes are to a disposable copy of public firmware, not the user router.
    if (root/'usr/share/luci/menu.d/ponwrt-basic-system.json').is_file() and seed_detached_firstboot_network(root):
        value=run(root,'/sbin/uci','-q','get','network.lan.ipaddr',capture_output=True,text=True).stdout.strip()
        assert value=='192.0.2.1','detached first-boot fixture did not parse as native UCI'
        print('Detached first-boot fixture: provided only the missing synthetic network UCI file; real dispatcher dependencies still apply',flush=True)
    iptv_fixture=seed_detached_iptv_runtime(root)
    # Local QA only: QEMU linux-user RTM_GETRULE translation is unsupported.
    # The actual installed ARM64 executable remains unchanged and is first
    # exercised. Afterwards only this exact read-only query is delegated to
    # native host ip inside the *same* already-isolated loopback namespace.
    # All other arguments are forwarded to original ARM64 ip-full.
    if iptv_fixture and os.environ.get('PONWRT_LOCAL_QA_IP_RULE')=='1' and re.fullmatch('[0-9a-f]{40}',os.environ.get('PONWRT_LOCAL_EXACT_SOURCE','')):
        import shutil,hashlib
        assert os.environ.get('PONWRT_QA_PRIVATE_NS')=='1'
        assert os.readlink('/proc/self/ns/net')!=os.environ['PONWRT_QA_HOST_NETNS']
        assert {x['ifname'] for x in json.loads(subprocess.check_output(['ip','-j','link']))}=={'lo'}
        assert root.resolve().parent.parent==Path(os.environ['TMPDIR']).resolve()
        assert root.parent.name.startswith('ponwrt-web-image-')
        ip=root/'sbin/ip'
        assert ip.is_symlink() and os.readlink(ip)=='/usr/libexec/ip-full'
        arm=root/'usr/libexec/ip-full'
        original=hashlib.sha256(arm.read_bytes()).hexdigest()
        fail=subprocess.run(['chroot',str(root),'/sbin/ip','-4','rule','show'],capture_output=True,text=True)
        if fail.returncode==0:
            print('Local QA native ARM64 RTM_GETRULE succeeded without adaptation',flush=True)
        else:
            assert fail.returncode==255 and 'Cannot send dump request: Not supported' in fail.stderr,(fail.returncode,fail.stderr)
            host=subprocess.check_output(['ip','-4','rule','show'],text=True)
            assert any('lookup local' in x for x in host.splitlines()) and any('lookup main' in x for x in host.splitlines())
            print('Local QA emulator limitation: native ARM64 exit=255: '+fail.stderr.strip(),flush=True)
            print('Same isolated native x86 kernel rule dump (not fabricated):\n'+host,flush=True)
            hp=Path(shutil.which('ip')).resolve()
            assert hp.is_file()
            dep=root/'qa-local-host-ip';dep.mkdir(mode=0o755)
            shutil.copy2(hp,dep/'ip')
            loader=None
            for line in subprocess.check_output(['ldd',str(hp)],text=True).splitlines():
                paths=re.findall(r'(?<!\S)(/[^\s]+)',line)
                if not paths:continue
                src=Path(paths[0]); assert src.is_file()
                shutil.copy2(src,dep/src.name)
                if src.name=='ld-linux-x86-64.so.2':loader=src.name
            assert loader
            # Shell binary is original ARM64 busybox; explicitly invoke native
            # ELF loader only for exact argument count/values. No other host
            # queries, especially writes, can be delegated.
            ip.unlink()
            ip.write_text('#!/bin/sh\nif [ "$#" -eq 3 ] && [ "$1" = -4 ] && [ "$2" = rule ] && [ "$3" = show ]; then\n  exec /qa-local-host-ip/ld-linux-x86-64.so.2 --library-path /qa-local-host-ip /qa-local-host-ip/ip -4 rule show\nfi\nexec /usr/libexec/ip-full "$@"\n')
            ip.chmod(0o755)
            got=run(root,'/sbin/ip','-4','rule','show',capture_output=True,text=True).stdout
            assert got==host,(got,host)
            assert hashlib.sha256(arm.read_bytes()).hexdigest()==original
            print('PASS local-only exact ip -4 rule show adapter, true same-netns output; original ARM64 ELF retained for all other calls',flush=True)
    run(root,'/bin/sh','/etc/uci-defaults/99-ponwrt-graphite',capture_output=True)
    run(root,'/bin/uci' if (root/'bin/uci').is_file() else '/sbin/uci','set','luci.main.lang=zh_cn',capture_output=True)
    run(root,'/sbin/uci','commit','luci',capture_output=True)
    password='Graphite-CI-Only-2026'
    digest=subprocess.check_output(['openssl','passwd','-6','-salt','GraphiteFixture',password],text=True).strip()
    shadow=root/'etc/shadow';text=shadow.read_text()
    text,n=re.subn(r'^root:[^:]*:',f'root:{digest}:',text,flags=re.M);assert n==1
    shadow.write_text(text);shadow.chmod(0o600)
    procs=[];logs=[]
    def launch(name,*args):
        log=(work/(name+'.log')).open('wb');logs.append(log)
        p=subprocess.Popen(['chroot',str(root),*args],stdout=log,stderr=log);procs.append(p);return p
    try:
        launch('graphite-ubusd','/sbin/ubusd','-s','/var/run/ubus/ubus.sock')
        wait(lambda:(root/'var/run/ubus/ubus.sock').is_socket(),procs,'ubusd')
        if iptv_fixture:
            absent=subprocess.run(['chroot',str(root),'/bin/ubus','list','network.interface'],capture_output=True,text=True)
            assert not absent.stdout.strip(),'detached guest unexpectedly has a native netifd object before fixture registration'
        launch('graphite-rpcd','/sbin/rpcd','-s','/var/run/ubus/ubus.sock','-t','30')
        def ready():
            p=subprocess.run(['chroot',str(root),'/bin/ubus','list','session'],capture_output=True,text=True)
            if p.returncode or 'session' not in p.stdout:return False
            if iptv_fixture:
                p=subprocess.run(['chroot',str(root),'/bin/ubus','list','network.interface'],capture_output=True,text=True)
                if p.returncode or p.stdout.strip()!='network.interface':return False
            return True
        wait(ready,procs,'rpcd')
        if iptv_fixture:
            # Real native rpcd must register precisely this one read-only method.
            dump=run(root,'/bin/ubus','-t','3','call','network.interface','dump',capture_output=True,text=True)
            assert json.loads(dump.stdout)==DETACHED_IPTV_DUMP,'detached read-only netifd fixture unavailable'
            listed=run(root,'/bin/ubus','-v','list','network.interface',capture_output=True,text=True).stdout
            assert re.findall(r'^\s*"([^"\n]+)"\s*:',listed,re.M)==['dump'],'detached netifd fixture has unexpected methods'
            # Kernel routes remain genuine in the existing isolated loopback netns.
            for args in (('/sbin/ip','-4','route','show','table','all'),('/sbin/ip','-4','rule','show'),('/bin/netstat','-lnt')):
                run(root,*args,capture_output=True)
            print('Detached IPTV fixture: native rpcd read-only empty network.interface.dump, no physical ports/listeners; actual guest ip route/rule and netstat probes succeeded',flush=True)
        tls_context=None;tls_port=None;tls_args=[]
        with socket.socket() as s,socket.socket() as second:
            s.bind(('127.0.0.1',0));port=s.getsockname()[1]
            if (root/'usr/libexec/rpcd/ponwrt.tls').is_file():
                second.bind(('127.0.0.1',0));tls_port=second.getsockname()[1]
        if tls_port:
            guest,tls_context=fixture_tls(root)
            tls_args=['-s',f'127.0.0.1:{tls_port}','-C',guest+'/server.crt','-K',guest+'/server.key']
        # No procd/netifd/hardware daemons in this deliberately minimal guest.
        # Give concurrent native ubus probes enough isolated CGI slots under
        # QEMU to avoid starving the actual subsequent HTTP navigation.
        launch('graphite-uhttpd','/usr/sbin/uhttpd','-f','-h','/www','-p',f'127.0.0.1:{port}','-x','/cgi-bin','-u','/ubus','-n','16','-W','8','-N','100','-t','35','-T','45',*tls_args)
        def listener():
            try:
                with socket.create_connection(('127.0.0.1',port),.2):return True
            except OSError:return False
        wait(listener,procs,'uhttpd CGI')
        route='/cgi-bin/luci/admin/status/ponwrt-home'
        code,hdr,html=request(port,'GET',route)
        assert code in (200,403) and 'pg-login-screen' in html and 'pg-login-form' in html and 'SNAPSHOT' in html,(code,html[:1500])
        assert 'name="luci_username"' in html and 'name="luci_password"' in html and 'type="submit"' in html
        assert 'autocomplete="current-password"' in html and 'method="post"' in html
        assert '/luci-static/ponwrt/' in html and '<title>PonWrt' in html
        assert 'pg-shell' not in html,'Authentication leaked authenticated shell before login'
        post={'Content-Type':'application/x-www-form-urlencoded'}
        bad,headers,invalid=request(port,'POST',route,urllib.parse.urlencode({'luci_username':'fixture-denied','luci_password':'not-a-real-password'}),post)
        assert bad in (200,403) and 'pg-login-screen' in invalid and 'pg-login-feedback' in invalid,(bad,invalid[:1000])
        assert not any(k.lower()=='set-cookie' and 'sysauth_http=' in v and 'Max-Age=0' not in v for k,v in headers.items())
        good,headers,html=request(port,'POST',route,urllib.parse.urlencode({'luci_username':'root','luci_password':password}),post)
        cookie=next((v.split(';',1)[0] for k,v in headers.items() if k.lower()=='set-cookie' and v.startswith('sysauth_http=')),None)
        assert good in (200,302,303) and cookie,(good,html[:1000],list(headers))
        good,headers,home=request(port,'GET',route,headers={'Cookie':cookie})
        assert good==200 and 'pg-shell' in home and 'pg-global-actions' in home and 'SNAPSHOT' in home,(good,home[:1500])
        assert 'pg-login-form' not in home
        check_ordinary_rpc_transport(root,port,cookie,home)
        csrf=re.search(r'"token"\s*:\s*"([0-9a-f]+)"',home)
        assert csrf and len(csrf.group(1))>=20,'native CSRF token missing'
        diagroute='/cgi-bin/luci/admin/pon/connection-diagnostics'
        dcode,dhdr,diag=request(port,'GET',diagroute,headers={'Cookie':cookie})
        assert dcode==200 and 'pg-shell' in diag and 'connection-diagnostics' in diag and 'pg-login-form' not in diag,(dcode,diag[:800])
        dual=(root/'usr/share/luci/menu.d/ponwrt-basic-system.json').exists()
        if dual:
            for path in ('admin/ponwrt/basic/network/lan','admin/ponwrt/basic/system/security','admin/ponwrt/basic/system/security/tls','admin/system/admin/password','admin/system/admin/tls','admin/network/dhcp','admin/pon/connections','admin/network/switch-ports','admin/ponwrt/basic/system/usb/storage','admin/ponwrt/basic/system/usb/shares','admin/system/usb/mounts','admin/system/usb/shares','admin/services/smartdns'):
                code,hdr,html=request(port,'GET','/cgi-bin/luci/'+path,headers={'Cookie':cookie})
                assert code==200 and 'pg-shell' in html and 'pg-login-form' not in html and 'view' in html,(path,code)
            print('PASS real authenticated Basic and Professional independent route URLs',flush=True)
        print('PASS real extracted ARM64 uhttpd + rpcd + ubusd: unauthenticated Graphite login, invalid credential rejection, authenticated home & diagnostics route with native cookie/CSRF and independent toolbar')
        if tls_context:
            # TLS transport is independently authenticated using its public CA;
            # never disable certificate verification. Managed-start protection
            # itself is covered by the dedicated native init/guard fixtures.
            with socket.create_connection(('127.0.0.1',tls_port),5) as raw:
                try:tls_context.wrap_socket(raw,server_hostname='different.invalid')
                except ssl.SSLCertVerificationError:pass
                else:raise AssertionError('TLS certificate name mismatch accepted')
            code,headers,html=request(tls_port,'GET',route,tls_context=tls_context)
            assert code in (200,403) and 'pg-login-form' in html and 'pg-shell' not in html
            code,headers,html=request(tls_port,'POST',route,urllib.parse.urlencode({'luci_username':'root','luci_password':password}),post,tls_context=tls_context)
            c=next((v for k,v in headers.items() if k.lower()=='set-cookie' and v.startswith('sysauth_https=')),None)
            assert code in (200,302,303) and c and '; secure' in c.lower() and '; httponly' in c.lower()
            tc=c.split(';',1)[0]
            code,headers,html=request(tls_port,'GET','/cgi-bin/luci/admin/ponwrt/basic/system/security/tls',headers={'Cookie':tc},tls_context=tls_context)
            assert code==200 and 'pg-shell' in html and 'pg-login-form' not in html
            # HTTP remains independently usable without a forced redirect.
            code,headers,html=request(port,'GET',route,headers={'Cookie':cookie})
            assert code==200 and 'pg-shell' in html
            print('PASS actual ARM64 uhttpd TLS + verified CA/SAN mismatch, native HTTPS authentication Secure/HttpOnly cookie and independently usable HTTP fallback (isolated fixture)')
        if out is not None and os.environ.get('PONWRT_LIVE_BROWSER')=='1':
            # Playwright uses actual packaged assets, actual native LuCI dispatcher
            # and RPC. Missing hardware/process measurements must show unknown;
            # fixture has no external network or hardware.
            from playwright.sync_api import sync_playwright
            browser_path=os.environ['CHROMIUM']
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=browser_path,args=['--no-sandbox','--disable-dev-shm-usage'])
                context=browser.new_context(viewport={'width':1366,'height':880})
                missing={};forwarded={}
                def fixture_hardware(route):
                    # Forward native session/access/ACL and application calls
                    # to the REAL uhttpd+rpcd. Only missing device status is
                    # returned as UBUS_STATUS_NOT_FOUND (4), no synthetic stats.
                    req=route.request
                    try:batch=json.loads(req.post_data or '')
                    except (ValueError,TypeError):return route.continue_()
                    was_list=isinstance(batch,list);messages=batch if was_list else [batch]
                    if not all(isinstance(m,dict) for m in messages):return route.continue_()
                    responses=[]
                    # A detached QEMU uhttpd can leave mixed batch chunked
                    # bodies open and starve subsequent CGI. Preserve exact
                    # native request messages but forward each non-fixture
                    # RPC over its own actual closed HTTP connection. Native
                    # session ID, headers and response status are checked.
                    request_headers=req.all_headers()
                    headers={'Content-Type':'application/json','Connection':'close'}
                    for h in ('cookie','origin','referer','user-agent'):
                        if h in request_headers:headers[h]=request_headers[h]
                    for m in messages:
                        params=m.get('params',[])
                        key=tuple(params[1:3]) if m.get('method')=='call' and len(params)==4 else ('rpc',m.get('method','?'))
                        if hardware_unavailable(m):
                            missing[key]=missing.get(key,0)+1
                            responses.append({'jsonrpc':'2.0','id':m['id'],'result':[4]})
                            continue
                        try:
                            status,real_headers,raw=request(port,'POST','/ubus/',json.dumps(m),headers)
                            if status!=200:
                                return route.fulfill(status=status,content_type='application/json',body=raw)
                            response=json.loads(raw)
                            assert isinstance(response,dict) and response.get('id')==m.get('id'),key
                        except Exception:
                            print('Detached native RPC forwarding failed:',key,flush=True)
                            raise
                        forwarded[key]=forwarded.get(key,0)+1
                        responses.append(response)
                    return route.fulfill(status=200,content_type='application/json',body=json.dumps(responses if was_list else responses[0]))
                context.route(lambda url:local_ubus_url(url,port),fixture_hardware)
                page=context.new_page();errors=[]
                page.set_default_timeout(90000)
                page.set_default_navigation_timeout(90000)
                pending={}
                def describe(req):
                    path=urllib.parse.urlsplit(req.url).path
                    if path=='/ubus/':
                        try:
                            value=json.loads(req.post_data or '{}')
                            # Only RPC object/method, never args, sessions or credentials.
                            pairs=[v.get('params',[])[1:3] for v in (value if isinstance(value,list) else [value])]
                            return path+' '+str(pairs)
                        except (ValueError,TypeError):pass
                    return path
                page.on('request',lambda req:pending.__setitem__(req,describe(req)))
                page.on('requestfinished',lambda req:pending.pop(req,None))
                page.on('requestfailed',lambda req:pending.pop(req,None))
                page.on('pageerror',lambda e:errors.append(str(e)))
                entry=f'http://127.0.0.1:{port}'+route
                page.goto(entry);page.wait_for_selector('.pg-login-card')
                card=page.locator('.pg-login-card').bounding_box();assert card,card
                assert abs(card['x']+card['width']/2-683)<6 and abs(card['y']+card['height']/2-440)<24,card
                page.screenshot(path=str(Path(out)/'graphite-live-login.png'))
                page.locator('#luci_username').fill('root');page.locator('#luci_password').fill(password);page.locator('#pg-login-form button[type=submit]').click()
                page.wait_for_selector('.pg-global-actions .pg-global-button',timeout=60000)
                page.wait_for_selector('.pg-home .pg-page-header',timeout=60000)
                assert missing and forwarded,'No unavailable/actual RPC matched; refusing to claim detached fixture'
                print('Detached status fixture active:',sorted((obj,method,count) for (obj,method),count in missing.items()),flush=True)
                print('Actual native HTTP RPC forwarded:',sorted((obj,method,count) for (obj,method),count in forwarded.items()),flush=True)
                assert page.locator('.pg-toolbar .pg-page-header').count()==0
                assert page.locator('.pg-home #pg-home-state').count()==1
                page.screenshot(path=str(Path(out)/'graphite-live-home.png'))
                # The three approved toolbar controls must survive actual
                # dispatcher reloads without changing native login/ACL.
                # Home's content doesn't depend on mode, so the approved
                # global tools update it in place; the native page stays alive.
                page.get_by_role('button',name='切换界面模式').click()
                page.wait_for_function("localStorage.getItem('ponwrt.mode')==='pro'")
                assert '专业' in page.get_by_role('button',name='切换界面模式').inner_text()
                assert page.locator('.pg-home .pg-page-header').count()==1
                assert page.locator('#pg-sidebar-bottom .pg-side-stats').count()==1
                page.get_by_role('button',name='浅色主题').click()
                page.wait_for_function("document.documentElement.dataset.darkmode==='false'")
                page.screenshot(path=str(Path(out)/'graphite-live-light.png'))
                page.get_by_role('button',name='深色主题').click()
                page.wait_for_function("document.documentElement.dataset.darkmode==='true'")
                print('PASS live mode and themes (same native authenticated page)',flush=True)
                page.get_by_role('button',name='查找功能',exact=True).click()
                page.get_by_role('searchbox',name='查找功能').fill('软件包')
                assert page.locator('.pg-search-results a').count()>=1
                # Search uses authorized static menu records; no external probe.
                close=page.locator('.modal button').filter(has_text=re.compile(r'关闭|Close'))
                if close.count():close.first.click()
                else:page.evaluate("L.require('ui').then(ui=>ui.hideModal())")
                page.locator('#pg-drawer').click();assert page.locator('.pg-shell').evaluate("el=>el.classList.contains('pg-compact')")
                page.screenshot(path=str(Path(out)/'graphite-live-collapsed.png'))
                if dual:
                    assert page.locator('#pg-navigation .pg-group-toggle:visible').count()==5
                    assert page.locator('#pg-navigation .pg-nav-link:visible').count()==0
                    assert page.locator('#pg-navigation .pg-nav-link .pg-icon').count()==0
                    group=page.locator('#pg-navigation .pg-group-toggle').filter(has_text='局域网');group.focus();page.keyboard.press('Enter')
                    assert not page.locator('.pg-shell').evaluate("el=>el.classList.contains('pg-compact')")
                    assert page.locator('#pg-group-lan .pg-nav-link:visible').count()>0
                else:page.locator('#pg-drawer').click()
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
                page.screenshot(path=str(Path(out)/'graphite-live-mobile.png'))
                # A native link following the in-place controls must still
                # reach a real authenticated first-party route and retain mode/theme.
                page.set_viewport_size({'width':1366,'height':880})
                page.get_by_role('button',name='查找功能',exact=True).click()
                page.get_by_role('searchbox',name='查找功能').fill('连接诊断')
                try:
                    with page.expect_navigation(wait_until='domcontentloaded',timeout=90000) as nav:
                        page.locator('.pg-search-results a').first.click(no_wait_after=True)
                    response=nav.value;assert response is not None and response.ok
                    page.wait_for_selector('.pg-page-header',timeout=90000)
                    assert 'connection-diagnostics' in page.url and '连接诊断' in page.locator('.pg-page-header').inner_text()
                    assert page.locator('.pg-login-form').count()==0
                    assert page.evaluate("localStorage.getItem('ponwrt.mode')==='pro' && document.documentElement.dataset.darkmode==='true'")
                    print('PASS real native authenticated navigation to diagnostics and persisted controls',flush=True)
                    with page.expect_navigation(wait_until='domcontentloaded',timeout=90000) as nav:
                        page.get_by_role('button',name='切换界面模式').click(no_wait_after=True)
                    response=nav.value;assert response is not None and response.ok
                    page.wait_for_selector('.pg-page-header',timeout=90000)
                    assert 'connection-diagnostics' in page.url and page.evaluate("localStorage.getItem('ponwrt.mode')==='ordinary'")
                    assert page.locator('.pg-login-form').count()==0
                    print('PASS real native mode-dependent diagnostics reload',flush=True)
                except Exception:
                    print('Graphite live navigation failed; pending RPC paths:',list(pending.values())[:16],flush=True)
                    print('Graphite live JS errors:',errors,flush=True)
                    try:page.screenshot(path=str(Path(out)/'graphite-live-failure.png'),timeout=8000)
                    except Exception:pass
                    raise
                assert missing and forwarded, 'Detached hardware unavailable fixture or real native forwarding was not exercised'
                assert not errors,errors
                print('PASS unavailable hardware reads explicitly reported NOT_FOUND:',sorted((obj,method,count) for (obj,method),count in missing.items()),flush=True)
                print('PASS actual real HTTP RPC responses:',sorted((obj,method,count) for (obj,method),count in forwarded.items()),flush=True)
                browser.close()
            print('PASS live extracted firmware login, actual desktop/mobile LuCI entrypoint layout, native HTTP navigation and access; unavailable physical device reads only are fixture responses')
    except Exception:
        for log in logs:log.flush()
        for name in ('graphite-ubusd','graphite-rpcd','graphite-uhttpd'):
            path=work/(name+'.log')
            if path.exists():print(name+' fixture log: '+path.read_text(errors='replace')[-1000:])
        raise
    finally:
        for proc in reversed(procs):stop(proc)
        for log in logs:log.close()
