#!/usr/bin/env python3
"""V4 independent task pages; actual LuCI loader, Graphite shell, exact native schemas.
Only device/RPC/file responses are synthetic. No external requests and no
configure writes occur during initial rendering. Generates comparable pages
using the actual compiled Chinese catalogs from the verified image.
"""
from pathlib import Path
import argparse,copy,json,re,subprocess,time,urllib.parse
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
# Long unsupported/insecure real-world rule layout fixture; no credentials are rendered.
LONG_DOMAIN='very-long-camera-and-studio-network-router-gateway-location.example.example.net'
for i,(name,host,ipv6,provider,https) in enumerate([('legacy4','yourhost.example.com','0','dyndns.org','0'),('legacy6','yourhost.example.com','1','custom-provider-with-a-long-description','0'),('long6',LONG_DOMAIN,'1','cloudflare.com-v4','0')],2):
 CONFIG['ddns'][name]=sec('service',name,i,enabled='0',service_name=provider,lookup_host=host,domain=host,username='not-displayed',password='fixture-not-secret',use_https=https,use_ipv6=ipv6,ip_source='network',ip_network='wan6' if ipv6=='1' else 'wan')
CONFIG['zerotier']['global']['enabled']='1';CONFIG['zerotier']['lab']['enabled']='1'
DEVICES={'br-lan':dev(2,bridge=True,ports=['lan1','lan2'],ipaddrs=[{'address':'10.0.0.1','netmask':'255.255.255.0'}]),'lan1':dev(3),'lan2':dev(4),'pon0':dev(5),'pon0.81':dev(6),'pppoe-wan':dev(7)}
IFACES=[{'interface':'lan','proto':'static','device':'br-lan','l3_device':'br-lan','up':True,'uptime':3600,'ipv4-address':[{'address':'10.0.0.1','mask':24}]},{'interface':'wan','proto':'pppoe','device':'pon0.81','l3_device':'pppoe-wan','up':True,'uptime':3600,'ipv4-address':[{'address':'198.51.100.23','mask':32}]},{'interface':'wan6','proto':'dhcpv6','device':'pppoe-wan','l3_device':'pppoe-wan','up':True,'ipv6-address':[{'address':'2001:db8::23','mask':64}]},{'interface':'iptvwan','proto':'dhcp','device':'pon0.85','l3_device':'pon0.85','up':True,'ipv4-address':[{'address':'192.0.2.2','mask':24}]}]
HOSTS={'02:00:00:00:00:11':{'name':'Studio NAS','ipaddrs':['10.0.0.10']},'02:00:00:00:00:12':{'name':'Workstation','ipaddrs':['10.0.0.20']}}
ROUTES={'dae': ('admin/ponwrt/basic/services/dae', 'ponwrt/basic/services/dae'), 'ddns': ('admin/ponwrt/basic/services/remote-access/ddns', 'ponwrt/basic/services/ddns'), 'natmap': ('admin/ponwrt/basic/services/remote-access/natmap', 'ponwrt/basic/services/natmap'), 'xfrpc': ('admin/ponwrt/basic/services/remote-access/xfrpc', 'ponwrt/basic/services/xfrpc'), 'zerotier': ('admin/ponwrt/basic/services/remote-access/zerotier', 'ponwrt/basic/services/zerotier'), 'usb': ('admin/ponwrt/basic/system/usb/mobile', 'ponwrt/basic/system/usb'), 'printer': ('admin/ponwrt/basic/system/usb/printer', 'ponwrt/basic/system/printer'), 'iptv': ('admin/ponwrt/basic/services/iptv/config', 'ponwrt/basic/services/iptv'), 'channels': ('admin/ponwrt/basic/services/iptv/channels', 'ponwrt/basic/services/channels'), 'gameblock': ('admin/ponwrt/basic/services/gameblock', 'ponwrt/basic/services/gameblock'), 'wol': ('admin/ponwrt/basic/services/wol', 'ponwrt/basic/services/wol'), 'upnp': ('admin/ponwrt/basic/services/upnp', 'ponwrt/basic/services/upnp')}
def default_game_matrix():
 names=['PlayStation','Switch','Xbox','Steam','Epic']
 ps=[f'f{rg}01.{gen}.update.playstation.net' for gen in ('ps3','ps4','ps5','psp2') for rg in (('jp','us','au','uk','eu','kr','sa','tw','ru','mx','cn') if gen=='psp2' else ('au','br','cn','eu','hk','jp','kr','mx','ru','sa','tw','uk','us'))]
 return {'version':1,'revision':0,'scope':'global','devices':[],'allow':[],'rows':[{'profile':n,'enabled':False,'approved':False,'level':'firmware','domains':ps if n=='PlayStation' else ['sun.hac.lp1.d4c.nintendo.net'] if n=='Switch' else []} for n in names]}
