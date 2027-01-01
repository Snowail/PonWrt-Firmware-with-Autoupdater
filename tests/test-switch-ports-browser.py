#!/usr/bin/env python3
"""Actual native LuCI class loader + V5 Graphite shell, isolated hardware/RPC
fixture. No probes, commands or configuration writes reach a real device."""
import argparse,copy,json,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
from graphite_shell_fixture import template_shell,complete_menu

ROUTE='admin/network/switch-ports'
MOD='view.ponwrt.switch-ports'
DIAG='admin/pon/connection-diagnostics'
DIAGMOD='view.ponwrt.connection-diagnostics'

def port(name,role,index,carrier,inside,**kw):
    return {'name':name,'role':role,'ifindex':index,'carrier':carrier,'admin':'1','operstate':'up' if carrier=='1' else 'down','bridge':inside,'mtu':1500,'stats':{'rx_bytes':'9007199254740993','tx_bytes':'1024','rx_packets':'44','tx_packets':'8','rx_errors':'0','rx_dropped':'1','tx_dropped':'0'},**kw}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--rootfs',type=Path,required=True)
    p.add_argument('--staged',type=Path,required=True)
    p.add_argument('--shared',type=Path,required=True)
    p.add_argument('--chromium',required=True)
    p.add_argument('--screenshots',type=Path)
    a=p.parse_args()
    staged=a.staged/'www';shared=a.shared/'www';native=a.rootfs/'www'
    menu=complete_menu(a.rootfs,a.staged)
    sample={'ok':True,'known':True,'sampled':100.0,'ports':[port('lan1','lan',11,'1',True,speed=2500,duplex='full'),port('lan2','lan',12,'0',True),port('lan3','lan',13,'0',True),port('lan5','lan',15,'1',False,speed=1000,duplex='full'),port('pon0','pon',19,'1',False,optical={'state':'registered','active_mode':'xgpon','configured_mode':'xgpon'})],'config':{'editable':True,'igmp':'default','stp':'0','runtime':{'igmp':'0','stp':'0'}},'pending':False}
    fixture={'sample':copy.deepcopy(sample),'route':ROUTE,'readonly':False,'mode':'ordinary','trial':None,'expected':None,'pending':{},'uncertain':False,'mirror_available':True,'mirror_supported':True,'mirror_acl':True,'mirror_active':False,'mirror_error':False}
    calls=[];errors=[]
    sid='a'*32
    def respond(x):
        if x['method']=='list':return {'jsonrpc':'2.0','id':x.get('id'),'result':{}}
        _,obj,m,args=x['params'];args=args or {};calls.append((obj,m,args));out={}
        if obj=='session' and m=='access':
            if args.get('object')=='ponwrt.mirror':
                assert set(args)=={'scope','object','function'} and args['scope']=='ubus' and args['function'] in ('status','start','stop'),args
                out={'access':fixture['mirror_acl'] and (args['function']=='status' or not fixture['readonly'])}
            else:out={'access':not fixture['readonly']}
        elif obj=='uci' and m=='changes':out={'changes':fixture['pending']}
        elif obj=='uci' and m=='get':out={'values':{}}
        elif obj=='luci' and m=='getFeatures':out={'firewall4':True,'ipv6':True,'wifi':False}
        elif obj=='ponwrt.mirror' and m=='status':
            out={'ok':True,'supported':fixture['mirror_supported'],'available':fixture['mirror_available'],'active':fixture['mirror_active'],'state':'hardware' if fixture['mirror_active'] else 'disabled','pairs':[{'source':'lan1','dest':'lan2'},{'source':'lan2','dest':'lan1'}] if fixture['mirror_available'] else []}
            if fixture['mirror_active']:out.update(source='lan1',dest='lan2',direction='ingress')
        elif obj=='ponwrt.mirror' and m=='start':
            assert not fixture['readonly'] and args=={'source':'lan1','dest':'lan2','direction':'ingress','confirm':'mirror-own-network'}
            if fixture['mirror_error']:out={'ok':False,'error':'hardware'}
            else:fixture['mirror_active']=True;out={'ok':True}
        elif obj=='ponwrt.mirror' and m=='stop':
            assert not fixture['readonly'] and args=={};fixture['mirror_active']=False;out={'ok':True}
        elif obj=='ponwrt.wanvlan' and m=='switch_status':
            assert args=={'include_optical':'1'},args
            out=copy.deepcopy(fixture['sample'])
        elif obj=='ponwrt.wanvlan' and m=='switch_preview':
            assert set(args)=={'igmp','stp'}
            assert all(v in ('keep','1','0') for v in args.values())
            fixture['expected']=copy.deepcopy(args)
            c=fixture['sample']['config']
            plan={k:{'old':c[k],'target':c[k] if args[k]=='keep' else args[k]} for k in ('igmp','stp')}
            plan['change']=any(v['old']!=v['target'] for v in plan.values())
            out={'ok':True,'plan':plan,'expect':'b'*32}
        elif obj=='ponwrt.wanvlan' and m=='switch_apply':
            assert not fixture['readonly'] and not fixture['trial']
            assert args=={**fixture['expected'],'expect':'b'*32}
            if fixture['uncertain']:out={'ok':False,'error':'rpc_apply'}
            else:
                fixture['trial']=copy.deepcopy(fixture['sample']['config'])
                for k in ('igmp','stp'):
                    if args[k]!='keep':
                        fixture['sample']['config'][k]=args[k];fixture['sample']['config']['runtime'][k]=args[k]
                fixture['sample']['config'].update(editable=False,reason='pending')
                fixture['sample']['pending']=True
                out={'ok':True,'token':sid,'seconds':90}
        elif obj=='ponwrt.wanvlan' and m in ('confirm','rollback'):
            assert args=={'token':sid} and fixture['trial']
            if m=='rollback':fixture['sample']['config']=fixture['trial']
            else:fixture['sample']['config'].update(editable=True)
            fixture['trial']=None;fixture['sample']['pending']=False
            out={'ok':True}
        elif obj=='ponwrt.diagnostics' and m=='tools':out={'ok':True,'tools':{'ping':True,'ping6':True,'traceroute':True,'traceroute6':True,'dig':True,'iperf3':True}}
        elif obj=='ponwrt.diagnostics' and m=='run':out={'ok':True,'code':0,'output':'fixture throughput output <b>not HTML</b>'}
        elif obj=='system' and m=='board':out={'model':'Fixture','board_name':'fixture','release':{'version':'fixture'}}
        elif obj=='system' and m=='info':out={'memory':{'total':256*1048576,'available':160*1048576},'uptime':64000}
        elif obj=='network.interface' and m=='dump':out={'interface':[]}
        elif obj=='luci-rpc':out={}
        return {'jsonrpc':'2.0','id':x.get('id'),'result':[0,out]}
    def html():
        r=fixture['route'];env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+r,'documentroot':'/www','requestpath':r.split('/'),'dispatchpath':r.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':'fixture','token':'fixture','nodespec':{'satisfied':True,'readonly':fixture['readonly']},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2}
        return template_shell(a.shared,env,MOD if r==ROUTE else DIAGMOD,fixture['mode'])
    def handler(r):
        u=urllib.parse.urlsplit(r.request.url);path=u.path
        if u.hostname!='ponwrt.test':return r.abort()
        if path=='/fixture':return r.fulfill(content_type='text/html; charset=utf-8',body=html())
        if path=='/ubus/':
            batch=json.loads(r.request.post_data);out=[respond(x) for x in batch] if isinstance(batch,list) else respond(batch)
            return r.fulfill(content_type='application/json',body=json.dumps(out))
        if path=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(menu))
        if path.startswith('/luci-static/'):
            rel=path.lstrip('/')
            choices=[shared/rel,staged/rel,native/rel] if path in ('/luci-static/ponwrt/style.css','/luci-static/resources/ponwrt/page.js','/luci-static/resources/ponwrt/icons.js','/luci-static/resources/menu-ponwrt.js') else [staged/rel,shared/rel,native/rel]
            f=next((x for x in choices if x.is_file()),None)
            if f:return r.fulfill(content_type='text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',body=f.read_bytes())
        return r.fulfill(status=404,body='')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        ctx=browser.new_context();ctx.route('**/*',handler)
        def openpage(width=1440,ro=False,mode='ordinary',route=ROUTE,custom=False,mirror_acl=True,mirror_available=True,mirror_supported=True):
            fixture.update(sample=copy.deepcopy(sample),readonly=ro,route=route,mode=mode,trial=None,expected=None,pending={},uncertain=False,mirror_acl=mirror_acl,mirror_available=mirror_available,mirror_supported=mirror_supported,mirror_active=False,mirror_error=False)
            if custom:fixture['sample']['config'].update(editable=False,reason='switch_custom')
            calls.clear();q=ctx.new_page();q.on('pageerror',lambda e: errors.append(str(e)));q.set_viewport_size({'width':width,'height':950});q.set_default_timeout(20000);q.goto('http://ponwrt.test/fixture');q.wait_for_selector('.pg-page-header h2')
            return q
        def btn(q,label):return q.get_by_role('button',name=label,exact=True)
        def writes():return [x for x in calls if x[0]=='ponwrt.wanvlan' and x[1] in ('switch_apply','confirm','rollback') or x[0]=='uci' and x[1] in ('set','add','delete','apply','commit') or x[0]=='ponwrt.diagnostics' and x[1]=='run']
        def read(q):
            btn(q,'重新读取').click()
            q.wait_for_function("!Array.from(document.querySelectorAll('button')).find(b=>b.textContent==='重新读取').disabled")
        q=openpage()
        q.locator('[data-port=lan1]').wait_for();q.wait_for_timeout(300)
        assert q.locator('.pg-page-header h2').count()==1
        assert q.locator('.pg-switch-port').count()==5
        assert '2.5 Gb/s' in q.locator('[data-port=lan1]').inner_text() and '全双工' in q.locator('[data-detail-port=lan1]').inner_text()
        assert 'XG-PON' in q.locator('[data-port=pon0]').inner_text() and '已注册' in q.locator('[data-port=pon0]').inner_text()
        q.locator('[data-port=pon0]').click();assert q.locator('[data-detail-port=pon0]').count()==1
        pd=q.locator('[data-detail-port=pon0]')
        assert '光接入制式' in pd.inner_text() and '10 / 2.5 Gb/s' in pd.inner_text() and '双工' not in pd.inner_text()
        for mode,label,nominal in [('gpon','GPON','2.5 / 1.25 Gb/s'),('xgspon','XGS-PON','10 / 10 Gb/s')]:
            fixture['sample']['ports'][-1]['optical']={'state':'registered','active_mode':mode,'configured_mode':mode}
            read(q);assert label in pd.inner_text() and nominal in pd.inner_text()
        fixture['sample']['ports'][-1]['optical']={'state':'registering','active_mode':'xgpon','configured_mode':'xgpon'}
        read(q);assert '注册中' in pd.inner_text() and '10 / 2.5 Gb/s' not in pd.inner_text()
        fixture['sample']['ports'][-1]['optical']={'state':'inactive','configured_mode':'xgspon'}
        read(q);assert '配置：XGS-PON' in pd.inner_text() and '10 / 10 Gb/s' not in pd.inner_text()
        fixture['sample']['ports'][-1].pop('optical')
        read(q);assert '未知' in pd.inner_text() and 'Gb/s' not in pd.locator('.pg-switch-main').inner_text()
        fixture['sample']['ports'][-1]['optical']={'state':'registered','active_mode':'xgpon','configured_mode':'xgpon'}
        read(q);assert q.locator('[data-port=pon0]').get_attribute('aria-pressed')=='true'
        assert '流量统计来自 Linux 网络设备' not in q.locator('#view').inner_text() and not q.get_by_text('专业接口 / 设备设置',exact=True).count()
        if a.screenshots:
            a.screenshots.mkdir(parents=True,exist_ok=True);q.locator('.pg-switch-detail').screenshot(path=str(a.screenshots/'switch-pon-xgpon.png'))
        q.locator('[data-port=lan1]').click();assert q.locator('.pg-switch-detail').count()==1
        assert '0 / 未知' in q.locator('[data-detail-port=lan1]').inner_text()
        fixture['sample']['config'].update(stp='1',runtime={'igmp':'0','stp':'1','stp_engine':'userspace','querier':'0'})
        fixture['sample']['ports'][0]['stp_port_state']='blocking'
        read(q);assert '用户态 STP / RSTP' in q.locator('#view').inner_text() and '本地组播查询器' in q.locator('#view').inner_text()
        assert '已阻塞' in q.locator('[data-port=lan1]').inner_text() and '生成树阻塞此端口' in q.locator('[data-detail-port=lan1]').inner_text()
        assert q.get_by_role('switch',name='STP · 生成树协议',exact=True).get_attribute('aria-checked')=='true'
        fixture['sample']['config']=copy.deepcopy(sample['config']);fixture['sample']['ports'][0].pop('stp_port_state');read(q)
        assert not writes()
        assert q.locator('a[href$="/admin/network/switch-ports"]').count()>=1, 'missing Basic sidebar link'
        # Exact u64 counters beyond JS safe integer; render rate from positive delta.
        fixture['sample']['sampled']+=3.0;fixture['sample']['ports'][0]['stats']['rx_bytes']='9007199255115993'
        read(q);assert '1.00 Mb/s' in q.locator('[data-detail-port=lan1]').inner_text()
        fixture['sample']['sampled']+=3.0;fixture['sample']['ports'][0]['stats']['rx_bytes']='8'
        read(q);assert '1.00 Mb/s' not in q.locator('[data-detail-port=lan1]').inner_text() and '未知' in q.locator('[data-detail-port=lan1] .pg-switch-traces').inner_text()
        fixture['sample']['sampled']+=3.0;fixture['sample']['ports'][0]['ifindex']=999;fixture['sample']['ports'][0]['stats']['rx_bytes']='10000000'
        read(q);assert '未知' in q.locator('[data-detail-port=lan1] .pg-switch-traces').inner_text()
        # Automatic native poll re-reads only telemetry. A dirty draft, focus,
        # and the original action DOM must survive repeated samples.
        dirty=q.get_by_role('switch',name='IGMP Snooping · 组播侦听',exact=True)
        dirty.click();assert dirty.get_attribute('aria-checked')=='true' and q.locator('.pg-state-chip:visible').filter(has_text='待应用').count()==1
        assert not q.get_by_text('保存配置',exact=True).count()
        btn(q,'重新读取').focus()
        q.evaluate("""()=>{const bar=document.querySelector('.pg-switch-page .pg-toolbar-row');
          const read=[...bar.querySelectorAll('button')].find(x=>x.textContent.trim()==='重新读取');
          window.__toolbar={bar,read,updates:0,child:0};
          new MutationObserver(rs=>{for(const r of rs){if(r.type==='childList')window.__toolbar.child++;if(r.target===read&&r.attributeName==='disabled')window.__toolbar.updates++;}}).observe(bar,{subtree:true,attributes:true,attributeFilter:['disabled'],childList:true});
        }""")
        before=len([x for x in calls if x[1]=='switch_status']);q.wait_for_function("window.L && !!document.querySelector('.pg-switch-grid')")
        q.wait_for_timeout(7000)
        assert len([x for x in calls if x[1]=='switch_status'])>before
        assert q.evaluate("""()=>{const t=window.__toolbar,b=[...t.bar.querySelectorAll('button')].find(x=>x.textContent.trim()==='重新读取');return b===t.read&&!b.disabled&&document.activeElement===b&&t.updates===0&&t.child===0}""")
        assert dirty.get_attribute('aria-checked')=='true' and not btn(q,'预览变更').is_disabled()
        assert q.locator('.pg-state-chip:visible').filter(has_text='待应用').count()==1
        # Temporary error disables mutation but never destroys the draft.
        saved=copy.deepcopy(fixture['sample'])
        fixture['sample']={'ok':False};read(q)
        assert dirty.get_attribute('aria-checked')=='true' and dirty.is_disabled()
        fixture['sample']=saved;read(q)
        assert dirty.get_attribute('aria-checked')=='true' and not dirty.is_disabled()
        # No pending changes and explicit two acknowledgements before any apply.
        fixture['pending']={'network':[['set','fixture','x','1']]}
        btn(q,'预览变更').click();assert not writes() and not q.get_by_role('button',name='试用 90 秒',exact=True).count()
        fixture['pending']={}
        btn(q,'预览变更').click();btn(q,'试用 90 秒').wait_for();assert not writes()
        btn(q,'试用 90 秒').click();assert 'IGMP Snooping' in q.locator('.modal').inner_text() and 'STP · 生成树协议' not in q.locator('.modal').inner_text();btn(q,'开始试用').click();assert not writes()
        q.locator('.modal input[type=checkbox]').nth(0).check();btn(q,'开始试用').click();assert not writes()
        q.locator('.modal input[type=checkbox]').nth(1).check();btn(q,'开始试用').click()
        btn(q,'立即撤销').wait_for()
        assert not q.locator('.pg-state-chip:visible').filter(has_text='待应用').count()
        assert len(writes())==1 and writes()[0][1]=='switch_apply';assert writes()[0][2]=={'igmp':'1','stp':'keep','expect':'b'*32}
        btn(q,'立即撤销').click();btn(q,'立即撤销').wait_for(state='hidden');assert writes()[-1][1]=='rollback'
        q.get_by_role('switch',name='STP · 生成树协议',exact=True).click();btn(q,'预览变更').click();btn(q,'试用 90 秒').click()
        q.locator('.modal input[type=checkbox]').nth(0).check();q.locator('.modal input[type=checkbox]').nth(1).check();btn(q,'开始试用').click();btn(q,'已验证，保留更改').click();btn(q,'已验证，保留更改').wait_for(state='hidden')
        assert writes()[-1][1]=='confirm' and fixture['sample']['config']['stp']=='1'
        assert not q.locator('.pg-state-chip:visible').filter(has_text='待应用').count()
        if a.screenshots:
            a.screenshots.mkdir(parents=True,exist_ok=True);q.evaluate('window.scrollTo(0,0); document.documentElement.scrollTop=0; document.body.scrollTop=0');q.wait_for_timeout(150)
            q.screenshot(path=str(a.screenshots/'switch-1440.png'))
            q.screenshot(path=str(a.screenshots/'switch-full-1440.png'),full_page=True)
            q.get_by_role('button',name='浅色主题',exact=True).click();q.wait_for_timeout(100)
            assert q.locator('html').get_attribute('data-darkmode')=='false'
            q.screenshot(path=str(a.screenshots/'switch-light-1440.png'),full_page=True)
        q.close()
        for ro,custom,mode in [(True,False,'ordinary'),(False,True,'ordinary'),(False,False,'pro')]:
            q=openpage(390,ro,mode,custom=custom);q.locator('[data-port=lan1]').wait_for();q.wait_for_timeout(300)
            assert q.evaluate('document.documentElement.scrollWidth <= innerWidth + 2')
            group=q.locator('.pg-switch-page .pg-toolbar-row').first
            assert group.evaluate("""el=>{const s=getComputedStyle(el);return parseFloat(s.rowGap)>=8&&parseFloat(s.columnGap)>=8}""")
            boxes=[btn(q,label).bounding_box() for label in ['重新读取','预览变更']]
            a1,b1=boxes;gap=max(b1['x']-(a1['x']+a1['width']),a1['x']-(b1['x']+b1['width']),b1['y']-(a1['y']+a1['height']),a1['y']-(b1['y']+b1['height']))
            assert gap>=7,boxes
            assert btn(q,'预览变更').is_disabled()
            if custom:assert '当前使用高级桥接或 VLAN 布局' in q.locator('#view').inner_text()
            if custom:
                fixture['sample']['config']['reason']='switch_runtime';read(q)
                assert '暂时无法读取 br-lan 实际交换状态' in q.locator('#view').inner_text() and '当前使用高级桥接或 VLAN 布局' not in q.locator('#view').inner_text()
            if ro or custom:assert q.get_by_label('STP · 生成树协议',exact=True).is_disabled()
            assert not writes()
            if a.screenshots and ro:
                q.screenshot(path=str(a.screenshots/'switch-390.png'),full_page=True)
                q.get_by_role('button',name='浅色主题',exact=True).click();q.wait_for_timeout(100)
                assert q.locator('html').get_attribute('data-darkmode')=='false' and q.evaluate('document.documentElement.scrollWidth <= innerWidth + 2')
                q.screenshot(path=str(a.screenshots/'switch-light-390.png'),full_page=True)
            q.close()
        q=openpage(390);q.locator('[data-port=lan1]').wait_for();fixture['sample']={'ok':False};read(q);assert q.locator('.pg-switch-port').count()==0 and '状态暂不可读' in q.locator('#view').inner_text()
        fixture['sample']={'ok':True,'known':False,'ports':[],'config':{'editable':False,'reason':'switch_board'}};read(q);assert btn(q,'预览变更').is_disabled() and '端口信息读取失败，请刷新。' in q.locator('#view').inner_text();assert not writes();q.close()
        for mode in ('ordinary','pro'):
            q=openpage(390,mode=mode,route=DIAG);q.get_by_label('工具',exact=True).select_option('iperf3')
            q.get_by_label('测试目标',exact=True).fill('iperf.authorized.test')
            q.get_by_label('服务端端口',exact=True).fill('5202');q.get_by_label('TCP 目标速率上限',exact=True).select_option('100M');q.get_by_label('方向',exact=True).select_option('down')
            btn(q,'运行').click();assert not writes()
            q.get_by_label('测试授权',exact=True).check();q.get_by_label('TCP 目标速率上限',exact=True).select_option('1G');assert not q.get_by_label('测试授权',exact=True).is_checked()
            q.get_by_label('TCP 目标速率上限',exact=True).select_option('100M');q.get_by_label('测试授权',exact=True).check();btn(q,'运行').click();q.get_by_text('fixture throughput output <b>not HTML</b>',exact=False).wait_for()
            assert len(writes())==1 and writes()[0][2]=={'tool':'iperf3','target':'iperf.authorized.test','family':'4','rr':'A','port':'5202','rate':'100M','direction':'down','accept':True}
            assert q.locator('pre b').count()==0 and not q.get_by_label('测试授权',exact=True).is_checked()
            assert q.evaluate('document.documentElement.scrollWidth <= innerWidth + 2')
            q.close()
        # Shared mirror section exists in both modes, without a separate menu.
        assert 'port-mirror' not in menu['children']['admin']['children']['network']['children']
        for width,mode in [(1440,'ordinary'),(390,'pro')]:
            q=openpage(width,mode=mode)
            assert q.get_by_role('heading',name='端口镜像',exact=True).count()==1
            q.get_by_label('来源端口').select_option('lan1');q.get_by_label('目标端口').select_option('lan2');q.get_by_label('方向',exact=True).select_option('ingress')
            btn(q,'启动镜像').click();btn(q,'取消').click();assert not [x for x in calls if x[:2]==('ponwrt.mirror','start')]
            fixture['mirror_error']=True;btn(q,'启动镜像').click();btn(q,'确认启动').click();q.get_by_text('此端口组合暂不支持硬件镜像，请更换来源或目标端口。').wait_for()
            fixture['mirror_error']=False;btn(q,'启动镜像').click();btn(q,'确认启动').click();q.get_by_text('硬件镜像运行中').wait_for()
            assert btn(q,'停止镜像').is_enabled()
            if a.screenshots:q.screenshot(path=str(a.screenshots/f'mirror-{width}.png'),full_page=True)
            btn(q,'停止镜像').click();q.get_by_text('镜像已停止。').wait_for()
            assert btn(q,'启动镜像').is_enabled() and q.evaluate('document.documentElement.scrollWidth <= innerWidth + 2')
            q.close()
        q=openpage(390,ro=True);assert btn(q,'启动镜像').is_disabled();q.close()
        q=openpage(390,mirror_available=False);assert not btn(q,'启动镜像').is_visible() and q.get_by_text('本机未检测到可用于镜像的同芯片物理端口。').is_visible();q.close()
        q=openpage(390,mirror_available=False,mirror_supported=False);assert q.get_by_role('heading',name='端口镜像',exact=True).count()==0 and q.locator('[data-port=lan1]').count()==1;q.close()
        q=openpage(390,mirror_acl=False);assert q.get_by_role('heading',name='端口镜像',exact=True).count()==0 and q.locator('[data-port=lan1]').count()==1;q.close()
        assert not errors,errors
        browser.close()
        print('PASS real LuCI loader + native Graphite shell: Basic switch menu, true varying ports/u64/reset/changed-ifindex and live poll, unknown/stale handling, 2 acknowledgments, rollback and keep, mobile/read-only/custom refusal; Basic/Pro explicit bounded iperf3 client authorization.')
if __name__=='__main__':main()
