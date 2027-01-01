#!/usr/bin/env python3
"""Actual pinned LuCI class loader/forms/native DOM with V4 basic/pro entries.
All UBUs/files/CGI data are fixtures. No actual writes, reboot, APK or upgrade.
Use with stage.py output and verified original native V2 rootfs.
"""
import argparse,copy,json,re,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
from native_uci_fixture import mutate
from graphite_shell_fixture import template_shell,complete_menu,translations

def sec(kind,sid,index,**opts):return {'.type':kind,'.name':sid,'.index':index,'.anonymous':False,**opts}
B='view.ponwrt.basic.system.'
R='admin/ponwrt/basic/system/'
VIEWS={
 'basic-general':(R+'general',B+'general'),
 'basic-password':(R+'security/password',B+'password'),
 'basic-ssh':(R+'security/sshkeys',B+'sshkeys'),
 'basic-backup':(R+'backup',B+'backup'),
 'basic-reboot':(R+'reboot',B+'reboot'),
 'pro-system':('admin/system/system','view.system.system'),
 'pro-password':('admin/system/admin/password','view.system.password'),
 'pro-ssh':('admin/system/admin/sshkeys','view.system.sshkeys'),
 'pro-packages':('admin/system/package-manager','view.package-manager'),
 'pro-backup':('admin/system/flash','view.system.flash'),
 'pro-reboot':('admin/system/reboot',B+'reboot')}
CONFIG={
 'luci':{'main':sec('core','main',0,lang='auto'),'apply':sec('internal','apply',1,rollback='90'),'languages':sec('core','languages',2,en='English',zh_cn='简体中文'),'themes':sec('core','themes',3,PonWrt='/luci-static/ponwrt')},
 'system':{'sys0':sec('system','sys0',0,hostname='MD-fixture',zonename='UTC',log_size='256',log_ip='192.0.2.8',description='UNEXPOSED PRO DESCRIPTION',notes='UNEXPOSED PRO NOTES'),'ntp':sec('timeserver','ntp',1,enabled='1',enable_server='0',server=['pool.ntp.org'])},
 'rpcd':{'login':sec('login','login',0,username='root'),'policy':sec('policy','policy',1,enabled='0')},
 'network':{'lan':sec('interface','lan',0,proto='static',device='br-lan',ipaddr='192.0.2.1',netmask='255.255.255.0')},
 'firewall':{'lan':sec('zone','lan',0,name='lan',network=['lan'])}}
PKGS=[{'name':'fixture-extra','version':'1.2.3-r1','description':'Test optional package requiring no firmware changes','file-size':108000,'installed-size':200000,'depends':[]},
 {'name':'fixture-another-long-package-name','version':'2.0.0-r1','description':'A long optional package description to validate responsive width','file-size':1234,'installed-size':2400,'depends':[]}]
