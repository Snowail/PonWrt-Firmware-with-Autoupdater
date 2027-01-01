#!/usr/bin/env python3
"""Exercise optional, untouched native Samba4 LuCI through Graphite.
The exact locally available upstream application is passed explicitly; only
device/UCI/file observations are synthetic. No service is installed or started.
"""
from pathlib import Path
import argparse,json,urllib.parse
from playwright.sync_api import sync_playwright
from graphite_shell_fixture import template_shell,complete_menu,translations

p=argparse.ArgumentParser()
for k in ('rootfs','samba-source','qemu','chromium'):p.add_argument('--'+k,type=Path,required=True)
a=p.parse_args();root=a.rootfs.resolve();shared=Path(__file__).resolve().parents[1]/'overlay'
source=a.samba_source.resolve()
menu=complete_menu(root,shared)
entry=json.loads((source/'root/usr/share/luci/menu.d/luci-app-samba4.json').read_text())
S='admin/nas/samba4'
assert entry[S]['action']=={'type':'view','path':'samba4'}
assert entry[S]['depends']['acl']==['luci-app-samba4'] and entry[S]['depends']['uci']=={'samba4':True}
nas=menu['children']['admin']['children']['nas']
nas['satisfied']=True
nas['children']['samba4']={**entry[S],'satisfied':True,'children':{}}
view=source/'htdocs/luci-static/resources/view/samba4.js'
assert view.is_file()
tr=translations(a.qemu,root);calls=[];errors=[]
def respond(msg):
 if msg.get('method')=='list':return {'jsonrpc':'2.0','id':msg.get('id'),'result':{}}
 _,obj,method,argv=msg['params'];argv=argv or {};calls.append((obj,method,argv));d={};code=0
 if obj=='session' and method=='access':d={'access':True}
 elif obj=='file' and method=='stat':
  if argv.get('path') in ('/sbin/block','/etc/config/fstab'):d={'type':'file'}
  else:code=4
 elif obj=='file' and method=='exec':
  assert argv.get('command')=='/usr/sbin/smbd' and argv.get('params')==['-V'],argv
  d={'code':0,'stdout':'Version 4.20.0\\n','stderr':''}
 elif obj=='file' and method=='read':
  if argv.get('path')=='/etc/samba/smb.conf.template':d={'data':'[global]\\nworkgroup = |WORKGROUP|\\n'}
 elif obj=='uci' and method=='get':
  if argv.get('config')=='samba4':d={'values':{'cfg01':{'.name':'cfg01','.type':'samba','.anonymous':True,'interface':'lan','workgroup':'WORKGROUP','description':'Samba fixture'},'cfg02':{'.name':'cfg02','.type':'sambashare','.anonymous':True,'name':'USB','path':'/mnt/media','read_only':'yes','guest_ok':'no'}}}
  else:d={'values':{}}
 elif obj=='uci' and method=='changes':d={'changes':{}}
 elif obj=='luci' and method=='getFeatures':d={'apk':True}
 elif obj=='luci-rpc' and method=='getNetworkDevices':d={}
 elif obj=='network.interface' and method=='dump':d={'interface':[{'interface':'lan','up':True,'l3_device':'br-lan','proto':'static'}]}
 elif method in ('set','add','delete','apply','confirm','write'):raise AssertionError('unexpected write '+str((obj,method)))
 return {'jsonrpc':'2.0','id':msg.get('id'),'result':[code,d]}
def html():
 env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+S,'documentroot':'/www','requestpath':S.split('/'),'dispatchpath':S.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'0'*32,'token':'fixture','nodespec':{'satisfied':True,'readonly':False},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
 return template_shell(shared,env,'view.samba4','pro','dark').replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
def handle(r):
 u=urllib.parse.urlsplit(r.request.url);q=u.path
 if u.hostname!='ponwrt.test':return r.abort()
 if q=='/cgi-bin/luci/'+S:return r.fulfill(content_type='text/html; charset=utf-8',body=html())
 if q=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
 if q=='/fixture-translations.js':return r.fulfill(content_type='text/javascript',body=tr)
 if q=='/ubus/':
  data=json.loads(r.request.post_data);return r.fulfill(content_type='application/json',body=json.dumps([respond(x) for x in data] if isinstance(data,list) else respond(data)))
 if q=='/luci-static/resources/view/samba4.js':return r.fulfill(content_type='text/javascript',body=view.read_bytes())
 if q.startswith('/luci-static/'):
  rel='www'+q;f=next((base/rel for base in (shared,root) if (base/rel).is_file()),None)
  if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'application/octet-stream',body=f.read_bytes())
 return r.fulfill(status=404,body='')
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=str(a.chromium),args=['--no-sandbox','--disable-dev-shm-usage'])
 ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handle)
 pg=ctx.new_page();pg.on('pageerror',lambda e:errors.append(str(e)));pg.goto('http://ponwrt.test/cgi-bin/luci/'+S)
 try:
  pg.wait_for_selector('#view .cbi-map',timeout=15000)
  pg.wait_for_selector('#pg-navigation a[href*="/admin/nas/samba4"]')
  assert 'Samba' in pg.locator('#view').inner_text()
  assert any(o=='uci' and m=='get' and q.get('config')=='samba4' for o,m,q in calls)
  assert not any(o=='ponwrt.fileshare' and m!='status' for o,m,q in calls)
  assert not errors,errors
  print('PASS untouched local native Samba4 route admin/nas/samba4, professional Services link, actual LuCI form and optional daemon missing; no writes')
 except Exception:
  print('Native Samba fixture failed:',errors,pg.locator('body').inner_text()[:1500],calls[-20:]);raise
 finally:browser.close()
