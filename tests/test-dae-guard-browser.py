#!/usr/bin/env python3
"""Real native LuCI loader, DAE editor + Basic settings, actual ARM64 guard RPC.
Only UCI/service/file writes are simulated; no router or public network calls."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import urllib.parse,json,sys,subprocess,os
root=Path(sys.argv[1]).resolve();q=Path(sys.argv[2]).resolve();chrome=sys.argv[3];repo=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo/'tools/dae-preinstall'));from guard_patch import patch_service
native=root/'www';overlay=repo/'overlay/www'
native_service=(native/'luci-static/resources/daeuniverse/service.js').read_text()
# The final image verifier separately attests these exact same-owner installed
# bytes. Do not double-patch an already guarded target image.
patched=native_service if "'require ponwrt.dae-guard as guard';" in native_service else patch_service(native_service)
env={**os.environ,'LUA_PATH':f'{root}/usr/lib/lua/?.lua;{repo}/overlay/usr/lib/lua/?.lua;;','LUA_CPATH':f'{root}/usr/lib/lua/?.so;;'}
valid=(repo/'tools/dae-preinstall/config.dae').read_text();invalid=valid.replace('pname(smartdns) -> must_direct','dport(53) -> direct')
current={'mode':'pro','text':invalid,'running':False,'enabled':'0','doona_known':False};calls=[]
def guard(text):
 cmd=[q,'-L',root,root/'usr/bin/lua5.1',repo/'overlay/usr/libexec/rpcd/ponwrt.dae_guard','call','draft']
 return json.loads(subprocess.check_output(cmd,input=json.dumps({'text':text,'ubus_rpc_session':'a'*32}),env=env,text=True))
def reply(m):
 if m['method']=='list':return {'jsonrpc':'2.0','id':m['id'],'result':{}}
 _,obj,method,args=m['params'];args=args or {};calls.append((obj,method,args));out={};code=0
 if obj=='session' and method=='access':out={'access':True}
 elif obj=='uci' and method=='get':
  c=args.get('config');vals={'dae':{'config':{'.type':'dae','.name':'config','.anonymous':False,'.index':0,'enabled':current['enabled'],'config_file':'/etc/dae/config.dae'}},'honk':{'config':{'.type':'honk','.name':'config','.anonymous':False,'.index':0,'enabled':'0'}},'luci':{'apply':{'.type':'internal','.name':'apply','.index':0,'rollback':'90'}}}
  out={'values':vals.get(c,{})}
 elif obj=='uci' and method=='changes':out={'changes':{}}
 elif obj=='file' and method=='read':out={'data':current['text']} if args.get('path')=='/etc/dae/config.dae' else {}
 elif obj=='file' and method=='list':out={'entries':[{'name':'config.dae','type':'file'}]}
 elif obj=='file' and method=='write':current['text']=args.get('data',current['text'])
 elif obj=='file' and method=='exec':
  argv=args.get('params',[]);out={'code':0,'stdout':json.dumps([{'name':'dae','version':'2.1.3-r1'}]) if argv and argv[0]=='installed' else '{}','stderr':''}
 elif obj=='ponwrt.dae_guard' and method in ('check','draft'):out=guard(args.get('text',current['text']))
 elif obj=='ponwrt.doona' and method=='status':out={'ok':True,'running':False,'guard_ok':False,'stock':False,'peer_conflict':False} if current['doona_known'] else {}
 elif obj=='service' and method=='list':out={args.get('name','dae'):{'instances':{'instance':{'running':False}}}}
 elif obj=='luci' and method=='getFeatures':out={'firewall4':True,'dhcp':True}
 elif obj=='log' and method=='read':out={'log':''}
 return {'jsonrpc':'2.0','id':m['id'],'result':[code,out]}
def html():
 mode=current['mode'];route='admin/services/dae' if mode=='pro' else 'admin/ponwrt/basic/services/dae'
 view='view.dae.main' if mode=='pro' else 'view.ponwrt.basic.services.dae'
 opts={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+route,'documentroot':'/www','requestpath':route.split('/'),'dispatchpath':route.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':False},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2}
 return '<!DOCTYPE html><html lang="zh-cn" data-darkmode="true"><head><link rel="stylesheet" href="/luci-static/bootstrap/cascade.css"><link rel="stylesheet" href="/luci-static/ponwrt/style.css"><script src="/luci-static/resources/cbi.js"></script><script src="/luci-static/resources/luci.js"></script><script>var L=new LuCI('+json.dumps(opts)+');document.addEventListener("luci-loaded",()=>L.require('+json.dumps(view)+'));</script></head><body class="ponwrt-graphite"><div id="indicators"></div><div id="maincontent"><div id="view"></div></div></body></html>'
def handle(route):
 req=route.request;p=urllib.parse.urlsplit(req.url)
 if p.hostname!='ponwrt.test':return route.abort()
 if p.path=='/fixture':return route.fulfill(content_type='text/html',body=html())
 if p.path=='/ubus/':
  data=json.loads(req.post_data);return route.fulfill(content_type='application/json',body=json.dumps([reply(m) for m in data] if isinstance(data,list) else reply(data)))
 if p.path=='/luci-static/resources/daeuniverse/service.js':return route.fulfill(content_type='text/javascript',body=patched)
 if p.path.startswith('/luci-static/'):
  rel=p.path.lstrip('/');f=next((x for x in (overlay/rel,native/rel) if x.is_file()),None)
  if f:return route.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'application/octet-stream',body=f.read_bytes())
 if p.path.startswith('/cgi-bin/luci/admin/uci/'):return route.fulfill(status=204,body='')
 return route.fulfill(status=404,body='')
def writes():return [c for c in calls if c[0]=='file' and c[1]=='write' or c[0]=='uci' and c[1] in ('set','add','delete','apply','commit')]
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=chrome,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=browser.new_context(viewport={'width':1440,'height':900});ctx.route('**/*',handle)
 p=ctx.new_page();p.set_default_timeout(20000);p.goto('http://ponwrt.test/fixture')
 p.get_by_role('button',name='Save files',exact=True).wait_for(state='attached')
 # Native tab configuration may be hidden until selected.
 p.locator('div[data-tab="config"]').wait_for(state='attached')
 p.locator('div[data-tab="config"]').evaluate("n=>{n.style.display='';n.removeAttribute('hidden')}")
 tab=p.locator('a').filter(has_text='Configuration').first
 if tab.count() and tab.is_visible():tab.click()
 area=p.locator('.du-editor textarea').first;area.fill(invalid+'\n# edited\n',force=True)
 p.get_by_role('button',name='Save files',exact=True).click(force=True);p.get_by_text('SmartDNS 绕行规则检查未通过',exact=True).wait_for();assert not writes(),calls
 p.get_by_role('button',name='返回检查').click();area.fill(valid,force=True);p.get_by_role('button',name='Save files',exact=True).click(force=True)
 p.wait_for_function("()=>true");p.wait_for_timeout(600);assert any(c[:2]==('file','write') for c in calls),calls
 assert next(i for i,c in enumerate(calls) if c[:2]==('ponwrt.dae_guard','draft') and c[2].get('text')==valid)<next(i for i,c in enumerate(calls) if c[:2]==('file','write'))
 print('PASS professional native DAE editor: actual guard denies invalid draft before file.write, valid draft reaches native write',flush=True);p.close()
 current.update(mode='basic',text=invalid);calls.clear();p=ctx.new_page();p.goto('http://ponwrt.test/fixture')
 p.get_by_role('button',name='保存并应用').wait_for();assert p.get_by_role('button',name='保存并应用').is_disabled() and not writes(),calls
 print('PASS Basic DAE save fails closed when Doona runtime status cannot be read',flush=True)
 p.close();current['doona_known']=True;calls.clear();p=ctx.new_page();p.goto('http://ponwrt.test/fixture')
 p.get_by_role('button',name='验证当前配置').click();p.get_by_text('SmartDNS 绕行规则检查未通过',exact=True).wait_for();assert not writes()
 p.get_by_role('button',name='返回检查').click();p.get_by_role('switch',name='开机时自动启动').click();p.get_by_role('button',name='保存并应用').click();p.locator('.modal').get_by_role('button',name='保存并应用').click();p.get_by_text('SmartDNS 绕行规则检查未通过',exact=True).wait_for();assert not writes()
 print('PASS Basic DAE save/activation rejects invalid current root config before any UCI mutation; same backend guard',flush=True)
 p.close();browser.close()