GAME_BUILTINS=[{'profile':'PlayStation','domains':['get.net.playstation.net','post.net.playstation.net','ena.net.playstation.net','status.playstation.com']},{'profile':'Switch','domains':['ctest.cdn.nintendo.net','ctest-dl-lp1.cdn.nintendo.net','ctest-ul-lp1.cdn.nintendo.net','api.hac.lp1.ctest.srv.nintendo.net','ctest.p01.ctest.srv.nintendo.net','ctest-ipv6.p01.ctest.srv.nintendo.net','ctest-dl.p01.lp1.ctest.srv.nintendo.net','ctest-ul.p01.lp1.ctest.srv.nintendo.net','api.p01.lp1.ctest.srv.nintendo.net']}]
def game_domains(c):
 return sorted({d for r in c['rows'] if r['enabled'] for d in r['domains'] if not any(d==a or d.endswith('.'+a) for a in c['allow'])})
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--staged',type=Path,required=True);p.add_argument('--shared',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--qemu',required=True);p.add_argument('--screens',type=Path,required=True);p.add_argument('--only',nargs='*');p.add_argument('--actions-only',action='store_true');p.add_argument('--readonly-only',action='store_true');p.add_argument('--wol-only',action='store_true');p.add_argument('--playlist-only',action='store_true');p.add_argument('--zt-actions-only',action='store_true');p.add_argument('--zt-native-only',action='store_true');p.add_argument('--iptv-actions-only',action='store_true');p.add_argument('--config-errors-only',action='store_true');p.add_argument('--gameblock-catalog-only','--gameblock-matrix-only',dest='gameblock_catalog_only',action='store_true');a=p.parse_args()
 root,staged,shared=map(Path.resolve,[a.rootfs,a.staged,a.shared]);native=root/'www'
 # Use the exact real theme brand SVG/markup, not a stale test-specific logo.
 header=(shared/'usr/share/ucode/luci/template/themes/ponwrt/header.ut').read_text()
 brand=re.search(r'<a class="pg-brand"[^>]*>.*?</a>',header,re.S).group(0)
 brand=re.sub(r'href="[^"]*"','href="#"',brand,count=1)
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
 calls=[];fixture={'kind':'dae','readonly':False,'pro':False,'delta':{},'pending':False,'gameactive':False,'ztauth':False,'ztready':False,'ztpending':False,'ztbound':False,'ztrequest':None}; original=copy.deepcopy(CONFIG)
 def respond(m):
  if m['method']=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  _,obj,method,args=m['params'];args=args or {};calls.append((obj,method,args));d={};code=0
  if obj=='session' and method=='access':d={'access':not(fixture['readonly'] and args.get('function') in ('write','apply','run'))}
  elif obj=='uci' and method=='get':
   name=args.get('config');d={'values':CONFIG.get(name,{})}
   if name==fixture.get('config_error'):code=4;d={}
   elif name==fixture.get('config_empty'):d={'values':{}}
  elif obj=='ponwrt.geodata' and method=='status':
   updated=fixture.get('geodata_updated',False);d={'ok':True,'geoip':{'source':'custom' if fixture.get('geo_custom',False) else 'MetaCubeX','date':'2026-12-29T04:19:52Z' if updated else '2026-12-28T04:19:52Z','updatable':not fixture.get('geo_custom',False)},'geosite':{'source':'MetaCubeX','date':'2026-12-29T04:19:52Z' if updated else '2026-12-27T04:19:52Z','updatable':True}}
   if updated:d['job']={'id':'77','state':'done'}
  elif obj=='ponwrt.geodata' and method=='update':
   assert args=={'accept':True} and not fixture['readonly'];fixture['geodata_updated']=True;d={'ok':True,'id':'77'}
  elif obj=='ponwrt.doona' and method=='status':d={'ok':True,'installed':True,'configured':fixture.get('doona_configured',False),'panel_running':fixture.get('doona_running',False),'autostart':fixture.get('doona_auto',False),'https':fixture.get('doona_https',True),'supported':True,'ready':fixture.get('doona_ready',False),'running':fixture.get('dae_running',False),'guard_ok':not fixture.get('dae_old',False),'stock':fixture.get('dae_old',False),'peer_conflict':False,'url':'https://router.lan:9528/ui/' if fixture.get('doona_ready') else None}
  elif obj=='ponwrt.doona' and method in ('service_start','service_stop','repair'):
   assert args=={'accept':True};fixture['dae_running']=method=='service_start';fixture['dae_old']=False;d={'ok':True}
  elif obj=='ponwrt.doona' and method in ('auto_enable','auto_disable','runtime_start','runtime_stop'):
   assert args=={'accept':True} and not fixture['readonly'];d={'ok':True}
   if method=='auto_enable':fixture['doona_auto']=True;fixture['doona_configured']=True
   elif method=='auto_disable':fixture['doona_auto']=False
   elif method=='runtime_start':fixture['doona_running']=True;fixture['doona_configured']=True
   else:fixture['doona_running']=False;fixture['doona_ready']=False
  elif obj=='uci' and method=='changes':d={'changes':fixture['delta']}
  elif obj=='uci' and method in ('add','set'):
   cf=args['config'];sid=args.get('section') or args.get('name');vals=args.get('values',{});delta=fixture['delta'].setdefault(cf,[])
   if method=='add':
    assert sid;CONFIG[cf][sid]=sec(args['type'],sid,len(CONFIG[cf]));delta.append(['set',sid,args['type']]);d={'section':sid}
   CONFIG[cf][sid].update(vals);delta.extend([['set',sid,k,v] for k,v in vals.items()])
   if fixture.get('inject-extra'):fixture['delta']['network']=[['set','lan','ipaddr','10.0.0.2']]
  elif obj=='uci' and method=='order':pass
  elif obj=='luci' and method=='getFeatures':d={'firewall4':True,'ipv6':True,'odhcpd':{'dhcpv4':False},'dnsmasq':{'dhcp':True,'dhcpv6':True},'wifi':False}
  elif obj=='luci-rpc' and method=='getNetworkDevices':d=DEVICES
  elif obj=='luci-rpc' and method=='getHostHints':d=HOSTS
  elif obj=='luci-rpc' and method=='getBoardJSON':d={'network':{'lan':{'device':'br-lan'},'wan':{'device':'pon0'}},'model':{'name':'Fixture MD'}}
  elif obj=='network.interface' and method=='dump':d={'interface':IFACES}
  elif obj=='network' and method=='get_proto_handlers':d={x:{'no_device':x=='pppoe'} for x in ('none','static','dhcp','pppoe','dhcpv6')}
  elif obj=='network.device' and method=='status':d=DEVICES.get(args.get('name'),{})
  elif obj=='file' and method=='list':
   d={'entries':[{'name':'cloudflare.com-v4.json','type':'file'}] if args.get('path')=='/usr/share/ddns/default' else [{'name':'config.dae','type':'file'}] if args.get('path')=='/etc/dae' else []}
  elif obj=='file' and method=='read':
   path=args.get('path');v={'/proc/sys/net/netfilter/nf_conntrack_count':'263','/etc/dae/config.dae':'# Local neutral DAE configuration (fixture only)\nglobal {\n  log_level: info\n}\nrouting {\n  fallback: direct\n}\n','/usr/share/ddns/list':'cloudflare.com-v4\n','/usr/share/ddns/default/cloudflare.com-v4.json':json.dumps({'ipv4':{'url':'update_cloudflare_com_v4.sh'},'ipv6':{'url':'update_cloudflare_com_v4.sh'}}), '/etc/iproute2/rt_tables':'255 local\n254 main\n253 default\n'}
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
  elif obj=='service' and method=='list':d={args.get('name','dae'):{'instances':{'instance1':{'running':args.get('name')=='zerotier'}}}}
  elif obj=='luci.ddns' and method=='get_ddns_state':d={'_enabled':False,'_version':'2.8.7','_services_list':'2026-12-25'}
  elif obj=='luci.ddns' and method=='get_services_status':d={'home':{'ip':'198.51.100.23','last_update':'Never','next_update':'Disabled','next_check':'—','pid':0},'legacy4':{'ip':'198.51.100.42','pid':0},'legacy6':{'ip':'2001:db8:1234:5678:1234:5678:abcd:effe','pid':0},'long6':{'ip':'2001:db8:8765:4321::5','pid':0}}
  elif obj=='luci.ddns' and method=='get_env':d={k:True for k in ['has_ipv6','has_ssl','has_proxy','has_bindhost','has_bindnet','has_dnsserver','has_cacerts','has_forceip','has_curl','has_wget','has_ddns','has_ip','has_uci']}
  elif obj=='luci.upnp' and method=='get_status':d={'rules':[{'num':'1','host_hint':'Workstation','intaddr':'10.0.0.20','intport':3074,'extport':3074,'proto':'UDP','expires':720,'descr':'Game service'}]}
  elif obj=='ponwrt.zerotier' and method=='status':
   if fixture['ztpending']:d={'ok':True,'pending':True,'remaining':82,'ready':fixture['ztready'],'reason':'await_interface' if not fixture['ztready'] else None}
   else:
    active=fixture['ztauth'];bound=fixture['ztbound'];d={'ok':True,'global':True,'live_available':True,'orphans':[],'networks':[{'id':'1234567890abcdef','enabled':True,'safe':True,'joined':'OK' if active else 'ACCESS_DENIED','device':'ztfixture' if active else None,'interface':'studiozt','want_dns':True,'ipv4':['192.0.2.34/24'] if active else [],'ipv6':['2001:db8::34/64'] if active else [],'dns_scope':'dns_included' if bound else 'dns_whitelist','dns_runtime':'included' if bound else 'unknown','auto_ready':active and not bound,'manual_ready':active and not bound,'configured':bound,'bound':bound}]}
   if fixture.get('ztnative') and not fixture['ztpending']:
    d['networks'][0].update(safe=False,can_configure=True,joined='OK',device='ztfixture',interface='existingzt' if not fixture.get('ztmultiple') else None,ipv4=['192.0.2.34/24'],ipv6=['2001:db8::34/64'],native=True,candidates=['existingzt','meshzt'] if fixture.get('ztmultiple') else ['existingzt'],configured=True,bound=True,auto_ready=False,manual_ready=False,dns_scope='dns_included',dns_runtime='included')
  elif obj=='ponwrt.zerotier' and method=='preview':
   req=json.loads(args['request']);fixture['ztrequest']=req;d={'ok':True,'change':True,'expect':'c'*32,'summary':['仅创建已核对的实际接口及所选 DNS 监听项']}
  elif obj=='ponwrt.zerotier' and method=='apply':
   assert json.loads(args['request'])==fixture['ztrequest'] and args['expect']=='c'*32;fixture['ztpending']=True;fixture['ztready']=False;d={'ok':True,'token':'d'*32,'seconds':90}
  elif obj=='ponwrt.zerotier' and method=='confirm':
   assert args['token']=='d'*32 and fixture['ztready'];fixture['ztpending']=False
   if fixture['ztrequest']['action']=='bind':fixture['ztbound']=True
   d={'ok':True}
  elif obj=='ponwrt.zerotier' and method=='rollback':
   assert args['token']=='d'*32;fixture['ztpending']=False;d={'ok':True}
  elif obj=='ponwrt.iptv' and method=='status':
   d={'state':{'mode':fixture.get('iptv_readonly_mode','off')},'eligible':{'pon':[{'name':'pon0'}],'ports':[{'name':'lan1'},{'name':'lan2'}],'upstream':[{'name':'iptvwan','device':'pon0.85'}],'downstream':[{'name':'lan','device':'br-lan'}]},'services':{'igmpproxy':False,'udpxy':False},'devices':[{'name':'lan1','lan':True},{'name':'lan2','lan':True},{'name':'pon0','lan':False},{'name':'lan99','lan':True},{'name':'zt-test','lan':True}],'interfaces':[{'name':'lan','ipv4':['10.0.0.1/24']},{'name':'iptvwan','ipv4':['192.0.2.2/24']},{'name':'wan','ipv4':['198.51.100.23/32']},{'name':'loopback','ipv4':['127.0.0.1/8']},{'name':'zt-test','ipv4':['192.0.2.3/24']}]}
   if fixture['pending']:d['pending']={'token':'a'*32,'expires':4102444800,'rollback_seconds':90}
  elif obj=='ponwrt.iptv' and method=='preview':d={'ok':True,'changes':['Apply known IPTV interfaces only'],'token':'a'*32}
  elif obj=='ponwrt.iptv' and method=='apply':fixture['pending']=True;d={'ok':True,'token':'a'*32,'rollback_seconds':90}
  elif obj=='ponwrt.iptv' and method in ('confirm','rollback'):fixture['pending']=False;d={'ok':True}
  elif obj=='ponwrt.iptv-playlist' and method=='status':d={'ok':True,'ready':a.playlist_only,'addr':'10.0.0.1','rows':[{'name':'演示频道 1','group':'电视','channel':'udp/239.1.2.3:1234'},{'name':'演示频道 2','group':'电视','channel':'rtp/239.1.2.4:1234'}]}
  elif obj=='ponwrt.iptv-playlist' and method=='subscription':d={'ok':True,'addr':'10.0.0.1','token':'b'*64}
  elif obj=='ponwrt.gameblock' and method=='matrix_status':
   q=fixture.get('game_matrix') or default_game_matrix();d={'ok':True,'config':q,'domains':game_domains(q),'count':sum(r['enabled'] for r in q['rows']),'allow':q['allow']+[d for g in GAME_BUILTINS for d in g['domains']],'builtin':GAME_BUILTINS,'active':bool(game_domains(q)),'compatible':True,'scope_available':True,'recovery':False,'legacy':False,'devices':{'02:00:00:00:00:11':'192.0.2.11'}}
  elif obj=='ponwrt.gameblock' and method=='matrix_suggest':
   row=next(r for r in default_game_matrix()['rows'] if r['profile']==args['profile']);v=copy.deepcopy(row['domains'])
   if args['level']=='expanded' and args['profile']=='PlayStation':v+=['pc.ps5.update.playstation.net']
   if args['level']=='platform':v=['playstation.com','playstation.net']
   d={'ok':True,'domains':v}
  elif obj=='ponwrt.gameblock' and method=='matrix_preview':
   q=json.loads(args['request'])['config'];d={'ok':True,'domains':game_domains(q),'scope':q['scope'],'allow':q['allow'],'count':sum(r['enabled'] for r in q['rows'])}
  elif obj=='ponwrt.gameblock' and method=='matrix_apply':
   req=json.loads(args['request']);assert req['confirmed'] is True
   q=req['config'];q['revision']+=1
   for r in q['rows']:r['approved']=r['enabled'] or r.get('approved',False)
   fixture['game_matrix']=q;d={'ok':True}
  elif obj=='ponwrt.gameblock' and method=='matrix_verify':d={'ok':True,'active':True,'blocked':3,'tested':3,'connectivity':[{'domain':'status.playstation.com','resolved':True}],'scope':'devices'}
  elif obj=='ponwrt.gameblock' and method=='status':d={'ok':True,'active':fixture['gameactive'],'compatible':True,'preset':fixture.get('game_preset',{'profile':'Steam','mode':'update','strategy':'dns','domains':['steamcontent.com']})}
  elif obj=='ponwrt.gameblock' and method=='catalog':
   d={'ok':False,'error':'Unavailable'} if fixture.get('game_catalog_error') or args.get('profile')!='PlayStation' else {'ok':True,'source':'MetaCubeX','category':'PLAYSTATION','mode':'platform','domains':['playstation.com','playstation.net','playstationnetwork.com','sonyentertainmentnetwork.com'],'total':5}
  elif obj=='ponwrt.gameblock' and method=='preview':d={'ok':True,'policy':json.loads(args['request'])}
  elif obj=='ponwrt.gameblock' and method=='apply':
   req=json.loads(args['request']);assert req['confirmed'] is True and req['whole_lan'] is True;fixture['game_preset']=req;fixture['gameactive']=True;d={'ok':True}
  elif obj=='ponwrt.gameblock' and method=='resume':fixture['gameactive']=True;d={'ok':True}
  elif obj=='ponwrt.gameblock' and method=='rollback':fixture['gameactive']=False;d={'ok':True}
  elif obj=='ponwrt.local' and method in ('draft','wol'):d={'ok':True}
  elif obj=='ponwrt.local' and method=='usb_status':d={'ok':True,'modems':[{'device':'eth9','driver':'rndis_host','proto':'dhcp','available':True,'carrier':'up'}],'draft':False,'apple_usb':False,'apple_tools':True,'usb':[{'path':'1-1','id':'0000:0001','product':'Fixture USB phone'}],'printers':[],'serial':[]}
  elif obj=='log' and method=='read':d={'log':[]}
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[code,d]}
 def html():
  route,view=ROUTES[fixture['kind']];env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+route,'documentroot':'/www','requestpath':route.split('/'),'dispatchpath':route.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':fixture['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2}
  mod='view.'+view.replace('/','.')
  return '''<!DOCTYPE html><html lang="zh-cn" data-darkmode="true"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><head><link rel="stylesheet" href="/luci-static/bootstrap/cascade.css"><link rel="stylesheet" media="only screen and (max-device-width:854px)" href="/luci-static/bootstrap/mobile.css"><link rel="stylesheet" href="/luci-static/ponwrt/style.css"><script src="/translations.js"></script><script src="/luci-static/resources/cbi.js"></script><script src="/luci-static/resources/luci.js"></script><script>localStorage.setItem('ponwrt.mode',%s);var L=new LuCI(%s);document.addEventListener('luci-loaded',()=>{L.require(%s);L.require('menu-ponwrt');});</script></head><body class="ponwrt-graphite"><div class="pg-shell"><aside class="pg-sidebar">%s<nav id="pg-navigation"></nav><div id="pg-sidebar-bottom"></div></aside><div class="pg-main"><header class="pg-toolbar"><button type="button" id="pg-drawer" class="pg-icon-button">☰</button><div id="pg-crumb" class="pg-crumb"></div><div id="pg-global-actions" class="pg-global-actions"></div><ul id="topmenu" style="display:none"></ul><div id="indicators"></div></header><div id="maincontent" class="container"><div id="tabmenu" style="display:none"></div><div id="view"></div></div><footer class="pg-footer">PonWrt · SNAPSHOT　 / LuCI backend</footer></div></div></body></html>'''%(json.dumps('pro' if fixture['pro'] else 'basic'),json.dumps(env),json.dumps(mod),brand)
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname not in ('ponwrt.test','10.0.0.1'):return r.abort()
  if path=='/fixture' or path=='/cgi-bin/luci/'+ROUTES[fixture['kind']][0]:return r.fulfill(content_type='text/html; charset=utf-8',body=html().replace('data-darkmode="true"','data-darkmode="'+fixture.get('theme','true')+'"'))
  if path=='/translations.js':return r.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/ubus/':
   b=json.loads(r.request.post_data);out=[respond(x) for x in b] if isinstance(b,list) else respond(b)
   return r.fulfill(content_type='application/json',body=json.dumps(out))
  if path.startswith('/cgi-bin/luci/admin/uci/'):
   calls.append(('native-ui',path.split('/')[-1],{}))
   if path.endswith('/apply_rollback'):return r.fulfill(status=200,content_type='application/json',body=json.dumps({'token':'fixture-check'}))
   if path.endswith('/confirm'):fixture['delta']={};return r.fulfill(status=200,body='')
   return r.fulfill(status=500,body='unchecked apply forbidden')
  if path=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/cgi-bin/cgi-exec':
   args=urllib.parse.parse_qs(r.request.post_data or '');cmd=args.get('command',[''])[0];calls.append(('cgi','exec',cmd))
   data='kmod-usb-printer: kmod-usb-printer\n' if 'package-manager-call' in cmd else json.dumps({'remote_addr':'10.0.0.5','server_addr':'10.0.0.1','inbound_devices':['br-lan'],'inbound_interfaces':['lan']}) if 'luci-peeraddr' in cmd else ''
   return r.fulfill(content_type='text/plain',body=data)
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');owned=path.startswith('/luci-static/resources/view/ponwrt/basic/') or path.startswith('/luci-static/resources/ponwrt/basic/') or path=='/luci-static/resources/view/network/gameblock.js';paths=[staged/'www'/rel,shared/'www'/rel,native/rel] if owned else [shared/'www'/rel,staged/'www'/rel,native/rel]
   f=next((x for x in paths if x.is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 a.screens.mkdir(parents=True,exist_ok=True)
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler)
  if a.gameblock_catalog_only:
   url='http://ponwrt.test/cgi-bin/luci/'+ROUTES['gameblock'][0]
   def open_game(readonly=False,pro=False):
    fixture.update(kind='gameblock',readonly=readonly,pro=pro,gameactive=False,game_matrix=default_game_matrix())
    calls.clear();p=ctx.new_page();p.goto(url);p.locator('#view .pg-fwupdate').wait_for();return p
   p=open_game()
   ps='Sony PlayStation';sw='Nintendo Switch'
   assert p.locator('.pg-fwupdate-row').count()==6
   built=p.locator('.pg-fwupdate-builtins');assert built.locator('.pg-basic-pill').count()==13
   assert built.get_by_text('get.net.playstation.net',exact=True).is_visible() and built.get_by_text('ctest-ipv6.p01.ctest.srv.nintendo.net',exact=True).is_visible()
   assert built.get_by_role('button').count()==0
   assert p.get_by_role('switch',name='Microsoft Xbox 固件屏蔽').is_disabled()
   assert p.get_by_role('switch',name='Valve Steam 固件屏蔽').is_disabled()
   a1=p.get_by_role('switch',name=ps+' 固件屏蔽')
   a1.click();p.locator('.modal').wait_for()
   assert '新增拦截域名' in p.locator('.modal').inner_text()
   assert not any(c[:2]==('ponwrt.gameblock','matrix_apply') for c in calls)
   p.locator('.modal').get_by_role('button',name='取消',exact=True).click()
   assert a1.get_attribute('aria-checked')=='false'
   a1.click();p.locator('.modal').get_by_role('button',name='确认并应用').click()
   p.wait_for_function("document.querySelector('[role=switch][aria-label=\"Sony PlayStation 固件屏蔽\"]')?.getAttribute('aria-checked')==='true'")
   p.get_by_role('switch',name=sw+' 固件屏蔽').click();p.locator('.modal').get_by_role('button',name='确认并应用').click()
   p.wait_for_function("document.querySelector('[role=switch][aria-label=\"Nintendo Switch 固件屏蔽\"]')?.getAttribute('aria-checked')==='true'")
   assert a1.get_attribute('aria-checked')=='true'
   # Bind actual device then switch scope; no silent global fallback.
   p.get_by_label('可见设备',exact=True).select_option('02:00:00:00:00:11')
   p.get_by_role('button',name='添加设备').click();p.locator('.modal').get_by_role('button',name='确认并应用').click()
   p.get_by_text('02:00:00:00:00:11',exact=True).wait_for()
   p.get_by_label('屏蔽范围',exact=True).select_option('devices');p.locator('.modal').wait_for()
   assert '绑定设备' in p.locator('.modal').inner_text() and '02:00:00:00:00:11' in p.locator('.modal').inner_text()
   p.locator('.modal').get_by_role('button',name='确认并应用').click()
   p.wait_for_function("document.querySelector('#view select[aria-label=\"屏蔽范围\"]')?.value==='devices'||[...document.querySelectorAll('#view select')].some(n=>n.value==='devices')")
   assert fixture['game_matrix']['scope']=='devices'
   p.get_by_label('自定义允许域名',exact=True).fill('connect.example.com')
   p.get_by_role('button',name='添加允许域名').click();p.locator('.modal').get_by_role('button',name='确认并应用').click()
   p.get_by_text('connect.example.com',exact=True).wait_for()
   assert p.locator('.pg-fwupdate-builtins .pg-basic-pill').count()==13 and fixture['game_matrix']['allow']==['connect.example.com']
   assert p.locator('.pg-fwupdate-builtins').get_by_role('button').count()==0
   p.get_by_role('button',name='验证 '+ps).click();p.get_by_text('本机解析拦截 3/3（A / AAAA）；连通测试 1/1；请在绑定设备验证',exact=True).wait_for()
   p.get_by_label(ps+' 屏蔽强度').select_option('expanded')
   p.locator('.modal textarea').wait_for();p.wait_for_function("document.querySelector('.modal textarea')?.value.includes('pc.ps5.update.playstation.net')")
   p.locator('.modal').get_by_role('button',name='预览更改').click();p.locator('.modal').get_by_role('button',name='确认并应用').click()
   p.wait_for_function("document.querySelector('[aria-label=\"Sony PlayStation 屏蔽强度\"]')?.value==='expanded'")
   p.screenshot(path=a.screens/'gameblock-matrix-desktop.png',full_page=True)
   p.set_viewport_size({'width':390,'height':900});p.wait_for_timeout(180)
   assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+2');p.screenshot(path=a.screens/'gameblock-matrix-mobile.png',full_page=True)
   p.get_by_role('switch',name=ps+' 固件屏蔽').click()
   p.wait_for_function("document.querySelector('[role=switch][aria-label=\"Sony PlayStation 固件屏蔽\"]')?.getAttribute('aria-checked')==='false'")
   assert p.get_by_role('switch',name=sw+' 固件屏蔽').get_attribute('aria-checked')=='true'
   # Approved unchanged scope and rules: true single-click re-enable.
   p.get_by_role('switch',name=ps+' 固件屏蔽').click()
   p.wait_for_function("document.querySelector('[role=switch][aria-label=\"Sony PlayStation 固件屏蔽\"]')?.getAttribute('aria-checked')==='true'")
   assert not p.locator('.modal:visible').count()
   p.close()
   p=open_game(True);assert p.get_by_role('switch',name=ps+' 固件屏蔽').is_disabled();assert p.get_by_role('button',name='添加设备').is_disabled()
   assert not any(c[:2]==('ponwrt.gameblock','matrix_apply') for c in calls);p.close()
   ROUTES['gameblock-pro']=('admin/network/gameblock','network/gameblock')
   fixture.update(kind='gameblock-pro',readonly=False,pro=True,game_matrix=default_game_matrix())
   p=ctx.new_page();p.goto('http://ponwrt.test/cgi-bin/luci/admin/network/gameblock');p.locator('#view .pg-fwupdate').wait_for()
   assert p.get_by_text('高级手动规则（预览 / DAE 导出）',exact=True).is_visible()
   assert p.locator('.pg-fwupdate-row').count()==6;p.close();browser.close()
   print('PASS real Graphite console matrix, two independent sliders, verified scope+binding, connectivity allowlist, intensity and guarded preview, one-click approved toggles, always-present 13 read-only built-ins and independent optional extras, readonly/mobile/pro',flush=True)
   return
  if a.config_errors_only:
   for kind,conf,empty in [('ddns','ddns','尚未添加域名。'),('natmap','natmap','暂无映射规则。'),('xfrpc','xfrpc','暂无转发规则。'),('printer','p910nd','暂无共享配置。')]:
    for error in (True,False):
     fixture.update(kind=kind,config_error=conf if error else None,config_empty=conf if not error else None)
     calls.clear();page=ctx.new_page();page.goto('http://ponwrt.test/cgi-bin/luci/'+ROUTES[kind][0]);view=page.locator('#view');view.locator('.pg-page-header').wait_for()
     body=view.inner_text()
     if error:
      assert '配置不可用' in body and empty not in body,(kind,body)
      assert view.get_by_role('button',name='重新读取').is_enabled()
      assert view.locator('input:enabled,select:enabled,textarea:enabled,[role=switch]:enabled').count()==0
      assert view.locator('.pg-basic-card button:enabled').count()==0
      assert not any(re.search('添加|保存|启动|停用|启用|删除|更新|确认',x) for x in view.locator('button:enabled').all_text_contents()),view.locator('button:enabled').all_text_contents()
     else:
      assert '配置不可用' not in body and empty in body,(kind,body)
     assert not any(c[0]=='uci' and c[1] in ('set','add','delete','apply','commit') or c[0]=='rc' and c[1]=='init' for c in calls)
     if error:
      page.set_viewport_size({'width':390,'height':900});page.wait_for_timeout(200);assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
     print('PASS config read error vs empty',kind,error,flush=True);page.close()
   browser.close();return
  for kind in ([] if a.actions_only or a.readonly_only or a.wol_only or a.playlist_only or a.zt_actions_only or a.zt_native_only or a.iptv_actions_only else (a.only or [k for k in ROUTES if k!='channels'])):
   fixture.update(kind=kind,pro=False);calls.clear();visctx=browser.new_context(viewport={'width':1440,'height':1000});visctx.route('**/*',handler);page=visctx.new_page();errs=[];page.set_default_timeout(30000);page.on('pageerror',lambda e:errs.append(str(e)));page.goto('http://ponwrt.test/cgi-bin/luci/'+ROUTES[fixture['kind']][0],wait_until='domcontentloaded',timeout=60000)
   try:
    page.wait_for_selector('#view .pg-page-header h2');page.wait_for_selector('#pg-navigation .pg-nav-link.active',timeout=30000);page.wait_for_timeout(350)
    assert page.locator('#view .pg-page-header').count()==1
    assert not errs,errs
    page.wait_for_function("document.querySelector('#view .pg-basic-service link')?.sheet != null")
    assert page.locator('#view .cbi-map, #view .cbi-section').count()==0
    assert page.locator('#view .pg-basic-service').count()==1
    assert page.locator('#view .pg-basic-card-title .pg-icon').count()==page.locator('#view .pg-basic-card').count()
    assert page.locator('#view .pg-basic-service-grid').count()==1
    if kind in ('ddns','zerotier'):assert page.evaluate("(()=>{const g=document.querySelector('.pg-basic-service-grid');return [...g.children].every(n=>n.getBoundingClientRect().width>=g.getBoundingClientRect().width*.99)})()"),'DDNS rule list should remain full-width'
    else:assert page.evaluate("(()=>{const g=document.querySelector('.pg-basic-service-grid');return [...g.children].some(n=>n.getBoundingClientRect().width<g.getBoundingClientRect().width*.93)})()"),'ordinary desktop should have proportional cards, not a full-width stock wall'
    assert not [c for c in calls if c[0] in ('uci','rc','ponwrt.iptv','ponwrt.iptv-playlist','ponwrt.gameblock','ponwrt.local','file') and c[1] in ('set','add','delete','commit','apply','confirm','write','rollback','resume','draft','wol','save','clear','init')],calls
    assert 'Error: ' not in page.locator('#view').inner_text(),page.locator('#view').inner_text()
    if kind in ('dae','ddns','natmap','xfrpc','zerotier','ztinfo','usb','printer','iptv','channels','gameblock','wol','upnp','udpxy'):
     page.screenshot(path=a.screens/(kind+'-1440.png'),full_page=False,timeout=60000)
    if kind=='iptv':
     for mode,field in [('bridge','业务 VLAN'),('direct','运营商源网络（每行一个 IPv4 CIDR）'),('http','HTTP 端口')]:
      page.locator('.pg-basic-mode[data-mode="'+mode+'"]').click()
      assert page.get_by_label(field,exact=True).is_visible(),mode
      assert page.locator('.pg-basic-mode[data-mode="'+mode+'"]').get_attribute('aria-pressed')=='true'
     page.screenshot(path=a.screens/'iptv-http-1440.png',full_page=False,timeout=60000)
     # Keep HTTP selected to verify its full form on the mobile screenshot.
    if kind=='gameblock':
     assert page.get_by_role('switch',name='Sony PlayStation 固件屏蔽').is_visible()
    if kind in ('iptv','channels'):
     assert page.locator('video,[src*=mpegts],a[href*=stream]').count()==0
    assert 'fixture-not-secret' not in page.locator('#view').inner_text()
    if kind=='dae':
     assert page.get_by_text('2.1.3-r1',exact=True).count()==1 and page.get_by_role('button',name='启动 DAE',exact=True).is_enabled()
     cards=page.locator('.pg-dae-page .pg-basic-card');assert cards.count()==3
     boxes=[cards.nth(i).bounding_box() for i in range(3)];assert abs(boxes[0]['y']-boxes[1]['y'])<2 and abs(boxes[1]['x']-boxes[2]['x'])<2 and boxes[2]['y']>boxes[1]['y'],boxes
     assert [cards.nth(i).locator('.pg-basic-card-title').inner_text() for i in range(3)]==['服务状态','常用设置','配置说明']
     assert cards.nth(0).get_by_text('Doona 管理面板',exact=True).count()==1
     switches=cards.nth(1).get_by_role('switch');assert switches.count()==2
     swboxes=[switches.nth(i).bounding_box() for i in range(2)];assert abs(swboxes[0]['x']-swboxes[1]['x'])<2,swboxes
     assert cards.nth(0).get_by_role('switch').count()==0
     assert cards.nth(1).get_by_text('自启仅控制下次开机。',exact=True).count()==0
     assert cards.nth(0).get_by_text('GeoIP 更新日期',exact=True).count()==1 and cards.nth(0).get_by_text('GeoSite 更新日期',exact=True).count()==1
     assert float(cards.nth(0).locator('.pg-basic-facts strong').first.evaluate('e=>parseFloat(getComputedStyle(e).fontSize)'))<=15
     assert page.get_by_role('button',name='启动 Doona',exact=True).is_disabled()
     page.get_by_role('button',name='启动 DAE',exact=True).click();assert not [c for c in calls if c[:2]==('ponwrt.doona','service_start')]
     page.locator('.modal').get_by_role('button',name='启动 DAE',exact=True).click();page.get_by_role('button',name='停止 DAE',exact=True).wait_for()
     assert page.get_by_role('switch',name='自动启动 Doona 管理面板').is_enabled()
     assert page.get_by_role('button',name='更新 GeoIP / GeoSite',exact=True).is_enabled()
     page.get_by_role('button',name='更新 GeoIP / GeoSite',exact=True).click();assert page.get_by_text('代理可能短暂中断',exact=False).is_visible()
     assert not [c for c in calls if c[:2]==('ponwrt.geodata','update')]
     page.locator('.modal').get_by_role('button',name='更新数据库',exact=True).click();page.get_by_text('2026-12-29',exact=True).first.wait_for()
     assert cards.nth(0).get_by_text('GeoIP / GeoSite 更新日期',exact=True).count()==1
     assert [c for c in calls if c[:2]==('ponwrt.geodata','update')]==[('ponwrt.geodata','update',{'accept':True})]
     fixture['geo_custom']=True;page.reload();page.get_by_role('button',name='更新 GeoIP / GeoSite',exact=True).wait_for();assert page.get_by_role('button',name='更新 GeoIP / GeoSite',exact=True).is_disabled()
     fixture.update(geo_custom=False,doona_https=False);page.reload();page.get_by_role('button',name='启动 Doona',exact=True).wait_for();assert page.get_by_role('button',name='启动 Doona',exact=True).is_disabled() and page.get_by_role('switch',name='自动启动 Doona 管理面板').is_disabled()
     fixture['doona_https']=True;page.reload();page.get_by_role('button',name='启动 Doona',exact=True).wait_for();assert page.get_by_role('button',name='启动 Doona',exact=True).is_enabled()
     page.get_by_role('switch',name='自动启动 Doona 管理面板').click();assert not [c for c in calls if c[:2]==('ponwrt.doona','auto_enable')]
     page.locator('.modal').get_by_role('button',name='取消',exact=True).click()
     page.get_by_role('button',name='启动 Doona',exact=True).click();page.locator('.modal').get_by_role('button',name='启动 Doona',exact=True).click();page.get_by_role('button',name='停止 Doona',exact=True).wait_for()
     assert not fixture.get('doona_auto',False) and fixture['dae_running']
     page.get_by_role('switch',name='自动启动 Doona 管理面板').click();page.locator('.modal').get_by_role('button',name='启用',exact=True).click()
     page.wait_for_function("document.querySelector('[role=switch][aria-label=\"自动启动 Doona 管理面板\"]')?.getAttribute('aria-checked')==='true'")
     assert fixture['doona_running'] and fixture['dae_running']
     fixture['doona_ready']=True;page.reload();page.get_by_role('button',name='打开 Doona').wait_for()
     page.evaluate("window.open=(...args)=>{window.openedDoona=args}");page.get_by_role('button',name='打开 Doona').click();assert page.evaluate('window.openedDoona')==['https://router.lan:9528/ui/','_blank','noopener,noreferrer']
     page.get_by_role('button',name='停止 Doona',exact=True).click();page.locator('.modal').get_by_role('button',name='停止 Doona',exact=True).click();page.get_by_role('button',name='启动 Doona',exact=True).wait_for();assert fixture['doona_auto'] and fixture['dae_running']
     page.get_by_role('switch',name='自动启动 Doona 管理面板').click();page.locator('.modal').get_by_role('button',name='停用',exact=True).click();page.wait_for_function("document.querySelector('[role=switch][aria-label=\"自动启动 Doona 管理面板\"]')?.getAttribute('aria-checked')==='false'")
     page.get_by_role('button',name='停止 DAE',exact=True).click();page.locator('.modal').get_by_role('button',name='停止 DAE',exact=True).click();page.get_by_role('button',name='启动 DAE',exact=True).wait_for()
     assert page.get_by_role('switch',name='开机时自动启动').get_attribute('aria-checked')=='false'
     fixture['dae_old']=True;page.reload();page.get_by_role('button',name='更新旧版示例').wait_for();assert page.get_by_role('button',name='启动 DAE',exact=True).is_disabled()
     page.get_by_role('button',name='更新旧版示例').click();page.get_by_role('button',name='确认',exact=True).click();page.get_by_role('button',name='启动 DAE',exact=True).wait_for()
     print('PASS combined DAE/Doona left card, aligned switches, active GeoData confirmation and custom guard, independent runtime/autostart, HTTPS gating',flush=True)
    if kind=='ddns':
     assert page.get_by_role('button',name='添加域名',exact=True).is_enabled() and page.get_by_text('router.example.net',exact=True).count()==1
     assert page.get_by_text('yourhost.example.com',exact=True).count()==2
     assert page.locator('.pg-basic-row-advice').count()>=3 and page.locator('.pg-basic-actions .pg-basic-row-advice').count()==0
     assert page.evaluate("[...document.querySelectorAll('.pg-basic-row-text')].every(n=>n.getBoundingClientRect().width>350)")
    if kind=='zerotier':assert page.get_by_text('控制端尚未授权',exact=True).is_visible() and page.get_by_text('1234567890abcdef',exact=True).is_visible()
    if kind in ('usb','printer'):
     assert 3<=page.locator('#tabmenu .pg-route-tabs a').count()<=4
     assert all(page.locator('#tabmenu').get_by_text(t,exact=True).is_visible() for t in ('移动网络','存储与挂载','打印机'))
    if kind=='natmap':assert page.get_by_text('未运行',exact=True).count()==1
    if kind=='usb':assert page.get_by_role('button',name='创建备用连接').is_enabled()
    if kind=='gameblock':assert page.get_by_role('switch',name='Sony PlayStation 固件屏蔽').is_enabled()
    page.set_viewport_size({'width':390,'height':900});page.wait_for_timeout(180)
    page.screenshot(path=a.screens/(kind+'-390.png'),full_page=True,timeout=60000)
    overflow=page.evaluate('document.documentElement.scrollWidth-innerWidth')
    if kind=='ddns':
     assert page.evaluate("[...document.querySelectorAll('.pg-basic-row-text')].every(n=>n.getBoundingClientRect().width>210)"),'domain text must have real mobile width'
     assert page.evaluate("[...document.querySelectorAll('.pg-basic-row-text strong')].every(n=>{let r=document.createRange();r.selectNodeContents(n);return r.getClientRects().length<8})"),'long hostname must not wrap one character per line'
    assert overflow<=2,(kind,overflow)
    print('PASS',kind,'actual class loader,',overflow,'px mobile horizontal overflow',flush=True)
   except Exception as ex:
    print('FAIL',kind,page.url,errs,repr(ex),flush=True)
    try:print(' BODY',page.locator('body').inner_text(timeout=1000)[:1800],flush=True)
    except Exception:pass
    try:page.screenshot(path=a.screens/(kind+'-failure.png'),full_page=True,timeout=60000)
    except Exception:pass
    raise
   finally:visctx.close()

  if not a.only:
   for kind in ([] if a.actions_only or a.wol_only or a.playlist_only or a.zt_actions_only or a.zt_native_only or a.iptv_actions_only else [k for k in ROUTES if k!='channels']):
    fixture.update(kind=kind,readonly=True,pro=False);calls.clear();p=ctx.new_page();p.set_default_timeout(10000);p.goto('http://ponwrt.test/cgi-bin/luci/'+ROUTES[fixture['kind']][0]);p.wait_for_selector('#view .pg-page-header')
    assert p.get_by_text('当前会话仅有读取权限。').count()==1
    for el in p.locator('#view input:not([readonly]),#view select,#view textarea').all() if kind!='channels' else p.locator('#view input[type=file],#view textarea').all():
     assert el.is_disabled(),(kind,el.get_attribute('id'))
    for sw in p.locator('#view [role=switch]').all():assert sw.is_disabled(),(kind,sw.get_attribute('aria-label'))
    if kind=='iptv':assert all(x.is_disabled() for x in p.locator('.pg-basic-mode').all())
    p.close()
    if kind=='iptv':
     for mode in ('bridge','direct','http'):
      fixture['iptv_readonly_mode']=mode;calls.clear()
      p=ctx.new_page();p.goto('http://ponwrt.test/cgi-bin/luci/'+ROUTES[kind][0]);p.wait_for_selector('#view .pg-page-header')
      assert p.locator('.pg-basic-mode[data-mode="'+mode+'"]').get_attribute('aria-pressed')=='true'
      # The redundant operator authorization checkbox was removed in 0.9.4.
      # Both original and copy-audited forms contain these 16 inputs.
      assert p.locator('#view input,#view select,#view textarea').count()>=16
      assert all(e.is_disabled() for e in p.locator('#view input,#view select,#view textarea,.pg-basic-mode').all()),mode
      assert not any(x[0]=='ponwrt.iptv' and x[1]!='status' for x in calls),mode
      p.close()
     fixture.pop('iptv_readonly_mode',None)
     fixture.update(kind='iptv',readonly=False,pro=False);calls.clear()
     p=ctx.new_page();p.goto('http://ponwrt.test/cgi-bin/luci/'+ROUTES[kind][0]);p.wait_for_selector('#view .pg-page-header')
     for mode in ('bridge','direct','http','off'):
      x=p.locator('.pg-basic-mode[data-mode="'+mode+'"]');assert x.is_enabled();x.click()
      assert x.get_attribute('aria-pressed')=='true'
      assert all(e.is_enabled() for e in p.locator('#view input,#view select,#view textarea').all()),mode
     assert not any(x[0]=='ponwrt.iptv' and x[1]!='status' for x in calls)
     p.close()
     print('PASS actual IPTV readonly four modes/all hidden fields, writable mode switches, no mutation',flush=True)
   if not a.actions_only and not a.wol_only and not a.playlist_only and not a.zt_actions_only:print('PASS read-only task controls all 12 pages',flush=True)
   if a.readonly_only:browser.close();return
   def waitcall(p,pred,timeout=15):
    end=time.monotonic()+timeout
    while not pred() and time.monotonic()<end:p.wait_for_timeout(250)
    assert pred(),(calls,p.locator('body').inner_text()[-1500:])
   def openpage(kind):
    fixture.update(kind=kind,readonly=False,pro=False);calls.clear();p=ctx.new_page();p.set_default_timeout(30000);p.goto('http://'+('10.0.0.1' if a.playlist_only else 'ponwrt.test')+'/cgi-bin/luci/'+ROUTES[fixture['kind']][0],wait_until='domcontentloaded',timeout=60000);p.wait_for_selector('#view .pg-page-header',timeout=30000);return p
   if a.iptv_actions_only:
    p=openpage('iptv');off=p.locator('.pg-basic-mode[data-mode="off"]');assert off.is_visible() and off.get_attribute('aria-pressed')=='true'
    assert off.locator('strong').inner_text()=='普通网络直播 / 停用专用 IPTV'
    status=p.locator('#view .pg-basic-fact .pg-basic-pill > span').filter(has_text=re.compile(r'^普通网络直播 / 停用专用 IPTV$'));assert status.count()==1 and status.is_visible()
    assert not p.get_by_role('button',name='预览变更').is_visible();assert not any(c[0]=='ponwrt.iptv' and c[1]!='status' for c in calls)
    guides=p.locator('.pg-iptv-client-guide');assert guides.count()==2
    for guide in guides.all():
     assert guide.is_visible()
     assert guide.get_by_text('OTT 单播：通过当前宽带直接播放 HTTP/HTTPS 频道。',exact=True).is_visible()
     for child,label in [('channels','频道'),('client','客户端')]:
      n=menu
      for part in ('admin/ponwrt/basic/services/iptv/'+child).split('/'):n=(n or {}).get('children',{}).get(part)
      if n and n.get('satisfied') and n.get('action'):
       link=guide.get_by_role('link',name=label,exact=True);link.wait_for();assert link.get_attribute('href').endswith('/admin/ponwrt/basic/services/iptv/'+child)
      else:
       assert guide.get_by_text(label,exact=True).is_visible() and guide.get_by_role('link',name=label,exact=True).count()==0

    p.locator('.pg-basic-mode[data-mode=bridge]').click();ports=p.get_by_label('机顶盒 LAN 口').locator('option').all_text_contents();assert ports==['请选择','lan1','lan2'],ports
    def finish_iptv_preview(reqmode):
     p.get_by_role('button',name='预览变更',exact=True).click();p.wait_for_selector('.modal')
     req=json.loads([c[2]['request'] for c in calls if c[:2]==('ponwrt.iptv','preview')][-1]);assert req['mode']==reqmode and 'operator_confirm' not in req
     p.get_by_role('button',name='应用并等待确认').click();p.get_by_role('button',name='保留配置',exact=True).wait_for(timeout=14000)
     p.get_by_role('button',name='立即回滚',exact=True).click();p.get_by_role('button',name='确认',exact=True).click();p.wait_for_timeout(800);assert not fixture['pending']
    # Bridge requires separate management acknowledgement, never the removed statement.
    p.get_by_label('机顶盒 LAN 口').select_option('lan2');p.get_by_label('业务 VLAN',exact=True).fill('95')
    p.get_by_role('button',name='预览变更',exact=True).click();p.wait_for_timeout(350);assert not any(c[:2]==('ponwrt.iptv','preview') for c in calls)
    p.get_by_text('我已通过另一个有线 LAN 口管理光猫，且机顶盒专口不再用于管理',exact=True).click()
    p.get_by_label('业务 VLAN',exact=True).fill('4095');p.get_by_role('button',name='预览变更',exact=True).click();p.wait_for_timeout(350);assert not any(c[:2]==('ponwrt.iptv','preview') for c in calls)
    p.get_by_label('业务 VLAN',exact=True).fill('95');finish_iptv_preview('bridge');calls.clear()
    # Direct multicast retains upstream and CIDR checks.
    p.locator('.pg-basic-mode[data-mode=direct]').click();p.get_by_label('IPTV 上游配置').select_option('existing');p.get_by_label('已建立的 IPTV 上游接口').select_option('iptvwan')
    p.get_by_label('运营商源网络（每行一个 IPv4 CIDR）').fill('0.0.0.0/0');p.get_by_role('button',name='预览变更',exact=True).click();p.wait_for_timeout(350);assert not any(c[:2]==('ponwrt.iptv','preview') for c in calls)
    p.get_by_label('运营商源网络（每行一个 IPv4 CIDR）').fill('10.20.0.0/16');finish_iptv_preview('direct');calls.clear()
    p.locator('.pg-basic-mode[data-mode=http]').click();assert p.get_by_label('观看设备的 LAN 接口').count()==0
    assert p.get_by_text('LAN · br-lan · 10.0.0.1',exact=True).is_visible()
    assert p.get_by_label('已建立的 IPTV 上游接口').locator('option').all_text_contents()==['请选择','iptvwan（pon0.85）']
    p.get_by_label('IPTV 上游配置').select_option('create');p.get_by_label('IPTV 业务 VLAN').fill('95');p.get_by_label('IPv4 获取方式').select_option('static');p.get_by_label('静态 IPv4 地址').fill('10.99.0.2');p.get_by_label('IPv4 前缀长度').fill('24')
    assert p.get_by_text('这些 VLAN 和接入参数由运营商提供，我有权使用此 IPTV 业务',exact=True).count()==0;p.get_by_role('button',name='预览变更').click();p.wait_for_selector('.modal')
    req=json.loads([c[2]['request'] for c in calls if c[:2]==('ponwrt.iptv','preview')][-1]);assert req['create']=={'pon':'pon0','vid':'95','proto':'static','ipaddr':'10.99.0.2','prefix':'24'} and req['downstream']=='lan' and req['guided'] and 'operator_confirm' not in req
    assert not any(c[:2]==('ponwrt.iptv','apply') for c in calls)
    p.get_by_role('button',name='应用并等待确认').click();p.get_by_role('button',name='保留配置',exact=True).wait_for(timeout=14000);p.get_by_role('button',name='立即回滚',exact=True).click();p.get_by_role('button',name='确认',exact=True).click();p.wait_for_timeout(800);assert not fixture['pending']
    p.close();browser.close();print('PASS guided OTT no write, bridge management/VLAN validation, direct CIDR validation, all three managed preview/apply/rollback without redundant operator confirmation (actual LuCI class loader with synthetic RPC)',flush=True);return
   if a.zt_native_only:
    for width in (1440,390):
     for dark in ('true','false'):
      fixture.update(kind='zerotier',readonly=False,ztnative=True,ztmultiple=True,ztauth=True,ztbound=True,ztready=False,ztpending=False,theme=dark)
      calls.clear();ctx2=browser.new_context(viewport={'width':width,'height':900});ctx2.route('**/*',handler);p=ctx2.new_page();p.set_default_timeout(15000);errs=[];p.on('pageerror',lambda e:errs.append(str(e)))
      p.goto('http://ponwrt.test/cgi-bin/luci/'+ROUTES['zerotier'][0],wait_until='domcontentloaded',timeout=60000)
      p.get_by_role('button',name='配置接口',exact=True).wait_for()
      assert not p.get_by_role('button',name='配置接口',exact=True).is_disabled()
      assert p.get_by_role('switch',name='ZeroTier 服务').get_attribute('aria-checked')=='true'
      assert p.locator('#view input[type=checkbox]').count()==0
      assert '存在多个关联接口，请选择' in p.locator('#view').inner_text()
      before=p.evaluate("document.documentElement.scrollWidth-innerWidth");assert before<=2,before
      p.get_by_role('button',name='配置接口',exact=True).click();p.get_by_role('button',name='existingzt',exact=True).click()
      assert p.locator('.modal input').input_value()=='existingzt'
      assert p.locator('.modal input[type=checkbox]').count()==0
      p.get_by_role('button',name='预览配置',exact=True).click();p.get_by_role('button',name='确认并应用',exact=True).wait_for()
      assert fixture['ztrequest']=={'action':'configure','id':'1234567890abcdef','interface':'existingzt'}
      assert not [c for c in calls if c[:2]==('ponwrt.zerotier','apply')]
      p.screenshot(path=a.screens/f'zt-native-{width}-{dark}-preview.png',full_page=True,timeout=60000)
      p.get_by_role('button',name='确认并应用',exact=True).click();p.get_by_role('button',name='立即回滚',exact=True).wait_for()
      assert p.get_by_role('button',name='保留配置',exact=True).is_disabled()
      p.get_by_role('button',name='立即回滚',exact=True).click();p.get_by_role('button',name='配置接口',exact=True).wait_for()
      assert not errs,errs
      fixture['ztmultiple']=False;p.get_by_role('button',name='重新检测',exact=True).first.click();p.get_by_text('已授权 · 已绑定',exact=True).wait_for()
      p.wait_for_function("document.querySelector('#view').innerText.includes('existingzt')")
      p.screenshot(path=a.screens/f'zt-native-{width}-{dark}.png',full_page=True,timeout=60000);ctx2.close()
      print('PASS native reuse explicit preview/rollback',width,dark,flush=True)
    browser.close();return
   if a.zt_actions_only:
    p=openpage('zerotier');assert p.get_by_text('控制端尚未授权',exact=True).is_visible();p.wait_for_timeout(600)
    assert not any(x[0]=='ponwrt.zerotier' and x[1]!='status' for x in calls)
    # Saved user-confirmed intent: authorization now arrives; detection creates
    # exactly the bound-interface request and displays rollback-protected pending.
    fixture['ztauth']=True;p.get_by_role('button',name='重新检测',exact=True).first.click()
    try:p.get_by_role('button',name='保留配置',exact=True).wait_for(timeout=30000)
    except Exception:
     print('ZT auto diagnostic',p.evaluate("({poll:L.Poll.active(),hidden:document.hidden,modal:document.querySelector('.modal')?.getClientRects().length})"),[c for c in calls if c[0] in ('ponwrt.zerotier','uci')],p.locator('#view').inner_text(),flush=True)
     p.screenshot(path=a.screens/'zerotier-auto-failed.png',full_page=False,timeout=60000);raise
    assert p.get_by_role('button',name='保留配置',exact=True).is_disabled()
    assert fixture['ztrequest']=={'action':'bind','id':'1234567890abcdef'} and fixture['ztpending']
    fixture['ztready']=True;p.locator('.pg-zt-results').get_by_role('button',name='重新检测',exact=True).click();p.wait_for_function("[...document.querySelectorAll('.pg-zt-results button')].some(b=>b.textContent==='保留配置'&&!b.disabled)")
    p.get_by_role('button',name='保留配置',exact=True).click();p.get_by_text('已授权 · 已绑定',exact=True).wait_for(timeout=30000)
    assert '192.0.2.34/24' in p.locator('#view').inner_text() and '2001:db8::34/64' in p.locator('#view').inner_text() and '生成配置含实际设备' in p.locator('#view').inner_text()
    p.screenshot(path=a.screens/'zerotier-bound-1440.png',full_page=False,timeout=60000)
    p.get_by_role('button',name='退出网络',exact=True).click();p.get_by_role('button',name='确认并应用',exact=True).click();p.get_by_role('button',name='立即回滚',exact=True).wait_for(timeout=30000);assert fixture['ztrequest']=={'action':'leave','id':'1234567890abcdef'}
    p.get_by_role('button',name='立即回滚',exact=True).click();p.get_by_text('已授权 · 已绑定',exact=True).wait_for(timeout=30000);assert fixture['ztbound']
    p.get_by_role('button',name='添加网络',exact=True).click();p.get_by_label('网络 ID',exact=True).fill('abcdef0123456789');p.get_by_label('自定义接口名',exact=True).fill('wan');before=len([c for c in calls if c[:2]==('ponwrt.zerotier','preview')]);p.get_by_role('button',name='预览配置',exact=True).click();p.wait_for_timeout(400);assert len([c for c in calls if c[:2]==('ponwrt.zerotier','preview')])==before
    p.close(); fixture.update(ztbound=False,ztauth=True,readonly=True,ztpending=False);calls.clear();p=ctx.new_page();p.goto('http://ponwrt.test/cgi-bin/luci/'+ROUTES['zerotier'][0],wait_until='domcontentloaded',timeout=60000);p.wait_for_selector('#view .pg-basic-card');p.wait_for_timeout(1200)
    assert not any(x[0]=='ponwrt.zerotier' and x[1]!='status' for x in calls);assert p.get_by_role('button',name='添加网络').is_disabled();p.close();browser.close();print('PASS actual LuCI ZT deferred/automatic bind, readiness/keep, real-address display, explicit leave rollback, invalid WAN alias and read-only no-write (synthetic RPC)',flush=True);return
   if a.wol_only:
    p=openpage('wol');p.get_by_role('button',name='唤醒',exact=True).first.click();waitcall(p,lambda:any(x[:2]==('ponwrt.local','wol') and x[2]['zone']=='lan' for x in calls));p.close();print('PASS LAN-only WoL isolated native action fixture',flush=True);browser.close();return
   if a.playlist_only:
    p=openpage('channels');assert p.get_by_label('订阅地址').input_value()=='';assert not any(x[:2]==('ponwrt.iptv-playlist','subscription') for x in calls)
    p.get_by_role('button',name='显示私网订阅').click();p.wait_for_function("document.querySelector('input[placeholder=\"尚未显示私网订阅地址\"]')?.value?.includes('token=')");assert p.get_by_label('订阅地址').input_value()=='http://10.0.0.1/cgi-bin/ponwrt-iptv-list?token='+'b'*64
    with p.expect_download() as info:p.get_by_role('button',name='下载原始组播 M3U').click()
    data=Path(info.value.path()).read_text();assert '#EXTM3U' in data and 'udp://@239.1.2.3:1234' in data and 'rtp://@239.1.2.4:1234' in data and 'b'*64 not in data
    assert p.locator('video,[src*=mpegts],a[href*=stream]').count()==0;assert p.get_by_text('演示频道 1',exact=True).count()==1;p.get_by_label('搜索',exact=True).fill('演示频道 2');assert p.get_by_text('演示频道 1',exact=True).count()==0
    p.close();print('PASS explicit private-LAN subscription reveal, real local multicast M3U download, filtering and no web player (fixture)',flush=True);browser.close();return
   # Native checked apply on a single whitelist file, with exact stage delta.
   p=openpage('natmap');p.get_by_role('switch',name='映射',exact=True).click();p.get_by_role('button',name='保存并应用',exact=True).click();waitcall(p,lambda:any(x[:2]==('native-ui','apply_rollback') for x in calls))
   assert any(x[0]=='uci' and x[1]=='set' and x[2]['config']=='natmap' and x[2]['values']=={'enable':'1'} for x in calls),calls
   assert any(x[0]=='native-ui' and x[1]=='apply_rollback' for x in calls),calls
   assert not any(x[:2]==('native-ui','apply_unchecked') for x in calls)
   p.close();fixture['delta']={};CONFIG.clear();CONFIG.update(copy.deepcopy(original))
   # Pending unrelated configuration must block basic writes; mixed stage delta must not auto-apply.
   fixture['delta']={'network':[['set','lan','ipaddr','10.0.0.2']]};p=openpage('natmap');p.get_by_role('switch',name='映射',exact=True).click();p.get_by_role('button',name='保存并应用',exact=True).click();p.wait_for_timeout(500)
   assert not any(x[0]=='uci' and x[1] in ('set','add') or x[0]=='native-ui' for x in calls);p.close();fixture['delta']={}
   fixture['inject-extra']=True;p=openpage('natmap');p.get_by_role('switch',name='映射',exact=True).click();p.get_by_role('button',name='保存并应用',exact=True).click();p.wait_for_timeout(700)
   assert any(x[0]=='uci' and x[1]=='set' for x in calls) and not any(x[0]=='native-ui' for x in calls),calls
   p.close();fixture['inject-extra']=False;fixture['delta']={};CONFIG.clear();CONFIG.update(copy.deepcopy(original))
   # Create a genuinely named disabled NATMap rule using native uci.add.
   p=openpage('natmap');p.get_by_label('绑定端口',exact=True).fill('5300');p.get_by_label('STUN 服务器',exact=True).fill('stun.example.net:3478');p.get_by_role('button',name='添加映射').click();p.get_by_role('button',name='保存并应用',exact=True).click();waitcall(p,lambda:any(x[:2]==('native-ui','apply_rollback') for x in calls))
   assert any(x[0]=='uci' and x[1]=='add' and x[2]['values'].get('enable')=='0' and x[2]['name']=='ponwrt_nat_1' for x in calls),calls
   assert any(x[0]=='native-ui' and x[1]=='apply_rollback' for x in calls),calls
   p.close();fixture['delta']={};CONFIG.clear();CONFIG.update(copy.deepcopy(original))
   # All four choices are UI-only until preview, and backend token gates apply.
   p=openpage('iptv');p.locator('.pg-basic-mode[data-mode=http]').click();p.get_by_label('已建立的 IPTV 上游接口').select_option('iptvwan');assert p.get_by_text('这些 VLAN 和接入参数由运营商提供，我有权使用此 IPTV 业务',exact=True).count()==0;p.get_by_label('LAN 监听地址').select_option('10.0.0.1');p.get_by_role('button',name='预览变更').click();p.wait_for_selector('.modal');assert not any(x[:2]==('ponwrt.iptv','apply') for x in calls)
   p.get_by_role('button',name='应用并等待确认').click();p.get_by_role('button',name='保留配置',exact=True).wait_for(timeout=14000);assert fixture['pending']
   assert any(x[:2]==('ponwrt.iptv','apply') and x[2]['token']=='a'*32 for x in calls),calls
   p.get_by_role('button',name='立即回滚',exact=True).click();p.get_by_role('button',name='确认',exact=True).click();p.wait_for_timeout(800);assert not fixture['pending'];p.close()
   p=openpage('gameblock');p.get_by_role('switch',name='Sony PlayStation 固件屏蔽').click();p.locator('.modal').get_by_role('button',name='确认并应用').click();p.wait_for_function("document.querySelector('[role=switch][aria-label=\"Sony PlayStation 固件屏蔽\"]')?.getAttribute('aria-checked')==='true'");p.get_by_role('switch',name='Sony PlayStation 固件屏蔽').click();p.wait_for_function("document.querySelector('[role=switch][aria-label=\"Sony PlayStation 固件屏蔽\"]')?.getAttribute('aria-checked')==='false'");p.close()
   p=openpage('usb');p.get_by_role('button',name='创建备用连接').click();p.get_by_role('button',name='确认',exact=True).click();p.wait_for_timeout(700);assert any(x[:2]==('ponwrt.local','draft') and x[2]=={'device':'eth9','proto':'dhcp','apn':''} for x in calls),calls;p.close()
   p=openpage('wol');p.get_by_role('button',name='唤醒',exact=True).first.click();p.wait_for_timeout(350);assert any(x[:2]==('ponwrt.local','wol') and x[2]['zone']=='lan' for x in calls),calls;p.close()
   print('PASS native UCI add/set/check apply, unrelated/changed delta rejection, IPTV token preview-apply-rollback, gameblock quick switch, USB draft and WoL actions (fixture RPC only)',flush=True)
  browser.close()
if __name__=='__main__':main()
