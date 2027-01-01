#!/usr/bin/env python3
"""Actual native LuCI loader and shared Graphite, RPC isolated, desktop/mobile."""
import argparse,copy,json,urllib.parse,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from graphite_shell_fixture import template_shell,complete_menu

BASIC='admin/ponwrt/basic/system/security/tls';PRO='admin/system/admin/tls'
MODULE='view.ponwrt.basic.system.tls'
FP=':'.join(['AB']*32);LEAF=':'.join(['CD']*32)
SPEC={'names':['router.lan','router'],'ips':['10.0.0.1','fd00::1'],'listeners':['10.0.0.1:443','[fd00::1]:443']}
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--staged',type=Path,required=True);p.add_argument('--shared',type=Path,required=True);p.add_argument('--chromium',required=True);a=p.parse_args()
 menu=complete_menu(a.rootfs,a.staged);native=a.rootfs/'www';shared=a.shared/'www';staged=a.staged/'www'
 fixture={'ro':False,'pro':False,'secure':False,'status':{}}
 calls=[];errors=[]
 def initial(time=True):return {'ok':True,'mode':'available','time':time,'eligible':True,'candidate':copy.deepcopy(SPEC),'clock':'2026-12-28 UTC'}
 def managed(redirect=False):return {**initial(),'mode':'managed','guard':True,'listener_ready':True,'changed':False,'profile':copy.deepcopy(SPEC),'redirect':redirect,'ca_renewable':True,'ca':{'fingerprint':FP,'expires':'Dec 2036'},'leaf':{'fingerprint':LEAF,'expires':'Dec 2027'}}
 def respond(x):
  if x['method']=='list':return {'jsonrpc':'2.0','id':x.get('id'),'result':{}}
  _,obj,m,arg=x['params'];arg=arg or {};calls.append((obj,m,arg));out={}
  if obj=='session' and m=='access':out={'access':not fixture['ro']}
  elif obj=='ponwrt.tls' and m=='status':out=copy.deepcopy(fixture['status'])
  elif obj=='ponwrt.tls' and m=='enable':
   assert arg=={'accept':True} and not fixture['ro'];fixture['status']=managed();out={'ok':True}
  elif obj=='ponwrt.tls' and m=='renew':assert arg=={'accept':True};out={'ok':True}
  elif obj=='ponwrt.tls' and m=='redirect':assert arg.get('accept') is True and isinstance(arg.get('enable'),bool);fixture['status']=managed(arg['enable']);out={'ok':True}
  elif obj=='ponwrt.tls' and m=='ca_public':out={'ok':True,'fingerprint':FP,'pem':'-----BEGIN CERTIFICATE-----\nAQIDBA==\n-----END CERTIFICATE-----\n'}
  elif obj=='system' and m=='board':out={'model':'Fixture','board_name':'fixture','release':{'version':'fixture'}}
  elif obj=='system' and m=='info':out={'memory':{'total':256*1048576,'available':160*1048576},'uptime':64000}
  elif obj=='network.interface' and m=='dump':out={'interface':[]}
  elif obj=='uci' and m=='get':out={'values':{}}
  return {'jsonrpc':'2.0','id':x.get('id'),'result':[0,out]}
 def html():
  r=PRO if fixture['pro'] else BASIC
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+r,'documentroot':'/www','requestpath':r.split('/'),'dispatchpath':r.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':fixture['ro']},'apply_rollback':90}
  return template_shell(a.shared,env,MODULE,'pro' if fixture['pro'] else 'ordinary')
 def handle(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path=='/fixture':return r.fulfill(content_type='text/html; charset=utf-8',body=html())
  if path=='/ubus/':
   x=json.loads(r.request.post_data);y=[respond(z)for z in x]if isinstance(x,list)else respond(x)
   return r.fulfill(content_type='application/json',body=json.dumps(y))
  if path=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');f=next((z for z in [shared/rel,staged/rel,native/rel] if z.is_file()),None)
   # Explicit candidate view even before integration commit is cherry-picked.
   if rel.endswith('view/ponwrt/basic/system/tls.js'):f=staged/rel
   if f:return r.fulfill(content_type='text/javascript'if f.suffix=='.js'else'text/css'if f.suffix=='.css'else'image/svg+xml'if f.suffix=='.svg'else'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  c=b.new_context(accept_downloads=True,ignore_https_errors=True);c.route('**/*',handle)
  def page(s,ro=False,pro=False,secure=False,width=1440):
   fixture.update(ro=ro,pro=pro,secure=secure,status=copy.deepcopy(s));calls.clear();q=c.new_page();q.on('pageerror',lambda e:errors.append(str(e)));q.set_viewport_size({'width':width,'height':950});q.set_default_timeout(60000)
   q.goto(('https'if secure else'http')+'://ponwrt.test/fixture')
   try:q.wait_for_selector('.pg-page-header h2')
   except Exception:
    print('TLS page load failed', s, 'errors',errors, 'view',q.locator('#view').inner_text(),flush=True);raise
   return q
  def button(q,n):return q.get_by_role('button',name=n,exact=True)
  def writes():return [x for x in calls if x[0]=='ponwrt.tls' and x[1]in('enable','renew','redirect')]
  q=page(initial(False),width=390);assert button(q,'生成并启用本机 HTTPS').is_disabled();assert not writes();q.close()
  q=page(initial(),width=1440);button(q,'生成并启用本机 HTTPS').click();button(q,'确认').click();assert not writes()
  q.locator('.modal input[type=checkbox]').check();button(q,'确认').click();button(q,'下载根公钥 .cer').wait_for();assert writes()==[('ponwrt.tls','enable',{'accept':True})]
  assert q.get_by_role('switch',name='HTTP 自动跳转').is_disabled() # HTTP is never enough for redirect.
  with q.expect_download() as d:button(q,'下载根公钥 .cer').click()
  dl=d.value;assert dl.suggested_filename=='PonWrt-Management-CA.cer' and Path(dl.path()).read_bytes()==b'\x01\x02\x03\x04'
  assert [x for x in calls if x[0]=='ponwrt.tls' and x[1]=='ca_public']==[('ponwrt.tls','ca_public',{})]
  q.close()
  # TV-only CA: public root download available without managing uhttpd.
  q=page({**initial(),'ca_available':True,'ca':{'fingerprint':FP,'expires':'Dec 2036'}},width=390)
  assert button(q,'生成并启用本机 HTTPS').count() and button(q,'下载根公钥 .cer').count()
  with q.expect_download() as d:button(q,'下载根公钥 .cer').click()
  assert d.value.suggested_filename=='PonWrt-Management-CA.cer' and not writes()
  q.close()
  q=page(managed(),pro=True,secure=True,width=390);assert not button(q,'启用自动跳转').is_disabled()
  button(q,'启用自动跳转').click();q.locator('.modal input[type=checkbox]').check();button(q,'确认').click();button(q,'关闭自动跳转').wait_for();assert writes()==[('ponwrt.tls','redirect',{'enable':True,'accept':True})];q.close()
  q=page({**managed(True),'time':False,'fault':True},width=390);assert not q.get_by_role('switch',name='HTTP 自动跳转').is_disabled()
  q.get_by_role('switch',name='HTTP 自动跳转').click();q.locator('.modal input[type=checkbox]').check();button(q,'确认').click();q.wait_for_function("document.querySelector('[role=switch][aria-label=\"HTTP 自动跳转\"]')?.getAttribute('aria-checked')==='false'");assert writes()[-1]==('ponwrt.tls','redirect',{'enable':False,'accept':True});q.close()
  for s,ro in [(managed(),True),({**initial(),'mode':'external'},False),({**initial(),'candidate_error':'topology','eligible':False},False)]:
   q=page(s,ro=ro,width=390);assert not writes()
   assert q.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
   if ro:assert button(q,'手动续签服务器证书').is_disabled()
   if s['mode']=='external':assert not button(q,'生成并启用本机 HTTPS').count()
   if s.get('candidate_error'):assert button(q,'生成并启用本机 HTTPS').is_disabled()
   q.close()
  assert not errors,errors;b.close()
 print('PASS actual LuCI Graphite management TLS Basic/Pro mobile/desktop: trusted time, explicit consent, public DER-only download, HTTP-only no redirect, HTTPS opt-in, fallback, ACL/custom/topology and layout.')
if __name__=='__main__':main()
