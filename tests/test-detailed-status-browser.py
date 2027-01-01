#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual native LuCI/Graphite class-loader fixture: native overview route,
native include data sources, read-only topology, shared switch cards, compact
tables and permissions. All RPC calls are isolated mocks.
"""
import argparse,copy,json,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
from graphite_shell_fixture import template_shell,complete_menu
ROUTE='admin/status/overview'
MOD='view.status.index'
def port(n,role,index,carrier,**kw):
 return {'name':n,'role':role,'ifindex':index,'carrier':carrier,'admin':'1','bridge':role=='lan','mtu':1500,'stats':{'rx_bytes':'9007199254740993','tx_bytes':'1024','rx_packets':'44','tx_packets':'8'},**kw}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--rootfs',type=Path,required=True);ap.add_argument('--chromium',required=True);ap.add_argument('--screenshots',type=Path);a=ap.parse_args()
 staged=Path(__file__).resolve().parents[1]/'overlay';native=a.rootfs
 menu=complete_menu(native,staged)
 assert menu['children']['admin']['children']['status']['children']['overview']['action']['type']=='template'
 sample={'ok':True,'known':True,'sampled':100.0,'ports':[port('lan1','lan',11,'1',speed=2500,duplex='full'),port('lan2','lan',12,'0'),port('pon0','pon',19,'1',optical={'state':'registered','active_mode':'xgpon','configured_mode':'xgpon'})]}
 info={'memory':{'total':512*1048576,'available':340*1048576,'free':220*1048576,'buffered':32*1048576,'cached':64*1048576},'swap':{'total':0},'root':{'used':32768,'total':65536},'tmp':{'used':1024,'total':8192},'uptime':12345,'load':[65535,32768,16384]}
 board={'hostname':'ponwrt-fixture','model':'Nokia XG-040G-MD · long optical modem model','system':'ARM Cortex-A53','kernel':'6.18.67','release':{'target':'airoha/an7581','description':'ImmortalWrt 25.12 Graphite fixture'}}
 device={'key':'br-lan/02:11:22:33:44:01','device':'br-lan','network':'lan','mac':'02:11:22:33:44:01','ips':['10.0.0.2','2001:db8::2'],'routerPort':'lan1','ports':['lan1'],'state':'reachable','count':0,'flowCoverage':True}
 inventory={'ok':True,'complete':True,'devices':[device],'flows':[],'flowComplete':True,'topology':{'lldp':'ready','ports':[{'port':'lan1','learned':1,'shared':False}]}}
 config={'system':{'main':{'.name':'main','.type':'system','zonename':'UTC'}},'ddns':{'fixture':{'.name':'fixture','.type':'service','lookup_host':'<img src=x onerror=window._pwn=1>','use_ipv6':'1','interface':'wan6'}},'network':{'wan':{'.name':'wan','.type':'interface','proto':'dhcp','device':'pon0'},'wan6':{'.name':'wan6','.type':'interface','proto':'dhcpv6','device':'pon0'}},'dhcp':{},'wireless':{},'firewall':{},'ponwrt_terminals':{'test':{'.name':'test','.type':'terminal','mac':device['mac'],'device':'br-lan','alias':'Studio NAS','icon':'nas'}}}
 wan={'interface':'wan','up':True,'proto':'dhcp','l3_device':'pon0','device':'pon0','uptime':6500,'data':{'leasetime':7200},'route':[{'target':'0.0.0.0','mask':0,'nexthop':'192.0.2.1'}],'ipv4-address':[{'address':'192.0.2.10','mask':24}],'dns-server':['192.0.2.53']}
 wan6={'interface':'wan6','up':True,'proto':'dhcpv6','l3_device':'pon0','device':'pon0','uptime':6600,'data':{},'route':[{'target':'::','mask':0,'nexthop':'fe80::1'}],'ipv6-address':[{'address':'2001:db8::100','mask':64,'valid':7200}],'ipv6-prefix':[{'address':'2001:db8:1::','mask':56,'valid':7200}],'dns-server':['2001:db8::53']}
 leases={'dhcp_leases':[{'hostname':'Studio <b>NAS</b>','macaddr':device['mac'],'ipaddr':'10.0.0.2','duid':'0011','iaid':'01','expires':3600}],'dhcp6_leases':[{'hostname':'Studio NAS','macaddr':device['mac'],'ip6addrs':['2001:db8::2/128','fd00::2/128'],'duid':'0011','iaid':'01','expires':3600}]}
 upnp={'rules':[{'host_hint':'<img src=x onerror=window._pwn=1> NAS','intaddr':'10.0.0.2','intport':443,'extport':55000,'proto':'TCP','descr':'Fixture <b>description</b>','expires':60,'num':'fixture-rule'}]}
 inc=[dict(name=n+'.js',type='file') for n in ('10_system','20_memory','25_storage','29_ports','30_network','40_dhcp','50_dsl','70_ddns','80_upnp')]
 fixture={'readonly':False,'writes':False,'empty':False,'denied':False,'extra':False,'ppp':False,'nomac':False,'other':False};calls=[];errors=[]
 def respond(x):
  if x['method']=='list':return {'jsonrpc':'2.0','id':x.get('id'),'result':{}}
  _,o,m,args=x['params'];args=args or {};calls.append((o,m,args));v={}
  if o=='session' and m=='access':v={'access':(fixture['writes'] and not fixture['readonly']) if args.get('function') in ('write','delete_rule') else not fixture['denied']}
  elif o=='file' and m=='list':
   path=args.get('path','')
   v={'entries':inc if path.endswith('/view/status/include') else [dict(name=q.name,type='file') for q in (native/'www/luci-static/resources/protocol').glob('*.js')] if path.endswith('/protocol') else []}
  elif o=='file' and m=='read':
   path=args.get('path','')
   v={'data':'42\n' if path.endswith('count') else '65536\n' if path.endswith('max') else json.dumps({'network':{'lan':{'ports':['lan1','lan2']},'wan':{'device':'pon0'}}}) if path.endswith('board.json') else ''}
  elif o=='uci' and m=='get':
   values=copy.deepcopy(config.get(args.get('config'),{}))
   if args.get('config')=='network' and fixture['extra']:values['vlan2']={'.name':'vlan2','.type':'bridge-vlan','device':'br-lan','vlan':'20','ports':['lan1:t','lan2:u*']}
   v={'values':values}
  elif o=='system' and m=='board':v={} if fixture['empty'] else board
  elif o=='system' and m=='info':v={} if fixture['empty'] else info
  elif o=='luci':
   if m=='getFeatures':v={'firewall4':True,'ipv6':True,'dnsmasq':True,'odhcpd':{'dhcpv4':True,'dhcpv6':True}}
   elif m=='getVersion':v={'branch':'LuCI','revision':'fixture'}
   elif m=='getUnixtime':v={'result':1760000000}
   elif m=='getCPUBench':v={'cpubench':' · bench'}
   elif m=='getCPUInfo':v={'cpuinfo':'ARM Cortex-A53 · 4 cores'}
   elif m=='getCPUUsage':v={'cpuusage':12}
   elif m=='getTempInfo':v={'tempinfo':'42 °C'}
   elif m=='getMountPoints':v={'result':[{'mount':'/mnt/test','device':'/dev/sda1','size':100*(1024**3),'free':50*(1024**3)}]}
   elif m=='getBuiltinEthernetPorts':v={'result':[{'device':'lan1','role':'lan'},{'device':'lan2','role':'lan'},{'device':'pon0','role':'wan'}]}
   elif m=='getOdhcp6cStats':v={'result':{'pon0':{'dhcp_reply':3}}}
   elif m=='getOnlineUsers':v={'onlineusers':2}
  elif o=='network' and m=='get_proto_handlers':v={'dhcp':{},'dhcpv6':{},'none':{},'pppoe':{}}
  elif o=='network.interface' and m=='dump':
   w4,w6=copy.deepcopy(wan),copy.deepcopy(wan6)
   if fixture['ppp']:
    w4.update(proto='pppoe',device='pon0.81',l3_device='pppoe-wan',data={})
    w4['ipv4-address'][0]['mask']=32
    w6.update(interface='wan_6',dynamic=True,device='pppoe-other' if fixture['other'] else 'pppoe-wan',l3_device='pppoe-other' if fixture['other'] else 'pppoe-wan')
   v={'interface':[] if fixture['empty'] else [w4,w6]}
  elif o=='network.device' and m=='status':
   v={'up':True,'carrier':True,'speed':2500,'duplex':'full','statistics':{},'macaddr':'02:00:00:00:00:01'}
   if fixture['extra'] and args.get('name')=='lan1':v['pse']={'c33-power-status':'delivering','c33-actual-power':3000}
  elif o=='dsl' and m=='metrics':v={'state':'Showtime','up':True,'mode':'VDSL2','uptime':6000,'downstream':{'data_rate':50000000,'snr':8.3},'upstream':{'data_rate':10000000,'snr':7.0}}
  elif o=='luci-rpc':
   if m=='getBoardJSON':v={'dsl':{'modem':{'type':'vdsl'}}} if fixture['extra'] else {}
   elif m=='getHostHints':v={device['mac']:{'name':'Studio NAS','ipaddrs':['10.0.0.2'],'ip6addrs':['2001:db8::2']}}
   elif m=='getDHCPLeases':v={'dhcp_leases':[],'dhcp6_leases':[]} if fixture['empty'] else leases
   elif m=='getNetworkDevices':
    v={'pon0':{'name':'pon0','up':True,'carrier':True,'type':1,'mac':'02:00:00:00:00:01'},'lan1':{'name':'lan1','up':True,'carrier':True,'type':1,'mac':'02:00:00:00:00:aa'},'lan2':{'name':'lan2','up':True,'carrier':False,'type':1}}
    if fixture['ppp']:
     v.update({'pon0.81':{'type':1,'devtype':'vlan','mac':None if fixture['nomac'] else '02:00:00:00:00:81'},'pppoe-wan':{'type':512},'pppoe-other':{'type':512}})
   else:v={}
  elif o=='luci.ddns' and m=='get_services_status':v={} if fixture['empty'] else {'fixture':{'next_update':'2026-12-30 10:00','ip':'2001:db8::123'}}
  elif o=='luci.upnp' and m=='get_status':v={'rules':[]} if fixture['empty'] else upnp
  elif o=='ponwrt.topology' and m=='read':v={'ok':True,'revision':0,'nodes':[],'positions':[],'ports':{'lan1':True,'lan2':True}}
  elif o=='ponwrt.wanvlan' and m=='switch_status':
   assert args in ({},{'include_optical':'1'}),args
   v={'ok':False} if fixture['denied'] else copy.deepcopy(sample)
   if args!={'include_optical':'1'}:
    for p in v.get('ports',[]):p.pop('optical',None)
  elif o=='ponwrt.terminals' and m=='snapshot':v={'ok':False} if fixture['denied'] else inventory
  elif o=='luci.airoha_npu' and m=='getPpeEntries':v={'entries':[],'bound_count':0}
  elif m in ('set','add','delete','apply','commit','save','switch_apply','delete_rule','probe','neighbor_probe'):
   raise AssertionError(('Unexpected automatic mutation',o,m,args))
  if fixture['denied'] and o in ('luci.ddns','luci.upnp','ponwrt.terminals','ponwrt.wanvlan') and m!='read':return {'jsonrpc':'2.0','id':x.get('id'),'result':[6]}
  return {'jsonrpc':'2.0','id':x.get('id'),'result':[0,v]}
 def html():
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+ROUTE,'documentroot':'/www','requestpath':ROUTE.split('/'),'dispatchpath':ROUTE.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':fixture['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2}
  return template_shell(staged,env,MOD,'pro')
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path=='/fixture':return r.fulfill(content_type='text/html; charset=utf-8',body=html())
  if path=='/ubus/':
   req=json.loads(r.request.post_data);return r.fulfill(content_type='application/json',body=json.dumps([respond(x) for x in req] if isinstance(req,list) else respond(req)))
  if path=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path.startswith('/luci-static/'):
   rel='www/'+path.lstrip('/');f=next((p/rel for p in (staged,native) if (p/rel).is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=b.new_context();ctx.route('**/*',handler)
  def opened(w=1440,ro=False,writes=False,empty=False,denied=False,extra=False,ppp=False,nomac=False,other=False):
   fixture.update(readonly=ro,writes=writes,empty=empty,denied=denied,extra=extra,ppp=ppp,nomac=nomac,other=other);calls.clear()
   q=ctx.new_page();q.set_viewport_size({'width':w,'height':950});q.on('pageerror',lambda e:errors.append(str(e)));q.goto('http://ponwrt.test/fixture')
   try:q.locator('.pg-detailed-status').wait_for(timeout=20000)
   except Exception:raise AssertionError({'errors':errors,'body':q.locator('#view').inner_text()[-1200:],'calls':calls[-20:]})
   q.wait_for_timeout(350);return q
  q=opened(writes=True)
  assert q.locator('.pg-status-tile').count()>=8,q.locator('.pg-detailed-status').inner_text()
  assert 'ponwrt-fixture' in q.locator('.pg-status-metrics').inner_text()
  assert q.locator('.pg-status-wide').count()==3
  assert q.locator('.pg-health-bar').count()>=7
  assert q.locator('[data-port=lan1]').count()==1 and q.locator('[data-port=pon0]').count()==1
  q.locator('[data-port=pon0]').click();assert 'XG-PON' in q.locator('[data-detail-port=pon0]').inner_text()
  assert q.locator('.pg-status-topology [data-node=n-auto-021122334401]').count()==1 and 'Studio NAS' in q.locator('.pg-status-topology').inner_text()
  assert q.locator('.pg-status-upstream[data-family=ipv4]').count()==1 and q.locator('.pg-status-upstream[data-family=ipv6]').count()==1
  print('WAN cards', q.locator('.pg-status-upstream').all_inner_texts())
  assert '192.0.2.10' in q.locator('.pg-status-upstream[data-family=ipv4]').inner_text()
  assert '2001:db8::100' in q.locator('.pg-status-upstream[data-family=ipv6]').inner_text()
  assert '02:00:00:00:00:01' in q.locator('.pg-status-upstream[data-family=ipv4]').inner_text()
  assert '租期剩余' in q.locator('.pg-status-upstream[data-family=ipv4]').inner_text()
  assert '租期剩余' in q.locator('.pg-status-upstream[data-family=ipv6]').inner_text()
  assert q.locator('.pg-status-table').count()>=5
  assert 'DHCPv6 统计' not in q.locator('.pg-status-upstream[data-family=ipv6]').inner_text()
  d6=q.get_by_text('DHCPv6 统计',exact=True);assert d6.is_visible()
  assert q.locator('#status_leases6').bounding_box()['y']<d6.bounding_box()['y']
  assert q.get_by_text('dhcp_reply',exact=True).is_visible()
  assert q.locator('.pg-status-tables img').count()==0 and not q.evaluate('window._pwn||false')
  assert q.locator('#status_leases button').count()==1 and q.locator('#status_leases6 button').count()==1 and q.locator('#upnp_status_table button').count()==1
  assert q.locator('.pg-status-topology-section button').filter(has_text='保存拓扑').count()==0
  h=q.locator('.pg-status-topology-section .pg-section-head')
  count=h.locator('.pg-status-topology-count');zoom=h.locator('.pg-graph-zoom')
  assert '已检测设备：1' in count.inner_text()
  assert abs(count.bounding_box()['y']-(zoom.bounding_box()['y']+(zoom.bounding_box()['height']-count.bounding_box()['height'])/2))<3
  assert zoom.bounding_box()['x']>count.bounding_box()['x']
  z=zoom.locator('.pg-graph-zoom-label');before=z.inner_text()
  zoom.get_by_role('button',name='放大').click();assert z.inner_text()!=before
  zoom.get_by_role('button',name='恢复默认').click()
  assert q.locator('.pg-status-topology .pg-graph-viewport').bounding_box()['y']-h.bounding_box()['y']-h.bounding_box()['height']<14
  assert not q.locator('.pg-status-topology .pg-graph-inspect,.pg-status-topology .pg-graph-status,.pg-status-topology button[data-node]').count()
  assert '将设备拖到' not in q.locator('.pg-status-topology').inner_text() and '已保存' not in q.locator('.pg-status-topology').inner_text()
  assert not q.locator('.pg-status-port-extra').count() and not q.locator('#dsl_status_table').count()
  assert not q.locator('.pg-detailed-status').get_by_text('DSL',exact=True).is_visible()
  assert not any(o=='dsl' for o,m,args in calls)
  assert '本地时间' not in q.locator('.pg-status-metrics').inner_text() and '温度' not in q.locator('.pg-status-metrics').inner_text()
  assert '运行时间' in q.locator('.pg-status-metrics').inner_text() and 'bench' not in q.locator('.pg-status-metrics').inner_text()
  if a.screenshots:a.screenshots.mkdir(parents=True,exist_ok=True);q.locator('.pg-detailed-status').screenshot(path=str(a.screenshots/'detailed-status-desktop.png'))
  q.close()
  for width in (390,1440):
   q=opened(width,ro=True)
   assert not q.locator('#status_leases button,#status_leases6 button,#upnp_status_table button').count()
   assert q.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
   if width==390:
    assert q.locator('.pg-status-topology .pg-graph-compact').count()==1
    assert q.locator('.pg-status-topology-count').is_visible() and not q.locator('.pg-status-topology-section .pg-graph-zoom').is_visible()
    assert q.locator('#status_leases td[data-label]').count()
    if a.screenshots:q.locator('.pg-detailed-status').screenshot(path=str(a.screenshots/'detailed-status-mobile.png'))
   q.close()
  q=opened(empty=True,denied=True)
  assert q.locator('.pg-status-upstream').count()==2 and '未检测到' in q.locator('.pg-status-upstream').first.inner_text()
  assert '物理端口状态暂不可读' in q.locator('.pg-switch-status').inner_text()
  assert '在线终端数据不可读' in q.locator('.pg-status-topology-count').inner_text()
  assert q.locator('.pg-detailed-status').count()==1 and not q.get_by_text('DHCPv6 统计',exact=True).is_visible()
  q.close()
  q=opened(extra=True)
  assert q.locator('.pg-status-port-extra').is_visible()
  assert '3.0 W' in q.locator('.pg-status-port-extra').inner_text() and 'VLAN 20' in q.locator('.pg-status-port-extra').inner_text()
  assert q.locator('#dsl_status_table').is_visible() and 'VDSL2' in q.locator('#dsl_status_table').inner_text()
  q.close()
  for nomac,other in ((False,False),(True,False),(False,True)):
   q=opened(ppp=True,nomac=nomac,other=other)
   a4=q.locator('.pg-status-upstream[data-family=ipv4]').inner_text();a6=q.locator('.pg-status-upstream[data-family=ipv6]').inner_text()
   assert 'PPPoE' in a4 and '租期剩余' not in a4 and '租期剩余' in a6,(a4,a6)
   for a,expected in ((a4,not nomac),(a6,not nomac and not other)):
    assert ('02:00:00:00:00:81' in a)==expected and ('接入 MAC 地址' in a)==expected,(a,expected)
    assert ('pon0.81' in a)==expected and '02:00:00:00:00:aa' not in a and '02:00:00:00:00:01' not in a,(a,expected)
   q.close()
  assert not errors,errors;b.close()
 print('PASS actual native Graphite detailed status route, shared switch/topology, health, interfaces, compact DHCP/DDNS/UPnP, permissions, no automatic writes and responsive 1440/390')
if __name__=='__main__':main()
