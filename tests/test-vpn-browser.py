#!/usr/bin/env python3
"""Exercise the actual native LuCI loader, menu route, config transaction, and QR.
Reuse the existing complete Graphite service browser harness; only emulate
native WireGuard RPC and exact rpcd UCI delta/confirmation. No network changes.
"""
from pathlib import Path
import sys

base=Path(__file__).with_name('test-basic-services-browser.py')
src=base.read_text()
def replace(a,b):
 global src
 assert src.count(a)==1, 'service fixture changed: '+a[:80]
 src=src.replace(a,b,1)
replace("def default_game_matrix():", """ROUTES['vpn']=('admin/ponwrt/basic/services/remote-access/vpn','ponwrt/basic/services/vpn')
import base64
def vpn_key(n):return base64.b64encode(bytes([n])*32).decode()
def default_game_matrix():""")
replace("  elif obj=='ponwrt.geodata' and method=='status':", """  elif obj=='luci.wireguard':
   if method=='getWgInstances':
    interface=CONFIG['network'].get('pw_vpn')
    d={}
    if interface and interface.get('disabled')!='1' and not fixture.get('vpn_verify_fail'):
     rows=[v for v in CONFIG['network'].values() if v['.type']=='wireguard_pw_vpn' and v.get('disabled')!='1']
     d={'pw_vpn':{'public_key':interface['ponwrt_public_key'],'listen_port':interface.get('listen_port','51820'),'private_key':vpn_key(1),'peers':[{'public_key':v['public_key'],'latest_handshake':str(int(time.time())-10),'transfer_rx':'1024','transfer_tx':'2048'} for v in rows]}}
   else:
    assert not fixture['readonly'],method
    if method=='generateKeyPair':
     n=fixture.setdefault('vpn_key_counter',0);fixture['vpn_key_counter']=n+1
     d={'keys':{'priv':vpn_key(1+2*n),'pub':vpn_key(2+2*n)}}
    elif method=='generatePsk':d={'psk':vpn_key(9)}
    elif method=='getPublicAndPrivateKeyFromPrivate':
     priv=args['privkey'];n=base64.b64decode(priv)[0]
     d={'keys':{'priv':priv,'pub':vpn_key(n+1)}}
    else:assert False,method
  elif obj=='ponwrt.geodata' and method=='status':""")
replace("    assert sid;CONFIG[cf][sid]=sec(args['type'],sid,len(CONFIG[cf]));delta.append(['set',sid,args['type']]);d={'section':sid}", """    if fixture['kind']=='vpn' and not sid:
     sid='cfgvpn'+str(len(CONFIG[cf]));CONFIG[cf][sid]=sec(args['type'],sid,len(CONFIG[cf]));CONFIG[cf][sid]['.anonymous']=True;delta.append(['add',sid,args['type']]);d={'section':sid}
    else:
     assert sid;CONFIG[cf][sid]=sec(args['type'],sid,len(CONFIG[cf]));delta.append(['set',sid,args['type']]);d={'section':sid}""")
replace("   CONFIG[cf][sid].update(vals);delta.extend([['set',sid,k,v] for k,v in vals.items()])", """   if fixture['kind']=='vpn':
    for k,v in vals.items():
     old=CONFIG[cf][sid].get(k)
     if old==v:continue
     if isinstance(v,list):
      if k in CONFIG[cf][sid]:delta.append(['remove',sid,k])
      delta.extend(['list-add',sid,k,x] for x in v)
     elif v=='' or v is None:
      if k in CONFIG[cf][sid]:delta.append(['remove',sid,k])
      CONFIG[cf][sid].pop(k,None);continue
     else:delta.append(['set',sid,k,v])
     CONFIG[cf][sid][k]=v
   else:
    CONFIG[cf][sid].update(vals);delta.extend([['set',sid,k,v] for k,v in vals.items()])""")
