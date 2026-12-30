'use strict';
'require baseclass';
const kinds=['terminal','switch','ap','router','other'],max=96;
const iconNames=['auto','devices','phone','watch','laptop','tablet','tv','projector','speaker','game','handheld','switch','ap','mediaplayer','router','nas','printer','camera','iot','box'];
const copy=g=>g.map(n=>({...n}));
const endpoint=n=>n.device&&n.mac?n.device+'/'+n.mac:'';
const make=(id,kind='other',x={})=>({id,kind,name:'',model:'',ssid:'',device:'',mac:'',parent:'',port:'',...x});
const text=(s,n)=>typeof s==='string'&&s.length<=n&&!/[<>\u0000-\u001f\u007f]/.test(s);
const isPort=(s,ports)=>ports.includes(s);
const validMac=s=>/^([0-9a-f]{2}:){5}[0-9a-f]{2}$/.test(s);
function validate(g,ports){
 if(!Array.isArray(g)||g.length>max)return false;
 const map=new Map(),macs=new Set();
 for(const n of g){
  if(!n||!/^n-[A-Za-z0-9_-]{1,78}$/.test(n.id)||map.has(n.id)||!kinds.includes(n.kind)||!text(n.name,40)||!text(n.model,40)||!text(n.ssid,32)||!text(n.port,24)||!text(n.parent,80)||!text(n.device,64)||!text(n.mac,17)||Object.keys(n).filter(k=>k!=='icon').sort().join()!=='device,id,kind,mac,model,name,parent,port,ssid'||Object.prototype.hasOwnProperty.call(n,'icon')&&!iconNames.includes(n.icon))return false;
  if(n.mac||n.device){if(!/^[A-Za-z0-9_.:-]+$/.test(n.device)||!validMac(n.mac)||macs.has(n.mac))return false;macs.add(n.mac);}
  else if(n.kind==='terminal')return false;
  if(n.ssid&&n.kind!=='ap')return false;map.set(n.id,n);
 }
 for(const n of g){if(n.parent&&!isPort(n.parent,ports)&&(!map.has(n.parent)||map.get(n.parent).kind==='terminal'))return false;
  let p=n.parent,seen=new Set([n.id]),depth=0;
  while(map.has(p)){if(seen.has(p)||++depth>6)return false;seen.add(p);p=map.get(p).parent;}
 }
 return true;
}
function route(g,id,ports){
 const map=new Map(g.map(n=>[n.id,n])),chain=[];let n=map.get(id);
 while(n&&chain.length<=7){chain.unshift(n);if(isPort(n.parent,ports))return {port:n.parent,chain};n=map.get(n.parent);}
 return null;
}
function observedLocation(g,d,devices,ports){
 const node=g.find(n=>endpoint(n)===d.key)||g.find(n=>n.mac===d.mac);if(!node)return null;
 if(endpoint(node)!==d.key)return {stale:true,ingress:d.routerPort||'',name:'',source:'manual'};
 const p=route(g,node.id,ports);
 if(!p)return {unlinked:true};
 const stale=!!d.wifi||!!d.routerPort&&d.routerPort!==p.port||p.chain.some(n=>{
  const o=devices.find(x=>x.key===endpoint(n))||devices.find(x=>n.mac&&x.mac===n.mac);return !!o&&(o.key!==endpoint(n)||!!o.wifi||!!o.routerPort&&o.routerPort!==p.port);
 });
 if(stale)return {stale:true,ingress:d.routerPort||'',name:'',source:'manual'};
 if(!d.routerPort)return {unverified:true,ingress:'',name:'',source:'manual'};
 // No manual claim about downstream physical port from LLDP peerPort.
 return {ingress:p.port,graphPath:p.chain.slice(0,-1).map(n=>n.name||n.model||n.kind),remotePort:node.port,source:'manual',manualAttachment:true,kind:'graph'};
}
function link(g,parent,child,ports){
 if(parent===child||isPort(child,ports)||!g.some(n=>n.id===child)||!isPort(parent,ports)&&!g.some(n=>n.id===parent&&['switch','ap','router'].includes(n.kind)))return null;
 const a=copy(g);a.find(n=>n.id===child).parent=parent;
 return validate(a,ports)?a:null;
}
function remove(g,id){return g.filter(n=>n.id!==id).map(n=>n.parent===id?{...n,parent:''}:{...n});}
function fromDevice(d,id,label,kind='terminal',parent=''){return make(id,kind,{device:d.device,mac:d.mac,name:text(label,40)?label:'',parent});}
// Only the existing sanitized netifd RPC decides WAN connection state; PON
// registration is independent. Bridge mode cannot see downstream dialing.
function dialState(s,wan){
 if(s?.ok!==true)return {state:'unknown',proto:'',code:null};
 const state=['up','pending','failed','unavailable','down','stopped','bridge','custom'].includes(s.state)?s.state:'unknown';
 const proto=['pppoe','dhcp'].includes(s.proto)?s.proto:'';
 const ponPath=x=>/^pon0(?:\.[1-9][0-9]{0,3})?$/.test(x||'');
 if(state==='bridge'){if(wan?.bridge_kind!=='internet'||!ponPath(wan.bridge_target))return {state:'unknown',proto:'',code:null};}
 else if(!ponPath(wan?.device)||(!proto&&!['unknown','custom'].includes(state)))return {state:'unknown',proto:'',code:null};
 return {state,proto,code:state==='failed'&&proto==='pppoe'&&Number.isInteger(s.exit_code)&&s.exit_code>=1&&s.exit_code<=21?s.exit_code:null};
}
// Same native UInt64 source as the dedicated switch page. Only consecutive,
 // same-ifindex, carrier-up, monotonic samples produce a rate; RX on a LAN
 // port is client upload, TX is client download, in bytes per second.
