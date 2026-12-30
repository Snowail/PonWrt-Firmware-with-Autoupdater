'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const res=path.join(__dirname,'../overlay/www/luci-static/resources/ponwrt/basic'),baseclass={extend:x=>x},icons=new Function('baseclass',fs.readFileSync(path.join(res,'../icons.js'),'utf8'))(baseclass);
const cfg=new Function('baseclass','uci','rpc','ui','dom','page','controls','net',fs.readFileSync(path.join(res,'config.js'),'utf8'))(baseclass,{},{declare:()=>()=>{}},{},{},{},{},{tr:x=>x});
const fw=new Function('baseclass','cfg','dns',fs.readFileSync(path.join(res,'firewall-model.js'),'utf8'))(baseclass,cfg,{});
const m=new Function('baseclass','cfg','fw','icons',fs.readFileSync(path.join(res,'terminals-model.js'),'utf8'))(baseclass,cfg,fw,icons);
const sec=(type,name,o)=>({'.type':type,'.name':name,...o});
const data={state:{ponwrt_terminals:[sec('defaults','main',{})],network:[sec('interface','lan',{proto:'static',device:'br-lan',ipaddr:'10.0.0.1',netmask:'255.255.255.0'}),sec('interface','guest',{proto:'static',device:'br-guest',ipaddr:'10.1.0.1',netmask:'255.255.255.0'})],dhcp:[sec('dhcp','lan',{interface:'lan'}),sec('dhcp','guest',{interface:'guest'})],firewall:[sec('zone','lan',{name:'lan',network:['lan']}),sec('zone','wan',{name:'wan',network:['wan','wan6'],masq:'1'})],dropbear:[sec('dropbear','main',{Port:'22'})],uhttpd:[sec('uhttpd','main',{listen_http:['0.0.0.0:80'],listen_https:['0.0.0.0:443']})]}};
const d={key:'br-lan/02:00:00:00:00:01',device:'br-lan',network:'lan',mac:'02:00:00:00:00:01',ips:['10.0.0.20','2001:db8::1'],separate:false};
const g={key:'br-guest/02:00:00:00:00:02',device:'br-guest',network:'guest',mac:'02:00:00:00:00:02',ips:['10.1.0.20'],separate:true};
const s={ok:true,complete:true,flowComplete:true,devices:[d,g],flows:[]},dyn={rules:[]};
assert(m.profilePlan(data,d,'家庭 NAS','nas')[0].values.icon==='nas');
assert(m.profilePlan(data,d,'','devices')[0].values.icon==='devices');
assert(m.profilePlan(data,d,'','auto')[0].values.icon==='auto');
for(const kind of ['projector','speaker'])assert(m.profilePlan(data,d,'Living room',kind)[0].values.icon===kind);
assert.equal(icons.infer('天猫精灵X1'),'speaker');assert.equal(icons.infer('极米投影仪'),'projector');assert.equal(icons.infer('HomePod Mini'),'speaker');
assert.deepEqual(Object.keys(icons.presets).sort(),Object.keys(icons.chinese).sort());
for(const key of ['devices','phone','laptop','tablet','tv','game','router','printer','camera','box','projector','speaker'])assert(/[\u4e00-\u9fff]/.test(icons.chinese[key]),key);
for(const [name,kind] of [['Eugene-iPhone','phone'],['iPhone14,3','phone'],['iPad14,3','tablet'],['Apple Watch','watch'],['Galaxy S24','phone'],['SM-T970','tablet'],['Android TV','tv'],['TrueNAS','nas'],['MacBook Pro','laptop'],['lunarsensor','iot'],['Nintendo Switch','handheld'],['Apple TV','mediaplayer'],['MOSS','devices'],['Switch','devices'],['android-a1b2c3','devices'],['<iPhone>','devices']])assert.equal(icons.infer(name),kind,name);
assert.equal(icons.infer('unknown','iPhone'),'phone');
const vm=require('node:vm'),home=fs.readFileSync(path.join(__dirname,'../tools/graphite/npu-home.js'),'utf8'),legacy={};
const homeCtx={URL,_:s=>s,document:{documentElement:{lang:'zh-cn'}},rpc:{declare:()=>()=>Promise.resolve({})},pgIcons:icons,localStorage:{getItem:k=>legacy[k]}};
vm.createContext(homeCtx);const homeApi=vm.runInContext(home+';({pgClientIcon,setProfiles:p=>{pgProfiles=p;}})',homeCtx);
const client={mac:d.mac,displayName:'iPhone'};assert.equal(homeApi.pgClientIcon(client),'phone');
legacy['ponwrt.client-icon.'+d.mac]='camera';assert.equal(homeApi.pgClientIcon(client),'camera');
homeApi.setProfiles({a:{'.type':'terminal',device:'br-lan',mac:d.mac,icon:'devices'}});assert.equal(homeApi.pgClientIcon(client),'devices');
homeApi.setProfiles({a:{'.type':'terminal',device:'br-lan',mac:d.mac,icon:'auto'}});assert.equal(homeApi.pgClientIcon(client),'phone');
console.log('PASS shared conservative device icon inference, explicit Desktop override and Automatic reset, dashboard parity.');
assert(!m.profilePlan(data,d,'bad\n','nas')&&!m.profilePlan(data,d,'name','nope'));
assert(m.leasePlan(data,d,'10.0.0.20',s)[0].type==='host');assert(!m.leasePlan(data,d,'10.0.0.1',s));
assert(!m.leasePlan(data,d,'10.0.0.20',{...s,devices:[d,{...g,ips:['10.0.0.20']}]}));
data.state.dhcp.push(sec('host','assigned',{mac:[d.mac],ip:'10.0.0.20',hostid:'00ab',leasetime:'infinite'}));
assert.equal(m.lease(data,d).ip,'10.0.0.20');assert.equal(m.lease(data,d).hostid,'ab');assert(!m.lease(data,d).conflict);
const advanced=data.state.dhcp.at(-1);advanced.tag='advanced';assert.equal(m.lease(data,d).ip,'10.0.0.20');assert.equal(m.lease(data,d).hostid,'ab');assert(!m.lease(data,d).conflict);assert.deepEqual(m.reservationPlan(data,d,{ip:'10.0.0.31'},s,{dhcp_leases:[],dhcp6_leases:[]})[0].values,{ip:'10.0.0.31'});delete advanced.tag;
data.state.dhcp.push(sec('host','multi',{mac:[d.mac],ip:'10.1.0.20',hostid:'abcd',interface:['guest']}));assert.deepEqual(m.lease(data,d).ips,['10.0.0.20']);assert(!m.lease(data,d).conflict);data.state.dhcp.pop();
assert.equal(cfg.hostIdLabel('0001000200030004'),'::1:2:3:4');assert.equal(cfg.hostId('::1:2:3:4'),'1000200030004');assert.equal(cfg.hostId('::'),null);
assert.equal(m.ipv6Suffix('fd12:3456:789a::ab'),'ab');assert.equal(m.ipv6Suffix('2001:db8::ab'),'ab');assert.equal(m.ipv6Suffix('fe80::ab'),null);
assert.equal(m.previewIPv6('2001:db8:1234:0::aaa','::beef'),'2001:db8:1234::beef');assert.equal(m.previewIPv6('fd12:3456:789a:4::1234','::1:2:3:4'),'fd12:3456:789a:4:1:2:3:4');assert.equal(m.previewIPv6('2001:db8::abcd',''),'2001:db8::abcd');assert.equal(m.previewIPv6('fe80::1','::beef'),'fe80::1');
const noLeases={dhcp_leases:[],dhcp6_leases:[]};
assert.deepEqual(m.reservationPlan(data,d,{ip:'10.0.0.31',hostid:'::ab'},s,noLeases)[0].values,{ip:'10.0.0.31'}); // valid unused custom address
assert(!m.reservationPlan(data,d,{ip:'10.0.0.31'},s)); // no live lease evidence
assert(!m.reservationPlan(data,d,{ip:'10.0.0.31'},s,{dhcp_leases:[{ipaddr:'10.0.0.31',macaddr:g.mac}],dhcp6_leases:[]}));
assert.deepEqual(m.reservationPlan(data,d,{ip:'',hostid:'::ab'},s,noLeases)[0].values,{ip:null}); // keep IPv6 metadata
assert.deepEqual(m.reservationPlan(data,d,{ip:'10.0.0.20',hostid:'::1234'},s,noLeases)[0].values,{hostid:'1234'});
assert.deepEqual(m.reservationPlan(data,d,{ip:'10.0.0.20',hostid:''},s,noLeases)[0].values,{hostid:null}); // keep IPv4 metadata
assert(!m.reservationPlan(data,d,{hostid:'::1'},s,noLeases));
data.state.dhcp.push(sec('host','other',{mac:[g.mac],hostid:'1234'}));
assert(!m.reservationPlan(data,d,{hostid:'::1234'},s,noLeases));data.state.dhcp.pop();
assert.deepEqual(m.reservationPlan(data,d,{ip:'10.0.0.31',hostid:'::1234'},s,noLeases)[0].values,{ip:'10.0.0.31',hostid:'1234'});
const profile6={...d,ips:[...d.ips,'fd12::ab','fe80::abcd']},r6=m.reservation(data,profile6,{...s,devices:[profile6,g]},noLeases);
assert.deepEqual(r6.public6,['2001:db8::1']);assert.deepEqual(r6.local6,['fd12::ab']);
assert(!r6.suggestion6); // no SLAAC suggestion without DHCPv6 lease
assert.equal(m.reservation(data,profile6,{...s,devices:[profile6,g]},{...noLeases,dhcp6_leases:[{macaddr:d.mac,ip6addr:'fd12::ab',duid:'00030001020000000001'}]}).suggestion6,'ab');
const off={...d,ips:[],historical:true},offInv={...s,devices:[g],lan6:['2001:db8::1','fd12:3456:789a::1','fe80::1']};
assert(m.reservation(data,off,offInv,noLeases).canEdit);
assert.deepEqual(m.reservationPlan(data,off,{ip:'10.0.0.31',hostid:'::beef'},offInv,noLeases)[0].values,{ip:'10.0.0.31',hostid:'beef'});
assert(!m.reservationPlan(data,{...off,historical:false},{ip:'10.0.0.31'},offInv,noLeases));
assert(!m.reservationPlan(data,off,{ip:'10.0.0.31'},{...offInv,devices:[g,{...d,key:'br-guest/'+d.mac,device:'br-guest',network:'guest'}]},noLeases));
assert(!m.reservationPlan(data,off,{ip:'10.0.0.31'},{...offInv,devices:[{...g,ips:['10.0.0.31']}]},noLeases));
assert(!m.reservationPlan(data,off,{ip:'10.0.0.31'},offInv,{...noLeases,dhcp_leases:[{ipaddr:'10.0.0.31',macaddr:g.mac}]}));
assert.deepEqual(m.reservation(data,off,offInv,noLeases).prefixes,['2001:db8::1','fd12:3456:789a::1']);
assert.deepEqual(m.reservation(data,profile6,{...s,devices:[profile6,g],lan6:offInv.lan6},{...noLeases,dhcp6_leases:[{macaddr:d.mac,ip6addrs:['fd12::ab/128','2001:db8::1/128']}]}).assigned6,['fd12::ab','2001:db8::1']);


