#!/usr/bin/env python3
'''Actual LuCI class loader for native WireGuard public/runtime status.'''
from pathlib import Path
import argparse,json,time,urllib.parse
from playwright.sync_api import sync_playwright,expect
from graphite_shell_fixture import template_shell,complete_menu,translations
ROUTE='admin/status/wireguard';XSS='<img src=x onerror=window.pwned=1>'
PUBLIC='hQ4c5tK8aaaaaaaaaaaaaaaaaaaaaaaaaaaaanLm2z0s='
PEER1='K2r8aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaapQ1='
PEER2='Yv7XbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbqE4='
PEER3='Vn9Hccccccccccccccccccccccccccccccccccad8='
SECRET='fixture-private-key-NEVER-RENDER'
def main():
 pa=argparse.ArgumentParser()
 for key in ('rootfs','staged','shared','qemu','screens'):pa.add_argument('--'+key,type=Path,required=True)
 pa.add_argument('--chromium',required=True);pa.add_argument('--preview',action='store_true',help='render a clean representative screenshot without hostile test labels');a=pa.parse_args()
 global XSS
 if a.preview:XSS='客厅平板'
 root,stage,shared=map(Path.resolve,(a.rootfs,a.staged,a.shared));a.screens.mkdir(parents=True,exist_ok=True)
 menu=complete_menu(root,stage);trs=translations(a.qemu,root)
 state={'case':'populated','readonly':False,'calls':0};calls=[];errors=[]
 def response(m):
  if m.get('method')=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
  _,obj,method,args=m['params'];args=args or {};calls.append((obj,method,args));out={};code=0
  if obj=='uci' and method=='get':out={'values':{}}
  elif obj=='uci' and method=='changes':out={'changes':{}}
  elif obj=='session' and method=='access':out={'access':not state['readonly']}
  elif obj=='luci' and method=='getFeatures':out={}
  elif obj=='luci-rpc' and method=='getNetworkDevices':out={'wg0':{'mtu':1420}} if state['case']=='populated' else {}
  elif obj=='luci.wireguard' and method=='getWgInstances':
   state['calls']+=1;i=state['calls'];now=int(time.time())
   if state['case']=='populated':
    out={'wg0':{'name':'wg0','public_key':PUBLIC,'private_key':SECRET,'listen_port':'51820','fwmark':'off','peers':[
     {'name':'iPhone','public_key':PEER1,'preshared_key':SECRET,'endpoint':'198.51.100.23:51820','allowed_ips':['10.66.66.2/32'],'latest_handshake':str(now-14),'transfer_rx':str(50960794+i*250000),'transfer_tx':str(1887436+i*10000),'persistent_keepalive':'25'},
     {'name':'笔记本','public_key':PEER2,'endpoint':'[2001:db8::1]:51820','allowed_ips':['10.66.66.3/32','fd00::3/128'],'latest_handshake':str(now-42),'transfer_rx':str(23488102+i*123000),'transfer_tx':str(1048576+i*3000),'persistent_keepalive':'25'},
     {'name':XSS,'public_key':PEER3,'endpoint':'(none)','allowed_ips':[],'latest_handshake':'0','transfer_rx':'0','transfer_tx':'0','persistent_keepalive':'off'}]}}
   elif state['case']=='error':code=4
  elif obj=='network.interface' and method=='dump':
   out={'interface':([{'interface':'wg0','device':'wg0','l3_device':'wg0','proto':'wireguard','up':True,'uptime':8280,'ipv4-address':[{'address':'10.66.66.1','mask':24}]}] if state['case']=='populated' else [{'interface':'wg1','proto':'wireguard','up':False}] if state['case']=='offline' else [])}
  elif obj=='file' and method=='list':out={'entries':[]}
  elif obj=='file' and method=='read':out={'data':''}
  elif obj=='luci.wireguard':raise AssertionError('unexpected mutation '+method)
  elif obj=='uci' or obj=='network.interface':raise AssertionError('unexpected mutation '+method)
  return {'jsonrpc':'2.0','id':m.get('id'),'result':[code,out]}
 def html():
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+ROUTE,'documentroot':'/www','requestpath':ROUTE.split('/'),'dispatchpath':ROUTE.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':state['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
  return template_shell(shared,env,'view.ponwrt.wireguard-status','pro').replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
 def handler(req):
  u=urllib.parse.urlsplit(req.request.url);path=u.path
  if u.hostname!='ponwrt.test':return req.abort()
  if path=='/cgi-bin/luci/admin/menu':return req.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/cgi-bin/luci/'+ROUTE:return req.fulfill(content_type='text/html; charset=utf-8',body=html())
  if path=='/fixture-translations.js':return req.fulfill(content_type='text/javascript; charset=utf-8',body=trs)
  if path=='/ubus/':
   batch=json.loads(req.request.post_data);return req.fulfill(content_type='application/json',body=json.dumps([response(x) for x in batch] if isinstance(batch,list) else response(batch)))
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');f=next((d/'www'/rel for d in (stage,shared,root) if (d/'www'/rel).is_file()),None)
   if f:return req.fulfill(content_type={'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml'}.get(f.suffix,'application/octet-stream'),body=f.read_bytes())
  return req.fulfill(status=404,body='')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  for case,readonly in ([('populated',False)] if a.preview else [('populated',False),('populated',True),('empty',False),('offline',False),('error',True)]):
   state.update(case=case,readonly=readonly,calls=0);calls.clear();errors.clear()
   ctx=browser.new_context(viewport={'width':1600,'height':1000});ctx.route('**/*',handler);pg=ctx.new_page();pg.set_default_timeout(12000);pg.on('pageerror',lambda e:errors.append(str(e)))
   try:
    pg.goto('http://ponwrt.test/cgi-bin/luci/'+ROUTE);pg.locator('.pg-wg').wait_for();pg.wait_for_timeout(250)
    assert not errors,errors
    assert pg.locator('.pg-wg-metrics .pg-metric-tile').count()==4
    assert pg.locator('.pg-wg-spark').count()==2
    assert SECRET not in pg.content() and not pg.evaluate('Boolean(window.pwned)')
    if case=='populated':
     assert '1 / 1' in pg.locator('.pg-wg-metrics').inner_text() and '2 / 3' in pg.locator('.pg-wg-metrics').inner_text()
     assert '1420' in pg.locator('.pg-wg-interface-grid').inner_text()
     assert pg.locator('.pg-wg-table tbody tr').count()==3 and XSS in pg.locator('.pg-wg-table').inner_text()
     assert pg.locator('.pg-wg-table img').count()==0
     assert pg.locator('.pg-wg-table').get_by_text('fd00::3/128',exact=False).count()==1
     pg.locator('.pg-wg-table').get_by_role('button',name='详情',exact=True).first.click()
     expect(pg.locator('.modal')).to_contain_text(PEER1)
     pg.locator('.modal').get_by_role('button',name='关闭',exact=True).click()
     pg.get_by_role('button',name='重新读取',exact=True).click()
     pg.wait_for_function("document.querySelector('.pg-wg-spark .tip')!==null")
     assert pg.locator('.pg-wg-charthead strong').count()==2
     if readonly:assert pg.get_by_role('link',name='管理隧道',exact=True).count()==0
     else:assert pg.get_by_role('link',name='管理隧道',exact=True).get_attribute('href').endswith('/admin/network/network')
    elif case=='empty':expect(pg.locator('.pg-wg-emptystate')).to_contain_text('尚未配置 WireGuard 隧道')
    elif case=='offline':assert '0 / 1' in pg.locator('.pg-wg-metrics').inner_text() and '停用' in pg.locator('.pg-wg-interfaces').inner_text()
    else:expect(pg.locator('.pg-wg')).to_contain_text('读取失败')
    if a.preview:
     for _ in range(5):
      pg.wait_for_timeout(2800);pg.get_by_role('button',name='重新读取',exact=True).click()
    pg.screenshot(path=a.screens/(case+('-readonly' if readonly else '')+'-1600.png'),full_page=True)
    pg.set_viewport_size({'width':390,'height':900});pg.wait_for_timeout(200)
    assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),(case,pg.evaluate('document.documentElement.scrollWidth'))
    pg.screenshot(path=a.screens/(case+('-readonly' if readonly else '')+'-390.png'),full_page=True)
    assert not errors,errors
    assert all(c[1]=='getWgInstances' for c in calls if c[0]=='luci.wireguard')
    print('PASS WireGuard',case,'readonly' if readonly else 'write permitted',flush=True)
   except Exception:
    print('FAIL',case,readonly,errors,pg.locator('body').inner_text()[:1600],calls[-15:],flush=True);raise
   finally:ctx.close()
  browser.close()
if __name__=='__main__':main()
