#!/usr/bin/env python3
"""Real native LuCI class loader, form/uci/network/validation modules and new UI.
Only RPC/hardware responses are synthetic; no requests leave the fixture host.
Usage: --rootfs OLD_ROOT --staged FINAL_UI_PAYLOAD --shared SHARED_OVERLAY --chromium EXECUTABLE
"""
import argparse,json,urllib.parse,re,copy,time
from pathlib import Path
from playwright.sync_api import sync_playwright
from native_uci_fixture import mutate
from graphite_shell_fixture import template_shell, complete_menu, translations

def sec(section_type,sid,index,**opts):return {'.type':section_type,'.name':sid,'.index':index,'.anonymous':False,**opts}
CONFIG={
'luci':{'main':sec('core','main',0),'apply':sec('internal','apply',1,rollback='90')},
'pon':{'line0':sec('xpon','line0',0,device='pon0',mode='xgspon',serial_number='ABCD01234567',registration_id='fixture-private'),'omci0':sec('omci','omci0',1,line='line0',device='omci0',loid='fixture-loid',loid_password='abc',omcc_version='0xb0',disable_enhanced_security='0'),'oam0':sec('oam','oam0',2,line='line0',device='oam0',operator='ctc',ge_ports='1')},
'airoha-pon-debug':{'capture':sec('capture','capture',0,enabled='0')},
'network':{'loopback':sec('interface','loopback',0,proto='static',device='lo',ipaddr='127.0.0.1',netmask='255.0.0.0'),'lan':sec('interface','lan',1,proto='static',device='br-lan',ipaddr='192.0.2.1',netmask='255.255.255.0',ip6assign='60'),'wan':sec('interface','wan',2,proto='pppoe',device='pon0.81',username='fixture-user',password='fixture-pass'),'wan6':sec('interface','wan6',3,proto='dhcpv6',device='@wan'),'zt':sec('interface','zt',4,proto='none',device='ztfixture'),'brlan':sec('device','brlan',5,type='bridge',name='br-lan',ports=['lan1','lan2']),'ponvlan':sec('device','ponvlan',6,type='8021q',name='pon0.81',ifname='pon0',vid='81'),'globals':sec('globals','globals',7,ula_prefix='fd00:1234:5678::/48'),'r4':sec('route','r4',8,interface='lan',target='203.0.113.0/24',gateway='192.0.2.254'),'r6':sec('route6','r6',9,interface='lan',target='2001:db8:2::/64',gateway='fd00::1'),'rule4':sec('rule','rule4',10,src='192.0.2.0/24',lookup='main'),'rule6':sec('rule6','rule6',11,src='2001:db8::/64',lookup='main')},
'dhcp':{'dnsmasq':sec('dnsmasq','dnsmasq',0,domainneeded='1',boguspriv='1',domain='lan',local='/lan/',authoritative='1',leasefile='/tmp/dhcp.leases',resolvfile='/tmp/resolv.conf.d/resolv.conf.auto'),'lan':sec('dhcp','lan',1,interface='lan',start='100',limit='150',leasetime='12h',ra='server',dhcpv4='server',dhcpv6='server'),'host1':sec('host','host1',2,name='fixture-host',mac=['02:00:00:00:00:01'],ip='192.0.2.10',hostid='1234',leasetime='infinite',tag='fixture-advanced'),'odhcpd':sec('odhcpd','odhcpd',3,maindhcp='0')},
'firewall':{'defaults':sec('defaults','defaults',0,input='REJECT',output='ACCEPT',forward='REJECT',flow_offloading='1',syn_flood='1',fullcone='1',fullcone6='0'),'lan':sec('zone','lan',1,name='lan',network=['lan'],input='ACCEPT',output='ACCEPT',forward='ACCEPT'),'wan':sec('zone','wan',2,name='wan',network=['wan','wan6'],input='REJECT',output='ACCEPT',forward='REJECT',masq='1'),'fwd':sec('forwarding','fwd',3,src='lan',dest='wan'),'redirect1':sec('redirect','redirect1',4,name='Fixture forward',src='wan',src_dport='5000',dest='lan',dest_ip='192.0.2.10',dest_port='5000',proto=['tcp'],target='DNAT'),'rule1':sec('rule','rule1',5,name='Fixture rule',src='lan',dest='wan',target='ACCEPT',proto=['tcp']),'nat1':sec('nat','nat1',6,name='Fixture NAT',src='wan',target='SNAT',snat_ip='198.51.100.2'),'set1':sec('ipset','set1',7,name='fixture',match=['src_ip'],entry=['192.0.2.10'])},
'system':{'system':sec('system','system',0,hostname='fixture')},'wireless':{},
'smartdns':{'main':sec('smartdns','main',0,enabled='0',port='6053',auto_set_dnsmasq='0',old_auto_set_dnsmasq='0',bind_device='1',bind_device_name='br-lan',ipv6_server='1',tcp_server='1',tls_server='0',doh_server='0',seconddns_server='0',ui='0',enable_auto_update='0',force_aaaa_soa='0',force_https_soa='0',cache_persist='0'),'domain':sec('domain-rule','domain',1)},
'dae':{'config':sec('dae','config',0,enabled='0')},'dropbear':{'main':sec('dropbear','main',0,Port='2222')},'uhttpd':{'main':sec('uhttpd','main',0,listen_http=['0.0.0.0:8081','[::]:8081'],listen_https=['[::]:8443'])}
}
def device(index,name,**opts):return {'ifindex':index,'flags':{'up':True},'link':{'carrier':True,'speed':2500,'duplex':'full'},'stats':{'rx_bytes':123456,'tx_bytes':12345,'rx_packets':10,'tx_packets':5},'mac':'02:00:00:00:00:%02d'%index,'type':1,'mtu':1500,'qlen':1000,**opts}
DEVICES={'br-lan':device(2,'br-lan',bridge=True,ports=['lan1'],ipaddrs=[{'address':'192.0.2.1','netmask':'255.255.255.0'}]),'lan1':device(3,'lan1'),'pon0':device(4,'pon0'),'pon0.81':device(5,'pon0.81'),'pppoe-wan':device(6,'pppoe-wan'),'ztfixture':device(7,'ztfixture',ipaddrs=[{'address':'192.0.2.77','netmask':'255.255.255.0'}],ip6addrs=[{'address':'2001:db8:1::77','netmask':'64'},{'address':'fe80::77','netmask':'64'}])}
IFACES=[{'interface':'lan','proto':'static','device':'br-lan','l3_device':'br-lan','up':True,'uptime':3600,'ipv4-address':[{'address':'192.0.2.1','mask':24}],'ipv6-prefix-assignment':[{'address':'2001:db8:100::','mask':64,'local-address':{'address':'2001:db8:100::1','mask':64}},{'address':'fd00:1234:5678::','mask':64,'local-address':{'address':'fd00:1234:5678::1','mask':64}}]},{'interface':'wan','proto':'pppoe','device':'pon0.81','l3_device':'pppoe-wan','up':True,'uptime':3600,'ipv4-address':[{'address':'198.51.100.2','mask':32}],'route':[{'target':'0.0.0.0','mask':0,'nexthop':'198.51.100.1'}],'dns-server':['192.0.2.53']},{'interface':'wan6','proto':'dhcpv6','device':'pppoe-wan','l3_device':'pppoe-wan','up':True,'ipv6-address':[{'address':'2001:db8::2','mask':64}],'ipv6-prefix':[{'address':'2001:db8:100::','mask':60}]},{'interface':'zt','proto':'none','device':'ztfixture','l3_device':'ztfixture','up':True}]
ROUTES={'optical-status':'admin/pon/status','basic-wan':'admin/ponwrt/basic/network/wan','basic-lan':'admin/ponwrt/basic/network/lan','basic-dns':'admin/ponwrt/basic/network/dns','basic-firewall':'admin/ponwrt/basic/network/firewall','wizard':'admin/pon/setup','connection-diagnostics':'admin/pon/connection-diagnostics'}
PATHS={k:('view.ponwrt.basic.network.'+k[6:] if k.startswith('basic-') else 'view.system.ponwrt-setup' if k=='wizard' else 'view.ponwrt.'+k) for k in ROUTES}