assert(m.forwardPlan(data,d,'10.0.0.20','tcp','8443','443',dyn,s)[0].values.dest_ip==='10.0.0.20');
assert(!m.forwardPlan(data,d,'10.0.0.20','tcp','22','443',dyn,s));
assert(!m.forwardPlan(data,d,'10.0.0.20','tcp','8443','443',{rules:[{proto:'TCP',extport:8443}]},s));
assert.equal(m.guestPlan,undefined);assert.equal(m.guest,undefined); // no ordinary guest setup or status
assert(m.localNet(data,g)&&!m.leasePlan(data,g,'10.1.0.20',s)); // an existing manually configured separate network remains readable
const ppe=(bytes)=>({bound_count:1,entries:[{index:'001',state:'BND',type:'IPv4 HNAPT',orig:'10.0.0.20:2222->198.51.100.8:443',new_flow:'203.0.113.9:2222->198.51.100.8:443',bytes}]});
const snap=(up,down)=>({...s,flows:[{device:d.key,key:'ct|fixture',up,down}]});
let a=m.sample(null,snap(100,200),ppe(1000),1000);assert(!a.rates.size&&!a.totals.size);
let b=m.sample(a,snap(200,500),ppe(1200),6000);assert.deepEqual(b.rates.get(d.key),{up:60,down:60});assert.deepEqual(b.totals.get(d.key),{up:300,down:300});
const c=m.sample(b,snap(30,60),ppe(20),11000);assert.equal(c.rates.get(d.key).up,null);assert.deepEqual(c.totals.get(d.key),{up:300,down:300});
const missing=m.sample(c,null,null,16000),resumed=m.sample(missing,snap(500,800),ppe(2000),21000);assert(!resumed.rates.size);assert.deepEqual(resumed.totals.get(d.key),{up:300,down:300});
assert(!m.hardwareFlows({bound_count:1,entries:[{index:'001',state:'BND',type:'IPv6 ROUTE',bytes:100}]},[d]).flows.length);
console.log('PASS terminal model: native profile and reservation, mapping conflicts/management ports, manual separate network reservation, real matched CPU+PPE deltas, reset/gap/IPv6 unknown.');

