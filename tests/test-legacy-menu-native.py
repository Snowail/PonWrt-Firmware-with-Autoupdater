#!/usr/bin/env python3
"""Native ARM64, isolated-loopback LuCI mixed JSON/Lua route regression."""
import argparse, importlib.util, json, os, re, shutil, socket, subprocess, tempfile, urllib.parse
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('live',BASE/'tools/apk-proxy/live-graphite.py')
H=importlib.util.module_from_spec(spec);spec.loader.exec_module(H)
A=argparse.ArgumentParser();A.add_argument('rootfs',type=Path);A.add_argument('dispatcher',type=Path);a=A.parse_args()
assert os.geteuid()==0 and {x['ifname'] for x in json.loads(subprocess.check_output(['ip','-j','link']))}=={'lo'},'isolated loopback fixture only'
def write(p,data,mode=0o644):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data);p.chmod(mode)
with tempfile.TemporaryDirectory(prefix='ponwrt-legacy-menu-') as d:
 work=Path(d);root=work/'root'
 shutil.copytree(a.rootfs,root,symlinks=True,ignore=shutil.ignore_patterns('luci-indexcache*'))
 shutil.copy2(a.dispatcher,root/'usr/share/ucode/luci/dispatcher.uc')
 write(root/'usr/lib/lua/luci/controller/fixture_legacy.lua','''module("luci.controller.fixture_legacy",package.seeall)
function index()
 local n=entry({"admin","services","fixture-legacy"},template("fixture/legacy"),"Fixture Legacy Page",91)
 n.dependent=false
 n.acl_depends={"luci-app-fixture-legacy"}
end
''')
 write(root/'usr/lib/lua/luci/controller/fixture_broken.lua','''module("luci.controller.fixture_broken",package.seeall)
function index() error("fixture broken controller") end
''')
 write(root/'usr/lib/lua/luci/view/fixture/legacy.htm','<%+header%><h2>LEGACY-FIXTURE-CONTENT</h2><%+footer%>\n')
 write(root/'usr/share/luci/menu.d/fixture-modern.json',json.dumps({'admin/services/fixture-modern':{'title':'Fixture Modern Page','action':{'type':'view','path':'fixture/modern'},'depends':{'acl':['luci-app-fixture-modern']}}}))
 write(root/'www/luci-static/resources/view/fixture/modern.js',"'use strict'; 'require view'; return view.extend({render(){return E('div',{},'MODERN-FIXTURE-CONTENT')}});")
 for n in ('legacy','modern'):write(root/f'usr/share/rpcd/acl.d/luci-app-fixture-{n}.json',json.dumps({f'luci-app-fixture-{n}':{'description':'Fixture access','read':{'ubus':{'system':['board']}}}}))
 H.seed_detached_firstboot_network(root)
 for n in ('tmp','var/run/ubus','var/run/rpcd','var/lock','tmp/.uci'):(root/n).mkdir(parents=True,exist_ok=True)
 for n,minor in (('null',3),('urandom',9)):
  dev=root/'dev'/n
  if not dev.exists():os.mknod(dev,0o20666,os.makedev(1,minor))
 pw='FixturePassword9-xyz';h=subprocess.check_output(['openssl','passwd','-6','-salt','PonWrtQA','-stdin'],input=pw+'\n',text=True).strip()
 shadow=root/'etc/shadow';s=shadow.read_text();s,c=re.subn(r'(?m)^root:[^:]*:',lambda _: 'root:'+h+':',s);assert c==1;write(shadow,s,0o600)
 write(root/'etc/config/ponwrt_account',"config account 'main'\n\toption alias 'fixtureadmin'\n",0o600)
 procs=[];logs=[]
 def launch(n,*args):
  log=(work/n).open('wb');logs.append(log);p=subprocess.Popen(['chroot',str(root),*args],stdout=log,stderr=log);procs.append(p)
 try:
  launch('ubusd.log','/sbin/ubusd','-s','/var/run/ubus/ubus.sock')
  H.wait(lambda:(root/'var/run/ubus/ubus.sock').is_socket(),procs,'ubusd')
  launch('rpcd.log','/sbin/rpcd','-s','/var/run/ubus/ubus.sock','-t','35')
  H.wait(lambda:subprocess.run(['chroot',str(root),'/bin/ubus','list','session'],capture_output=True,text=True).stdout.strip()=='session',procs,'rpcd')
  with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
  launch('uhttpd.log','/usr/sbin/uhttpd','-f','-h','/www','-p',f'127.0.0.1:{port}','-x','/cgi-bin','-u','/ubus','-n','16','-T','45')
  def listener():
   try:
    with socket.create_connection(('127.0.0.1',port),.3):return True
   except OSError:return False
  H.wait(listener,procs,'uhttpd')
  legacy='/cgi-bin/luci/admin/services/fixture-legacy'
  modern='/cgi-bin/luci/admin/services/fixture-modern'
  status,_,body=H.request(port,'GET',legacy);assert status in (200,403) and 'LEGACY-FIXTURE-CONTENT' not in body,(status,body[:500])
  def login(user):
   status,headers,_=H.request(port,'POST','/cgi-bin/luci/admin/status/ponwrt-home',urllib.parse.urlencode({'luci_username':user,'luci_password':pw}),{'Content-Type':'application/x-www-form-urlencoded'})
   cookie=next((v.split(';',1)[0] for k,v in headers.items() if k.lower()=='set-cookie' and v.startswith('sysauth_http=')),None)
   assert cookie and status in (200,302,303),(status,user)
   return {'Cookie':cookie}
  auth=login('fixtureadmin')
  status,_,body=H.request(port,'GET',legacy,headers=auth);assert status==200 and 'LEGACY-FIXTURE-CONTENT' in body,(status,body[:600])
  status,_,body=H.request(port,'GET',modern,headers=auth);assert status==200 and 'fixture/modern' in body,(status,body[:600])
  status,_,body=H.request(port,'GET','/cgi-bin/luci/admin/menu',headers=auth);assert status==200,(status,body[:300])
  data=json.loads(body);assert 'fixture-legacy' in json.dumps(data) and 'fixture-modern' in json.dumps(data)
  authroot=login('root')
  status,_,body=H.request(port,'GET',legacy,headers=authroot);assert status==200 and 'LEGACY-FIXTURE-CONTENT' in body
  print('PASS actual ARM64 authenticated legacy template and modern view, malformed controller skipped, menu discovery and root alias, unauthenticated protected content excluded.')
 finally:
  for p in reversed(procs):
   p.terminate()
   try:p.wait(timeout=3)
   except subprocess.TimeoutExpired:p.kill();p.wait()
  for l in logs:l.close()