def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--staged',type=Path,required=True);p.add_argument('--shared',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--screenshots',type=Path);p.add_argument('--only',nargs='*');p.add_argument('--shell',action='store_true');p.add_argument('--qemu',type=Path);p.add_argument('--calibration',type=Path);p.add_argument('--visual-only',action='store_true');p.add_argument('--delta-guard-only',action='store_true');p.add_argument('--preview-delta-only',action='store_true');p.add_argument('--wan-dial-only',action='store_true');p.add_argument('--registration-only',action='store_true');p.add_argument('--vlan-predict-only',action='store_true');a=p.parse_args()
 native=a.rootfs/'www'; staged=a.staged/'www'; shared=a.shared/'www'; calls=[];errors=[];fixture={'kind':'optical-status','readonly':False,'pro':False,'network':'pon0.81','trial':False,'pending':{},'config':copy.deepcopy(CONFIG)}
 tr=translations(a.qemu,a.rootfs) if a.qemu else None
 menu={'satisfied':True,'children':{}}
 for k,r in ROUTES.items():
  cur=menu
  for part in r.split('/'):cur=cur.setdefault('children',{}).setdefault(part,{'satisfied':True,'children':{}})
  cur.update({'title':k,'action':{'type':'view','path':PATHS[k][5:].replace('.','/')}})
 if a.shell:menu=complete_menu(a.rootfs,a.staged)
 def respond(m):
  if m['method']=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  _,obj,method,args=m['params'];calls.append((obj,method,args or {}));args=args or {};d={};code=0
  if obj=='session' and method=='access':d={'access':not(fixture['readonly'] and args.get('function') in ('write','apply','run','basic_apply','bridge_apply','probe','confirm','rollback','vlan_predict','vlan_predict_probe','registration_save'))}
  elif obj=='uci' and method=='get':d={'values':fixture['config'].get(args.get('config'),{})}
  elif obj=='uci' and method=='changes':
   mode=fixture.get('inject_delta')
   d={'changes':copy.deepcopy(fixture['pending'])}
   if fixture['pending'] and mode=='rpc-error':code=4;d={}
   elif fixture['pending'] and mode=='bad-format':d={'changes':[1]}
  elif obj=='uci' and method in ('set','add','delete','order'):
   d=mutate(fixture['config'],fixture['pending'],method,args)
   mode=fixture.get('inject_delta')
   if mode and method=='set':
    if mode=='outside':fixture['pending']['ddns']=[['set','rule','enabled','1']]
    elif mode=='same-config':fixture['pending'][args['config']].append(['set',args['section'],'force','0'])
    elif mode=='wrong-value':fixture['pending'][args['config']][0][-1]='unexpected'
    elif mode=='unknown':fixture['pending'][args['config']].append(['rename','lan','xyz'])
  elif obj=='luci' and method=='getFeatures':d={'firewall4':True,'ipv6':True,'odhcpd':{'dhcpv4':False},'dnsmasq':{'dhcp':True,'dhcpv6':True},'wifi':False}
  elif obj=='luci-rpc' and method=='getNetworkDevices':d=DEVICES
  elif obj=='service' and method=='list':
   name=args.get('name');active={'smartdns':fixture.get('smart_running',False),'dae':fixture.get('dae_running',False),'dnsmasq':True}.get(name,False);d={name:{'instances':{name:{'running':active}}}} if name else {}
  elif obj=='ponwrt.smartdns' and method=='status':d={'servers':[{'ip':'192.0.2.53','source':'wan'}],'learned':['192.0.2.53','2001:db8::53']}
  elif obj=='ponwrt.smartdns' and method=='probe':d={'ok':fixture.get('smart_running',False)}
  elif obj=='luci-rpc' and method=='getBoardJSON':d={'network':{'lan':{'device':'br-lan'},'wan':{'device':'pon0'}},'model':{'name':'Fixture MD'}}
  elif obj=='luci-rpc' and method=='getDHCPLeases':d={'dhcp_leases':[],'dhcp6_leases':[]}
  elif obj=='network.interface' and method=='dump':d={'interface':IFACES}
  elif obj=='network' and method=='get_proto_handlers':d={x:{'no_device':x=='pppoe'} for x in ('none','static','dhcp','pppoe','dhcpv6')}
  elif obj=='file' and method=='list':d={'entries':[]}
  elif obj=='file' and method=='read':d={'data':'255 local\n254 main\n253 default\n' if args.get('path')=='/etc/iproute2/rt_tables' else ''}
  elif obj=='file' and method=='exec' and args.get('command')=='/usr/libexec/pon-board-identity':
   values={'targets':{'ri':{'fields':{'pon_sn':{'kind':'text'},'pon_mac':{'kind':'mac'}}}}}
   d={'code':0,'stdout':json.dumps(values) if args.get('params')==['list'] else 'ABCD01234567'}
  elif obj=='file' and method=='exec' and args.get('command')=='/sbin/ip':d={'code':0,'stdout':'[]' if '-j' in args.get('params',[]) else '','stderr':''}
  elif obj=='file' and method=='exec':d={'code':0,'stdout':'','stderr':''}
  elif obj=='system' and method=='board':d={'model':'Nokia XG-040G-MD','board_name':'nokia_xg-040g-md-ubi','kernel':'6.18.67','release':{'version':'fixture'}}
  elif obj=='system' and method=='info':d={'memory':{'total':256*1048576,'available':160*1048576},'uptime':64000}
  elif obj=='luci' and method=='getConntrackHelpers':d={'helpers':[]}
  elif obj=='network.device' and method=='status':d=DEVICES.get(args.get('name'),{})
  elif obj=='ponwrt.setup':d={'ok':True,'supported':True,'profile':'nokia_xg-040g-md-ubi','soc':'an7581','state':'quiet','pon':{'mode':'xgspon','registration':'O5','service':'yes'},'wan':{'device':fixture['network'],'up':'yes','address':'yes','default_route':'yes','dns':'yes'}}
  elif obj=='ponwrt.calibration' and method=='status':d={'ok':True,'assessment':'online','ready':True,'format_valid':True,'targets':[],'enrolled':True}
  elif obj=='ponwrt.wanvlan' and method=='bridge_status':
   d={'ok':True,'mode':fixture.get('bridge_mode','routed'),'line':'pon0','line_mode':'xgspon','device':fixture['network'],'vid':'81','proto':'pppoe','ports':[{'name':'lan1','carrier':True,'management':['lan2']},{'name':'lan2','carrier':True,'management':['lan1']}]}
   if d['mode']=='bridge':d.update(kind='internet',target='pon0.81',port='lan2',management=['lan1'])
  elif obj=='ponwrt.wanvlan' and method=='bridge_preview':
   kind=args['kind'];d={'ok':True,'expect':'bridge-preview','plan':{'kind':kind,'port':args['port'] or 'lan2','target':'pon0.'+(args['vid'] or '81'),'wan_action':'disable' if kind=='internet' else 'restore' if kind=='restore' else 'retain','wan6_action':'disable' if kind=='internet' else 'restore' if kind=='restore' else 'retain','management':['lan1'],'change':True}}
  elif obj=='ponwrt.wanvlan' and method=='bridge_apply':
   fixture['trial']=True;fixture['trial_type']=args['kind'];d={'ok':True,'token':'fixture-token','seconds':90}
  elif obj=='ponwrt.wanvlan' and method=='registration_status':d={'ok':True,'mode':'xgspon','serial_supported':True,'loid_supported':True,'has_serial':True,'has_registration':True,'has_loid':True,'has_loid_password':True,'group':'loid','mode_selectable':True,'explicit':True,'reboot_required':fixture.get('registration_reboot',False)};d['optical_modes']=['','xgpon','xgspon','epon-10g-1g','epon-10g-10g'];d['profiles']={k:{**d,'mode':k if k!='auto' else ''} for k in ['auto','xgpon','xgspon']};d['profiles'].update({k:{'mode':k,'serial_supported':False,'loid_supported':True,'has_loid':True,'group':'loid','mode_selectable':False} for k in ['epon-10g-1g','epon-10g-10g']})
  elif obj=='ponwrt.wanvlan' and method=='registration_save':fixture['registration_reboot']=True;d={'ok':True,'mode':args['optical_mode'],'serial_supported':True,'loid_supported':True,'has_serial':True,'has_registration':True,'has_loid':True,'has_loid_password':True,'mode_selectable':True,'explicit':True,'changed':True,'reboot_required':True};d['optical_modes']=['','xgpon','xgspon','epon-10g-1g','epon-10g-10g'];d['profiles']={k:{**d,'mode':k if k!='auto' else ''} for k in ['auto','xgpon','xgspon']}
  elif obj=='ponwrt.wanvlan' and method=='dial_status':d=fixture.get('dial_state',{'ok':True,'state':'up','proto':'pppoe'})
  elif obj=='ponwrt.wanvlan' and method=='basic_status':d={'ok':True,'line':'pon0','line_mode':'xgspon','device':fixture['network'],'vid':fixture['network'].partition('.')[2],'proto':'pppoe','ipv6':'on','ipv6_configured':True,'delegate':'on','lines':['pon0'],'has_username':True,'has_password':True,'has_credentials':True,**fixture.get('wan_state',{})}
  elif obj=='ponwrt.wanvlan' and method=='basic_preview':
   st=fixture.get('wan_state',{});old=fixture['network'];target='pon0'+('.'+args['vid'] if args['vid'] else '')
   oldproto=st.get('proto','pppoe');old6=st.get('ipv6','on');oldpd=st.get('delegate','on')
   new6=old6 if args['ipv6']=='keep' else args['ipv6'];newpd=oldpd if args['delegate']=='keep' else args['delegate']
   u=bool(args['username'] and args['username']!='fixture-user');pw=bool(args['password'] and args['password']!='fixture-pass')
   d={'ok':True,'expect':'preview-fixture','plan':{'line':'pon0','old':old,'target':target,'old_proto':oldproto,'proto':args['proto'],'ipv6_before':old6,'ipv6_effective':new6,'delegate_before':oldpd,'delegate_effective':newpd,'credentials':args['account'],'username_changed':u,'password_changed':pw,'change':old!=target or oldproto!=args['proto'] or old6!=new6 or oldpd!=newpd or u or pw}}

  elif obj=='ponwrt.wanvlan' and method=='basic_apply':fixture['trial']=True;fixture['trial_type']='basic';fixture['trial_request']=copy.deepcopy(args);d={'ok':True,'token':'fixture-token','seconds':90}
  elif obj=='ponwrt.wanvlan' and method in ('confirm','rollback'):
   if method=='confirm':
    if fixture.get('trial_type')=='basic':fixture['network']='pon0'+('.'+fixture['trial_request']['vid'] if fixture['trial_request']['vid'] else '')
    else:fixture['bridge_mode']='routed' if fixture.get('trial_type')=='restore' else 'bridge'
   fixture['trial']=False;d={'ok':True}
  elif obj=='ponwrt.diagnostics' and method=='vlan_predict':
   if fixture.get('predict_delay'):time.sleep(fixture['predict_delay'])
   d=fixture.get('predict_result',{'ok':True,'state':'none','candidates':[],'probe':[]})
  elif obj=='ponwrt.diagnostics' and method=='vlan_predict_probe':
   if fixture.get('probe_delay'):time.sleep(fixture['probe_delay'])
   value=int(args['vid']);d={'ok':True,'vid':value,'state':'offer' if value in fixture.get('probe_offers',[]) else 'silent'}
  elif obj=='ponwrt.diagnostics' and method=='tools':d={'ok':True,'tools':{'ping':True,'ping6':True,'traceroute':True,'traceroute6':True,'dig':True,'iperf3':True}}
  elif obj=='ponwrt.wanvlan' and method=='status':d={'ok':True,'device':'pon0.81','vid':'81','proto':'pppoe'}
  elif obj=='ponwrt.wanvlan' and method=='preview':d={'ok':True,'expect':'fixture','plan':{'old':'pon0.81','target':'pon0.82','vid':'82','create':True,'change':True,'wan6':True}}
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[code,d]}
 def html():
  route=ROUTES[fixture['kind']];env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+route,'documentroot':'/www','requestpath':route.split('/'),'dispatchpath':route.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':fixture['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2}
  if a.shell:
   html=template_shell(a.shared,env,PATHS[fixture['kind']],'pro' if fixture['pro'] else 'ordinary')
   return html.replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">') if tr else html
  return '''<!DOCTYPE html><html lang="zh-cn" data-darkmode="true"><head><link rel="stylesheet" href="/luci-static/bootstrap/cascade.css"><link rel="stylesheet" href="/luci-static/bootstrap/mobile.css"><link rel="stylesheet" href="/luci-static/ponwrt/style.css"><script src="/luci-static/resources/cbi.js"></script><script src="/luci-static/resources/luci.js"></script><script>localStorage.setItem('ponwrt.mode',%s);var L=new LuCI(%s);document.addEventListener('luci-loaded',()=>L.require(%s));</script></head><body class="ponwrt-graphite"><div id="indicators"></div><div id="maincontent"><div id="view"></div></div></body></html>'''%(json.dumps('pro' if fixture['pro'] else 'ordinary'),json.dumps(env),json.dumps(PATHS[fixture['kind']]))
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='ponwrt.test':return r.abort()
  if path=='/fixture-translations.js' and tr:return r.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/fixture':return r.fulfill(content_type='text/html; charset=utf-8',body=html())
  if path=='/ubus/':
   batch=json.loads(r.request.post_data);out=[respond(x) for x in batch] if isinstance(batch,list) else respond(batch);return r.fulfill(content_type='application/json',body=json.dumps(out))
  if path=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path.startswith('/cgi-bin/luci/admin/uci/'):
   calls.append(('native','apply-endpoint',path,copy.deepcopy(fixture['pending']),urllib.parse.parse_qs(u.query),urllib.parse.parse_qs(r.request.post_data or '')));fixture['pending']={}
   if path.endswith('/apply_rollback'):return r.fulfill(status=200,content_type='application/json',body=json.dumps({'token':'fixture-check'}))
   if path.endswith('/confirm'):return r.fulfill(status=204,body='')
   return r.fulfill(status=500,body='unchecked apply forbidden')
  if path=='/cgi-bin/cgi-exec':
   cmd=urllib.parse.parse_qs(r.request.post_data).get('command',[''])[0];calls.append(('cgi','exec',cmd))
   if cmd.startswith('/usr/sbin/nft '):return r.fulfill(content_type='application/json',body=json.dumps({'nftables':[{'table':{'family':'inet','name':'fw4','handle':1}},{'chain':{'family':'inet','table':'fw4','name':'input','handle':2,'type':'filter','hook':'input','prio':0,'policy':'drop'}}]}))
   if '/iptables' in cmd or '/ip6tables' in cmd:return r.fulfill(content_type='text/plain',body='')
   data={'schema_version':1,'line':{'active_mode':'xgspon','configured_mode':'xgspon','lifecycle':'operational','optical_signal':True},'frontend':{'rx_power_dbm':-17.8,'tx_power_dbm':3.5,'temperature_celsius':39.5,'calibration':'ready'},'registration':{'onu_state':'O5','onu_id_valid':True,'onu_id':5},'datapath':{'service_ready':True,'data_path_configured':True},'counters':{'xgem_rx':100}} if cmd.startswith('/usr/sbin/ponctl ') else {'channel_available':True,'authentication_meaning':'accepted','vlan_ids':[81]}
   return r.fulfill(content_type='text/plain',body=json.dumps(data))
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');files=[shared/rel,staged/rel,native/rel] if path in ('/luci-static/ponwrt/style.css','/luci-static/resources/ponwrt/page.js','/luci-static/resources/ponwrt/icons.js','/luci-static/resources/menu-ponwrt.js') else [staged/rel,shared/rel,*([a.calibration/'www'/rel] if a.calibration else []),native/rel];f=next((x for x in files if x.is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler)
  def reset(kind,readonly=False,pro=False,width=1440,smart_running=False,dae_running=False,dae_enabled=False,custom_dns=False,smart_absent=False,smart_handoff=False,managed_dns=False,legacy_supported=False,legacy_local_dns=False,managed_local_dns=False,factory_dns=False,dmz_active=False,dmz_conflict=False,dmz_complex=False,own_rule=False,wan_state=None,dns_wan=None,network='pon0.81',predict_result=None,probe_offers=None,predict_delay=0,probe_delay=0):
   fixture.update(kind=kind,readonly=readonly,pro=pro,inject_delta=None,network=network,trial=False,trial_type=None,bridge_mode='routed',smart_running=smart_running,dae_running=dae_running,pending={},config=copy.deepcopy(CONFIG),wan_state=wan_state or {},predict_result=predict_result or {'ok':True,'state':'none','candidates':[],'probe':[]},probe_offers=probe_offers or [],predict_delay=predict_delay,probe_delay=probe_delay)
   if dns_wan in ('off','off-auto','custom','ppp-auto','ppp-negotiation'):
    n=fixture['config']['network'];w=n['wan'];v6=n['wan6']
    if dns_wan=='off':w['ipv6']='0';v6['disabled']='1'
    elif dns_wan=='off-auto':v6['auto']='0'
    elif dns_wan=='custom':w['ipv6']='0'
    else:w['ipv6']='auto' if dns_wan=='ppp-auto' else '1';n.pop('wan6')
   if smart_absent:fixture['config'].pop('smartdns',None)
   if smart_running and not smart_absent:
    fixture['config']['smartdns']['main']['enabled']='1';fixture['config']['smartdns']['upstream']=sec('server','upstream',2,enabled='1',ip='192.0.2.53',type='udp',port='53',name='Fixture')
   if dae_running or dae_enabled:fixture['config']['dae']['config']['enabled']='1'
   if custom_dns:fixture['config']['dhcp']['dnsmasq']['server']=['/corp.example/192.0.2.53','127.0.0.1#5335','192.0.2.54'];fixture['config']['dhcp']['lan']['dhcp_option']=['3,192.0.2.1','6,192.0.2.53']
   if smart_handoff:fixture['config']['dhcp']['dnsmasq']['server']=['127.0.0.1#6053'];fixture['config']['dhcp']['dnsmasq']['noresolv']='1'
   if legacy_supported:fixture['config']['dhcp']['dnsmasq']['server']=['/corp.example/192.0.2.53#5353','192.0.2.54#5354','127.0.0.1#6053']
   # Sanitized real V5.5 shape: two native UDP/53, three address rows each
   # paired with a local-only server scope; no real domain or IP reproduced.
   if legacy_local_dns:
    fixture['config']['smartdns']['upstream2']=sec('server','upstream2',3,enabled='1',ip='192.0.2.56',type='udp',port='53',name='Fixture second')
    fixture['config']['dhcp']['dnsmasq'].update(server=['/desk.example/','/nas.example/','/cam.example/'],address=['/desk.example/192.0.2.41','/nas.example/192.0.2.42','/cam.example/192.0.2.43'])

   if managed_dns:
    fixture['config']['smartdns']['main'].update(enabled='1',dualstack_ip_selection='1',conf_files=['/etc/ponwrt-smartdns-failclosed.conf','/tmp/ponwrt-dns/managed.conf'])
    fixture['config']['smartdns'].pop('upstream',None)
    fixture['config']['smartdns']['ponwrt_policy']=sec('ponwrt-policy','ponwrt_policy',2,enabled='1',learned='1')
    fixture['config']['smartdns']['manual']=sec('ponwrt-upstream','manual',3,ip='2001:db8::54',proto='udp',port='53')
    fixture['config']['smartdns']['rule']=sec('ponwrt-rule','rule',4,kind='address',domain='local.example',target='192.0.2.42',enabled='1')
    fixture['config']['dhcp']['dnsmasq'].update(server=['127.0.0.1#6053'],noresolv='1',resolvfile='/etc/ponwrt-smartdns-empty.resolv',address=['/local.example/192.0.2.42','/kept.example/192.0.2.44'])
   if managed_local_dns:
    fixture['config']['smartdns']['rule']['local_scope']='/local.example/'
    fixture['config']['dhcp']['dnsmasq']['server']=['/local.example/','/only.example/','127.0.0.1#6053']


   if factory_dns:
    fixture['config']['smartdns']['ponwrt_policy']['presets_initialized']='1'
    fixture['config']['smartdns']['manual1']=sec('ponwrt-upstream','manual1',5,ip='119.29.29.29',proto='udp',port='53')
    fixture['config']['smartdns']['manual2']=sec('ponwrt-upstream','manual2',6,ip='114.114.114.114',proto='udp',port='53')
    fixture['config']['smartdns']['taobao']=sec('ponwrt-rule','taobao',7,kind='forward',domain='taobao.com',target='223.5.5.5',enabled='1')
   if dmz_active:
    reserved=[22,80,443,2222,8081,8443];bounds=[];start=1
    for port in reserved:
     if start<port:bounds.append((start,port-1))
     start=port+1
    bounds.append((start,65535))
    for i,(a,b) in enumerate(bounds,1):
     sid='pw_dmz_%02d'%i;fixture['config']['firewall'][sid]=sec('redirect',sid,30+i,name='PonWrt DMZ IPv4 '+str(i),src='wan',dest='lan',target='DNAT',family='ipv4',proto=['tcp','udp'],src_dport=str(a) if a==b else f'{a}-{b}',dest_ip='192.0.2.20',enabled='1',reflection='0')
   if dmz_conflict:fixture['config']['firewall']['redirect1']['src_dport']='2222'
   if dmz_complex:fixture['config']['firewall']['redirect1']['src_dip']='198.51.100.2'
   if own_rule:fixture['config']['firewall']['pw_rule_1']=sec('rule','pw_rule_1',30,name='Fixture user rule',src='lan',dest='wan',target='DROP',family='ipv4',proto=['tcp'],dest_port='1234',enabled='1')
   calls.clear();p=ctx.new_page();p.set_viewport_size({'width':width,'height':900});p.set_default_timeout(40000);p.goto('http://ponwrt.test/fixture');p.wait_for_selector('.pg-page-header h2');p.wait_for_timeout(350);return p
  def writes():return [x for x in calls if x[0]=='uci' and x[1] in ('set','add','delete','apply','confirm','commit') or x[0]=='ponwrt.wanvlan' and x[1] in ('basic_apply','bridge_apply')]
  def button(p,n):return p.get_by_role('button',name=n,exact=True)
  def field(p,n,kind='input'):return p.locator('label.pg-basic-field, .pg-field').filter(has_text=n).locator(kind).first
  def review(p):
   button(p,'确认并应用').click();assert not writes();p.locator('.modal input[type=checkbox]').check();button(p,'确认并应用').click()
   for _ in range(200):
    if writes():break
    p.wait_for_timeout(100)
   assert writes(),('apply did not reach native UCI',p.locator('.modal').inner_text() if p.locator('.modal').count() else '',calls)
   if not a.delta_guard_only and any(x[0]=='uci' and x[1] in ('set','add','delete') for x in writes()):
    for _ in range(100):
     if any(x[:2]==('native','apply-endpoint') for x in calls):break
     p.wait_for_timeout(100)
    assert any(x[:2]==('native','apply-endpoint') for x in calls),('no native rollback apply',calls)
  if a.registration_only:
   for kind,width in [('basic-wan',1440),('wizard',390)]:
    fixture['registration_reboot']=False
    p=reset(kind,width=width)
    if kind=='wizard':
     for _ in range(2):button(p,'下一步').click()
    panel=p.locator('.pg-basic-registration')
    p.locator('.pg-registration-optical-slot').get_by_text('光路制式',exact=True).wait_for()
    optical=p.locator('.pg-registration-optical-slot select')
    optical.locator('option[value=xgspon]').wait_for(state='attached')
    assert optical.count()==1 and optical.input_value()=='xgspon' and not p.get_by_text('使用哪条上网线路？',exact=True).count()
    assert not panel.get_by_text('运营商认证方式',exact=True).count()
    assert optical.locator('option[value=gpon]').count()==0
    assert panel.locator('.pg-registration-column').count()==2 and panel.locator('input').count()==4
    assert all(x=='' for x in panel.locator('input').evaluate_all('(xs)=>xs.map(x=>x.value)'))
    assert panel.locator('.pg-registration-column').nth(0).get_by_text('设备序列号（SN）',exact=True).is_visible()
    assert panel.locator('.pg-registration-column').nth(0).get_by_text('注册密码（Registration-ID）',exact=True).is_visible()
    assert panel.locator('.pg-registration-column').nth(1).get_by_text('LOID 密码',exact=True).is_visible()
    if a.screenshots:
     a.screenshots.mkdir(parents=True,exist_ok=True);p.screenshot(path=str(a.screenshots/('registration-'+kind+'.png')),full_page=True)
    optical.select_option('epon-10g-1g')
    assert panel.locator('input').count()==2 and panel.locator('.pg-registration-column').count()==1
    optical.select_option('xgpon')
    assert panel.locator('input').count()==4
    if kind=='basic-wan':
     assert panel.evaluate("x=>x.parentElement.classList.contains('pg-wan-form') && x.previousElementSibling.classList.contains('pg-wan-fields') && x.nextElementSibling.classList.contains('pg-wan-options')")
     assert p.locator('.pg-basic-registration').count()==1
     assert p.locator('.pg-wan-form > .pg-wan-fields:first-child .pg-registration-optical-slot select').count()==1
     assert p.locator('.pg-wan-form > .pg-wan-fields:first-child').get_by_text('上网方式',exact=True).is_visible()
     assert not p.get_by_role('heading',name='光路认证',exact=True).count()
    assert 'fixture-private' not in panel.inner_text() and 'fixture-loid' not in panel.inner_text()
    panel.locator('input').nth(0).fill('TEST01020304')
    panel.locator('input').nth(1).fill('fixture-password')
    panel.locator('input').nth(2).fill('fixture-loid-new')
    panel.locator('input').nth(3).fill('fixture-pw')
    if kind=='basic-wan':
     p.locator('.pg-access-mode').nth(1).click()
     assert p.locator('.pg-basic-registration').count()==1 and panel.locator('input').nth(0).input_value()=='TEST01020304'
     assert panel.locator('.pg-registration-optical-slot select').count()==1
     p.locator('.pg-access-mode').nth(0).click()
     panel.get_by_text('设备序列号（SN）',exact=True).wait_for()
     assert p.locator('.pg-basic-registration').count()==1
     assert p.locator('.pg-wan-form > .pg-wan-fields:first-child .pg-registration-optical-slot select').count()==1
    if kind=='wizard':assert button(p,'下一步').is_disabled()
    panel.get_by_role('button',name='保存认证配置').click()
    panel.get_by_text('已保存，重启光猫后生效。',exact=True).wait_for()
    assert len([x for x in calls if x[:2]==('ponwrt.wanvlan','registration_save')])==1
    assert [x for x in calls if x[:2]==('ponwrt.wanvlan','registration_save')][0][2]['serial']=='TEST01020304'
    sent=[x for x in calls if x[:2]==('ponwrt.wanvlan','registration_save')][0][2]
    assert 'group' not in sent and sent['optical_mode']=='xgpon' and sent['registration']=='fixture-password' and sent['loid']=='fixture-loid-new' and sent['loid_password']=='fixture-pw',sent
    assert all(x=='' for x in panel.locator('input').evaluate_all('(xs)=>xs.map(x=>x.value)'))
    if kind=='wizard':assert button(p,'下一步').is_disabled()
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
    p.close()
   # A blank untouched form does not submit; each newly entered credential
   # group is conveyed separately without an implicit selection or old value.
   for edits,mode in [({1:'new-reg'},None),({2:'new-loid'},None),({3:'new-pw'},None),({0:'TEST01020304'},None),({},'xgpon')]:
    fixture['registration_reboot']=False;p=reset('basic-wan',width=1440)
    panel=p.locator('.pg-basic-registration');optical=p.locator('.pg-registration-optical-slot select');optical.locator('option[value=xgspon]').wait_for(state='attached')
    assert panel.get_by_role('button',name='保存认证配置').is_disabled()
    for i,value in edits.items():panel.locator('input').nth(i).fill(value)
    if mode:optical.select_option(mode)
    panel.get_by_role('button',name='保存认证配置').click();panel.get_by_text('已保存，重启光猫后生效。',exact=True).wait_for()
    sent=[x[2] for x in calls if x[:2]==('ponwrt.wanvlan','registration_save')];assert len(sent)==1
    assert 'group' not in sent[0] and sent[0]['optical_mode']==(mode or 'xgspon')
    assert [sent[0][k] for k in ['serial','registration','loid','loid_password']]==[edits.get(i,'') for i in range(4)]
    p.close()
   fixture['registration_reboot']=False
   p=reset('basic-wan',width=1440,readonly=True)
   panel=p.locator('.pg-basic-registration');optical=p.locator('.pg-registration-optical-slot select');optical.locator('option[value=xgspon]').wait_for(state='attached')
   assert optical.is_disabled() and panel.locator('input').nth(0).is_disabled()
   assert not [x for x in calls if x[:2]==('ponwrt.wanvlan','registration_save')]
   p.close()
   # The hidden backend line must never default to pon0 if a future or
   # custom status reports a different configured line.
   p=reset('basic-wan',wan_state={'line':'pon9','lines':['pon9']});p.locator('.pg-wan-form').wait_for()
   button(p,'预览更改').click();assert not [x for x in calls if x[:2] in [('ponwrt.wanvlan','basic_preview'),('ponwrt.wanvlan','basic_apply')]]
   p.close();print('PASS optical registration shared native LuCI broadband/wizard, draft/reboot guard and masked read-only UI');return
  if a.vlan_predict_only:
   def prediction_calls(method):return [x for x in calls if x[:2]==('ponwrt.diagnostics',method)]
   def previews():return [x for x in calls if x[:2]==('ponwrt.wanvlan','basic_preview')]
   def reach(p,kind):
    if kind=='wizard':
     for _ in range(3):button(p,'下一步').click()
    p.get_by_role('switch',name='运营商上网 VLAN').wait_for()
   def switch(p):return p.get_by_role('switch',name='运营商上网 VLAN')
   passive={'ok':True,'state':'single','vid':81,'candidates':[81],'source':'passive'}
   empty={'ok':True,'state':'none','candidates':[],'probe':[35,41,81]}
   for kind,width in (('basic-wan',1440),('wizard',390)):
    p=reset(kind,width=width,network='pon0',predict_result=passive);reach(p,kind)
    assert switch(p).get_attribute('aria-checked')=='false' and not prediction_calls('vlan_predict') and not writes()
    switch(p).click();v=field(p,'VLAN ID');p.get_by_placeholder('81 (预测值)').wait_for()
    assert v.input_value()=='' and len(prediction_calls('vlan_predict'))==1 and not prediction_calls('vlan_predict_probe') and not writes()
    button(p,'预览更改').click();button(p,'试用 90 秒').wait_for()
    assert previews()[-1][2]['vid']=='81' and not writes()
    v.fill('82');assert v.get_attribute('placeholder')=='1–4094'
    button(p,'预览更改').click();button(p,'试用 90 秒').wait_for()
    assert previews()[-1][2]['vid']=='82' and not writes()
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
    if kind=='wizard':
     assert button(p,'下一步').is_disabled()
     button(p,'试用 90 秒').click();p.locator('.modal input[type=checkbox]').check();button(p,'开始试用').click()
     button(p,'联网正常，保留更改').wait_for();assert writes()[-1][2]['vid']=='82'
     assert button(p,'下一步').is_disabled();button(p,'联网正常，保留更改').click();button(p,'下一步').click()
     p.get_by_text('检查连接',exact=True).first.wait_for()
    p.close()
   # Active is allowed only after explicit toggle, fixed candidates, all
   # responses must finish before adopting the sole meaningful offer.
   p=reset('basic-wan',network='pon0',predict_result=empty,probe_offers=[81]);reach(p,'basic-wan');switch(p).click()
   p.get_by_placeholder('81 (预测值)').wait_for()
   assert [x[2]['vid'] for x in prediction_calls('vlan_predict_probe')]==['35','41','81'] and not writes()
   button(p,'预览更改').click();button(p,'试用 90 秒').wait_for();assert previews()[-1][2]['vid']=='81'
   button(p,'试用 90 秒').click();p.locator('.modal input[type=checkbox]').check();button(p,'开始试用').click()
   button(p,'联网正常，保留更改').wait_for();assert writes()[-1][2]['vid']=='81'
   button(p,'联网正常，保留更改').click();field(p,'VLAN ID').wait_for();p.close()
   for mode,offers,message in ((empty,[35,81],'检测到多个 VLAN：35、81，请手动选择。'),(empty,[],'未检测到明确 VLAN，请手动填写。'),({'ok':True,'state':'multiple','candidates':[81,100]},[],'检测到多个 VLAN：81、100，请手动选择。')):
    p=reset('basic-wan',network='pon0',predict_result=mode,probe_offers=offers);reach(p,'basic-wan');switch(p).click()
    p.get_by_text(message,exact=True).wait_for();assert field(p,'VLAN ID').get_attribute('placeholder')=='1–4094'
    button(p,'预览更改').click();assert not previews() and not writes()
    if mode['state']=='multiple':assert not prediction_calls('vlan_predict_probe')
    p.close()
   # Manual entry while passive RPC is in flight wins; no active follow-up.
   p=reset('basic-wan',network='pon0',predict_result=empty,predict_delay=.4);reach(p,'basic-wan')
   p.evaluate("""()=>{const s=document.querySelector('[aria-label="运营商上网 VLAN"]');s.click();setTimeout(()=>{const v=document.querySelector('.pg-wan-vlan-slot input');v.value='82';v.dispatchEvent(new InputEvent('input',{bubbles:true,data:'82'}));},100);}""")
   p.wait_for_timeout(700);assert field(p,'VLAN ID').input_value()=='82' and len(prediction_calls('vlan_predict'))==1 and not prediction_calls('vlan_predict_probe')
   button(p,'预览更改').click();button(p,'试用 90 秒').wait_for();assert previews()[-1][2]['vid']=='82';p.close()
   # Toggle-off in the first active probe prevents remaining RPCs.
   p=reset('basic-wan',network='pon0',predict_result=empty,probe_offers=[35],probe_delay=.4);reach(p,'basic-wan')
   p.evaluate("""()=>{const s=document.querySelector('[aria-label="运营商上网 VLAN"]'),n=document.querySelector('.pg-vlan-prediction');const o=new MutationObserver(()=>{if(n.textContent.includes('正在探测 VLAN')){o.disconnect();setTimeout(()=>s.click(),100);}});o.observe(n,{childList:true,characterData:true,subtree:true});s.click();}""")
   p.wait_for_timeout(1000);assert switch(p).get_attribute('aria-checked')=='false'
   assert len(prediction_calls('vlan_predict_probe'))==1 and field(p,'VLAN ID').get_attribute('placeholder')=='1–4094'
   button(p,'预览更改').click();p.get_by_text('没有需要修改的设置。',exact=True).wait_for();assert previews()[-1][2]['vid']=='';p.close()
   # Initial blank enabled can only observe passively; no active traffic
   # from render/poll. DHCP never uses PPPoE PADI.
   p=reset('basic-wan',network='pon0',wan_state={'vid':None},predict_result=empty);reach(p,'basic-wan')
   p.get_by_text('未检测到明确 VLAN，请手动填写。',exact=True).wait_for();assert len(prediction_calls('vlan_predict'))==1 and not prediction_calls('vlan_predict_probe');p.close()
   p=reset('basic-wan',network='pon0',wan_state={'proto':'dhcp'},predict_result=empty);reach(p,'basic-wan');switch(p).click()
   p.get_by_text('未检测到明确 VLAN，请手动填写。',exact=True).wait_for();assert not prediction_calls('vlan_predict_probe');p.close()
   p=reset('basic-wan',network='pon0',readonly=True,predict_result=passive);reach(p,'basic-wan')
   assert switch(p).is_disabled() and not prediction_calls('vlan_predict') and not writes();p.close()
   browser.close();print('PASS native Chromium router and wizard VLAN prediction, manual override, passive/active ambiguity, time-race/off cancellation, DHCP/read-only no active',flush=True);return
  if a.wan_dial_only:
   p=reset('basic-wan',width=390);badge=p.locator('.pg-wan-dial')
   badge.get_by_text('拨号成功',exact=True).wait_for();assert not writes()
   fixture['dial_state']={'ok':True,'proto':'pppoe','state':'failed','code':'AUTH_TOPEER_FAILED','exit_code':19}
   badge.get_by_text('拨号失败',exact=True).wait_for();assert '19 · AUTH_TOPEER_FAILED' in badge.inner_text() and '宽带账号、密码' in badge.inner_text()
   assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+2') and not writes()
   fixture['dial_state']={'ok':True,'proto':'pppoe','state':'pending'}
   badge.get_by_text('正在拨号',exact=True).wait_for();assert 'AUTH_TOPEER_FAILED' not in badge.inner_text()
   fixture['dial_state']={'ok':True,'proto':'dhcp','state':'pending'}
   badge.get_by_text('正在获取地址',exact=True).wait_for()
   fixture['dial_state']={'ok':True,'proto':'dhcp','state':'failed','code':'NO_DEVICE'}
   badge.get_by_text('连接失败',exact=True).wait_for();assert 'NO_DEVICE' in badge.inner_text() and '密码' not in badge.inner_text()
   fixture['dial_state']={'ok':True,'state':'bridge'}
   badge.get_by_text('透明桥接',exact=True).wait_for();assert '下级路由器' in badge.inner_text()
   fixture['dial_state']={}
   badge.get_by_text('状态暂不可用',exact=True).wait_for();assert not writes()
   if a.screenshots:
    a.screenshots.mkdir(parents=True,exist_ok=True);p.screenshot(path=str(a.screenshots/'wan-dial-mobile.png'),full_page=True)
   p.close();browser.close();print('PASS WAN live state polling, real Graphite status tag, error reason/code, retry clearing, DHCP, bridge, unavailable and mobile layout',flush=True);return
  if a.preview_delta_only:
   def nochange(p,button_text):
    button(p,button_text).click();p.get_by_text('没有需要修改的设置。',exact=True).wait_for();assert not p.locator('.pg-basic-change-list').count() and not writes()
   def preview_fields(p):
    p.locator('.pg-basic-change-list').wait_for()
    return p.locator('.pg-basic-change-list [data-option]').evaluate_all("n=>n.map(x=>[x.dataset.option,x.innerText])")
   p=reset('basic-lan');nochange(p,'预览并应用网络设置')
   field(p,'分配结束地址').fill('192.0.2.219');button(p,'预览并应用网络设置').click();f=preview_fields(p)
   assert [x[0] for x in f]==['limit'] and '192.0.2.249 → 192.0.2.219' in f[0][1],f
   assert not writes();p.close();print('PASS changed-only preview LAN/no-op/DHCP address interval',flush=True)
   p=reset('basic-firewall');nochange(p,'预览防火墙通用设置')
   p.get_by_role('switch',name='丢弃无效数据包').click();button(p,'预览防火墙通用设置').click();f=preview_fields(p)
   assert [x[0] for x in f]==['drop_invalid'],f
   assert '入站策略' not in p.locator('.pg-basic-change-list').inner_text() and not writes()
   p.close();print('PASS changed-only preview firewall/no-op',flush=True)
   p=reset('basic-dns',smart_running=True,managed_dns=True,factory_dns=True)
   fixture['config']['dhcp']['dnsmasq']['address']=['/local.example/192.0.2.42']
   p.reload();p.locator('.pg-dns-page').wait_for();nochange(p,'预览并应用')
   p.get_by_role('switch',name='启用规则 taobao.com').click();button(p,'预览并应用').click();f=preview_fields(p)
   assert [x[0] for x in f]==['enabled'],f
   assert 'taobao.com' in p.locator('.pg-basic-change-list').inner_text() and '119.29.29.29' not in p.locator('.pg-basic-change-list').inner_text() and not writes()
   p.close();print('PASS changed-only preview managed DNS/no-op/replacement rows',flush=True)
   p=reset('basic-wan');button(p,'预览更改').click();p.get_by_text('没有需要修改的设置。',exact=True).wait_for();assert not button(p,'试用 90 秒').count()
   field(p,'宽带密码').fill('fixture-new-private-password');button(p,'预览更改').click();button(p,'试用 90 秒').wait_for()
   f=p.locator('.pg-basic-wan .pg-network-notice').inner_text();assert '更新宽带密码（隐藏）' in f and '更新宽带账号' not in f and 'pon0.81' not in f and 'fixture-new-private-password' not in f,f
   button(p,'试用 90 秒').click();f=p.locator('.modal').inner_text();assert '更新宽带密码（隐藏）' in f and 'fixture-new-private-password' not in f and not writes()
   p.close();print('PASS changed-only preview WAN/no-op/masked credential',flush=True)
   browser.close();return
  if a.delta_guard_only:
   for mode in (None,'outside','same-config','wrong-value','unknown','rpc-error','bad-format'):
    p=reset('basic-lan');fixture['inject_delta']=mode
    field(p,'分配结束地址').fill('192.0.2.219');button(p,'预览并应用网络设置').click();review(p)
    if mode is None:
     for _ in range(100):
      if any(x[:2]==('native','apply-endpoint') for x in calls):break
      p.wait_for_timeout(100)
     assert any(x[:3]==('native','apply-endpoint','/cgi-bin/luci/admin/uci/apply_rollback') for x in calls),calls
     for _ in range(100):
      if any(x[:3]==('native','apply-endpoint','/cgi-bin/luci/admin/uci/confirm') for x in calls):break
      p.wait_for_timeout(100)
     confirmation=next(x for x in calls if x[:3]==('native','apply-endpoint','/cgi-bin/luci/admin/uci/confirm'))
     assert confirmation[4].get('token')==['fixture-check'] or confirmation[5].get('token')==['fixture-check'],confirmation
    else:
     p.locator('.modal').get_by_text('请在顶部更改指示器检查后再应用',exact=False).wait_for()
     assert not any(x[:2]==('native','apply-endpoint') for x in calls),calls
     assert fixture['pending'] and (not mode=='outside' or 'ddns' in fixture['pending'])
     assert not any(x[0]=='uci' and x[1] in ('revert','commit','apply') for x in calls)
    print('PASS delta guard',mode,flush=True);p.close()
   browser.close();return
  if a.visual_only:
   assert a.screenshots,'visual-only requires screenshots output'
   a.screenshots.mkdir(parents=True,exist_ok=True)
   for width in (1440,390):
    for kind in (a.only or list(ROUTES)):
     p=reset(kind,width=width);p.wait_for_timeout(500)
     assert not writes() and p.locator('.pg-page-header h2').count()==1,(kind,width,calls)
     assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),(kind,width,'overflow')
     if kind in ('basic-wan','basic-lan','basic-dns','basic-firewall','optical-status'):
      p.locator('.pg-basic-summary .pg-metric-tile').first.wait_for()
      assert p.locator('.pg-basic-summary .pg-metric-tile').count()>=3
      assert p.locator('.pg-basic-summary .pg-metric-tile > svg').count()>=3
     if kind=='basic-firewall':
      grids=p.locator('.pg-firewall-switch-grid')
      assert grids.count()==2 and grids.nth(0).locator('.pg-control-row').count()==2 and grids.nth(1).locator('.pg-control-row').count()==4
      expected=[('防止 SYN 洪泛','开启',True),('丢弃无效数据包','关闭',False),('WAN IPv4 地址伪装（NAT）','开启',True),('WAN IPv6 地址伪装（NAT6）','关闭',False),('FullCone NAT','开启',True),('FullCone NAT6','关闭',False)]
      tracks=[]
      for label,default,on in expected:
       switch=p.get_by_role('switch',name=label,exact=True)
       assert switch.get_attribute('aria-checked')==str(on).lower()
       desc=p.locator('#'+switch.get_attribute('aria-describedby'))
       assert desc.inner_text().startswith('默认'+default+'。') and desc.is_visible()
       tracks.append(switch.locator('.pg-switch-track').bounding_box())
      assert len({(round(t['width']),round(t['height'])) for t in tracks})==1
      for grid in grids.all():
       boxes=[r.bounding_box() for r in grid.locator('.pg-control-row').all()]
       if width==1440:
        assert all(abs(boxes[i]['y']-boxes[i+1]['y'])<2 and abs(boxes[i]['height']-boxes[i+1]['height'])<2 for i in range(0,len(boxes),2)),boxes
       else:assert all(abs(b['x']-boxes[0]['x'])<2 for b in boxes),boxes
      assert not writes()
     if kind=='basic-lan':
      assert p.locator('article.pg-basic-lease .pg-network-facts').evaluate("n=>getComputedStyle(n).gridTemplateColumns.trim().split(/\\s+/).length===1")
     p.screenshot(path=str(a.screenshots/(kind+'-'+str(width)+'.png')),full_page=True)
     if a.shell and kind in ('basic-lan','basic-firewall'):
      p.get_by_role('button',name='浅色主题',exact=True).click();p.wait_for_timeout(150);assert p.locator('html').get_attribute('data-darkmode')=='false'
      assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+2') and not writes()
      p.screenshot(path=str(a.screenshots/(kind+'-light-'+str(width)+'.png')),full_page=True)
     if kind=='wizard':
      for i in range(3):button(p,'下一步').click()
      p.locator('.pg-wan-form > .pg-wan-fields:first-child').get_by_text('光路制式',exact=True).wait_for();assert not writes()
      p.screenshot(path=str(a.screenshots/('wizard-wan-'+str(width)+'.png')),full_page=True)
     print('PASS visual',kind,width,flush=True);p.close()
   browser.close();return
  for kind in (a.only or ['optical-status','basic-wan','basic-lan','basic-dns','basic-firewall','wizard','connection-diagnostics']):
   p=reset(kind);assert p.locator('.pg-page-header h2').count()==1;assert not writes(),(kind,calls)
   if a.screenshots:
    a.screenshots.mkdir(parents=True,exist_ok=True);p.screenshot(path=str(a.screenshots/(kind+'-desktop.png')),full_page=True)
   if kind=='optical-status':assert 'pon0.81' in p.locator('#view').inner_text() and '下一步' not in p.locator('#view').inner_text()
   if kind=='basic-wan':
    p.get_by_text('pon0.81',exact=True).wait_for();assert p.locator('.pg-wan-form > .pg-wan-fields:first-child select').count()==2;assert not p.get_by_text('使用哪条上网线路？',exact=True).count();assert p.get_by_role('switch',name='运营商上网 VLAN').get_attribute('aria-checked')=='true';assert p.get_by_role('switch',name='WAN IPv6').get_attribute('aria-checked')=='true';assert all(field(p,n).get_attribute('type')=='password' and field(p,n).input_value()=='' for n in ('宽带账号','宽带密码'));field(p,'VLAN ID').fill('82');button(p,'预览更改').click();button(p,'试用 90 秒').wait_for();assert not writes();button(p,'试用 90 秒').click();button(p,'开始试用').click();assert not writes();p.locator('.modal input[type=checkbox]').check();button(p,'开始试用').click();button(p,'联网正常，保留更改').wait_for();assert len([x for x in calls if x[1]=='basic_apply'])==1;assert all(c[2]['account']=='keep' and c[2]['username']==c[2]['password']=='' for c in calls if c[1] in ('basic_preview','basic_apply'));assert not any('fixture-pass' in str(x) for x in calls if x[0]=='ponwrt.wanvlan');button(p,'联网正常，保留更改').click();p.get_by_text('pon0.82',exact=True).wait_for()
   if kind=='basic-lan':
    assert p.locator('article.pg-basic-lease').count()==1 and not p.locator('.cbi-section-table').count();assert p.locator('article.pg-basic-lease .pg-network-facts').evaluate("n=>getComputedStyle(n).gridTemplateColumns.trim().split(/\\s+/).length===1");assert p.locator('#view input[type=checkbox]').count()==0 and p.locator('#view select').count()==0;assert '2001:db8:100::1/64' in p.locator('#view').inner_text() and 'fd00:1234:5678::1/64' in p.locator('#view').inner_text();assert field(p,'分配起始地址').input_value()=='192.0.2.100';assert field(p,'分配结束地址').input_value()=='192.0.2.249';field(p,'分配结束地址').fill('192.0.2.255');button(p,'预览并应用网络设置').click();assert not writes();field(p,'分配结束地址').fill('192.0.2.219');button(p,'预览并应用网络设置').click();p.locator('.modal').wait_for();assert not writes();review(p);assert any(x[0]=='uci' and x[1]=='set' and x[2].get('config')=='dhcp' and x[2].get('values',{}).get('limit')=='120' for x in calls),(kind,calls)
   if kind=='basic-dns':
    assert p.locator('.dns-pill').count()>=1;assert p.get_by_role('switch').count()==4;assert not p.locator('input[type=checkbox]').count();assert not writes()
   if kind=='basic-firewall':
    assert p.locator('article.pg-basic-lease').count()==1;button(p,'添加端口映射').click();field(p,'服务名称').fill('Fixture test service');field(p,'外部端口').fill('5000');field(p,'内网设备 IPv4').fill('192.0.2.20');field(p,'内网端口').fill('8080');button(p,'预览并应用').click();assert not writes();field(p,'外部端口').fill('5001');button(p,'预览并应用').click();p.get_by_text('预览更改',exact=True).wait_for();review(p);assert any(x[0]=='uci' and x[1]=='add' and x[2].get('config')=='firewall' and x[2].get('type')=='redirect' for x in calls),(kind,calls)
   if kind=='wizard':
    for i in range(3):button(p,'下一步').click()
    p.locator('.pg-wan-form > .pg-wan-fields:first-child').get_by_text('光路制式',exact=True).wait_for();assert p.get_by_role('switch',name='运营商上网 VLAN').get_attribute('aria-checked')=='true' and p.get_by_role('switch',name='WAN IPv6').get_attribute('aria-checked')=='true';assert p.locator('.pg-wan-form > .pg-wan-fields:first-child select').count()==1;assert not p.get_by_text('使用哪条上网线路？',exact=True).count();assert all(field(p,n).get_attribute('type')=='password' and field(p,n).input_value()=='' for n in ('宽带账号','宽带密码'));assert not writes();assert button(p,'下一步').is_disabled();p.get_by_role('switch',name='委派 IPv6 前缀').click();field(p,'VLAN ID').fill('82');button(p,'预览更改').click();button(p,'试用 90 秒').wait_for();button(p,'试用 90 秒').click();p.locator('.modal input[type=checkbox]').check();button(p,'开始试用').click();button(p,'联网正常，保留更改').wait_for();assert all(c[2]['account']=='keep' and c[2]['username']==c[2]['password']=='' for c in calls if c[1] in ('basic_preview','basic_apply'));assert all(c[2]['delegate']=='off' for c in calls if c[1] in ('basic_preview','basic_apply'));assert button(p,'下一步').is_disabled();button(p,'联网正常，保留更改').click();button(p,'下一步').click();p.get_by_text('检查连接',exact=True).first.wait_for();assert button(p,'完成向导（关闭提示）').is_disabled();assert not [x for x in calls if x[0]=='ponwrt.setup' and x[1]=='mark']
   if a.screenshots:
    a.screenshots.mkdir(parents=True,exist_ok=True);p.screenshot(path=str(a.screenshots/(kind+'-after-interaction.png')),full_page=True)
   print('PASS',kind,'actual native LuCI loader, scoped Basic editing and explicit authorization',flush=True);p.close()
  if not a.only or 'basic-wan' in a.only:
   p=reset('basic-wan');p.get_by_role('button',name='透明桥接',exact=False).click();field(p,'专用 LAN 口','select').select_option('lan2');button(p,'预览桥接').click();button(p,'试用 90 秒').wait_for();assert not writes();button(p,'试用 90 秒').click();button(p,'开始试用').click();assert not writes();checks=p.locator('.modal input[type=checkbox]');checks.nth(0).check();button(p,'开始试用').click();assert not writes();checks.nth(1).check();button(p,'开始试用').click();button(p,'已验证，保留桥接更改').wait_for();assert len([c for c in calls if c[1]=='bridge_apply' and c[2]['kind']=='internet'])==1;button(p,'已验证，保留桥接更改').click();button(p,'预览恢复路由').wait_for();assert p.get_by_role('button',name='路由模式',exact=False).is_disabled();button(p,'预览恢复路由').click();button(p,'试用 90 秒').wait_for();button(p,'试用 90 秒').click();p.locator('.modal input[type=checkbox]').nth(0).check();p.locator('.modal input[type=checkbox]').nth(1).check();button(p,'开始试用').click();button(p,'已验证，保留桥接更改').wait_for();button(p,'已验证，保留桥接更改').click();button(p,'预览桥接').wait_for();assert not p.get_by_role('button',name='路由模式',exact=False).is_disabled();p.close();print('PASS explicit dedicated port bridge, two acknowledgements, keep and restore in actual Basic WAN UI',flush=True)
  if not a.only or 'basic-wan' in a.only:
   p=reset('basic-wan');tag=p.get_by_role('switch',name='运营商上网 VLAN');ip6=p.get_by_role('switch',name='WAN IPv6');tag.click();assert not field(p,'VLAN ID').is_visible();ip6.click();p.get_by_role('switch',name='委派 IPv6 前缀').click();field(p,'宽带账号').fill('fixture-replacement-user');button(p,'预览更改').click();button(p,'试用 90 秒').wait_for()
   req=next(c[2] for c in calls if c[1]=='basic_preview');assert req['vid']=='' and req['ipv6']=='off' and req['delegate']=='off' and req['account']=='replace' and req['username']=='fixture-replacement-user' and req['password']==''
   assert 'fixture-replacement-user' not in p.locator('#view').inner_text() and not writes();button(p,'试用 90 秒').click();p.locator('.modal input[type=checkbox]').check();button(p,'开始试用').click();button(p,'立即撤销').wait_for();applied=next(c[2] for c in calls if c[1]=='basic_apply');assert {k:applied[k] for k in req}==req;button(p,'立即撤销').click();button(p,'预览更改').wait_for();assert all(field(p,n).input_value()=='' for n in ('宽带账号','宽带密码'));p.close()
   p=reset('basic-wan',wan_state={'vid':'','device':'pon0','ipv6':'off','ipv6_configured':True,'delegate':'off'});assert p.get_by_role('switch',name='运营商上网 VLAN').get_attribute('aria-checked')=='false' and p.get_by_role('switch',name='WAN IPv6').get_attribute('aria-checked')=='false';assert p.get_by_role('switch',name='委派 IPv6 前缀').get_attribute('aria-checked')=='false';assert not field(p,'VLAN ID').is_visible();field(p,'宽带密码').fill('fixture-replacement-pass');button(p,'预览更改').click();button(p,'试用 90 秒').wait_for();req=next(c[2] for c in calls if c[1]=='basic_preview');assert req['vid']=='' and req['ipv6']=='keep' and req['delegate']=='keep' and req['username']=='' and req['password']=='fixture-replacement-pass' and req['account']=='replace';assert not writes();p.close()
   p=reset('basic-wan',wan_state={'vid':None,'device':'pon0','ipv6':'off','ipv6_configured':False,'delegate':None,'has_username':False,'has_password':False,'has_credentials':False});assert p.get_by_role('switch',name='运营商上网 VLAN').get_attribute('aria-checked')=='true' and p.get_by_role('switch',name='WAN IPv6').get_attribute('aria-checked')=='true';assert p.get_by_role('switch',name='委派 IPv6 前缀').get_attribute('aria-checked')=='true';assert field(p,'VLAN ID').is_visible();button(p,'预览更改').click();assert not any(c[1]=='basic_preview' for c in calls);field(p,'VLAN ID').fill('81');field(p,'宽带账号').fill('fixture-user');button(p,'预览更改').click();assert not any(c[1]=='basic_preview' for c in calls);field(p,'宽带密码').fill('fixture-pass');button(p,'预览更改').click();button(p,'试用 90 秒').wait_for();req=next(c[2] for c in calls if c[1]=='basic_preview');assert req['ipv6']=='on' and req['vid']=='81' and req['delegate']=='keep';assert not writes();p.close()
   p=reset('basic-wan',wan_state={'ipv6':'custom'});assert not p.get_by_role('switch',name='WAN IPv6').is_visible();assert '当前 IPv6 使用自定义配置' in p.locator('#view').inner_text();field(p,'上网方式','select').select_option('dhcp');assert not field(p,'宽带账号').is_visible() and not field(p,'宽带密码').is_visible();button(p,'预览更改').click();button(p,'试用 90 秒').wait_for();req=next(c[2] for c in calls if c[1]=='basic_preview');assert req['ipv6']=='keep' and req['account']=='keep' and req['username']==req['password']=='';assert not writes();p.close();print('PASS actual broadband switches, tagged/untagged known state, unconfigured defaults, masked independent credentials, explicit rollback, DHCP/advanced preservation',flush=True)
  if not a.only or 'basic-lan' in a.only:
   p=reset('basic-lan');assert p.get_by_role('switch',name='DHCPv6 地址分配').get_attribute('aria-checked')=='true';assert not p.get_by_role('switch',name='IPv6 RA 路由公告').count()
   assert '::1234' in p.locator('article.pg-basic-lease').inner_text();p.locator('article.pg-basic-lease').get_by_role('button',name='编辑',exact=True).click()
   assert field(p,'IPv6 固定后缀').input_value()=='::1234' and field(p,'设备名称').is_disabled() and field(p,'MAC').is_disabled()
   field(p.locator('.modal'),'IPv4').fill('192.0.2.11');button(p,'预览并应用').click();assert not writes();p.locator('.modal [data-option=ip]').wait_for(timeout=6000);review(p)
   changed=[x[2].get('values',{}) for x in calls if x[0]=='uci' and x[1]=='set' and x[2].get('section')=='host1'];assert changed==[{'ip':'192.0.2.11'}],changed
   p.close();p=reset('basic-lan')
   p.get_by_role('switch',name='DHCPv6 地址分配').click();button(p,'预览并应用网络设置').click();assert not writes();p.locator('.modal [data-option=dhcpv6]').wait_for();assert 'DHCPv6' in p.locator('.modal').inner_text();button(p,'取消').click();p.close()
   p=reset('basic-lan');assert 'IPv6 上游前缀委派' not in p.locator('#view').inner_text();field(p,'IPv6 ULA 前缀').fill('fd12:3456:789a::1/48');button(p,'预览并应用网络设置').click();assert not writes() and not button(p,'确认并应用').count();field(p,'IPv6 ULA 前缀').fill('fd12:3456:789a::/48');field(p,'IPv6 后缀').fill('::42');field(p,'IPv6 管理地址').fill('fd12:3456:789a::abcd/64');p.get_by_role('switch',name='IPv6 SLAAC 自动地址').click();p.get_by_role('switch',name='强制启用 DHCP').click();button(p,'预览并应用网络设置').click();assert not writes();review(p);assert any(c[0]=='uci' and c[1]=='set' and c[2].get('section')=='globals' and c[2].get('values',{}).get('ula_prefix')=='fd12:3456:789a::/48' for c in calls);assert any(c[0]=='uci' and c[1]=='set' and c[2].get('values',{}).get('ip6ifaceid')=='::42' for c in calls);assert any(c[0]=='uci' and c[1]=='set' and c[2].get('values',{}).get('ra_slaac')=='0' for c in calls);assert not any(c[0]=='uci' and c[1]=='set' and c[2].get('section')=='wan6' for c in calls);p.close();print('PASS native LAN IPv6 management, ULA, SLAAC and force DHCP writes; hidden PD untouched',flush=True)
  if not a.only or 'basic-dns' in a.only:
   vendors={'阿里云 · AliDNS':(['223.5.5.5','223.6.6.6'],['2400:3200::1','2400:3200:baba::1']),'腾讯云 · DNSPod':(['119.29.29.29'],['2402:4e00::','2402:4e00:1::']),'114 DNS':(['114.114.114.114','114.114.115.115'],[]),'Cloudflare · 1.1.1.1':(['1.1.1.1','1.0.0.1'],['2606:4700:4700::1111','2606:4700:4700::1001'])}
   for mode,v6_active in ((None,True),('off',False),('off-auto',False),('custom',False),('ppp-auto',True),('ppp-negotiation',False)):
    p=reset('basic-dns',dns_wan=mode)
    assert p.locator('.dns-preset-button').count()==4
    assert p.locator('.dns-preset-button > span').all_text_contents()==list(vendors)
    assert p.locator('.dns-preset-button > svg').count()==4
    assert p.locator('.dns-preset-button > svg').evaluate_all("nodes=>nodes.every(n=>n.namespaceURI==='http://www.w3.org/2000/svg'&&n.getAttribute('fill')==='currentColor'&&n.getAttribute('aria-hidden')==='true'&&n.getAttribute('focusable')==='false'&&n.getBBox().width>0&&n.getBBox().height>0&&[...n.children].every(c=>['path','rect'].includes(c.localName)&&[...c.attributes].every(a=>['d','x','y','width','height','transform'].includes(a.name))))")
    assert p.locator('.dns-preset-button > svg').evaluate_all("nodes=>new Set(nodes.map(n=>getComputedStyle(n).fill)).size===1")
    if mode is None and a.screenshots:
     a.screenshots.mkdir(parents=True,exist_ok=True);p.screenshot(path=str(a.screenshots/'dns-provider-logos-desktop.png'),full_page=True)
     p.set_viewport_size({'width':390,'height':844})
     assert p.locator('.dns-preset-button').evaluate_all("nodes=>nodes.every(n=>n.getBoundingClientRect().right<=innerWidth&&n.getBoundingClientRect().left>=0)")
     p.screenshot(path=str(a.screenshots/'dns-provider-logos-mobile.png'),full_page=True)
     p.set_viewport_size({'width':1440,'height':1000})
    expected=[]
    for name,(v4,v6) in vendors.items():
     button(p,name).click();button(p,name).click();expected+=v4+(v6 if v6_active else [])
    for addr in expected:assert p.locator('.dns-pills').get_by_text(addr,exact=True).count()==1,(mode,addr)
    for name,(v4,v6) in vendors.items():
     if not v6_active:
      for addr in v6:assert not p.locator('.dns-pills').get_by_text(addr,exact=True).count(),(mode,addr)
    assert not writes()
    if mode is None:
     button(p,'预览迁移至 SmartDNS').click();review(p)
     actual=[c[2]['values']['ip'] for c in writes() if c[0]=='uci' and c[1]=='add' and c[2].get('type')=='ponwrt-upstream']
     assert sorted(actual)==sorted(expected),actual
     assert not [c for c in writes() if c[2].get('config') in ('network','dae')]
    p.close()
   p=reset('basic-dns',dns_wan='off')
   for i in range(40,70):
    if p.locator('.dns-pill').filter(has_text='手动').count()>=15:break
    p.locator('.dns-inputline input').fill('203.0.113.'+str(i));button(p,'添加地址').click()
   before=p.locator('.dns-pills .dns-pill strong').all_text_contents();assert p.locator('.dns-pill').filter(has_text='手动').count()==15,before
   button(p,'Cloudflare · 1.1.1.1').click();assert p.locator('.dns-pills .dns-pill strong').all_text_contents()==before and not writes();p.close()
   p=reset('basic-dns',readonly=True);assert p.locator('.dns-preset-button:disabled').count()==4 and not writes();p.close()
   print('PASS official DNS provider presets: sanitized monochrome SVG geometry, single labels, mobile, WAN IPv6 on/off/custom/PPP auto, 114 IPv4-only, Cloudflare, dedupe, atomic capacity, readonly, exact native UCI writes',flush=True)
   p=reset('basic-dns');p.get_by_role('button',name='阿里云 · AliDNS').click();assert p.locator('.dns-pills').get_by_text('223.5.5.5',exact=True).count()==1
   p.get_by_role('button',name='移除 223.6.6.6').click();assert not p.get_by_text('223.6.6.6',exact=True).count()
   p.locator('.dns-inputline input').fill('2001:db8::55');button(p,'添加地址').click();assert p.get_by_text('2001:db8::55',exact=True).count()==1
   p.get_by_role('switch',name='IPv4 / IPv6 双栈择优').click();button(p,'添加规则').click();p.locator('.modal input').nth(0).fill('local.example');p.locator('.modal input').nth(1).fill('192.0.2.42');p.locator('.modal').get_by_role('button',name='添加规则',exact=True).click();assert p.get_by_text('local.example',exact=True).count()==1
   button(p,'添加规则').click();p.locator('.modal select').select_option('forward');p.locator('.modal input').nth(0).fill('corp.example');p.locator('.modal input').nth(1).fill('2001:db8::53#5353');p.locator('.modal').get_by_role('button',name='添加规则',exact=True).click()
   p.get_by_role('switch',name='启用规则 corp.example').click();p.get_by_role('switch',name='忽略 /etc/hosts').click();assert not writes()
   button(p,'预览迁移至 SmartDNS').click();review(p)
   assert any(c[0]=='uci' and c[1]=='set' and c[2].get('config')=='dhcp' and c[2].get('values',{}).get('server')==['127.0.0.1#6053'] and c[2]['values']['nohosts']=='1' and c[2]['values']['address']==['/local.example/192.0.2.42'] for c in calls)
   assert any(c[0]=='uci' and c[1]=='set' and c[2].get('config')=='smartdns' and c[2].get('values',{}).get('enabled')=='1' for c in calls)
   assert any(c[0]=='uci' and c[1]=='add' and c[2].get('type')=='ponwrt-rule' and c[2].get('values',{}).get('enabled')=='0' for c in calls)
   assert not [c for c in writes() if c[2].get('config') in ('network','dae')];p.close()
   p=reset('basic-dns',smart_running=True,legacy_supported=True)
   assert p.get_by_text('192.0.2.54#5354',exact=True).count()==1 and p.get_by_text('corp.example',exact=True).count()==1
   button(p,'预览迁移至 SmartDNS').click();review(p)
   assert any(c[1]=='add' and c[2].get('type')=='ponwrt-upstream' and c[2].get('values',{}).get('port')=='5354' for c in calls)
   assert any(c[1]=='add' and c[2].get('type')=='ponwrt-rule' and c[2].get('values',{}).get('target')=='192.0.2.53#5353' for c in calls);p.close()
   p=reset('basic-dns',smart_running=True,legacy_local_dns=True)
   assert p.get_by_text('现有配置可安全迁移',exact=True).is_visible()
   assert p.get_by_text('192.0.2.56',exact=True).count()==1
   assert p.locator('.dns-rule').count()==3 and p.get_by_role('switch',name='启用规则 nas.example').is_enabled()
   assert not writes();p.screenshot(path=str(a.screenshots/'dns-real-shape-migration.png'),full_page=True) if a.screenshots else None
   button(p,'预览迁移至 SmartDNS').click();review(p)
   assert any(c[1]=='set' and c[2].get('config')=='dhcp' and c[2]['values'].get('server')==['/desk.example/','/nas.example/','/cam.example/','127.0.0.1#6053'] for c in calls)
   assert fixture['config']['dhcp']['dnsmasq']['address']==['/desk.example/192.0.2.41','/nas.example/192.0.2.42','/cam.example/192.0.2.43']
   assert len([c for c in calls if c[1]=='add' and c[2].get('type')=='ponwrt-rule' and c[2].get('values',{}).get('local_scope')])==3
   p.close()
   p=reset('basic-dns',smart_running=True,managed_dns=True,managed_local_dns=True)
   assert p.get_by_text('127.0.0.1:6053',exact=True).count()==1
   assert p.get_by_role('switch',name='启用规则 only.example').is_enabled()
   p.get_by_role('switch',name='启用规则 local.example').click();button(p,'预览并应用').click();review(p)
   assert any(c[1]=='set' and c[2].get('config')=='dhcp' and c[2].get('values',{}).get('server')==['/only.example/','127.0.0.1#6053'] and c[2]['values'].get('address')==['/kept.example/192.0.2.44'] for c in calls)
   assert any(c[1]=='add' and c[2].get('type')=='ponwrt-rule' and c[2].get('values',{}).get('enabled')=='0' and c[2]['values']['local_scope']=='/local.example/' for c in calls);p.close()
   p=reset('basic-dns',smart_running=True,managed_dns=True);assert p.get_by_text('127.0.0.1:6053',exact=True).count()==1
   assert p.get_by_role('switch',name='启用规则 local.example').get_attribute('aria-checked')=='true'
   p.get_by_role('switch',name='启用规则 local.example').click();button(p,'预览并应用').click();review(p)
   assert any(c[1]=='set' and c[2].get('config')=='dhcp' and c[2].get('values',{}).get('address')==['/kept.example/192.0.2.44'] for c in calls);p.close()
   p=reset('basic-dns',smart_running=True,managed_dns=True,factory_dns=True)
   assert p.locator('.dns-pills').get_by_text('119.29.29.29',exact=True).count()==1 and p.locator('.dns-pills').get_by_text('114.114.114.114',exact=True).count()==1
   assert not p.locator('.dns-pills').get_by_text('223.5.5.5',exact=True).count()
   p.get_by_role('button',name='移除 114.114.114.114').click();p.get_by_role('switch',name='启用规则 taobao.com').click();button(p,'预览并应用').click();review(p)
   assert not any(c[1]=='add' and c[2].get('type')=='ponwrt-upstream' and c[2].get('values',{}).get('ip')=='114.114.114.114' for c in calls)
   assert any(c[1]=='add' and c[2].get('type')=='ponwrt-rule' and c[2].get('values',{}).get('domain')=='taobao.com' and c[2]['values']['enabled']=='0' for c in calls);p.close()
   if a.screenshots:
    for width in (1440,390):
     for tone in ('true','false'):
      p=reset('basic-dns',smart_running=True,managed_dns=True,factory_dns=True,width=width)
      p.evaluate('(tone)=>document.documentElement.dataset.darkmode=tone',tone);assert p.evaluate('document.documentElement.scrollWidth <= innerWidth + 2')
      p.screenshot(path=str(a.screenshots/('dns-managed-'+str(width)+'-'+tone+'.png')),full_page=True);p.close()
   for opts in ({'smart_running':True,'custom_dns':True},{'smart_running':True,'dae_running':True},{'smart_running':True,'dae_enabled':True},{'smart_absent':True}):
    p=reset('basic-dns',**opts);assert p.get_by_text('保留现有配置',exact=True).count();assert not button(p,'预览迁移至 SmartDNS').count() and not writes()
    assert p.get_by_text('上游 DNS',exact=True).is_visible() and p.get_by_text('自定义域名解析',exact=True).is_visible()
    assert p.get_by_role('switch',name='忽略 /etc/hosts').is_enabled()
    if opts.get('custom_dns'):
     p.get_by_role('switch',name='忽略 /etc/hosts').click();button(p,'仅应用安全设置').click();review(p)
     assert any(c[1]=='set' and c[2].get('config')=='dhcp' and c[2]['values']=={'nohosts':'1'} for c in calls)
     assert all(c[2].get('config')=='dhcp' for c in writes() if c[1] in ('set','add','delete'))
     assert fixture['config']['dhcp']['dnsmasq']['server']==['/corp.example/192.0.2.53','127.0.0.1#5335','192.0.2.54']
    p.close()
   print('PASS managed DNS pills, provider presets, IPv6 manual, slide switches, address/forward modal, scoped UCI, complex/DAE preservation',flush=True)
  if not a.only or 'basic-firewall' in a.only:
   p=reset('basic-firewall');field(p,'默认转发','select').select_option('DROP');p.get_by_role('switch',name='丢弃无效数据包').click();field(p,'流量卸载','select').select_option('2');button(p,'预览防火墙通用设置').click();assert not writes();review(p);assert any(c[0]=='uci' and c[1]=='set' and c[2].get('values',{}).get('forward')=='DROP' and c[2].get('values',{}).get('flow_offloading_hw')=='1' for c in calls);p.close();print('PASS real firewall defaults and hardware offload changes',flush=True)
  if not a.only or 'basic-firewall' in a.only:
   p=reset('basic-firewall');assert p.get_by_role('switch',name='启用 IPv4 DMZ').get_attribute('aria-checked')=='false';p.get_by_role('switch',name='启用 IPv4 DMZ').click();field(p,'DMZ 主机 IPv4').fill('192.0.2.1');button(p,'预览 DMZ 更改').click();assert not writes();field(p,'DMZ 主机 IPv4').fill('192.0.2.20');button(p,'预览 DMZ 更改').click();p.locator('.modal').wait_for();button(p,'确认并应用').click();assert not writes();p.locator('.modal input[type=checkbox]').nth(0).check();button(p,'确认并应用').click();assert not writes();p.locator('.modal input[type=checkbox]').nth(1).check();button(p,'确认并应用').click()
   for _ in range(200):
    created=[c for c in calls if c[0]=='uci' and c[1]=='add' and c[2].get('type')=='redirect' and c[2].get('name','').startswith('pw_dmz_')]
    if len(created)==7:break
    p.wait_for_timeout(100)
   assert len(created)==7,created
   for c in created:
    v=c[2]['values'];assert v['family']=='ipv4' and v['src']=='wan' and v['dest']=='lan' and v['dest_ip']=='192.0.2.20' and v['reflection']=='0' and 'dest_port' not in v
    lo,hi=[int(x) for x in (v['src_dport'].split('-') if '-' in v['src_dport'] else [v['src_dport'],v['src_dport']])];assert not any(lo<=x<=hi for x in (22,80,443,2222,8081,8443))
   assert not [c for c in writes() if c[0]=='uci' and c[1] in ('set','delete')];p.close()
   p=reset('basic-firewall',dmz_active=True);assert button(p,'添加端口映射').is_disabled();p.get_by_role('switch',name='启用 IPv4 DMZ').click();button(p,'预览 DMZ 更改').click();review(p);p.wait_for_timeout(500);assert all(c[2].get('section','').startswith('pw_dmz_') for c in writes() if c[0]=='uci' and c[1]=='delete');assert any(c[0]=='uci' and c[1]=='delete' for c in writes());p.close()
   for options in ({'dmz_conflict':True},{'dmz_complex':True},{'dae_running':True}):
    p=reset('basic-firewall',**options);assert p.get_by_role('switch',name='启用 IPv4 DMZ').is_disabled();assert not writes();p.close()
   p=reset('basic-firewall');p.get_by_text('系统与专业规则（只读）',exact=False).click();sysrule=p.locator('article.pg-basic-rule').filter(has_text='Fixture rule');assert sysrule.count()==1 and not sysrule.get_by_role('button').count();button(p,'新增自定义规则').click();field(p,'规则名称').fill('Fixture custom block');field(p,'地址族','select').select_option('ipv6');field(p,'来源地址 / CIDR').fill('2001:db8::/64');field(p,'目标端口（可空）').fill('80-90');field(p,'动作','select').select_option('DROP');button(p,'预览并应用').click();assert not writes();review(p);assert any(c[0]=='uci' and c[1]=='add' and c[2].get('type')=='rule' and c[2].get('name')=='pw_rule_1' and c[2].get('values',{}).get('family')=='ipv6' and c[2].get('values',{}).get('target')=='DROP' for c in calls);p.close()
   p=reset('basic-firewall',own_rule=True);rule=p.locator('article.pg-basic-rule').filter(has_text='Fixture user rule');rule.get_by_role('switch',name='启用规则：Fixture user rule').click();review(p);assert any(c[0]=='uci' and c[1]=='set' and c[2].get('section')=='pw_rule_1' and c[2].get('values',{}).get('enabled')=='0' for c in calls);p.close()
   p=reset('basic-firewall',own_rule=True);rule=p.locator('article.pg-basic-rule').filter(has_text='Fixture user rule');rule.get_by_role('button',name='删除',exact=True).click();review(p);assert any(c[0]=='uci' and c[1]=='delete' and c[2].get('section')=='pw_rule_1' for c in calls);p.close();print('PASS native IPv4 DMZ dual consent/priority/reserved ports/disable/complex conflict, managed custom rules and protected system rules',flush=True)
  for kind in [k for k in ['basic-wan','basic-lan','basic-dns','basic-firewall'] if not a.only or k in a.only]:
   p=reset(kind,readonly=True,width=390);p.wait_for_timeout(500);assert not writes();assert p.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'),(kind,'mobile overflow');
   if kind=='basic-wan':assert button(p,'预览更改').is_disabled()
   if kind=='basic-lan':assert button(p,'添加固定地址').is_disabled()
   if kind=='basic-dns':assert not button(p,'预览迁移至 SmartDNS').count()
   if kind=='basic-firewall':assert button(p,'添加端口映射').is_disabled()
   if a.screenshots:p.screenshot(path=str(a.screenshots/(kind+'-mobile-readonly.png')),full_page=True)
   p.close()
  print('PASS mobile 390px four Basic routes, no overflow/read-only mutation',flush=True);browser.close()
if __name__=='__main__':main()