function portSample(previous,reply){
 const empty={at:null,rows:new Map()};
 if(reply?.ok!==true||reply.known!==true||!Number.isFinite(reply.sampled)||reply.sampled<0||!Array.isArray(reply.ports))return empty;
 const rows=new Map(),seen=new Set(),dups=new Set(),dt=previous?.at==null?NaN:reply.sampled-previous.at;
 const dec=s=>{try{if(typeof s!=='string'||!/^\d{1,20}$/.test(s))return null;const n=BigInt(s);return n<=18446744073709551615n?n:null;}catch(e){return null;}};
 const delta=(a,b)=>{a=dec(a);b=dec(b);return a!==null&&b!==null&&a>=b&&dt>=.5&&dt<=15?Number(a-b)/dt:null;};
 for(const p of reply.ports){
  if(p?.role!=='lan'||!/^lan[1-9][0-9]*$/.test(p.name)||!Number.isSafeInteger(p.ifindex)||p.ifindex<1)continue;
  if(seen.has(p.name)){dups.add(p.name);continue;}seen.add(p.name);
  const carrier=p.admin==='0'?'0':['0','1'].includes(p.carrier)?p.carrier:null;
  const speed=carrier==='1'&&Number.isFinite(p.speed)&&p.speed>0&&p.speed<=1000000?p.speed:null;
  const old=previous?.rows.get(p.name),same=carrier==='1'&&old?.carrier==='1'&&old.ifindex===p.ifindex;
  const stats={rx:typeof p.stats?.rx_bytes==='string'?p.stats.rx_bytes:null,tx:typeof p.stats?.tx_bytes==='string'?p.stats.tx_bytes:null};
  rows.set(p.name,{name:p.name,ifindex:p.ifindex,carrier,speed,stats,up:same?delta(stats.rx,old.stats.rx):null,down:same?delta(stats.tx,old.stats.tx):null});
 }
 for(const n of dups)rows.delete(n);
 return {at:reply.sampled,rows};
}
function positions(p){
 if(!p||typeof p!=='object'||Array.isArray(p)||Object.keys(p).length>max)return false;
 return Object.entries(p).every(([id,v])=>(id==='local-ap'||/^n-[A-Za-z0-9_-]{1,78}$/.test(id))&&v&&Object.keys(v).sort().join()==='x,y'&&['x','y'].every(k=>Number.isInteger(v[k])&&v[k]>=0&&v[k]<=10000));
}
// Graph columns are fixed and keep a horizontal gap. A direct curve is
// retained when its entire bounding box is clear; otherwise choose a free
// horizontal channel across each intervening card column and round corners.
// Expanded rectangles keep an actual stroke away from every visible card.
function wirePath(f,q,obstacles,height,targetY=q.y+q.h/2){
 const sx=f.x+f.w,sy=f.y+f.h/2,tx=q.x,ty=targetY,mid=(sx+tx)/2;
 const cubic=()=>`M ${sx} ${sy} C ${mid} ${sy} ${mid} ${ty} ${tx} ${ty}`;
 if(tx<=sx)return cubic();
 const margin=4,boxes=obstacles.filter(o=>o.x>=sx+1&&o.x+o.w<=tx-1);
 const minY=Math.min(sy,ty),maxY=Math.max(sy,ty);
 if(!boxes.some(o=>o.y-margin<=maxY&&o.y+o.h+margin>=minY))return cubic();
 // Merge horizontally overlapping obstacles into one column, preserving
 // free vertical channels even when terminal rows are partially clipped.
 const cols=[];
 for(const o of boxes.slice().sort((a,b)=>a.x-b.x)){
  const last=cols.at(-1),left=o.x-margin,right=o.x+o.w+margin;
  if(last&&left<=last.right){last.right=Math.max(right,last.right);last.ys.push([o.y-margin,o.y+o.h+margin]);}
  else cols.push({left,right,ys:[[o.y-margin,o.y+o.h+margin]]});
 }
 const nearest=(ys,want)=>{
  let cursor=2,free=[];
  for(const [a,b] of ys.sort((x,y)=>x[0]-y[0])){
   if(a>cursor)free.push([cursor,Math.min(height-2,a)]);
   cursor=Math.max(cursor,b);
  }
  if(cursor<=height-2)free.push([cursor,height-2]);
  const options=free.filter(([a,b])=>b>=a).map(([a,b])=>Math.max(a,Math.min(b,want)));
  return options.length?options.reduce((a,b)=>Math.abs(a-want)<=Math.abs(b-want)?a:b):null;
 };
 let y=sy,right=sx;const points=[[sx,sy]];
 for(const c of cols){
  const want=sy+(ty-sy)*((c.left+c.right)/2-sx)/(tx-sx),free=nearest(c.ys,want);
  if(free===null)return ''; // no safe channel, never draw through a card
  const lane=(right+c.left)/2;
  points.push([lane,y],[lane,free],[c.right,free]);right=c.right;y=free;
 }
 const lane=(right+tx)/2;points.push([lane,y],[lane,ty],[tx,ty]);
 const pts=points.filter((p,i)=>!i||p[0]!==points[i-1][0]||p[1]!==points[i-1][1]);
 let d=`M ${pts[0][0]} ${pts[0][1]}`;
 for(let i=1;i<pts.length-1;i++){
  const a=pts[i-1],b=pts[i],c=pts[i+1],ab=Math.hypot(b[0]-a[0],b[1]-a[1]),bc=Math.hypot(c[0]-b[0],c[1]-b[1]);
  if(!ab||!bc)continue;
  const radius=Math.min(3,ab/2,bc/2),u=[b[0]+(a[0]-b[0])*radius/ab,b[1]+(a[1]-b[1])*radius/ab],v=[b[0]+(c[0]-b[0])*radius/bc,b[1]+(c[1]-b[1])*radius/bc];
  d+=` L ${u[0]} ${u[1]} Q ${b[0]} ${b[1]} ${v[0]} ${v[1]}`;
 }
 const last=pts.at(-1);return d+` L ${last[0]} ${last[1]}`;
}
function freeWirePath(f,q,obstacles,width,height){
 const sx=f.x+f.w,tx=q.x,sy=f.y+f.h/2,ty=q.y+q.h/2;
 if(tx>sx&&!obstacles.some(o=>o.x-3<tx&&o.x+o.w+3>sx&&o.y-3<=Math.max(sy,ty)&&o.y+o.h+3>=Math.min(sy,ty))){const mid=(sx+tx)/2;return `M ${sx} ${sy} C ${mid} ${sy} ${mid} ${ty} ${tx} ${ty}`;}
 const expand=o=>({l:o.x-3,r:o.x+o.w+3,t:o.y-3,b:o.y+o.h+3}),boxes=[...obstacles,f,q].map(expand);
 const sides=o=>[
  {p:[o.x+o.w,o.y+o.h/2],a:[o.x+o.w+6,o.y+o.h/2]},
  {p:[o.x,o.y+o.h/2],a:[o.x-6,o.y+o.h/2]},
  {p:[o.x+o.w/2,o.y+o.h],a:[o.x+o.w/2,o.y+o.h+6]},
  {p:[o.x+o.w/2,o.y],a:[o.x+o.w/2,o.y-6]}];
 const clear=(a,b)=>a[0]===b[0]? !boxes.some(o=>a[0]>o.l&&a[0]<o.r&&Math.max(a[1],b[1])>o.t&&Math.min(a[1],b[1])<o.b):a[1]===b[1]&&!boxes.some(o=>a[1]>o.t&&a[1]<o.b&&Math.max(a[0],b[0])>o.l&&Math.min(a[0],b[0])<o.r);
 const length=ps=>ps.slice(1).reduce((v,p,i)=>v+Math.hypot(p[0]-ps[i][0],p[1]-ps[i][1]),0);
 let best=null,cost=Infinity;
 const consider=(s,t,ps)=>{if(ps.some(p=>p[0]<0||p[0]>width||p[1]<0||p[1]>height))return;for(let i=1;i<ps.length;i++)if(!clear(ps[i-1],ps[i]))return;const points=[s.p,...ps,t.p],v=length(points)+ps.length*9;if(v<cost){cost=v;best=points;}};
 for(const s of sides(f))for(const t of sides(q)){
  const a=s.a,b=t.a,mx=(a[0]+b[0])/2,my=(a[1]+b[1])/2;
  const xs=[mx,a[0],b[0],2,width-2,...boxes.flatMap(o=>[o.l-2,o.r+2])].filter((v,i,z)=>v>=0&&v<=width&&z.indexOf(v)===i).sort((u,v)=>Math.abs(u-mx)-Math.abs(v-mx)).slice(0,24);
  const ys=[my,a[1],b[1],2,height-2,...boxes.flatMap(o=>[o.t-2,o.b+2])].filter((v,i,z)=>v>=0&&v<=height&&z.indexOf(v)===i).sort((u,v)=>Math.abs(u-my)-Math.abs(v-my)).slice(0,24);
  for(const x of xs)consider(s,t,[a,[x,a[1]],[x,b[1]],b]);
  for(const y of ys)consider(s,t,[a,[a[0],y],[b[0],y],b]);
  if(!best)for(const x of xs.slice(0,8))for(const y of ys.slice(0,8)){
   consider(s,t,[a,[x,a[1]],[x,y],[b[0],y],b]);
   consider(s,t,[a,[a[0],y],[x,y],[x,b[1]],b]);
  }
 }
 if(!best)return '';
 const pts=best.filter((p,i)=>!i||p[0]!==best[i-1][0]||p[1]!==best[i-1][1]);
 let d=`M ${pts[0][0]} ${pts[0][1]}`;
 for(let i=1;i<pts.length-1;i++){const a=pts[i-1],b=pts[i],c=pts[i+1],ab=Math.hypot(b[0]-a[0],b[1]-a[1]),bc=Math.hypot(c[0]-b[0],c[1]-b[1]),r=Math.min(2,ab/2,bc/2);if(!r)continue;d+=` L ${b[0]+(a[0]-b[0])*r/ab} ${b[1]+(a[1]-b[1])*r/ab} Q ${b[0]} ${b[1]} ${b[0]+(c[0]-b[0])*r/bc} ${b[1]+(c[1]-b[1])*r/bc}`;}
 const last=pts.at(-1);return d+` L ${last[0]} ${last[1]}`;
}
return baseclass.extend({positions,freeWirePath,wirePath,portSample,dialState,kinds,max,copy,endpoint,make,validate,route,observedLocation,link,remove,fromDevice});