const td={...d,ports:['lan1'],routerPort:'lan1',sharedUplink:true,uplinkKnown:true,uplink:{kind:'switch',name:'Fixture Switch',mac:'02:00:00:00:00:a0',peerPort:'Port 6'},infrastructure:false};
const ts={...s,devices:[td],topology:{ports:[{port:'lan1',shared:true}]}};
let loc=m.pathInfo(data,td,[td]);assert.equal(loc.name,'Fixture Switch');assert.equal(loc.peerPort,'Port 6');assert.equal(loc.remotePort,'');assert.equal(loc.source,'lldp');
let tp=m.topologyPlan(data,td,{name:'',kind:'switch',parent:'Living room AP',remotePort:'Port 3'},ts);
assert(tp&&tp.length===1&&tp[0].type==='attachment'&&tp[0].values.uplink===td.uplink.mac);
data.state.ponwrt_terminals.push(sec('attachment','attach',tp[0].values));
loc=m.pathInfo(data,td,[td]);assert(loc.manualAttachment&&loc.parent==='Living room AP'&&loc.remotePort==='Port 3');
assert.equal(m.pathInfo(data,{...td,routerPort:'lan2'},[]).remotePort,'');
assert.equal(m.pathInfo(data,{...td,uplink:{...td.uplink,mac:'02:00:00:00:00:a1'}},[]).remotePort,'');
const nopeer={...td,uplinkKnown:false,uplink:null};
assert.equal(m.pathInfo(data,nopeer,[nopeer]).name,'');
tp=m.topologyPlan(data,nopeer,{name:'SKS3200',kind:'switch',parent:'',remotePort:'Port 2'}, {...ts,devices:[nopeer]});
assert(tp&&tp.some(x=>x.type==='uplink')&&tp.some(x=>x.values?.uplink==='SKS3200'));
assert(!m.topologyPlan(data,td,{name:'<img>',kind:'switch',parent:'',remotePort:''},ts));
assert(!m.topologyPlan(data,td,{name:'',kind:'switch',parent:'AP',remotePort:'Port 3'},{...ts,devices:[{...td,routerPort:null}]}));
console.log('PASS path source, LLDP uplink vs downstream, manual annotations anchored to current ingress and identity, stale/malformed labels rejected.');
