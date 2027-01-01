#!/usr/bin/env python3
# Actual LuCI normal/pro page loader; the router's USB/RPC is only synthetic.
import argparse,json,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
expect.set_options(timeout=16000)
from graphite_shell_fixture import template_shell,complete_menu,translations
B='admin/ponwrt/basic/services/iptv/config';P=B
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--qemu',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--screens',type=Path);a=p.parse_args()
 root=a.rootfs;stage=ROOT/'overlay';menu=complete_menu(root,stage);tr=translations(a.qemu,root)
 state={'readonly':False,'session':0,'fail':False,'offline':False,'enabled':False,'carrier_preference':False,'carrier_available':True,'mode':'failover','links':[],'rules':[],'wired':[],'wired_fail':False,'last_lan':False};calls=[];errors=[]
 def respond(m):
  if m['method']=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  _,obj,method,args=m['params'];args=args or {};calls.append((obj,method,args));d={}
  if obj=='session' and method=='access':d={'access':not state['readonly']}
  elif obj=='uci' and method=='get':d={'values':{}}
  elif obj=='uci' and method=='changes':d={'changes':{}}
  elif obj=='luci' and method=='getFeatures':d={'apk':True}
  elif obj=='ponwrt.iptv' and method=='status':
   d={'state':state.get('iptv',{'mode':'off'}),'eligible':{'ports':[{'name':'lan2'},{'name':'lan3'}],'trunks':[{'name':'lan1'},{'name':'lan2'}],'pon':[{'name':'pon0'}],'upstream':[{'name':'iptv','device':'pon0.43'}],'downstream':[{'name':'lan','device':'br-lan'}]},'interfaces':[{'name':'lan','ipv4':['192.168.1.1/24']},{'name':'pwiptvb','up':True,'ipv4':[{'address':'192.0.2.10','mask':24}]},{'name':'pwiptvm','up':False,'ipv4':[]}],'services':{'igmpproxy':{'running':False},'udpxy':{'running':False}}}
   if state.get('pending'):d['pending']={'token':'fixture-token'}
  elif obj=='ponwrt.iptv' and method=='preview':
   req=json.loads(args['request']);state['request']=req
   d={'ok':not state['fail'],'token':'fixture-token','errors':['fixture failure'] if state['fail'] else [],'changes':['模拟变更']}
  elif obj=='ponwrt.iptv' and method=='apply':
   assert args['token']=='fixture-token';state['pending']=True;d={'ok':True}
  elif obj=='ponwrt.iptv' and method in ('confirm','rollback'):
   assert args['token']=='fixture-token';state['pending']=False;d={'ok':True}
   if method=='confirm':state['iptv']=state['request']
  elif obj=='file' and method=='list':d={'entries':[]}
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[0,d]}
 def html(path):
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+path,'documentroot':'/www','requestpath':path.split('/'),'dispatchpath':path.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':f"{state['session']:032x}",'token':'fixture','nodespec':{'satisfied':True,'readonly':state['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
  return template_shell(root,env,'view.ponwrt.basic.services.iptv','ordinary',theme).replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path.startswith('/cgi-bin/luci/'):
   route=path[len('/cgi-bin/luci/'):]
   if route in (B,P):return r.fulfill(content_type='text/html; charset=utf-8',body=html(route))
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
  for width,theme in [(w,t) for w in (2560,1440,768,390) for t in ('dark','light')]:
   path=B
   state.update(iptv={'mode':'off'},pending=False,readonly=False,session=state['session']+1,fail=False,offline=False,enabled=False,carrier_preference=False,carrier_available=True,mode='failover',links=[],rules=[],wired=[],wired_fail=False,last_lan=False)
   ctx=browser.new_context(viewport={'width':width,'height':1000});ctx.route('**/*',handler)
   pg=ctx.new_page();pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('dialog',lambda d:d.accept());pg.goto('http://ponwrt.test/cgi-bin/luci/'+path)
   main=pg.locator('.pg-basic-service');expect(main).to_be_visible()
   def choose(mode):main.locator(f'button[data-mode={mode}]').click()
   def preview():
    main.get_by_role('button',name='预览变更').click()
    expect(pg.locator('.modal')).to_be_visible()
   def close():pg.locator('.modal').get_by_role('button',name='取消').click()
   def add_prefix(title,text):
    main.get_by_role('button',name='添加 / 粘贴'+title).click()
    modal=pg.locator('.modal')
    modal.get_by_label(title,exact=True).fill(text)
    modal.get_by_role('button',name='添加',exact=True).click()
   choose('bridge')
   expect(main.get_by_label('lan2',exact=True)).to_be_visible()
   main.get_by_label('lan2',exact=True).check();main.get_by_label('lan3',exact=True).check();main.get_by_label('业务 VLAN',exact=True).first.fill('40')
   main.get_by_text('我已通过另一个有线 LAN 口管理光猫，且机顶盒专口不再用于管理').click()
   preview();assert state['request']['mode']=='bridge' and state['request']['ports']==['lan2','lan3'];close()
   choose('direct');main.get_by_label('IPTV 上游配置').select_option('existing');main.get_by_label('运营商源网络（每行一个 IPv4 CIDR）').fill('192.0.2.0/24');preview();assert state['request']['mode']=='direct';close()
   choose('http');preview();assert state['request']['mode']=='http';close()
   choose('native');expect(main.get_by_label('接入协议')).to_be_visible();main.get_by_label('接入协议').select_option('dhcp')
   main.locator('.pg-iptv-native').get_by_label('业务 VLAN',exact=True).fill('43')
   add_prefix('专网地址','0.0.0.0/0');expect(pg.locator('.modal').get_by_text('请输入有效 IPv4 CIDR，例如 192.0.2.0/24。')).to_be_visible()
   pg.locator('.modal').get_by_label('专网地址',exact=True).fill('192.0.2.17/24,198.51.100.0/24\n192.0.2.0/24')
   pg.locator('.modal').get_by_role('button',name='添加',exact=True).click()
   expect(main.locator('.pg-iptv-native-prefix')).to_have_count(2)
   add=main.get_by_role('button',name='添加 DHCP 选项')
   add.click();modal=pg.locator('.modal')
   modal.get_by_label('DHCP 选项').select_option('60');modal.get_by_label('内容格式').select_option('hex');modal.get_by_label('认证内容').fill('abc')
   modal.get_by_role('button',name='确定').click();expect(modal.get_by_text('请填写有效的文本或完整 HEX 字节（每字节两位）。')).to_be_visible()
   modal.get_by_label('认证内容').fill('414243');modal.get_by_role('button',name='确定').click()
   expect(main.get_by_text('Option 60',exact=True)).to_be_visible();assert main.get_by_text('414243',exact=True).count()==0
   main.get_by_role('switch',name='使用独立组播 VLAN').click()
   main.get_by_label('组播 VLAN',exact=True).last.fill('40');add_prefix('组播源网络','203.0.113.0/24')
   assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
   if a.screens:
    a.screens.mkdir(parents=True,exist_ok=True);pg.screenshot(path=a.screens/f'iptv-native-{width}-{theme}.png',full_page=True)
   preview();r=state['request'];assert r['mode']=='native' and r['native']['vid']=='43' and r['native']['dhcp_options']==[{'code':60,'format':'hex','value':'414243'}] and r['native']['destinations']==['192.0.2.0/24','198.51.100.0/24'] and r['native']['multicast']['vid']=='40';close()
   main.get_by_label('接入协议').select_option('pppoe');main.get_by_label('PPPoE 账号').fill('fixture-account');main.get_by_label('PPPoE 密码').fill('fixture-secret')
   preview();r=state['request'];assert r['native']['username']=='fixture-account' and r['native']['password']=='fixture-secret' and 'dhcp_options' not in r['native'];close()
   state['fail']=True;main.get_by_role('button',name='预览变更').click();expect(pg.get_by_text('fixture failure')).to_be_visible();expect(main.get_by_label('PPPoE 密码')).to_have_value('fixture-secret');state['fail']=False
   preview();pg.locator('.modal').get_by_role('button',name='应用并等待确认').click()
   expect(pg.get_by_role('button',name='保留配置')).to_be_visible()
   pg.get_by_role('button',name='立即回滚').click();pg.locator('.modal').get_by_role('button',name='确认').click();expect(pg.locator('button[data-mode=off]')).to_have_attribute('aria-pressed','true')
   state['iptv']={'mode':'native','native':{'pon':'pon0','vid':'43','proto':'pppoe','username_configured':True,'password_configured':True,'destinations':['192.0.2.0/24'],'dhcp_options':[]}}
   pg.reload();expect(main.get_by_text('192.0.2.10',exact=True)).to_be_visible();expect(main.get_by_label('PPPoE 账号')).to_have_value('');expect(main.get_by_label('PPPoE 密码')).to_have_value('')
   preview();assert 'username' not in state['request']['native'] and 'password' not in state['request']['native'];close()
   state['iptv']={'mode':'native','native':{'pon':'pon0','vid':'43','proto':'dhcp','destinations':['192.0.2.0/24'],'dhcp_options':[{'code':60,'format':'hex','value':'','configured':True}]}}
   pg.reload();expect(main.get_by_text('Option 60',exact=True)).to_be_visible()
   main.locator('.pg-iptv-native-options').get_by_role('button',name='编辑').click();expect(pg.locator('.modal').get_by_label('认证内容')).to_have_value('');pg.locator('.modal').get_by_role('button',name='确定').click()
   preview();assert state['request']['native']['dhcp_options']==[{'code':60,'format':'hex','value':''}];close()
   main.locator('.pg-iptv-native-options').get_by_role('button',name='删除').click();preview();assert state['request']['native']['dhcp_options']==[];close()
   state['readonly']=True;pg.reload();expect(main.locator('button[data-mode=native]')).to_be_disabled();expect(main.get_by_role('button',name='添加 DHCP 选项')).to_be_disabled()
   ctx.close()
  browser.close()
 assert not errors,errors
 print('PASS: actual native LuCI IPTV view, all existing modes, native access validation, preview/rollback and read-only at 2560/1440/768/390')
if __name__=='__main__':main()
