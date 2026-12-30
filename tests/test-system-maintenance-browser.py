#!/usr/bin/env python3
"""Chromium fixture: actual LuCI DOM, real Graphite modules; mock only authenticated RPC/file contents."""
import argparse, pathlib, json, struct, base64
from playwright.sync_api import sync_playwright
P=pathlib.Path(__file__).resolve().parents[1];R=P/'overlay/www/luci-static/resources'
BOOT=r"""(async (cfg)=>{
 const M={},stub={extend:x=>x},tr=x=>x;
 window._fixture={calls:[],write:true,modal:null,notices:[],files:JSON.parse(cfg.files),menu:cfg.menu};
 const F=window._fixture;
 const create=(...args)=>LuCI.prototype.dom.create(...args);
 const acl=()=>F.write;
 window.E=create;window._=tr;
 const L={hasViewPermission:acl,resource:p=>'/res/'+p,url:(...p)=>'/'+p.join('/'),env:{resource_version:'fixture'}};
 window.L=L;
 const ui={createHandlerFn:(ctx,fn)=>ev=>fn.call(ctx,ev),menu:{load:()=>Promise.resolve(F.menu)},showModal:(title,children)=>{F.modal=title;const modal=document.getElementById('modal');modal.replaceChildren(create('h3',{},[title]),...children);modal.showModal();},hideModal:()=>{F.modal=null;document.getElementById('modal').close();},
  addNotification:(a,b)=>F.notices.push(b.textContent),awaitReconnect:()=>F.calls.push(['reconnect'])};
 const err=(n)=>Object.assign(new Error(n),{name:n});
 const fs={read:async(p)=>{F.calls.push(['read',p]);if(F.deny)throw err('PermissionError');if(!(p in F.files))throw err('NotFoundError');return F.files[p];},
  write:async(p,v,mode)=>{if(!F.write)throw Error('denied');F.calls.push(['write',p,mode]);F.files[p]=v;return {};},
  list:async(p)=>{if(F.deny)throw err('PermissionError');if(p.includes('/view/plugins'))return [{type:'file',name:'unknown.js'}];return Object.keys(F.files).filter(k=>k.startsWith(p)).map(k=>({type:'file',name:k.slice(p.length)}));},
  remove:async(p)=>{if(!F.write)throw Error('denied');F.calls.push(['remove',p]);delete F.files[p];},
  exec:async(p,a)=>{F.calls.push(['exec',p,a]);return {code:0};},exec_direct:async(p,a)=>{F.calls.push(['exec_direct',p,a]);return '<4>[ 1.000] kernel warning\n<6>[2.200] kernel info';}};
 const rpc={declare:s=>(...args)=>{F.calls.push(['rpc',s.object,s.method,args]);if(F.deny)return Promise.reject(Error('denied'));
  if(s.object==='ponwrt.ui'&&s.method==='inventory')return Promise.resolve({ok:true,romAvailable:true,partial:false,
   apps:[{name:'luci-app-controller-only',version:'1-r1',luaController:true,jsFiles:false,menuFiles:0},{name:'luci-app-modern',version:'2-r1',jsFiles:true,jsRoutes:1,invalidMenus:0}],
   firstParty:[{route:'admin/system/admin/password',kind:'view',path:'system/password',owner:'ponwrt-ui-system'}]});
  if(s.method==='getProcessList')return Promise.resolve({result:[{PID:1,USER:'root',COMMAND:'init', '%CPU':9,'%MEM':4},{PID:150,USER:'user',COMMAND:'work daemon','%CPU':2,'%MEM':1}]});
  if(s.object==='rc'&&s.method==='list')return Promise.resolve({network:{start:10,enabled:true},custom:{start:50,enabled:false}});
  if(s.object==='log')return Promise.resolve({log:[{priority:27,time:1798400000000,msg:'event <img src=x onerror=window.pwn=1>'},{priority:38,time:1798400005000,msg:'different'}]});
  return Promise.resolve({result:0});}};
 const poll={add:(cb)=>{F.poll=cb; cb();},remove:()=>{}},uci={get:()=>undefined,load:()=>Promise.resolve({}),changes:()=>Promise.resolve({})};
 const builtins={baseclass:stub,view:stub,ui,fs,rpc,uci,poll,E:create,L,_:tr};
 function get(name,alias={}) {if(M[name])return M[name];const source=cfg.src[name];if(!source)throw Error(name);const deps={...builtins,...alias};const mod=new Function(...Object.keys(deps),source)(...Object.values(deps));M[name]=mod;return mod;}
 const icons=get('ponwrt/icons');
 const page=get('ponwrt/page',{icons});
 const controls=get('ponwrt/controls',{icons});
 const m=get('ponwrt/maintenance',{page,icons,controls});
 const logs=get('ponwrt/logs',{m});
 window.openPage=async (n,w=true,deny=false)=>{F.write=w;F.deny=deny;const v=get(n,{m,logs});const args=await v.load();const p=await v.render(args);
 document.getElementById('view').replaceChildren(p);return document.getElementById('view').innerText;};
 window.adapt=async kind=>{const native=get('ponwrt/native-maintenance',{m,page});
 let count=0;const c=create('button',{click:()=>{F.calls.push(['native-click']);count++;}},['Action']);
 const section=create('div',{'class':'cbi-section'},[c]);
 const a=create('div',{'class':'cbi-map'},[create('h2',{},['old title']),section]);
 if(kind==='flash'){a.append(create('div',{id:'ponwrt-update',class:'cbi-section'},['actual update']),create('div',{id:'ponwrt-uboot',class:'cbi-section'},['actual bootloader']));}
 const p=await native.adapt(a,kind);document.getElementById('view').replaceChildren(p);
 return p.querySelector('.cbi-map button')===c;
 };
})"""
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=pathlib.Path,required=True);p.add_argument('--shared',type=pathlib.Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--screens',type=pathlib.Path);a=p.parse_args()
 native=a.rootfs/'www/luci-static';modules=['ponwrt/maintenance','ponwrt/logs','ponwrt/native-maintenance','view/ponwrt/administration','view/ponwrt/compatibility','view/system/sshkeys','view/system/crontab','view/system/startup','view/system/reboot','view/system/repokeys','view/system/plugins','view/status/processes','view/status/syslog','view/status/dmesg']
 source={n:(R/(n+'.js')).read_text() for n in modules};source.update({n:(a.shared/(n+'.js')).read_text() for n in ['ponwrt/page','ponwrt/icons','ponwrt/controls']})
 def node(title='',action=None,ok=True,children=None):return {'title':title,'action':action or {'type':'firstchild'},'satisfied':ok,'children':children or {}}
 children={'system':node(children={'admin':node('Admin',children={'password':node('Password',{'type':'view','path':'system/password'}),'sshkeys':node('SSH'),'dropbear':node('SSH listen',ok=False)}),'package-manager':node('Software'),'compatibility':node('Compatibility'),'flash':node('Backup')}),'services':node(children={'old':node('Legacy',{'type':'cbi','path':'old'}),'new':node('Modern',{'type':'view','path':'myapp/config'}),'secret':node('Hidden',{'type':'view','path':'secret/password'},ok=False)})}
 menu={'children':{'admin':node(children=children)}}
 def string(b):return struct.pack('>I',len(b))+b
 pub='ssh-ed25519 '+base64.b64encode(string(b'ssh-ed25519')+string(bytes(range(32)))).decode()+' test-key'
 original='# existing comments\nrestrict '+pub.replace('test-key','restricted')+'\n'
 pub2='ssh-ed25519 '+base64.b64encode(string(b'ssh-ed25519')+string(bytes(range(1,33)))).decode()+' added'
 files={'/etc/dropbear/authorized_keys':original,'/etc/crontabs/root':'# preserve\n0 4 * * * echo task\n','/etc/rc.local':'# test\nexit 0\n','/etc/apk/keys/immortalwrt-snapshots.pem':'PUBLIC FIXTURE'}
 cfg={'src':source,'files':json.dumps(files),'menu':menu}
 assets={'/luci.js':(native/'resources/luci.js').read_text(),'/base.css':(native/'bootstrap/cascade.css').read_text(),'/graphite.css':(a.shared.parents[0]/'ponwrt/style.css').read_text() if (a.shared.parents[0]/'ponwrt/style.css').exists() else '', '/res/ponwrt/maintenance.css':(R/'ponwrt/maintenance.css').read_text()}
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  page=browser.new_page(viewport={'width':1440,'height':900});page.set_default_timeout(7000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  def route(r):
   from urllib.parse import urlsplit
   u=urlsplit(r.request.url)
   if u.hostname!='system.test':return r.abort()
   if u.path=='/':return r.fulfill(content_type='text/html; charset=utf-8',body='<!doctype html><html lang="zh-CN" data-darkmode="true"><meta charset="utf-8"><meta name=viewport content="width=device-width,initial-scale=1"><link rel=stylesheet href=/base.css><link rel=stylesheet href=/graphite.css><script src=/luci.js></script><body class=ponwrt-graphite><main id=maincontent class=container><div id=view></div></main><dialog id=modal></dialog></body></html>')
   if u.path in assets:return r.fulfill(content_type=('application/javascript' if u.path.endswith('.js') else 'text/css')+'; charset=utf-8',body=assets[u.path])
   return r.fulfill(status=404,body='')
  page.route('**/*',route);page.goto('http://system.test/');page.evaluate(BOOT,cfg)
  op=lambda n,w=True,deny=False:page.evaluate("([n,w,d])=>openPage(n,w,d)",[n,w,deny])
  click=lambda text:page.get_by_role('button',name=text,exact=True).click()
  value=lambda p:page.evaluate("(p)=>_fixture.files[p]",p)
  assert '管理与安全' in op('view/ponwrt/administration') and page.locator('a[href="/admin/system/admin/sshkeys"]').count()==1 and page.locator('a[href="/admin/system/admin/dropbear"]').count()==0
  if a.screens:
   a.screens.mkdir(parents=True,exist_ok=True);page.wait_for_function("document.querySelector('.pg-maintenance link').sheet !== null");page.screenshot(path=a.screens/'administration-1440.png',full_page=True)
  op('view/system/sshkeys');assert '原样保留' in page.locator('#view').inner_text()
  page.get_by_label('SSH 公钥',exact=True).fill(pub);click('检查并授权');assert value('/etc/dropbear/authorized_keys')==original and page.locator('dialog').is_hidden()
  page.get_by_label('SSH 公钥',exact=True).fill(pub2);click('检查并授权');click('授权')
  assert original in value('/etc/dropbear/authorized_keys') and pub2 in value('/etc/dropbear/authorized_keys')
  op('view/system/sshkeys',False);assert page.get_by_role('button',name='检查并授权').is_disabled()
  op('view/system/crontab');page.get_by_label('计划任务内容').fill('1 2 * * * echo test');click('保存并重载');click('确认');assert value('/etc/crontabs/root')=='1 2 * * * echo test\n'
  op('view/system/startup');assert '系统保护' in page.locator('#view').inner_text();page.get_by_role('button',name='Start',exact=True).click();click('确认')
  op('view/status/processes');assert 'work daemon' in page.locator('#view').inner_text();assert page.get_by_role('button',name='TERM').count()==1;click('TERM');click('确认');assert page.evaluate("_fixture.calls.some(a=>a[0]==='exec'&&a[1]==='/bin/kill'&&a[2][1]==='150')")
  op('view/status/syslog');assert '<img' in page.locator('pre.pg-maint-log').inner_text() and not page.evaluate('window.pwn');page.get_by_label('筛选文字').fill('different');assert 'event' not in page.locator('pre.pg-maint-log').inner_text()
  op('view/status/dmesg');assert 'kernel warning' in page.locator('pre.pg-maint-log').inner_text()
  op('view/system/plugins');assert 'unknown.js' in page.locator('#view').inner_text()
  page.evaluate("history.replaceState({},'', '/')");op('view/ponwrt/compatibility')
  txt=page.locator('#view').inner_text();assert 'luci-app-controller-only' in txt and '包含传统 Lua 控制器' in txt and 'luci-app-modern' in txt
  assert page.locator('details summary').inner_text().endswith('(1)')
  assert page.locator('.pg-maint-compat').inner_text().find('Password')==-1
  page.evaluate("history.replaceState({},'', '?route=admin/system/admin/password')");op('view/ponwrt/compatibility');assert not page.get_by_role('button',name='打开内置功能').is_disabled()
  page.evaluate("history.replaceState({},'', '?route=admin/services/new')");op('view/ponwrt/compatibility');assert not page.get_by_role('button',name='我了解风险，打开已安装扩展').is_disabled()
  page.evaluate("history.replaceState({},'', '?route=admin/services/old')");op('view/ponwrt/compatibility');assert not page.get_by_role('button',name='我了解风险，打开已安装扩展').is_disabled()
  page.evaluate("history.replaceState({},'', '?route=admin/services/secret')");op('view/ponwrt/compatibility');assert '无法访问' in page.locator('#view').inner_text()
  op('view/system/repokeys');assert page.get_by_role('button',name='移除').is_disabled()
  op('view/system/reboot');click('重新启动');assert not page.evaluate("_fixture.calls.some(a=>a[0]==='rpc'&&a[2]==='reboot')");click('取消')
  for kind in ['system','flash','password','mounts','leds','packages']:
   assert page.evaluate("k=>adapt(k)",kind);click('Action');assert page.locator('h2:has-text("old title")').count()==0
  for w in [1440,768,360]:
   page.set_viewport_size({'width':w,'height':900});op('view/system/sshkeys');page.wait_for_function("document.querySelector('.pg-maintenance link').sheet !== null");assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(w,page.evaluate("[...document.querySelectorAll('*')].filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>[e.tagName,e.className,e.scrollWidth,e.clientWidth,e.getBoundingClientRect().right]).slice(0,20)"))
  if a.screens:page.screenshot(path=a.screens/'sshkeys-360.png',full_page=True)
  assert not errors,errors
  browser.close()
 print('PASS native LuCI DOM + Graphite shared components: ACL hub, SSH restricted preserving/duplicate/confirmed import, cron/save reload, service/process confirm, log filters/XSS, compatible/legacy ACL notice, protected trust keys, reboot cancel, retained native map/action nodes, 1440/768/360 layout.')
if __name__=='__main__':main()
