#!/usr/bin/env python3
"""Real LuCI class loader / form / RPC client and Graphite tabs. Kernel/UBUS data
and writes are synthetic local fixtures. No actual routers or disks accessed."""
import argparse,copy,json,re,urllib.parse,subprocess,os
from pathlib import Path
from playwright.sync_api import sync_playwright
from graphite_shell_fixture import template_shell,complete_menu,translations
B='admin/ponwrt/basic/system/usb'
P='admin/system/usb'
def section(name,kind,**vals):return {'.type':kind,'.name':name,'.index':0,'.anonymous':True,**vals}
DISKS=[
 {'dev':'/dev/sda','identity':'8:0','usb_port':'3-1','size':64000000000,'readonly':False,'mounts':[]},
 {'dev':'/dev/sda1','identity':'8:1','usb_port':'3-1','size':63000000000,'partition':1,'readonly':False,'mounts':[{'target':'/mnt/media','root':'/','fstype':'ext4','readonly':False}]},
 {'dev':'/dev/sdb1','identity':'8:17','size':8000000000,'partition':1,'readonly':False,'mounts':[{'target':'/overlay','root':'/','fstype':'ext4','readonly':False}]},
 {'dev':'/dev/sdc1','identity':'8:33','size':32000000000,'partition':1,'readonly':False,'mounts':[]},
 {'dev':'/dev/sdd1','identity':'8:49','size':8000000000,'partition':1,'readonly':False,'mounts':[]},
 {'dev':'/dev/sde1','identity':'8:65','size':8000000000,'partition':1,'readonly':False,'mounts':[]}
]
BLOCKS={x['dev'].split('/')[-1]:{'dev':x['dev'],'size':x['size'],'type':typ,'uuid':uuid,'label':label} for x,typ,uuid,label in [
 (DISKS[1],'ext4','1234-abcd','Studio media <img src=x onerror=alert(1)>'),
 (DISKS[2],'ext4','2345-bcde','External overlay'),
 (DISKS[3],'vfat','3456-CDEF','Backup disk'),
 (DISKS[4],'ext4','4567-def0','Duplicate A'),
 (DISKS[5],'ext4','4567-def0','Duplicate B')]}
BLOCKS['mmcblk0p1']={'dev':'/dev/mmcblk0p1','size':1000000,'type':'ext4','uuid':'aaaa-bbbb','label':'Internal'}
MOUNTS=[{'device':'/dev/disk/by-uuid/1234-abcd','mount':'/mnt/media','avail':45000000000,'free':46000000000,'size':63000000000},
 {'device':'/dev/sdb1','mount':'/overlay','avail':4000000000,'free':4100000000,'size':8000000000},
 {'device':'/dev/mmcblk0p1','mount':'/mnt/NAS','avail':500000,'free':500000,'size':1000000}]
