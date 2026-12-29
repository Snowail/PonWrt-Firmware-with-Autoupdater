#!/usr/bin/env python3
"""Actual Chromium + pinned native LuCI DOM + real Graphite components.
No network, no router/session. Fixture state is explicitly synthetic."""
from pathlib import Path
import argparse,json
from playwright.sync_api import sync_playwright
BASE=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',required=True,type=Path);p.add_argument('--staged',type=Path,default=BASE/'overlay');p.add_argument('--chromium',required=True);p.add_argument('--screens',type=Path);a=p.parse_args()
 native=a.rootfs/'www/luci-static';source=a.staged/'www/luci-static'
 assets={'/luci.js':(native/'resources/luci.js').read_bytes(),'/bootstrap.css':(native/'bootstrap/cascade.css').read_bytes(),'/graphite.css':(source/'ponwrt/style.css').read_bytes()}
 code=[(source/'resources/ponwrt'/f).read_text() for f in ('icons.js','controls.js','page.js')]
 with sync_playwright() as pw:
  br=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
  for dark in (True,False):
   for width in (1440,390):
    page=br.new_page(viewport={'width':width,'height':960});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    def route(r):
     from urllib.parse import urlsplit
     path=urlsplit(r.request.url).path
     if path in assets:r.fulfill(content_type='text/css' if path.endswith('.css') else 'text/javascript',body=assets[path])
     elif path=='/':r.fulfill(content_type='text/html; charset=utf-8',body=f'''<!doctype html><html lang="zh-cn" data-darkmode="{str(dark).lower()}" data-pg-mode="ordinary"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/bootstrap.css"><link rel="stylesheet" href="/graphite.css"><script src="/luci.js"></script></head><body class="ponwrt-graphite"><main id="view" style="padding:24px;max-width:760px;margin:auto"><h2>Graphite 控件规范 · 界面示例</h2><p class="pg-muted">合成示例，不包含设备数据。</p><div id="tabmenu" data-pg-route-tabs><ul class="pg-route-tabs"><li class="active"><a href="#" aria-current="page">常用设置</a></li><li><a href="#">高级选项</a></li><li><a href="#">运行状态</a></li></ul></div><section id="task" class="pg-section"></section></main></body></html>''')
     else:r.abort()
    page.route('**/*',route);page.goto('http://controls.test/')
    page.evaluate("""([I,C,P])=>{
    const E=(...args)=>LuCI.prototype.dom.create(...args), baseclass={extend:v=>v};
    const icons=new Function('baseclass',I)(baseclass);
    const controls=new Function('baseclass','icons','E',C)(baseclass,icons,E);
    const pg=new Function('baseclass','icons','E',P)(baseclass,icons,E);
    document.getElementById('view').prepend(pg.header('IPTV 频道','管理频道来源和观看设备。',[controls.button('自动刷新'),controls.button('来源与订阅'),controls.button('客户端'),controls.button('重新读取')]));
    window.events=[];window.c=controls;
    const on=controls.toggle(true,{label:'启用本地服务',onChange:v=>events.push(v)});const off=controls.toggle(false,{label:'启用自动更新',onChange:v=>events.push(v)});const dis=controls.toggle(true,{label:'仅供查看',disabled:true});
    window.sw=on;window.off=off;window.dis=dis;
    const task=document.getElementById('task');task.append(E('h3',{},'服务与配置'),controls.row('启用本地服务',on,{hint:'开启时显示低饱和绿，关闭时使用灰色。'}),controls.row('启用自动更新',off),controls.row('仅供查看',dis,{hint:'当前会话没有写入权限。'}),controls.field('自定义名称',E('input',{type:'text',value:'example-service'})),controls.field('连接类型',E('select',{},[E('option',{},'自动'),E('option',{},'手动'),E('option',{},'混合')])));
    const native=E('input',{id:'native',type:'checkbox',checked:true});window.backing=native;native.addEventListener('change',()=>events.push('native:'+native.checked));
    const form=E('div',{class:'cbi-value'},[E('label',{class:'cbi-value-title'},'原生 Flag 绑定'),E('div',{class:'cbi-value-field'},E('div',{class:'cbi-checkbox'},[native,E('label',{for:'native'},'')]))]);task.append(form);controls.enhanceNative(form);
    task.append(E('div',{class:'pg-control-row'},[E('label',{},[E('input',{type:'checkbox','data-pg-consent':'true'}),' 明确确认此次操作范围'])]));
    task.append(E('div',{style:'display:flex;gap:8px;flex-wrap:wrap;margin-top:18px'},[controls.button('保存并应用',{kind:'primary'}),controls.button('取消',{kind:'secondary'}),controls.button('添加记录',{kind:'add'}),controls.button('删除记录',{kind:'danger',delete:true}),controls.button('查看详情',{kind:'ghost'})]));
    }""",code)
    page.wait_for_timeout(200)
    on=page.get_by_role('switch',name='启用本地服务');off=page.get_by_role('switch',name='启用自动更新');disabled=page.get_by_role('switch',name='仅供查看');native=page.get_by_role('switch',name='原生 Flag 绑定')
    assert on.get_attribute('aria-checked')=='true' and off.get_attribute('aria-checked')=='false' and disabled.is_disabled()
    assert on.inner_text()=='' and off.inner_text()=='' and disabled.inner_text()==''
    m=page.evaluate("""()=>{let on=sw.querySelector('.pg-switch-track'),offRail=off.querySelector('.pg-switch-track'),thumb=sw.querySelector('.pg-switch-thumb'),left=off.querySelector('.pg-switch-thumb');return {on:getComputedStyle(on).backgroundColor,off:getComputedStyle(offRail).backgroundColor,thumb:getComputedStyle(thumb).backgroundColor,dx:thumb.getBoundingClientRect().x-on.getBoundingClientRect().x-(left.getBoundingClientRect().x-offRail.getBoundingClientRect().x),overflow:document.documentElement.scrollWidth-innerWidth,disabled:getComputedStyle(dis).opacity};}""")
    assert m['on']==('rgb(83, 118, 99)' if dark else 'rgb(96, 131, 108)') and m['off']==('rgb(60, 64, 69)' if dark else 'rgb(160, 167, 173)'),m
    assert m['thumb']=='rgb(255, 255, 255)' and abs(m['dx']-16)<1 and m['overflow']<=1 and float(m['disabled'])<.6,m
    if width==390:
     geo=page.evaluate("()=>{const h=document.querySelector('.pg-page-header'),t=h.querySelector('.pg-page-heading'),a=h.querySelector('.pg-page-actions');return {width:h.clientWidth,title:t.clientWidth,height:h.clientHeight,below:a.getBoundingClientRect().top>=t.getBoundingClientRect().bottom-1}}")
     assert geo['title']>=geo['width']*.95 and geo['height']<145 and geo['below'],geo

    if a.screens:a.screens.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(a.screens/f'controls-{"dark" if dark else "light"}-{width}.png'),full_page=True)
    on.focus();page.keyboard.press('Space');assert on.get_attribute('aria-checked')=='false'
    page.keyboard.press('Enter');assert on.get_attribute('aria-checked')=='true'
    page.evaluate('sw.checked=false;dis.click()');assert page.evaluate('events')==[False,True]
    assert on.get_attribute('aria-checked')=='false' and disabled.get_attribute('aria-checked')=='true'
    native.click();assert page.evaluate('backing.checked') is False and native.get_attribute('aria-checked')=='false'
    page.evaluate('backing.checked=true');assert native.get_attribute('aria-checked')=='true'
    page.evaluate('backing.disabled=true');page.wait_for_function("document.querySelector('.pg-native-switch-frame button').disabled")
    assert page.locator('#native').is_hidden() and page.get_by_role('checkbox').count()==1
    assert not errors,errors
    print(f'actual Graphite controls {width} {"dark" if dark else "light"} PASS',m)
    page.close()
  br.close()
if __name__=='__main__':main()
