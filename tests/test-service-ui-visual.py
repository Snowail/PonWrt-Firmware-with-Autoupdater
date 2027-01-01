#!/usr/bin/env python3
"""Actual LuCI module loader, native form schemas, shared Graphite shell.
Only device/RPC/file responses are synthetic. No external requests and no
configure writes occur during initial rendering. Generates comparable pages
using the actual compiled Chinese catalogs from the verified image.
"""
from pathlib import Path
import argparse,json,re,subprocess,urllib.parse
from playwright.sync_api import sync_playwright

def sec(kind,sid,index,**opts):return {'.type':kind,'.name':sid,'.index':index,'.anonymous':False,**opts}
CONFIG={
 'luci':{'main':sec('core','main',0),'apply':sec('internal','apply',1,rollback='90')},
 'system':{'system':sec('system','system',0,hostname='fixture')},'wireless':{},
 'network':{'lan':sec('interface','lan',0,proto='static',device='br-lan',ipaddr='10.0.0.1',netmask='255.255.255.0'),'wan':sec('interface','wan',1,proto='pppoe',device='pon0.81'),'wan6':sec('interface','wan6',2,proto='dhcpv6',device='@wan'),'iptvwan':sec('interface','iptvwan',3,proto='dhcp',device='pon0.85'),'brlan':sec('device','brlan',4,type='bridge',name='br-lan',ports=['lan1','lan2'])},
 'firewall':{'defaults':sec('defaults','defaults',0,input='REJECT',output='ACCEPT',forward='REJECT'),'lan':sec('zone','lan',1,name='lan',network=['lan'],input='ACCEPT',output='ACCEPT',forward='ACCEPT'),'wan':sec('zone','wan',2,name='wan',network=['wan','wan6'],input='REJECT',output='ACCEPT',forward='REJECT',masq='1')},
 'dae':{'config':sec('dae','config',0,enabled='0',config_file='/etc/dae/config.dae')},
 'ddns':{'global':sec('ddns','global',0,ddns_dateformat='%F %R',ddns_loglines='250',upd_privateip='0',cacert='/etc/ssl/certs/ca-certificates.crt'),'home':sec('service','home',1,enabled='0',service_name='cloudflare.com-v4',lookup_host='router.example.net',domain='router.example.net',username='fixture-user',password='fixture-not-secret',use_https='1',use_ipv6='0',ip_source='network',ip_network='wan')},
 'natmap':{'mapping':sec('natmap','mapping',0,enable='0',udp_mode='1',family='ipv4',interface='wan',interval='30',stun_server='stun.example.net:3478',http_server='https://example.net/ip',port='5201')},
 'xfrpc':{'common':sec('xfrpc','common',0,enabled='0',server_addr='frps.example.net',server_port='7000',loglevel='5',token='fixture-not-secret'),'nas':sec('xfrpc','nas',1,enabled='0',type='tcp',local_ip='10.0.0.10',local_port='443',remote_port='8443')},
 'zerotier':{'global':sec('zerotier','global',0,enabled='0',secret='',port='9993',fw_allow_input='1'),'lab':sec('network','lab',1,enabled='0',id='1234567890abcdef',allow_managed='1',allow_global='0',allow_default='0',allow_dns='0',fw_allow_input='0',fw_allow_forward='0',fw_allow_masq='0')},
 'p910nd':{'printer':sec('p910nd','printer',0,device='/dev/usb/lp0',port='0',bidirectional='1',enabled='0',runas_root='0',mdns='0')},
 'udpxy':{'relay':sec('udpxy','relay',0,disabled='1',respawn='1',verbose='0',status='1',port='4022')},
 'upnpd':{'config':sec('upnpd','config',0,enabled='0',enable_natpmp='1',enable_upnp='1',secure_mode='1',internal_iface='lan',port='5000',ipv6_disable='1'),'allow':sec('perm_rule','allow',1,action='allow',ext_ports='1024-65535',int_addr='0.0.0.0/0',int_ports='1024-65535',comment='Allow high ports'),'deny':sec('perm_rule','deny',2,action='deny',ext_ports='0-65535',int_addr='0.0.0.0/0',int_ports='0-65535',comment='Default deny')},
}
def dev(i,**opts):return {'ifindex':i,'flags':{'up':True},'link':{'carrier':True,'speed':2500,'duplex':'full'},'stats':{'rx_bytes':182456789,'tx_bytes':41234567,'rx_packets':10000,'tx_packets':5000},'mac':'02:00:00:00:00:%02d'%i,'type':1,'mtu':1500,'qlen':1000,**opts}
DEVICES={'br-lan':dev(2,bridge=True,ports=['lan1','lan2'],ipaddrs=[{'address':'10.0.0.1','netmask':'255.255.255.0'}]),'lan1':dev(3),'lan2':dev(4),'pon0':dev(5),'pon0.81':dev(6),'pppoe-wan':dev(7)}
IFACES=[{'interface':'lan','proto':'static','device':'br-lan','l3_device':'br-lan','up':True,'uptime':3600,'ipv4-address':[{'address':'10.0.0.1','mask':24}]},{'interface':'wan','proto':'pppoe','device':'pon0.81','l3_device':'pppoe-wan','up':True,'uptime':3600,'ipv4-address':[{'address':'198.51.100.23','mask':32}]},{'interface':'wan6','proto':'dhcpv6','device':'pppoe-wan','l3_device':'pppoe-wan','up':True,'ipv6-address':[{'address':'2001:db8::23','mask':64}]},{'interface':'iptvwan','proto':'dhcp','device':'pon0.85','l3_device':'pon0.85','up':True,'ipv4-address':[{'address':'192.0.2.2','mask':24}]}]
HOSTS={'02:00:00:00:00:11':{'name':'Studio NAS','ipaddrs':['10.0.0.10']},'02:00:00:00:00:12':{'name':'Workstation','ipaddrs':['10.0.0.20']}}
ROUTES={'dae':('admin/services/dae','dae/main'),'ddns':('admin/services/remote-access/ddns','ddns/overview'),'natmap':('admin/services/remote-access/natmap','natmap'),'xfrpc':('admin/services/remote-access/xfrpc','xfrpc'),'zerotier':('admin/services/remote-access/zerotier/config','zerotier/config'),'ztinfo':('admin/services/remote-access/zerotier/interface','zerotier/interface'),'usb':('admin/system/usb/devices','system/ponwrt-usb'),'printer':('admin/system/usb/printer','p910nd'),'iptv':('admin/network/iptv/config','iptv/config'),'channels':('admin/network/iptv/channels','iptv/channels'),'udpxy':('admin/network/iptv/advanced','udpxy'),'gameblock':('admin/network/gameblock','network/gameblock'),'wol':('admin/services/ponwrt_wol','ponwrt/wol'),'upnp':('admin/services/upnp','upnp/upnp')}
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--staged',type=Path,required=True);p.add_argument('--shared',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--qemu',required=True);p.add_argument('--screens',type=Path,required=True);p.add_argument('--only',nargs='*');a=p.parse_args()
 root,staged,shared=map(Path.resolve,[a.rootfs,a.staged,a.shared]);native=root/'www'
 # Real .lmo lookup as admin/translations emits window.TR.
 expression='import {load_catalog,change_catalog,get_translations} from "luci.core"; load_catalog("zh-cn",directory); change_catalog("zh-cn"); print("window.TR={"); get_translations((key,val)=>print(sprintf("\\\"%08x\\\":%J,",key,val))); print("};");'
 tr=subprocess.check_output([a.qemu,'-L',str(root),str(root/'usr/bin/ucode'),'-L',str(root/'usr/lib/ucode'),'-D','directory='+str(root/'usr/lib/lua/luci/i18n'),'-e',expression])
 assert len(tr)>30000
 menu={'satisfied':True,'children':{}}
 byname={}
 for r in [root,shared,staged]:
  for f in (r/'usr/share/luci/menu.d').glob('*.json'):byname[f.name]=f
 for f in byname.values():
  for route,props in json.loads(f.read_text()).items():
   cur=menu
   for part in route.split('/'):cur=cur.setdefault('children',{}).setdefault(part,{'satisfied':True,'children':{}})
   cur.update(props)
 # Only fixture menus whose view paths exist; additional migration menus may
 # be loaded from the current staged root separately in integration QA.
 for k,(route,view) in ROUTES.items():
  cur=menu
  for part in route.split('/'):cur=cur.setdefault('children',{}).setdefault(part,{'satisfied':True,'children':{}})
  cur.setdefault('title',k);cur['action']={'type':'view','path':view}
 calls=[];fixture={'kind':'dae','readonly':False,'pro':False}
 def respond(m):
  if m['method']=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  _,obj,method,args=m['params'];args=args or {};calls.append((obj,method,args));d={};code=0
  if obj=='session' and method=='access':d={'access':not(fixture['readonly'] and args.get('function') in ('write','apply','run'))}
  elif obj=='uci' and method=='get':d={'values':CONFIG.get(args.get('config'),{})}
  elif obj=='uci' and method=='changes':d={'changes':{}}
  elif obj=='luci' and method=='getFeatures':d={'firewall4':True,'ipv6':True,'odhcpd':{'dhcpv4':False},'dnsmasq':{'dhcp':True,'dhcpv6':True},'wifi':False}
  elif obj=='luci-rpc' and method=='getNetworkDevices':d=DEVICES
  elif obj=='luci-rpc' and method=='getHostHints':d=HOSTS
  elif obj=='luci-rpc' and method=='getBoardJSON':d={'network':{'lan':{'device':'br-lan'},'wan':{'device':'pon0'}},'model':{'name':'Fixture MD'}}
  elif obj=='network.interface' and method=='dump':d={'interface':IFACES}
  elif obj=='network' and method=='get_proto_handlers':d={x:{'no_device':x=='pppoe'} for x in ('none','static','dhcp','pppoe','dhcpv6')}
  elif obj=='network.device' and method=='status':d=DEVICES.get(args.get('name'),{})
  elif obj=='file' and method=='list':
   d={'entries':[{'name':'cloudflare.com-v4.json','type':'file'}] if args.get('path')=='/usr/share/ddns/default' else []}
  elif obj=='file' and method=='read':
   path=args.get('path');v={'/proc/sys/net/netfilter/nf_conntrack_count':'263','/etc/dae/config.dae':'# Local neutral DAE configuration (fixture only)\nglobal {\n  log_level: info\n}\nrouting {\n  fallback: direct\n}\n','/usr/share/ddns/list':'cloudflare.com-v4\n','/usr/share/ddns/default/cloudflare.com-v4.json':'{"ipv4":true}', '/etc/iproute2/rt_tables':'255 local\n254 main\n253 default\n'}
   if path in v:d={'data':v[path]}
   else:code=4
  elif obj=='file' and method=='exec':
   cmd=args.get('command');argv=args.get('params',[]);out=''
   if cmd=='/usr/libexec/daeuniverse-pkg':
    out=json.dumps({'running':False,'id':None,'code':None,'log':'','before':[]} if argv==['status'] else [{'name':'dae','version':'2.1.3-r1'},{'name':'v2ray-geoip','version':'202610050438-r1'}])
   elif cmd=='/sbin/ifconfig':out='ztfixture Link encap:Ethernet  HWaddr 02:00:00:00:00:44\n          inet addr:192.0.2.44  Mask:255.255.255.0\n          inet6 addr: 2001:db8:1::44/64 Scope:Global\n          UP BROADCAST RUNNING MULTICAST  MTU:2800  Metric:1\n'
   d={'code':0,'stdout':out,'stderr':''}
  elif obj=='system' and method=='board':d={'model':'Nokia XG-040G-MD','board_name':'nokia_xg-040g-md-ubi','kernel':'6.18.67','release':{'version':'fixture'}}
  elif obj=='system' and method=='info':d={'memory':{'total':1073741824,'available':742456789},'uptime':3600,'load':[2000,1800,1400]}
  elif obj=='service' and method=='list':d={args.get('name','dae'):{'instances':{'instance1':{'running':False}}}}
  elif obj=='luci.ddns' and method=='get_ddns_state':d={'_enabled':False,'_version':'2.8.7','_services_list':'2026-12-25'}
  elif obj=='luci.ddns' and method=='get_services_status':d={'home':{'ip':'198.51.100.23','last_update':'Never','next_update':'Disabled','next_check':'—','pid':0}}
  elif obj=='luci.ddns' and method=='get_env':d={k:True for k in ['has_ipv6','has_ssl','has_proxy','has_bindhost','has_bindnet','has_dnsserver','has_cacerts','has_forceip','has_curl','has_wget','has_ddns','has_ip','has_uci']}
  elif obj=='luci.upnp' and method=='get_status':d={'rules':[{'num':'fixture1','host_hint':'Workstation','intaddr':'10.0.0.20','intport':3074,'extport':3074,'proto':'UDP','expires':720,'descr':'Game service'}]}
  elif obj=='ponwrt.iptv' and method=='status':d={'state':{'mode':'off'},'services':{'igmpproxy':False,'udpxy':False},'devices':[{'name':'lan1','lan':True},{'name':'lan2','lan':True},{'name':'pon0','lan':False}],'interfaces':[{'name':'lan','ipv4':['10.0.0.1/24']},{'name':'iptvwan','ipv4':['192.0.2.2/24']}]}
  elif obj=='ponwrt.iptv-playlist' and method=='status':d={'ok':True,'ready':False,'rows':[{'name':'演示频道 1','group':'电视','channel':'udp/239.1.2.3:1234'},{'name':'演示频道 2','group':'电视','channel':'rtp/239.1.2.4:1234'}]}
  elif obj=='ponwrt.gameblock' and method=='status':d={'ok':True,'active':False,'compatible':True,'preset':{'profile':'Steam','mode':'update','strategy':'dns','domains':['steamcontent.com']}}
  elif obj=='ponwrt.local' and method=='usb_status':d={'ok':True,'modems':[{'device':'eth9','driver':'rndis_host','proto':'dhcp','available':True,'carrier':'up'}],'draft':False,'apple_usb':False,'apple_tools':True,'usb':[{'path':'1-1','id':'0000:0001','product':'Fixture USB phone'}],'printers':[],'serial':[]}
  elif obj=='log' and method=='read':d={'log':[]}
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[code,d]}
 def html():
  route,view=ROUTES[fixture['kind']];env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+route,'documentroot':'/www','requestpath':route.split('/'),'dispatchpath':route.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':fixture['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2}
  mod='view.'+view.replace('/','.')
  return '''<!DOCTYPE html><html lang="zh-cn" data-darkmode="true"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><head><link rel="stylesheet" href="/luci-static/bootstrap/cascade.css"><link rel="stylesheet" media="only screen and (max-device-width:854px)" href="/luci-static/bootstrap/mobile.css"><link rel="stylesheet" href="/luci-static/ponwrt/style.css"><script src="/translations.js"></script><script src="/luci-static/resources/cbi.js"></script><script src="/luci-static/resources/luci.js"></script><script>localStorage.setItem('ponwrt.mode',%s);var L=new LuCI(%s);document.addEventListener('luci-loaded',()=>{L.require(%s);L.require('menu-ponwrt');});</script></head><body class="ponwrt-graphite"><div class="pg-shell"><aside class="pg-sidebar"><a class="pg-brand" href="#"><span class="pg-logo"><img src="/luci-static/ponwrt/logo.svg" width="28"></span><span class="pg-brand-text">PonWrt<small>Graphite</small></span></a><nav id="pg-navigation"></nav><div id="pg-sidebar-bottom"></div></aside><div class="pg-main"><header class="pg-toolbar"><button type="button" id="pg-drawer" class="pg-icon-button">☰</button><div id="pg-crumb" class="pg-crumb"></div><div id="pg-global-actions" class="pg-global-actions"></div><ul id="topmenu" style="display:none"></ul><div id="indicators"></div></header><div id="maincontent" class="container"><div id="tabmenu" style="display:none"></div><div id="view"></div></div><footer class="pg-footer">PonWrt · SNAPSHOT　 / LuCI backend</footer></div></div></body></html>'''%(json.dumps('pro' if fixture['pro'] else 'ordinary'),json.dumps(env),json.dumps(mod))
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path=='/fixture':return r.fulfill(content_type='text/html; charset=utf-8',body=html())
  if path=='/translations.js':return r.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/ubus/':
   b=json.loads(r.request.post_data);out=[respond(x) for x in b] if isinstance(b,list) else respond(b)
   return r.fulfill(content_type='application/json',body=json.dumps(out))
  if path=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/cgi-bin/cgi-exec':
   args=urllib.parse.parse_qs(r.request.post_data or '');cmd=args.get('command',[''])[0];calls.append(('cgi','exec',cmd))
   data='kmod-usb-printer: kmod-usb-printer\n' if 'package-manager-call' in cmd else ''
   return r.fulfill(content_type='text/plain',body=data)
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');paths=[shared/'www'/rel,staged/'www'/rel,native/rel] if path in ('/luci-static/ponwrt/style.css','/luci-static/resources/ponwrt/page.js','/luci-static/resources/ponwrt/icons.js','/luci-static/resources/menu-ponwrt.js') else [staged/'www'/rel,shared/'www'/rel,native/rel]
   f=next((x for x in paths if x.is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 a.screens.mkdir(parents=True,exist_ok=True)
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler)
  for kind in a.only or ROUTES:
   fixture.update(kind=kind,pro=True);calls.clear();page=ctx.new_page();errs=[];page.set_default_timeout(11000);page.on('pageerror',lambda e:errs.append(str(e)));page.goto('http://ponwrt.test/fixture')
   try:
    page.wait_for_selector('#view .pg-page-header h2');page.wait_for_selector('#pg-navigation .pg-nav-link.active');page.wait_for_timeout(1000)
    assert page.locator('#view .pg-page-header').count()==1
    assert not errs,errs
    if (staged/'www/luci-static/resources/ponwrt/services.css').exists():page.wait_for_function("document.querySelector('#pg-service-css')?.sheet != null")
    assert not [c for c in calls if c[0] in ('uci','rc','ponwrt.iptv','ponwrt.iptv-playlist','ponwrt.gameblock','ponwrt.local','file') and c[1] in ('set','add','delete','commit','apply','confirm','write','rollback','resume','draft','wol','save','clear','init')],calls
    assert 'Error: ' not in page.locator('#view').inner_text(),page.locator('#view').inner_text()
    if kind in ('dae','ddns','natmap','xfrpc','zerotier','ztinfo','usb','printer','iptv','channels','gameblock','wol','upnp','udpxy'):
     page.screenshot(path=a.screens/(kind+'-1440.png'),full_page=False)
    if kind=='dae':
     page.get_by_text('配置',exact=True).first.click()
     page.locator('.du-editor textarea').wait_for(state='visible')
     page.wait_for_timeout(450)
     assert not page.locator('.du-editor textarea').is_disabled()
     page.screenshot(path=a.screens/'dae-config-1440.png',full_page=False)
     page.get_by_text('服务状态',exact=True).first.click()
    if kind in ('zerotier','xfrpc'):
     page.locator('#service_status').get_by_text('未运行',exact=False).wait_for()
    if kind=='ddns':
     assert page.locator('[data-pg-service="ddns"] .cbi-section').first.locator('.cbi-section-table').count()>=1
    if kind=='iptv':
     for mode,field,hidden in [('bridge','#iptv-service-vlan','#iptv-sources'),('direct','#iptv-sources','#iptv-service-vlan'),('http','#iptv-http-port','#iptv-sources')]:
      page.locator('.pg-iptv-choice[data-mode="'+mode+'"]').click()
      assert page.locator(field).is_visible() and not page.locator(hidden).is_visible(),mode
      assert page.locator('.pg-iptv-choice[data-mode="'+mode+'"]').get_attribute('aria-pressed')=='true'
     page.screenshot(path=a.screens/'iptv-http-1440.png',full_page=False)
     page.locator('.pg-iptv-choice[data-mode="off"]').click()
    if kind=='gameblock':
     assert page.get_by_text('设备 MAC',exact=True).is_hidden()
    if kind=='natmap':
     page.get_by_role('button',name='编辑',exact=True).first.click()
     page.locator('.modal').wait_for()
     assert page.locator('.modal input').count()>=1
     page.keyboard.press('Escape')

    page.set_viewport_size({'width':390,'height':900});page.wait_for_timeout(180)
    if kind in ('usb','iptv','channels','gameblock','ddns','wol'):page.screenshot(path=a.screens/(kind+'-390.png'),full_page=True)
    overflow=page.evaluate('document.documentElement.scrollWidth-innerWidth')
    assert overflow<=2,(kind,overflow)
    if kind in ('iptv','channels'):
     tabs=page.locator('#tabmenu .tabs li > a')
     assert tabs.count()>=3
     assert tabs.evaluate_all("""els=>els.every(el=>{const r=el.getBoundingClientRect(),p=el.closest('.tabs').getBoundingClientRect();return r.width>0&&r.height>0&&r.left>=0&&r.right<=innerWidth+1&&r.top>=p.top-1&&r.bottom<=p.bottom+1})"""),'all three tabs must be fully visible on phone'

    print('PASS',kind,'actual class loader,',overflow,'px mobile horizontal overflow',flush=True)
   except Exception:
    print('FAIL',kind,errs,'\n',page.locator('#view').inner_text()[:1800],flush=True);page.screenshot(path=a.screens/(kind+'-failure.png'),full_page=True);raise
   finally:page.close()

  if not a.only:
   for kind in ('dae','iptv','upnp'):
    fixture.update(kind=kind,readonly=True,pro=True);calls.clear();p=ctx.new_page();p.set_default_timeout(10000);p.goto('http://ponwrt.test/fixture');p.wait_for_selector('#view .pg-page-header')
    if kind=='dae':
     p.get_by_role('button',name='启动',exact=True).wait_for()
     assert p.get_by_role('button',name='启动',exact=True).is_disabled()
     p.get_by_text('配置',exact=True).first.click()
     p.locator('.du-editor textarea').wait_for(state='visible')
     assert p.locator('.du-editor textarea').get_attribute('readonly') is not None
     assert p.get_by_role('button',name='保存文件',exact=True).is_disabled()
    elif kind=='iptv':
     assert p.locator('.pg-iptv-choice').count()==4
     assert all(x.is_disabled() for x in p.locator('.pg-iptv-choice').all())
    elif kind=='upnp':
     for b in p.locator('#upnp_status_table button').all():assert b.is_disabled()
    p.close()
   print('PASS actual read-only DAE operation/config editor, IPTV mode cards, UPnP delete controls',flush=True)
  browser.close()
if __name__=='__main__':main()
