#!/usr/bin/env python3
"""V4 shell and native view regression in actual pinned LuCI loader, DOM,
Poll/rpc/ui/form modules. Only authenticated RPC/CGI replies, installed menu
state and a separately named fixture native form are synthetic. No router,
network service, package installation or firmware operation is performed.

--staged may be repeated for real generated V4 module menu/assets before final
assembly; the repo overlay remains the source of this exact shell revision.
"""
from pathlib import Path
import argparse,copy,json,re,time,urllib.parse
from playwright.sync_api import sync_playwright
from graphite_shell_fixture import template_shell,translations
P=Path(__file__).resolve().parents[1]
O=P/'overlay'
B='admin/ponwrt/basic/'
HOME='admin/status/ponwrt-home'
LOGO='M4 28C9 26 11 17 15 10c4-7 12-1 18-7-2 12-5 14-13 14-4 0-5 10-9 13-2 2-4 2-8 2z'
CATEGORIES=['总览','光猫与上网','局域网','服务','系统']
# Test-only extension declaration is identical in shape to an ordinary
# installed luci-app's static menu JSON; denied sibling tests filtered ACL.
APP='admin/services/fixture-standard'
DENIED='admin/services/fixture-denied'
def node(tree,path):
    n=tree
    for p in path.split('/'):
        n=n.setdefault('children',{}).setdefault(p,{'children':{},'satisfied':True})
    return n
def merge_tree(root,staged):
    files={p.name:p for p in (root/'usr/share/luci/menu.d').glob('*.json') if not any(x in p.name for x in ('argon','aurora'))}
    for directory in [O,*staged]:
        files.update({p.name:p for p in (directory/'usr/share/luci/menu.d').glob('*.json') if not any(x in p.name for x in ('argon','aurora'))})
    tree={'children':{},'satisfied':True}
    for f in sorted(files.values(),key=lambda p:p.name):
        for route,prop in json.loads(f.read_text()).items():node(tree,route).update(prop,satisfied=True)
    # Old V3 compatibility wrapper is not part of V4; filtered menu state
    # here models the actual restored native APK plus generated V4 pages.
    for path in ('admin/system/compatibility','admin/network/wireless','admin/status/wireless','admin/status/channel_analysis','admin/network/switch-vlan'):
        node(tree,path)['satisfied']=False
    for path,allowed,name in [(APP,True,'Fixture standard extension'),(DENIED,False,'Fixture forbidden extension')]:
        node(tree,path).update(title=name,order=92,action={'type':'view','path':'fixture-native'},depends={'acl':['luci-app-fixture-standard']},satisfied=allowed)
    for required in [HOME,'admin/pon/status','admin/pon/setup','admin/pon/connections','admin/system/package-manager','admin/system/flash','admin/status/processes',
        B+'network/wan',B+'network/lan',B+'services/remote-access',B+'system/general',B+'system/backup']:
        n=node(tree,required)
        assert n.get('action'),f'Missing generated V4 menu {required}; supply the staged module tree with --staged'
    # VPN's real native parent has a firstchild page with existing ACL; no
    # added subgroup title. All service-like extensions share one flat group.
    node(tree,'admin/nas').update(title='Fixture storage group',action={'type':'firstchild'},satisfied=True)
    node(tree,'admin/nas/fixture-storage').update(title='Fixture storage extension',action={'type':'view','path':'fixture-native'},satisfied=True)
    node(tree,'admin/services/fixture-legacy').update(title='Fixture OpenClash',order=93,action={'type':'firstchild'},satisfied=True)
    node(tree,'admin/services/fixture-legacy/config').update(title='Fixture legacy configuration',action={'type':'call','module':'luci.dispatcher','function':'invoke_cbi_action','parameters':['fixture']},satisfied=True)
    return tree

