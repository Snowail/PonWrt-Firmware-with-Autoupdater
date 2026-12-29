#!/usr/bin/env python3
"""Real Chromium + pinned native LuCI DOM implementation, mock only RPC values/scheduler/mode shell.
No session on the live router, no public or private network connections.
"""
from pathlib import Path
from playwright.sync_api import sync_playwright
import argparse,json
ROOT=Path(__file__).resolve().parents[1];RES=ROOT/'overlay/www/luci-static/resources'
BOOT="""async()=>{
const V=SOURCE;
const extend={extend:v=>v};
const create=(...args)=>LuCI.prototype.dom.create(...args);
window._calls=[];window._mockError=false;window._cut=false;window._tick=null;
const noop=()=>{};
const svc={declare:s=>(...args)=>{
  _calls.push([s.object,s.method,args]);
  if(s.method==='getHostHints')return Promise.resolve({'AA:BB:CC:DD:EE:FF':{name:'<img src=x onerror=window._pwn=1>',ipaddrs:['192.168.1.5']}});
  if(_mockError)return Promise.reject(new Error('denied'));
  const [start,offset,limit,fam,proto,state,query,dev]=args;
  const count=fam==='ipv6'?0:(proto||state||query||dev?3:61);
  const a=Array.from({length:Math.max(0,Math.min(limit,count-offset))},(_,i)=>({family:'ipv4',proto:6,protocol:'TCP',state:'ESTABLISHED',status:'ASSURED',
    offload:i===0?'HW_OFFLOAD':null,timeout:75,original:{src:'192.168.1.5',sport:40000+offset+i,dst:'198.51.100.3',dport:443},reply:{src:'198.51.100.3',sport:443,dst:'203.0.113.7',dport:44000},snat:true,dnat:false}));
  return Promise.resolve({ok:true,ts:1798400000,totals:{total:61,ipv4:61,ipv6:0,hw:1,sw:0,protocols:[{id:6,name:'TCP',count:61}],states:{ESTABLISHED:61}},rows:a,matched:count,partial:_cut&&!start,nextStart:_cut&&!start?61:undefined,kernelCount:130,start,scanned:61});
}};
const modal={showModal:(title,els)=>{document.querySelector('#dlg').replaceChildren(...els);document.querySelector('#dlg').showModal();},hideModal:()=>document.querySelector('#dlg').close()};
const pg={isPro:()=>true,header:(t,d,a)=>create('header',{},[create('h2',{},t),create('p',{},d),...a]),card:(t,d,c)=>create('section',{},[create('h3',{},t),...c])};
const icons={node:()=>create('span',{'aria-hidden':'true'},'·')};
const pc=new Function('view','rpc','ui','poll','E','L','pgPage','pgIcons',V)(extend,svc,modal,{add:(f,n)=>{window._tick=f;window._period=n;f();},remove:()=>{window._removed=true;}},create,{resource:p=>'/r/'+p,env:{resource_version:'fixture'}},pg,icons);
const page=pc.render(await pc.load());document.querySelector('#view').replaceChildren(page);
}"""
def main():
 p=argparse.ArgumentParser(__doc__);p.add_argument('--rootfs',required=True,type=Path);p.add_argument('--chromium',default='/usr/bin/chromium');a=p.parse_args()
 native=a.rootfs/'www/luci-static';assets={'/luci.js':(native/'resources/luci.js').read_text(),'/bootstrap.css':(native/'bootstrap/cascade.css').read_text(),'/r/ponwrt/connections.css':(RES/'ponwrt/connections.css').read_text()}
 view=(RES/'view/ponwrt/connections.js').read_text()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  page=browser.new_page(viewport={'width':1440,'height':900})
  page.set_default_timeout(6000);err=[];urls=[];page.on('pageerror',lambda e:err.append(str(e)))
  def route(r):
   from urllib.parse import urlsplit
   u=urlsplit(r.request.url);urls.append(r.request.url)
   if u.hostname!='ponwrt.test':return r.abort()
   if u.path=='/':return r.fulfill(content_type='text/html; charset=utf-8',body='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/bootstrap.css"><script src="/luci.js"></script><style>body{margin:0}.pcn-page{padding:.8rem}</style><main id="view"></main><dialog id="dlg"></dialog></html>')
   if u.path in assets:return r.fulfill(content_type=('text/javascript' if u.path.endswith('.js') else 'text/css')+'; charset=utf-8',body=assets[u.path])
   return r.fulfill(status=404,body='')
  page.route('**/*',route);page.goto('http://ponwrt.test/');page.evaluate(BOOT.replace('SOURCE',json.dumps(view)))
  assert page.locator('.pcn-table tbody tr').count()==25 and '匹配 61 条' in page.locator('.pcn-pageinfo').inner_text()
  assert not page.evaluate('window._removed') and page.evaluate('window._period')==5 and page.locator('button:has-text("下一段连接")').is_hidden()
  page.get_by_role('button',name='下一页',exact=True).click();assert '26–50' in page.locator('.pcn-pageinfo').inner_text()
  page.get_by_role('button',name='详情',exact=True).first.click();assert page.locator('dialog').is_visible() and 'HW_OFFLOAD' in page.locator('dialog').inner_text()
  assert '<img' in page.locator('dialog').inner_text() and not page.evaluate('window._pwn') and page.locator('img').count()==0
  page.get_by_role('button',name='关闭',exact=True).click();page.get_by_label('本地设备',exact=True).select_option(index=1)
  assert page.evaluate('window._calls.at(-1)[2][7]')=='192.168.1.5'
  page.get_by_label('地址族',exact=True).select_option('ipv6');assert '没有符合' in page.locator('.pcn-empty').inner_text()
  query=page.get_by_label('地址或端口',exact=True);query.fill('99999');n=page.evaluate('window._calls.length')
  page.get_by_role('button',name='筛选',exact=True).click();assert page.evaluate('window._calls.length')==n and '65535' in page.locator('.pcn-error').inner_text()
  page.get_by_role('button',name='重置',exact=True).click();query.fill('443');query.press('Enter');assert page.evaluate('window._calls.at(-1)[2][6]')=='443'
  page.get_by_role('button',name='暂停连接采样',exact=True).click();n=page.evaluate('window._calls.length')
  page.evaluate('Date.now=()=>2000000000000;window._tick()');assert n==page.evaluate('window._calls.length')
  page.get_by_role('button',name='继续连接采样',exact=True).click();assert n+1==page.evaluate('window._calls.length')
  page.evaluate('window._cut=true');page.get_by_role('button',name='立即刷新连接',exact=True).click()
  assert '60 秒' in page.locator('.pcn-status').inner_text() and '内核总计数 130' in page.locator('.pcn-breakdown').inner_text()
  page.get_by_role('button',name='下一段连接',exact=True).click();assert page.evaluate('window._calls.at(-1)[2][0]')==61
  page.get_by_role('button',name='回到表首',exact=True).click();assert page.evaluate('window._calls.at(-1)[2][0]')==0
  for width in [1440,768,360]:
   page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,page.evaluate('document.documentElement.scrollWidth'))
  page.evaluate('window._mockError=true');page.get_by_role('button',name='立即刷新连接',exact=True).click()
  assert '读取失败' in page.locator('.pcn-status').inner_text() and not page.locator('.pcn-metric').count()
  assert not err,err
  assert not any('onerror' in u or 'src=x' in u for u in urls)
  assert set(page.evaluate("window._calls.map(x=>x[1])"))=={'getHostHints','snapshot'}
  browser.close()
 print('PASS Chromium + pinned native LuCI DOM: page/next/details, MAC/IPv6/search/reset, pause, segment continuation, data errors, no XSS/writes and 360/768/1440px.')
if __name__=='__main__':main()
