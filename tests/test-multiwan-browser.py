#!/usr/bin/env python3
# Actual LuCI normal/pro page loader; the router's USB/RPC is only synthetic.
import argparse,json,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
expect.set_options(timeout=16000)
from graphite_shell_fixture import template_shell,complete_menu,translations
B='admin/ponwrt/basic/network/multiwan';P='admin/network/multiwan'
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--qemu',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--screens',type=Path);a=p.parse_args()
 root=a.rootfs;stage=ROOT/'overlay';menu=complete_menu(root,stage);tr=translations(a.qemu,root)
 state={'readonly':False,'acl_denied':False,'offload':False,'usb_saved':False,'usb_detected':False,'session':0,'fail':False,'offline':False,'enabled':False,'carrier_preference':False,'carrier_available':True,'mode':'failover','links':[],'rules':[],'wired':[],'wired_fail':False,'last_lan':False,'five_port':False};calls=[];errors=[]
 def respond(m):
  if m['method']=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  sid,obj,method,args=m['params'];args=args or {};calls.append((obj,method,args));d={}
  if obj=='session' and method=='access':
   if args.get('object') in ('ponwrt.multiwan','ponwrt.local'):
    # The session is supplied by the LuCI transport, never in the body.
    assert sid==f"{state['session']:032x}",(sid,args)
    assert set(args)=={'scope','object','function'} and args['scope']=='ubus' and (args['object']=='ponwrt.multiwan' and args['function']=='save' or args['object']=='ponwrt.local' and args['function'] in ('wired_apply','draft','usb_apply')),args
   d={'access':not state['readonly'] and not state['acl_denied']}
  elif obj=='uci' and method=='get':d={'values':{'cfg01':{'.type':'defaults','flow_offloading':'1' if state['offload'] else '0','flow_offloading_hw':'1' if state['offload'] else '0'}}} if args.get('config')=='firewall' else {'values':{}}
  elif obj=='uci' and method=='changes':d={'changes':{}}
  elif obj=='luci' and method=='getFeatures':d={'apk':True}
  elif obj=='ponwrt.multiwan' and method=='status':
   d={'ok':False,'error':'状态读取失败'} if state['offline'] else {'ok':True,'enabled':state['enabled'],'carrier_preference':state['carrier_preference'],'carrier_available':state['carrier_available'],'mode':state['mode'],'state':'active' if state['enabled'] else 'disabled','links':[dict(x,health='up' if x['interface']=='wan' else 'down',latency=12 if x['interface']=='wan' else None) for x in state['links']],'rules':state['rules'],'available':[{'interface':'wan','device':'pon0.81','up':True}]+([{'interface':'ponwrt_cellular','device':'eth9','up':False}] if state['usb_saved'] else [])+[{'interface':x['interface'],'device':x['port'],'up':x['status_up']} for x in state['wired']]}
   if not state['offline']:
    if state.get('missing_main'):d['available']=[x for x in d['available'] if x['interface']!='wan']
    if state.get('reverse_available'):d['available'].reverse()
    d['managed_capable']=state.get('managed_capable',False)
    d['managed_sources']=state.get('managed_sources',['ponwrt_cellular'] if d['managed_capable'] else [])
    if state.get('managed'):d['managed']=state['managed']
  elif obj=='ponwrt.multiwan' and method=='save':
   if args.get('managed_offload') and state.get('managed_capable'):
    state['managed']={'phase':'waiting-idle','user_preference':'hardware'};state['offload']=False;d={'ok':True}
   elif state.get('managed') and not args.get('enabled'):
    state['managed']=None;state['offload']=True;d={'ok':True}
   elif state['fail']:d={'ok':False,'error':'flow-offload'}
   else:state.update(**args);d={'ok':True}
  elif obj=='ponwrt.local' and method=='usb_status':
   d={'modems':[{'device':'eth9','available':True,'proto':'dhcp','driver':'r8152'}] if state['usb_detected'] else [],'draft':state['usb_saved'],'usb_prepared':state['usb_saved'],'usb_removable':state['usb_saved'] and not state['enabled'] and not state.get('managed'),'usb_device':'eth9','uplink':'off'}
  elif obj=='ponwrt.local' and method=='usb_apply':
   assert args=={'mode':'remove'} and state['usb_saved'] and not state['enabled']
   state['usb_saved']=False;state['links']=[x for x in state['links'] if x['interface']!='ponwrt_cellular'];d={'ok':True}
  elif obj=='ponwrt.local' and method=='draft':
   assert args=={'device':'eth9','proto':'dhcp','apn':''}
   state['usb_saved']=True;d={'ok':True}
  elif obj=='ponwrt.local' and method=='wired_status':
   d={'ok':True,'management_port':'lan1','available':[{'port':'lan1','name':'LAN1','wan2_candidate':False,'up':True,'eligible':False,'reason':'管理连接'},*([{'port':'lan2','name':'LAN2','wan2_candidate':True,'nominal_mbps':'1000','up':False,'eligible':not state['last_lan'],'reason':'保留管理端口' if state['last_lan'] else ''}] if not state['wired'] else []),*([{'port':'lan5','name':'LAN5','wan2_candidate':True,'nominal_mbps':'1000','up':False,'eligible':not state['last_lan'],'reason':''}] if state['five_port'] and not state['wired'] else [])],'existing':state['wired'],'remaining_capacity':0 if state['last_lan'] or state['wired'] else 1}
  elif obj=='ponwrt.local' and method=='wired_apply':
   if state['wired_fail']:d={'ok':False,'message':'转换失败，已恢复'}
   elif args['action']=='add':
    assert args['port'] in (('lan2','lan5') if state['five_port'] else ('lan2',)) and args['proto'] in ('dhcp','pppoe') and not state['last_lan']
    state['wired']=[{'port':args['port'],'wan2_candidate':True,'interface':'wan_'+args['port'],'proto':args['proto'],'vlan':args['vlan'],'up':False,'status_up':False,'address':'','managed':True,'removable':True,'reason':''}];d={'ok':True,'message':'线路已添加'}
   else:
    assert args['action']=='remove' and not state['enabled']
    state['links']=[x for x in state['links'] if x['interface']!='wan_'+args['port']];state['wired']=[];d={'ok':True,'message':'端口已恢复'}
  elif obj=='file' and method=='list':d={'entries':[]}
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[0,d]}
 def html(path):
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+path,'documentroot':'/www','requestpath':path.split('/'),'dispatchpath':path.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':f"{state['session']:032x}",'token':'fixture','nodespec':{'satisfied':True,'readonly':state['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
  return template_shell(root,env,'view.ponwrt.basic.network.multiwan','ordinary' if path==B else 'pro').replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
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
  for width,path in [(1440,B),(390,P)]:
   state.update(readonly=False,acl_denied=False,offload=True,usb_saved=False,usb_detected=False,session=state['session']+1,fail=False,offline=False,enabled=False,carrier_preference=False,carrier_available=True,mode='failover',links=[],rules=[],wired=[],wired_fail=False,last_lan=False)
   ctx=browser.new_context(viewport={'width':width,'height':1000});ctx.route('**/*',handler)
   pg=ctx.new_page();pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('dialog',lambda d:d.accept());pg.goto('http://ponwrt.test/cgi-bin/luci/'+path)
   main=pg.locator('.pg-multiwan');expect(main).to_be_visible()
   sw=main.get_by_role('switch',name='启用多线路',exact=True)
   expect(sw).to_have_attribute('aria-checked','false');expect(sw).to_be_enabled();expect(main.get_by_text('当前线路组合使用软件转发。如已开启流量卸载，请先在防火墙关闭。')).to_have_count(0);sw.click();n=len([x for x in calls if x[:2]==('ponwrt.multiwan','save')]);main.get_by_role('button',name='保存并应用').click();expect(main.locator('.mw-message').get_by_text('启用双路策略需要光纤宽带与一路 WAN2，请选择来源。')).to_be_visible();assert n==len([x for x in calls if x[:2]==('ponwrt.multiwan','save')]);state['offload']=False;main.get_by_role('button',name='刷新线路状态').click();expect(sw).to_have_attribute('aria-checked','false')
   expect(main.get_by_label('WAN2 来源')).to_have_count(0);expect(main.get_by_role('button',name='添加线路',exact=True)).to_have_count(0)
   sw.click()
   source=main.get_by_label('WAN2 来源')
   expect(source.locator('option[value="setup:lan2"]')).to_be_enabled();expect(source.locator('option[value="setup:usb"]')).to_be_enabled()
   source.select_option('setup:usb');modal=pg.locator('.modal');expect(modal.get_by_role('button',name='保存 USB 线路')).to_be_disabled()
   modal.get_by_role('button',name='取消').click()
   source.select_option('setup:lan2');expect(pg.locator('.modal').get_by_label('使用哪条上网线路？')).to_have_value('lan2');pg.locator('.modal').get_by_role('button',name='取消').click()
   add=main.get_by_role('button',name='添加线路',exact=True);expect(add).to_be_enabled();source.select_option('setup:lan2')
   modal=pg.locator('.modal');expect(modal.get_by_label('使用哪条上网线路？').locator('option')).to_have_count(1)
   expect(modal.get_by_label('使用哪条上网线路？')).to_have_value('lan2');expect(modal.get_by_label('宽带密码')).not_to_be_visible()
   modal.get_by_label('采用哪种上网方式？').select_option('pppoe');modal.get_by_label('宽带账号').fill('test-user');modal.get_by_label('宽带密码').fill('fixture-only')
   expect(modal.get_by_label('VLAN ID')).not_to_be_visible();modal.get_by_role('switch',name='运营商上网 VLAN').click();expect(modal.get_by_label('VLAN ID')).to_be_visible();modal.get_by_label('VLAN ID').fill('4095');modal.get_by_role('button',name='确认转换').click();expect(modal.get_by_text('VLAN ID 应在 1–4094 之间。')).to_be_visible()
   modal.get_by_label('VLAN ID').fill('100');
   if a.screens:
    a.screens.mkdir(parents=True,exist_ok=True);pg.wait_for_timeout(300);pg.screenshot(path=a.screens/f'wired-add-{width}.png')
   state['wired_fail']=True;modal.get_by_role('button',name='确认转换').click();expect(modal.get_by_text('转换失败，已恢复')).to_be_visible()
   state['wired_fail']=False;modal.get_by_role('button',name='确认转换').click();expect(main.get_by_text('线路已添加',exact=True)).to_be_visible()
   expect(main.get_by_role('heading',name='LAN2 · WAN2 待检测')).to_be_visible();expect(main.get_by_text('PPPoE',exact=True)).to_be_visible()
   assert state['wired'][0]['vlan']=='100';expect(main.get_by_label('WAN2 来源')).to_have_value('wan_lan2');assert not state['enabled']
   main.get_by_label('WAN2 来源').select_option('wan_lan2');expect(main.get_by_role('button',name='恢复为 LAN')).to_be_enabled()
   main.get_by_role('button',name='保存并应用').click();expect(main.get_by_text('多线路策略已应用。')).to_be_visible();expect(main.get_by_role('button',name='恢复为 LAN')).to_be_disabled()
   sw.click();main.get_by_role('button',name='保存并应用').click();expect(sw).to_be_enabled();expect(main.get_by_label('WAN2 来源')).to_have_count(0);assert state['links'][1]['interface']=='wan_lan2' and not state['enabled'];sw.click();expect(main.get_by_label('WAN2 来源')).to_have_value('wan_lan2');main.get_by_label('WAN2 来源').select_option('');sw.click();main.get_by_role('button',name='保存并应用').click();expect(sw).to_be_enabled();expect(main.get_by_label('WAN2 来源')).to_have_count(0);sw.click();expect(main.get_by_role('button',name='恢复为 LAN')).to_be_enabled()
   state['wired'][0]['up']=True;state['wired'][0]['removable']=False;main.get_by_role('button',name='刷新线路状态').click();expect(main.get_by_label('WAN2 来源')).to_have_count(0);sw.click();expect(main.get_by_role('button',name='恢复为 LAN')).to_be_disabled();state['wired'][0]['up']=False;state['wired'][0]['removable']=True;main.get_by_role('button',name='刷新线路状态').click();expect(main.get_by_label('WAN2 来源')).to_have_count(0);sw.click();expect(main.get_by_role('button',name='恢复为 LAN')).to_be_enabled();main.get_by_role('button',name='恢复为 LAN').click();expect(main.get_by_text('端口已恢复',exact=True)).to_be_visible()
   state['last_lan']=True;main.get_by_role('button',name='刷新线路状态').click();expect(main.get_by_label('WAN2 来源')).to_have_count(0);sw.click();expect(add).to_be_disabled();expect(main.get_by_label('WAN2 来源').locator('option[value="setup:lan2"]')).to_be_disabled();expect(main.get_by_text('剩余可新增有线线路：0 · 当前可转换端口：0')).to_be_visible()
   state['last_lan']=False;main.get_by_role('button',name='刷新线路状态').click();expect(main.get_by_label('WAN2 来源')).to_have_count(0);sw.click();expect(add).to_be_enabled()
   add.click();modal.get_by_role('button',name='确认转换').click();expect(main.get_by_text('线路已添加',exact=True)).to_be_visible();expect(add).to_be_disabled()
   n=len([x for x in calls if x[:2]==('ponwrt.multiwan','save')])
   expect(sw).to_have_attribute('aria-checked','true')
   expect(main.get_by_label('WAN2 来源')).to_have_value('wan_lan2');assert state['wired'][0]['vlan']==''
   expect(main.get_by_role('heading',name='LAN2 · WAN2 待检测')).to_be_visible()
   main.get_by_label('选路模式').select_option('weighted');main.get_by_label('分流权重').first.fill('3');main.get_by_label('分流权重').nth(1).fill('1')
   main.get_by_label('运营商',exact=True).first.select_option('mobile');main.get_by_label('运营商',exact=True).nth(1).select_option('telecom')
   main.get_by_label('选路模式').select_option('carrier');expect(main.get_by_label('分流权重')).to_have_count(0);expect(main.get_by_label('线路优先级（数字小优先）')).to_have_count(2)
   assert len([x for x in calls if x[:2]==('ponwrt.multiwan','save')])==n
   state['fail']=True;main.get_by_role('button',name='保存并应用').click();expect(main.get_by_text('当前线路组合使用软件转发。如已开启流量卸载，请先在防火墙关闭。')).to_be_visible()
   assert not state['enabled']
   state['fail']=False;main.get_by_role('button',name='保存并应用').click();expect(main.get_by_text('多线路策略已应用。')).to_be_visible()
   assert state['enabled'] and state['carrier_preference'] and state['links'][0]['carrier']=='mobile' and state['links'][1]['carrier']=='telecom' and state['mode']=='failover' and state['links'][0]['weight']==3 and state['rules']==[]
   expect(main.get_by_text('12 ms',exact=True)).to_be_visible();expect(main.get_by_text('故障',exact=True)).to_be_visible()
   assert main.evaluate('(x)=>x.scrollWidth <= x.clientWidth+1')
   if a.screens:
    a.screens.mkdir(parents=True,exist_ok=True);pg.screenshot(path=a.screens/f'multiwan-{width}.png',full_page=True)
   # Old multi-member selections are retained until an explicit replacement.
   state['usb_saved']=True;state['links'].append({'interface':'ponwrt_cellular','weight':1,'priority':3,'carrier':'other'})
   main.get_by_role('button',name='刷新线路状态').click();expect(main.get_by_text('旧线路配置或当前不可用的来源仍保留，请重新选择 WAN2。')).to_be_visible();main.get_by_label('WAN2 来源').select_option('ponwrt_cellular');main.get_by_role('button',name='保存并应用').click();expect(main.get_by_text('多线路策略已应用。')).to_be_visible();assert [x['interface'] for x in state['links']]==['wan','ponwrt_cellular']
   state['offline']=True;main.get_by_role('button',name='刷新线路状态').click();expect(main.get_by_text('线路状态暂不可用')).to_be_visible()
   state['offline']=False;state['carrier_available']=False;state['carrier_preference']=False;main.get_by_role('button',name='重新读取').click();expect(main.get_by_text('线路策略',exact=True)).to_be_visible();expect(main.get_by_text('运营商归属数据暂不可用，请选择其他策略。')).to_be_visible();expect(main.get_by_label('选路模式').locator('option[value=carrier]')).to_have_count(0)
   state.update(enabled=False,links=[],wired=[],usb_saved=False,usb_detected=True,carrier_available=True)
   main.get_by_role('button',name='刷新线路状态').click();expect(sw).to_have_attribute('aria-checked','false');sw.click()
   main.get_by_label('WAN2 来源').select_option('setup:usb');expect(pg.locator('.modal').get_by_label('USB 网络设备')).to_have_value('0')
   pg.locator('.modal').get_by_role('button',name='保存 USB 线路').click();expect(main.get_by_label('WAN2 来源')).to_have_value('ponwrt_cellular');assert state['usb_saved'] and not state['enabled']
   # Regression: a connected/prepared USB selected in the unsaved draft
   # must not disable LAN choices, and a line conversion retains policy edits.
   state.update(enabled=False,links=[],wired=[],usb_saved=True,usb_detected=True,carrier_available=True,reverse_available=True)
   main.get_by_role('button',name='刷新线路状态').click();expect(sw).to_have_attribute('aria-checked','false');sw.click()
   main.get_by_label('WAN2 来源').select_option('ponwrt_cellular')
   main.get_by_label('选路模式').select_option('weighted')
   main.get_by_label('分流权重').first.fill('4');main.get_by_label('分流权重').nth(1).fill('2')
   expect(main.get_by_role('button',name='添加线路',exact=True)).to_be_enabled()
   expect(main.get_by_label('WAN2 来源').locator('option[value="setup:lan2"]')).to_be_enabled()
   main.get_by_label('WAN2 来源').select_option('setup:lan2')
   modal.get_by_role('button',name='确认转换').click()
   expect(main.get_by_label('WAN2 来源')).to_have_value('wan_lan2')
   expect(main.get_by_label('选路模式')).to_have_value('weighted')
   expect(main.get_by_label('分流权重').first).to_have_value('4');expect(main.get_by_label('分流权重').nth(1)).to_have_value('2')
   expect(main.locator('.mw-line h4').first).to_contain_text('光纤宽带（PON）')
   expect(main.get_by_text('宽带接入设置',exact=True)).to_be_visible()
   sw.click();main.get_by_role('button',name='保存并应用').click()
   expect(main.get_by_role('button',name='恢复为 LAN')).to_be_enabled()
   main.get_by_role('button',name='恢复为 LAN').click();expect(main.get_by_text('端口已恢复',exact=True)).to_be_visible()
   assert not state['enabled'] and state['usb_saved'] and not state['wired'] and not any(x['interface']=='wan_lan2' for x in state['links'])
   # Physically unplug the prepared USB device; delete its saved interface.
   state['usb_detected']=False;state['links']=[{'interface':'wan','weight':4,'priority':1,'carrier':'other'},{'interface':'ponwrt_cellular','weight':2,'priority':2,'carrier':'other'}]
   main.get_by_role('button',name='刷新线路状态').click()
   expect(main.get_by_role('button',name='删除 USB 线路')).to_be_enabled()
   main.get_by_role('button',name='删除 USB 线路').click()
   expect(main.get_by_text('USB 线路已删除。')).to_be_visible()
   expect(main.get_by_role('button',name='删除 USB 线路')).to_have_count(0)
   assert not state['usb_saved'] and not any(x['interface']=='ponwrt_cellular' for x in state['links'])
   state['missing_main']=True;main.get_by_role('button',name='刷新线路状态').click();expect(main.get_by_text('光纤宽带（PON）',exact=True)).to_be_visible();state['missing_main']=False;state['reverse_available']=False

   state.update(enabled=False,links=[],wired=[],usb_saved=False,five_port=True)
   main.get_by_role('button',name='刷新线路状态').click();expect(sw).to_have_attribute('aria-checked','false');sw.click()
   main.get_by_label('WAN2 来源').select_option('setup:lan5');expect(pg.locator('.modal').get_by_label('使用哪条上网线路？')).to_have_value('lan5')
   pg.locator('.modal').get_by_role('button',name='确认转换').click();expect(main.get_by_label('WAN2 来源')).to_have_value('wan_lan5');assert state['wired'][0]['port']=='lan5' and not state['enabled']
   state['five_port']=False
   ctx.close()
  state.update(readonly=False,acl_denied=False,offload=True,managed_capable=True,managed=None,enabled=False,links=[],wired=[],usb_saved=True,missing_main=True,session=state['session']+1)
  ctx=browser.new_context(viewport={'width':1440,'height':900});ctx.route('**/*',handler)
  pg=ctx.new_page();pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('dialog',lambda d:d.accept())
  pg.goto('http://ponwrt.test/cgi-bin/luci/'+B);main=pg.locator('.pg-multiwan');expect(main).to_be_visible()
  main.get_by_role('switch',name='启用多线路').click()
  main.get_by_label('WAN2 来源').select_option('ponwrt_cellular')
  main.get_by_role('button',name='保存并应用').click()
  expect(main.get_by_text('硬件卸载')).to_be_visible()
  expect(main.locator('.mw-line h4').first).to_contain_text('光纤宽带（PON）')
  expect(main.get_by_text('正在等待原硬件流表清空，双线路尚未启用；可等待或手动重启。')).to_be_visible()
  assert not state['enabled'] and state['managed']['phase']=='waiting-idle'
  assert any(x[:2]==('ponwrt.multiwan','save') and x[2].get('managed_offload') is True for x in calls)
  main.get_by_role('button',name='停用多线路').click()
  expect(main.get_by_role('switch',name='启用多线路')).to_have_attribute('aria-checked','false')
  assert state['managed'] is None and state['offload']
  ctx.close()
  state.update(managed_capable=False,readonly=True,session=state['session']+1)
  ctx=browser.new_context();ctx.route('**/*',handler);pg=ctx.new_page();pg.goto('http://ponwrt.test/cgi-bin/luci/'+B);expect(pg.locator('.pg-multiwan').get_by_role('button',name='保存并应用')).to_be_disabled()
  expect(pg.locator('.pg-multiwan').get_by_role('switch',name='启用多线路')).to_be_disabled();ctx.close()
  state.update(readonly=False,acl_denied=True,session=state['session']+1)
  ctx=browser.new_context();ctx.route('**/*',handler);pg=ctx.new_page();pg.goto('http://ponwrt.test/cgi-bin/luci/'+B);expect(pg.locator('.pg-multiwan').get_by_role('switch',name='启用多线路')).to_be_disabled()
  assert not errors,errors
  browser.close()
 print('Multi-WAN actual LuCI browser desktop/mobile and synthetic RPC state: PASS')
if __name__=='__main__':main()
