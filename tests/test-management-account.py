#!/usr/bin/env python3
"""Real native ARM64 HTTP/rpcd/UBUS/BusyBox account test in disposable netns.

Never run on a live router. Extracts previous authenticated FIT to temporary
rootfs, overlays only exact new source paths, uses synthetic fixture accounts.
"""
import argparse,hashlib,importlib.util,json,os,re,shutil,socket,subprocess,tempfile,urllib.parse
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
def load(path,name):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
H=load(BASE/'tools/apk-proxy/live-graphite.py','live')
I=load(BASE/'tools/apk-proxy/test-web-image.py','image')
PATH='admin/ponwrt/basic/system/security/password'
ROUTE='/cgi-bin/luci/'+PATH
def write(p,data,mode=0o644):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data);p.chmod(mode)
def synthetic_hash(pw):
 return subprocess.check_output(['openssl','passwd','-6','-salt','PonWrtQA','-stdin'],input=pw+'\n',text=True).strip()
def main():
 p=argparse.ArgumentParser();p.add_argument('image',type=Path);p.add_argument('dispatcher',type=Path);p.add_argument('--sha256',required=True);p.add_argument('--installed',action='store_true');a=p.parse_args()
 assert os.geteuid()==0 and {x['ifname'] for x in json.loads(subprocess.check_output(['ip','-j','link']))}=={'lo'},'isolated loopback fixture only'
 assert hashlib.sha256(a.image.read_bytes()).hexdigest()==a.sha256
 with tempfile.TemporaryDirectory(prefix='ponwrt-account-test-') as d:
  work=Path(d);root=work/'root';I.extract_image(a.image,work,root)
  assert (root/'etc/ponwrt-version').is_file()
  newfiles=['usr/lib/lua/luci/ponwrt_account.lua','usr/libexec/rpcd/ponwrt.account','usr/share/rpcd/acl.d/luci-app-ponwrt-account.json','www/luci-static/resources/view/ponwrt/basic/system/password.js','www/luci-static/resources/view/ponwrt/basic/system/general.js']
  for rel in newfiles:
   target=root/rel;source=BASE/'overlay'/rel
   if a.installed:assert target.is_file() and target.read_bytes()==source.read_bytes(),rel
   else:target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
  dispatch=root/'usr/share/ucode/luci/dispatcher.uc'
  if a.installed:assert dispatch.read_bytes()==a.dispatcher.read_bytes()
  else:shutil.copy2(a.dispatcher,dispatch)
  menu=root/'usr/share/luci/menu.d/ponwrt-basic-system.json';menus=json.loads(menu.read_text())
  if a.installed:assert menus[PATH]['title']=='我的账号' and 'luci-app-ponwrt-account' in menus[PATH]['depends']['acl']
  else:
   menus[PATH]['title']='我的账号';menus[PATH]['depends']['acl'].append('luci-app-ponwrt-account');write(menu,json.dumps(menus,ensure_ascii=False))
  (root/'tmp').mkdir(exist_ok=True)
  for n in ('var/run/ubus','var/run/rpcd','var/lock','tmp/.uci'):(root/n).mkdir(parents=True,exist_ok=True)
  for n,minor in (('null',3),('urandom',9)):
   dev=root/'dev'/n
   if not dev.exists():os.mknod(dev,0o20666,os.makedev(1,minor))
  H.seed_detached_firstboot_network(root)
  system=root/'etc/config/system'
  write(system,"config system 'sys0'\n option hostname 'qa-router'\n option zonename 'UTC'\n option timezone 'UTC0'\n option description 'fixture-retained'\nconfig timeserver 'ntp'\n option enabled '1'\n option enable_server '0'\n option use_dhcp '1'\n list server 'pool.ntp.org'\n",0o600)

  # Only fixture credentials below; never log passwords or native session IDs.
  old='Fixture-old-Password7!';new='Fixture-new-Password8!'
  selfold='Fixture-current-user9!';selfnew='Fixture-my-own-new9!';readpw='Fixture-read-user6!'
  passwd=root/'etc/passwd';shadow=root/'etc/shadow';rp=root/'etc/config/rpcd'
  pwbytes=passwd.read_text()
  write(passwd,pwbytes+"fixture_self:x:1201:1201:Fixture:/tmp:/bin/ash\nfixture_reader:x:1202:1202:Fixture:/tmp:/bin/ash\n",0o644)
  raw=shadow.read_text();raw,count=re.subn(r'(?m)^root:[^:]*:',lambda _: 'root:'+synthetic_hash(old)+':',raw);assert count==1
  raw+="fixture_self:"+synthetic_hash(selfold)+":1:0:99999:7:::\nfixture_reader:"+synthetic_hash(readpw)+":1:0:99999:7:::\n"
  write(shadow,raw,0o600)
  data=rp.read_text()+"""
config login 'fixture_self'
 option username 'fixture_self'
 option password '$p$fixture_self'
 list read '*'
 list write 'luci-app-ponwrt-account'

config login 'fixture_reader'
 option username 'fixture_reader'
 option password '$p$fixture_reader'
 list read '*'

config login 'fixture_rpc_only'
 option username 'rpc_collision'
 option password '!'

config policy 'policy'
 option enabled '1'
 option pw_length '12'
 option digits '1'
 option uc_lc '1'
 option special_characters '1'
"""
  write(rp,data,0o600)
  H.run(root,'/bin/sh','/etc/uci-defaults/99-ponwrt-graphite',capture_output=True)
  procs=[];logs=[]
  def launch(name,*args):
   log=(work/name).open('wb');logs.append(log);proc=subprocess.Popen(['chroot',str(root),*args],stdout=log,stderr=log);procs.append(proc);return proc
  try:
   launch('ubusd.log','/sbin/ubusd','-s','/var/run/ubus/ubus.sock')
   H.wait(lambda:(root/'var/run/ubus/ubus.sock').is_socket(),procs,'ubusd')
   launch('rpcd.log','/sbin/rpcd','-s','/var/run/ubus/ubus.sock','-t','35')
   def ready():
    x=subprocess.run(['chroot',str(root),'/bin/ubus','list','ponwrt.account'],capture_output=True,text=True);return x.returncode==0 and x.stdout.strip()=='ponwrt.account'
   H.wait(ready,procs,'account RPC')
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   launch('uhttpd.log','/usr/sbin/uhttpd','-f','-h','/www','-p',f'127.0.0.1:{port}','-x','/cgi-bin','-u','/ubus','-n','16','-T','45')
   def listener():
    try:
     with socket.create_connection(('127.0.0.1',port),.3):return True
    except OSError:return False
   H.wait(listener,procs,'uhttpd')
   def login(user,pw,otp=None):
    values={'luci_username':user,'luci_password':pw}
    if otp is not None:values['qa_token']=otp
    code,headers,body=H.request(port,'POST',ROUTE,urllib.parse.urlencode(values),{'Content-Type':'application/x-www-form-urlencoded'})
    c=next((v.split(';',1)[0].split('=',1)[1] for k,v in headers.items() if k.lower()=='set-cookie' and v.startswith('sysauth_http=') and re.fullmatch('[0-9a-f]{32}',v.split(';',1)[0].split('=',1)[1])),None)
    return c,code,body
   def call(session,method,args=None):
    msg={'jsonrpc':'2.0','id':1,'method':'call','params':[session or '0'*32,'ponwrt.account',method,args or {}]}
    c,_,raw=H.request(port,'POST','/ubus/',json.dumps(msg),{'Content-Type':'application/json','Cookie':'sysauth_http='+session if session else ''})
    if c!=200:return None
    r=json.loads(raw).get('result')
    if not (isinstance(r,list) and len(r)==2 and r[0]==0):
     return None
    return r[1]
   def good(session,method,args=None):return (call(session,method,args) or {}).get('ok') is True
   def denied(session,method,args=None):return not good(session,method,args)
   def state(s):return call(s,'status') or {}
   # Actual native system UCI draft and revert through authenticated HTTP.
   # Do not exercise setLocaltime here: the WSL kernel clock is not namespaced.
   def rpc_raw(session,obj,method,args={}):
    msg={'jsonrpc':'2.0','id':1,'method':'call','params':[session,obj,method,args]}
    c,_,raw=H.request(port,'POST','/ubus/',json.dumps(msg),{'Content-Type':'application/json','Cookie':'sysauth_http='+session})
    assert c==200;result=json.loads(raw).get('result');assert isinstance(result,list) and result[0]==0,(obj,method)
    return result[1] if len(result)==2 else {}
   account=root/'etc/config/ponwrt_account'
   root_sid,_,_=login('root',old);assert root_sid,'root native login'
   s=state(root_sid)
   if not s.get('ok'):
    direct=subprocess.run(['chroot',str(root),'/usr/libexec/rpcd/ponwrt.account','call','status'],input=json.dumps({'ubus_rpc_session':root_sid}),capture_output=True,text=True)
    print('QA direct account status',direct.returncode,sorted(json.loads(direct.stdout)) if direct.returncode==0 and direct.stdout.strip().startswith('{') else 'no-json', 'stderr class',('bad-argument' if 'bad argument' in direct.stderr else 'other'),flush=True)
   assert s=={'ok':True,'username':'root','alias':'root','passwordSupported':True,'aliasSupported':True,'aliasConflict':False},('native session/account status',s.get('error'),sorted(s),{k:s.get(k) for k in ('ok','passwordSupported','aliasSupported','aliasConflict')})
   zone=rpc_raw(root_sid,'luci','getTimezones');tz=zone['Asia/Shanghai']['tzstring'];assert isinstance(tz,str) and tz
   assert rpc_raw(root_sid,'luci','getUnixtime')['result']>0
   saved=system.read_bytes()
   rpc_raw(root_sid,'uci','set',{'config':'system','section':'sys0','values':{'hostname':'qa-newrouter','zonename':'Asia/Shanghai','timezone':tz}})
   rpc_raw(root_sid,'uci','set',{'config':'system','section':'ntp','values':{'enable_server':'1','interface':'lan','server':['192.0.2.53','pool.ntp.org']}})
   draft=rpc_raw(root_sid,'uci','get',{'config':'system','section':'sys0'})['values']
   assert draft['hostname']=='qa-newrouter' and draft['zonename']=='Asia/Shanghai' and draft['timezone']==tz and draft['description']=='fixture-retained'
   ntp=rpc_raw(root_sid,'uci','get',{'config':'system','section':'ntp'})['values']
   assert ntp['enable_server']=='1' and ntp['interface']=='lan' and ntp['server']==['192.0.2.53','pool.ntp.org'] and ntp['use_dhcp']=='1'
   assert system.read_bytes()==saved,'draft not committed'
   # A separate authenticated session must see only committed config. Destroy
   # the draft session (no host procd/reload, no kernel clock alteration).
   fresh,_,_=login('root',old);assert fresh
   assert rpc_raw(fresh,'uci','get',{'config':'system','section':'sys0'})['values']['hostname']=='qa-router'
   H.run(root,'/bin/ubus','call','session','destroy',json.dumps({'ubus_rpc_session':root_sid}),capture_output=True)
   assert denied(root_sid,'status') and system.read_bytes()==saved
   root_sid=fresh
   n=rpc_raw(root_sid,'ponwrt.local','ntp_status');assert isinstance(n.get('running'),bool) and isinstance(n.get('server'),bool)
   print('PASS actual native timezone/time read, system/NTP UCI authenticated isolated draft and discard, preserved unrelated settings; no kernel time mutation')
   assert denied(None,'status') and denied(None,'alias',{'alias':'bad_alias','old':old})
   assert denied(root_sid,'alias',{'alias':'bad_alias','old':'wrong'}),'wrong password'
   assert denied(root_sid,'alias',{'alias':'fixture_reader','old':old}),'Unix+RPC collision'
   assert denied(root_sid,'alias',{'alias':'rpc_collision','old':old}),'RPC-only collision'
   assert denied(root_sid,'alias',{'alias':'bad_alias','old':old,'username':'fixture_self'}),'reject caller-selected target'
   assert not account.exists()
   ro,_,_=login('fixture_reader',readpw);assert ro,'native readonly login'
   assert state(ro).get('username')=='fixture_reader' and state(ro).get('alias')=='fixture_reader'
   assert denied(ro,'alias',{'alias':'notallowed','old':readpw}) and denied(ro,'password',{'old':readpw,'new':selfnew,'confirm':selfnew})
   ss,_,_=login('fixture_self',selfold);assert ss,'native nonroot own account login'
   assert state(ss).get('username')=='fixture_self' and state(ss).get('passwordSupported') is True and state(ss).get('aliasSupported') is False
   # Malicious JSON ubus_rpc_session must be replaced by native HTTP transport.
   assert denied(ss,'alias',{'alias':'notallowed','old':old,'ubus_rpc_session':root_sid}),'nonroot cannot spoof root native session'
   assert not account.exists()
   before=shadow.read_text().splitlines()
   assert good(ss,'password',{'old':selfold,'new':selfnew,'confirm':selfnew}),'nonroot native own password change'
   assert login('fixture_self',selfold)[0] is None and login('fixture_self',selfnew)[0]
   after=shadow.read_text().splitlines()
   assert [x for x in after if not x.startswith('fixture_self:')]==[x for x in before if not x.startswith('fixture_self:')]
   assert good(root_sid,'alias',{'alias':'managed_fixture','old':old}),'atomic alias update'
   assert account.stat().st_uid==0 and account.stat().st_mode&0o777==0o600
   assert state(root_sid).get('alias')=='managed_fixture'
   alias_sid,_,_=login('managed_fixture',old);assert alias_sid and state(alias_sid).get('username')=='root'
   assert login('root',old)[0],'unchanged root recovery'
   assert denied(root_sid,'password',{'old':'wrong','new':new,'confirm':new})
   assert denied(root_sid,'password',{'old':old,'new':new,'confirm':'different'})
   assert denied(root_sid,'password',{'old':old,'new':'short','confirm':'short'})
   assert denied(root_sid,'password',{'old':old,'new':'longlowercasepassword','confirm':'longlowercasepassword'}),'retain native policy'
   assert denied(root_sid,'password',{'old':old,'new':new,'confirm':new,'username':'fixture_self'})
   # Real native password helper failure leaves original hash and login.
   timeout=root/'usr/bin/timeout';assert timeout.is_symlink();target=os.readlink(timeout);timeout.unlink()
   write(timeout,'#!/bin/sh\nexit 1\n',0o755);prior=shadow.read_bytes()
   fail=call(root_sid,'password',{'old':old,'new':new,'confirm':new})
   timeout.unlink();timeout.symlink_to(target)
   assert fail=={'ok':False,'error':'password_failed'} and shadow.read_bytes()==prior and login('root',old)[0]

   # Root-specific actual native login challenge. Alias must be canonicalized
   # BEFORE the plugin's check AND verify, not create a second native account.
   uuid='b'*32
   plugin=root/'usr/share/ucode/luci/plugins/auth/login'/f'{uuid}.uc'
   write(plugin,"return {check:(http,user)=>({required:user=='root',fields:[{name:'qa_token',label:'QA challenge'}]}),verify:(http,user)=>({success:user=='root'&&http.formvalue('qa_token')=='qa-confirm'})};\n")
   write(root/'etc/config/luci_plugins',f"config global 'global'\n option enabled '1'\n option auth_login_enabled '1'\nconfig plugin '{uuid}'\n option enabled '1'\n")
   challenged,code,body=login('managed_fixture',old);assert challenged is None and 'qa_token' in body,'alias must not bypass native root plugin'
   challenged,_,_=login('root',old);assert challenged is None,'root plugin still required'
   active,_,_=login('managed_fixture',old,'qa-confirm');assert active,'alias with native root plugin'
   assert state(active).get('username')=='root'
   before=shadow.read_text().splitlines()
   assert good(active,'password',{'old':old,'new':new,'confirm':new}),'root native passwd verification'
   after=shadow.read_text().splitlines()
   assert [x for x in after if not x.startswith('root:')]==[x for x in before if not x.startswith('root:')]
   assert login('managed_fixture',old,'qa-confirm')[0] is None and login('root',old,'qa-confirm')[0] is None
   assert login('root',new,'qa-confirm')[0] and login('managed_fixture',new,'qa-confirm')[0]
   assert state(active).get('ok') is True,'existing verified session preserved'
   # External collision cannot redirect a real native login to root.
   write(rp,data+"\nconfig login 'late_collision'\n option username 'managed_fixture'\n option password '!'\n",0o600)
   assert login('managed_fixture',new,'qa-confirm')[0] is None,'late native collision fail closed'
   assert login('root',new,'qa-confirm')[0],'root recovery after collision'
   write(rp,data,0o600)
   assert good(active,'alias',{'alias':'root','old':new}) and login('managed_fixture',new,'qa-confirm')[0] is None
   assert login('root',new,'qa-confirm')[0]
   # An unsafe alias path cannot overwrite a different file.
   account.unlink();target=root/'etc/config/qa-held';write(target,'fixture-retained\n',0o600);account.symlink_to('qa-held')
   assert denied(active,'alias',{'alias':'unsafe_fixture','old':new}) and target.read_text()=='fixture-retained\n'
   account.unlink();write(account,"config account 'main'\n\toption alias 'root'\n",0o600)
   # Destroy the actual native session, not merely a frontend token.
   H.run(root,'/bin/ubus','call','session','destroy',json.dumps({'ubus_rpc_session':active}),capture_output=True)
   assert denied(active,'status') and denied(active,'alias',{'alias':'post_logout','old':new})
   assert passwd.read_text()==pwbytes+"fixture_self:x:1201:1201:Fixture:/tmp:/bin/ash\nfixture_reader:x:1202:1202:Fixture:/tmp:/bin/ash\n"
   # No plaintext fixture passwords in daemon logs or persisted alias config.
   for file in (work/'rpcd.log',work/'ubusd.log',work/'uhttpd.log',account):
    bytes_=file.read_bytes();assert all(x.encode() not in bytes_ for x in (old,new,selfold,selfnew,readpw))
   print('PASS actual native LuCI login/ubus ACL, session spoof/expiry, own Unix password, atomic alias/collision/root recovery, real auth plugin/2FA and no logged secrets')
  finally:
   for proc in reversed(procs):H.stop(proc)
   for log in logs:log.close()
if __name__=='__main__':main()
