#!/usr/bin/env python3
'''Authentic native LuCI status loader; all RPCs intercepted, no real writes.'''
from pathlib import Path
import argparse,json,urllib.parse
from playwright.sync_api import sync_playwright
from graphite_shell_fixture import template_shell,complete_menu,translations

ROUTES={'routes':'admin/status/routes','routesj':'admin/status/routesj','nftables':'admin/status/nftables',
 'iptables':'admin/status/nftables/iptables','syslog':'admin/status/logs/syslog','dmesg':'admin/status/logs/dmesg',
 'processes':'admin/status/processes','load':'admin/status/realtime/load','bandwidth':'admin/status/realtime/bandwidth',
 'connections':'admin/status/realtime/connections','wireless':'admin/status/realtime/wireless','channel_analysis':'admin/status/channel_analysis'}
XSS='<img src=x onerror=window.pwned=1>'
DEV={'eth0':{'name':'eth0','ifindex':2,'flags':{'up':True},'link':{'carrier':True,'speed':1000,'duplex':'full'},'mac':'02:00:00:00:00:01','ipaddrs':[],'ip6addrs':[],'type':1}}
def main():
 p=argparse.ArgumentParser()
 for k in ('rootfs','staged','shared','screens'):p.add_argument('--'+k,type=Path,required=True)
 p.add_argument('--qemu',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--only',nargs='*')
 a=p.parse_args();root,stage,shared=map(Path.resolve,(a.rootfs,a.staged,a.shared));a.screens.mkdir(parents=True,exist_ok=True)
 menu=complete_menu(root,stage);tr=translations(a.qemu,root)
 state={'kind':'load','readonly':False,'traffic_tick':0};calls=[];errors=[]
 def respond(msg):
  if msg.get('method')=='list':return {'jsonrpc':'2.0','id':msg.get('id'),'result':{}}
  _,obj,method,args=msg['params'];args=args or {};calls.append((obj,method,args));code=0;out={}
  if obj=='uci' and method=='get':
   wifi={'radio0':{'.name':'radio0','.type':'wifi-device','.index':0,'band':'2g','channel':'6','type':'mac80211','disabled':'0'},
    'default_radio0':{'.name':'default_radio0','.type':'wifi-iface','.index':1,'device':'radio0','mode':'ap','ssid':'Fixture WiFi','network':'lan'}}
   out={'values':{'system':{'.name':'system','.type':'system','zonename':'UTC'}} if args.get('config')=='system' else wifi if args.get('config')=='wireless' and state['kind'] in ('wireless','channel_analysis') else {}}
  elif obj=='uci' and method=='changes':out={'changes':{}}
  elif obj=='luci' and method=='getFeatures':out={'nftables':True,'wifi':state['kind'] in ('wireless','channel_analysis')}
  elif obj=='session' and method=='access':out={'access':not state['readonly']}
  elif obj=='luci' and method=='getProcessList':out={'result':[{'PID':150,'USER':'root','COMMAND':'fixture worker '+XSS,'%CPU':9,'%MEM':4}]+[{'PID':151+i,'USER':'root','COMMAND':('/usr/bin/fixture --long-argument='+('x'*180)+' --end' if i%2 else 'short task'),'%CPU':i%10,'%MEM':i%5} for i in range(28)]}
  elif obj=='luci' and method=='getRealtimeStats':out={'result':[[1000,60,20,11],[1003,130,70,20],[1006,50,70,30],[1009,150,95,70]]}
  elif obj=='luci' and method=='getConntrackList':out={'result':[]}
  elif obj=='ponwrt.wanvlan' and method=='switch_status' and state['kind']=='bandwidth':
   state['traffic_tick']+=1;t=state['traffic_tick'];out={'ok':True,'known':True,'sampled':t*3,'boot_id':'physical-fixture','ports':[{'name':'lan1','role':'lan','ifindex':7,'carrier':'1','admin':'1','stats':{'rx_bytes':str(9007199254740993+t*375000),'tx_bytes':str(9007199254740993+t*750000)}}]}
  elif obj=='luci-rpc' and method=='getNetworkDevices':
   out=DEV if state['kind']!='bandwidth' else {**DEV,'lan1':{**DEV['eth0'],'name':'lan1','ifindex':7}}
  elif obj=='luci-rpc' and method=='getHostHints':out={}
  elif obj=='luci-rpc' and method=='getDHCPLeases':out={'dhcp_leases':[],'dhcp6_leases':[]}
  elif obj=='luci-rpc' and method=='getWirelessDevices':
   out={'radio0':{'up':True,'disabled':False,'config':{'band':'2g','channel':6},'interfaces':[{'section':'default_radio0','ifname':'wlan0','config':{'ssid':'Fixture WiFi','mode':'ap'},'iwinfo':{'ssid':'Fixture WiFi','bssid':'02:00:00:00:00:aa','mode':'Master','channel':6}}]}} if state['kind'] in ('wireless','channel_analysis') else {}
  elif obj=='iwinfo' and method=='freqlist':out={'results':[{'band':2,'channel':n,'mhz':2407+n*5,'restricted':False} for n in range(1,12)]}
  elif obj=='iwinfo' and method=='info':out={'bssid':'02:00:00:00:00:aa','ssid':'Fixture WiFi','channel':6,'mode':'Master','center_chan1':6,'htmode':'HT20','signal':-35,'noise':-95}
  elif obj=='iwinfo' and method=='scan':out={'results':[{'bssid':'02:00:00:00:00:bb','ssid':'Fixture Neighbour','mode':'Master','band':2,'channel':11,'signal':-52,'quality':45,'quality_max':70,'ht_operation':{'primary_channel':11,'secondary_channel_offset':'no secondary'}}]}
  elif obj=='network.interface' and method=='dump':out={'interface':[{'interface':'lan','l3_device':'eth0','device':'eth0','ipv4-address':[{'address':'192.0.2.1','mask':24}]}]}
  elif obj=='network.wireless' and method=='status':out={}
  elif obj=='log' and method=='read':out={'log':[{'time':1798500000000,'priority':3,'msg':XSS},{'time':1798500001000,'priority':4,'msg':'fixture warning'},{'time':1798500002000,'priority':6,'msg':'fixture info'}]}
  elif obj=='file' and method=='exec':
   cmd=args.get('command','');params=args.get('params',[])
   assert cmd not in ('/bin/kill','/etc/init.d/firewall'), 'forbidden fixture mutation'
   text=''
   if cmd=='/bin/dmesg':text='<3>[ 1.000] '+XSS+'\n<4>[ 2.000] fixture warning\n<6>[ 3.000] fixture info'
   elif cmd=='/sbin/ip':
    if '-j' in params:
     if 'neigh' in params:text='[]'
     elif 'route' in params:text=json.dumps([{'dst':'default','gateway':'192.0.2.254','dev':'eth0','protocol':'static','metric':10}]) if '-4' in params else '[]'
     else:text='[]'
    else:text='default via 192.0.2.254 dev eth0 proto static metric 10\n' if 'route' in params and '-4' in params else ''
   elif cmd=='/usr/sbin/nft':text=json.dumps({'nftables':[{'table':{'family':'inet','name':'fw4','handle':1}},{'chain':{'family':'inet','table':'fw4','name':'input','type':'filter','hook':'input','prio':0,'policy':'accept','handle':2}},{'rule':{'family':'inet','table':'fw4','chain':'input','expr':[{'counter':{'packets':17,'bytes':1234}},{'accept':None}],'handle':4}}]})
   elif cmd.endswith('iptables-save'):text='*filter\n:INPUT ACCEPT [0:0]\nCOMMIT\n'
   elif cmd in ('/usr/sbin/iptables','/usr/sbin/ip6tables'):
    assert params[:4]==['--line-numbers','-w','-nvxL','-t'] and len(params)==5
    addr='0.0.0.0/0' if cmd.endswith('/iptables') else '::/0'
    text=f'Chain INPUT (policy ACCEPT 3 packets, 300 bytes)\nnum pkts bytes target prot opt in out source destination\n1 17 1234 ACCEPT tcp -- * * {addr} {addr} tcp dpt:443\n'
   out={'code':0,'stdout':text,'stderr':''}
  elif obj=='file' and method=='stat':out={'path':args.get('path',''),'type':'file','size':32}
  elif obj=='file' and method=='read':out={'data':''}
  elif obj=='file' and method=='list':out={'entries':[]}
  return {'jsonrpc':'2.0','id':msg.get('id'),'result':[code,out]}
 def html(kind):
  path=ROUTES[kind];env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+path,'documentroot':'/www','requestpath':path.split('/'),'dispatchpath':path.split('/'),'pollinterval':1,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':state['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
  return template_shell(shared,env,'view.status.'+kind,'pro').replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
 def handler(req):
  u=urllib.parse.urlsplit(req.request.url);path=u.path
  if u.hostname!='ponwrt.test':return req.abort()
  if path=='/cgi-bin/luci/admin/menu':return req.fulfill(content_type='application/json',body=json.dumps(menu))
  if path.startswith('/cgi-bin/luci/'):return req.fulfill(content_type='text/html; charset=utf-8',body=html(state['kind']))
  if path=='/fixture-translations.js':return req.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/cgi-bin/cgi-exec':
   import shlex
   words=shlex.split(urllib.parse.parse_qs(req.request.post_data)['command'][0]);assert words[0] in ('/bin/dmesg','/usr/sbin/nft','/usr/sbin/iptables-save','/usr/sbin/ip6tables-save','/usr/sbin/iptables-legacy-save','/usr/sbin/ip6tables-legacy-save','/usr/sbin/iptables','/usr/sbin/ip6tables'),words
   reply=respond({'params':['fixture','file','exec',{'command':words[0],'params':words[1:]}]})
   return req.fulfill(content_type='text/plain',body=reply['result'][1]['stdout'])
  if path=='/ubus/':
   batch=json.loads(req.request.post_data);return req.fulfill(content_type='application/json',body=json.dumps([respond(x) for x in batch] if isinstance(batch,list) else respond(batch)))
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');f=next((d/'www'/rel for d in (stage,shared,root) if (d/'www'/rel).is_file()),None)
   if f:return req.fulfill(content_type={'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml'}.get(f.suffix,'application/octet-stream'),body=f.read_bytes())
  return req.fulfill(status=404,body='')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  for kind in a.only or ROUTES:
   for readonly in (False,True):
    state.update(kind=kind,readonly=readonly)
    ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler);pg=ctx.new_page();pg.set_default_timeout(10000);errors.clear();calls.clear()
    pg.on('pageerror',lambda e:errors.append(str(e)))
    try:
     pg.goto('http://ponwrt.test/cgi-bin/luci/'+ROUTES[kind]);pg.locator('.pg-pro-status-'+kind).wait_for();pg.wait_for_timeout(700)
     assert not errors,errors
     assert pg.locator('.pg-status-title .pg-icon').count()==1
     if kind in ('syslog','dmesg'):
      assert pg.locator('#syslog .pg-status-log-row[data-level=err]').count()==1
      assert pg.locator('#syslog .pg-status-log-row[data-level=warn]').count()==1
      assert XSS in pg.locator('#syslog').inner_text() and pg.locator('#syslog img').count()==0
      pg.locator('#logTextFilter').fill('fixture warning');pg.wait_for_function("document.querySelector('#syslog')?.textContent.includes('fixture warning') && !document.querySelector('#syslog')?.textContent.includes('fixture info')")
      pg.locator('#logTextFilter').fill('');pg.wait_for_function("document.querySelector('#syslog')?.textContent.includes('fixture info')")
     if kind=='iptables':
      pg.locator('#view [data-chain]').first.wait_for()
      for label in ('复位计数器','重启防火墙'):
       assert pg.get_by_role('button',name=label,exact=True).is_disabled()==readonly,label
      for label in ('隐藏空链','显示原始计数器'):
       assert pg.get_by_role('button',name=label,exact=True).is_enabled(),label
     if kind=='processes':
      assert pg.locator('#view table button').count()==87
      assert all(b.is_disabled()==readonly for b in pg.locator('#view table button').all())
      assert XSS in pg.locator('#view table').inner_text() and pg.locator('#view table img').count()==0
      assert pg.evaluate("[...document.querySelectorAll('.pg-pro-status-processes td:last-child button')].every(b=>getComputedStyle(b).whiteSpace==='nowrap'&&b.scrollWidth<=b.clientWidth+1)")
     if kind in ('wireless','channel_analysis'):
      assert pg.locator('.pg-status-chart').count()>0
      if kind=='wireless':assert pg.locator('.pg-status-chart').count()==2
      else:
       pg.get_by_text('radio0 (2.4GHz)',exact=True).click()
       pg.get_by_role('button',name='重新扫描',exact=True).click()
       pg.get_by_text('Fixture Neighbour',exact=False).first.wait_for(timeout=6000)
       assert pg.locator('.pg-status-chart svg g polyline').count()>=2
       hues=pg.locator('.pg-status-chart svg g polyline').evaluate_all("nodes=>nodes.map(n=>getComputedStyle(n).stroke)")
       assert len(set(hues))>=2,hues
       assert pg.locator('.pg-status-axis span').count()>=11
       assert pg.locator('.pg-status-chart svg > text:not([id])').count()==0
     if kind in ('load','connections','bandwidth'):
      graph=pg.locator('.pg-status-chart');assert graph.count()>=1
      assert graph.first.locator('polyline').count()>=2
      assert graph.first.evaluate("n=>getComputedStyle(n).backgroundColor!=='rgb(255, 255, 255)'")
      assert graph.first.locator('svg').get_attribute('viewBox')
      assert graph.first.locator('svg > text:not([id])').count()==0
      assert pg.locator('.pg-status-axis span').count()>0
      assert graph.first.locator('svg line').first.evaluate("n=>getComputedStyle(n).strokeDasharray!=='none'")
      assert pg.locator('.pg-status-axis').first.evaluate("n=>n.getBoundingClientRect().top>=n.previousElementSibling.getBoundingClientRect().bottom-1")
      if kind=='bandwidth':
       pg.get_by_text('lan1',exact=True).first.click()
       pg.wait_for_function("document.querySelector('[data-tab=lan1] #rx_bw_cur')?.textContent.includes('Mibit/s') || document.querySelector('[data-tab=lan1] #rx_bw_cur')?.textContent.includes('Kibit/s')",timeout=12000)
       assert pg.locator('[data-tab=lan1] [data-pg-bandwidth-series=rx]').count()>0
       assert any(o=='ponwrt.wanvlan' and m=='switch_status' for o,m,_ in calls)
       assert any(o=='luci' and m=='getRealtimeStats' and x.get('device')=='eth0' for o,m,x in calls)
       assert not any(o=='luci' and m=='getRealtimeStats' and x.get('device')=='lan1' for o,m,x in calls)
      if kind=='load':
       assert graph.first.locator('#load01').evaluate('n=>getComputedStyle(n).stroke')==pg.locator('strong[style*="#f00"]').first.evaluate('n=>getComputedStyle(n).borderBottomColor')
     if not readonly:
      pg.screenshot(path=a.screens/(kind+'-1440.png'),full_page=True)
      if kind=='processes':
       pg.set_viewport_size({'width':850,'height':900});pg.wait_for_timeout(150)
       assert pg.evaluate("[...document.querySelectorAll('.pg-pro-status-processes td:last-child button')].every(b=>getComputedStyle(b).whiteSpace==='nowrap'&&b.scrollWidth<=b.clientWidth+1)")
       pg.screenshot(path=a.screens/(kind+'-850.png'),full_page=False)
       assert pg.evaluate("[...document.querySelectorAll('.pg-pro-status-processes table td:first-child')].every(n=>getComputedStyle(n).whiteSpace==='nowrap')")
      pg.set_viewport_size({'width':390,'height':900});pg.wait_for_timeout(250)
      assert pg.evaluate('document.documentElement.scrollWidth <= innerWidth+2'),(kind,pg.evaluate('document.documentElement.scrollWidth'))
      if kind=='processes':assert pg.evaluate("[...document.querySelectorAll('.pg-pro-status-processes td:last-child button')].every(b=>getComputedStyle(b).whiteSpace==='nowrap'&&b.scrollWidth<=b.clientWidth+1)")
      pg.screenshot(path=a.screens/(kind+'-390.png'),full_page=True)
     assert not pg.evaluate('Boolean(window.pwned)')
     assert not errors,errors
     print('PASS native',kind,'readonly' if readonly else 'write-permitted/mobile',flush=True)
    except Exception:
     print('FAIL',kind,readonly,errors,pg.locator('body').inner_text()[:1200],calls[-15:],flush=True);raise
    finally:ctx.close()
  browser.close()
if __name__=='__main__':main()
