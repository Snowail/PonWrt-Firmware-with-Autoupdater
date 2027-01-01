// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require dom';
'require poll';
'require fs';
'require network';
'require ponwrt.page as page';
'require ponwrt.network-page as net';
'require ponwrt.detailed-status as status';
const tr=net.tr;
const known={
 '10_system':['router',()=>tr('系统信息','System'),status.system],
 '20_memory':['chip',()=>tr('内存','Memory'),status.memory],
 '25_storage':['nas',()=>tr('存储','Storage'),status.storage],
 '29_ports':['network',()=>tr('端口状态','Port status'),null],
 '30_network':['cloud',()=>tr('网络','Network'),status.network],
 '40_dhcp':['devices',()=>tr('DHCP 租约','DHCP Leases'),null],
 '70_ddns':['cloud',()=>tr('动态 DNS','Dynamic DNS'),status.ddns],
 '80_upnp':['route',()=>tr('当前生效的 UPnP IGD 及 PCP/NAT-PMP 映射','Active UPnP IGD & PCP/NAT-PMP Port Maps'),null]
};
const unavailable=()=>E('p',{class:'pg-muted'},tr('状态暂不可读。','Status unavailable.'));
const includeTitle=(id,m)=>m?.title||id.replace(/^\d+_/,'').replaceAll('_',' ');
return view.extend({
 handleSaveApply:null,handleSave:null,handleReset:null,
 async load(){
  // Preserve native include discovery and addon extension mechanism. The
  // same native modules supply all original data and native lease actions.
  const files=await L.resolveDefault(fs.list('/www'+L.resource('view/status/include')),[]);
  return Promise.all(files.filter(e=>e.type==='file'&&/^[\w-]+\.js$/.test(e.name)).sort((a,b)=>a.name.localeCompare(b.name)).map(async e=>{
   const id=e.name.replace(/\.js$/,'');
   try{return {id,module:await L.require('view.status.include.'+id)};}catch(e){return {id,module:null};}
  }));
 },
 async render(includes){
  const root=E('div',{class:'pg-network-page pg-detailed-status'},[
   net.styles(),E('link',{rel:'stylesheet',href:L.resource('ponwrt/connections.css')+'?v='+encodeURIComponent(L.env.resource_version||'2')}),
   E('link',{rel:'stylesheet',href:L.resource('ponwrt/detailed-status.css')+'?v='+encodeURIComponent(L.env.resource_version||'2')}),
   page.header(tr('详细系统状态','Detailed system status'),tr('系统资源、物理端口、网络拓扑及实时服务状态。','System resources, physical ports, topology and live service status.'))
  ]);
  const all=Array.isArray(includes)?includes:[],slots=new Map(),memoryStorage=E('div',{class:'pg-status-paired'}),ports=status.switchStatus.create(),topology=status.createTopology();
  const dhcp6Body=E('div'),dhcp6Card=net.section('network',tr('DHCPv6 统计','DHCPv6 Statistics'),null,[dhcp6Body]);dhcp6Card.hidden=true;
  let mounted=false,busy=false;
  for(const item of all){
   const {id,module}=item,k=known[id],body=E('div'),title=k?k[1]():includeTitle(id,module),card=net.section(k?k[0]:'info',title,null,[body]);slots.set(id,{body,card});
   if(id==='20_memory'||id==='25_storage'){memoryStorage.append(card);if(!memoryStorage.parentNode)root.append(memoryStorage);}
   else root.append(card);
   if(id==='40_dhcp')root.append(dhcp6Card);
   if(id==='50_dsl')card.hidden=true;
   if(id==='29_ports'){
    // The shared physical ports component already includes status and counters.
    // Native data is used only to surface actual supplemental VLAN/PoE.
    const extra=E('div',{hidden:true});body.append(ports.node,extra);slots.get(id).portExtra=extra;
    root.append(topology.node);
   }
   if(id!=='29_ports')body.append(unavailable());
  }
  if(!slots.has('29_ports')){
   root.append(net.section('network',tr('端口状态','Port status'),null,[ports.node]),topology.node);
  }
  if(!all.length)root.prepend(E('p',{class:'pg-muted'},tr('未读取到原生系统状态模块。','No native system status modules could be loaded.')));
  let perms=await status.allowWrite();
  async function refresh(){
   if(busy)return;busy=true;
   try{
    await network.flushCache().catch(()=>null);
    const [responses,w]=await Promise.all([
     Promise.all(all.map(async x=>{try{return {ok:!!x.module,data:x.module?.load?await x.module.load():null};}catch(e){return {ok:false};}})),
     status.readPorts()
    ]);
    ports.update(w);
    await topology.update(w).catch(()=>null);
    for(const [i,{id,module}] of all.entries()){
     const slot=slots.get(id),res=responses[i];if(!slot)continue;
     if(!res?.ok){if(id==='30_network')dhcp6Card.hidden=true;if(id==='29_ports'){slot.portExtra.hidden=true;}else if(id==='50_dsl'){slot.card.hidden=true;}else dom.content(slot.body,unavailable());continue;}
     try{
      let rendered=null;
      if(id==='30_network'){const dhcp6=status.dhcp6Stats(res.data);dhcp6Card.hidden=dhcp6==null;dom.content(dhcp6Body,dhcp6??[]);}
      if(known[id]?.[2])rendered=known[id][2](res.data);
      else if(id==='29_ports')rendered=status.portExtras(res.data);
      else if(id==='50_dsl'&&(!res.data?.state||!res.data?.downstream||!res.data?.upstream))rendered=null;
      else if(typeof module?.render==='function')rendered=module.render(status.nativeData(id,res.data));
      else rendered=module?.content;
      if(id==='29_ports'){slot.portExtra.hidden=rendered==null;dom.content(slot.portExtra,rendered??[]);continue;}
      if(id==='40_dhcp'||id==='80_upnp'){
       if(rendered!=null)rendered=status.compactNative(rendered,id==='40_dhcp'?perms.dhcp:perms.upnp);
      }
      if(typeof module?.oneshot==='function'){module.oneshot(res.data);module.oneshot=null;}
      slot.card.hidden=rendered==null;dom.content(slot.body,rendered??[]);
     }catch(e){if(id==='30_network')dhcp6Card.hidden=true;slot.card.hidden=id==='50_dsl';if(id==='29_ports')slot.portExtra.hidden=true;else if(id!=='50_dsl')dom.content(slot.body,unavailable());}
    }
   }finally{busy=false;}
  }
  await refresh();
  const sampler=()=>{if(!root.isConnected){if(mounted)poll.remove(sampler);return;}mounted=true;if(!document.hidden)return refresh();};
  poll.add(sampler,5);
  return root;
 }
});
