#!/usr/bin/env python3
"""Actual native LuCI class loader, both channel routes; synthetic RPC only."""
from pathlib import Path
import argparse,copy,json,urllib.parse
from playwright.sync_api import sync_playwright, expect
from graphite_shell_fixture import template_shell,complete_menu,translations
B='admin/ponwrt/basic/services/iptv/channels';P='admin/network/iptv/channels'
URI='https://media.example.test/watch?token=fixture-private'
DIRECT='#EXTM3U\n#EXTINF:-1,Fixture unicast\n'+URI+'\n'
PRIVATE='b'*64
MC={'name':'示例组播','group':'本地','channel':'udp/239.1.2.3:1234','kind':'multicast'}
OTT={'name':'示例单播','group':'OTT','kind':'https'}
BASE={'ok':True,'ready':True,'addr':'10.0.0.1','port':4022,'subscription_mode':'relay','rows':[MC,OTT],
 'preset':{'enabled':False,'auto':False,'available':True},'custom':{'enabled':False,'auto':False}}
BASE['catalogue']=[
 {'id':'jsyd','title':'江苏移动 · 单播','region':'江苏','isp':'移动','delivery':'carrier_ott_hls','repo':'fixture/jsyd','license':'GPL-2.0','observed_rows':210,'enabled':False,'reference':'https://github.com/fixture/jsyd'},
 {'id':'catalog-bj-cu','title':'北京联通 · 原生组播','region':'北京','isp':'联通','delivery':'multicast','repo':'fixture/bj','license':'CC0-1.0','observed_rows':135,'enabled':False,'reference':'https://github.com/fixture/bj'},
 {'id':'catalog-cq-cu-relay','title':'重庆联通 · 组播转播模板','region':'重庆','isp':'联通','delivery':'local_proxy','repo':'fixture/cq','license':'MIT','observed_rows':153,'enabled':False,'reference':'https://github.com/fixture/cq'},
 {'id':'catalog-bj-ct','title':'北京电信 · 原生组播','region':'北京','isp':'电信','delivery':'multicast','repo':'OpenGG/bj-telecom-iptv','license':'GPL-3.0','observed_rows':148,'enabled':False,'source_updated':'2020-01-30','line_test_pending':True,'reference':'https://github.com/OpenGG/bj-telecom-iptv'},
 {'id':'catalog-sc-cd-ct','title':'四川成都电信 · 原生组播','region':'四川','isp':'电信','delivery':'multicast','repo':'buildyuan/iptv','license':'MIT','observed_rows':243,'enabled':False,'source_updated':'2026-12-23','line_test_pending':True,'reference':'https://github.com/buildyuan/iptv'},
 {'id':'catalog-xy-gz-cu','title':'贵州联通 · 原生组播（XYUU）','region':'贵州','isp':'联通','delivery':'multicast','repo':'XYUU/IPTV','license':'GPL-3.0','observed_rows':146,'enabled':False,'reference':'https://github.com/XYUU/IPTV'},
]
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--staged',type=Path,required=True);p.add_argument('--shared',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--qemu',type=Path,required=True);p.add_argument('--screens',type=Path);a=p.parse_args()
 root,stage,shared=map(Path.resolve,(a.rootfs,a.staged,a.shared));menu=complete_menu(root,stage)
 data=copy.deepcopy(BASE);state={'readonly':False,'session':0,'approved':{},'review_owner':None,'proxy':'http://10.0.0.3:7897\n'};calls=[];errors=[]
 APPROVAL='d'*64;CUSTOM='https://feeds.example.net/qa.m3u?secret=fixture'
 LOCAL='#EXTM3U x-tvg-url="https://epg.example.net/ignored.xml"\n#EXTINF:-1 tvg-name="a,b" group-title="本地",合成单播\nhttp://ott.example.net/channel/index.m3u8\n'
 def respond(msg):
  if msg['method']=='list':return {'jsonrpc':'2.0','id':msg.get('id'),'result':{}}
  _,obj,method,args=msg['params'];args=args or {};calls.append((obj,method,args));code=0;d={}
  if obj=='session' and method=='access':d={'access':not state['readonly'] or args.get('function') not in ('write','ott_preview','ott_commit','ott_clear')}
  elif obj=='file' and method=='read' and args.get('path')=='/etc/ponwrt-update.proxy':
   assert args['path']=='/etc/ponwrt-update.proxy';d={'data':state['proxy']}
  elif obj=='file' and method=='write':
   assert args['path']=='/etc/ponwrt-update.proxy' and not state['readonly'];state['proxy']=args['data'];return {'jsonrpc':'2.0','id':msg.get('id'),'result':[0]}
  elif obj=='uci' and method=='get':d={'values':{}}
  elif obj=='uci' and method=='changes':d={'changes':{}}
  elif obj=='luci' and method=='getFeatures':d={'apk':True}
  elif obj=='ponwrt.iptv-playlist' and method=='status':d=copy.deepcopy(data)
  elif obj=='ponwrt.iptv-playlist':
   assert not state['readonly'],method
   if method=='export':assert args['source']=='personal';d={'ok':True,'m3u':DIRECT}
   elif method=='save':assert args['m3u']==LOCAL;data['rows']=[{'name':'合成单播','group':'本地','kind':'http'}];d=copy.deepcopy(data)
   elif method=='subscription':d={'ok':True,'addr':'10.0.0.1','token':PRIVATE,'source':args['source']}
   elif method.startswith('catalogue_'):
    assert args['id']!='jsyd' and set(args) <= {'id','enabled'}
    item=next(x for x in data['catalogue'] if x['id']==args['id'])
    if method=='catalogue_add':item.update(enabled=True,auto=False,ready=True,addr='10.0.0.1',subscription_mode='relay',rows=[MC],last_success=1798430400)
    elif method=='catalogue_refresh':item.update(error='download')
    elif method=='catalogue_auto':item['auto']=args['enabled']
    elif method=='catalogue_remove':
     base=next(x for x in BASE['catalogue'] if x['id']==args['id']);item.clear();item.update(base)
    else:raise AssertionError(method)
    d=copy.deepcopy(data)
   elif method=='preset_add':
    data['preset'].update(enabled=True,auto=False,ready=True,addr='10.0.0.1',subscription_mode='direct',rows=[{'name':'示例社区频道','group':'社区','kind':'http'}],last_success=1798430400,last_attempt=1798430400)
    data['catalogue'][0]['enabled']=True;d=copy.deepcopy(data)
   elif method=='preset_refresh':
    data['preset'].update(error='download',last_attempt=1798434000);d=copy.deepcopy(data)
   elif method=='preset_auto':data['preset']['auto']=args['enabled'];d=copy.deepcopy(data)
   elif method=='preset_remove':data['preset']=copy.deepcopy(BASE['preset']);data['catalogue'][0]['enabled']=False;d=copy.deepcopy(data)
   elif method=='custom_set':
    assert args=={'name':'QA 订阅','url':CUSTOM};data['custom'].update(enabled=True,auto=False,ready=True,addr='10.0.0.1',subscription_mode='direct',name='QA 订阅',origin='https://feeds.example.net',rows=[{'name':'自定义单播','group':'自定义','kind':'http'}]);d=copy.deepcopy(data)
   elif method=='custom_refresh':d=copy.deepcopy(data)
   elif method=='custom_auto':data['custom']['auto']=args['enabled'];d=copy.deepcopy(data)
   elif method=='custom_remove':data['custom']=copy.deepcopy(BASE['custom']);d=copy.deepcopy(data)
   else:raise AssertionError(method)
  elif obj=='ponwrt.tv':
   if method=='status':d={'ok':True,'approvedSources':state['approved'],'approvedCount':sum(state['approved'].values())}
   elif method=='ott_preview':
    assert not state['readonly'] and args['source'] in ('personal','jsyd','custom');state['review_owner']=args['source'];d={'ok':True,'approvalToken':APPROVAL,'approvedCount':1,'origins':{'http://ott.example.net':{'hls':1,'ts':0}}}
   elif method=='ott_commit':
    assert not state['readonly'] and args['token']==APPROVAL and state['review_owner'];state['approved'][state['review_owner']]=1;d={'ok':True}
   elif method=='ott_clear':
    assert not state['readonly'] and args['source']=='custom';state['approved'].pop('custom',None);d={'ok':True}
   else:raise AssertionError(method)
  return {'jsonrpc':'2.0','id':msg.get('id'),'result':[code,d]}
 tr=translations(a.qemu,root)
 def html(path):
  env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+path,'documentroot':'/www','requestpath':path.split('/'),'dispatchpath':path.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':f'{state["session"]:032x}','token':'fixture','nodespec':{'satisfied':True,'readonly':state['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin','resource_version':'fixture'}
  return template_shell(shared,env,'view.ponwrt.basic.services.channels' if path==B else 'view.iptv.channels','ordinary' if path==B else 'pro').replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">')
 def handler(r):
  u=urllib.parse.urlsplit(r.request.url);path=u.path
  if u.hostname!='10.0.0.1':return r.abort()
  if path.startswith('/cgi-bin/luci/'):
   route=path[len('/cgi-bin/luci/'):]
   if route in (B,P):return r.fulfill(content_type='text/html; charset=utf-8',body=html(route))
   if route=='admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
  if path=='/fixture-translations.js':return r.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
  if path=='/ubus/':
   batch=json.loads(r.request.post_data);return r.fulfill(content_type='application/json',body=json.dumps([respond(x) for x in batch] if isinstance(batch,list) else respond(batch)))
  if path.startswith('/luci-static/'):
   rel=path.lstrip('/');order=[shared/'www'/rel,stage/'www'/rel,root/'www'/rel] if path in ('/luci-static/ponwrt/style.css','/luci-static/resources/ponwrt/page.js','/luci-static/resources/ponwrt/icons.js','/luci-static/resources/menu-ponwrt.js','/luci-static/resources/ponwrt/routes.js') else [stage/'www'/rel,shared/'www'/rel,root/'www'/rel]
   f=next((q for q in order if q.is_file()),None)
   if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
  return r.fulfill(status=404,body='')
 def writes():return [x for x in calls if x[0] in ('ponwrt.iptv-playlist','ponwrt.tv') and x[1]!='status']
 def open_page(ctx,path,readonly=False):
  state.update(readonly=readonly,session=state['session']+1);calls.clear()
  pg=ctx.new_page();pg.set_default_timeout(45000);pg.on('pageerror',lambda e:errors.append(str(e)));pg.goto('http://10.0.0.1/cgi-bin/luci/'+path)
  pg.get_by_role('heading',name='频道列表',exact=True).wait_for();pg.wait_for_timeout(150)
  assert not errors,errors;assert not writes()
  proxy=pg.get_by_role('button',name='设置代理',exact=True)
  if readonly: expect(proxy).to_be_disabled()
  else:
   expect(proxy).to_be_enabled();proxy.click()
   inp=pg.locator('#modal_overlay input');expect(inp).to_have_value(state['proxy'].strip())
   inp.fill('http://10.0.0.8:8080')
   pg.locator('#modal_overlay').get_by_role('button',name='保存',exact=True).click()
   expect(pg.locator('#modal_overlay')).not_to_be_visible()
   assert state['proxy']=='http://10.0.0.8:8080\n'
   proxy.click();expect(pg.locator('#modal_overlay input')).to_have_value('http://10.0.0.8:8080')
   pg.locator('#modal_overlay').get_by_role('button',name='取消',exact=True).click()
  return pg
 def confirm(pg,button):pg.locator('#modal_overlay').get_by_role('button',name=button,exact=True).click()
 def wait_text(pg,s):pg.get_by_text(s,exact=False).first.wait_for()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000});ctx.route('**/*',handler)
  for path in (B,P):
   data.clear();data.update(copy.deepcopy(BASE));data['rows']=[];pg=open_page(ctx,path)
   sourcecard=pg.locator('.pg-iptv-source-card');expect(sourcecard.get_by_text('当前没有订阅或本地频道列表',exact=True)).to_be_visible()
   assert not sourcecard.locator('.pg-iptv-source-row').count();assert pg.get_by_label('来源',exact=True).locator('option').count()==1
   if a.screens:
    a.screens.mkdir(parents=True,exist_ok=True);sourcecard.screenshot(path=str(a.screens/('empty-'+('basic' if path==B else 'pro')+'.png')))
   expect(sourcecard.get_by_role('button',name='设置代理',exact=True)).to_be_enabled();expect(sourcecard.get_by_role('button',name='添加订阅',exact=True)).to_be_enabled();expect(sourcecard.get_by_role('button',name='上传M3U',exact=True)).to_be_enabled()
   sourcecard.get_by_role('button',name='上传M3U',exact=True).click();pg.get_by_text('导入本地 M3U',exact=True).wait_for();confirm(pg,'取消')
   assert not writes();pg.close()
   # One real persisted region source, no local/custom lists, for the visual review.
   data['preset'].update(enabled=True,auto=False,ready=True,addr='10.0.0.1',subscription_mode='direct',rows=[{'name':'示例社区频道','group':'社区','kind':'http'}]);data['catalogue'][0]['enabled']=True;pg=open_page(ctx,path)
   sourcecard=pg.locator('.pg-iptv-source-card');expect(sourcecard.locator('.pg-iptv-source-row')).to_have_count(1);expect(sourcecard.get_by_text('江苏移动 · 单播',exact=True)).to_be_visible()
   if a.screens:sourcecard.screenshot(path=str(a.screens/('single-region-'+('basic' if path==B else 'pro')+'.png')))
   pg.close()
   data.clear();data.update(copy.deepcopy(BASE));state['approved']={};state['review_owner']=None;pg=open_page(ctx,path)
   def source_row(label):return pg.locator('.pg-iptv-source-row').filter(has_text=label)
   assert URI not in pg.locator('#view').inner_text() and PRIVATE not in pg.locator('#view').inner_text()
   assert not pg.locator('video,audio,iframe').count()
   pg.get_by_label('类型',exact=True).select_option('http');assert pg.get_by_text('示例组播',exact=True).count()==0
   pg.get_by_label('类型',exact=True).select_option('');pg.get_by_label('来源',exact=True).select_option('personal')
   with pg.expect_download() as dl:pg.get_by_role('button',name='下载 M3U',exact=True).click()
   assert URI in Path(dl.value.path()).read_text();assert writes()[-1][1]=='export'
   assert source_row('江苏移动 · 单播').count()==0
   assert not pg.get_by_label('来源',exact=True).locator('option[value=preset]').count()
   pg.get_by_role('button',name='添加订阅',exact=True).click()
   picker=pg.locator('#modal_overlay');picker.get_by_label('地区',exact=True).select_option('江苏')
   picker.get_by_label('运营商',exact=True).select_option('移动');picker.get_by_label('接入方式',exact=True).select_option('carrier_ott_hls')
   assert picker.locator('.pg-iptv-source-row').count()==1 and picker.get_by_text('江苏移动 · 单播',exact=True).count()==1
   picker.get_by_role('button',name='添加',exact=True).click();pg.locator('#modal_overlay .modal').wait_for()
   assert not any(x[1]=='preset_add' for x in writes());confirm(pg,'添加并审核 TV')
   pg.get_by_text('允许 PonWrt TV 播放此来源',exact=True).wait_for();assert state['review_owner']=='jsyd' and not state['approved'];confirm(pg,'批准并完成')
   source_row('江苏移动 · 单播').get_by_role('button',name='私网订阅',exact=True).wait_for();assert state['approved']['jsyd']==1
   pg.get_by_label('来源',exact=True).select_option('preset');wait_text(pg,'示例社区频道')
   source_row('江苏移动 · 单播').get_by_role('button',name='私网订阅',exact=True).click();pg.get_by_label('订阅地址',exact=True).wait_for();assert 'source=preset&token='+PRIVATE in pg.get_by_label('订阅地址',exact=True).input_value();confirm(pg,'完成')
   assert URI not in pg.locator('#view').inner_text()
   source_row('江苏移动 · 单播').get_by_role('button',name='刷新',exact=True).click();wait_text(pg,'上次更新失败')
   source_row('江苏移动 · 单播').get_by_role('switch',name='江苏移动 · 单播每日刷新').click();pg.locator('#modal_overlay .modal').wait_for();confirm(pg,'确认');pg.wait_for_function("document.querySelector('[role=switch]')?.getAttribute('aria-checked')==='true'")
   assert source_row('自定义 HTTPS 订阅').count()==0
   pg.get_by_role('button',name='添加订阅',exact=True).click();confirm(pg,'自定义 HTTPS');pg.get_by_label('名称',exact=True).fill('QA 订阅');pg.get_by_label('HTTPS 文本地址',exact=True).fill(CUSTOM);confirm(pg,'添加并审核 TV')
   pg.get_by_text('允许 PonWrt TV 播放此来源',exact=True).wait_for();assert state['review_owner']=='custom';confirm(pg,'批准并完成');source_row('QA 订阅').wait_for()
   assert state['approved']['custom']==1 and CUSTOM not in pg.locator('#view').inner_text()
   source_row('QA 订阅').get_by_role('button',name='编辑',exact=True).click();pg.get_by_text('已保存一条自定义订阅',exact=False).wait_for();expect(pg.locator('#modal_overlay').get_by_role('button',name='替换订阅',exact=True)).to_be_enabled();confirm(pg,'取消')
   pg.get_by_role('button',name='上传M3U',exact=True).click();pg.get_by_text('替换本地 M3U',exact=True).wait_for();pg.locator('#modal_overlay input[type=file]').set_input_files({'name':'annotated-fixture.m3u','mimeType':'audio/x-mpegurl','buffer':LOCAL.encode()});pg.get_by_label('或粘贴内容',exact=True).wait_for();pg.wait_for_function("document.querySelector('#modal_overlay textarea')?.value.startsWith('#EXTM3U x-tvg-url=')")
   confirm(pg,'导入并审核 TV');pg.get_by_text('允许 PonWrt TV 播放此来源',exact=True).wait_for();assert state['review_owner']=='personal';confirm(pg,'批准并完成');wait_text(pg,'合成单播')
   assert state['approved']['personal']==1
   source_row('QA 订阅').get_by_role('button',name='核对 TV 授权',exact=True).click();pg.get_by_text('允许 PonWrt TV 播放此来源',exact=True).wait_for();confirm(pg,'撤销此来源 TV 授权');confirm(pg,'确认撤销');source_row('QA 订阅').get_by_role('button',name='允许 TV 播放',exact=True).wait_for();assert data['custom']['enabled'] and 'custom' not in state['approved']

   # Catalogue selection is read-only until a specific add is confirmed.
   n=len(writes());pg.get_by_role('button',name='添加订阅',exact=True).click()
   mod=pg.locator('#modal_overlay');mod.get_by_label('地区',exact=True).select_option('贵州')
   mod.get_by_label('运营商',exact=True).select_option('联通')
   assert mod.get_by_text('贵州联通 · 原生组播（XYUU）',exact=True).count()==1 and len(writes())==n
   mod.get_by_label('地区',exact=True).select_option('四川')
   mod.get_by_label('运营商',exact=True).select_option('电信')
   mod.get_by_label('接入方式',exact=True).select_option('multicast')
   assert mod.get_by_text('四川成都电信 · 原生组播',exact=True).count()==1
   assert mod.get_by_text('北京电信 · 原生组播',exact=True).count()==0
   assert '2026-12-23' not in mod.inner_text() and '等待当地线路实测' not in mod.inner_text()
   mod.get_by_role('button',name='添加',exact=True).click();assert len(writes())==n
   confirm(pg,'添加订阅');source_row('四川成都电信 · 原生组播').wait_for()
   assert writes()[-1]==('ponwrt.iptv-playlist','catalogue_add',{'id':'catalog-sc-cd-ct'})
   assert data['custom']['enabled'] and data['preset']['enabled'] and data['rows'][0]['name']=='合成单播'
   pg.get_by_label('来源',exact=True).select_option('catalog-sc-cd-ct');wait_text(pg,'示例组播')
   source_row('四川成都电信 · 原生组播').get_by_role('button',name='移除',exact=True).click();confirm(pg,'确认移除')
   source_row('四川成都电信 · 原生组播').wait_for(state='detached')
   n=len(writes());pg.get_by_role('button',name='添加订阅',exact=True).click()
   mod=pg.locator('#modal_overlay');mod.get_by_label('地区',exact=True).select_option('北京')
   mod.get_by_label('运营商',exact=True).select_option('电信')
   assert mod.get_by_text('北京电信 · 原生组播',exact=True).count()==1
   assert '2020-01-30' not in mod.inner_text()
   mod.get_by_label('地区',exact=True).select_option('重庆')
   mod.get_by_label('运营商',exact=True).select_option('')
   assert mod.get_by_text('重庆联通 · 组播转播模板',exact=True).count()==1 and mod.get_by_text('北京联通 · 原生组播',exact=True).count()==0
   mod.get_by_label('运营商',exact=True).select_option('移动')
   assert not mod.locator('.pg-iptv-source-row').count()
   mod.get_by_label('运营商',exact=True).select_option('联通')
   mod.get_by_label('接入方式',exact=True).select_option('local_proxy')
   mod.get_by_role('button',name='添加',exact=True).click()
   assert len(writes())==n
   confirm(pg,'添加订阅');source_row('重庆联通 · 组播转播模板').wait_for()
   assert writes()[-1]==('ponwrt.iptv-playlist','catalogue_add',{'id':'catalog-cq-cu-relay'})
   assert data['custom']['enabled'] and data['preset']['enabled'] and data['rows'][0]['name']=='合成单播'
   pg.get_by_label('来源',exact=True).select_option('catalog-cq-cu-relay');wait_text(pg,'示例组播')
   with pg.expect_download() as dl:pg.get_by_role('button',name='下载 M3U',exact=True).click()
   assert 'udp://@239.1.2.3:1234' in Path(dl.value.path()).read_text()
   source_row('重庆联通 · 组播转播模板').get_by_role('button',name='私网订阅',exact=True).click()
   assert 'source=catalog-cq-cu-relay&token='+PRIVATE in mod.get_by_label('订阅地址',exact=True).input_value();confirm(pg,'完成')
   source_row('重庆联通 · 组播转播模板').get_by_role('button',name='刷新',exact=True).click();source_row('重庆联通 · 组播转播模板').get_by_text('上次更新失败',exact=False).wait_for()
   source_row('重庆联通 · 组播转播模板').get_by_role('switch',name='重庆联通 · 组播转播模板每日刷新').click();confirm(pg,'确认')
   expect(source_row('重庆联通 · 组播转播模板').get_by_role('switch',name='重庆联通 · 组播转播模板每日刷新')).to_have_attribute('aria-checked','true')
   assert next(x for x in data['catalogue'] if x['id']=='catalog-cq-cu-relay')['auto']
   for width in (1440,390):
    pg.set_viewport_size({'width':width,'height':1000});pg.evaluate('window.scrollTo(0,0)');pg.wait_for_timeout(200);assert pg.evaluate('document.documentElement.scrollWidth')<=width+2,(path,width)
    layout=pg.evaluate("(()=>{let a=document.querySelector('.pg-iptv-list-card').getBoundingClientRect(),b=document.querySelector('.pg-iptv-filter-card').getBoundingClientRect();return [a.x,a.y,b.x,b.y]})()")
    if width==1440:assert layout[0]<layout[2] and abs(layout[1]-layout[3])<3,layout
    else:assert layout[3]<layout[1],layout
    if a.screens:
     a.screens.mkdir(parents=True,exist_ok=True);pg.screenshot(path=str(a.screens/('mixed-'+('basic' if path==B else 'pro')+'-'+str(width)+'.png')),full_page=True)
   source_row('重庆联通 · 组播转播模板').get_by_role('button',name='移除',exact=True).click();confirm(pg,'确认移除')
   source_row('重庆联通 · 组播转播模板').wait_for(state='detached')
   assert data['custom']['enabled'] and data['preset']['enabled']
   source_row('江苏移动 · 单播').get_by_role('button',name='移除',exact=True).click();pg.locator('#modal_overlay .modal').wait_for();confirm(pg,'确认移除');source_row('江苏移动 · 单播').wait_for(state='detached')
   assert data['rows'][0]['name']=='合成单播' and not data['preset']['enabled'] and data['custom']['enabled']
   pg.close()
   pg=open_page(ctx,path,True);assert pg.get_by_role('button',name='下载 M3U',exact=True).is_disabled()
   assert not pg.locator('.pg-iptv-source-actions button:not([disabled])').count() and not writes()
   pg.get_by_role('button',name='添加订阅',exact=True).click()
   assert not pg.locator('#modal_overlay .pg-iptv-source-actions button:not([disabled])').count() and not writes()
   confirm(pg,'自定义 HTTPS');expect(pg.locator('#modal_overlay').get_by_role('button',name='替换订阅',exact=True)).to_be_disabled();confirm(pg,'地区订阅')
   for width in (1440,390):
    pg.set_viewport_size({'width':width,'height':1000});pg.wait_for_timeout(150)
    assert pg.evaluate('document.documentElement.scrollWidth')<=width+2
    assert pg.locator('#modal_overlay .modal').evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    if a.screens:pg.screenshot(path=str(a.screens/('catalogue-'+('basic' if path==B else 'pro')+'-'+str(width)+'.png')),full_page=True)
   pg.close()
  assert not errors,errors;browser.close()
 print('PASS actual native Chromium both channel views: two-column responsive list/filter, unified source import/HTTPS/preset/private subscription, explicit per-source TV preview/approval, daily switch, private redaction and readonly ACL; empty state, unified add/upload entry and replacement; regional catalogue filters, isolated add/refresh/auto/export/subscription/removal and mobile picker')
if __name__=='__main__':main()
