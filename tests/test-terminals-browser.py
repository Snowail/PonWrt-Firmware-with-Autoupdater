#!/usr/bin/env python3
"""Real Chromium with actual pinned LuCI DOM + Graphite modules, synthetic RPC only."""
import argparse,json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];RES=ROOT/'overlay/www/luci-static/resources'
BOOT="""async (sources)=>{
const baseclass={extend:x=>x},E=(...a)=>LuCI.prototype.dom.create(...a),L={url:(...p)=>'/'+p.join('/'),resource:p=>'/r/'+p,env:{resource_version:'fixture'},hasViewPermission:()=>!window._fixture?.readonly};
const _=x=>x,dom=LuCI.prototype.dom,ui={showModal:(title,els)=>{document.querySelector('#dlg').replaceChildren(E('h3',{},title),...els.filter(Boolean));document.querySelector('#dlg').showModal()},hideModal:()=>document.querySelector('#dlg').close(),addNotification:(p,e)=>document.querySelector('#notice').replaceChildren(e),changes:{displayStatus:()=>{},init:async()=>{},confirm:()=>{}}};
const mk=(name,deps)=>new Function(...Object.keys(deps),sources[name])(...Object.values(deps));
const common={baseclass,E,L,_,ui,dom},icons=mk('icons',common),page=mk('page',{...common,icons}),controls=mk('controls',{...common,icons}),net=mk('network-page',{...common,page,icons});
const sec=(t,n,o)=>({'.type':t,'.name':n,...o}),state={ponwrt_terminals:[sec('defaults','main',{}),sec('terminal','alias',{mac:'02:11:22:33:44:01',device:'br-lan',alias:'Home NAS',icon:'nas'}),sec('terminal','phone',{mac:'02:11:22:33:44:05',device:'br-lan',alias:'iPhone'}),sec('terminal','sensor',{mac:'02:11:22:33:44:06',device:'br-lan',alias:'lunarsensor'})],network:[sec('interface','lan',{proto:'static',device:'br-lan',ipaddr:'10.0.0.1',netmask:'255.255.255.0'}),sec('interface','guest',{proto:'static',device:'br-guest',ipaddr:'10.1.0.1',netmask:'255.255.255.0'})],dhcp:[sec('dhcp','lan',{interface:'lan'}),sec('dhcp','guest',{interface:'guest'}),sec('host','nas',{mac:['02:11:22:33:44:01'],ip:'10.0.0.20',hostid:'1234',leasetime:'infinite'})],firewall:[sec('zone','lan',{name:'lan',network:['lan']}),sec('zone','wan',{name:'wan',network:['wan','wan6'],masq:'1'})],dropbear:[sec('dropbear','main',{Port:'22'})],uhttpd:[sec('uhttpd','main',{listen_http:['0.0.0.0:80'],listen_https:['0.0.0.0:443']})]};
window._calls=[];window._fixture={missing:false,tick:0,...(window._nextFixture||{})};window._nextFixture=null;if(_fixture.overridePhone)state.ponwrt_terminals.find(r=>r['.name']==='phone').icon=_fixture.overridePhone;let now=100000;Date.now=()=>now;
const d={key:'br-lan/02:11:22:33:44:01',device:'br-lan',network:'lan',mac:'02:11:22:33:44:01',ips:['10.0.0.20','2001:db8::1','2001:db8:2345:6789:abcd:ef01:2345:6789','fd12:3456:789a::1234','fe80::a'],ports:['lan1'],routerPort:'lan1',sharedUplink:true,uplinkKnown:true,uplink:{kind:'switch',name:'Fixture Switch',mac:'02:11:22:33:44:a0',peerPort:'Port 6'},separate:false,state:'reachable',count:2,flowCoverage:false};
const g={key:'br-guest/02:11:22:33:44:02',device:'br-guest',network:'guest',mac:'02:11:22:33:44:02',ips:['10.1.0.20'],ports:['lan3'],routerPort:'lan3',sharedUplink:false,uplinkKnown:false,separate:true,state:'learned',count:0,flowCoverage:true};
if(_fixture.hardwareIdle)d.state='learned';
if(_fixture.dhcp6Lease)state.dhcp.find(r=>r['.name']==='lan').dhcpv6='server';
if(_fixture.fresh){state.network=state.network.filter(x=>x['.name']!=='guest');state.dhcp=state.dhcp.filter(x=>x.interface!=='guest');}
if(_fixture.legacyPlan){
 state.network=[sec('device','brlan',{name:'br-lan',type:'bridge',ports:['lan1','lan2','lan3','lan4']}),...state.network.filter(x=>x['.name']!=='guest')];
 state.dhcp=[sec('dnsmasq','main',{interface:['lan','zerotier'],localservice:'1'}),...state.dhcp.filter(x=>x.interface!=='guest')];
 state.firewall.unshift(sec('defaults','defaults',{input:'REJECT',forward:'REJECT',output:'ACCEPT'}));
 for(const o of _fixture.legacyPlan){if(o.action==='add')state[o.config].push(sec(o.type,o.name,o.values));else if(o.action==='set')Object.assign(state[o.config].find(x=>x['.name']===o.section),o.values);else throw Error('unexpected fixture op');}
 if(_fixture.legacyActive)Object.assign(g,{key:'br-pw-guest.30/'+g.mac,device:'br-pw-guest.30',network:'guest_pw',ips:['192.168.30.20'],ports:['lan2'],routerPort:'lan2'});
}
if(_fixture.forgetTx){
 state.ponwrt_terminals.push(sec('attachment','attach',{mac:d.mac,device:d.device,ingress:'lan1',uplink:'Fixture Switch',parent:'AP',remote_port:'1'}));
 state.firewall.push(sec('redirect','ref',{dest_ip:'10.0.0.20',name:'NAS rule'}));
}
window._beforeConfig=JSON.stringify(state);window._currentConfig=()=>JSON.stringify(state);
const ext=(id,name,port='lan1')=>({key:'br-lan/02:11:22:33:44:'+id,device:'br-lan',network:'lan',mac:'02:11:22:33:44:'+id,ips:['10.0.0.'+Number(id)],ports:[port],routerPort:port,sharedUplink:true,uplinkKnown:false,separate:false,state:'reachable',count:1,flowCoverage:false,name});
const more=[ext('03','TP-LINK AP'),ext('04','Workstation-A'),ext('05','iPhone'),ext('06','lunarsensor')];
const direct=[ext('11','Home NAS','lan1'),ext('12','Workstation-A','lan2'),ext('13','Mini PC','lan3'),ext('14','Workstation','lan4')];
const unknown={...ext('08','Unknown endpoint'),routerPort:undefined,ports:[],state:'seen'};
const localPhone={...ext('19','Local phone'),routerPort:undefined,ports:['phy0-ap0'],wifi:'phy0-ap0',state:'associated'};
const extraDevices=()=>Array.from({length:_fixture.large||0},(_,i)=>({...ext((i+20).toString(16).padStart(2,'0'),'Device '+(i+1)),ips:['10.0.0.'+(i+40)]}));
const directRate=[[125000,4062500],[500000,5375000],[62500,1437500],[12500,250000]];
const portData=()=>({ok:true,known:true,sampled:now/1000,ports:[1,2,3,4].map(i=>({name:'lan'+i,role:'lan',ifindex:10+i,carrier:i===1||_fixture.direct?'1':'0',admin:'1',speed:i===1?2500:_fixture.direct?1000:null,stats:{rx_bytes:String(1000+_fixture.tick*(_fixture.direct?directRate[i-1][0]:i===1?237500:0)),tx_bytes:String(2000+_fixture.tick*(_fixture.direct?directRate[i-1][1]:i===1?5450000:0))}}))});
window._graph=window._graph||{revision:0,nodes:[]};
window._delta={};const rpc={declare:s=>(...args)=>{_calls.push([s.object,s.method,args]);if(s.object==='uci'&&s.method==='changes')return Promise.resolve({changes:_delta});if(s.object==='session')return Promise.resolve(true);if(s.object==='ponwrt.topology'){const ports={lan1:true,lan2:true,lan3:true,lan4:true};if(s.method==='save'){if(args[0]!==_graph.revision)return Promise.resolve({ok:false,error:'stale'});_graph={revision:_graph.revision+1,nodes:JSON.parse(args[1]),positions:JSON.parse(args[2]||'{}')};}const rawPos=_graph.positions;const positions=Array.isArray(rawPos)?rawPos:rawPos&&Object.keys(rawPos).length?rawPos:[];return Promise.resolve({ok:true,..._graph,positions,ports});}if(s.object==='ponwrt.wanvlan'&&s.method==='switch_status')return Promise.resolve(_fixture.badPorts?{ok:false}:portData());if(s.method==='getDHCPLeases')return Promise.resolve({dhcp_leases:[],dhcp6_leases:_fixture.dhcp6Lease?[{macaddr:d.mac,ip6addrs:['2001:db8::1/128','fd12:3456:789a::1234/128']}]:[]});if(s.method==='getHostHints')return Promise.resolve({[g.mac]:{name:'<img src=x onerror=window._pwn=1>'},...Object.fromEntries([...more,...direct,localPhone,unknown,...extraDevices()].map(d=>[d.mac,{name:d.name}]))});if(s.method==='get_status')return Promise.resolve({rules:[{proto:'TCP',extport:55000,intaddr:'10.0.0.20',intport:443,descr:'Test current mapping'}]});if(s.method==='getPpeEntries')return Promise.resolve({entries:[],bound_count:0});if(s.method==='snapshot')return _fixture.missing?Promise.reject(new Error('unavailable')):Promise.resolve({ok:true,complete:true,flowComplete:true,...(_fixture.hardware?{hardwareAccounting:{available:true,enabled:_fixture.hardware==='on',state:_fixture.hardware==='on'?'valid':'off',owners:1,capacity:96},...(_fixture.hardware==='on'?{boot_id:'fixture-boot',hardware:{scope:'routed_ipv4_nat_pon_lan1_hw',epoch:'123',sampled:now/1000,rows:[{device:d.key,mac:d.mac,slot:1,up_bytes:String(1000+(_fixture.hardwareIdle?0:_fixture.tick)*5000000),down_bytes:String(1000+(_fixture.hardwareIdle?0:_fixture.tick)*10000000)}]}}:{})}:{}),lan6:['2001:db8::1','2001:db8:2345:6789::1','fd12:3456:789a::1'],devices:_fixture.offlineTarget?[g]:_fixture.direct?[...direct,...extraDevices()]:_fixture.demoOnly?[d,...more,...(_fixture.wifi==='up'?[localPhone]:[]),...(_fixture.unknown?[unknown]:[]),...extraDevices()] :_fixture.extra?[d,g,...more,...extraDevices()]:_fixture.fresh||(_fixture.legacyPlan&&!_fixture.legacyActive)?[d]:[d,g],topology:_fixture.direct?{lldp:'unavailable',ports:[1,2,3,4].map(i=>({port:'lan'+i,learned:1,shared:false}))}:{lldp:'ready',...(_fixture.wifi?{localAp:{state:_fixture.wifi,radios:2,interfaces:_fixture.wifi==='up'?['phy0-ap0']:[]}}:{}),ports:[{port:'lan1',learned:2,shared:true,uplinkKnown:true,neighbor:d.uplink},{port:'lan3',learned:1,shared:false}]},flows:[...(_fixture.wifi==='up'?[{device:localPhone.key,key:'local-fixture',up:100+_fixture.tick*62500,down:100+_fixture.tick*500000}]:[]),...(_fixture.direct?direct.map((x,i)=>({device:x.key,key:'direct-'+i,up:100+_fixture.tick*directRate[i][0],down:100+_fixture.tick*directRate[i][1]})):[]),{device:d.key,key:'fixture',up:100+_fixture.tick*125000,down:100+_fixture.tick*4062500},...more.map((x,i)=>({device:x.key,key:'flow-'+i,up:100+_fixture.tick*(i===2?112500:0),down:100+_fixture.tick*(i===2?1387500:0)}))]});return Promise.resolve({});}};
const record=(c,row)=>{(_delta[c]||= []).push(row);};
const uci={load:async()=>{},sections:c=>state[c],unload:()=>{},
 remove:(c,id)=>{state[c]=state[c].filter(r=>r['.name']!==id);record(c,['remove',id]);},
 unset:(c,id,k)=>{delete state[c].find(r=>r['.name']===id)[k];record(c,['remove',id,k]);},
 set:(c,id,k,v)=>{state[c].find(r=>r['.name']===id)[k]=v;record(c,['set',id,k,v]);},
 save:async()=>{}};
const request={request:async(url)=>{_calls.push(['request',url,[]]);return {status:204};}};
const cfg=mk('config',{...common,uci,rpc,net,page,controls,request}),fw=mk('firewall-model',{...common,cfg,dns:{}}),trafficModel=mk('traffic-model',common),traffic=mk('traffic-sampler',{...common,rpc,model:trafficModel,performance:{now:()=>now}}),model=mk('terminals-model',{...common,cfg,fw,icons,traffic:trafficModel}),topology=mk('topology-model',{...common,traffic:trafficModel}),topologyEditor=mk('topology-editor',{...common,rpc,icons,controls,net,M:topology});
// Production schedules this exact first refresh at 100 ms, independently
// from the poll registration. In the synthetic fixture run that same callback
// deterministically before the first explicit tick; otherwise a real timer
// can replace card DOM during a locator geometry/drag/touch action.
const settle=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
let refreshFn=null,initial=null;
const poll={add:(fn,n)=>{refreshFn=fn;window._period=n;window._tick=async()=>{now+=5000;_fixture.tick++;await fn();await settle();}}};
const view=mk('terminals',{...common,view:baseclass,rpc,poll,page,icons,controls,net,cfg,model,topologyEditor,topologyModel:topology,traffic});
const data=await view.load(),nativeTimeout=window.setTimeout;
window.setTimeout=function(fn,ms,...args){if(fn===refreshFn&&ms===100){if(initial)throw Error('duplicate initial fixture refresh');initial=()=>fn(...args);return 0;}return nativeTimeout.call(window,fn,ms,...args);};
try{document.querySelector('#view').replaceChildren(view.render(data));}finally{window.setTimeout=nativeTimeout;}
if(!initial)throw Error('initial fixture refresh not scheduled');
await initial();await settle();
}"""
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',required=True,type=Path);p.add_argument('--chromium',required=True);p.add_argument('--screenshot-dir',type=Path);a=p.parse_args()
 native=a.rootfs/'www/luci-static';paths={'traffic-model':'ponwrt/traffic-model.js','traffic-sampler':'ponwrt/traffic-sampler.js','icons':'ponwrt/icons.js','page':'ponwrt/page.js','controls':'ponwrt/controls.js','network-page':'ponwrt/network-page.js','config':'ponwrt/basic/config.js','firewall-model':'ponwrt/basic/firewall-model.js','terminals-model':'ponwrt/basic/terminals-model.js','topology-model':'ponwrt/basic/topology-model.js','topology-editor':'ponwrt/topology-editor.js','terminals':'view/ponwrt/terminals.js'}
 sources={k:(RES/v).read_text() for k,v in paths.items()}
 assets={'/luci.js':(native/'resources/luci.js').read_text(),'/bootstrap.css':(native/'bootstrap/cascade.css').read_text(),'/graphite.css':(RES.parent/'ponwrt/style.css').read_text(),'/r/ponwrt/network.css':(RES/'ponwrt/network.css').read_text(),'/r/ponwrt/topology.css':(RES/'ponwrt/topology.css').read_text()}
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage']);pg=b.new_page(viewport={'width':1440,'height':900},device_scale_factor=1.5);pg.set_default_timeout(6000);errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
  def route(r):
   from urllib.parse import urlsplit
   u=urlsplit(r.request.url)
   if u.hostname!='terminals.test':return r.abort()
   if u.path=='/':return r.fulfill(content_type='text/html; charset=utf-8',body='<!doctype html><html lang="zh-CN" class="ponwrt-graphite"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/bootstrap.css"><link rel="stylesheet" href="/graphite.css"><script src="/luci.js"></script><style>body{margin:0}#view{padding:12px}</style><main id="view"></main><dialog id="dlg" class="modal"></dialog><div id="notice"></div></html>')
   if u.path in assets:return r.fulfill(content_type=('text/javascript' if u.path.endswith('.js') else 'text/css')+'; charset=utf-8',body=assets[u.path])
   r.fulfill(status=404,body='')
  pg.route('**/*',route);pg.goto('http://terminals.test/');pg.evaluate(BOOT,sources)
  def settle_layout():
   pg.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
  def assert_headers(mobile=False):
   result=pg.evaluate("""()=>{const hdr=document.querySelector('.pg-term-head'),row=document.querySelector('button.pg-term-row');const visible=el=>getComputedStyle(el).display!=='none';const h=[...hdr.children],r=[...row.children];return {labels:h.map(e=>e.textContent.trim()),visible:h.filter(visible).map(e=>e.textContent.trim()),header:h.map(e=>({left:e.getBoundingClientRect().left,width:e.getBoundingClientRect().width})),cells:r.map(e=>({left:e.getBoundingClientRect().left,width:e.getBoundingClientRect().width})),visibleCells:r.filter(visible).length}}""")
   assert result['labels']==['终端名称','IP 地址','接入位置','连接数','上行 / 下行'],result
   assert result['visible']==(['终端名称','IP 地址','连接数'] if mobile else result['labels']),result
   assert result['visibleCells']==(3 if mobile else 5),result
   assert len(result['cells'])==5 and all(abs(h['left']-c['left'])<=1 for h,c in zip(result['header'],result['cells'])),result
  pg.locator('button.pg-term-row').first.wait_for()
  assert pg.locator('button.pg-term-row').count()==2 and pg.evaluate('_period')==5
  assert_headers()
  assert '近期出现' in pg.locator('button.pg-term-row').filter(has_text='02:11:22:33:44:02').inner_text() and '近期端口学习' not in pg.locator('#view').inner_text()
  assert '<img' in pg.locator('#view').inner_text() and not pg.evaluate('window._pwn') and pg.locator('img').count()==0
  pg.locator('button.pg-term-row').filter(has_text='NAS').click()
  assert pg.locator('.pg-term-detail-grid').locator(':scope > section').count()==4
  assert pg.evaluate("document.querySelector('.pg-term-detail-grid').nextElementSibling===null")
  assert 'null' not in pg.locator('.pg-term-detail-grid').inner_text()
  assert pg.evaluate("()=>{const a=document.querySelector('.pg-graph-editor').closest('section'),b=document.querySelector('.pg-term-table').closest('section'),c=document.querySelector('.pg-term-detail-grid');return a.nextElementSibling===b&&b.nextElementSibling===c&&c.nextElementSibling===null}")
  for label in ('地址分配管理','防火墙管理','自动映射管理'):
   btt=pg.get_by_role('button',name=label);assert btt.count()==1 and 'pg-ui-secondary' in btt.get_attribute('class'),label
  assert not pg.locator('#pg-guest-network,.pg-guest-panel').count() and '访客隔离' not in pg.locator('#view').inner_text()
  pg.set_viewport_size({'width':2048,'height':1400});settle_layout();assert_headers()
  boxes=pg.locator('.pg-term-detail-grid > section').evaluate_all("els=>els.map(e=>{const b=e.getBoundingClientRect(),f=e.querySelector('.pg-term-card-footer').getBoundingClientRect();return {top:b.top,bottom:b.bottom,height:b.height,footer:f.bottom}})")
  for i,j in [(0,1),(2,3)]:
   assert abs(boxes[i]['top']-boxes[j]['top'])<=1 and abs(boxes[i]['height']-boxes[j]['height'])<=1 and abs(boxes[i]['footer']-boxes[j]['footer'])<=1,boxes
  if a.screenshot_dir:
   a.screenshot_dir.mkdir(parents=True,exist_ok=True);pg.locator('.pg-term-detail-grid').screenshot(path=str(a.screenshot_dir/'terminal-aligned-cards-2048.png'));pg.locator('.pg-term-table').screenshot(path=str(a.screenshot_dir/'terminal-list-2048.png'))
  print('PASS detail cards: 2048px paired heights',[(round(x['height'],1),round(x['footer'],1)) for x in boxes])
  pg.set_viewport_size({'width':360,'height':900});settle_layout();assert_headers(mobile=True)
  assert pg.locator('.pg-term-detail-grid > section').evaluate_all("els=>els.every((e,i)=>i===0||e.getBoundingClientRect().top>=els[i-1].getBoundingClientRect().bottom)")
  assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
  pg.set_viewport_size({'width':1440,'height':900});settle_layout();assert_headers()
  assert 'LAN1 → Fixture Switch' in pg.locator('.pg-term-detail-grid').inner_text() and 'Port 6' in pg.locator('.pg-term-detail-grid').inner_text()
  assert not pg.locator('.pg-graph-pon,.pg-graph-operator,.pg-graph-router').count()
  def card_padding():
   settle_layout()
   return pg.evaluate("""()=>[...document.querySelectorAll('.pg-graph-card')].map(e=>{const c=e.getBoundingClientRect(),t=e.querySelector('.pg-graph-title').getBoundingClientRect(),s=getComputedStyle(e.querySelector('.pg-graph-title strong'));return {kind:e.className,top:t.top-c.top,left:t.left-c.left,font:parseFloat(s.fontSize),height:c.height}})""")
  for card in card_padding():
   assert card['height']>0 and card['top']>=9 and card['left']>=10 and 0<card['font']<=15,card
  assert pg.locator('.pg-graph-lan').count()==4
  assert '2.5 Gbps' in pg.locator('[data-node="lan1"]').inner_text()
  assert pg.locator('[data-node="lan1"] .pg-graph-dot-up').count()==1 and pg.locator('[data-node="lan2"] .pg-graph-dot-down').count()==1
  assert len(set(pg.locator('.pg-graph-lan').evaluate_all("els=>els.map(el=>el.style.getPropertyValue('--pg-branch'))")))==4
  assert '学习地址' not in pg.locator('.pg-graph-editor').inner_text()
  assert pg.locator('[data-node="n-auto-021122334401"]').evaluate("el=>getComputedStyle(el).flexDirection==='column'")
  pg.evaluate('window._tick()')
  assert '8.72 Mbps' in pg.locator('[data-node="lan1"]').inner_text()
  assert '0.38 Mbps' in pg.locator('[data-node="lan1"]').inner_text()
  assert pg.locator('.pg-wire-flow').count()>0
  pg.emulate_media(reduced_motion='reduce');assert pg.locator('.pg-wire-flow').first.evaluate('(el)=>getComputedStyle(el).animationName')=='none';pg.emulate_media(reduced_motion='no-preference')
  pg.evaluate('window._fixture.badPorts=true;window._tick()');assert '—' in pg.locator('[data-node="lan1"]').inner_text() and pg.locator('[data-node="lan1"] .pg-graph-dot-unknown').count()==1
  pg.evaluate('window._fixture.badPorts=false;window._tick()');pg.evaluate('window._tick()')
  pg.locator('[data-node="n-peer-lan1"]').wait_for()
  assert 'Fixture Switch' in pg.locator('.pg-graph-editor').inner_text()
  pg.locator('[data-node="n-auto-021122334401"]').drag_to(pg.locator('[data-node="lan1"]'))
  pg.locator('[data-node="n-auto-021122334401"]').drag_to(pg.locator('[data-node="n-peer-lan1"]'))
  pg.get_by_role('button',name='保存拓扑').click()
  assert pg.evaluate('_graph.revision')==1
  assert pg.evaluate('_graph.nodes.length')==2
  assert 'LAN1 → Fixture Switch' in pg.locator('button.pg-term-row').filter(has_text='NAS').inner_text()
  assert '2001:db8::1 · 2001:db8:2345:6789:abcd:ef01:2345:6789 · fd12:3456:789a::1234 · fe80::a' in pg.locator('.pg-term-detail-grid').inner_text()
  assert pg.get_by_role('button',name='限速 · 待支持').is_disabled()
  assert 'Test current mapping' in pg.locator('.pg-term-detail-grid').inner_text()
  assert not pg.get_by_role('button',name='编辑名称 / 图标').count()
  pg.locator('[data-node="n-auto-021122334401"]').click();pg.get_by_role('button',name='编辑设备',exact=True).click()
  assert all(pg.get_by_role('button',name=x,exact=True).count()==1 for x in ('掌机','交换机','AP','高清播放器','台式电脑','手机','笔记本电脑','平板电脑','电视','游戏机','路由器','打印机','摄像头','其他设备','投影仪','智能音箱'))
  assert pg.get_by_label('IPv4 静态绑定').input_value()=='10.0.0.20' and pg.get_by_label('IPv6 固定后缀').input_value()=='::1234'
  assert '公网 IPv6（GUA）' in pg.locator('#dlg').inner_text() and '内网 IPv6（ULA）' in pg.locator('#dlg').inner_text()
  assert not pg.get_by_role('button',name='拓扑属性',exact=True).count() and not pg.get_by_role('button',name='设备资料',exact=True).count()
  assert pg.locator('.pg-graph-edit-fields').evaluate("n=>getComputedStyle(n).gridTemplateColumns.split(' ').length===1")
  assert pg.locator('.pg-graph-edit-fields .pg-graph-binding-grid').evaluate("n=>getComputedStyle(n).gridTemplateColumns.split(' ').length===2")
  assert all(pg.get_by_label(name,exact=True).count()==1 for name in ('名称','类型','型号（可选）'))
  assert not pg.get_by_label('复用已检测设备').count()
  assert '2001:db8::1' in pg.locator('.pg-graph-ipv6-current').inner_text() and 'fd12:3456:789a::1234' in pg.locator('.pg-graph-ipv6-current').inner_text()
  ip6=pg.get_by_label('IPv6 固定后缀');ip6.fill('::beef')
  assert '2001:db8::beef' in pg.locator('.pg-graph-ipv6-current').inner_text() and 'fd12:3456:789a::beef' in pg.locator('.pg-graph-ipv6-current').inner_text()
  assert pg.get_by_text('2001:db8::beef (DHCPv6 · 地址预览)',exact=True).count()==1
  assert pg.get_by_text('2001:db8:2345:6789::beef (DHCPv6 · 地址预览)',exact=True).count()==1
  assert pg.locator('.pg-graph-ipv6-values').first.locator('span').count()==4
  assert pg.locator('#dlg').get_by_text('2001:db8::1',exact=True).count()==1 and pg.locator('#dlg').get_by_text('2001:db8:2345:6789:abcd:ef01:2345:6789',exact=True).count()==1
  assert pg.locator('#dlg').evaluate('el=>el.getBoundingClientRect().width<=601&&el.scrollWidth<=el.clientWidth+2')
  assert pg.get_by_text('fd12:3456:789a::beef (DHCPv6 · 地址预览)',exact=True).count()==1
  assert pg.locator('#dlg').get_by_text('fd12:3456:789a::1234',exact=True).count()==1
  if a.screenshot_dir:
   a.screenshot_dir.mkdir(parents=True,exist_ok=True);pg.locator('#dlg').screenshot(path=str(a.screenshot_dir/'edit-device-ipv6-preview.png'))
  ip6.fill('');assert '2001:db8::1' in pg.locator('.pg-graph-ipv6-current').inner_text();ip6.fill('::1234')

  if a.screenshot_dir:
   a.screenshot_dir.mkdir(parents=True,exist_ok=True);pg.locator('#dlg').screenshot(path=str(a.screenshot_dir/'edit-device-bound.png'))
  pg.get_by_role('button',name='智能音箱',exact=True).click();assert pg.get_by_role('button',name='智能音箱',exact=True).get_attribute('aria-pressed')=='true'
  pg.get_by_label('名称',exact=True).fill('Studio NAS');pg.get_by_role('button',name='确定',exact=True).click();pg.get_by_text('预览更改',exact=True).wait_for()
  assert 'Studio NAS' in pg.locator('#dlg').inner_text();pg.get_by_role('button',name='取消').click()
  assert not pg.get_by_role('button',name='设置固定地址').count()
  assert '10.0.0.20' in pg.locator('.pg-term-detail-grid').inner_text() and '::1234' in pg.locator('.pg-term-detail-grid').inner_text()
  pg.locator('[data-node="n-auto-021122334401"]').click();pg.get_by_role('button',name='编辑设备',exact=True).click()
  pg.get_by_label('IPv4 静态绑定').fill('10.0.0.31');pg.get_by_label('IPv6 固定后缀').fill('::abcd');pg.get_by_role('button',name='确定',exact=True).click()
  pg.get_by_text('预览更改',exact=True).wait_for();assert '10.0.0.31' in pg.locator('#dlg').inner_text() and 'abcd' in pg.locator('#dlg').inner_text();pg.get_by_role('button',name='取消').click()
  pg.locator('[data-node="n-auto-021122334401"]').click();pg.get_by_role('button',name='编辑设备',exact=True).click()
  pg.get_by_label('名称',exact=True).fill('Combined NAS');pg.get_by_label('型号（可选）').fill('Fixture Model')
  pg.get_by_role('button',name='确定',exact=True).click();pg.get_by_text('保存拓扑后预览设备资料变更。',exact=True).wait_for()
  assert pg.get_by_role('button',name='保存拓扑').is_enabled()
  pg.get_by_role('button',name='保存拓扑').click()
  pg.get_by_text('预览更改',exact=True).wait_for();assert 'Combined NAS' in pg.locator('#dlg').inner_text()
  assert pg.evaluate("_graph.nodes.find(n=>n.mac==='02:11:22:33:44:01').model")=='Fixture Model'
  pg.get_by_role('button',name='取消').click()
  pg.get_by_role('button',name='添加端口转发').click();pg.get_by_label('外部端口').fill('8443');pg.get_by_label('设备端口').fill('443');pg.get_by_role('button',name='预览并应用').click();assert '8443' in pg.locator('#dlg').inner_text();pg.get_by_role('button',name='取消').click()
  pg.evaluate('window._tick()');assert '本次观测上传' in pg.locator('.pg-term-detail-grid').inner_text()
  pg.locator('button.pg-term-row').filter(has_text='02:11:22:33:44:02').click();assert '10.1.0.20' in pg.locator('.pg-term-detail-grid').inner_text();assert not pg.get_by_role('button',name='启用专用访客隔离').count()
  pg.get_by_label('搜索终端').fill('NAS');assert pg.locator('button.pg-term-row').count()==1
  pg.get_by_label('搜索终端').fill('')
  # Real graph UI: rename existing LLDP node, convert detected AP, connect
  # children by downstream-to-upstream HTML5 dragging, keyboard, persist/reload.
  pg.evaluate('window._fixture.extra=true;window._tick()')
  assert pg.locator('[data-node="n-auto-021122334405"] svg[data-pg-icon="phone"]').count()==1
  pg.locator('[data-node="n-auto-021122334405"]').click();pg.get_by_role('button',name='编辑设备',exact=True).click()
  b4=pg.get_by_label('IPv4 静态绑定');assert b4.input_value()=='' and b4.get_attribute('placeholder').startswith('10.0.0.')
  if a.screenshot_dir:pg.locator('#dlg').screenshot(path=str(a.screenshot_dir/'edit-device-unbound.png'))
  suggested=b4.get_attribute('placeholder');b4.click();assert b4.input_value()==suggested;b4.fill('');b4.click();assert b4.input_value()==''
  pg.get_by_role('button',name='取消').click()
  assert pg.locator('[data-node="n-auto-021122334406"] svg[data-pg-icon="iot"]').count()==1
  assert pg.locator('button.pg-term-row').filter(has_text='iPhone').locator('svg[data-pg-icon="phone"]').count()==1
  pg.locator('[data-node="n-auto-021122334403"]').wait_for()
  pg.locator('[data-node="n-peer-lan1"]').click()
  pg.get_by_role('button',name='编辑设备',exact=True).click()
  pg.get_by_label('名称',exact=True).fill('Switch');pg.get_by_label('型号（可选）').fill('DemoSwitch-4P')
  pg.get_by_role('button',name='确定',exact=True).click()
  pg.locator('[data-node="n-auto-021122334403"]').click()
  pg.get_by_role('button',name='编辑设备',exact=True).click()
  pg.get_by_label('类型',exact=True).select_option('ap')
  assert not pg.get_by_label('SSID（可选）').count() and not pg.get_by_label('下游接入端口（可选）').count()
  assert not pg.locator('#dlg option[value="other"]').count()
  pg.get_by_label('型号（可选）').fill('TL-XDR5480')
  pg.get_by_role('button',name='确定',exact=True).click()
  sw=pg.locator('[data-node="n-peer-lan1"]');ap=pg.locator('[data-node="n-auto-021122334403"]')
  phone=pg.locator('[data-node="n-auto-021122334405"]');pc=pg.locator('[data-node="n-auto-021122334404"]');sensor=pg.locator('[data-node="n-auto-021122334406"]')
  ap.drag_to(pg.locator('[data-node="lan1"]'));ap.drag_to(sw)
  phone.drag_to(ap);phone.drag_to(sw);phone.drag_to(ap)
  pc.focus();pg.keyboard.press('Space');sw.focus();pg.keyboard.press('Space')
  sensor.focus();pg.keyboard.press('Space');ap.focus();pg.keyboard.press('Space')
  sw.focus();pg.keyboard.press('Space');ap.focus();pg.keyboard.press('Space')
  assert '无法连接' in pg.locator('.pg-graph-status').inner_text();pg.keyboard.press('Escape')
  ap.focus();pg.keyboard.press('Space');pc.focus();pg.keyboard.press('Space')
  assert '请选择有效' in pg.locator('.pg-graph-status').inner_text();pg.keyboard.press('Escape')
  assert not pg.get_by_role('button',name='连接下游设备').count()
  assert not pg.get_by_role('button',name='断开连线').count()
  pg.get_by_role('button',name='保存拓扑').click()
  assert pg.evaluate('_graph.revision')==3
  # Native graph node selection expands the same existing terminal detail.
  pg.locator('[data-node="n-auto-021122334405"]').click();assert 'iPhone' in pg.locator('.pg-term-detail-grid').inner_text()
  assert pg.evaluate("()=>{const a=document.querySelector('.pg-graph-editor').closest('section'),b=document.querySelector('.pg-term-table').closest('section'),c=document.querySelector('.pg-term-detail-grid');return a.nextElementSibling===b&&b.nextElementSibling===c&&c.nextElementSibling===null}")
  graph=pg.evaluate('_graph.nodes')
  assert len(graph)==6 and len({x['mac'] for x in graph if x['mac']})==5,graph
  assert next(x for x in graph if x['mac'].endswith(':05'))['parent']=='n-auto-021122334403'
  assert 'LAN1 → Switch → TP-LINK AP' in pg.locator('button.pg-term-row').filter(has_text='iPhone').inner_text()
  assert pg.locator('[data-node="n-auto-021122334403"]').count()==1
  assert pg.locator('.pg-wire-manual').count()>=6
  assert pg.locator('[data-node="n-peer-lan1"] .pg-graph-count').inner_text().startswith('3')
  assert pg.locator('[data-node="n-auto-021122334403"] .pg-graph-count').inner_text().startswith('2')
  assert abs(sw.bounding_box()['y']-ap.bounding_box()['y'])>=40,(sw.bounding_box(),ap.bounding_box())
  for card in card_padding():assert card['height']>0 and card['top']>=9 and card['left']>=10 and 0<card['font']<=15,card
  assert pg.locator('.pg-term-detail-grid').locator(':scope > section').first.locator('svg[data-pg-icon="phone"]').count()==1
  assert pg.locator('.pg-graph-device .pg-graph-dot').count()==pg.locator('.pg-graph-device').count()
  # Add an unmanaged switch and remove its draft, without creating an endpoint.
  pg.get_by_role('button',name='添加设备').click();pg.get_by_label('名称',exact=True).fill('Spare switch');assert pg.locator('.pg-graph-icon-grid button').count()==3 and not pg.get_by_role('button',name='投影仪',exact=True).count();assert not pg.get_by_label('类型',exact=True).count();pg.get_by_role('button',name='AP',exact=True).click();assert pg.get_by_role('button',name='AP',exact=True).get_attribute('aria-pressed')=='true';pg.get_by_role('button',name='交换机',exact=True).click();pg.get_by_role('button',name='确定',exact=True).click();assert pg.get_by_role('button',name='Spare switch · 交换机').count()==1;assert pg.get_by_role('button',name='Spare switch · 交换机').locator('svg[data-pg-icon="switch"]').count()==1;assert pg.get_by_role('button',name='Spare switch · 交换机').locator('.pg-graph-dot-unknown').count()==1;pg.get_by_role('button',name='Spare switch · 交换机').click();pg.get_by_role('button',name='删除设备').click();assert not pg.get_by_role('button',name='Spare switch · 交换机').count();pg.get_by_role('button',name='撤销未保存修改').click()
  if a.screenshot_dir:
   pg.evaluate('window._fixture.demoOnly=true;window._tick()')
   a.screenshot_dir.mkdir(parents=True,exist_ok=True);pg.locator('.pg-graph-editor').locator('xpath=ancestor::section[1]').screenshot(path=str(a.screenshot_dir/'topology-desktop.png'))
  for width in [1440,1000,768,360]:
   pg.set_viewport_size({'width':width,'height':900});pg.wait_for_timeout(120);assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
   assert pg.locator('.pg-graph-viewport').evaluate('el=>el.scrollWidth<=el.clientWidth+3'),width
   assert pg.locator('.pg-graph-device').evaluate_all('els=>els.every(e=>e.getBoundingClientRect().height>=63&&parseFloat(getComputedStyle(e.querySelector("strong")).fontSize)>=13)'),width
   if width<=768:
    assert pg.locator('.pg-graph-compact').count()==1 and not pg.locator('.pg-graph-wires').count()
    assert pg.locator('.pg-graph-compact-group').count()>=2
  if a.screenshot_dir:pg.locator('.pg-graph-editor').screenshot(path=str(a.screenshot_dir/'topology-mobile.png'))
  pg.set_viewport_size({'width':1440,'height':900});pg.evaluate('window._fixture.large=35;window._tick()')
  assert pg.locator('.pg-graph-device').count()>=35
  v=pg.locator('.pg-graph-viewport')
  assert not pg.locator('.pg-graph-terminal-scroll').count()
  assert v.evaluate('el=>el.scrollWidth<=el.clientWidth+3')
  assert pg.locator('.pg-graph-device').evaluate_all('els=>els.every(el=>el.getBoundingClientRect().height>=56)')
  old=int(pg.locator('.pg-graph-zoom-label').inner_text().rstrip('%'));pg.get_by_role('button',name='放大').click();assert int(pg.locator('.pg-graph-zoom-label').inner_text().rstrip('%'))>old
  pg.get_by_role('button',name='恢复默认').click();assert pg.locator('.pg-graph-zoom-label').inner_text()=='100%'
  pg.evaluate('window._fixture.large=110;window._tick()')
  assert pg.locator('.pg-graph-device').count()<=96 and pg.locator('button.pg-term-row').count()>100
  assert v.evaluate('el=>el.scrollWidth<=el.clientWidth+3')
  # Reinstantiate view against the same mock native stored graph: no dup AP.
  pg.set_viewport_size({'width':1440,'height':900});pg.evaluate(BOOT,sources)
  pg.evaluate('window._fixture.extra=true;window._tick()')
  assert pg.get_by_role('button',name='保存拓扑').is_disabled()
  assert pg.locator('[data-node="n-auto-021122334403"]').count()==1
  assert 'LAN1 → Switch → TP-LINK AP' in pg.locator('button.pg-term-row').filter(has_text='iPhone').inner_text()
  # One directly connected device per LAN: no reserved intermediate columns,
  # same vertical row and short horizontal cable. Four fixed branch colors.
  pg.evaluate("window._graph={revision:3,nodes:[]};window._nextFixture={direct:true}")
  pg.evaluate(BOOT,sources)
  assert pg.locator('.pg-graph-infra').count()==0
  pg.wait_for_timeout(150)
  boxes=pg.evaluate("()=>[1,2,3,4].map(i=>[document.querySelector('[data-node=lan'+i+']').getBoundingClientRect().toJSON(),document.querySelector('[data-node=n-auto-02112233441'+i+']').getBoundingClientRect().toJSON()])")
  for lan,term in boxes:
   assert abs(lan['y']+lan['height']/2-term['y']-term['height']/2)<2,(lan,term)
   assert 20<term['x']-(lan['x']+lan['width'])<80,(lan,term)
  pg.evaluate('window._tick()');assert pg.locator('.pg-wire-flow').count()==4
  if a.screenshot_dir:pg.locator('.pg-graph-editor').locator('xpath=ancestor::section[1]').screenshot(path=str(a.screenshot_dir/'topology-direct-four.png'))
  pg.evaluate('window._fixture.large=35;window._tick()')
  assert pg.locator('.pg-graph-viewport').evaluate('el=>el.scrollWidth<=el.clientWidth+3')
  assert pg.locator('.pg-graph-device').evaluate_all('els=>new Set(els.map(e=>e.offsetLeft)).size===2')
  if a.screenshot_dir:pg.locator('.pg-graph-editor').screenshot(path=str(a.screenshot_dir/'topology-direct-many.png'))
  # Realistic mixed direct + nested paths reproducing the user's screenshot.
  mixed=[{**n,'parent':'lan1'} if n['mac'].endswith(':01') or n['mac'].endswith(':04') else n for n in graph]
  mixed.append(dict(id='n-same-name',kind='terminal',name='Switch',model='',ssid='',device='br-lan',mac='02:11:22:33:44:07',parent='lan1',port=''))
  pg.evaluate('g=>{window._graph={revision:4,nodes:g};window._nextFixture={demoOnly:true}}',mixed)
  pg.evaluate(BOOT,sources);pg.evaluate('window._tick()');pg.evaluate('window._tick()');pg.wait_for_timeout(150)
  assert pg.locator('[data-node="n-same-name"]').count()==1 and pg.locator('[data-node="n-peer-lan1"]').count()==1
  assert pg.locator('.pg-graph-wire[data-from="lan1"][data-to="n-auto-021122334401"]').count()==1
  # Actual SVG geometry must not intersect any unrelated visible card.
  collision=pg.evaluate("""()=>{let cards=[...document.querySelectorAll('.pg-graph-card')];let bad=[];for(const p of document.querySelectorAll('.pg-graph-wire')){const m=p.getScreenCTM(),n=p.getTotalLength();for(let i=1;i<n;i+=2){const q=p.getPointAtLength(i),v=new DOMPoint(q.x,q.y).matrixTransform(m);for(const c of cards){if([p.dataset.from,p.dataset.to].includes(c.dataset.node))continue;const b=c.getBoundingClientRect();let top=b.top,bot=b.bottom;const scroll=c.closest('.pg-graph-terminal-scroll');if(scroll){const s=scroll.getBoundingClientRect();top=Math.max(top,s.top);bot=Math.min(bot,s.bottom);}if(v.x>b.left+1&&v.x<b.right-1&&v.y>top+1&&v.y<bot-1)bad.push([p.dataset.from,p.dataset.to,c.dataset.node]);}}}return bad;}""")
  assert not collision,collision[:10]
  assert pg.locator('.pg-graph-zoom-label').inner_text()=='100%'
  left_group=pg.evaluate("""()=>{const v=document.querySelector('.pg-graph-viewport').getBoundingClientRect(),a=document.querySelector('[data-node=lan1]').getBoundingClientRect(),b=document.querySelector('[data-node=lan4]').getBoundingClientRect();return Math.abs((a.top+b.bottom-v.top-v.bottom)/2)}""")
  assert left_group<3,left_group
  if a.screenshot_dir:pg.locator('.pg-graph-editor').screenshot(path=str(a.screenshot_dir/'topology-mixed-realistic.png'))
  for percent in ['83%','69%']:
   pg.get_by_role('button',name='缩小').click();pg.wait_for_timeout(100)
   assert pg.locator('.pg-graph-zoom-label').inner_text()==percent
   edges=pg.evaluate("""()=>{const v=document.querySelector('.pg-graph-viewport').getBoundingClientRect(),l=document.querySelector('[data-node=lan1]').getBoundingClientRect(),b=document.querySelector('[data-node=lan4]').getBoundingClientRect(),c=[...document.querySelectorAll('.pg-graph-device:not(.pg-graph-infra)')].map(e=>e.getBoundingClientRect());return {left:l.left-v.left,right:v.right-Math.max(...c.map(e=>e.right)),lanCenter:Math.abs((l.top+b.bottom-v.top-v.bottom)/2),terminalCenter:Math.abs((Math.min(...c.map(e=>e.top))+Math.max(...c.map(e=>e.bottom))-v.top-v.bottom)/2)}}""")
   assert edges['left']<20 and edges['right']<25 and edges['lanCenter']<4 and edges['terminalCenter']<4,edges
   if a.screenshot_dir:pg.locator('.pg-graph-editor').screenshot(path=str(a.screenshot_dir/('topology-mixed-'+percent[:-1]+'.png')))
  pg.get_by_role('button',name='放大').click();pg.get_by_role('button',name='放大').click();assert pg.locator('.pg-graph-zoom-label').inner_text()=='100%'
  # Old saved coordinates no longer dictate layout; connections stay intact.
  assert not pg.get_by_role('button',name='整理拓扑').count()
  before_nodes=pg.evaluate('_graph.nodes')
  overlap={'n-peer-lan1':{'x':3500,'y':3500},'n-auto-021122334403':{'x':3500,'y':3500}}
  pg.evaluate('p=>{window._graph.positions=p;window._nextFixture={demoOnly:true}}',overlap);pg.evaluate(BOOT,sources)
  sw=pg.locator('[data-node="n-peer-lan1"]');ap=pg.locator('[data-node="n-auto-021122334403"]')
  assert abs(sw.bounding_box()['y']-ap.bounding_box()['y'])>=40
  assert pg.evaluate('_graph.positions')==overlap and pg.evaluate('_graph.nodes')==before_nodes
  # Drag onto a new upstream causes automatic rearrangement; no free-position save.
  ap.drag_to(pg.locator('[data-node="lan2"]'));pg.get_by_role('button',name='保存拓扑').click()
  assert pg.evaluate('_graph.positions')=={} and pg.evaluate('_graph.nodes.find(n=>n.id==="n-auto-021122334403").parent')=='lan2'
  ap.drag_to(sw);pg.get_by_role('button',name='保存拓扑').click()
  assert pg.evaluate('_graph.positions')=={} and pg.evaluate('_graph.nodes.find(n=>n.id==="n-auto-021122334403").parent')=='n-peer-lan1'
  # Unconnected manual switch and unknown terminal names appear in warning.
  pg.evaluate('window._fixture.unknown=true;window._tick()')
  pg.get_by_role('button',name='添加设备').click();pg.get_by_label('名称',exact=True).fill('Unwired switch');pg.get_by_role('button',name='确定',exact=True).click()
  pg.get_by_role('button',name='保存拓扑').click();assert 'Unwired switch' in pg.locator('#dlg').inner_text() and 'Unknown endpoint' in pg.locator('#dlg').inner_text()
  prior=pg.evaluate('_graph.revision');pg.get_by_role('button',name='返回检查').click();assert pg.evaluate('_graph.revision')==prior
  pg.get_by_role('button',name='保存拓扑').click();pg.get_by_role('button',name='仍然保存').click();assert pg.evaluate('_graph.revision')==prior+1
  # Legacy fields stay readable and unchanged by a name edit. Router is a valid parent.
  old=dict(id='n-old',kind='other',name='Legacy',model='',ssid='',device='',mac='',parent='lan2',port='Old port 7')
  old_ap={**next(n for n in graph if n['kind']=='ap'),'ssid':'Old SSID','port':'old downstream'}
  legacy=[old_ap if n['id']==old_ap['id'] else n for n in mixed]+[old]
  pg.evaluate('g=>{window._graph={revision:5,nodes:g};window._nextFixture={demoOnly:true}}',legacy);pg.evaluate(BOOT,sources)
  pg.locator('[data-node="n-old"]').click();pg.get_by_role('button',name='编辑设备',exact=True).click();assert not pg.get_by_label('下游接入端口（可选）').count();pg.get_by_label('名称',exact=True).fill('Legacy retained');pg.get_by_role('button',name='确定',exact=True).click()
  pg.locator('[data-node="n-auto-021122334403"]').click();pg.get_by_role('button',name='编辑设备',exact=True).click();assert not pg.get_by_label('SSID（可选）').count();pg.get_by_role('button',name='确定',exact=True).click()
  pg.get_by_role('button',name='添加设备').click();pg.get_by_label('名称',exact=True).fill('Router');pg.get_by_role('button',name='路由器',exact=True).click();pg.get_by_role('button',name='确定',exact=True).click()
  router=pg.get_by_role('button',name='Router · 路由器 · 手工标注');assert router.count()==1
  router.drag_to(pg.locator('[data-node="lan2"]'));pg.locator('[data-node="n-auto-021122334404"]').drag_to(router)
  pg.get_by_role('button',name='保存拓扑').click();saved=pg.evaluate('_graph.nodes')
  assert next(n for n in saved if n['id']=='n-old')['kind']=='other' and next(n for n in saved if n['id']=='n-old')['port']=='Old port 7'
  assert next(n for n in saved if n['id']==old_ap['id'])['ssid']=='Old SSID'
  rt=next(n for n in saved if n['kind']=='router')
  assert rt['parent']=='lan2' and next(n for n in saved if n['mac'].endswith(':04'))['parent']==rt['id']
  assert len({n['id'] for n in saved})==len(saved)
  dense=[]
  for branch in range(1,5):
   parent='lan'+str(branch)
   for level in range(5):
    ident=f'n-infra-{branch}-{level}'
    dense.append(dict(id=ident,kind='switch' if level%2 else 'router',name=f'Infrastructure {branch}.{level}',model='',ssid='',device='',mac='',parent=parent,port=''))
    parent=ident
  pg.evaluate('g=>{window._graph={revision:7,nodes:g};window._nextFixture={direct:true,large:35}}',dense);pg.evaluate(BOOT,sources)
  assert pg.locator('.pg-graph-infra').count()==20
  assert pg.locator('.pg-graph-compact').count()==1 and not pg.locator('.pg-graph-wires').count()
  assert pg.locator('.pg-graph-device').evaluate_all('els=>els.every(e=>{const a=e.getBoundingClientRect(),v=e.closest(".pg-graph-viewport").getBoundingClientRect();return a.top>=v.top-2&&a.bottom<=v.bottom+2&&a.left>=v.left-2&&a.right<=v.right+2&&a.height>=63})')
  # Actual local AP is reserved, not a fifth LAN; independent of an external AP.
  pg.evaluate('g=>{window._graph={revision:2,nodes:g};window._nextFixture={demoOnly:true,wifi:"up"}}',graph)
  pg.evaluate(BOOT,sources);pg.wait_for_timeout(150)
  pg.evaluate('window._tick()');ap=pg.locator('[data-node="local-ap"]');assert ap.count()==1 and ap.locator('.pg-graph-dot-up').count()==1
  assert ap.get_attribute('draggable')=='false'
  assert ap.locator('.pg-graph-count').inner_text().startswith('1')
  assert pg.locator('.pg-graph-lan').count()==4
  assert '光猫 AP' in pg.locator('button.pg-term-row').filter(has_text='Local phone').inner_text()
  aBox=ap.bounding_box();phone=pg.locator('[data-node="n-auto-021122334419"]');pBox=phone.bounding_box();assert pBox['x']>aBox['x']+aBox['width'];assert abs(pg.locator('[data-node="n-auto-021122334403"]').bounding_box()['x']-aBox['x'])<2
  assert pg.locator('.pg-graph-wires path').evaluate_all("els=>els.filter(e=>e.style.getPropertyValue('--pg-branch')==='#8faaa8').length")>=1
  assert pg.locator('.pg-graph-lan > .pg-graph-dot,.pg-graph-infra > .pg-graph-dot').evaluate_all("els=>els.every(e=>{const a=e.getBoundingClientRect(),b=e.parentElement.getBoundingClientRect();return b.right-a.right>8&&b.right-a.right<16&&b.bottom-a.bottom>7&&b.bottom-a.bottom<16})")
  assert phone.locator('.pg-graph-title .pg-graph-dot-up').count()==1
  if a.screenshot_dir:pg.locator('.pg-graph-editor').screenshot(path=str(a.screenshot_dir/'topology-local-ap.png'))
  ap.click();assert pg.get_by_role('button',name='编辑设备',exact=True).count()==0 and pg.get_by_role('button',name='连接下游设备',exact=True).count()==0
  phone.click();pg.get_by_role('button',name='编辑设备',exact=True).click();assert pg.get_by_label('名称',exact=True).count()==1 and pg.get_by_label('类型',exact=True).is_disabled();pg.get_by_role('button',name='取消').click()
  assert pg.evaluate("()=>{const t=document.querySelector('.pg-graph-editor'),l=document.querySelector('.pg-term-table'),d=document.querySelector('.pg-term-detail-grid');return [l,d].every((e,i)=>e&&([t,l][i].compareDocumentPosition(e)&Node.DOCUMENT_POSITION_FOLLOWING))&&!document.querySelector('#pg-guest-network')}")
  # Built-in AP is auto-placed; it cannot become a manual node.
  assert ap.get_attribute('draggable')=='false' and pg.get_by_role('button',name='保存拓扑').is_disabled()
  pg.set_viewport_size({'width':360,'height':900});assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth')
  pg.set_viewport_size({'width':1440,'height':900});pg.evaluate('window._fixture.wifi="down";window._tick()')
  assert ap.locator('.pg-graph-dot-down').count()==1 and ap.locator('.pg-graph-count').inner_text().startswith('0')
  assert not phone.count()
  pg.evaluate('window._fixture.wifi=null;window._tick()');assert not ap.count()
  pg.evaluate('window._fixture.missing=true;window._tick()');assert not pg.locator('button.pg-term-row').count() and '设备读取失败' in pg.locator('.pg-term-summary').inner_text()
  assert not errors,errors
  pg.evaluate('window._graph={revision:0,nodes:[]};window._nextFixture={demoOnly:true,overridePhone:"devices"}');pg.evaluate(BOOT,sources)
  assert pg.locator('[data-node="n-auto-021122334405"] svg[data-pg-icon="devices"]').count()==1
  assert pg.locator('button.pg-term-row').filter(has_text='iPhone').locator('svg[data-pg-icon="devices"]').count()==1
  pg.evaluate('localStorage.setItem("ponwrt.client-icon.02:11:22:33:44:05","camera");window._nextFixture={demoOnly:true,overridePhone:"auto"}');pg.evaluate(BOOT,sources)
  assert pg.locator('[data-node="n-auto-021122334405"] svg[data-pg-icon="phone"]').count()==1
  pg.evaluate('localStorage.removeItem("ponwrt.client-icon.02:11:22:33:44:05")')
  # Exact sanitized old upgrade graph order/relationships, with native
  # positions=[] response. The reader must unlock without touching storage.
  upgrade=[
   dict(id='n-fixture-1',kind='ap',parent='n-fixture-4',device='br-lan',mac='02:11:22:33:44:03',name='Fixture AP',model='Model-1234',ssid='',port=''),
   dict(id='n-fixture-2',kind='terminal',parent='n-fixture-1',device='br-lan',mac='02:11:22:33:44:05',name='Phone1',model='',ssid='',port=''),
   dict(id='n-fixture-3',kind='terminal',parent='n-fixture-1',device='br-lan',mac='02:11:22:33:44:06',name='FixtureHost',model='',ssid='',port=''),
   dict(id='n-fixture-4',kind='switch',parent='lan1',device='br-lan',mac='02:11:22:33:44:04',name='Switch',model='',ssid='',port='')]
  pg.evaluate('g=>{window._graph={revision:4,nodes:g};window._nextFixture={demoOnly:true}}',upgrade);pg.evaluate(BOOT,sources)
  assert pg.get_by_role('button',name='添加设备').is_enabled() and '拓扑配置读取失败' not in pg.locator('.pg-graph-status').inner_text()
  assert pg.locator('[data-node="n-fixture-1"]').get_attribute('draggable')=='true'
  assert pg.evaluate('_graph.nodes')==upgrade and pg.evaluate('_graph.revision')==4 and not pg.evaluate('"positions" in _graph')
  # A nonempty positions array is genuinely invalid and stays protected.
  pg.evaluate('g=>{window._graph={revision:4,nodes:g,positions:[{x:1,y:2}]};window._nextFixture={demoOnly:true}}',upgrade);pg.evaluate(BOOT,sources)
  assert pg.get_by_role('button',name='添加设备').is_disabled() and '拓扑配置读取失败' in pg.locator('.pg-graph-status').inner_text()
  assert pg.evaluate('_graph.nodes')==upgrade
  # Real Chromium touch long-press pickup and tap upstream. Normal tap only selects.
  mobile=b.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);mobile.route('**/*',route)
  mobile.goto('http://terminals.test/');mobile.evaluate("window._graph={revision:0,nodes:[]};window._nextFixture={direct:true}");mobile.evaluate(BOOT,sources)
  source=mobile.locator('[data-node="n-auto-021122334411"]');source.scroll_into_view_if_needed();source.tap()
  assert mobile.get_by_role('button',name='保存拓扑').is_disabled()
  source.scroll_into_view_if_needed();box=source.bounding_box();point={'x':box['x']+box['width']/2,'y':box['y']+box['height']/2}
  cdp=mobile.context.new_cdp_session(mobile);cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[point]});mobile.wait_for_timeout(600);cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
  assert '已拾取' in mobile.locator('.pg-graph-selection').inner_text()
  dest=mobile.locator('[data-node="lan2"]');dest.scroll_into_view_if_needed();dest.tap()
  mobile.get_by_role('button',name='保存拓扑').click()
  assert mobile.evaluate('_graph.nodes.find(n=>n.id==="n-auto-021122334411").parent')=='lan2'
  mobile.close()
  # A recorded offline node retains editable MAC-scoped reservation fields.
  pg.set_viewport_size({'width':1440,'height':900})
  off=dict(id='n-historical-nas',kind='terminal',name='Home NAS',model='',ssid='',device='br-lan',mac='02:11:22:33:44:01',parent='lan1',port='')
  pg.evaluate('g=>{window._graph={revision:6,nodes:[g]};window._nextFixture={offlineTarget:true}}',off);pg.evaluate(BOOT,sources)
  pg.locator('[data-node="n-historical-nas"]').click();pg.get_by_role('button',name='编辑设备',exact=True).click()
  assert pg.get_by_label('IPv4 静态绑定').is_enabled() and pg.get_by_label('IPv6 固定后缀').is_enabled()
  pg.get_by_label('IPv4 静态绑定').fill('10.0.0.31');pg.get_by_label('IPv6 固定后缀').fill('::beef')
  assert pg.get_by_text('2001:db8::beef (DHCPv6 · 地址预览)',exact=True).count()==1
  pg.get_by_role('button',name='确定',exact=True).click();pg.get_by_text('预览更改',exact=True).wait_for()
  assert '10.0.0.31' in pg.locator('#dlg').inner_text() and 'beef' in pg.locator('#dlg').inner_text()
  pg.get_by_role('button',name='取消').click()
  # Only actual DHCPv6 lease addresses change in the preview, never SLAAC.
  pg.evaluate('g=>{window._graph={revision:6,nodes:[g]};window._nextFixture={dhcp6Lease:true}}',off);pg.evaluate(BOOT,sources)
  pg.locator('[data-node="n-historical-nas"]').click();pg.get_by_role('button',name='编辑设备',exact=True).click()
  assert pg.get_by_text('2001:db8::1 (DHCPv6)',exact=True).count()==1
  pg.get_by_label('IPv6 固定后缀').fill('::beef')
  assert pg.get_by_text('2001:db8::1 (DHCPv6)',exact=True).count()==0 and pg.get_by_text('2001:db8::beef (DHCPv6 · 地址预览)',exact=True).count()==1
  assert pg.locator('#dlg').get_by_text('2001:db8:2345:6789:abcd:ef01:2345:6789',exact=True).count()==1
  pg.get_by_role('button',name='取消').click()
  # Forget detected known MAC: confirm scope before graph writes, clear only
  # its profile/attachment + optional address planner, preserve references.
  related=dict(id='n-other',kind='terminal',name='Other',model='',ssid='',device='br-lan',mac='02:11:22:33:44:99',parent='lan2',port='')
  pos={'n-historical-nas':{'x':1,'y':2},'n-other':{'x':3,'y':4},'local-ap':{'x':5,'y':6}}
  pg.evaluate('([a,b,p])=>{window._graph={revision:7,nodes:[a,b],positions:p};window._nextFixture={forgetTx:true}}',[off,related,pos]);pg.evaluate(BOOT,sources)
  pg.locator('[data-node="n-historical-nas"]').click()
  pg.locator('.pg-graph-inspect').get_by_role('button',name='忘记设备',exact=True).click()
  dlg=pg.locator('#dlg');dlg.get_by_text('忘记设备',exact=True).wait_for()
  assert 'NAS rule' in dlg.inner_text() and '10.0.0.20' in dlg.inner_text() and '仍被检测到' in dlg.inner_text()
  assert not dlg.locator('input[type=checkbox]').is_checked()
  dlg.get_by_role('button',name='取消').click()
  assert pg.evaluate('_graph.revision')==7
  pg.locator('.pg-graph-inspect').get_by_role('button',name='忘记设备',exact=True).click()
  dlg.locator('input[type=checkbox]').check()
  dlg.get_by_role('button',name='预览忘记操作').click()
  dlg.get_by_text('预览更改',exact=True).wait_for()
  assert pg.evaluate('_graph.revision')==7
  dlg.locator('input[type=checkbox]').check()
  dlg.get_by_role('button',name='确认并应用').click()
  pg.wait_for_function('_graph.revision===8&&_calls.some(r=>r[0]==="request")')
  assert pg.evaluate('_graph.nodes')==[related] and pg.evaluate('_graph.positions')=={'n-other':pos['n-other'],'local-ap':pos['local-ap']}
  saved=pg.evaluate('JSON.parse(_currentConfig())')
  assert [r['.name'] for r in saved['ponwrt_terminals']]==['main','phone','sensor']
  h=[r for r in saved['dhcp'] if r['.name']=='nas'][0]
  assert 'ip' not in h and 'hostid' not in h and h['leasetime']=='infinite' and h['mac']==[off['mac']]
  assert saved['firewall']==pg.evaluate('JSON.parse(_beforeConfig).firewall')
  # Detected device reappears in the graph naturally; an offline known one
  # with no UCI metadata can be forgotten using the same explicit review.
  pg.locator('[data-node="n-auto-021122334401"]').wait_for()
  pg.evaluate('([g,p])=>{window._graph={revision:9,nodes:[g],positions:p};window._nextFixture={offlineTarget:true}}',[related,{'n-other':pos['n-other']}]);pg.evaluate(BOOT,sources)
  pg.locator('[data-node="n-other"]').click();pg.locator('.pg-graph-inspect').get_by_role('button',name='忘记设备',exact=True).click()
  dlg.get_by_role('button',name='预览忘记操作').click();dlg.locator('input[type=checkbox]').check()
  dlg.get_by_role('button',name='确认并应用').click();pg.wait_for_function('_graph.revision===10')
  assert pg.evaluate('_graph.nodes')==[] and pg.evaluate('_graph.positions')=={}
  # Stale server revision: no graph save or UCI delta.
  pg.evaluate('g=>{window._graph={revision:11,nodes:[g]};window._nextFixture={offlineTarget:true}}',related);pg.evaluate(BOOT,sources)
  pg.locator('[data-node="n-other"]').click();pg.locator('.pg-graph-inspect').get_by_role('button',name='忘记设备',exact=True).click()
  dlg.get_by_role('button',name='预览忘记操作').click();dlg.locator('input[type=checkbox]').check()
  pg.evaluate('_graph.revision=12');dlg.get_by_role('button',name='确认并应用').click()
  dlg.get_by_text('配置已变化或权限不足，请刷新本页后重试。').wait_for()
  assert pg.evaluate('_graph.nodes')==[related] and pg.evaluate('_delta')=={}
  dlg.get_by_role('button',name='取消').click()
  pg.evaluate('g=>{window._graph={revision:13,nodes:[g]};window._nextFixture={offlineTarget:true,readonly:true}}',related);pg.evaluate(BOOT,sources)
  pg.locator('[data-node="n-other"]').click();assert pg.locator('.pg-graph-inspect').get_by_role('button',name='忘记设备',exact=True).is_disabled()
  # Qualified hardware is an explicit source, not silently added to software.
  pg.evaluate("window._graph={revision:0,nodes:[]};window._nextFixture={hardware:'on'}");pg.evaluate(BOOT,sources)
  pg.get_by_text('硬件流量统计',exact=True).first.wait_for()
  pg.locator('button.pg-term-row').filter(has_text='NAS').click()
  pg.evaluate('_tick()')
  detail=pg.locator('.pg-term-detail-grid').inner_text()
  assert '硬件卸载 · 部分流量' in detail and '登记后上传' in detail and '软件上行' in detail,detail
  pg.evaluate("window._nextFixture={hardware:'on',hardwareIdle:true}");pg.evaluate(BOOT,sources)
  pg.locator('button.pg-term-row').filter(has_text='NAS').click()
  pg.evaluate('_tick()')
  detail=pg.locator('.pg-term-detail-grid').inner_text()
  assert '硬件卸载 · 部分流量' in detail and '登记后上传' in detail and detail.count('0 B/s')>=2,detail
  assert '近期出现' in pg.locator('button.pg-term-row').filter(has_text='NAS').inner_text()
  assert pg.locator('.pg-graph-traffic-scope').is_visible()
  nas_card=pg.locator('.pg-graph-device').filter(has_text='NAS')
  assert nas_card.locator('.pg-graph-rate').all_text_contents()==['↓ —','↑ —']
  assert nas_card.locator('.pg-graph-rate').first.get_attribute('title')=='已计量 IPv4 硬件流量'


  pg.evaluate("window._nextFixture={hardware:'off'}");pg.evaluate(BOOT,sources)
  pg.get_by_text('硬件流量统计',exact=True).first.wait_for()
  pg.locator('button.pg-term-row').filter(has_text='NAS').click()
  detail=pg.locator('.pg-term-detail-grid').inner_text()
  assert '软件连接 · 部分流量' in detail and '登记后上传' not in detail
  toggle=pg.get_by_role('switch',name='硬件流量统计')
  assert toggle.get_attribute('aria-checked')=='false'
  toggle.click()
  assert dlg.is_visible(),pg.locator('#notice').inner_text()
  assert '硬件流量统计' in dlg.inner_text(),dlg.inner_text()
  assert '默认关闭' in dlg.inner_text() and not pg.evaluate('_delta')
  dlg.get_by_role('button',name='取消').click()
  pg.evaluate("window._nextFixture={}");pg.evaluate(BOOT,sources)
  assert not pg.get_by_text('硬件流量统计',exact=True).count()
  assert not errors,errors
  print('PASS actual Forget dialog, explicit optional reservation, graph revision, offline/online, reappearance, read-only and untouched advanced/mapping metadata')
  b.close()
 print('PASS real Chromium native LuCI DOM: downstream drag reparent, keyboard/touch, cycle rejection, detected AP conversion, legacy fields, actual obstacle-free SVG, centered manual zoom/pan, responsive non-scaled compact grid, auto reparent/save/undo and isolated warning, compact direct-only and two columns, device detail linkage, reduced motion, persistence/reload; list/search/IPv6, DHCP/forward gates, retired guest controls, XSS-safe, responsive 360/768/1440px.')
if __name__=='__main__':main()
