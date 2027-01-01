'use strict';
'require view';
'require rpc';
'require poll';
'require ui';
'require ponwrt.page as pgPage';
'require ponwrt.icons as icons';

const zh=/^zh/i.test(document.documentElement.lang||'');
const t=(a,b)=>zh?a:_(b);
const callBoard=rpc.declare({object:'system',method:'board'});
const callInfo=rpc.declare({object:'system',method:'info'});
const callVer=rpc.declare({object:'luci',method:'getVersion'});
const callMounts=rpc.declare({object:'luci',method:'getMountPoints',expect:{result:[]}});
const callPorts=rpc.declare({object:'luci',method:'getBuiltinEthernetPorts',expect:{result:[]}});
const callPort=rpc.declare({object:'network.device',method:'status',params:['name']});
const callNetworks=rpc.declare({object:'network.interface',method:'dump',expect:{interface:[]}});
const callLeases=rpc.declare({object:'luci-rpc',method:'getDHCPLeases'});
const safe=p=>p.catch(()=>null);
const val=v=>v==null||v===''?'—':String(v);
function bytes(n){if(!Number.isFinite(Number(n))||n<0||n==null)return '—';return n>=1073741824?(n/1073741824).toFixed(2)+' GiB':n>=1048576?(n/1048576).toFixed(1)+' MiB':(n/1024).toFixed(1)+' KiB';}
function uptime(v){if(!Number.isFinite(v)||v<0)return '—';return Math.floor(v/86400)+t(' 天 ',' d ')+Math.floor(v/3600%24)+' h '+Math.floor(v/60%60)+' m';}
const unknown=()=>E('p',{'class':'pg-muted'},t('数据不可用或当前账户无权限。','Data unavailable or inaccessible to the current account.'));
function field(label,value){return E('div',{'class':'pg-detail-field'},[E('span',{},label),E('strong',{},val(value))]);}
function fields(items){return E('div',{'class':'pg-detail-grid'},items.map(x=>field(x[0],x[1])));}
function meter(label,used,total){
 const ready=Number.isFinite(used)&&Number.isFinite(total)&&used>=0&&total>0, pct=ready?Math.max(0,Math.min(100,Math.round(used*100/total))):null;
 return E('div',{'class':'pg-detail-meter'},[E('div',{},[E('span',{},label),E('strong',{},ready?bytes(used)+' / '+bytes(total):'—')]),E('div',{'class':'pg-health-bar','role':'meter','aria-label':label,'aria-valuemin':0,'aria-valuemax':100,'aria-valuenow':pct==null?undefined:pct},E('b',{'style':'width:'+(pct||0)+'%'}))]);
}
function table(headers,rows){if(!rows?.length)return unknown();return E('div',{'class':'pg-table-wrap'},E('table',{'class':'table'},[E('thead',{},E('tr',{'class':'tr'},headers.map(x=>E('th',{'class':'th'},x)))),E('tbody',{},rows.map(r=>E('tr',{'class':'tr'},r.map(v=>E('td',{'class':'td'},val(v))))))]));}
function addresses(n,key){return Array.isArray(n?.[key])?n[key].map(a=>a.address&&a.mask!=null?a.address+'/'+a.mask:null).filter(Boolean).join(', '):'—';}
async function collect(){
 const [b,s,v,m,p,n,d]=await Promise.all([safe(callBoard()),safe(callInfo()),safe(callVer()),safe(callMounts()),safe(callPorts()),safe(callNetworks()),safe(callLeases())]);
 const ports=Array.isArray(p)?p.map(x=>typeof x==='string'?{device:x,label:x}:x).filter(x=>x&&typeof x.device==='string'&&/^[\w.:-]{1,32}$/.test(x.device)).slice(0,64):[];
 const details=await Promise.all(ports.map(x=>safe(callPort(x.device))));
 return {b,s,v,m,n,d,ports:ports.map((x,i)=>({name:x.label||x.device,device:x.device,detail:details[i]}))};
}
function pieces(data){
 const {b,s,v,m,n,d,ports}=data||{},mem=s?.memory;
 const basic=pgPage.card(t('设备、固件与运行信息','Device, firmware & runtime'),null,fields([
  [t('设备型号','Model'),b?.model],[t('主机名','Hostname'),b?.hostname],[t('硬件架构','Architecture'),b?.system],[t('目标平台','Target'),b?.release?.target],
  [t('固件版本','Firmware version'),b?.release?.description],[t('内核版本','Kernel'),b?.kernel],[t('界面后端','Interface backend'),v?.branch&&v?.revision?v.branch+' '+v.revision:null],
  [t('运行时间','Uptime'),uptime(s?.uptime)],[t('负载（1 / 5 / 15 分钟）','Load average (1 / 5 / 15 min)'),Array.isArray(s?.load)?s.load.slice(0,3).map(v=>(v/65536).toFixed(2)).join(' / '):null]
 ]));
 const used=mem&&mem.total>0&&typeof(mem.available??mem.free)==='number'?mem.total-(mem.available??mem.free):NaN;
 const storage=Array.isArray(m)?m.filter(x=>x&&x.mount&&x.mount!=='/rom'&&x.mount!=='/tmp'&&x.mount!=='/dev').slice(0,64):[];
 const resources=pgPage.card(t('内存与存储','Memory & storage'),null,[
   meter('RAM',used,mem?.total),...(storage.length?storage.map(x=>meter(x.mount,Number(x.size)-Number(x.free),Number(x.size))):[unknown()])]);
 const links=pgPage.card(t('接口与地址','Interfaces & addresses'),t('显示当前 netifd 配置，不发起外部联网探测。','Current netifd configuration; no external reachability test.'),table(
  [t('接口','Interface'),t('协议','Protocol'),t('状态','State'),'IPv4','IPv6'],
  Array.isArray(n)?n.slice(0,96).map(x=>[x.interface,x.proto,typeof x.up==='boolean'?x.up?t('已启用','Up'):t('未启用','Down'):'—',addresses(x,'ipv4-address'),addresses(x,'ipv6-address')]):[]));
 const builtin=pgPage.card(t('物理网口','Physical Ethernet ports'),null,table(
  [t('网口','Port'),t('设备','Device'),t('链路','Link'),t('速率','Link speed'),t('双工','Duplex')],
  (ports||[]).map(x=>{const a=x.detail,link=a?.link||a;return [x.name,x.device,typeof link?.carrier==='boolean'?link.carrier?t('已连接','Connected'):t('未连接','Disconnected'):'—',Number(link?.speed)>0?link.speed+' Mb/s':'—',link?.duplex];})));
 const leases=[...(Array.isArray(d?.dhcp_leases)?d.dhcp_leases:[]),...(Array.isArray(d?.dhcp6_leases)?d.dhcp6_leases:[])].slice(0,128);
 const dhcp=pgPage.card(t('DHCP 租约','DHCP leases'),t('查看当前设备，地址分配可在局域网页面管理。','View current devices. Manage address allocation under Local network.'),table(
  [t('名称','Hostname'),t('地址','Address'),t('MAC 或 DUID','MAC or DUID'),t('有效期','Expires')],
  leases.map(x=>[x.hostname,x.ipaddr||x.ip6addr||x.address,x.macaddr||x.duid,typeof x.expires==='number'?uptime(x.expires):x.expires])));
 return [basic,resources,links,builtin,dhcp];
}
return view.extend({
 load:collect,
 render:function(data){
  const body=E('div',{'class':'pg-device-details'},pieces(data));
  let running=false;
  const refresh=()=>{if(running)return Promise.resolve();running=true;return collect().then(d=>{body.replaceChildren(...pieces(d));}).finally(()=>running=false);};
  const button=E('button',{'class':'btn pg-action','type':'button','click':refresh},[icons.node('activity'),t('刷新状态','Refresh status')]);
  return E('div',{},[pgPage.header(t('设备与系统详情','Device & system details'),t('当前设备的固件、接口、内存和存储状态','Current device firmware, interfaces, memory and storage'),button),body]);
 },handleSave:null,handleSaveApply:null,handleReset:null
});
