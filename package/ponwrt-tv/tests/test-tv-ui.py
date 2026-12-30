#!/usr/bin/env python3
"""Actual LuCI class loader and both IPTV client routes; synthetic RPC only."""
import argparse,json,pathlib,urllib.parse,re,subprocess
from playwright.sync_api import sync_playwright
P=pathlib.Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=pathlib.Path,required=True);p.add_argument('--shared',type=pathlib.Path,required=True);p.add_argument('--chromium',type=pathlib.Path,required=True);p.add_argument('--qemu',type=pathlib.Path,required=True);p.add_argument('--screens',type=pathlib.Path,required=True);a=p.parse_args()
 root,shared,source=a.rootfs.resolve(),a.shared.resolve(),(P/'root').resolve();a.screens.mkdir(parents=True,exist_ok=True)
 header=(shared/'usr/share/ucode/luci/template/themes/ponwrt/header.ut').read_text();brand=re.search(r'<a class="pg-brand"[^>]*>.*?</a>',header,re.S).group(0)
 expression='import {load_catalog,change_catalog,get_translations} from "luci.core"; load_catalog("zh-cn",directory); change_catalog("zh-cn"); print("window.TR={"); get_translations((key,val)=>print(sprintf("\\\"%08x\\\":%J,",key,val))); print("};");'
 try:tr=subprocess.check_output([str(a.qemu),'-L',str(root),str(root/'usr/bin/ucode'),'-L',str(root/'usr/lib/ucode'),'-D','directory='+str(root/'usr/lib/lua/luci/i18n'),'-e',expression])
 except subprocess.CalledProcessError:raise
 routes={'basic':'admin/ponwrt/basic/services/iptv/client','pro':'admin/network/iptv/client'}
 menu={'satisfied':True,'children':{}}
 for r in [root,shared,source]:
  for f in (r/'usr/share/luci/menu.d').glob('*.json'):
   for route,props in json.loads(f.read_text()).items():
    cur=menu
    for part in route.split('/'):cur=cur.setdefault('children',{}).setdefault(part,{'satisfied':True,'children':{}})
    cur.update(props)
 fixture={'on':False,'approved':0,'readonly':False,'mode':'basic'};calls=[]
 token='a'*64;key='6f'*32
 def response(m):
  if m.get('method')=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  _,obj,method,args=m['params'];args=args or {};calls.append((obj,method,args));d={}
  if obj=='session' and method=='access':d={'access':not fixture['readonly']}
  elif obj=='ponwrt.tv':
   if method=='status':d={'ok':True,'enabled':fixture['on'],'running':fixture['on'],'lanSafe':True,'url':'https://tv.router.lan:8443/','approvedCount':fixture['approved'],'personal':True,'jsyd':True,'caReady':fixture['on']}
   elif method=='enable':assert not fixture['readonly'];fixture['on']=True;d={'ok':True}
   elif method=='disable':assert not fixture['readonly'];fixture['on']=False;d={'ok':True}
   elif method=='viewer_key':assert not fixture['readonly'];d={'ok':True,'key':key}
   elif method=='ott_preview':assert args['source']=='personal' and not fixture['readonly'];d={'ok':True,'approvedCount':2,'skippedUnsupported':1,'skippedMulticast':3,'approvalToken':token,'origins':{'http://ott.example.net:8080':{'hls':1,'ts':1}}}
   elif method=='ott_commit':assert args['token']==token and not fixture['readonly'];fixture['approved']=2;d={'ok':True}
   elif method=='ott_clear':assert args['source']=='all' and not fixture['readonly'];fixture['approved']=0;d={'ok':True}
  elif obj=='uci' and method=='changes':d={'changes':{}}
  elif obj=='luci' and method=='getFeatures':d={'firewall4':True,'ipv6':True,'wifi':False}
  elif obj=='system' and method=='board':d={'model':'Fixture MD'}
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[0,d]}
 def html():
  route=routes[fixture['mode']];env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+route,'documentroot':'/www','requestpath':route.split('/'),'dispatchpath':route.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':fixture['readonly']}}
  return '''<!doctype html><html lang="zh-cn" data-darkmode="true"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/luci-static/bootstrap/cascade.css"><link rel="stylesheet" href="/luci-static/ponwrt/style.css"><script src="/translations.js"></script><script src="/luci-static/resources/cbi.js"></script><script src="/luci-static/resources/luci.js"></script><script>localStorage.setItem('ponwrt.mode',%s);var L=new LuCI(%s);document.addEventListener('luci-loaded',()=>{L.require('view.ponwrt.tv-client');L.require('menu-ponwrt')});</script></head><body class="ponwrt-graphite"><div class="pg-shell"><aside class="pg-sidebar">%s<nav id="pg-navigation"></nav><div id="pg-sidebar-bottom"></div></aside><div class="pg-main"><header class="pg-toolbar"><button id="pg-drawer">☰</button><div id="pg-crumb" class="pg-crumb"></div><div id="pg-global-actions"></div><ul id="topmenu" style="display:none"></ul><div id="indicators"></div></header><div id="maincontent" class="container"><div id="tabmenu" style="display:none"></div><div id="view"></div></div></div></div></body></html>'''%(json.dumps(fixture['mode']),json.dumps(env),brand)
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path.startswith('/cgi-bin/luci/') and not path.endswith('/admin/menu'):return r.fulfill(content_type='text/html; charset=utf-8',body=html())
  if path=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/translations.js':return r.fulfill(content_type='application/javascript',body=tr)
  if path=='/ubus/':
   x=json.loads(r.request.post_data);d=[response(z) for z in x] if isinstance(x,list) else response(x)
   return r.fulfill(content_type='application/json',body=json.dumps(d))
  if path.startswith('/luci-static/'):
   f=next((r0/'www'/path.lstrip('/') for r0 in (source,shared,root) if (r0/'www'/path.lstrip('/')).is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=str(a.chromium),args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler);page=ctx.new_page();errs=[];page.on('pageerror',lambda e:errs.append(str(e)))
  def goto(mode='basic'):
   fixture['mode']=mode;page.goto('http://ponwrt.test/cgi-bin/luci/'+routes[mode]);page.get_by_role('button',name='重新读取',exact=True).wait_for(timeout=30000)
  def mutations():return [x for x in calls if x[0]=='ponwrt.tv' and x[1]!='status']
  goto();assert not mutations() and not page.locator('a[href="https://tv.router.lan:8443/?v=10"]').count()
  page.screenshot(path=str(a.screens/'client-disabled-1440.png'))
  sw=page.get_by_role('switch',name='启用 PonWrt TV',exact=True)
  assert sw.get_attribute('aria-checked')=='false';sw.click();assert not mutations()
  page.get_by_role('button',name='取消',exact=True).click();assert not mutations()
  sw.click();page.get_by_role('button',name='确认启用',exact=True).click()
  page.locator('a[href="https://tv.router.lan:8443/?v=10"]').wait_for();assert len([x for x in mutations() if x[1]=='enable'])==1
  assert page.get_by_role('switch',name='启用 PonWrt TV').get_attribute('aria-checked')=='true'
  assert page.get_by_role('button',name='查看观看密钥').count()==0 and page.get_by_role('button',name='重置观看密钥').count()==0
  assert page.get_by_role('link',name='管理频道与订阅').count()==1
  assert page.get_by_text('CDN 跳转授权',exact=True).count()==0 and page.get_by_role('button',name='查看 / 审核 CDN').count()==0
  page.screenshot(path=str(a.screens/'client-enabled-1440.png'))
  page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(200);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+2');page.screenshot(path=str(a.screens/'client-enabled-390.png'),full_page=True)
  fixture['readonly']=True;calls.clear();goto('pro');assert page.get_by_role('switch',name='启用 PonWrt TV').is_disabled() and not mutations()
  fixture['readonly']=False;goto('pro');page.get_by_role('switch',name='启用 PonWrt TV').click();page.get_by_role('button',name='确认关闭').click();page.wait_for_function("document.querySelector('[role=switch]')?.getAttribute('aria-checked')==='false'");assert len([x for x in mutations() if x[1]=='disable'])==1
  assert not errs,errs
  browser.close();print('PASS actual Basic/Pro class loader, default-off/explicit trusted-LAN enable and disable, no viewer-key UI, channel manager link, read-only ACL, 390px layout')
if __name__=='__main__':main()
