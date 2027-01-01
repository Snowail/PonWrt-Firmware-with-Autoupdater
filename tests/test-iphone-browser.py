#!/usr/bin/env python3
# Actual LuCI normal/pro page loader; the router's USB/RPC is only synthetic.
import argparse,json,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
expect.set_options(timeout=16000)
from graphite_shell_fixture import template_shell,complete_menu,translations
B='admin/ponwrt/basic/system/usb/mobile';P='admin/system/usb/devices';M='admin/ponwrt/basic/network/multiwan'
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--qemu',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--screens',type=Path);a=p.parse_args()
 root=a.rootfs;stage=ROOT/'overlay';menu=complete_menu(root,stage);tr=translations(a.qemu,root)
 state={'phase':'none','carrier':'down','readonly':False,'session':0,'multi':False,'draft':False,'uplink':'off','ready':False,'apply_fail':False,'prepared':False,'multiwan':False,'member':False};calls=[];errors=[]
 def data():
  phase=state['phase'];detected=phase!='none';network=phase=='trusted'
  result={'ok':True,'apple_tools':True,'apple_usb':detected,'draft':state['draft'],'uplink':state['uplink'],'usb_prepared':state['prepared'],'multiwan_enabled':state['multiwan'],'multiwan_member':state['member'],'usb_device':'eth9','usb_up':state['ready'],'usb_address':'172.20.10.5' if state['ready'] else '', 'iphone_pairs':[{'path':'1-1','phase':phase}] if detected else [],
          'modems':[{'device':'eth9','driver':'ipheth','proto':'dhcp','available':True,'carrier':state['carrier'],'usb_path':'1-1'}] if network else [],
          'usb':[{'path':'1-1','id':'05ac:12a8','product':'Fixture iPhone'}] if detected else [],'printers':[],'serial':[]}
  if state['multi']:
   result['iphone_pairs'].append({'path':'1-2.3','phase':'waiting_trust'})
   result['modems'].extend([{'device':'eth8','driver':'ipheth','proto':'dhcp','available':True,'carrier':'down'},
                            {'device':'eth6','driver':'rndis_host','proto':'dhcp','available':True,'carrier':'up'}])
   result['usb'].extend([{'path':'1-2.3','id':'05ac:12a8','product':'Second iPhone'},
                         {'path':'1-3','id':'1234:5678','product':'Fixture USB Disk','storage':True}])
  return result

 def respond(m):
  if m['method']=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  _,obj,method,args=m['params'];args=args or {};calls.append((obj,method,args));d={};code=0
  if obj=='session' and method=='access':d={'access':not state['readonly'] or args.get('function') not in ('write','draft')}
  elif obj=='uci' and method=='get':d={'values':{}}
  elif obj=='uci' and method=='changes':d={'changes':{}}
  elif obj=='luci' and method=='getFeatures':d={'apk':True}
  elif obj=='ponwrt.local' and method=='usb_status':d=data()
  elif obj=='ponwrt.local' and method=='usb_apply':
   if state['apply_fail']:d={'ok':False,'message':'接入切换失败，已恢复原配置'}
   else:state['uplink']='off';state['prepared']=True;d={'ok':True,'message':'连接设置已保存'}
  elif obj=='ponwrt.local' and method=='draft':raise AssertionError('UI must not configure networking automatically')
  elif obj=='file' and method=='list':d={'entries':[]}
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[code,d]}
 def html(path):
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+path,'documentroot':'/www','requestpath':path.split('/'),'dispatchpath':path.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':f"{state['session']:032x}",'token':'fixture','nodespec':{'satisfied':True,'readonly':state['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
  return template_shell(root,env,'view.ponwrt.basic.system.usb' if path==B else 'view.system.ponwrt-usb','ordinary' if path==B else 'pro').replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path.startswith('/cgi-bin/luci/'):
   route=path[len('/cgi-bin/luci/'):]
   if route in (B,P):return r.fulfill(content_type='text/html; charset=utf-8',body=html(route))
   if route==M:return r.fulfill(content_type='text/html',body='Multi-WAN fixture')
   if route=='admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/fixture-translations.js':return r.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/ubus/':
   req=json.loads(r.request.post_data);return r.fulfill(content_type='application/json',body=json.dumps([respond(m) for m in req] if isinstance(req,list) else respond(req)))
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');f=next((d/'www'/rel for d in (stage,root) if (d/'www'/rel).is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler)
  for path in (B,P):
   state.update(phase='none',carrier='down',readonly=False,session=state['session']+1)
   page=ctx.new_page();page.set_default_timeout(16000);page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto('http://ponwrt.test/cgi-bin/luci/'+path)
   button=page.get_by_role('button',name='前往多线路上网' if path==B else '保存禁用的备用接口',exact=True)
   page.locator('#view').wait_for();page.wait_for_function("document.querySelector('#view').innerText.includes('USB')")
   assert "idevicepair pair" not in page.locator('#view').inner_text()
   assert button.is_enabled() if path==B else (not button.is_visible() or button.is_disabled())
   state['phase']='waiting_trust';page.locator('#view').get_by_text('等待信任',exact=path==B).first.wait_for()
   state['phase']='trusted';page.locator('#view').get_by_text('链路未上',exact=False).first.wait_for()
   expect(button).to_be_enabled();assert page.locator('#view').get_by_text('已配对',exact=False).count()
   state['carrier']='up';page.locator('#view').get_by_text('链路已上',exact=False).first.wait_for()
   rowselector='.pg-basic-row' if path==B else 'li'
   card=page.locator('#view').locator(rowselector).filter(has_text='iPhone / iPad · USB 1-1')
   expect(card).to_have_count(1);expect(card).to_contain_text('eth9');expect(card).to_contain_text('已配对');expect(card).to_contain_text('链路已上')
   expect(page.locator('#view').locator(rowselector).filter(has_text='eth9')).to_have_count(1)
   state['multi']=True
   second=page.locator('#view').locator(rowselector).filter(has_text='iPhone / iPad · USB 1-2.3')
   expect(second).to_have_count(1);expect(second).to_contain_text('等待信任')
   expect(second).to_contain_text('等待 USB 网络接口')
   expect(page.locator('#view').locator(rowselector).filter(has_text='eth8')).to_have_count(1)
   expect(page.locator('#view').locator(rowselector).filter(has_text='eth6')).to_have_count(1)
   assert page.locator('#view').get_by_text('Fixture USB Disk',exact=False).count()

   for w in (1440,390):
    page.set_viewport_size({'width':w,'height':1000});page.wait_for_timeout(200);assert page.evaluate('document.documentElement.scrollWidth')<=w+2,(path,w)
    if a.screens:
     a.screens.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(a.screens/('iphone-'+('basic' if path==B else 'pro')+'-'+str(w)+'.png')),full_page=True)
   state.update(phase='none',multi=False);page.wait_for_function("!document.querySelector('#view').innerText.includes('eth9')");assert button.is_enabled() if path==B else (not button.is_visible() or button.is_disabled())
   page.close()
   state.update(phase='trusted',carrier='up',readonly=True,session=state['session']+1)
   page=ctx.new_page();page.goto('http://ponwrt.test/cgi-bin/luci/'+path)
   button=page.get_by_role('button',name='前往多线路上网' if path==B else '保存禁用的备用接口',exact=True)
   button.wait_for();expect(button).to_be_enabled() if path==B else expect(button).to_be_disabled();page.close()
  assert not errors,errors;assert not any(o=='ponwrt.local' and m!='usb_status' for o,m,_ in calls),calls
  state.update(phase='trusted',carrier='up',readonly=False,draft=True,ready=False,uplink='off',session=state['session']+1)
  page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto('http://ponwrt.test/cgi-bin/luci/'+B)
  def click(label):
   page.get_by_role('button',name=label,exact=True).click()
   page.get_by_role('button',name='确认',exact=True).click()
  expect(page.get_by_role('button',name='前往多线路上网',exact=True)).to_be_enabled()
  assert not page.get_by_role('button',name='创建备用连接',exact=True).count()
  assert not page.get_by_role('button',name='准备为 WAN2',exact=True).count()
  assert not page.get_by_role('button',name='启动备用接口',exact=True).count()
  assert not page.get_by_role('button',name='停止 USB 网络',exact=True).count()
  expect(page.get_by_text('待配置',exact=True)).to_be_visible()
  page.get_by_role('button',name='前往多线路上网',exact=True).click()
  page.wait_for_url('**/'+M)
  assert not any(o=='ponwrt.local' and m!='usb_status' for o,m,_ in calls)
  state['prepared']=True;page.goto('http://ponwrt.test/cgi-bin/luci/'+B)
  expect(page.get_by_text('已保存 · 停用',exact=True)).to_be_visible()
  # Simulated real policy owner enables USB, the page only reflects status.
  state.update(multiwan=True,member=True,uplink='standby',ready=False)
  expect(page.get_by_text('WAN2 · 等待连接',exact=True)).to_be_visible()
  state['ready']=True;expect(page.get_by_text('WAN2 已连接',exact=True)).to_be_visible()
  state.update(multiwan=False,member=False,uplink='off',ready=False)
  expect(page.get_by_text('已保存 · 停用',exact=True)).to_be_visible()
  # A historical manual primary has an explicit recovery-only operation.
  state.update(uplink='legacy',phase='none')
  expect(page.get_by_role('button',name='恢复旧 PON 宽带',exact=True)).to_be_enabled()
  state['apply_fail']=True;click('恢复旧 PON 宽带')
  expect(page.get_by_text('接入切换失败，已恢复原配置',exact=False).first).to_be_visible()
  assert state['uplink']=='legacy'
  state['apply_fail']=False;page.reload();click('恢复旧 PON 宽带')
  expect(page.get_by_text('已保存 · 停用',exact=True)).to_be_visible()
  assert [a['mode'] for o,m,a in calls if o=='ponwrt.local' and m=='usb_apply']==['off','off']
  assert not errors,errors;browser.close()
 print('PASS native Basic/Pro merged physical USB device, two phones, unmatched ipheth and Android, storage, auto-detect, trust waiting, carrier down/up, removal, 1440/390 responsive, read-only and zero automatic network writes')
if __name__=='__main__':main()