# A real LuCI form.SectionValue is used to exercise shared Graphite CSS in an
# independently named fixture-only route. Unlike pre-assembled HTML it goes
# through native form rendering, binding, labels and section container markup.
NATIVE_FORM=r"""'use strict';
'require view';
'require form';
return view.extend({
 load(){return Promise.resolve();},
 render(){
   const map=new form.JSONMap({test:{value:'Long native input value',nested:'abc'}},'Fixture native supplied page');
   const s=map.section(form.NamedSection,'test','test','Native settings');
   const o=s.option(form.SectionValue,'nested',form.NamedSection,'test','test','Nested settings','Actual native SectionValue display');
   const sub=o.subsection;
   sub.option(form.Value,'value','Native text field','A real native field description; it must not be squeezed into the label column.');
   const r=s.option(form.Value,'text','Top-level value');
   return map.render().then(dom=>{dom.append(E('div',{'class':'fixture-notices'},['notice','info','success','warning','error','danger'].map(kind=>E('div',{'class':'alert-message '+kind},[E('strong',{},kind),E('p',{},'Native message text '+kind),E('a',{'href':'#'},'Details')]))));return dom;});
 },handleSave:null,handleSaveApply:null,handleReset:null
});"""
def main():
    p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--chromium',required=True);p.add_argument('--npu',type=Path,required=True)
    p.add_argument('--staged',type=Path,action='append',default=[]);p.add_argument('--native-only',action='store_true');p.add_argument('--chart-only',action='store_true');p.add_argument('--hardware-only',action='store_true');p.add_argument('--cpu-trial-only',action='store_true');p.add_argument('--pse-only',action='store_true');p.add_argument('--populate-chart',action='store_true',help='Capture a separately labelled synthetic 60s design close-up through the actual renderer');p.add_argument('--screenshots',type=Path);p.add_argument('--qemu',type=Path);a=p.parse_args()
    assert LOGO in (O/'usr/share/ucode/luci/template/themes/ponwrt/header.ut').read_text()
    # Verify the recovered, approved V2 path byte-for-byte, not merely a
    # replacement icon resembling the screenshot.
    native=a.rootfs/'www'
    original=merge_tree(a.rootfs,a.staged)
    assets=[O/'www',*(s/'www' for s in reversed(a.staged)),native]
    fixture={'mode':'ordinary','route':HOME,'plugin':'missing','deny':False,'shared':False,'theme':'dark','serial':0,'v6case':'default'}
    tree=copy.deepcopy(original);calls=[];errors=[];tick=0;pse_tick=0;terminal_tick=0
    clients={'02:00:00:00:00:01':{'name':'Fixture NAS','ip':'192.0.2.2','online':True,'port':'lan1','speed':2500},
      '02:00:00:00:00:02':{'name':'Fixture Phone','ip':'192.0.2.3','online':True,'port':'lan2','speed':1000},
      '02:00:00:00:00:03':{'name':'Fixture PS Vita','ip':'192.0.2.4','online':True,'port':'lan3','speed':1000}}
    ifaces=[{'interface':'wan','proto':'pppoe','device':'pon0.81','l3_device':'pppoe-wan','up':True,'ipv4-address':[{'address':'198.51.100.2','mask':32}],'route':[{'target':'0.0.0.0','mask':0}]},
      {'interface':'wan6','device':'pppoe-wan','l3_device':'pppoe-wan','up':True,'ipv6-prefix':[{'address':'2001:db8::','mask':60}],'route':[{'target':'::','mask':0}]},{'interface':'lan','device':'br-lan','l3_device':'br-lan','up':True}]
    devices={'pon0':{'present':True},'pon0.81':{'devtype':'vlan','parent':'pon0'},'pppoe-wan':{'present':True},'br-lan':{'bridge':True,'ports':['lan1','lan2']},'lan1':{},'lan2':{}}
    def respond(m):
        nonlocal tick,pse_tick,terminal_tick
        if m['method']=='list':return {'jsonrpc':'2.0','id':m.get('id'),'result':{}}
        _,obj,method,args=m['params'];args=args or {};calls.append((time.monotonic(),obj,method,args));d={};code=0
        if obj=='session' and method=='access':d={'access':True}
        elif obj=='system' and method=='board':d={'model':'Nokia XG-040G-MD','board_name':'nokia_xg-040g-md-ubi','hostname':'ponwrt-fixture','kernel':'6.18.67','system':'ARMv8','release':{'target':'airoha/an7581','description':'PonWrt SNAPSHOT'}}
        elif obj=='system' and method=='info':d={'memory':{'total':268435456,'available':171798691},'uptime':63732}
        elif obj=='luci' and method=='getFeatures':d={'ipv6':True,'apk':True}
        elif obj=='luci-rpc' and method=='getNetworkDevices':
            d=copy.deepcopy(devices)
            if fixture['shared']:d['pon0.85']={'devtype':'vlan','parent':'pon0'}
        elif obj=='network.interface' and method=='dump':
            rows=copy.deepcopy(ifaces)
            if fixture['v6case']=='split':
                rows[0]['route'].append({'target':'::','mask':0,'source':'2001:db8:100::/64'})
                rows[1]['up']=False
                rows.append({'interface':'wan_6','dynamic':True,'proto':'dhcpv6','l3_device':'pppoe-wan','up':True,'ipv6-address':[{'address':'2001:db8:100::2','mask':64}],'ipv6-prefix':[{'address':'2001:db8:200::','mask':60}]})
            if fixture['v6case']=='bridge':
                rows[0]['up']=False;rows[1]['up']=False
                rows.append({'interface':'pw_pon_bridge','proto':'none','device':'br-pw-pon','up':True})
            d={'interface':rows}
        elif obj=='ponwrt.wanvlan' and method=='switch_status':
            tick+=1
            d={'ok':True,'known':True,'sampled':tick*3,'boot_id':'fixture-boot','ports':[{'name':'pon0','role':'pon','ifindex':7,'carrier':'1','admin':'1','stats':{'rx_bytes':str(9007199254740993+tick*1500000),'tx_bytes':str(9007199254740993+tick*750000)}}]}
        elif obj=='ponwrt.terminals' and method=='snapshot':
            terminal_tick+=1
            d={'ok':True,'sampled':terminal_tick*5,'boot_id':'fixture-boot','complete':True,'flowComplete':True,'devices':[{'key':'br-lan/'+m,'device':'br-lan','mac':m,'flowCoverage':False} for m in clients],'flows':[{'key':'fixture-conntrack','device':'br-lan/02:00:00:00:00:01','path':'ordinary','up_bytes':str(9007199254740993+terminal_tick*125000),'down_bytes':str(9007199254740993+terminal_tick*250000)}]}
        elif obj=='network.device' and method=='status':
            tick+=1
            d={'present':True,'up':True,'link':{'carrier':True,'speed':2500,'duplex':'full'},'statistics':{'rx_bytes':12345678+tick*500000,'tx_bytes':3456789+tick*250000}}
        elif obj=='ponwrt.setup' and method=='status':
            d={'pon':{'registration':'O5','mode':'gpon','line':'operational'},'wan':{'up':'yes'}}
            if fixture['v6case']=='bridge':d['wan']={'up':'no','bridge_kind':'internet','bridge_port':'lan4','bridge_target':'pon0.81'}
        elif obj=='luci.airoha_npu':
            if method=='getStatus':d={'board_model':'Nokia XG-040G-MD','cpu_temp':62,'npu_loaded':True,'oc_available':False,'pon_link':True,'soc':'an7581'}
            if method=='getStatus' and a.cpu_trial_only:d.update(cpu_temp=49,cpu_max_freq=1200000,cpu_min_freq=500000,cpu_count=4,cpu_avail_governors='ondemand performance',cpu_avail_freqs='500000 1200000',cpu_governor='ondemand',cpufreq_writable=True,oc_available=True,oc_active=False,oc_min_mhz=1250,oc_max_mhz=1600,oc_step_mhz=50)
            if method=='getPpeEntries':d={'clients_meta':clients,'bound_count':2,'total_count':3,'entries':[{'index':1,'state':'BND','type':'IPv4 HNAPT','orig':'198.51.100.10:443->192.0.2.2:50001','new_flow':'198.51.100.10:443->192.0.2.2:50001','bytes':50000000+tick*500000},{'index':2,'state':'BND','type':'IPv4 HNAPT','orig':'198.51.100.20:443->192.0.2.3:50002','bytes':20000000+tick*250000}]}
            elif method=='getFrameEngine':d={'ts_ms':100000+tick*1000,'wan':{'iface':'pppoe-wan','phys_iface':'pon0.81','rx_bytes':100000000+tick*500000,'tx_bytes':10000000+tick*250000},'cpu_stat':{'total':1000+tick*100,'idle':700+tick*80,'softirq':30+tick*2},'lan_ports':{'lan1':{'rx_bytes':10000000+tick*200000,'tx_bytes':60000000+tick*500000},'lan2':{'rx_bytes':5000000+tick*60000,'tx_bytes':20000000+tick*250000}},'br_lan':{'rx_bytes':1000000+tick*40000,'tx_bytes':2000000+tick*200000}}
            if method=='getFrameEngine' and fixture['route']=='admin/status/npu':
                pse_tick+=1;d['ts_ms']=100000+pse_tick*1000
                if a.pse_only:d['ts_ms']=fixture.get('pse_ts_override',d['ts_ms'])
                d.update({'has_wifi':False,'gdm_meta':[{'id':1,'enabled':True,'pse_port':1,'label':'Fixture switch (lan2, lan3, lan4)'},{'id':2,'enabled':True,'pse_port':2,'label':'PON (pon0)'},{'id':4,'enabled':True,'pse_port':9,'label':'lan1 2.5G'}],
                    'pse_ports':[{'port':i,'iq':2 if i not in (4,8) else 0,'oq':0,'drops':0,'stalled':False} for i in (0,1,2,4,5,6,8,9)]})
                for i in (1,2,4):d['gdm'+str(i)]={'rx_bytes':1000000+tick*2000*i,'tx_bytes':1100000+tick*1000*i,'rx':10000+tick*25,'tx':11000+tick*30,'rx_drop':0,'tx_drop':0}
                if a.pse_only:
                    d['pse_ports'][0].update(drops=fixture.get('pse_drop',236),iq=fixture.get('pse_iq',2),oq=fixture.get('pse_oq',0))
                    d['gdm2']['rx_drop']=fixture.get('gdm_drop',17)
                    if fixture.get('pse_wifi'):
                        d['has_wifi']=True;d['pse_ports'].append({'port':7,'iq':120,'oq':0,'drops':0,'stalled':fixture.get('pse_stall',False)})
        elif obj=='ponwrt.connections' and method=='snapshot':
            d={'ok':True,'ts':1798400000,'start':0,'matched':27,'totals':{'total':27,'ipv4':20,'ipv6':7,'hw':2,'sw':0,'protocols':[{'id':6,'name':'TCP','count':20},{'id':17,'name':'UDP','count':7}],'states':{'ESTABLISHED':20}},'rows':[{'family':'ipv4','proto':6,'protocol':'TCP','state':'ESTABLISHED','original':{'src':'192.0.2.2','sport':40000,'dst':'198.51.100.3','dport':443},'reply':{'src':'198.51.100.3','sport':443,'dst':'203.0.113.7','dport':44000},'snat':True,'offload':'HW_OFFLOAD'}]}
        elif obj=='file' and method=='read':d={'data':'42'}
        elif obj=='file' and method=='list':
            # Native LuCI also lists its preload/ directory. The fictional
            # plugin belongs solely to view/plugins, never preload.
            if not args.get('path','').rstrip('/').endswith('/view/plugins'):d={'entries':[]}
            elif fixture['plugin']=='missing':code=4
            elif fixture['plugin']=='denied':code=6
            else:d={'entries':[{'name':'disabled-example.js','type':'file'}] if fixture['plugin']=='installed' else []}
        elif obj=='uci' and method=='get':d={'values':{'fixture':{'.type':'terminal','device':'br-lan','mac':'02:00:00:00:00:01','alias':'Fixture Studio NAS','icon':'nas'}} if args.get('config')=='ponwrt_terminals' else {}}
        elif obj=='uci' and method=='changes':d={'changes':{}}
        return {'jsonrpc':'2.0','id':m.get('id'),'result':[code,d]}
    tr=translations(a.qemu,a.rootfs) if a.qemu else None
    static={};npu_bytes=a.npu.read_bytes()
    if a.populate_chart:
        assert a.screenshots,'design screenshot requires screenshot destination'
        # Additional test-only entry point in served fixture bytes; source,
        # actual renderer and package on disk remain untouched.
        anchor=b"return view.extend({"
        assert npu_bytes.count(anchor)==1
        npu_bytes=npu_bytes.replace(anchor,b"window.fixtureDrawChart = pgDrawHistory;\n"+anchor,1)
    def html():
        route=fixture['route'];mod='view.airoha_npu.status' if route in (HOME,'admin/status/npu') else 'view.ponwrt.connections' if route=='admin/pon/connections' else 'view.fixture-native'
        env={'base_url':'/luci-static/resources','media':'/luci-static/ponwrt','resource':'/luci-static/resources','scriptname':'/cgi-bin/luci','pathinfo':'/'+route,'documentroot':'/www','requestpath':route.split('/'),'dispatchpath':route.split('/'),'pollinterval':5,'ubuspath':'/ubus/','sessionid':f"{fixture['serial']:032x}",'token':'fixture','nodespec':{'satisfied':True,'readonly':True},'apply_rollback':90,'apply_holdoff':4,'apply_timeout':5,'apply_display':2,'cgi_base':'/cgi-bin'}
        html=template_shell(O,env,mod,fixture['mode'],fixture['theme'])
        return html.replace('<script src="/luci-static/resources/cbi.js">','<script src="/fixture-translations.js"></script><script src="/luci-static/resources/cbi.js">') if tr else html
    def handler(r):
        u=urllib.parse.urlsplit(r.request.url);path=u.path
        if u.hostname!='ponwrt.test':return r.abort()
        if path in ('/fixture','/'):return r.fulfill(content_type='text/html; charset=utf-8',body=html())
        if path=='/fixture-translations.js' and tr:return r.fulfill(content_type='text/javascript; charset=utf-8',body=tr)
        if path=='/ubus/':
            req=json.loads(r.request.post_data);reply=[respond(x) for x in req] if isinstance(req,list) else respond(req)
            return r.fulfill(content_type='application/json',body=json.dumps(reply))
        if path=='/cgi-bin/luci/admin/menu':return r.fulfill(content_type='application/json',body=json.dumps(tree))
        if path=='/luci-static/resources/view/fixture-native.js':return r.fulfill(content_type='text/javascript',body=NATIVE_FORM)
        if path=='/luci-static/resources/view/airoha_npu/status.js':return r.fulfill(content_type='text/javascript',body=npu_bytes)
        if path.startswith('/luci-static/'):
            if path not in static:
                rel=path.lstrip('/')
                f=next((d/rel for d in assets if (d/rel).is_file()),None)
                static[path]=None if not f else ('text/javascript' if f.suffix=='.js' else 'text/css' if f.suffix=='.css' else 'image/svg+xml' if f.suffix=='.svg' else 'application/octet-stream',f.read_bytes())
            hit=static[path]
            if hit:return r.fulfill(content_type=hit[0],body=hit[1])
        return r.fulfill(status=404,body='')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        context=browser.new_context(viewport={'width':1440,'height':1000});context.route('**/*',handler)
        page=context.new_page();page.set_default_timeout(60000);page.on('pageerror',lambda e:errors.append(str(e)))
        def load(mode,plugin,route=HOME,denied=False,shared=False,v6case='default'):
            nonlocal tree,tick
            tree=copy.deepcopy(original);node(tree,'admin/pon/calibration')['satisfied']=not denied
            fixture.update(mode=mode,plugin=plugin,route=route,deny=denied,shared=shared,theme='dark',serial=fixture['serial']+1,v6case=v6case);calls.clear();tick=0
            page.goto('http://ponwrt.test/fixture')
            page.wait_for_selector('#pg-navigation .pg-group-toggle');page.wait_for_selector('#view .pg-page-header')
        def link(path):return page.locator('#pg-navigation .pg-nav-link[href$="/'+path+'"]')
        def category(name):return page.locator('#pg-navigation').get_by_role('button',name=name,exact=True)
        def assert_categories():
            assert page.locator('#pg-navigation .pg-group-toggle').count()==5
            assert page.locator('#pg-navigation .pg-group-toggle').evaluate_all('xs=>xs.map(x=>x.getAttribute("aria-label"))')==CATEGORIES
            paths=page.locator('#pg-navigation .pg-group-toggle svg path').evaluate_all('xs=>xs.map(x=>x.getAttribute("d"))')
            assert len(paths)==5 and len(set(paths))==5
            assert page.locator('#pg-navigation .pg-group-toggle svg:visible').count()==5
            assert page.locator('#pg-navigation .pg-nav-link svg').count()==0
            assert page.locator('.pg-logo svg path').get_attribute('d')==LOGO
            assert page.locator('.pg-brand-text small').inner_text()=='Graphite'
            assert page.locator('#pg-global-actions > *').count()==3
            for label in ('查找功能','切换界面模式','深色主题','浅色主题'):
                assert page.locator('#pg-global-actions').get_by_role('button',name=label,exact=True).count()==1
        def screenshot(name,full=False):
            if a.screenshots:
                a.screenshots.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(a.screenshots/name),full_page=full)
        def check_rate():
            # The exact same emitted sample is formatted differently (home may
            # use Kbps/Gbps); compare physical source and numeric precision.
            page.wait_for_function("document.querySelector('#pg-down')?.textContent!=='—' && document.querySelector('#pg-sidebar-bottom .pg-side-kpi strong')?.textContent!=='—'")
            rates=page.evaluate("""()=>{let x=['pg-down','pg-up'].map((id,i)=>{const v=Number(document.getElementById(id).textContent),u=document.getElementById(id+'-unit').textContent;const m=u.startsWith('G')?1000:u.startsWith('K')?.001:1;const s=Number(document.querySelectorAll('#pg-sidebar-bottom .pg-side-kpi strong')[i].textContent.split(' ')[0]);return [v*m,s]});return x}""")
            assert all(abs(h-s)<.11 for h,s in rates),rates
            assert 'pon0' in page.locator('#pg-down-source').inner_text()
            assert page.locator('#pg-sidebar-bottom .pg-side-meter-source').inner_text().endswith('pon0')
            q=page.evaluate("L.require('poll').then(p=>p.queue.map(x=>({interval:x.i,fn:x.fn.name})))")
            assert len([x for x in q if x['interval']==1])==1,q
            assert [x for x in q if x['interval']==1][0]['fn']=='tick',q
            before=len([x for x in calls if x[1:3]==('ponwrt.wanvlan','switch_status')])
            page.wait_for_timeout(6300)
            readings=[x for x in calls if x[1:3]==('ponwrt.wanvlan','switch_status')]
            assert 1<=len(readings)-before<=3,(before,len(readings),q)
            assert all(x[3]=={} for x in readings),readings
            # The expensive NPU and interface inventory must not be sampled at 1 Hz.
            inventory=[x[0] for x in calls if x[1:3]==('luci-rpc','getNetworkDevices')]
            assert inventory and all(y-x>=9 for x,y in zip(inventory,inventory[1:])),inventory
            assert len([x for x in calls if x[1:3]==('luci.airoha_npu','getPpeEntries')])<=len(readings)+1,calls
        def chart_layout(stacked=False):
            dims=page.evaluate("""()=>{const box=e=>{let r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height,r.bottom]};return [box(document.querySelector('.pg-traffic-card')),box(document.querySelector('.pg-health-card'))]}""")
            traffic,health=dims
            if stacked:assert abs(traffic[2]-health[2])<=2 and health[1]>=traffic[4],dims
            else:assert abs(traffic[2]/health[2]-1.62)<.02 and abs(traffic[1]-health[1])<2 and abs(traffic[4]-health[4])<2,dims
            return dims
        def chart_history():
            # Force the real native pause/resume event; sampler resets history.
            # Observe actual monotonic samples through a test subscription; no
            # replacement or acceleration of production poll/counter code.
            page.evaluate("""Promise.all([L.require('ponwrt.wan-sampler'),L.require('poll')]).then(([w,p])=>{p.stop();window.fixtureSample=null;window.fixtureWanOff=w.subscribe(s=>window.fixtureSample=s);p.start()})""")
            page.wait_for_function("window.fixtureSample?.history?.length>=2 && document.querySelector('#pg-trend .pg-series-down')")
            measure=page.evaluate("""()=>{const h=window.fixtureSample.history,t1=h.at(-1).t,t0=t1-60000,g=document.querySelector('#pg-trend .pg-chart-grid');const x0=+g.getAttribute('x1'),x1=+g.getAttribute('x2');const pts=[...document.querySelector('#pg-trend .pg-series-down').getAttribute('d').matchAll(/[ML]([0-9.]+) [0-9.]+/g)].map(q=>+q[1]);const expected=h.filter(s=>s.t>=t0).map(s=>x0+(s.t-t0)/60000*(x1-x0));let ticks=[...document.querySelectorAll('#pg-trend .pg-chart-time')].map(e=>e.textContent);return {span:t1-h[0].t,pts,expected,x0,x1,ticks,gradients:[...document.querySelectorAll('#pg-trend linearGradient')].map(e=>[e.id,[...e.querySelectorAll('stop')].map(s=>+s.getAttribute('stop-opacity'))]),fills:[...document.querySelectorAll('#pg-trend .pg-chart-area')].map(e=>e.getAttribute('fill'))}}""")
            assert 0<measure['span']<30000,measure
            assert len(measure['pts'])==len(measure['expected']) and all(abs(x-y)<=.11 for x,y in zip(measure['pts'],measure['expected'])),measure
            assert measure['pts'][0]>(measure['x0']+measure['x1'])/2 and abs(measure['pts'][-1]-measure['x1'])<=.11,measure
            seconds=lambda t:sum(int(v)*m for v,m in zip(t.split(':'),(3600,60,1)))
            assert len(measure['ticks'])==5 and (seconds(measure['ticks'][-1])-seconds(measure['ticks'][0]))%86400==60,measure
            assert set(x[0] for x in measure['gradients'])=={'pg-area-d','pg-area-u'} and all(x[1][0]>0 and x[1][-1]==0 for x in measure['gradients'])
            assert set(measure['fills'])=={'url(#pg-area-d)','url(#pg-area-u)'}
            page.wait_for_function("document.querySelector('#pg-cpu').textContent==='20%' && document.querySelector('#pg-ram').textContent==='36%'")
            assert page.locator('#pg-ram-label').inner_text()=='RAM · 92 / 256 MiB'
            assert page.locator('#pg-uptime').inner_text()=='0 天 17:42'
            assert page.locator('#pg-cpu-bar').evaluate("e=>e.parentElement.dataset.unknown==='false'") and page.locator('#pg-ram-bar').evaluate("e=>e.parentElement.dataset.unknown==='false'")
            print('PASS true last 60s axis / partial monotonic chart',measure,'equal desktop card bounds',chart_layout(),flush=True)
            page.evaluate("window.fixtureWanOff?.()")
        def hardware_overflow():
            return page.evaluate('''()=>({width:innerWidth,scroll:document.documentElement.scrollWidth, nodes:[...document.querySelectorAll('#view *')].filter(e=>e.getBoundingClientRect().width>0&&(e.getBoundingClientRect().right>innerWidth+2||e.scrollWidth>e.clientWidth+2)&&getComputedStyle(e).display!=='none').map(e=>({tag:e.tagName,cls:String(e.className),id:e.id,w:e.getBoundingClientRect().width,r:e.getBoundingClientRect().right,scroll:e.scrollWidth,client:e.clientWidth,text:e.textContent.slice(0,80)})).slice(0,70)})''')
        if a.pse_only:
            load('ordinary','missing','admin/status/npu')
            page.wait_for_function("document.querySelectorAll('#anpu-pse-matrix .anpu-pse-cell').length===8")
            # 236 lifetime drops at mount must not set any error state.
            def healthy(color,delta=None,hot=0):
                js="([color,delta,hot])=>{const h=document.querySelector('#anpu-pse-health'),k=document.querySelector('#anpu-kpi-drops');return h?.style.color===color&&document.querySelectorAll('.anpu-pse-hot').length===hot&&(delta===null||k?.textContent.includes(delta))}"
                page.wait_for_function(js,arg=[color,delta,hot],timeout=12000)
            muted='var(--anpu-muted)';ok='var(--anpu-ok)';err='var(--anpu-err)'
            healthy(muted,'236',0)
            assert page.locator('#anpu-kpi-drops').evaluate("(e)=>e.style.color")!=err
            assert 'anpu-badge-err' not in page.locator('#anpu-cdm4-chip').get_attribute('class')
            # Poll control is the same user-facing setting; no source hooks.
            page.locator('.anpu-sec-btn[data-sec="3"]').click()
            healthy(ok,'236',0)
            fixture['pse_drop']=241;fixture['gdm_drop']=19
            healthy(err,'241',1)
            assert page.locator('#anpu-kpi-drops').evaluate("(e)=>e.style.color")==err
            assert '5' in page.locator('#anpu-pse-matrix .anpu-pse-hot .anpu-pse-drops').inner_text()
            assert 'anpu-badge-err' in page.locator('#anpu-cdm4-chip').get_attribute('class')
            healthy(ok,'241',0)
            assert page.locator('#anpu-kpi-drops').evaluate("(e)=>e.style.color")!=err
            assert 'anpu-badge-err' not in page.locator('#anpu-cdm4-chip').get_attribute('class')
            fixture['pse_drop']=7;fixture['gdm_drop']=1;healthy(muted,'7',0);healthy(ok,'7',0)
            # Both ingress and egress occupancy independently alert.
            fixture['pse_iq']=64;healthy(err,'7',1)
            page.get_by_text('IQ 64',exact=True).wait_for()
            fixture['pse_iq']=2;fixture['pse_oq']=64
            page.get_by_text('OQ 64',exact=True).wait_for();healthy(err,'7',1)
            fixture['pse_oq']=0;healthy(ok,'7',0)
            fixture['pse_wifi']=True;fixture['pse_stall']=True;healthy(err,'7',0)
            fixture['pse_stall']=False;healthy(ok,'7',0)
            fixture['pse_wifi']=False
            for w in (1440,768,390):
                page.set_viewport_size({'width':w,'height':900});page.wait_for_timeout(200)
                g=hardware_overflow();assert g['scroll']<=w+2,g
                screenshot(f'pse-stable-{w}.png',True)
            assert not errors,errors
            assert not any(obj=='luci.airoha_npu' and method.startswith(('set','test','arm','confirm','stop')) for _,obj,method,_ in calls)
            print('PASS actual native PSE frontend: initial 236 muted, stable healthy, +5 red and stable recovery, GDM stable/increase/reset, PSE reset baseline, IQ/OQ congested, P7 stall, responsive 1440/768/390',flush=True)
            browser.close();return
        if a.cpu_trial_only:
            load('ordinary','missing','admin/status/npu')
            page.locator('#anpu-root').wait_for()
            assert page.locator('#anpu-advanced-oc').count()==0
            load('pro','missing','admin/status/npu')
            oc=page.locator('#anpu-advanced-oc');oc.wait_for()
            slider=oc.locator('input[type=range]')
            assert slider.count()==1 and slider.is_disabled()
            assert slider.get_attribute('min')=='1200' and slider.get_attribute('max')=='1400' and slider.get_attribute('step')=='50'
            assert slider.input_value()=='1200'
            assert oc.locator('#anpu-oc-current-max').inner_text()=='1200 MHz' and oc.locator('#anpu-oc-temperature').inner_text()=='49 °C'
            assert not oc.locator('button,input[type=number],input[type=checkbox]').count()
            assert page.locator('#ponwrt-oc-stress').count()==0
            for width in (2560,1440,768,390):
                page.set_viewport_size({'width':width,'height':960})
                for theme in ('深色主题','浅色主题'):
                    page.get_by_role('button',name=theme,exact=True).click();page.wait_for_timeout(200)
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
                    if a.screenshots:
                        a.screenshots.mkdir(parents=True,exist_ok=True);oc.screenshot(path=str(a.screenshots/f'cpu-slider-{width}-{theme}.png'))
            assert not errors,errors
            assert not any(obj=='luci.airoha_npu' and method.startswith(('set','test','arm','confirm','stop')) for _,obj,method,_ in calls)
            print('PASS actual LuCI CPU professional preview: 4 widths x 2 themes, 1200–1400/50, legacy flag cannot authorize, no ordinary or raw PLL UI/RPC',flush=True)
            browser.close();return
        if a.hardware_only:
            load('ordinary','missing','admin/status/npu')
            page.wait_for_function("document.querySelectorAll('#anpu-pse-matrix .anpu-pse-cell').length===8 && document.querySelectorAll('#anpu-wifi-bands .anpu-band-card').length===3")
            for w in (1440,768,390):
                page.set_viewport_size({'width':w,'height':900});page.wait_for_timeout(200)
                g=hardware_overflow();assert g['scroll']<=w+2,g;print('PASS hardware viewport',w,g['scroll'],flush=True)
                screenshot(f'v5-hardware-debug-{w}.png',True)
            browser.close();return
        if not a.native_only:
            load('ordinary','missing');assert_categories()
            for suffix in ('network/wan','network/lan','services/remote-access','system/general','system/backup'):assert link(B+suffix).count()==1,suffix
            for path in (APP,DENIED,'admin/status/processes','admin/pon/setup',B+'system/packages','admin/system/package-manager'):assert link(path).count()==0,path
            assert link('admin/pon/connections').count()==1
            assert link(B+'system/printer').count()==0
            page.wait_for_selector('.pg-client-row');assert page.locator('.pg-client-row').count()>=2
            page.wait_for_function("document.getElementById('pg-pon').textContent.includes('O5')")
            assert page.locator('#pg-home-state').inner_text().strip()=='本地链路就绪'
            assert '委派前缀' in page.locator('#pg-ipv6').inner_text() and '有路由' in page.locator('#pg-ipv6').inner_text()
            if a.populate_chart:
                page.wait_for_function("document.querySelector('#pg-cpu').textContent==='20%' && document.querySelector('#pg-ram').textContent==='36%'")
                page.evaluate("L.require('poll').then(p=>p.stop())")
                # All 60 timestamp-valid samples are within this fixture
                # document's actual monotonic time origin.
                page.wait_for_function("performance.now() >= 60000",timeout=90000)
                page.evaluate("""()=>{const now=performance.now();const h=Array.from({length:60},(_,i)=>({t:now-(59-i)*1000,d:18+5*Math.sin(i/3)+11*Math.exp(-((i-19)**2)/17)+15*Math.exp(-((i-44)**2)/14),u:4+2*Math.sin(i/4)+4*Math.exp(-((i-20)**2)/13)+5*Math.exp(-((i-46)**2)/10)}));window.fixtureDrawChart({valid:true,binding:{name:'pon0',kind:'physical'},history:h})}""")
                chart_layout()
                a.screenshots.mkdir(parents=True,exist_ok=True)
                for theme in ('dark','light'):
                    page.get_by_role('button',name='深色主题' if theme=='dark' else '浅色主题').click()
                    assert page.locator('#pg-trend .pg-chart-area').count()==2
                    page.locator('.pg-home-split').screenshot(path=str(a.screenshots/f'v4-fixture-filled-chart-{theme}.png'))
                print('PASS additional 60 timestamp-valid synthetic points through actual chart renderer (isolated design close-up only)',flush=True)
                assert not errors,errors
                browser.close();return
            check_rate();print('PASS actual native shared 1s WAN sampling and category/logo/basic menu',flush=True)
            chart_layout();chart_history()
            page.wait_for_function("Array.from(document.querySelectorAll('.pg-client-rates')).some(e=>e.textContent.includes('部分流量') && /(?:600\\s*K[bB]|0\\.60?\\s*M[bB])/i.test(e.textContent))",timeout=18000)
            assert any('暂无统计' in v for v in page.locator('.pg-client-rates').all_text_contents())
            print('PASS shared measured client rate and unknown non-measured client',flush=True)
            screenshot('v4-basic-home-dark.png',True)
            if a.chart_only:
                page.evaluate('window.sameDocument=1');page.get_by_role('button',name='切换界面模式').click()
                assert page.evaluate("window.sameDocument===1 && localStorage.getItem('ponwrt.mode')==='pro'")
                assert_categories();chart_layout();screenshot('v4-pro-home-dark.png',True)
                page.get_by_role('button',name='浅色主题').click();screenshot('v4-pro-home-light.png',True)
                for w in (768,390):
                    page.set_viewport_size({'width':w,'height':900})
                    page.wait_for_function("getComputedStyle(document.querySelector('.pg-home-split')).gridTemplateColumns.split(' ').length===1")
                    chart_layout(True);assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
                    screenshot(f'v4-home-chart-{w}.png',True)
                assert not errors,errors
                browser.close();print('PASS V4 updated chart + health paired desktop/mobile browser fixtures',flush=True);return
            # Device aliases/icons are centrally edited on the new terminal page only.
            page.wait_for_function("document.querySelector('#pg-client-list')?.textContent.includes('Fixture Studio NAS')")
            assert not page.get_by_role('button',name='更换图标').count()
            assert page.locator('#pg-client-list .pg-client-row').filter(has_text='Fixture Studio NAS').locator('svg').count()>=1
            page.get_by_role('button',name='查找功能',exact=True).click()
            page.get_by_role('searchbox',name='查找功能',exact=True).fill('备份')
            assert page.locator('.pg-search-results a[href$="/'+B+'system/backup"]').count()==1
            page.get_by_role('button',name=re.compile(r'^(Close|关闭)$')).click()
            page.evaluate('window.sameDocument=1')
            page.get_by_role('button',name='切换界面模式').click()
            assert page.evaluate("window.sameDocument===1 && localStorage.getItem('ponwrt.mode')==='pro'")
            assert_categories()
            for path in (APP,'admin/services/fixture-legacy','admin/network/network','admin/system/flash','admin/system/package-manager','admin/status/processes','admin/pon/connections'):assert link(path).count()==1,path
            assert link(DENIED).count()==0 and not page.locator('#pg-navigation .pg-nav-link[href*="/admin/ponwrt/basic/"]').count()
            assert page.locator('#pg-sidebar-bottom .pg-side-stats').count()==1
            assert len([x for x in page.evaluate("L.require('poll').then(p=>p.queue.map(x=>x.i))") if x==1])==1
            category('服务').click();assert link(APP).is_visible() and link('admin/services/fixture-legacy').is_visible()
            assert link('admin/vpn/zerotier').count()==1 and link('admin/vpn/zerotier').is_visible()
            assert not page.locator('.pg-nav-subgroup').filter(has_text=re.compile(r'^VPN$',re.I)).count()
            assert page.locator('.pg-nav-subgroup').count()==0
            assert link('admin/nas/fixture-storage').is_visible()
            page.get_by_role('button',name='芯片端口',exact=True).click()
            assert page.get_by_role('button',name='芯片端口',exact=True).evaluate("e=>e.classList.contains('anpu-pill-on')")
            page.get_by_role('button',name='终端视图',exact=True).click()
            screenshot('v4-pro-home-dark.png',True)
            # Compact category keyboard and pointer access: no child icon fallback,
            # a category click expands the rail and that specific group's links.
            page.locator('#pg-drawer').click()
            assert page.locator('.pg-shell').evaluate("e=>e.classList.contains('pg-compact')")
            assert page.locator('#pg-navigation .pg-group-toggle:visible').count()==5
            assert page.locator('#pg-navigation .pg-nav-link:visible').count()==0
            screenshot('v4-pro-compact.png')
            category('服务').focus();page.keyboard.press('Enter')
            assert not page.locator('.pg-shell').evaluate("e=>e.classList.contains('pg-compact')")
            assert category('服务').get_attribute('aria-expanded')=='true' and link(APP).is_visible()
            category('服务').click();assert category('服务').get_attribute('aria-expanded')=='false'
            category('服务').focus();page.keyboard.press('Space');assert category('服务').get_attribute('aria-expanded')=='true'
            page.get_by_role('button',name='切换界面模式').click();assert page.evaluate("window.sameDocument===1 && localStorage.getItem('ponwrt.mode')==='ordinary'")
            assert link(APP).count()==0 and link(B+'system/backup').count()==1
            page.get_by_role('button',name='浅色主题').click();assert page.evaluate("document.documentElement.dataset.darkmode==='false'");screenshot('v4-basic-home-light.png',True)
            page.get_by_role('button',name='深色主题').click()
            page.locator('#pg-drawer').click()
            assert page.locator('.pg-shell').evaluate("e=>e.classList.contains('pg-compact')")
            for width in (768,390):
                page.set_viewport_size({'width':width,'height':900})
                page.wait_for_function("!document.querySelector('.pg-shell').classList.contains('pg-compact')")
                chart_layout(True)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2')
                page.locator('#pg-drawer').click();assert page.locator('.pg-shell').evaluate("e=>e.classList.contains('pg-open')")
                assert_categories()
                screenshot(f'v4-basic-mobile-menu-{width}.png')
                page.keyboard.press('Escape');assert not page.locator('.pg-shell').evaluate("e=>e.classList.contains('pg-open')")
            print('PASS home switches, category keyboard/pointer compact rail, responsive mobile menus',flush=True)
            page.set_viewport_size({'width':1440,'height':1000})
            page.wait_for_function("document.querySelector('.pg-shell').classList.contains('pg-compact')")
            page.locator('#pg-drawer').click()
            load('ordinary','missing',v6case='split')
            page.wait_for_function("document.querySelector('#pg-ipv6')?.textContent.includes('公网地址')")
            assert page.locator('#pg-ipv6').inner_text()=='公网地址 · 有路由'
            assert 'wan_6' in page.locator('#pg-ipv6').get_attribute('title')
            assert page.locator('#pg-ipv6').get_attribute('data-tone')=='good'
            screenshot('v5-basic-ipv6.png')
            load('ordinary','missing',v6case='bridge')
            page.wait_for_function("document.querySelector('#pg-home-state')?.textContent.includes('桥接接口就绪')")
            assert page.locator('#pg-ipv6').inner_text()=='下级路由器'
            assert page.locator('#pg-ipv4').inner_text()=='下级路由器'
            assert page.locator('#pg-wan').inner_text()=='桥接已启用'
            screenshot('v5-basic-bridge.png')
            for mode in ('ordinary','pro'):
                load(mode,'missing','admin/pon/connections')
                page.wait_for_selector('.pcn-table tbody tr')
                assert link('admin/pon/connections').count()==1
                assert page.evaluate("localStorage.getItem('ponwrt.mode')")==mode
                assert page.locator('.pcn-metric').count()==5 and page.locator('.pcn-table tbody tr').count()==1
                assert page.get_by_label('状态',exact=True).is_visible()==(mode=='pro')
                assert all(c[3].get('limit',25)<=25 for c in calls if c[1:3]==('ponwrt.connections','snapshot'))
                screenshot('v5-'+mode+'-connections.png')
            def hardware_layout(stacked=False):
                page.wait_for_selector('.pg-hardware-trends')
                page.wait_for_function("document.querySelectorAll('#anpu-pse-matrix .anpu-pse-cell').length===8 && document.querySelectorAll('#anpu-wifi-bands .anpu-band-card').length===3")
                dims=page.evaluate('''()=>{const b=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height,r.bottom]};return [b(document.querySelector('.pg-hardware-trend')),b(document.querySelector('.pg-hardware-port-stack')),b(document.querySelector('.anpu-trend-box'))]}''')
                chart,stack,inner=dims
                if stacked:assert stack[1]>=chart[4] and abs(chart[2]-stack[2])<2,dims
                else:assert abs(chart[1]-stack[1])<=1 and abs(chart[4]-stack[4])<=1 and inner[3]>=250,dims
                return dims
            load('ordinary','missing','admin/status/npu')
            assert page.locator('#anpu-advanced-oc').count()==0 and page.locator('#ponwrt-oc-stress').count()==0
            print('PASS V5 Basic hardware equal row geometry',hardware_layout(),flush=True)
            screenshot('v5-basic-hardware.png',True)
            if a.screenshots:page.locator('.pg-hardware-trends').screenshot(path=str(a.screenshots/'v5-basic-hardware-trends.png'))
            page.set_viewport_size({'width':390,'height':900});hardware_layout(True)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
            page.set_viewport_size({'width':1440,'height':1000})
            load('pro','missing','admin/status/npu')
            print('PASS V5 Pro hardware equal row geometry',hardware_layout(),flush=True)
            page.wait_for_selector('#anpu-advanced-oc summary')
            card=page.locator('.anpu-grid-2 > .anpu-card').nth(1)
            before=card.bounding_box()['height']
            page.locator('#anpu-advanced-oc summary').click()
            assert abs(before-card.bounding_box()['height'])<2
            assert page.locator('#ponwrt-oc-stress canvas').evaluate('e=>e.hidden&&getComputedStyle(e).display==="none"')
            assert page.locator('.pg-page-header h2').inner_text()=='硬件与性能'
            screenshot('v4-pro-hardware-expanded.png')
        load('ordinary','missing','admin/pon/status')
        assert page.locator('#view .pg-page-actions').get_by_role('link',name='首次配置向导',exact=True).count()==1,page.locator('#view').inner_text()
        assert link('admin/pon/setup').count()==0
        load('pro','installed','admin/pon/status')
        assert page.locator('#view .pg-page-actions').get_by_role('link',name='首次配置向导',exact=True).count()==0
        assert link('admin/system/plugins').count()==1,page.locator('#pg-navigation').inner_text()
        load('pro','missing','admin/pon/config',denied=True)
        assert link('admin/pon/calibration').count()==0
        assert page.locator('#view .pg-page-actions').get_by_role('link',name='校准与身份分区恢复',exact=True).count()==0
        print('PASS optical wizard Basic-only and native plugin/ACL visibility',flush=True)
        load('pro','empty',APP)
        assert link(APP).count()==1 and link(DENIED).count()==0 and link('admin/system/plugins').count()==0
        # WCAG text/background contrast using final rendered CSS colors;
        # canvas converts color-mix/sRGB to actual 8-bit sRGB coordinates.
        contrast="""()=>{const rgb=s=>{const c=document.createElement('canvas');c.width=c.height=1;const x=c.getContext('2d');x.fillStyle=s;x.fillRect(0,0,1,1);return [...x.getImageData(0,0,1,1).data].slice(0,3)};const lum=c=>c.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);return [...document.querySelectorAll('.fixture-notices .alert-message')].map(e=>{let bg=lum(rgb(getComputedStyle(e).backgroundColor));return [e.className,...[e,e.querySelector('p'),e.querySelector('strong'),e.querySelector('a')].map(t=>{let fg=lum(rgb(getComputedStyle(t).color));return (Math.max(bg,fg)+.05)/(Math.min(bg,fg)+.05)})]})}"""
        for mode in ('dark','light'):
            page.get_by_role('button',name='深色主题' if mode=='dark' else '浅色主题').click()
            ratios=page.evaluate(contrast)
            assert len(ratios)==6 and all(min(x[1:])>=4.5 for x in ratios),(mode,ratios)
            geometry=page.evaluate("""()=>[...document.querySelectorAll('#view .cbi-value>.cbi-section')].map(e=>[e.clientWidth,e.parentElement.clientWidth,e.scrollWidth])""")
            assert geometry and all(w>=par*.9 and scroll<=w+2 for w,par,scroll in geometry),(mode,geometry)
            screenshot(f'v4-native-form-alert-{mode}.png',True)
        load('ordinary','missing',shared=True)
        page.wait_for_function("document.getElementById('pg-down-source').textContent.includes('pppoe-wan')")
        assert '可能低估' in page.locator('#pg-down-source').inner_text()
        assert 'pppoe-wan' in page.locator('#pg-sidebar-bottom .pg-side-meter-source').inner_text()
        assert not any(obj=='luci.airoha_npu' and method.startswith(('set','test','arm','confirm','stop')) for _,obj,method,_ in calls)
        assert not errors,errors
        browser.close()
    print('PASS V4 actual LuCI class/DOM/form/Poll loader: five category icons, exact V2 logo, native third-party ACL route, Basic-only wizard/navigation, same-document home mode switch, accessible compact rail, mobile resize, shared 1s WAN poll/source, native alerts dark/light contrast and full-width SectionValue')
if __name__=='__main__':main()
