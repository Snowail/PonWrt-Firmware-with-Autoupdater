#!/usr/bin/env python3
"""Real LuCI Graphite overview; only synthetic network status/RPC fixtures.
No actual router or public/private user addresses, writes, or network access.
"""
from pathlib import Path
import argparse,copy,json,urllib.parse,importlib.util
from playwright.sync_api import sync_playwright
p=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('graphite',p/'test-graphite-browser.py')
G=importlib.util.module_from_spec(spec);spec.loader.exec_module(G)
HOME=G.HOME
def main():
 a=argparse.ArgumentParser();a.add_argument('--rootfs',type=Path,required=True);a.add_argument('--npu',type=Path,required=True);a.add_argument('--chromium',required=True);a.add_argument('--qemu',type=Path,required=True);a=a.parse_args()
 root=a.rootfs;menu=G.merge_tree(root,[]);tr=G.translations(a.qemu,root)
 npu=a.npu.read_bytes();fixture={'mode':'ordinary','case':'split','session':0};errors=[];calls=[];tick=0
 def rows():
  v=[{'interface':'wan','device':'pon0.81','l3_device':'pppoe-wan','proto':'pppoe','up':True,'ipv4-address':[{'address':'198.51.100.2','mask':32}],'route':[{'target':'0.0.0.0','mask':0,'nexthop':'198.51.100.1'},{'target':'::','mask':0,'nexthop':'fe80::1'}]},
     {'interface':'wan6','l3_device':'pppoe-wan','up':False,'ipv6-address':[{'address':'2001:db8:dead::2','mask':64}]},
     {'interface':'wan_6','dynamic':True,'proto':'dhcpv6','l3_device':'pppoe-wan','up':True,'ipv6-address':[{'address':'2001:db8:100::2','mask':64},{'address':'fd12:100::2','mask':64},{'address':'fe80::2','mask':64}],'ipv6-prefix':[{'address':'2001:db8:200::','mask':60},{'address':'fd12:200::','mask':56}]},
     {'interface':'lan','device':'br-lan','l3_device':'br-lan','up':True,'ipv4-address':[{'address':'192.0.2.1','mask':24}],'ipv6-address':[{'address':'2001:db8:200:1::1','mask':64}],'ipv6-prefix-assignment':[{'address':'fd12:200:2::','mask':64,'local-address':{'address':'fd12:200:2::1','mask':64}}]},
     {'interface':'zt0','up':True,'ipv6-address':[{'address':'2001:db8:ffff::1','mask':64}],'route':[{'target':'::','mask':0,'nexthop':'fe80::99'}]}]
  if fixture['case']=='bridge':
   for x in v[:3]:x['up']=False
   v.append({'interface':'pw_pon_bridge','proto':'none','device':'br-pw-pon','up':True})
  if fixture['case']=='missing':return []
  return v
 def reply(m):
  nonlocal tick
  if m['method']=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  _,obj,method,args=m['params'];calls.append((obj,method,args));d={};code=0
  if obj=='session' and method=='access':d={'access':True}
  elif obj=='system' and method=='board':d={'model':'Nokia XG-040G-MD','board_name':'nokia_xg-040g-md-ubi','hostname':'fixture','kernel':'6.18.67','system':'ARMv8','release':{'target':'airoha/an7581','description':'PonWrt SNAPSHOT'}}
  elif obj=='system' and method=='info':d={'memory':{'total':268435456,'available':171798691},'uptime':63732}
  elif obj=='luci' and method=='getFeatures':d={'ipv6':True,'apk':True}
  elif obj=='luci-rpc' and method=='getNetworkDevices':d={'pon0':{'present':True},'pon0.81':{'devtype':'vlan','parent':'pon0'},'pppoe-wan':{'present':True},'br-lan':{'bridge':True,'ports':['lan1']},'lan1':{}}
  elif obj=='network.interface' and method=='dump':d={'interface':rows()}
  elif obj=='network.device' and method=='status':
   tick+=1;d={'present':True,'up':True,'link':{'carrier':True,'speed':2500,'duplex':'full'},'statistics':{'rx_bytes':12345678+tick*500000,'tx_bytes':3456789+tick*250000}}
  elif obj=='ponwrt.setup' and method=='status':
   d={'pon':{'registration':'O5','mode':'gpon','line':'operational'},'wan':{'up':'yes'}}
   if fixture['case']=='bridge':d['wan']={'up':'no','bridge_kind':'internet','bridge_port':'lan4','bridge_target':'pon0.81'}
  elif obj=='luci.airoha_npu':
   if method=='getStatus':d={'board_model':'Nokia XG-040G-MD','cpu_temp':62,'npu_loaded':True,'oc_available':False,'pon_link':True,'soc':'an7581'}
   elif method=='getPpeEntries':d={'clients_meta':{},'bound_count':0,'total_count':0,'entries':[]}
   elif method=='getFrameEngine':d={'ts_ms':100000+tick*1000,'wan':{'iface':'pppoe-wan','phys_iface':'pon0.81','rx_bytes':100000000+tick*500000,'tx_bytes':10000000+tick*250000},'cpu_stat':{'total':1000+tick*100,'idle':700+tick*80,'softirq':30+tick*2},'lan_ports':{'lan1':{'rx_bytes':10000000,'tx_bytes':60000000}},'br_lan':{'rx_bytes':1000000,'tx_bytes':2000000}}
  elif obj=='file' and method=='read':d={'data':'42'}
  elif obj=='file' and method=='list':d={'entries':[]}
  elif obj=='uci' and method=='get':d={'values':{}}
  elif obj=='uci' and method=='changes':d={'changes':{}}
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[code,d]}
 def html():
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+HOME,'documentroot':'/www','requestpath':HOME.split('/'),'dispatchpath':HOME.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':f'{fixture["session"]:032x}','token':'fixture','nodespec':{'satisfied':True,'readonly':True},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin'}
  return G.template_shell(G.O,env,'view.airoha_npu.status',fixture['mode'],'dark').replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
 def handler(q):
  u=urllib.parse.urlsplit(q.request.url);path=u.path
  if u.hostname!='ponwrt.test':return q.abort()
  if path in ('/fixture','/'):return q.fulfill(content_type='text/html; charset=utf-8',body=html())
  if path=='/fixture-translations.js':return q.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/ubus/':
   m=json.loads(q.request.post_data);d=[reply(x) for x in m] if isinstance(m,list) else reply(m)
   return q.fulfill(content_type='application/json',body=json.dumps(d))
  if path=='/cgi-bin/luci/admin/menu':return q.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/luci-static/resources/view/airoha_npu/status.js':return q.fulfill(content_type='text/javascript',body=npu)
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');f=next((base/rel for base in (G.O/'www',root/'www') if (base/rel).is_file()),None)
   if f:return q.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return q.fulfill(status=404,body='')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler)
  for mode in ('ordinary','pro'):
   for case in ('split','bridge','missing'):
    fixture.update(mode=mode,case=case,session=fixture['session']+1);calls.clear()
    page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://ponwrt.test/fixture')
    page.wait_for_function("document.querySelector('#pg-ipv4')?.getAttribute('title') && document.querySelector('#pg-ipv6')?.getAttribute('title')")
    a4=page.locator('#pg-ipv4');a6=page.locator('#pg-ipv6')
    if case=='split':
     assert a4.inner_text()=='已配置' and a6.inner_text()=='公网地址 · 有路由'
     for v in ['198.51.100.2/32','198.51.100.1','192.0.2.1/24']:assert v in a4.get_attribute('title')
     for v in ['2001:db8:100::2/64','fd12:100::2/64','2001:db8:200::/60','fd12:200::/56','2001:db8:200:1::1/64','fd12:200:2::1/64','fd12:200:2::/64','fe80::1','wan_6']:assert v in a6.get_attribute('title'),v
     for v in ['2001:db8:dead','2001:db8:ffff','fe80::2','fe80::99','zt0']:assert v not in a6.get_attribute('title')
     a4.hover();assert '198.51.100.2' not in a4.inner_text()
     a6.focus();assert a6.evaluate('(x)=>document.activeElement===x') and '2001:db8:100::2/64' in a6.get_attribute('aria-label')
    elif case=='bridge':
     assert a4.inner_text()==a6.inner_text()=='下级路由器'
     assert '下级路由器获取公网地址' in a4.get_attribute('title') and '192.0.2.1/24' in a4.get_attribute('title') and '198.51.100.2' not in a4.get_attribute('title')
     assert '下级路由器获取公网地址' in a6.get_attribute('title') and 'fd12:200:2::1/64' in a6.get_attribute('title') and '2001:db8:100::2' not in a6.get_attribute('title')
    else:
     assert a4.inner_text()==a6.inner_text()=='状态未知'
     assert '198.51.100.2' not in a4.get_attribute('title') and '2001:db8:100::2' not in a6.get_attribute('title')
    for width in (1440,390):
     page.set_viewport_size({'width':width,'height':1000});page.wait_for_timeout(150)
     assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
    assert all(method not in ('set','apply','commit','add','delete') for _,method,_ in calls)
    page.close();assert not errors,errors
  browser.close()
 print('PASS actual LuCI Graphite ordinary/pro IPv4/IPv6 hover and keyboard details, split dynamic WAN/bridge/missing, compact 1440/390 responsive geometry; read-only synthetic addresses')
if __name__=='__main__':main()