LOCKED_AVAILABLE={'name':'fixture-firmware-owner','version':'2.0-r1','description':'Firmware owned fixture','file-size':2000,'installed-size':2000,'depends':[]}
LOCK_META={'name':'ponwrt-firmware-lock','version':'1.0-r123','description':'Firmware lock fixture','file-size':2000,'installed-size':2000,'depends':[],'status':['installed']}
LOCKED_INSTALLED={**LOCKED_AVAILABLE,'version':'1.0-r1','status':['installed']}
LOCK_MANIFEST={'schema':1,'lock':'ponwrt-firmware-lock','version':'1.0-r123','packages':[{'name':'fixture-firmware-owner','version':'1.0-r1','identity':'Q1fixture','reasons':['synthetic build owner']}]}
FILES={
 '/proc/sys/kernel/hostname':'MD-fixture\n','/proc/mtd':'dev: size erasesize name\nmtd0: 10000000 00020000 "ubi"\nmtd1: 00040000 00020000 "rootfs_data"\n',
 '/proc/partitions':'major minor #blocks name\n  31  0  262144 mtdblock0\n',
 '/proc/mounts':'overlayfs:/overlay / overlay rw 0 0\n',
 '/etc/sysupgrade.conf':'/etc/example\n','/etc/ponwrt-update.interval':'weekly\n',
 '/etc/ponwrt-version':'device=nokia_xg-040g-md-ubi\nbuilt=20261228-000000\ndisplay_version=Fixture 6.18.67\n',
 '/etc/ponwrt-update.proxy':'http://192.0.2.5:1080\n',
 '/etc/ponwrt-update.state':'nokia_xg-040g-md-ubi/20261228-000000\n1798400000\nFixture 6.18.68\nFixture 6.18.68\nfixture-v2\n功能改进\n- 修复 <img src=x onerror=window.bad=1>\n',
 '/etc/passwd':'root:x:0:0:root:/root:/bin/ash\n','/etc/dropbear/authorized_keys':'# initial fixture comment\n'}
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--staged',type=Path,required=True);p.add_argument('--shared',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--qemu',type=Path);p.add_argument('--screenshots',type=Path);p.add_argument('--only',nargs='*');p.add_argument('--compare-v3-grid',action='store_true');p.add_argument('--search-only',action='store_true');a=p.parse_args()
 root=a.rootfs/'www';staged=a.staged/'www';shared=a.shared/'www'
 fixture={'kind':'basic-general','readonly':False,'phase':'ready','pending':{},'config':copy.deepcopy(CONFIG)};calls=[];errors=[]
 menu=complete_menu(a.rootfs,a.staged)
 # Fixture lexical installed-menu loader (actual declarations); only native
 # read-only hardware responses/ACL session are synthetic, no hidden routes.
 for kind,(path,module) in VIEWS.items():
  cur=menu
  for part in path.split('/'):cur=cur.setdefault('children',{}).setdefault(part,{'satisfied':True,'children':{}})
  assert cur.get('action',{}).get('path')==module[5:].replace('.','/'),(kind,cur)
 def respond(m):
  if m['method']=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  _,obj,method,args=m['params'];args=args or {};calls.append((obj,method,args));d={};code=0
  if obj=='session' and method=='access':d={'access':not(fixture['readonly'] and args.get('function') in ('write','apply','run','alias','password','setLocaltime','init'))}
  elif obj=='uci' and method=='get':d={'values':fixture['config'].get(args.get('config'),{})}
  elif obj=='uci' and method=='changes':d={'changes':fixture['pending']}
  elif obj=='uci' and method in ('set','add','delete','order'):d=mutate(fixture['config'],fixture['pending'],method,args)
  elif obj=='luci' and method=='getFeatures':d={'apk':True,'zram':True,'sysntpd':True,'ipv6':True}
  elif obj=='luci' and method=='getTimezones':d={'UTC':{'tzstring':'UTC0'},'Asia/Shanghai':{'tzstring':'CST-8'}}
  elif obj=='luci' and method=='getUnixtime':d={'result':1798400000}
  elif obj=='luci' and method=='getMountPoints':d={'result':[{'mount':'/','size':64*1048576,'free':16*1048576},{'mount':'/overlay','size':96*1048576,'free':80*1048576}]}
  elif obj=='rc' and method=='list':d={'sysntpd':{'enabled':True}}
  elif obj=='rc' and method=='init':d={'result':True}
  elif obj=='luci' and method=='setLocaltime':d={'result':True}
  elif obj=='ponwrt.account' and method=='status':d={'ok':True,'username':'root','alias':'fixture_admin','passwordSupported':True,'aliasSupported':True,'aliasConflict':False}
  elif obj=='ponwrt.account' and method=='alias':d={'ok':True,'alias':args.get('alias')}
  elif obj=='ponwrt.account' and method=='password':d={'ok':True}
  elif obj=='ponwrt.local' and method=='ntp_status':d={'running':True,'server':False,'bound':'','zones':['lan'],'interfaces':['lan'],'active':'','upstream':'pool.ntp.org'}
  elif obj=='file' and method=='stat':d={'type':'file','size':8192} if args.get('path') in ('/lib/upgrade/platform.sh','/usr/sbin/uhttpd') else {}
  elif obj=='file' and method=='read':
   path=args.get('path','')
   if path not in FILES or (path=='/etc/ponwrt-update.state' and fixture['phase']=='idle'):code=4
   else:d={'data':FILES[path]}
  elif obj=='file' and method=='write' and args.get('path')=='/etc/sysupgrade.conf':
   FILES[args['path']]=args.get('data','')
   return {'jsonrpc':'2.0','id':m.get('id'),'result':[0]}
  elif obj=='file' and method=='list':d={'entries':[]}
  elif obj=='file' and method=='exec':
   exe=args.get('command');argv=args.get('params',[])
   out=''
   if exe=='/usr/bin/ponwrt-update-check':
    if argv==['--status']:
     phase=fixture['phase']
     out=json.dumps({'phase':phase,'version':'fixture-v2' if phase!='idle' else '', 'sha256':'a'*64 if phase!='idle' else '', 'bytes':32000000 if phase=='ready' else 8000000 if phase in ('downloading','failed') else 0, 'total':0 if phase=='idle' else 32000000,'error':'Fixture interrupted download' if phase=='failed' else ''})
    elif argv==['--restore-status']:out=json.dumps({'phase':'idle','pending':[],'restored':[],'failed':[],'manual':[],'retired':[],'retryable':False})
    elif argv==['--json']:out=json.dumps({'latest':'fixture','latest_display':'Fixture newer release','current_display':'Fixture 6.18.67','update':1})
    elif argv and argv[0]=='--flash':
     assert argv in (['--flash','--expected','fixture-v2:'+'a'*64],['--flash','--restore-packages','--expected','fixture-v2:'+'a'*64]);fixture['phase']='flashing'
   elif exe=='/usr/sbin/ponwrt-uboot':out=json.dumps({'schema':1,'board':'nokia,xg-040g-md-ubi','soc':'an7581','layout':'spi-nand-ubi-v1','current_version':'unknown','supported':True,'asset_status':'unavailable','capabilities':{'verify':False,'backup':True,'download':False,'flash':False},'diagnostic_codes':['bootloader_unattested','no_trusted_assets','write_disabled']})
   d={'code':1 if exe=='/sbin/sysupgrade' and argv[:1]==['--test'] else 0,'stdout':out,'stderr':'Fixture invalid image' if exe=='/sbin/sysupgrade' else ''}
  elif obj=='system' and method=='validate_firmware_image':d={'valid':False,'forceable':True,'allow_backup':True}
  elif obj=='system' and method=='board':d={'model':'Nokia XG-040G-MD','board_name':'nokia_xg-040g-md-ubi','kernel':'6.18.67','release':{'version':'fixture'}}
  elif obj=='system' and method=='info':d={'memory':{'total':256*1048576,'available':160*1048576},'uptime':64000}
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[code,d]}
 tr=translations(a.qemu,a.rootfs) if a.qemu else None
 def html():
  route,module=VIEWS[fixture['kind']]
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+route,'documentroot':'/www','requestpath':route.split('/'),'dispatchpath':route.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':fixture.get('session','fixture'),'token':'fixture','nodespec':{'satisfied':True,'readonly':fixture['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
  html=template_shell(a.shared,env,module,'pro' if fixture['kind'].startswith('pro-') else 'ordinary')
  if fixture.get('lang')=='en':return html.replace('lang="zh-cn"','lang="en"')
  return html.replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">') if tr else html
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path=='/fixture':return r.fulfill(content_type='text/html; charset=utf-8',body=html())
  if a.search_only and path.startswith('/cgi-bin/luci/'):
   route=path[len('/cgi-bin/luci/'):];kind=next((k for k,(p,_) in VIEWS.items() if p==route),None)
   if kind:fixture['kind']=kind;return r.fulfill(content_type='text/html; charset=utf-8',body=html())
  if path=='/fixture-translations.js' and tr:return r.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/ubus/':
   batch=json.loads(r.request.post_data);out=[respond(x) for x in batch] if isinstance(batch,list) else respond(batch)
   return r.fulfill(content_type='application/json',body=json.dumps(out))
  if path=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/cgi-bin/cgi-exec':
   cmd=urllib.parse.parse_qs(r.request.post_data or '').get('command',[''])[0];calls.append(('cgi','exec',cmd))
   out=PKGS+[LOCKED_AVAILABLE] if 'list-available' in cmd else [{**PKGS[0],'status':['installed']},LOCKED_INSTALLED,LOCK_META] if 'list-installed' in cmd else LOCK_MANIFEST if 'list-lock' in cmd else []
   return r.fulfill(content_type='text/plain',body=json.dumps(out))
  if path.startswith('/cgi-bin/luci/admin/uci/'):
   calls.append(('native','apply-endpoint',path));fixture['pending']={}
   if path.endswith('/apply_rollback'):return r.fulfill(status=200,content_type='application/json',body=json.dumps({'token':'fixture-check'}))
   if path.endswith('/confirm'):return r.fulfill(status=204,body='')
   return r.fulfill(status=500,body='unchecked apply forbidden')
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');xx=[shared/rel,staged/rel,root/rel] if path in ('/luci-static/ponwrt/style.css','/luci-static/resources/ponwrt/page.js','/luci-static/resources/ponwrt/icons.js','/luci-static/resources/menu-ponwrt.js') else [staged/rel,shared/rel,root/rel]
   f=next((q for q in xx if q.is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler)
  if a.search_only:
   fixture.update(kind='basic-general',readonly=False,lang='zh-cn')
   page=ctx.new_page();page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://ponwrt.test/fixture')
   def query(q):
    page.get_by_role('button',name=re.compile('查找功能|Find a feature')).click()
    box=page.get_by_role('searchbox');box.fill(q);return page.locator('.pg-search-results a')
   def close():page.get_by_role('searchbox').press('Escape')
   links=query('系统日志缓冲区大小')
   hit=links.filter(has_text='系统日志缓冲区大小').filter(has_text='专业').first
   hit.wait_for();assert '/admin/system/system#pg-find-' in hit.get_attribute('href')
   hit.click();page.wait_for_selector('.pg-search-highlight');h=page.locator('.pg-search-highlight');assert h.get_attribute('data-name')=='log_size' or h.locator('[data-name=log_size]').count()==1
   assert h.locator('xpath=ancestor-or-self::*[@data-tab="logging"]').get_attribute('data-tab-active')=='true'
   assert page.evaluate("localStorage.getItem('ponwrt.mode')")=='pro'
   print('PASS actual native professional Log tab and field highlight from ordinary search',flush=True)
   links=query('UNEXPOSED PRO DESCRIPTION');page.get_by_text('没有匹配的已授权功能',exact=True).wait_for();assert links.count()==0;close()
   links=query('SSH 密钥')
   tab=page.locator('.pg-search-results a[href*="/admin/ponwrt/basic/system/security/sshkeys"]').first;tab.wait_for();tab.click();page.wait_for_selector('.pg-page-header')
   assert page.evaluate("localStorage.getItem('ponwrt.mode')")=='ordinary'
   links=query('Hostname');h=links.filter(has_text='设备名称').filter(has_text='普通').first;h.wait_for();assert '/admin/ponwrt/basic/system/general#pg-find-' in h.get_attribute('href')
   h.click();page.wait_for_selector('.pg-search-highlight');assert page.locator('.pg-search-highlight').get_by_text('设备名称',exact=True).count()==1
   links=query('时区');h=links.filter(has_text='时区').filter(has_text='普通').first;h.wait_for();assert '/admin/ponwrt/basic/system/general#pg-find-' in h.get_attribute('href')
   h.click();page.wait_for_function("document.querySelector('.pg-search-highlight')?.textContent.includes('时区')")
   print('PASS authorized nested route tab, ordinary field and same-route hash navigation; runtime values not indexed',flush=True)
   fixture['lang']='en';page.reload();page.wait_for_selector('#pg-global-actions button')
   links=query('NTP server candidates');hit=links.filter(has_text='NTP server candidates').first;hit.wait_for();assert '/admin/system/system#pg-find-' in hit.get_attribute('href')
   close();links=query('系统日志缓冲区大小');links.get_by_text('System log buffer size',exact=True).first.wait_for();close()
   for width in (1440,390):
    page.set_viewport_size({'width':width,'height':900});links=query('NTP');page.locator('.pg-search-results a').first.wait_for()
    page.get_by_role('searchbox').press('ArrowDown');assert page.locator('.pg-search-link.is-selected').count()==1
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
    close()
   # Explicitly revoke a route in the actual dispatcher menu fixture.
   n=menu
   for k in 'admin/system/system'.split('/'):n=n['children'][k]
   n['satisfied']=False;fixture['session']='fixture-revoked';page.reload();links=query('System log buffer size');page.wait_for_timeout(500)
   assert not any('/admin/system/system' in (x or '') for x in links.evaluate_all('a=>a.map(n=>n.getAttribute("href"))'));close()
   assert not [x for x in calls if x[0]=='uci' and x[1] in ('set','add','delete','apply','confirm','commit') or x[:2]==('ponwrt.account','password')],calls
   assert not errors,errors
   print('PASS bilingual static labels, keyboard, mobile, denied route filtering and zero mutations',flush=True)
   page.close();browser.close();return
  for kind in (a.only or list(VIEWS)):
   fixture.update(kind=kind,readonly=False,phase='ready');page=ctx.new_page();page.set_default_timeout(60000);errs=[];page.on('pageerror',lambda e:errs.append(str(e)));calls.clear()
   page.goto('http://ponwrt.test/fixture')
   page.wait_for_selector('#view h2,.pg-page-header h2');page.wait_for_timeout(300)
   assert not errs,(kind,errs)
   assert not [x for x in calls if x[0]=='uci' and x[1] in ('set','add','delete','apply','confirm','commit')],(kind,'navigation wrote config',calls)
   if kind=='basic-general':
    page.wait_for_selector('.pg-basic-system-v56')
    assert page.locator('.pg-system-v56-ntp .pg-state-chip').count()==3
    assert '运行中' in page.locator('.pg-basic-system-v56').inner_text()
    assert page.locator('#pg-system-hostname').input_value()=='MD-fixture' and page.locator('#pg-system-timezone').input_value()=='UTC'
    assert page.locator('#pg-system-clock').inner_text()!='—'
    assert page.locator('#pg-ntp-enabled[role=switch]').get_attribute('aria-checked')=='true'
    assert page.locator('#pg-ntp-server[role=switch]').get_attribute('aria-checked')=='false'
    assert page.locator('#pg-ntp-dhcp[role=switch]').count()==1
    assert page.locator('.pg-basic-system-v56 input[type=checkbox],.pg-basic-system-v56 .cbi-map').count()==0
    for name in ('log_ip','log_size','notes','zram_size_mb','_tablefilters','_mediaurlbase'):
     assert page.locator(f'[data-name={name}]').count()==0,name
    assert page.locator('#pg-ntp-bind').is_disabled()
    page.locator('#pg-ntp-server').click();assert not page.locator('#pg-ntp-bind').is_disabled()
    page.locator('#pg-ntp-server').click();assert page.locator('#pg-ntp-bind').is_disabled()
   if kind=='pro-system':
    for name in ('log_ip','log_size','notes','zram_size_mb','_tablefilters'):
     assert page.locator(f'[data-name={name}]').count()==1,(name,page.locator('#view').inner_text())
    assert page.locator('[data-name=_mediaurlbase]').count()==0
   if kind=='basic-password':
    assert page.locator('.pg-route-tabs a[href$="/security/password"][aria-current=page]').count()==1
    assert page.locator('.pg-route-tabs a[href$="/security/sshkeys"]').count()==1 and page.locator('.pg-route-tabs a[href$="/security/tls"]').count()==1
    page.wait_for_selector('.pg-account-view')
    assert page.locator('#pg-account-alias').input_value()=='fixture_admin'
    assert page.locator('.pg-account-view input[type=password]').count()==4
    assert page.locator('.pg-account-view select,.pg-account-view [data-name=rpcd],.pg-account-view .cbi-map').count()==0
   if kind=='pro-password':
    assert page.locator('[data-name=pw1] input[type=password]').count()==1 and page.locator('[data-name=pw2] input[type=password]').count()==1
   if kind=='pro-packages':
    page.wait_for_selector('#packages .tr:has-text("fixture-extra")')
    assert '80.00' in page.locator('#ponwrt-overlay-space').inner_text() or '80' in page.locator('#ponwrt-overlay-space').inner_text()
    assert page.locator('input[name=filter_i18n]').count()==3
    assert page.get_by_role('button',name=re.compile('设置代理|Set proxy')).count()==1
    locked=page.locator('#packages .tr:has-text("fixture-firmware-owner")')
    assert locked.get_by_role('button',name=re.compile('随固件更新|Updated with firmware')).is_disabled()
    assert '1.0-r1' in locked.inner_text() and '2.0-r1' not in locked.inner_text()
    page.locator('[data-mode=installed]').click()
    page.wait_for_selector('#packages .tr:has-text("ponwrt-firmware-lock")')
    assert locked.get_by_role('button',name=re.compile('随固件更新|Updated with firmware')).is_disabled()
    assert page.locator('#packages .tr:has-text("fixture-extra") [data-package="fixture-extra"]').count()==1
    assert page.locator('#packages .tr:has-text("ponwrt-firmware-lock")').get_by_role('button',name=re.compile('随固件更新|Updated with firmware')).is_disabled()
    page.locator('[data-mode=updates]').click()
    assert locked.get_by_role('button',name=re.compile('随固件更新|Updated with firmware')).is_disabled()
    assert '1.0-r1' in locked.inner_text() and '2.0-r1' not in locked.inner_text()
    page.locator('[data-mode=available]').click()

   if kind in ('basic-reboot','pro-reboot'):
    page.wait_for_selector('.pg-maintenance')
    assert page.get_by_role('button',name='重新启动',exact=True).count()==1
    page.get_by_role('button',name='重新启动',exact=True).click()
    page.get_by_role('button',name='取消',exact=True).click()
    assert not [x for x in calls if x[:2]==('system','reboot')]
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
   if kind in ('basic-backup','pro-backup'):
    page.wait_for_selector('#ponwrt-update')
    page.wait_for_function("document.querySelector('#ponwrt-update').innerText.includes('校验通过，可以刷写') && document.querySelector('#ponwrt-update').innerText.includes('发现新版本')")
    if kind in ('basic-backup','pro-backup'):
     assert page.locator('#ponwrt-update table').count()==0
     assert page.locator('#ponwrt-update .pg-state-chip').get_attribute('data-tone')=='good'
     assert page.locator('#ponwrt-update progress').is_visible() and page.locator('#ponwrt-update progress').evaluate('e=>e.value')==100
     assert page.locator('.pg-basic-flash-task:visible').count()==3
     assert page.locator('.pg-basic-flash-task:visible .pg-maint-title svg').count()==3
     if a.screenshots:
      a.screenshots.mkdir(parents=True,exist_ok=True)
      for width in (1440,390):
       page.set_viewport_size({'width':width,'height':1000})
       page.evaluate("window.scrollTo(0,0); document.querySelector('#maincontent')?.scrollTo(0,0)")
       page.wait_for_timeout(200);assert page.evaluate('window.scrollY===0')
       page.screenshot(path=str(a.screenshots/(kind+'-ready-'+str(width)+'.png')),full_page=width==390)
      page.set_viewport_size({'width':1440,'height':1000})
    # Actual native SectionValue DOM. These would be only 122-210px in
    # V3's two-track grid, with inner native option labels spilling.
    geometry=page.evaluate("""()=>[...document.querySelectorAll('#view .cbi-value > .cbi-section,#view .cbi-value > .cbi-tblsection')].filter(e=>e.getClientRects().length).map(e=>({w:e.clientWidth,parent:e.parentElement.clientWidth,over:e.scrollWidth-e.clientWidth}))""")
    assert geometry and all(x['w']>=x['parent']*.9 and x['over']<10 for x in geometry),(kind,geometry)
    if a.compare_v3_grid and kind=='basic-backup':
     previous=page.evaluate("""()=>{const sheet=document.querySelector('#view link[href*=maintenance]').sheet;sheet.disabled=true;const x=[...document.querySelectorAll('#view .cbi-value > .cbi-section')].filter(e=>e.getClientRects().length).map(e=>({w:e.clientWidth,parent:e.parentElement.clientWidth,over:e.scrollWidth-e.clientWidth}));sheet.disabled=false;return x}""")
     assert previous and any(x['w']<x['parent']*.35 for x in previous),(previous,geometry)
     print('V3 old grid geometry',previous,'V4 fixed',geometry,flush=True)
    assert page.locator('[data-name=dl_backup]').count()==1 and page.locator('[data-name=restore]').count()==1 and page.locator('[data-name=sysupgrade]').count()==1
    assert page.locator('[data-name=mtdselect]').count()==(1 if kind.startswith('pro') else 0)
    assert page.locator('[data-name=editlist]').count()==(1 if kind.startswith('pro') else 0)
    assert page.locator('#ponwrt-uboot').count()==(1 if kind.startswith('pro') else 0)
    if kind=='pro-backup':
     tabs=page.get_by_role('tab')
     assert tabs.all_text_contents()==['备份与更新','保留文件配置','U-Boot 引导程序']
     assert not page.locator('[data-name=editlist]').is_visible() and not page.locator('#ponwrt-uboot').is_visible()
     tabs.nth(1).click()
     assert page.locator('[data-name=editlist] textarea').input_value().strip()=='/etc/example'
     page.locator('[data-name=editlist] textarea').fill('/etc/example\n/etc/extra')
     page.locator('#pg-maint-panel-1').get_by_role('button',name='保存',exact=True).click()
     page.wait_for_function("!document.querySelector('#pg-maint-panel-1 button.cbi-button-save')?.disabled")
     assert any(x[0]=='file' and x[1]=='write' and x[2].get('path')=='/etc/sysupgrade.conf' and x[2].get('data','').strip()=='/etc/example\n/etc/extra' for x in calls),calls
     page.wait_for_timeout(250)
     if page.locator('#modal_overlay').is_visible():raise AssertionError('configuration save modal: '+page.locator('#modal_overlay').inner_text())
     assert len(tabs.all())==3
     assert tabs.nth(1).get_attribute('aria-selected')=='true'
     assert not page.locator('#ponwrt-update').is_visible()
     assert not page.locator('[data-name=mtdselect]').is_visible()
     tabs.nth(1).press('ArrowRight')
     assert tabs.nth(2).get_attribute('aria-selected')=='true'
     assert page.locator('#ponwrt-uboot').is_visible() and page.locator('[data-name=mtdselect]').is_visible()
     assert page.locator('#ponwrt-uboot table').count()==0
     page.evaluate("()=>{HTMLFormElement.prototype.submit=function(){window.fixtureForm=Object.fromEntries(new FormData(this));};}")
     page.locator('[data-name=mtddownload] button').click()
     assert page.evaluate("window.fixtureForm.path")=='/dev/mtdblock0'
     assert page.evaluate("window.fixtureForm.filename")=='MD-fixture.mtd0.ubi.bin'
     for w in (1440,390):
      page.set_viewport_size({'width':w,'height':1000})
      assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
      if a.screenshots:page.screenshot(path=str(a.screenshots/('pro-maint-board-'+str(w)+'.png')),full_page=True)
      tabs.nth(1).click()
      assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
      if a.screenshots:page.screenshot(path=str(a.screenshots/('pro-maint-files-'+str(w)+'.png')),full_page=True)
      tabs.nth(2).click()
     page.set_viewport_size({'width':1440,'height':1000})
     tabs.nth(0).click()
    else:assert page.get_by_role('tab').count()==0
    page.get_by_role('button',name='刷写已下载固件',exact=True).click()
    page.wait_for_selector('.modal')
    assert page.locator('.modal input[type=checkbox]').count()==1
    assert not page.locator('.modal input[type=checkbox]').is_checked()
    page.get_by_role('button',name='取消',exact=True).click()
    assert not [x for x in calls if x[0]=='file' and x[1]=='exec' and '--flash' in x[2].get('params',[])],calls
    if kind=='basic-backup':
     # Real global notice module, using the fixture's automatic-check cache.
     old=FILES['/etc/ponwrt-update.state']
     page.evaluate("L.require('ponwrt.notice').then(n=>n.start())")
     unread=page.get_by_role('button',name='标记已读',exact=True)
     unread.wait_for();unread.click()
     unread.wait_for(state='detached')
     page.evaluate("L.require('ponwrt.notice').then(n=>n.start())")
     page.wait_for_timeout(500);assert unread.count()==0
     FILES['/etc/ponwrt-update.state']=old.replace('fixture-v2','fixture-v3').replace('功能改进','新版本说明')
     page.evaluate("L.require('ponwrt.notice').then(n=>n.start())");unread.wait_for()
     page.locator('.alert-message').get_by_role('button',name='查看更新公告',exact=True).click()
     page.locator('.ponwrt-release-notes').get_by_text('新版本说明',exact=False).wait_for()
     assert page.locator('.modal').get_by_role('link',name='前往备份与更新',exact=True).get_attribute('href').endswith('/admin/ponwrt/basic/system/backup#ponwrt-update')
     page.locator('.modal').get_by_role('button',name='关闭',exact=True).click()
     assert unread.count()==0
     FILES['/etc/ponwrt-update.state']=old
    # The protected release text is rendered literally, never as executable HTML.
    page.locator('#ponwrt-update').get_by_role('button',name='查看更新公告',exact=True).click()
    page.wait_for_selector('.ponwrt-release-notes')
    assert '功能改进' in page.locator('.ponwrt-release-notes').inner_text()
    assert '<img src=x onerror=window.bad=1>' in page.locator('.ponwrt-release-notes').inner_text()
    assert page.locator('.ponwrt-release-notes img,.ponwrt-release-notes script').count()==0
    assert not page.evaluate('window.bad||false')
    page.locator('.modal').get_by_role('button',name='关闭',exact=True).click()
    if kind=='basic-backup':
     page.evaluate("L.require('ui').then(ui=>{ui.awaitReconnect=()=>{window.fixtureReconnect=(window.fixtureReconnect||0)+1;ui.hideModal()}})")
     page.get_by_role('button',name='刷写已下载固件',exact=True).click()
     assert 'SHA-256' in page.locator('.modal').inner_text() and 'a'*64 in page.locator('.modal').inner_text()
     page.get_by_role('button',name='确认刷写',exact=True).click()
     page.wait_for_selector('.modal .spinning')
     assert not page.evaluate('window.fixtureReconnect||0')
     assert [x[2]['params'] for x in calls if x[0]=='file' and x[1]=='exec' and '--flash' in x[2].get('params',[])]==[['--flash','--expected','fixture-v2:'+'a'*64]]
     fixture['phase']='failed'
     page.get_by_text('刷写任务未完成：Fixture interrupted download',exact=True).wait_for()
     assert not page.evaluate('window.fixtureReconnect||0')
     fixture['phase']='ready';page.wait_for_function("!Array.from(document.querySelectorAll('#ponwrt-update button')).find(e=>e.textContent==='刷写已下载固件').disabled",timeout=18000)
     page.get_by_role('button',name='刷写已下载固件',exact=True).click()
     page.locator('.modal input[type=checkbox]').check();page.get_by_role('button',name='确认刷写',exact=True).click()
     page.wait_for_selector('.modal .spinning')
     assert [x[2]['params'] for x in calls if x[0]=='file' and x[1]=='exec' and '--flash' in x[2].get('params',[])]==[['--flash','--expected','fixture-v2:'+'a'*64],['--flash','--restore-packages','--expected','fixture-v2:'+'a'*64]]
     fixture['phase']='idle';page.wait_for_function('window.fixtureReconnect===1',timeout=14000)
     fixture['phase']='ready'
    # Simulate only the already-completed upload fixture; actual native form
    # button, validation RPC, sysupgrade --test and blocked Continue are real.
    page.evaluate("L.require('ui').then(ui=>{ui.uploadFile=()=>Promise.resolve({size:102400,sha256sum:'abc'})})")
    page.locator('[data-name=sysupgrade] button').click()
    page.get_by_role('button',name=re.compile(r'^(Continue|继续)$')).wait_for()
    assert page.get_by_role('button',name=re.compile(r'^(Continue|继续)$')).is_disabled()
    assert 'Force upgrade' not in page.locator('.modal').inner_text()
    assert any(x[0]=='system' and x[1]=='validate_firmware_image' for x in calls)
    assert any(x[0]=='file' and x[1]=='exec' and x[2].get('params')==['--test','/tmp/firmware.bin'] for x in calls)
    page.get_by_role('button',name=re.compile(r'^(Cancel|取消)$')).click()
    assert not any(x[0]=='file' and x[1]=='exec' and '--force' in x[2].get('params',[]) for x in calls)
    if a.screenshots:
     a.screenshots.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(a.screenshots/(kind+'-1440.png')),full_page=True)
   if kind in ('basic-backup','pro-backup','pro-packages'):
    for w in (1440,768,390):
     page.set_viewport_size({'width':w,'height':1000})
     page.wait_for_timeout(100)
     width=page.evaluate('document.documentElement.scrollWidth')
     assert width<=w+2,(kind,w,width,page.evaluate("""[...document.querySelectorAll('*')].filter(e=>e.scrollWidth>e.clientWidth+1&&e.clientWidth>0).map(e=>[e.tagName,e.id,e.className,e.clientWidth,e.scrollWidth,getComputedStyle(e).overflowX,e.getBoundingClientRect().left,e.getBoundingClientRect().right]).slice(0,50)"""))
   if a.screenshots and kind in ('basic-general','basic-password','basic-ssh','pro-system'):
    a.screenshots.mkdir(parents=True,exist_ok=True)
    for theme in ('dark','light'):
     page.evaluate("(theme)=>{document.documentElement.dataset.darkmode=String(theme==='dark');localStorage.setItem('ponwrt.theme',theme);}",theme)
     for width in (1440,390):
      page.set_viewport_size({'width':width,'height':1000});page.wait_for_timeout(150)
      assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
      page.screenshot(path=str(a.screenshots/f'{kind}-{theme}-{width}.png'),full_page=width==390)
   print('PASS',kind,'real native loader/forms with fixture RPC',flush=True);page.close()
  if not a.only or 'basic-password' in a.only:
   fixture.update(kind='basic-password',readonly=False);page=ctx.new_page();calls.clear();page.goto('http://ponwrt.test/fixture')
   page.wait_for_selector('#pg-account-alias')
   page.locator('#pg-account-alias').fill('another_fixture')
   page.locator('#pg-account-alias-old').fill('synthetic-current')
   page.get_by_role('button',name=re.compile('更新管理用户名|Update management name')).click()
   page.wait_for_function("document.querySelector('#pg-account-alias-old').value==='' && document.querySelector('[role=status]').textContent.length>0")
   assert any(x[0]=='ponwrt.account' and x[1]=='alias' and set(x[2])=={'alias','old'} and x[2]['alias']=='another_fixture' for x in calls)
   page.locator('#pg-account-old').fill('synthetic-current')
   page.locator('#pg-account-new').fill('synthetic-new7!')
   page.locator('#pg-account-confirm').fill('mismatch')
   page.get_by_role('button',name=re.compile('更新我的密码|Update my password')).click()
   assert not any(x[0]=='ponwrt.account' and x[1]=='password' for x in calls)
   page.locator('#pg-account-confirm').fill('synthetic-new7!')
   page.get_by_role('button',name=re.compile('更新我的密码|Update my password')).click()
   page.wait_for_function("document.querySelector('#pg-account-new').value==='' && document.querySelector('#pg-account-old').value===''")
   for _ in range(50):
    if any(x[0]=='ponwrt.account' and x[1]=='password' for x in calls):break
    page.wait_for_timeout(100)
   assert any(x[0]=='ponwrt.account' and x[1]=='password' and set(x[2])=={'old','new','confirm'} for x in calls)
   page.close()
  if not a.only or 'basic-general' in a.only:
   fixture.update(kind='basic-general',readonly=False);page=ctx.new_page();calls.clear();page.goto('http://ponwrt.test/fixture')
   page.wait_for_selector('#pg-system-hostname');page.locator('#pg-system-hostname').fill('fixture-new')
   page.locator('#pg-system-timezone').select_option('Asia/Shanghai')
   page.get_by_role('button',name=re.compile('预览并应用系统设置|Review & apply settings')).click()
   page.wait_for_selector('.modal');assert 'fixture-new' in page.locator('.modal').inner_text()
   assert not any(x[0]=='uci' and x[1] in ('set','add','delete','apply','commit') for x in calls)
   page.locator('.modal input[type=checkbox]').check()
   page.get_by_role('button',name=re.compile('确认并应用|Confirm & apply')).click()
   for _ in range(60):
    if any(x[0]=='uci' and x[1]=='set' for x in calls):break
    page.wait_for_timeout(100)
   assert any(x[0]=='uci' and x[1]=='set' and x[2].get('config')=='system' for x in calls)
   for _ in range(100):
    if any(x[:2]==('native','apply-endpoint') for x in calls):break
    page.wait_for_timeout(100)
   assert any(x[:2]==('native','apply-endpoint') for x in calls),calls
   page.close()
  for kind in ('basic-general','basic-password'):
   if a.only and kind not in a.only:continue
   fixture.update(kind=kind,readonly=True);page=ctx.new_page();calls.clear();page.goto('http://ponwrt.test/fixture')
   scope='.pg-basic-system-v56' if kind=='basic-general' else '.pg-account-view';page.wait_for_selector(scope)
   for ctl in page.locator(scope+' input,'+scope+' select,'+scope+' textarea,'+scope+' [role=switch]').all():
    assert ctl.is_disabled(),kind
   assert not any(x[0]=='ponwrt.account' and x[1] in ('alias','password') or x[0]=='uci' and x[1] in ('set','add','delete','apply','commit') for x in calls)
   page.close()
  if not a.only or 'basic-backup' in a.only:
   # Actual job status replies, not a guessed visual state. Unknown total is
   # never a fake 0% progress bar; actual bytes show precisely measured fill.
   for phase in ('idle','downloading','failed'):
    fixture.update(kind='basic-backup',readonly=False,phase=phase);page=ctx.new_page();page.set_default_timeout(60000);calls.clear();page.goto('http://ponwrt.test/fixture')
    label={'idle':'等待下载','downloading':'下载中','failed':'失败'}[phase]
    page.wait_for_function("(label)=>document.querySelector('#ponwrt-update .pg-state-chip')?.textContent===label",arg=label)
    state=page.locator('#ponwrt-update .pg-state-chip')
    assert state.get_attribute('data-tone')==('warn' if phase=='failed' else 'unknown')
    meter=page.locator('#ponwrt-update progress')
    assert meter.is_visible()==(phase!='idle')
    if phase!='idle':assert meter.evaluate('e=>e.value')==25
    assert page.get_by_role('button',name='刷写已下载固件',exact=True).is_disabled()
    assert page.get_by_role('button',name='下载固件',exact=True).is_disabled()==(phase=='downloading')
    for width in (1440,390):
     page.set_viewport_size({'width':width,'height':900});page.wait_for_timeout(100)
     assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
    page.close()
   print('PASS Basic truthful idle/downloading/failed status, actual progress/no total, read-only and real native task controls',flush=True)
  # Same basic native backup handlers must not launch write/download when read-only.
  fixture.update(kind='basic-backup',readonly=True,phase='ready');page=ctx.new_page();page.goto('http://ponwrt.test/fixture')
  page.wait_for_selector('#ponwrt-update')
  for name in ('下载固件','刷写已下载固件','重试软件包恢复','设置代理'):
   page.get_by_role('button',name=name,exact=True).wait_for(state='visible')
   assert page.get_by_role('button',name=name,exact=True).is_disabled()
  browser.close()
 print('PASS basic vs native Pro task schema, actual nested wide form, responsive view, updater restore confirmation/cancel and read-only ACL')
if __name__=='__main__':main()