BASE={'fstab':{
 'global':section('global','global',anon_mount='0',auto_mount='1',anon_swap='0',auto_swap='1',check_fs='0'),
 'media':section('media','mount',uuid='1234-abcd',target='/mnt/media',enabled='1'),
 'system':section('system','mount',uuid='2345-bcde',target='/overlay',enabled='1'),
 'internal':section('internal','mount',uuid='aaaa-bbbb',target='/mnt/NAS',enabled='1'),
 'offline':section('offline','mount',uuid='aaaa-cccc',target='/mnt/offline',enabled='0'),
 'swap':section('swap','swap',device='/dev/mmcblk0p2',enabled='0')},
 'luci':{'main':section('main','core',lang='zh-cn'),'apply':section('apply','internal',rollback='90')},
 'network':{},'firewall':{}}
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--staged',type=Path,required=True);p.add_argument('--shared',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--qemu',type=Path,required=True);p.add_argument('--screens',type=Path);a=p.parse_args()
 root,stage,shared=map(Path.resolve,(a.rootfs,a.staged,a.shared))
 menu=complete_menu(root,stage)
 def node(path):
  cur=menu
  for s in path.split('/'):cur=cur['children'][s]
  return cur
 assert node(P+'/mounts')['action']=={'type':'view','path':'system/mounts'}
 assert node('admin/system/mounts')['action']=={'type':'alias','path':P+'/mounts'} and 'title' not in node('admin/system/mounts')
 assert node(B+'/storage')['action']=={'type':'view','path':'ponwrt/basic/system/storage'}
 assert 'packages' not in node('admin/ponwrt/basic/system')['children']
 acl=json.loads((stage/'usr/share/rpcd/acl.d/luci-mod-system.json').read_text())['luci-mod-system-mounts'];assert acl['read']['ubus']['ponwrt.storage']==['inventory'] and 'ponwrt.storage' not in acl['write']['ubus']
 routes={B+'/mobile':'view.ponwrt.basic.system.usb',B+'/storage':'view.ponwrt.basic.system.storage',P+'/mounts':'view.system.mounts',P+'/devices':'view.system.ponwrt-usb'}
 state={'route':B+'/storage','readonly':False,'mode':'normal','session':1,'theme':'dark','disk_result':None,'disk_jobs':0,'disk_fs':'exfat','disk_uuid':'ABCD-EF12'};calls=[];config=copy.deepcopy(BASE);delta={};errors=[]
 env=dict(os.environ,LUA_PATH=f'{root}/usr/lib/lua/?.lua;{root}/usr/lib/lua/?/init.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;')
 rpc=Path(__file__).resolve().parents[1]/'overlay/usr/libexec/rpcd/ponwrt.storage'
 def inventory_gate(argv):
  # True executable gate; intentionally absent sysfs in this fixture, then
  # reproduce exact actual native v5 Nokia inventory/block/mount wire shape.
  code="arg={'call','inventory'};require('nixio.fs').dir=function()return nil end;dofile("+json.dumps(str(rpc))+")"
  result=json.loads(subprocess.check_output([str(a.qemu.resolve()),'-L',str(root),str(root/'usr/bin/lua5.1'),'-e',code],env=env,input=json.dumps({**argv,'ubus_rpc_session':f'{state["session"]:032x}'}).encode()))
  assert result=={'ok':False,'error':'sysfs-unavailable'},result

 disk_rpc=Path(__file__).resolve().parents[1]/'overlay/usr/libexec/rpcd/ponwrt.disks'
 def disk_gate(method,argv):
  code="arg={'call',"+json.dumps(method)+"};package.preload['luci.ponwrt_disks']=function()return {call=function(method,q)return {ok=true,method=method,q=q} end} end;dofile("+json.dumps(str(disk_rpc))+")"
  result=json.loads(subprocess.check_output([str(a.qemu.resolve()),'-L',str(root),str(root/'usr/bin/lua5.1'),'-e',code],env=env,input=json.dumps({**argv,'ubus_rpc_session':f'{state["session"]:032x}'}).encode()))
  assert result.get('method')==method and (result['q']==argv or not argv and result['q']==[]),result
 def disk_data():
  d={'device':'/dev/sda','model':'Chipsbank Flash Disk','port':'3-1','bytes':64088965120,'logical':512,'scheme':'dos','partitions':[{'device':'/dev/sda1','start':1048576,'size':64087896064,'filesystem':state['disk_fs'],'label':'SAMSUNG'}],
   'blocked':'' if state['mode']=='real-exfat' else 'mounted','formats':{'ext4':True,'exfat':True,'fat32':True}}
  return {'ok':True,'disks':[d]}
 def inventory():
  disks=copy.deepcopy(DISKS)
  complete=state['mode']!='partial';mounts_complete=state['mode']!='mount-unknown'
  if state['mode']=='absent':disks=[]
  if state['mode']=='real-exfat':
   disks=[{'dev':'/dev/sda','identity':'8:0','usb_port':'3-1','size':64088965120,'readonly':False,'mounts':[]},{'dev':'/dev/sda1','identity':'8:1','partition':1,'usb_port':'3-1','size':64087896064,'readonly':False,'mounts':[]}]
  if state['mode']=='unavailable':return {'ok':False,'error':'unavailable'}
  if state['mode']=='stale':disks[1]['identity']='8:2'
  if state['mode']=='reported':disks[1]['mounts']=[]
  targets=[{'target':'/mnt/media','identity':'8:1'},{'target':'/mnt/NAS','identity':'179:1'}]
  if state['mode']=='nested':targets.append({'target':'/mnt/media/nested','identity':'8:65'})
  return {'ok':True,'complete':complete,'mounts_complete':mounts_complete,'devices':disks,'targets':targets}
 def respond(msg):
  if msg['method']=='list':return {'jsonrpc':'2.0','id':msg.get('id'),'result':{}}
  _,obj,method,argv=msg['params'];argv=argv or {};calls.append((obj,method,argv));code=0;data={}
  if obj=='session' and method=='access':data={'access':not state['readonly'] or argv.get('function') not in ('write','apply','run','preview')}
  elif obj=='uci' and method=='get':data={'values':config.get(argv.get('config'),{})}
  elif obj=='uci' and method=='changes':data={'changes':delta}
  elif obj=='uci' and method in ('add','set'):
   cfg=argv['config'];assert cfg=='fstab' and not state['readonly'];sid=argv.get('section') or argv.get('name')
   if method=='add':
    sid=sid or 'cfgUSBfixture';config[cfg][sid]=section(sid,argv['type']);data={'section':sid}
   config[cfg][sid].update(argv.get('values',{}));delta.setdefault(cfg,[]).append([method,sid,argv.get('values')])
  elif obj=='uci' and method=='delete':
   cfg=argv['config'];assert cfg=='fstab' and not state['readonly'];sid=argv['section'];config[cfg].pop(sid,None);delta.setdefault(cfg,[]).append(['delete',sid])
  elif obj=='uci' and method=='order':pass
  elif obj=='luci' and method=='getFeatures':data={'apk':True,'ipv6':True}
  elif obj=='luci' and method=='getBlockDevices':
   data=copy.deepcopy(BLOCKS)
   if state['mode']=='replaced':data['sda1']['uuid']='9999-abcd'
   if state['mode']=='real-exfat':data={'sda1':{'dev':'/dev/sda1','uuid':state['disk_uuid'],'label':'SAMSUNG','size':64087896064,'version':'1.0','type':state['disk_fs']}}
  elif obj=='luci' and method=='getMountPoints':data={'result':MOUNTS}
  elif obj=='ponwrt.storage' and method=='inventory':inventory_gate(argv);data=inventory()
  elif obj=='ponwrt.local' and method=='usb_status':data={'modems':[],'usb':[{'path':'usb3','id':'1d6b:0003','product':'xHCI root hub'},{'path':'3-1','id':'1e3d:198a','product':'','manufacturer':'','storage':True}],'printers':[],'serial':[]};data.update(state.get('usb_extra',{}))
  elif obj=='ponwrt.disks':
   disk_gate(method,argv)
   if method=='inspect':data=disk_data()
   elif method=='status':data=state['disk_result'] or {'ok':True,'phase':'none'}
   elif method=='preview':
    assert not state['readonly'] and state['mode']=='real-exfat'
    assert argv['device'] in ('/dev/sda','/dev/sda1') and argv['action'] in ('layout','format')
    data={'ok':True,'device':argv['device'],'model':'Chipsbank Flash Disk','port':'3-1','identity':'8:0' if argv['action']=='layout' else '8:1','size':64088965120,'token':'a'*48,'confirm':'ERASE '+argv['device']}
    if argv['action']=='format':data['new_filesystem']=argv['filesystem']
    else:
     data['new_scheme']=argv['scheme'];data['new_layout']=[{'bytes':int(x.split(':')[0])*1048576,'filesystem':x.split(':')[1]} for x in argv['layout'].split(',') if x]
   elif method=='apply':
    assert not state['readonly'] and state['mode']=='real-exfat' and argv['token']=='a'*48 and argv['confirm'] in ('ERASE /dev/sda','ERASE /dev/sda1')
    device=argv['confirm'].split()[-1];state['disk_jobs']+=1;job=f'{state["disk_jobs"]:048x}'
    data={'ok':True,'job':job};state['disk_result']={'ok':True,'phase':'queued','id':job,'device':device,'action':'format' if device.endswith('1') else 'layout'}
   else:raise AssertionError(method)
  elif obj=='file' and method=='read':
   files={'/proc/filesystems':'nodev\tproc\next4\nvfat\n','/etc/filesystems':'ext4\nvfat\n'}
   if argv.get('path') in files:data={'data':files[argv['path']]}
   else:code=4
  elif obj=='file' and method=='exec':
   assert argv.get('command')=='/bin/umount' and argv.get('params')==['/mnt/media'] and not state['readonly'],argv
   data={'code':1,'stdout':'','stderr':'fixture only: busy'}
  elif obj=='system' and method=='info':data={'memory':{'total':256*1048576,'available':160*1048576},'uptime':3600}
  return {'jsonrpc':'2.0','id':msg.get('id'),'result':[code,data]}
 tr=translations(a.qemu,root)
 def html(path):
  state['route']=path
  pro=not path.startswith(B)
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+path,'documentroot':'/www','requestpath':path.split('/'),'dispatchpath':path.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':f'{state["session"]:032x}','token':'fixture','nodespec':{'satisfied':True,'readonly':state['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
  return template_shell(shared,env,routes[path],'pro' if pro else 'ordinary',state['theme']).replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path.startswith('/cgi-bin/luci/'):
   route=path[len('/cgi-bin/luci/'):]
   if route in routes:return r.fulfill(content_type='text/html; charset=utf-8',body=html(route))
   if route=='admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/fixture-translations.js':return r.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/ubus/':
   batch=json.loads(r.request.post_data);return r.fulfill(content_type='application/json',body=json.dumps([respond(x) for x in batch] if isinstance(batch,list) else respond(batch)))
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/')
   order=[shared/'www'/rel,stage/'www'/rel,root/'www'/rel] if path in ('/luci-static/ponwrt/style.css','/luci-static/resources/ponwrt/page.js','/luci-static/resources/ponwrt/icons.js','/luci-static/resources/menu-ponwrt.js','/luci-static/resources/ponwrt/routes.js') else [stage/'www'/rel,shared/'www'/rel,root/'www'/rel]
   f=next((q for q in order if q.is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 def open_page(ctx,path,mode='normal',readonly=False):
  state.update(mode=mode,readonly=readonly,session=state['session']+1);calls.clear()
  pg=ctx.new_page();pg.set_default_timeout(60000);pg.on('pageerror',lambda e:errors.append(str(e)));pg.goto('http://ponwrt.test/cgi-bin/luci/'+path)
  pg.wait_for_selector('#view .pg-page-header,#view .cbi-map');pg.wait_for_timeout(250)
  assert not errors,errors
  assert not any(x[0]=='uci' and x[1] in ('add','set','delete','apply','commit') or x[:2]==('file','exec') for x in calls),calls
  return pg
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler)
  pg=open_page(ctx,B+'/storage')
  assert pg.get_by_role('button',name='调整分区…').is_disabled()
  assert pg.locator('.pg-disk-card').count()==5 and pg.locator('.pg-storage-device').count()==5 and pg.locator('.pg-storage-device:has-text("/dev/mmcblk0p1")').count()==0
  assert pg.locator('.pg-storage-device:has-text("/overlay") button').count()==0
  assert pg.locator('.pg-storage-device:has-text("/mnt/media")').get_by_role('button',name='卸载').count()==1
  assert '可用' in pg.locator('.pg-storage-device:has-text("/mnt/media")').inner_text()
  assert pg.locator('#view img[src=x]').count()==0 and '<img src=x' in pg.locator('#view').inner_text()
  assert pg.locator('.pg-basic-storage-map [data-sid=media]').count()==1
  for sid in ('system','internal','offline','swap'):assert not pg.locator(f'.pg-basic-storage-map [data-sid={sid}]').count()
  assert pg.locator('#tabmenu li.active a').get_attribute('href').endswith('/usb/storage')
  assert pg.locator('#tabmenu a[href$="/usb/mobile"]').count()==1 and pg.locator('#tabmenu a[href$="/usb/printer"]').count()==1
  assert not pg.locator('#view a[href$="/system/package-manager"]').count()
  for width in (1440,390):
   pg.set_viewport_size({'width':width,'height':1000});pg.evaluate('window.scrollTo(0,0)');pg.wait_for_timeout(250)
   assert pg.evaluate('document.documentElement.scrollWidth')<=width+1,(width,pg.evaluate('document.documentElement.scrollWidth'))
   if a.screens:
    a.screens.mkdir(parents=True,exist_ok=True);pg.screenshot(path=str(a.screens/f'basic-storage-{width}.png'),full_page=True)
  pg.set_viewport_size({'width':1440,'height':1000})
  # Native add modal; cancel doesn't write and disabled is default.
  pg.locator('.pg-basic-storage-map .cbi-button-add').click()
  modal=pg.locator('#modal_overlay .modal');modal.wait_for()
  switch=modal.get_by_role('switch',name='启用挂载规则')
  assert switch.get_attribute('aria-checked')=='false'
  switch.click();assert switch.get_attribute('aria-checked')=='true'
  switch.click();assert switch.get_attribute('aria-checked')=='false'
  uuid_opts=modal.locator('[data-name=uuid]').inner_text()
  assert '3456-CDEF' in uuid_opts and '4567-def0' not in uuid_opts and '2345-bcde' not in uuid_opts
  modal.get_by_role('button',name=re.compile('Dismiss|关闭|取消|放弃')).click()
  assert not any(x[0]=='uci' and x[1]=='add' for x in calls)
  pg.locator('.pg-basic-storage-map .cbi-button-add').click();modal.wait_for()
  target=modal.locator('[data-name=target] input')
  target.fill('/overlay')
  modal.get_by_role('button',name=re.compile('^Save$|^保存$')).click();pg.wait_for_timeout(200)
  assert modal.is_visible() and not any(x[0]=='uci' and x[1]=='add' for x in calls)
  target.fill('/mnt/NAS');modal.get_by_role('button',name=re.compile('^Save$|^保存$')).click();pg.wait_for_timeout(200)
  assert modal.is_visible() and not any(x[0]=='uci' and x[1]=='add' for x in calls)
  target.fill('/mnt/usb-backup');modal.get_by_role('button',name=re.compile('^Save$|^保存$')).click()
  pg.wait_for_function("!document.body.classList.contains('modal-overlay-active')",timeout=30000)
  created=config['fstab']['cfgUSBfixture'];assert created['enabled']=='0' and created['target']=='/mnt/usb-backup' and created['uuid']=='3456-CDEF',created
  assert config['fstab']['system']==BASE['fstab']['system'] and config['fstab']['global']==BASE['fstab']['global']
  assert not any(x[:2]==('file','exec') or x[:2]==('uci','apply') for x in calls)
  # Existing mount action rechecks stale inventory. No request reaches umount.
  pg.locator('.pg-storage-device:has-text("/mnt/media")').get_by_role('button',name='卸载').click()
  pg.get_by_role('button',name=re.compile('^取消$|^Cancel$')).click()
  assert not any(x[:2]==('file','exec') for x in calls)
  pg.locator('.pg-storage-device:has-text("/mnt/media")').get_by_role('button',name='卸载').click();state['mode']='stale'
  pg.locator('#modal_overlay').get_by_role('button',name=re.compile('^卸载$|^Unmount$')).click()
  pg.wait_for_function("document.body.innerText.includes('设备或挂载状态已变化')")
  assert not any(x[:2]==('file','exec') for x in calls)
  # Same node/major-minor with different filesystem UUID (hotplug replacement).
  state['mode']='normal';pg.locator('.pg-storage-device:has-text("/mnt/media")').get_by_role('button',name='卸载').click();state['mode']='replaced'
  n=sum(x[:2]==('luci','getBlockDevices') for x in calls)
  pg.locator('#modal_overlay').get_by_role('button',name=re.compile('^卸载$|^Unmount$')).click()
  pg.wait_for_function("document.body.innerText.match(/设备或挂载状态已变化/g)?.length >= 2")
  assert sum(x[:2]==('luci','getBlockDevices') for x in calls)>n and not any(x[:2]==('file','exec') for x in calls)
  # Positive, explicit request reaches only exact native umount argument;
  # fixture returns busy and no real system action occurs.
  state['mode']='normal';pg.locator('.pg-storage-device:has-text("/mnt/media")').get_by_role('button',name='卸载').click()
  pg.locator('#modal_overlay').get_by_role('button',name=re.compile('^卸载$|^Unmount$')).click()
  pg.wait_for_function("document.body.innerText.includes('卸载失败，可能仍在使用')")
  assert len([x for x in calls if x[:2]==('file','exec')])==1
  pg.close()
  for mode in ('unavailable','absent','partial','mount-unknown','nested','reported'):
   pg=open_page(ctx,B+'/storage',mode)
   if mode not in ('nested','reported'):assert not pg.locator('.pg-basic-storage-map').count()
   if mode=='reported':assert '设备信息待核对' in pg.locator('.pg-storage-device:has-text("/mnt/media")').inner_text()
   assert not pg.locator('.pg-storage-device button:not([disabled])').count()
   pg.close()
  pg=open_page(ctx,B+'/storage',readonly=True)
  assert not pg.locator('.pg-storage-device button:not([disabled])').count() and not pg.locator('.pg-basic-storage-map .cbi-button-add').count() and pg.get_by_role('button',name='调整分区…').is_disabled()
  assert not pg.locator('.cbi-page-actions button:not([disabled])').count();pg.close()
  state['disk_result']={'ok':False,'error':'operation-failed'}
  pg=open_page(ctx,B+'/storage','real-exfat')
  assert pg.get_by_role('button',name='调整分区…').is_disabled() and pg.get_by_role('button',name='格式化…').is_disabled()
  assert '无法读取磁盘维护任务状态' in pg.locator('#view').inner_text()
  pg.close();state['disk_result']=None
  state['theme']='light';pg=open_page(ctx,B+'/storage','real-exfat')
  assert pg.locator('.pg-disk-card').count()==1 and pg.locator('.pg-storage-device').count()==1
  card=pg.locator('.pg-storage-device:has-text("/dev/sda1")')
  assert 'exfat' in card.inner_text() and 'ABCD-EF12' in card.inner_text() and 'SAMSUNG' in card.inner_text() and 'USB 3-1' in pg.locator('.pg-disk-head').inner_text()
  for width in (1440,390):
   pg.set_viewport_size({'width':width,'height':1000});pg.wait_for_timeout(120);assert pg.evaluate('document.documentElement.scrollWidth')<=width+1
   if a.screens:pg.screenshot(path=str(a.screens/f'basic-exfat-light-{width}.png'),full_page=True)
  pg.set_viewport_size({'width':1440,'height':1000})
  assert delta # prior fixture mount edit remains pending, verify the safety gate
  pg.get_by_role('button',name='格式化…').click()
  pg.locator('#modal_overlay').get_by_role('button',name='预览格式化').click()
  pg.get_by_text('请先处理待应用配置并保存/应用，再执行磁盘维护。',exact=True).wait_for()
  assert not any(x[:2]==('ponwrt.disks','preview') for x in calls)
  pg.locator('#modal_overlay').get_by_role('button',name='取消',exact=True).click()
  delta.clear()
  assert pg.locator('.pg-disk-ribbon .pg-disk-segment').count()==1
  assert pg.get_by_role('button',name='格式化…').is_enabled()
  pg.get_by_role('button',name='格式化…').click()
  pg.locator('#modal_overlay').get_by_role('button',name='预览格式化').click()
  modal=pg.locator('#modal_overlay .modal');modal.get_by_text('不可撤销的磁盘操作',exact=True).wait_for()
  assert modal.get_by_role('button',name='确认并执行').is_disabled()
  phrase=modal.locator('input[type=text]')
  phrase.fill('ERASE /dev/sda');assert modal.get_by_role('button',name='确认并执行').is_disabled()
  phrase.fill('ERASE /dev/sda1');assert modal.get_by_role('button',name='确认并执行').is_enabled()
  if a.screens:pg.screenshot(path=str(a.screens/'disk-format-confirm-light.png'),full_page=True)
  modal.get_by_role('button',name='取消',exact=True).click()
  assert not any(x[:2]==('ponwrt.disks','apply') for x in calls)
  pg.get_by_role('button',name='调整分区…').click()
  modal=pg.locator('#modal_overlay .modal');modal.get_by_text('调整磁盘分区',exact=True).wait_for()
  assert modal.get_by_text('重建会清空数据',exact=False).is_visible()
  modal.locator('input[type=number]').fill('16384')
  modal.get_by_role('button',name='添加分区').click()
  assert modal.locator('.pg-disk-layout-row').count()==2
  modal.locator('.pg-disk-layout-row').last.get_by_role('button',name='删除').click()
  assert modal.locator('.pg-disk-layout-row').count()==1
  for width in (1440,390):
   pg.set_viewport_size({'width':width,'height':1000});pg.wait_for_timeout(120);assert pg.evaluate('document.documentElement.scrollWidth')<=width+1
   if a.screens:pg.screenshot(path=str(a.screens/f'disk-layout-light-{width}.png'),full_page=True)
  pg.set_viewport_size({'width':1440,'height':1000})
  modal.get_by_role('button',name='预览分区布局').click()
  modal.get_by_text('不可撤销的磁盘操作',exact=True).wait_for()
  assert modal.locator('.pg-disk-preview').is_visible() and modal.get_by_role('button',name='确认并执行').is_disabled()
  modal.locator('input[type=text]').fill('ERASE /dev/sda')
  modal.get_by_role('button',name='确认并执行').click()
  pg.get_by_text('等待执行',exact=True).wait_for()
  assert pg.locator('.pg-disk-progress').count()==1 and pg.locator('.pg-disk-progress').get_attribute('value') is None
  assert pg.get_by_role('button',name='调整分区…').is_disabled()
  state['disk_result']['phase']='working'
  pg.get_by_text('正在调整分区',exact=True).wait_for()
  assert pg.locator('.pg-disk-progress').count()==1
  state['disk_result']['phase']='succeeded'
  pg.get_by_text('/dev/sda · 分区调整 · 操作成功，已验证新的磁盘状态。',exact=True).wait_for()
  assert pg.locator('.pg-disk-status').count()==0 and pg.get_by_role('button',name='调整分区…').is_enabled()
  assert sum(x[:2]==('ponwrt.disks','apply') for x in calls)==1
  pg.reload();pg.wait_for_selector('.pg-disk-card');assert pg.get_by_text('/dev/sda · 分区调整 · 操作成功，已验证新的磁盘状态。',exact=True).count()==0
  assert pg.locator('.pg-disk-status').count()==0
  # User format action: actual native queued / working states, no invented
  # percentage, manual reload while active, automatic refreshed UUID once
  # native readback has succeeded, no stale success on another refresh.
  def start_format():
   pg.get_by_role('button',name='格式化…').click()
   pg.locator('#modal_overlay').get_by_role('button',name='预览格式化').click()
   modal=pg.locator('#modal_overlay .modal');modal.get_by_text('不可撤销的磁盘操作',exact=True).wait_for()
   modal.locator('input[type=text]').fill('ERASE /dev/sda1');modal.get_by_role('button',name='确认并执行').click()
   pg.get_by_text('等待执行',exact=True).wait_for()
   assert pg.locator('.pg-disk-progress').get_attribute('value') is None
  start_format();state['disk_result']['phase']='working'
  pg.get_by_text('正在格式化',exact=True).wait_for()
  for width in (1440,390):
   pg.set_viewport_size({'width':width,'height':1000});assert pg.locator('.pg-disk-progress').is_visible()
   assert pg.evaluate('document.documentElement.scrollWidth')<=width+1
   if a.screens:pg.screenshot(path=str(a.screens/f'disk-format-progress-{width}.png'),full_page=True)
  pg.set_viewport_size({'width':1440,'height':1000});pg.reload();pg.get_by_text('正在格式化',exact=True).wait_for()
  assert pg.get_by_role('button',name='格式化…').is_disabled()
  state.update(disk_fs='ext4',disk_uuid='1111-2222');state['disk_result']['phase']='succeeded'
  msg='/dev/sda1 · 格式化 · 操作成功，已验证新的磁盘状态。'
  pg.get_by_text(msg,exact=True).wait_for();assert pg.get_by_text(msg,exact=True).count()==1
  assert '1111-2222' in pg.locator('.pg-disk-card').inner_text() and 'ext4' in pg.locator('.pg-disk-card').inner_text()
  assert pg.locator('.pg-disk-status').count()==0
  pg.reload();pg.wait_for_selector('.pg-disk-card');assert pg.get_by_text(msg,exact=True).count()==0
  assert pg.locator('.pg-disk-status').count()==0
  start_format();state['disk_result'].update(phase='failed',reason='native-command-failed')
  failure='/dev/sda1 · 格式化 · 操作失败：磁盘操作失败或超时，数据可能已部分修改。请重新检测磁盘，再决定下一步。'
  pg.get_by_text(failure,exact=True).wait_for();assert pg.get_by_text(failure,exact=True).count()==1
  pg.reload();pg.wait_for_selector('.pg-disk-card');assert pg.get_by_text(failure,exact=True).count()==0
  assert pg.locator('.pg-disk-status').count()==0 and sum(x[:2]==('ponwrt.disks','apply') for x in calls)==3
  # Unknown is not historical success; it retains visible caution and blocks
  # all destructive controls rather than marking the disk safe.
  state['disk_result']={'ok':True,'phase':'unknown','reason':'worker-timeout','device':'/dev/sda1','action':'format'}
  pg.reload();pg.get_by_text('结果不明',exact=True).wait_for()
  assert pg.get_by_role('button',name='格式化…').is_disabled()
  state['disk_result']=None
  print('PASS real USB maintenance indeterminate progress, reload during work, one success/failure notification, refreshed UUID and persistent unknown gate',flush=True)
  pg.close()
  pg=open_page(ctx,B+'/mobile')
  assert 'USB 存储设备' in pg.locator('#view').inner_text() and '尚未检测到 USB 网络设备' in pg.locator('#view').inner_text()
  assert pg.locator('.pg-usb-mobile-column').count()==2 and pg.locator('.pg-usb-mobile-column').first.locator('.pg-basic-card').count()==3
  assert pg.locator('.pg-usb-mobile-column').last.get_by_text('接入指南',exact=True).is_visible() and pg.locator('.pg-usb-guide').is_visible() and not pg.locator('.pg-usb-guide details').count()
  assert 'xHCI root hub' not in pg.locator('#view').inner_text() and not pg.get_by_role('button',name='创建备用连接').count()
  for width in (1440,390):
   pg.set_viewport_size({'width':width,'height':1000});pg.wait_for_timeout(120);assert pg.evaluate('document.documentElement.scrollWidth')<=width+1
   if a.screens:pg.screenshot(path=str(a.screens/f'basic-usb-mobile-light-{width}.png'),full_page=True)
  assert pg.get_by_role('button',name='前往多线路上网').is_visible()
  assert not pg.get_by_role('button',name='恢复旧 PON 宽带').is_visible()
  state['usb_extra']={'modems':[{'available':True,'device':'eth1','driver':'ipheth','proto':'dhcp','carrier':'up','usb_path':'1-1'}],'iphone_pairs':[{'path':'1-1','phase':'trusted'}]}
  pg.reload();pg.get_by_text('已配对',exact=True).wait_for()
  assert pg.get_by_text('可配置',exact=True).is_visible()
  assert not pg.get_by_role('button',name='创建备用连接').count() and not pg.get_by_role('button',name='准备为 WAN2').count()
  state['usb_extra'].update({'draft':True,'usb_device':'eth1','usb_prepared':True,'uplink':'standby','multiwan_enabled':True,'multiwan_member':True,'usb_up':True,'usb_address':'172.20.10.5'})
  pg.reload();pg.get_by_text('WAN2 已连接',exact=True).wait_for()
  assert pg.get_by_role('button',name='前往多线路上网').is_visible()
  assert not pg.get_by_role('button',name='恢复旧 PON 宽带').is_visible()
  state['usb_extra'].update({'uplink':'legacy','multiwan_enabled':False})
  pg.reload();pg.get_by_text('旧版手动线路',exact=True).wait_for()
  assert pg.get_by_role('button',name='恢复旧 PON 宽带').is_enabled()
  pg.route('**/admin/ponwrt/basic/network/multiwan',lambda route:route.fulfill(status=200,body='multiwan fixture'))
  pg.get_by_role('button',name='前往多线路上网').click()
  pg.wait_for_url('**/admin/ponwrt/basic/network/multiwan')
  state.pop('usb_extra',None)
  pg.close();state['theme']='dark'
  # Entry from native USB devices through actual dispatcher route/tab href.
  pg=open_page(ctx,P+'/devices')
  pg.locator('#tabmenu a[href$="/usb/mounts"]').click()
  pg.wait_for_url('**/admin/system/usb/mounts');pg.wait_for_selector('[data-name=_mountall]')
  assert pg.locator('#tabmenu li.active a').get_attribute('href').endswith('/usb/mounts')
  for path in ('devices','printer'):assert pg.locator('#tabmenu a[href$="/usb/'+path+'"]').count()==1
  assert pg.locator('[data-name=anon_mount]').count()==1 and pg.locator('[data-name=auto_mount]').count()==1
  assert pg.locator('[data-name=_detect]').count()==1
  assert pg.locator('#view').inner_text().find('/overlay')>=0
  for width in (1440,390):
   pg.set_viewport_size({'width':width,'height':1000});pg.evaluate('window.scrollTo(0,0)');pg.wait_for_timeout(250)
   assert pg.evaluate('document.documentElement.scrollWidth')<=width+1,(width,pg.evaluate('document.documentElement.scrollWidth'))
   if a.screens:pg.screenshot(path=str(a.screens/f'pro-usb-mounts-{width}.png'),full_page=True)
  pg.close();browser.close()
 print('PASS real native Chromium USB tabs/UUID mount editor/disabled defaults, system+duplicate+read-only+stale/partial protections, no auto mount, desktop/mobile geometry')
if __name__=='__main__':main()
