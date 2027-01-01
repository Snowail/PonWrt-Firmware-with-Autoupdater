#!/usr/bin/env python3
"""Real LuCI Class/DOM and migrated native custom service entrypoints in Chromium.
Fixture RPC responses only; no router or Internet traffic. The upstream
advanced form editors retain their existing handlers and package payload tests.
"""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser()
p.add_argument('--payload',type=Path,required=True);p.add_argument('--rootfs',type=Path,required=True)
p.add_argument('--page-js',type=Path,required=True);p.add_argument('--chromium',required=True)
p.add_argument('--css',type=Path)
a=p.parse_args()
r=a.payload/'www/luci-static/resources';native=a.rootfs/'www/luci-static/resources'
names=['iptv/config','iptv/channels','network/gameblock','system/ponwrt-usb','ponwrt/wol']
src={n:(r/'view'/f'{n}.js').read_text() for n in names}
js=[(native/'luci.js').read_text(),a.page_js.read_text(),(r/'ponwrt/services.js').read_text(),src]
css=a.css.read_text() if a.css else ''
html='<!doctype html><meta charset="utf-8"><style>'+css+'</style><nav id="menu"><a href="/cgi-bin/luci/admin/network/iptv/config">IPTV</a><a href="/cgi-bin/luci/admin/network/iptv/channels">Channels</a></nav><main id="view"></main><dialog id="modal"></dialog><script src="/luci.js"></script>'
script="""([_,pageJs,serviceJs,src])=>{
 const E=(...a)=>LuCI.prototype.dom.create(...a), baseclass=LuCI.prototype.Class;
 const L={url:x=>'/cgi-bin/luci/'+x,hasViewPermission:()=>writable,resolveDefault:(p,d)=>p.catch(()=>d)};
 const Page=new Function('baseclass','icons','E','L',pageJs)(baseclass,{node:()=>E('span')},E,L), pg=new Page;
 const ServicePage=new Function('baseclass','page','E','L',serviceJs)(baseclass,pg,E,L), servicePage=new ServicePage;
 const calls=[];let writable=true;
 let networkState={state:{mode:'off'},services:{igmpproxy:false,udpxy:false},devices:[],interfaces:[]};
 const playlist={ok:true,ready:true,addr:'10.0.0.1',port:4022,rows:[{name:'频道甲',group:'组甲',channel:'udp/239.1.1.1:1234'},{name:'频道乙',group:'组乙',channel:'udp/239.1.1.2:1234'}]};
 let game={ok:true,active:false,compatible:true,preset:{profile:'Steam',mode:'update',strategy:'dns',domains:['steamcontent.com']}};
 let usb={ok:true,modems:[{device:'eth9',driver:'rndis_host',proto:'dhcp',available:true}],draft:false,apple_tools:true,usb:[]};
 const rpc={declare:({object,method})=>(...args)=>{
  calls.push([object,method,...args]);
  if(object==='ponwrt.iptv'){
   if(method==='status')return Promise.resolve(networkState);
   if(method==='preview')return Promise.resolve({ok:true,token:'testtoken',changes:['Fixture preview']});
   if(method==='apply'){networkState={...networkState,pending:{token:'testtoken',rollback_seconds:60}};return Promise.resolve({ok:true,token:'testtoken',rollback_seconds:60})}
   if(method==='rollback'||method==='confirm'){networkState={...networkState,pending:null};return Promise.resolve({ok:true})}
  }
  if(object==='ponwrt.iptv-playlist'){
   if(method==='status')return Promise.resolve(playlist);
   if(method==='subscription')return Promise.resolve({ok:true,addr:'10.0.0.1',token:'a'.repeat(64)});
   if(method==='clear'){playlist.rows=[];playlist.ready=false;return Promise.resolve(playlist)}
  }
  if(object==='ponwrt.gameblock'){
   if(method==='status')return Promise.resolve(game);
   if(method==='resume'){game={...game,active:true};return Promise.resolve({ok:true})}
   if(method==='rollback'){game={...game,active:false};return Promise.resolve({ok:true})}
  }
  if(object==='ponwrt.local'){
   if(method==='usb_status')return Promise.resolve(usb);
   if(method==='draft'){usb={...usb,draft:true};return Promise.resolve({ok:true,message:'Saved disabled draft'})}
   if(method==='wol')return Promise.resolve({ok:true,message:'LAN wake requested'});
  }
  if(object==='luci-rpc'&&method==='getHostHints')return Promise.resolve({'02:00:00:00:00:01':{name:'Fixture NAS',ipaddrs:['192.0.2.2']}});
  throw Error(object+' '+method)
 }};
 const ui={createHandlerFn:(self,fn)=>fn.bind(self),showModal(title,children){const d=document.getElementById('modal');d.replaceChildren(E('h3',{},title),...children);d.showModal()},
  hideModal(){document.getElementById('modal').close()},addNotification(){}};
 async function open(name,write=true){
  writable=write;const K=new Function('view','rpc','ui','L','E','_','servicePage',src[name])(baseclass,rpc,ui,L,E,s=>s,servicePage);
  const v=new K;const result=await v.render(await v.load());document.getElementById('view').replaceChildren(result)
 }
 window.fixture={open,calls};
}"""
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
 page=browser.new_page(viewport={'width':1366,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 def handler(route):
    if route.request.url=='http://10.0.0.1/fixture':return route.fulfill(content_type='text/html; charset=utf-8',body=html)
    if route.request.url=='http://10.0.0.1/luci.js':return route.fulfill(content_type='text/javascript',body=js[0])
    route.abort()
 page.route('**/*',handler);page.goto('http://10.0.0.1/fixture')
 page.evaluate(script,js)
 def load(v,writable=True):
    page.evaluate("async ([v,w])=>{await fixture.open(v,w)}",[v,writable])
    assert page.locator('#view .pg-page-header').count()==1,v
    assert page.locator('#view .pg-section').count()>=2,v
    assert page.locator('video,audio,iframe').count()==0,v
 load('iptv/config')
 page.get_by_role('button',name='Preview changes',exact=True).click()
 page.get_by_role('button',name='Apply and start rollback timer',exact=True).click()
 page.get_by_role('button',name='Roll back now',exact=True).wait_for()
 assert page.locator('#view .pg-page-header').count()==1
 page.get_by_role('button',name='Roll back now',exact=True).click()
 page.get_by_role('button',name='Preview changes',exact=True).wait_for()
 assert page.locator('#view .pg-page-header').count()==1
 load('iptv/config',False);assert page.get_by_role('button',name='Preview changes').is_disabled()
 load('iptv/channels');assert not page.locator('#iptv-ch-url').input_value()
 page.get_by_role('button',name='显示私网订阅地址').click();page.wait_for_function("document.getElementById('iptv-ch-url').value.endsWith('a'.repeat(64))")
 page.locator('#iptv-ch-search').fill('乙');assert page.get_by_text('频道甲',exact=True).count()==0
 with page.expect_download() as d:page.get_by_role('button',name='下载原始组播 M3U').click()
 assert 'udp://@239.1.1.1:1234' in d.value.path().read_text()
 load('iptv/channels',False);assert page.locator('#iptv-ch-url').count()==0
 load('network/gameblock')
 page.get_by_role('button',name='一键启用已确认规则 / Enable saved policy').click()
 page.get_by_role('button',name='一键停用当前规则 / Disable').wait_for()
 page.get_by_role('button',name='一键停用当前规则 / Disable').click()
 page.get_by_role('button',name='一键启用已确认规则 / Enable saved policy').wait_for()
 load('network/gameblock',False);assert page.get_by_role('button',name='一键启用已确认规则 / Enable saved policy').is_disabled()
 load('system/ponwrt-usb');page.get_by_role('button',name='保存禁用的备用接口').click();assert page.get_by_role('button',name='保存禁用的备用接口').is_disabled()
 load('ponwrt/wol');page.get_by_role('button',name='唤醒',exact=True).first.click();assert page.evaluate("fixture.calls.some(c=>c[0]==='ponwrt.local'&&c[1]==='wol'&&c[2]==='02:00:00:00:00:01'&&c[3]==='lan')")
 for w in (768,390):
    page.set_viewport_size({'width':w,'height':900})
    for v in names:load(v,False)
 assert not errors,errors
 browser.close()
print('PASS real LuCI Class/DOM Graphite service entrypoints: IPTV preview/apply/rollback page refresh, read-only access, private client playlist export, saved gameblock toggle, disabled USB draft and LAN WoL; desktop/tablet/mobile synthetic RPC fixture only.')
