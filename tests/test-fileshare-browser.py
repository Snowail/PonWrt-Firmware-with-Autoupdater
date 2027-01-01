#!/usr/bin/env python3
"""Native LuCI Graphite browser regression for both USB NAS routes.
All device/daemon/RPC actions are synthetic; no actual passwords or services."""
from pathlib import Path
import argparse,copy,json,re,urllib.parse,subprocess,os
from playwright.sync_api import sync_playwright
from graphite_shell_fixture import template_shell,complete_menu,translations
B='admin/ponwrt/basic/system/usb/shares';P='admin/system/usb/shares'
DUMMY='FixtureOnlyPassword1!#'
BASE={'ok':True,'lan':{'device':'br-lan','ip':'10.0.0.1','cidr':'10.0.0.0/24'},'account':True,
 'devices':[{'path':'/mnt/media','uuid':'ABCD-1234','dev':'/dev/sda1','identity':'8:1','fs':'ext4','size':32000000000},
 {'path':'/overlay','uuid':'3456-ABDE','dev':'/dev/sdb1','identity':'8:17','fs':'ext4'}],
 'services':{'smb':{'available':True,'running':False,'busy':False,'phase':'off','username':'ponwrtshare','autostart':False,'saved_password':False},'ftp':{'available':True,'running':False,'busy':False,'phase':'off','username':'ponwrtftp'}}}
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--staged',type=Path,required=True);p.add_argument('--shared',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--qemu',type=Path,required=True);p.add_argument('--screens',type=Path);a=p.parse_args()
 root,stage,shared=map(Path.resolve,(a.rootfs,a.staged,a.shared));menu=complete_menu(root,stage)
 data=copy.deepcopy(BASE);state={'readonly':False,'session':0,'theme':'dark'};calls=[];errors=[];console=[]
 # Route through the exact ARM64 RPC entry parser with HTTP transport metadata;
 # only downstream fixture service behavior is simulated.
 env=dict(os.environ,LUA_PATH=f'{root}/usr/lib/lua/?.lua;{root}/usr/lib/lua/?/init.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;')
 rpc=Path(__file__).resolve().parents[1]/'overlay/usr/libexec/rpcd/ponwrt.fileshare'
 def rpc_gate(method,argv):
  code='arg={"call",'+json.dumps(method)+'};'+'''
package.preload['luci.ponwrt_fileshare']=function()
 return {status=function()return {ok=true,accepted='status'} end,
 action=function(method,q)return {ok=true,accepted=method,params=q} end}
end
dofile('''+json.dumps(str(rpc))+')'
  result=json.loads(subprocess.check_output([str(a.qemu.resolve()),'-L',str(root),str(root/'usr/bin/lua5.1'),'-e',code],env=env,input=json.dumps({**argv,'ubus_rpc_session':f'{state["session"]:032x}'}).encode()))
  assert result.get('accepted')==method and (method=='status' or result['params']==argv),result

 def respond(msg):
  if msg['method']=='list':return {'jsonrpc':'2.0','id':msg.get('id'),'result':{}}
  _,obj,method,argv=msg['params'];argv=argv or {};calls.append((obj,method,argv));code=0;d={}
  if obj=='session' and method=='access':d={'access':not state['readonly'] or argv.get('function')!='write'}
  elif obj=='uci' and method=='get':d={'values':{}}
  elif obj=='uci' and method=='changes':d={'changes':{}}
  elif obj=='luci' and method=='getFeatures':d={'apk':True}
  elif obj=='ponwrt.fileshare' and method=='status':
   rpc_gate(method,argv);d=copy.deepcopy(data)
   d['shared_count']=len({(v.get('path'),r.get('directory')) for v in d.get('services',{}).values() if v.get('running') for r in v.get('active_shares',[{'directory':''}])})
  elif obj=='ponwrt.fileshare':
   assert not state['readonly'],argv
   rpc_gate(method,argv)
   proto=argv['protocol'];s=data['services'][proto]
   assert proto in ('smb','ftp') and s['available']
   if method=='start':
    assert argv['path']=='/mnt/media' and argv['uuid']=='ABCD-1234'
    shares=json.loads(argv['shares'])
    assert shares and all(set(r)=={'name','directory','writable'} for r in shares)
    s['active_shares']=shares
    if proto=='ftp':assert argv['ack'] is True and argv['autostart'] is False and argv['password'] in (DUMMY,'Abcd1234')
    else:
     assert argv['password'] in (DUMMY,'Abcd1234') or s['saved_password'] and argv['password']==''
     s.update(saved_password=True,autostart=argv['autostart'])
    s.update(running=True,busy=True,phase='running',path='/mnt/media',address='10.0.0.1')
   elif method=='stop':s.update(running=False,busy=False,phase='off',autostart=False)
   elif method=='forget':assert proto=='smb' and argv['ack'] is True;s['saved_password']=False
   else:raise AssertionError(method)
   d={'ok':True}
  return {'jsonrpc':'2.0','id':msg.get('id'),'result':[code,d]}
 tr=translations(a.qemu,root)
 def html(path):
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+path,'documentroot':'/www','requestpath':path.split('/'),'dispatchpath':path.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':f'{state["session"]:032x}','token':'fixture','nodespec':{'satisfied':True,'readonly':state['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
  return template_shell(shared,env,'view.ponwrt.basic.system.shares','ordinary' if path==B else 'pro',state['theme']).replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path.startswith('/cgi-bin/luci/'):
   route=path[len('/cgi-bin/luci/'):]
   if route in (B,P):return r.fulfill(content_type='text/html; charset=utf-8',body=html(route))
   if route=='admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/fixture-translations.js':return r.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/ubus/':
   batch=json.loads(r.request.post_data);return r.fulfill(content_type='application/json',body=json.dumps([respond(x) for x in batch] if isinstance(batch,list) else respond(batch)))
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');order=[shared/'www'/rel,stage/'www'/rel,root/'www'/rel] if path in ('/luci-static/ponwrt/style.css','/luci-static/resources/ponwrt/page.js','/luci-static/resources/ponwrt/icons.js','/luci-static/resources/menu-ponwrt.js','/luci-static/resources/ponwrt/routes.js') else [stage/'www'/rel,shared/'www'/rel,root/'www'/rel]
   f=next((q for q in order if q.is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 def writes():return [x for x in calls if x[0]=='ponwrt.fileshare' and x[1]!='status']
 def open_page(ctx,path,readonly=False):
  state.update(readonly=readonly,session=state['session']+1);calls.clear()
  pg=ctx.new_page();pg.set_default_timeout(45000);pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('console',lambda x:console.append(x.text));pg.goto('http://ponwrt.test/cgi-bin/luci/'+path)
  pg.wait_for_selector('.pg-share-grid');pg.wait_for_timeout(200)
  assert not errors,errors;assert not writes()
  return pg
 def card(pg,n):return pg.locator('.pg-share-grid > .pg-card').filter(has=pg.get_by_role('heading',name=n,exact=True))
 def confirm(pg,button):pg.locator('#modal_overlay').get_by_role('button',name=button,exact=True).click()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler)
  # An installed-but-stopped Samba remains configurable; a running Samba
  # or unknown 445 owner blocks only built-in SMB, not FTP or page rendering.
  for code,notice in (('samba-running','Samba 正在运行'),('external-ksmbd','其他 ksmbd'),('smb-port-in-use','TCP 445'),('smb-status-unknown','无法读取 SMB')):
   data['services']['smb'].update(conflict=code,samba_installed=True,samba_running=code=='samba-running')
   for route in (B,P):
    pg=open_page(ctx,route);sm=card(pg,'SMB 3');ft=card(pg,'FTP')
    assert notice in sm.inner_text()
    assert sm.get_by_role('switch',name='服务开关').is_disabled()
    assert not ft.get_by_role('switch',name='服务开关').is_disabled()
    assert not writes();pg.close()
  data['services']['smb'].pop('conflict')
  data['services']['smb'].update(samba_installed=True,samba_running=False)
  pg=open_page(ctx,B);sm=card(pg,'SMB 3')
  assert '已安装 Samba' in sm.inner_text() and not sm.get_by_role('switch',name='服务开关').is_disabled()
  assert not writes();pg.close()
  data['services']['smb'].pop('samba_installed');data['services']['smb'].pop('samba_running')
  for proto in ('smb','ftp'):
   data['services'][proto].update(running=True,busy=True,phase='running',path='/mnt/media',address='10.0.0.1',active_shares=[{'name':proto,'directory':'media','writable':False}])
  pg=open_page(ctx,B)
  assert pg.locator('.pg-share-scope .pg-share-fact').filter(has_text='已共享目录').locator('strong').inner_text()=='1'
  pg.close()
  data['services']=copy.deepcopy(BASE['services'])
  # Both protocols submit two independent directories with one writable;
  # remove an extra row and use the new eight-character password.
  for proto,title in (('smb','SMB 3'),('ftp','FTP')):
   pg=open_page(ctx,B);c=card(pg,title)
   c.locator('.pg-share-entry input').nth(0).fill('Media')
   c.locator('.pg-share-entry input').nth(1).fill('media')
   c.get_by_role('button',name='添加共享目录').click()
   c.locator('.pg-share-entry input').nth(2).fill('Incoming')
   c.locator('.pg-share-entry input').nth(3).fill('uploads/new')
   assert c.get_by_role('switch',name='允许写入').nth(0).get_attribute('aria-checked')=='false'
   c.get_by_role('switch',name='允许写入').nth(1).click()
   c.get_by_role('button',name='添加共享目录').click()
   c.get_by_role('button',name='删除').last.click()
   assert c.locator('.pg-share-entry').count()==2
   c.locator('input[type=password]').fill('Abcd1234')
   if proto=='ftp':c.locator('input[type=checkbox]').check()
   c.get_by_role('switch',name='服务开关').click();pg.wait_for_selector('#modal_overlay .modal');confirm(pg,'确认启用')
   pg.wait_for_function("document.body.innerText.includes('Incoming') && document.body.innerText.includes('读写')")
   submitted=[q for o,m,q in writes() if m=='start'][0]
   assert submitted['password']=='Abcd1234' and json.loads(submitted['shares'])==[{'name':'Media','directory':'media','writable':False},{'name':'Incoming','directory':'uploads/new','writable':True}]
   pg.close();data['services'][proto]=copy.deepcopy(BASE['services'][proto])
  pg=open_page(ctx,B);smb=card(pg,'SMB 3');ftp=card(pg,'FTP')
  assert smb.locator('input[type=password]').count()==ftp.locator('input[type=password]').count()==1
  assert smb.get_by_role('switch',name='重启后恢复 SMB').get_attribute('aria-checked')=='false' and not ftp.locator('input[type=checkbox]').is_checked()
  assert smb.locator('select option').count()==ftp.locator('select option').count()==1 and '/overlay' not in smb.locator('select').inner_text()
  assert pg.locator('#tabmenu li.active a').get_attribute('href').endswith('/usb/shares')
  for width in (1440,390):
   pg.set_viewport_size({'width':width,'height':1000});pg.wait_for_timeout(100);assert pg.evaluate('document.documentElement.scrollWidth')<=width+1
   if a.screens:
    a.screens.mkdir(parents=True,exist_ok=True);pg.screenshot(path=str(a.screens/f'basic-fileshare-{width}.png'),full_page=True)
  pg.set_viewport_size({'width':1440,'height':1000})
  # FTP refusing plaintext risk without explicit acknowledgement.
  ftp.locator('input[type=password]').fill(DUMMY);ftp.get_by_role('switch',name='服务开关').click()
  pg.wait_for_function("document.body.innerText.includes('请确认已了解普通 FTP')")
  assert not writes()
  # Confirm/cancel modal never displays password; input cleared immediately.
  ftp.locator('input[type=password]').fill(DUMMY);ftp.locator('input[type=checkbox]').check();ftp.get_by_role('switch',name='服务开关').click()
  pg.wait_for_selector('#modal_overlay .modal');assert DUMMY not in pg.locator('#modal_overlay').inner_text() and ftp.locator('input[type=password]').input_value()==''
  confirm(pg,'取消');assert not writes()
  ftp.locator('input[type=password]').fill(DUMMY);ftp.get_by_role('switch',name='服务开关').click();pg.wait_for_selector('#modal_overlay .modal');confirm(pg,'确认启用')
  pg.wait_for_function("document.body.innerText.includes('ftp://10.0.0.1/data')")
  assert len(writes())==1 and writes()[0][1]=='start' and DUMMY not in pg.locator('#view').inner_text()
  ftp=card(pg,'FTP');ftp.get_by_role('switch',name='服务开关').click();pg.wait_for_selector('#modal_overlay .modal');confirm(pg,'停止共享')
  pg.wait_for_function("!document.body.innerText.includes('ftp://10.0.0.1/data')")
  assert any(x[1]=='stop' and x[2]['protocol']=='ftp' for x in writes())
  smb=card(pg,'SMB 3');smb.locator('input[type=password]').fill(DUMMY);assert smb.get_by_role('switch',name='重启后恢复 SMB').get_attribute('aria-checked')=='false'
  smb.get_by_role('switch',name='服务开关').click();pg.wait_for_selector('#modal_overlay .modal');confirm(pg,'确认启用')
  pg.wait_for_function("document.body.innerText.includes('smb://10.0.0.1/USB')")
  req=[x for x in writes() if x[1]=='start' and x[2]['protocol']=='smb'];assert len(req)==1 and not req[0][2]['autostart']
  assert DUMMY not in pg.locator('#view').inner_text() and not any(DUMMY in x for x in console)
  active=card(pg,'SMB 3').get_by_role('switch',name='服务开关');assert active.get_attribute('aria-checked')=='true'
  assert active.inner_text()=='' and active.locator('.pg-switch-thumb').evaluate("e=>getComputedStyle(e).backgroundColor")=='rgb(255, 255, 255)'
  assert active.locator('.pg-switch-track').evaluate("e=>getComputedStyle(e).backgroundColor")=='rgb(83, 118, 99)'
  if a.screens:pg.screenshot(path=str(a.screens/'basic-fileshare-active-1440.png'),full_page=True)
  pg.close()
  # Same actual guarded page is a direct leaf in Professional USB tabs.
  pg=open_page(ctx,P);assert pg.locator('#tabmenu li.active a').get_attribute('href').endswith('/usb/shares')
  assert 'smb://10.0.0.1/USB' in pg.locator('#view').inner_text()
  if a.screens:pg.screenshot(path=str(a.screens/'pro-fileshare-active-1440.png'),full_page=True)
  pg.close()
  data['services']['smb'].update(running=False,busy=False,phase='off',saved_password=True,autostart=False)
  pg=open_page(ctx,B);smb=card(pg,'SMB 3');assert smb.locator('input[type=password]').input_value()==''
  smb.get_by_role('switch',name='重启后恢复 SMB').click();smb.get_by_role('switch',name='服务开关').click();pg.wait_for_selector('#modal_overlay .modal');confirm(pg,'确认启用')
  pg.wait_for_function("document.body.innerText.includes('smb://10.0.0.1/USB')")
  assert writes()[0][2]['password']=='' and writes()[0][2]['autostart'] is True
  pg.close()
  data['services']['smb'].update(running=False,busy=False,phase='off',autostart=False)
  pg=open_page(ctx,B,True);assert not pg.locator('.pg-share-grid input:not([disabled])').count() and not pg.locator('.pg-share-grid button:not([disabled])').count();pg.close()
  data['services']['smb']['available']=False
  pg=open_page(ctx,B);assert card(pg,'SMB 3').get_by_role('switch',name='服务开关').count()==0 and card(pg,'SMB 3').get_by_text('原生组件未就绪').count()==1
  pg.close();data.clear();data.update({'ok':False,'error':'invalid'})
  pg=open_page(ctx,B);assert pg.get_by_text('状态读取失败',exact=True).count()==2 and pg.get_by_text('原生组件未就绪',exact=True).count()==0
  pg.close();data.clear();data.update(copy.deepcopy(BASE));data['devices']=[]
  state['theme']='light';pg=open_page(ctx,B)
  assert pg.get_by_text('等待挂载 USB 数据盘',exact=True).count()==2
  assert not pg.locator('.pg-share-grid input[type=password]').count()
  assert pg.locator('.pg-share-grid [role=switch]:disabled').count()==2
  for width in (1440,390):
   pg.set_viewport_size({'width':width,'height':1000});pg.wait_for_timeout(130);assert pg.evaluate('document.documentElement.scrollWidth')<=width+1
   if a.screens:pg.screenshot(path=str(a.screens/f'basic-fileshare-light-awaiting-{width}.png'),full_page=True)
  pg.close();browser.close()
 print('PASS real native Chromium NAS both tabs, masked/cleared password, FTP consent/cancel/start/stop, SMB saved credential explicit autostart, unavailable/readonly and responsive layout')
if __name__=='__main__':main()