replace("  elif obj=='uci' and method=='order':pass", """  elif obj=='uci' and method=='delete' and fixture['kind']=='vpn':
   cf=args['config'];sid=args['section'];delta=fixture['delta'].setdefault(cf,[])
   if args.get('options'):
    for k in args['options']:
     if k in CONFIG[cf][sid]:CONFIG[cf][sid].pop(k);delta.append(['remove',sid,k])
   else:
    CONFIG[cf].pop(sid);delta.append(['remove',sid])
  elif obj=='uci' and method=='order':pass""")
replace("  if a.gameblock_catalog_only:", """  if a.only==['vpn']:
   url='http://ponwrt.test/cgi-bin/luci/'+ROUTES['vpn'][0]
   errors=[]
   def openvpn(readonly=False):
    fixture.update(kind='vpn',readonly=readonly,pro=False,delta={});calls.clear()
    p=ctx.new_page();p.on('pageerror',lambda e:errors.append(str(e)));p.goto(url)
    p.locator('#view .pg-vpn').wait_for(timeout=20000)
    return p
   def writecalls():
    return [x[:2] for x in calls if x[0]=='uci' and x[1] in ('add','set','delete') or x[0]=='native-ui']
   def preview(p):
    m=p.locator('.modal:visible')
    m.get_by_role('button',name='确认并应用').wait_for()
    t=m.inner_text()
    for n in (1,3,9):assert vpn_key(n) not in t, 'secret preview leak'
    return m
   def apply(p):
    m=preview(p);m.locator('input[type=checkbox]').check()
    m.get_by_role('button',name='确认并应用').click()
    deadline=time.monotonic()+25
    while time.monotonic()<deadline and not any(c[:2]==('native-ui','confirm') for c in calls):p.wait_for_timeout(100)
    assert any(c[:2]==('native-ui','confirm') for c in calls),str(writecalls())
   p=openvpn()
   assert p.locator('.pg-home-metrics .pg-metric-tile').count()==4
   assert p.get_by_role('switch',name='启用 VPN').get_attribute('aria-checked')=='false'
   assert p.get_by_role('switch',name='允许访问家庭局域网').get_attribute('aria-checked')=='true'
   assert p.get_by_role('button',name='添加设备').is_disabled()
   assert not any(x[0]=='luci.wireguard' and x[1]!='getWgInstances' for x in calls) and not writecalls()
   p.wait_for_function("document.querySelector('.pg-vpn link[href*=vpn]')?.sheet!=null")
   boxes=p.locator('.pg-vpn-grid > .pg-basic-card').evaluate_all("els=>els.slice(0,2).map(e=>{const q=e.getBoundingClientRect();return {top:q.top,bottom:q.bottom,height:q.height}})")
   assert abs(boxes[0]['top']-boxes[1]['top'])<=1 and abs(boxes[0]['bottom']-boxes[1]['bottom'])<=1,boxes
   p.screenshot(path=a.screens/'vpn-first-1440.png',full_page=True)
   p.set_viewport_size({'width':390,'height':900});p.wait_for_timeout(150)
   assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
   p.screenshot(path=a.screens/'vpn-first-390.png',full_page=True)
   p.set_viewport_size({'width':1440,'height':1000})
   p.get_by_label('连接地址',exact=True).fill('example.test')
   p.get_by_role('switch',name='启用 VPN').click()
   p.get_by_role('button',name='创建 VPN').click()
   m=preview(p);assert 'WAN UDP' in m.inner_text() and not writecalls()
   apply(p);assert CONFIG['network']['pw_vpn']['disabled']=='0'
   assert CONFIG['firewall']['pw_vpn_input']['enabled']=='1'
   p.close()
   p=openvpn();assert p.get_by_role('button',name='添加设备').is_enabled()
   p.get_by_role('button',name='添加设备').click()
   p.locator('.modal').get_by_label('设备名称',exact=True).fill('iPhone')
   p.locator('.modal').get_by_label('保持连接（秒）',exact=True).fill('0')
   p.locator('.modal').get_by_role('switch',name='使用额外预共享密钥').click()
   p.locator('.modal').get_by_role('button',name='预览配置').click()
   m=preview(p);assert 'WAN UDP' not in m.inner_text() and not writecalls()
   apply(p);row=next(v for v in CONFIG['network'].values() if v['.type']=='wireguard_pw_vpn')
   assert row['persistent_keepalive']=='0' and row['preshared_key']==vpn_key(9)
   p.close()
   p=openvpn();p.get_by_text('iPhone',exact=True).wait_for()
   assert '近期连接' in p.locator('.pg-vpn-peer-list').inner_text()
   assert vpn_key(1) not in p.locator('#view').inner_text() and vpn_key(3) not in p.locator('#view').inner_text()
   p.screenshot(path=a.screens/'vpn-connected-1440.png',full_page=True)
   p.get_by_role('button',name='连接配置').click()
   assert p.locator('.modal .pg-vpn-secret').count()==0
   p.locator('.modal').get_by_role('button',name='显示配置和二维码').click()
   t=p.locator('.modal .pg-vpn-secret');t.wait_for()
   key=t.input_value();assert 'PrivateKey = '+vpn_key(3) in key and vpn_key(1) not in key
   assert 'AllowedIPs = 10.66.66.0/24, 10.0.0.0/24' in key and 'PersistentKeepalive = 0' in key
   assert p.locator('.modal .pg-vpn-qr svg').count()==1
   p.locator('.modal').get_by_role('button',name='关闭').click()
   assert p.locator('.pg-vpn-secret:visible').count()==0 and not writecalls()
   p.close()
   # Read-only with a real configured peer: no key actions or mutation.
   p=openvpn(True);assert p.get_by_role('button',name='连接配置').is_disabled()
   assert p.get_by_role('button',name='添加设备').is_disabled()
   assert p.get_by_role('switch',name='启用 VPN').is_disabled()
   assert not any(x[0]=='luci.wireguard' and x[1]!='getWgInstances' for x in calls) and not writecalls()
   p.close()
   # Deleting all owned rows leaves other router config exactly intact.
   p=openvpn();p.get_by_role('button',name='删除 VPN').click()
   p.locator('.modal').get_by_role('button',name='删除并预览').click();apply(p)
   p.close()
   assert CONFIG['network']==original['network'] and CONFIG['firewall']==original['firewall']
   p=openvpn();p.get_by_role('button',name='导入已有配置').click()
   p.locator('.modal').get_by_label('VPN 名称',exact=True).fill('远端 VPN')
   p.locator('.modal').get_by_label('配置内容',exact=True).fill('[Interface]\\nPrivateKey = '+vpn_key(1)+'\\nAddress = 10.71.0.2/24\\n[Peer]\\nPublicKey = '+vpn_key(4)+'\\nEndpoint = example.test:51820\\nAllowedIPs = 10.71.0.0/24, 192.168.70.0/24\\n')
   p.locator('.modal').get_by_role('button',name='预览导入').click()
   m=preview(p);assert not writecalls();apply(p)
   assert CONFIG['network']['pw_vpn']['disabled']=='1' and 'pw_vpn_input' not in CONFIG['firewall']
   p.close()
   p=openvpn();assert p.get_by_text('已导入 VPN · WireGuard',exact=True).is_visible()
   assert p.get_by_role('switch',name='启用 VPN').get_attribute('aria-checked')=='false'
   assert not errors,errors
   print('PASS actual LuCI VPN route, screenshots 1440/390, native rollback+confirm create/peer/delete/import, no secrets in read-only/preview, explicit native QR and split route')
   browser.close();return
  if a.gameblock_catalog_only:""")
import linecache
fixture_name=str(base)+':vpn'
linecache.cache[fixture_name]=(len(src),None,src.splitlines(True),fixture_name)
exec(compile(src,fixture_name,'exec'),{'__name__':'__main__','__file__':str(base)})
