#!/usr/bin/env python3
"""Retired guest controls; fresh, dormant and active upgrade profiles remain read-only."""
import argparse,json,subprocess,tempfile,runpy
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
RES=ROOT/'overlay/www/luci-static/resources'
BOOT=runpy.run_path(str(ROOT/'tests/test-terminals-browser.py'))['BOOT']
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',required=True,type=Path);p.add_argument('--chromium',required=True);a=p.parse_args()
 native=a.rootfs/'www/luci-static'
 paths={'traffic-model':'ponwrt/traffic-model.js','traffic-sampler':'ponwrt/traffic-sampler.js','icons':'ponwrt/icons.js','page':'ponwrt/page.js','controls':'ponwrt/controls.js','network-page':'ponwrt/network-page.js','config':'ponwrt/basic/config.js','firewall-model':'ponwrt/basic/firewall-model.js','terminals-model':'ponwrt/basic/terminals-model.js','topology-model':'ponwrt/basic/topology-model.js','topology-editor':'ponwrt/topology-editor.js','terminals':'view/ponwrt/terminals.js'}
 sources={k:(RES/v).read_text() for k,v in paths.items()}
 assert not (RES/'ponwrt/guest-panel.js').exists() and not (RES/'ponwrt/basic/guest-model.js').exists()
 assert (ROOT/'overlay/usr/share/ponwrt/guest-guard.nft').is_file()
 assets={'/luci.js':(native/'resources/luci.js').read_text(),'/bootstrap.css':(native/'bootstrap/cascade.css').read_text(),'/graphite.css':(RES.parent/'ponwrt/style.css').read_text(),'/r/ponwrt/network.css':(RES/'ponwrt/network.css').read_text(),'/r/ponwrt/topology.css':(RES/'ponwrt/topology.css').read_text()}
 with tempfile.TemporaryDirectory() as td:
  planfile=Path(td)/'plan.json'
  subprocess.run(['node','tests/test-guest-model.js',str(planfile)],cwd=ROOT,check=True)
  plans=json.loads(planfile.read_text())
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  for name,fixture in [('fresh',{'fresh':True}),('dormant',{'legacyPlan':plans['template']}),('active',{'legacyPlan':plans['plan'],'legacyActive':True})]:
   pg=b.new_page(viewport={'width':2048,'height':1400});pg.set_default_timeout(6000);errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
   def route(r):
    from urllib.parse import urlsplit
    u=urlsplit(r.request.url)
    if u.hostname!='terminals.test':return r.abort()
    if u.path=='/':return r.fulfill(content_type='text/html; charset=utf-8',body='<!doctype html><html lang="zh-CN" class="ponwrt-graphite"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/bootstrap.css"><link rel="stylesheet" href="/graphite.css"><script src="/luci.js"></script><style>body{margin:0}#view{padding:12px}</style><main id="view"></main><dialog id="dlg"></dialog><div id="notice"></div></html>')
    if u.path in assets:return r.fulfill(content_type=('text/javascript' if u.path.endswith('.js') else 'text/css')+'; charset=utf-8',body=assets[u.path])
    r.fulfill(status=404,body='')
   pg.route('**/*',route);pg.goto('http://terminals.test/');pg.evaluate('fixture=>{window._nextFixture=fixture}',fixture);pg.evaluate(BOOT,sources)
   pg.locator('button.pg-term-row').filter(has_text='NAS').click()
   if name=='active':
    pg.locator('button.pg-term-row').filter(has_text='02:11:22:33:44:02').click()
    assert '192.168.30.20' in pg.locator('.pg-term-detail-grid').inner_text()
   assert not pg.locator('#pg-guest-network,.pg-guest-panel').count()
   assert pg.get_by_role('heading',name='固定地址',exact=True).count()==1
   text=pg.locator('#view').inner_text()
   for obsolete in ('访客隔离','访客网络','创建访客网络','物理端口访客','未检测到专用隔离','仅互联网区域策略','null'):
    assert obsolete not in text,(name,obsolete)
   assert pg.evaluate("_beforeConfig===_currentConfig()")
   assert pg.evaluate("_calls.every(c=>c[0]!=='ponwrt.guest'&&c[1]!=='save')")
   before=json.loads(pg.evaluate('_beforeConfig'))
   if name=='fresh':
    assert not any(x['.name'].startswith('pw_guest_') for rows in before.values() for x in rows)
   else:
    assert any(x['.name']=='pw_guest_guard' and x['path']=='/usr/share/ponwrt/guest-guard.nft' for x in before['firewall'])
    assert any(x['.name']=='pw_guest_zone' and x['input']=='REJECT' and x['forward']=='REJECT' for x in before['firewall'])
    assert any(x['.name']=='pw_guest_wan' and x['dest']=='wan' for x in before['firewall'])
    ports=next(x for x in before['network'] if x['.name']=='pw_guest_bridge').get('ports',[])
    assert ports==(['lan2'] if name=='active' else [])
   assert pg.evaluate("()=>{const a=document.querySelector('.pg-graph-editor').closest('section'),b=document.querySelector('.pg-term-table').closest('section'),c=document.querySelector('.pg-term-detail-grid');return a.nextElementSibling===b&&b.nextElementSibling===c&&c.nextElementSibling===null}")
   assert not errors,errors
   pg.close()
  b.close()
 print('PASS fresh/dormant/active legacy guest browser: no controls, claims, or writes; exact old VLAN/firewall/guard preserved, topology/list/details order.')
if __name__=='__main__':main()
