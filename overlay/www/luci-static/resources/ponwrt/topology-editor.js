'use strict';
'require baseclass';
'require ui';
'require rpc';
'require ponwrt.icons as icons';
'require ponwrt.controls as controls';
'require ponwrt.network-page as net';
'require ponwrt.basic.topology-model as M';
const tr=net.tr,read=rpc.declare({object:'ponwrt.topology',method:'read',reject:true}),save=rpc.declare({object:'ponwrt.topology',method:'save',params:['revision','graph','positions'],reject:true});
const t=(v)=>document.createTextNode(String(v??''));
const kindName=k=>({switch:tr('交换机','Switch'),ap:tr('无线 AP','Wi-Fi AP'),router:tr('路由器','Router'),terminal:tr('终端','Terminal'),other:tr('其他设备','Other device')})[k];
const ico=k=>({switch:'switch',ap:'ap',router:'router',other:'box',terminal:'devices'})[k]||'devices';
const button=(label,fn,kind='secondary',disabled=false)=>controls.button(label,{onClick:fn,kind,disabled});
const ns='http://www.w3.org/2000/svg',LOCAL_AP='local-ap';
function svg(tag,props){const el=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(props))el.setAttribute(k,v);return el;}
function field(label,defaultValue,max){const el=E('input',{type:'text',maxlength:max,value:defaultValue,'aria-label':label});return [controls.field(label,el),el];}
function create(opts){
 const readOnly=opts.readOnly===true;
 const holder=E('div',{class:'pg-graph-editor'}),viewport=E('div',{class:'pg-graph-viewport',tabindex:0,'aria-label':tr('网络拓扑图，可滚动查看','Scrollable network topology')}),extent=E('div',{class:'pg-graph-extent'}),canvas=E('div',{class:'pg-graph-canvas'}),toolbar=E('div',{class:'pg-graph-actions'}),status=E('p',{class:'pg-graph-status','aria-live':'polite'}),inspector=E('div',{class:'pg-graph-inspect'});
 const style=E('link',{rel:'stylesheet',href:L.resource('ponwrt/topology.css')});holder.append(style,toolbar,viewport,E('small',{class:'pg-muted pg-graph-traffic-scope'},tr('端口显示全部流量；终端和中继显示已计量部分（— 表示流量未知）。','Ports show total traffic; clients and network devices show measured portions (— means unknown).')));if(!readOnly)holder.append(inspector,status);viewport.append(extent);extent.append(canvas);
 const pendingProfiles=new Map();
 let saved=[],draft=[],savedPositions={},revision=0,loaded=false,failed=false,dirty=false,live=null,portSamples=null,labels=()=>'',selected=null,picked=null,dragFrom=null,ports=[],visual=[],saving=false,touch=null,pan=null,suppressClick=null,zoom=1,autoFit=true,intrinsicW=0,intrinsicH=0,centerBank=()=>{};
 const hint=tr('将设备拖到新的上游卡片即可更改接入，布局自动整理。空格键或长按拾取后选择上游。','Drag a device onto an upstream card to reconnect. Layout is automatic. Space or long press picks up; then choose an upstream.');
 const zoomLabel=E('span',{class:'pg-graph-zoom-label','aria-live':'polite'},'100%');
 function updateScale(){extent.style.width=Math.max(1,intrinsicW*zoom)+'px';extent.style.height=Math.max(1,intrinsicH*zoom)+'px';canvas.style.transform='scale('+zoom+')';zoomLabel.textContent=Math.round(zoom*100)+'%';}
 function setZoom(next,x=viewport.clientWidth/2,y=viewport.clientHeight/2){autoFit=false;const old=zoom,px=(viewport.scrollLeft+x)/old,py=(viewport.scrollTop+y)/old;zoom=Math.max(.03,Math.min(1.75,next));render();viewport.scrollLeft=px*zoom-x;viewport.scrollTop=py*zoom-y;centerBank();}
 const zoomTools=E('div',{class:'pg-graph-zoom'},[button('−',()=>setZoom(zoom/1.2)),zoomLabel,button('+',()=>setZoom(zoom*1.2)),button(tr('恢复默认','Reset zoom'),()=>{autoFit=true;render();viewport.scrollLeft=0;viewport.scrollTop=0;centerBank();})]);
 zoomTools.children[0].setAttribute('aria-label',tr('缩小','Zoom out'));zoomTools.children[2].setAttribute('aria-label',tr('放大','Zoom in'));
 viewport.addEventListener('wheel',e=>{if(!e.ctrlKey)return;e.preventDefault();const b=viewport.getBoundingClientRect();setZoom(zoom*(e.deltaY<0?1.12:1/1.12),e.clientX-b.left,e.clientY-b.top);},{passive:false});
 let centerPending=false;viewport.addEventListener('scroll',()=>{if(centerPending)return;centerPending=true;requestAnimationFrame(()=>{centerPending=false;centerBank();});},{passive:true});
 viewport.addEventListener('pointerdown',e=>{if(e.button!==0||e.pointerType!=='mouse'||![canvas,viewport,extent].includes(e.target))return;pan={id:e.pointerId,x:e.clientX,y:e.clientY,left:viewport.scrollLeft,top:viewport.scrollTop};viewport.setPointerCapture(e.pointerId);viewport.classList.add('pg-graph-panning');});
 viewport.addEventListener('pointermove',e=>{if(pan?.id===e.pointerId){viewport.scrollLeft=pan.left+pan.x-e.clientX;viewport.scrollTop=pan.top+pan.y-e.clientY;}});
 const endPan=e=>{if(pan?.id===e.pointerId){pan=null;viewport.classList.remove('pg-graph-panning');}};viewport.addEventListener('pointerup',endPan);viewport.addEventListener('pointercancel',endPan);viewport.addEventListener('lostpointercapture',endPan);
 const devs=()=>Array.isArray(live?.devices)?live.devices:[];
 const observed=n=>n&&(devs().find(d=>d.key===M.endpoint(n))||devs().find(d=>n.mac&&d.mac===n.mac));
 const reachable=d=>!!d&&(['associated','reachable'].includes(d.state)||opts.activity?.(d));
 const localAp=()=>{const a=live?.topology?.localAp;return a&&Number.isInteger(a.radios)&&a.radios>0&&['up','down','unknown'].includes(a.state)?a:null;};
 const localAssociated=d=>!!d&&d.state==='associated'&&!!d.wifi&&localAp()?.state==='up'&&Array.isArray(localAp()?.interfaces)&&localAp().interfaces.includes(d.wifi);
 const profileTarget=n=>{
  if(!n||!n.mac||!n.device)return observed(n);
  const historical=saved.some(x=>M.endpoint(x)===M.endpoint(n)&&x.mac===n.mac&&x.device===n.device);
  const d=observed(n);
  if(d&&d.key===M.endpoint(n))return {...d,historical};
  if(d)return d;
  return {key:M.endpoint(n),mac:n.mac,device:n.device,network:'lan',ips:[],name:n.name,model:n.model,historical};
 };
 const nodeProfile=n=>{const d=profileTarget(n),p=d&&opts.profile?.(d),q=d&&pendingProfiles.get(d.key);return p&&q?{...p,alias:q.name,icon:q.kind==='auto'?icons.infer(q.name,d.name,d.model):q.kind,iconExplicit:q.kind!=='auto'}:p;};
 const nodeName=n=>{if(!n)return '—';const p=nodeProfile(n),d=observed(n);return p?.alias||(n?.kind==='terminal'&&d?labels(d):'')||n?.name||n?.model||kindName(n?.kind)||'—';};
 const nodeIcon=n=>{const p=nodeProfile(n);return p?.iconExplicit?p.icon:n.icon&&n.icon!=='auto'?n.icon:n.kind==='terminal'?(p?.icon||icons.infer(n.name,n.model)):ico(n.kind);};
 const note=s=>{if(!readOnly)status.replaceChildren(t(s));else if(failed){if(!status.isConnected)holder.append(status);status.replaceChildren(t(tr('拓扑配置暂不可读。','Topology configuration unavailable.')));}else status.remove();};
 const editable=()=>!readOnly&&loaded&&!failed&&opts.canWrite()&&!saving;
 const normalize=n=>M.make(n.id,n.kind,{name:n.name,model:n.model,ssid:n.ssid,device:n.device,mac:n.mac,parent:n.parent,port:n.port,...(n.icon?{icon:n.icon}:{})});
 const autoid=d=>'n-auto-'+d.mac.replaceAll(':','');
 function viewNodes(){
  const nodes=M.copy(draft).map(n=>({...n,manual:true})),ap=localAp();
  // A native-only synthetic root is never a persisted manual node. Reserve
  // one visual slot, keeping the 96-node bound and every retained parent.
  if(ap){
   if(nodes.length>=M.max){const parents=new Set(nodes.map(n=>n.parent)),i=nodes.findLastIndex(n=>!parents.has(n.id));if(i>=0)nodes.splice(i,1);}
   nodes.push({id:LOCAL_AP,kind:'ap',name:tr('光猫 AP','Router AP'),parent:'',local:true,actual:true});
   for(const n of nodes){const d=observed(n);if(d?.key===M.endpoint(n)&&localAssociated(d)){n.parent=LOCAL_AP;n.localClient=true;n.manual=false;}}
  }
  const byMac=new Map(nodes.filter(n=>n.mac).map(n=>[n.mac,n]));
  const peers=new Map(),groups=new Map();
  for(const p of ports){
   if(nodes.length>=M.max)break;
   const q=live?.topology?.ports?.find(x=>x.port===p),peer=q?.uplinkKnown?q.neighbor:null;
   if(peer){
    const existing=peer.mac&&byMac.get(peer.mac)||nodes.find(n=>n.id==='n-peer-'+p);
    if(existing){peers.set(p,existing);continue;}
    const d=devs().find(x=>x.mac===peer.mac),id=d?autoid(d):'n-peer-'+p,base=d?M.fromDevice(d,id,peer.name||labels(d),peer.kind,p):M.make(id,peer.kind,{name:peer.name||peer.mac||kindName(peer.kind),parent:p});
    if(d&&byMac.has(d.mac))continue;
    const n={...base,actual:true,neighbor:true};nodes.push(n);if(n.mac)byMac.set(n.mac,n);peers.set(p,n);
   }else if(revision===0){
    const q=opts.legacyUplink?.(p);
    if(q?.name&&!q.conflict){
     const n={...M.make('n-legacy-'+p,q.kind,{name:q.name,parent:p}),legacy:true};
     if(!nodes.some(x=>x.id===n.id||x.parent===p&&x.kind!=='terminal'))nodes.push(n);
     peers.set(p,n);
    }
   }
  }
  for(const d of devs()){
   if(nodes.length>=M.max)break;
   if(!d.mac||byMac.has(d.mac))continue;
   const p=ports.includes(d.routerPort)?d.routerPort:'',parent=localAssociated(d)?LOCAL_AP:p&&peers.has(p)?peers.get(p).id:p;
   let k=d.infrastructure&&d.uplink?.kind?d.uplink.kind:'terminal',pr=parent;
   if(d.infrastructure&&peers.get(p)?.mac===d.mac)pr=p;
   const n={...M.fromDevice(d,autoid(d),labels(d),k,pr),actual:true,shared:!!d.sharedUplink,wifi:d.wifi||'',localClient:localAssociated(d)};
   if(!n.localClient&&revision===0&&p&&peers.has(p)){
    const a=opts.legacyAttachment?.(d,p);
    if(a?.port&&!a.conflict){n.port=a.port;n.legacy=true;}
    if(a?.parent&&!a.conflict){const prefix=peers.get(p).id+'-'+a.parent;
     let ap=groups.get(prefix);if(!ap&&nodes.length<M.max-1){ap={...M.make('n-legacy-ap-'+groups.size,'ap',{name:a.parent,parent:peers.get(p).id}),legacy:true};groups.set(prefix,ap);nodes.push(ap);}if(ap){n.parent=ap.id;n.port=a.port||'';n.legacy=true;}
    }
   }
   nodes.push(n);byMac.set(d.mac,n);
  }
  return nodes;
 }
 function propagate(){
  visual=viewNodes();const present=new Set(visual.map(x=>x.id));if(selected&&!present.has(selected)&&!ports.includes(selected))selected=null;if(picked&&!present.has(picked))picked=null;
  render();opts.onChange?.();
 }
 function promote(g,id){
  if(id===LOCAL_AP||visual.some(n=>n.id===id&&n.localClient))return false;
  if(!id||ports.includes(id)||g.some(n=>n.id===id))return true;
  const n=visual.find(x=>x.id===id);if(!n||!promote(g,n.parent))return false;
  // No auto terminal can quietly become a parent; convert explicitly first.
  g.push(normalize(n));return true;
 }
 const canPlace=id=>canMove(id);
 const canMove=id=>!!id&&!ports.includes(id)&&id!==LOCAL_AP&&visual.some(n=>n.id===id&&!n.local&&!n.localClient);
 const canParent=id=>ports.includes(id)||visual.some(n=>n.id===id&&!n.local&&!n.localClient&&['switch','ap','router'].includes(n.kind));
 function choose(id){picked=id;render();note(tr('已拾取设备，选择新的上游。按 Esc 取消。','Device picked. Choose a new upstream; Escape cancels.'));}
 function connect(parent,child){
  if(!editable()||!canParent(parent)||!canMove(child)||parent===child){note(tr('请选择有效的上游 LAN、交换机、AP 或路由器。','Choose a valid upstream LAN, switch, AP or router.'));return false;}
  if(draft.some(n=>n.id===child&&n.parent===parent)){picked=null;render();note(tr('设备已连接到该上游。','Device already uses that upstream.'));return true;}
  const v=M.copy(draft);
  if(!promote(v,parent)||!promote(v,child)){note(tr('请选择可编辑的设备。','Select an editable device.'));return false;}
  const next=M.link(v,parent,child,ports);
  if(!next){note(tr('无法连接：请检查环路或设备类型。','Cannot link: check for a cycle or invalid device type.'));return false;}
  draft=next;dirty=true;picked=null;selected=child;propagate();opts.onSelect?.(observed(visual.find(n=>n.id===child)||{}));note(tr('上游已更新，保存后生效。','Upstream updated; save to retain it.'));return true;
 }
 function edit(n){
  if(!editable()||n?.local)return;
  const original=profileTarget(n),manualInfra=!original&&(!n||['switch','ap','router'].includes(n.kind)),problem=E('p',{'aria-live':'polite',class:'pg-muted'});
  let target=null,p=null,reservation=null,initialName='',initialIcon='auto',profileIcons=null,v4=null,v6=null,busy=false;
  const names=field(tr('名称','Name'),'',40),models=field(tr('型号（可选）','Model (optional)'),n?.model||'',40);
  const types=E('select',{'aria-label':tr('类型','Type')});
  function fillTypes(d,kind){
   types.replaceChildren(...M.kinds.filter(k=>k!=='other'&&(k!=='terminal'||!!d)).map(k=>E('option',{value:k},kindName(k))));
   if(kind==='other')types.prepend(E('option',{value:'other',disabled:true},tr('原有设备类型','Original device type')));
   types.value=kind||'switch';if(!types.value)types.value='switch';
  }
  function iconPicker(initial,autoIcon,disabled=false,manual=false){const keys=manual?['switch','ap','router']:['auto',...Object.keys(icons.presets)];let picked=keys.includes(initial)?initial:manual?autoIcon:'auto';const buttons=keys.map(k=>{const b=E('button',{type:'button',class:'btn pg-graph-icon-choice','aria-pressed':String(k===picked)},[icons.node(k==='auto'?autoIcon:k),E('small',{},k==='auto'?tr('自动识别','Automatic'):tr(icons.chinese[k],icons.presets[k]))]);b.disabled=disabled;b.addEventListener('click',()=>{picked=k;buttons.forEach((x,i)=>x.setAttribute('aria-pressed',String(keys[i]===k)));});return b;});return {node:E('div',{class:'pg-graph-icon-grid'+(manual?' pg-graph-icon-grid-infra':'')},buttons),value:()=>picked,choose:k=>{if(keys.includes(k)){picked=k;buttons.forEach((x,i)=>x.setAttribute('aria-pressed',String(keys[i]===k)));}}};}
  function bindingField(label,initial,suggestion,example,enabled){
   const el=E('input',{type:'text',value:initial||'',placeholder:suggestion||example,maxlength:label.includes('IPv4')?15:22,'aria-label':label});el.disabled=!enabled;
   let touched=!!initial;el.addEventListener('input',()=>{touched=true;});
   el.addEventListener('click',()=>{if(!touched&&!el.value&&suggestion){el.value=suggestion;touched=true;el.select();el.dispatchEvent(new Event('input'));}});
   const hint=initial?tr('清空以取消当前绑定。','Clear to remove the existing reservation.'):suggestion?tr('点击输入框采用当前分配地址，保持留空则不绑定。','Click to use the current assignment; leave blank for no reservation.'):tr('留空则不绑定。','Leave blank for no reservation.');
   return {el,field:controls.field(label,el,{hint}),value:()=>enabled?el.value.trim():undefined};
  }
  const iconHolder=E('div',{}),bindingHolder=E('div',{}),label6=opts.hostIdLabel||(()=>''),headerFields=E('div',{class:'pg-graph-edit-fields'},manualInfra?[names[0]]:[names[0],E('div',{class:'pg-graph-binding-grid'},[controls.field(tr('类型','Type'),types),models[0]])]);
  function refreshFields(d,kind){
   target=d;p=target&&opts.profile?.(target);reservation=target&&opts.reservation?.(target);
   const q=target&&pendingProfiles.get(target.key);
   const canProfile=!!p&&!p.conflict;
   initialName=target?(q?q.name:p?.alias||n?.name||labels(target)):(n?.name||'');
   names[1].value=initialName;names[1].disabled=!!p?.conflict;
   fillTypes(target,kind);types.disabled=!!n?.localClient;models[1].disabled=!!n?.localClient;
   initialIcon=target?(q?.kind||(p?.iconExplicit?p.icon:'auto')):n?.icon||'auto';
   profileIcons=iconPicker(manualInfra?kind:initialIcon,target?p?.icon||ico(types.value):ico(types.value),!!p?.conflict,manualInfra);
   iconHolder.replaceChildren(E('small',{class:'pg-muted'},manualInfra?tr('类型','Type'):tr('设备图标','Device icon')),profileIcons.node);
   v4=v6=null;bindingHolder.replaceChildren();
   if(reservation){
    v4=bindingField(tr('IPv4 静态绑定','IPv4 reservation'),q?.binding?.ip??reservation.ip,reservation.suggestion4,'',reservation.can4||reservation.canEdit&&!!reservation.ip);
    v6=bindingField(tr('IPv6 固定后缀','IPv6 fixed suffix'),q?.binding?.hostid??label6(reservation.hostid),label6(reservation.suggestion6),'::1234',reservation.can6);
    const actualPublic=reservation.public6||[],actualLocal=reservation.local6||[],assigned=reservation.assigned6||[],prefixes=reservation.prefixes||[],start6=v6.el.value;
    const pub=E('div',{class:'pg-graph-ipv6-values'}),loc=E('div',{class:'pg-graph-ipv6-values'});
    const live=E('div',{class:'pg-graph-ipv6-current'},[
     E('div',{},[E('small',{},tr('公网 IPv6（GUA）','Global IPv6 (GUA)')),pub]),
     E('div',{},[E('small',{},tr('内网 IPv6（ULA）','Local IPv6 (ULA)')),loc])]);
    function preview(){
     const val=v6.el.value.trim(),valid=!!label6(val),changed=valid&&label6(val)!==label6(start6);
     const isPublic=a=>/^[23][0-9a-f]{3}:/i.test(a),prefix=a=>opts.previewIPv6?.(a,'1')||a;
     const show=(el,observed,public6)=>{
      const leases=assigned.filter(a=>isPublic(a)===public6);
      const actual=observed.filter(a=>!leases.includes(a));
      const next=valid?prefixes.filter(a=>isPublic(a)===public6).map(a=>opts.previewIPv6?.(a,val)).filter(Boolean):[];
      // Observed SLAAC/static addresses always remain unchanged. Replace
      // only a known DHCPv6 lease when showing its new suffix; append a
      // candidate on current LAN prefixes where DHCPv6 has no lease yet.
      const lines=actual.map(a=>E('span',{},a));
      for(const a of leases){
       const replacement=changed?next.find(x=>prefix(x)===prefix(a)):null;
       lines.push(E('span',{},replacement?replacement+' (DHCPv6 · '+tr('地址预览','Address preview')+')':a+' (DHCPv6)'));
      }
      for(const a of next)if(!leases.some(x=>prefix(x)===prefix(a)))lines.push(E('span',{},a+' (DHCPv6 · '+tr('地址预览','Address preview')+')'));
      el.replaceChildren(...(lines.length?lines:[E('span',{},tr('未观察到','Not observed'))]));
     };
     show(pub,actualPublic,true);show(loc,actualLocal,false);
    }
    v6.el.addEventListener('input',preview);preview();
    const state=E('small',{class:'pg-muted'},reservation.dhcp6?tr('DHCPv6 已启用','DHCPv6 enabled'):tr('DHCPv6 未启用','DHCPv6 disabled'));
    bindingHolder.append(E('div',{class:'pg-graph-binding'},[E('div',{class:'pg-graph-binding-heading'},[E('strong',{},tr('静态地址绑定','Static address reservation')),state]),E('div',{class:'pg-graph-binding-grid'},[v4.field,v6.field]),live,reservation.conflict?E('small',{class:'pg-muted'},tr('高级绑定记录 · 只读','Advanced reservation · read-only')):null]));
   }
  }
  refreshFields(original,n?.kind||'switch');
  async function done(){
   if(busy)return;busy=true;problem.textContent='';
   try{
    const prior=n;
    const name=names[1].value.trim(),model=models[1].value.trim(),kind=manualInfra?profileIcons.value():types.value,icon=manualInfra?'auto':profileIcons.value();
    if(!prior&&!name&&!model){problem.textContent=tr('请输入设备名称或型号。','Enter a name or model.');return;}
    const topologyChanged=!prior||(!n?.localClient&&(kind!==prior.kind||model!==(prior.model||'')||!target&&(name!==(prior.name||'')||icon!==(prior.icon||'auto'))||!!target&&!prior.device));
    let g=null,id=prior?.id;
    if(topologyChanged){
     id=id||'n-'+Array.from(crypto.getRandomValues(new Uint32Array(2))).map(x=>x.toString(16)).join('');
     g=M.copy(draft);if(prior&&!promote(g,prior.id))return;
     const values=M.make(id,kind,{name:target?(prior?.name||labels(target)||name):name,model,ssid:kind==='ap'?prior?.ssid||'':'',device:prior?.device||'',mac:prior?.mac||'',parent:prior?.parent||'',port:prior?.port||'',...(!target&&icon!=='auto'?{icon}:{})});
     g=g.filter(x=>x.id!==id);g.push(values);
     if(!M.validate(g,ports)){problem.textContent=tr('设备重复、类型或连线不符合要求。','Check duplicate device, type and links.');return;}
    }
    let entry=null;
    if(target&&p){
     const old=pendingProfiles.get(target.key),alias=p.conflict?p.alias:(name===initialName?(old?.name??p.alias):name);
     const binding={ip:v4?.value(),hostid:v6?.value()};
     const changed=alias!==p.alias||icon!==(p.iconExplicit?p.icon:'auto')||binding.ip!==undefined&&binding.ip!==(reservation?.ip||'')||binding.hostid!==undefined&&label6(binding.hostid)!==label6(reservation?.hostid)||binding.hostid!==undefined&&!!binding.hostid&&!label6(binding.hostid);
     if(changed){entry={d:target,name:alias,kind:icon,binding};if(!await opts.validateProfiles?.([entry],problem))return;}
     else pendingProfiles.delete(target.key);
    }
    if(g){draft=g;dirty=true;selected=id;}
    if(dirty){if(entry)pendingProfiles.set(target.key,entry);ui.hideModal();propagate();note(entry?tr('保存拓扑后预览设备资料变更。','Save topology to review device changes.'):tr('拓扑已修改，保存后生效。','Topology changed; save to retain it.'));return;}
    if(entry){await opts.applyProfiles?.([entry],problem);return;}
    ui.hideModal();
   }finally{busy=false;}
  }
  const content=E('div',{class:'pg-graph-edit-body'},[headerFields,iconHolder,manualInfra?models[0]:null,bindingHolder,problem,E('div',{class:'pg-graph-actions'},[button(tr('取消','Cancel'),ui.hideModal),button(tr('确定','Done'),done,'primary')])]);
  ui.showModal(n?tr('编辑设备','Edit device'):tr('添加拓扑设备','Add topology device'),[content]);
 }
 function select(id,allowPick=false){if(picked&&allowPick){if(picked===id){picked=null;render();note(hint);}else connect(id,picked);return;}selected=id;render();const n=visual.find(x=>x.id===id);if(n)opts.onSelect?.(observed(n));}
 function reset(){draft=M.copy(saved);pendingProfiles.clear();dirty=false;picked=null;propagate();note(tr('已取消未保存的变更。','Unsaved changes discarded.'));}
 async function load(){
  try{const r=await read();const n=Array.isArray(r?.nodes)?r.nodes:r?.nodes&&Object.keys(r.nodes).length===0?[]:null;
   if(!r?.ok||!n||!Number.isInteger(r.revision))throw Error('read');
   const ps=Object.keys(r.ports||{}).filter(p=>/^lan[1-9][0-9]*$/.test(p)).sort((a,b)=>Number(a.slice(3))-Number(b.slice(3)));
   if(!ps.length||!M.validate(n,ps))throw Error('validate');// Native luci.jsonc encodes an empty Lua table as [].
   // Normalize that wire representation only; malformed nonempty arrays
   // still fail strict position validation.
   const rawPos=r.positions,pos=rawPos===undefined||Array.isArray(rawPos)&&rawPos.length===0?{}:rawPos;if(!M.positions(pos))throw Error('positions');ports=ps;saved=M.copy(n);draft=M.copy(n);savedPositions=pos;revision=r.revision;loaded=true;failed=false;dirty=false;pendingProfiles.clear();propagate();note(hint);
  }catch(e){failed=true;loaded=true;propagate();note(tr('拓扑配置读取失败，已保留原配置。','Unable to load topology; the existing configuration is preserved.'));}
 }
 async function persist(ack=false){
  if(!editable()||!dirty&&!pendingProfiles.size||!M.validate(draft,ports))return;
  if(!dirty){saving=true;render();try{await applyQueued();}finally{saving=false;render();}return;}
  if(ack!==true){
   const parents=new Set(visual.map(n=>n.parent).filter(Boolean)),isolated=visual.filter(n=>!n.local&&!n.parent&&!parents.has(n.id));
   if(isolated.length){
    ui.showModal(tr('检查未连接的设备','Check unconnected devices'),[
     E('p',{},tr('以下卡片尚未连接任何上游或下游。可以返回补充连线，也可以保留为独立卡片。','These cards have no upstream or downstream links. Return to wire them or keep them independent.')),
     E('ul',{class:'pg-graph-isolated'},isolated.map(n=>E('li',{},t(nodeName(n))))),
     E('div',{class:'pg-graph-actions'},[button(tr('返回检查','Review connections'),ui.hideModal),button(tr('仍然保存','Save anyway'),()=>{ui.hideModal();persist(true);},'primary')])
    ]);return;
   }
  }
  if(revision===0){const migrated=M.copy(draft);for(const n of visual.filter(x=>x.legacy))promote(migrated,n.id);if(M.validate(migrated,ports))draft=migrated;}
  saving=true;render();
  try{const r=await save(revision,JSON.stringify(draft),JSON.stringify({}));if(!r?.ok||r.revision!==revision+1){note(r?.error==='stale'?tr('其他会话已修改拓扑，请重新加载后编辑。','Another session changed the diagram; reload before editing.'):tr('保存失败，请检查后重试。','Save failed; check and retry.'));return;}
   saved=M.copy(draft);savedPositions={};revision=r.revision;dirty=false;note(tr('拓扑已保存。','Topology saved.'));opts.onChange?.();if(pendingProfiles.size)await applyQueued();
  }catch(e){note(tr('保存失败，请重试。','Save failed; retry.'));}finally{saving=false;render();}
 }
 async function applyQueued(){if(!pendingProfiles.size)return;const entries=[...pendingProfiles.values()];if(await opts.applyProfiles?.(entries,status)){pendingProfiles.clear();propagate();}}
 function render(){
  if(autoFit)zoom=1;
  toolbar.replaceChildren(...(readOnly?[zoomTools]:[button(tr('添加设备','Add device'),()=>edit(null),'add',!editable()),button(tr('保存拓扑','Save topology'),()=>persist(),'primary',!editable()||!dirty&&!pendingProfiles.size),button(tr('撤销未保存修改','Discard changes'),reset,'secondary',!editable()||!dirty&&!pendingProfiles.size),failed?button(tr('重新读取','Reload'),load):null,E('span',{class:'pg-muted'},dirty||pendingProfiles.size?tr('未保存','Unsaved'):revision?tr('已保存','Saved'):tr('检测视图','Detected view')),zoomTools].filter(Boolean)));
  const active=document.activeElement?.dataset?.node,oldScroll=viewport.scrollLeft,oldTop=viewport.scrollTop,nodes=visual,by=new Map(nodes.map(n=>[n.id,n])),allPorts=ports.length?ports:['lan1','lan2','lan3','lan4'];
  const physicalW=viewport.clientWidth||650,colors={lan1:'#79a891',lan2:'#7a9bb0',lan3:'#c39a6c',lan4:'#ab91b9',[LOCAL_AP]:'#8faaa8'};
  // Estimate the necessary columns from topology, not browser scale. Cards
  // use constant heights and typography; if minimum widths cannot fit, use a
  // responsive flow grid with upstream labels and no cables.
  const routeDepth=n=>{let depth=0,k=n;const seen=new Set();while(k&&!seen.has(k.id)){seen.add(k.id);if(k.kind!=='terminal')depth++;k=by.get(k.parent);}return depth;};
  const midDepthEstimate=Math.max(0,...nodes.map(routeDepth)),terminalsEstimate=nodes.filter(n=>n.kind==='terminal');
  const directEstimate=midDepthEstimate===0&&terminalsEstimate.length>0&&terminalsEstimate.length<=4&&terminalsEstimate.every(n=>allPorts.includes(n.parent))&&new Set(terminalsEstimate.map(n=>n.parent)).size===terminalsEstimate.length;
  const slotsEstimate=Math.max(1,midDepthEstimate+(midDepthEstimate===0&&!directEstimate&&terminalsEstimate.length>1?2:1));
  const mobile=physicalW<Math.max(540,190+slotsEstimate*170+slotsEstimate*28+32);
  if(mobile)zoom=1;
  zoomTools.hidden=mobile;viewport.classList.toggle('pg-graph-compact-viewport',mobile);
  const viewportW=physicalW/zoom,lanH=84,nodeH=66,infraH=84,cardGap=9,terminalGap=16;
  const rootW=mobile?190:Math.max(190,Math.min(290,Math.round(physicalW*.235)));
  const nodeW=mobile?170:Math.max(170,Math.min(298,Math.floor((physicalW-rootW-slotsEstimate*28-32)/slotsEstimate)));
  const coords=new Map(),childMap=new Map(),routes=new Map(),visited=new Set(),pad=10;
  for(const n of nodes){if(!childMap.has(n.parent))childMap.set(n.parent,[]);childMap.get(n.parent).push(n);routes.set(n.id,M.route(nodes,n.id,[...allPorts,LOCAL_AP]));}
  for(const items of childMap.values())items.sort((a,b)=>Number(a.kind==='terminal')-Number(b.kind==='terminal')||nodeName(a).localeCompare(nodeName(b)));
  const children=parent=>childMap.get(parent)||[],isInfra=n=>n.kind!=='terminal'&&['switch','ap','router'].includes(n.kind);
  const left=pad,groupH=allPorts.length*lanH+Math.max(0,allPorts.length-1)*cardGap;
  allPorts.forEach((p,i)=>coords.set(p,{x:left,y:pad+i*(lanH+cardGap),w:rootW,h:lanH,port:true,index:i}));
  const unlinked=nodes.filter(n=>!n.parent||!allPorts.includes(n.parent)&&!by.has(n.parent));
  let maxX=left+rootW,sizeH;
  canvas.classList.toggle('pg-graph-compact',mobile);
  if(mobile){
   let y=pad+groupH+26;
   function place(n,depth){if(visited.has(n.id))return;visited.add(n.id);
    const h=isInfra(n)?infraH:nodeH,x=left+Math.min(depth-1,5)*12;coords.set(n.id,{x,y,w:nodeW,h});y+=h+cardGap+12;maxX=Math.max(maxX,x+nodeW);children(n.id).forEach(k=>place(k,depth+1));
   }
   allPorts.forEach(p=>children(p).forEach(n=>place(n,1)));
   if(unlinked.length){y+=14;unlinked.forEach(n=>place(n,1));}
   sizeH=Math.max(y+pad,pad+groupH+pad,310);
  }else{
   // A single centered canvas; all terminals remain in the fit/zoom extent.
   // Terminal order is depth-first by topology.
   const terminals=[],midCols=new Map(),terminalIndex=new Map();
   function gather(n,depth){if(visited.has(n.id))return;visited.add(n.id);
    if(n.kind==='terminal'){terminalIndex.set(n.id,terminals.length);terminals.push(n);return;}
    if(!midCols.has(depth))midCols.set(depth,[]);midCols.get(depth).push(n);
    children(n.id).forEach(k=>gather(k,depth+1));
   }
   allPorts.forEach(p=>children(p).forEach(n=>gather(n,1)));
   unlinked.filter(n=>!n.local).forEach(n=>gather(n,1));
   const ap=by.get(LOCAL_AP);if(ap)gather(ap,Math.min(2,Math.max(1,...midCols.keys())));
   const midDepth=Math.max(0,...midCols.keys()),directRoots=terminals.map(n=>allPorts.includes(n.parent)?n.parent:null);
   const compactDirect=midDepth===0&&terminals.length>0&&terminals.length<=4&&directRoots.every(Boolean)&&new Set(directRoots).size===terminals.length;
   const termCols=midDepth===0&&!compactDirect&&terminals.length>1?2:1,slots=midDepth+termCols;
   const gap=compactDirect?44:Math.max(28,Math.floor((viewportW-rootW-slots*nodeW-2*pad-12)/Math.max(1,slots)));
   const offset=compactDirect?Math.max(0,(viewportW-rootW-nodeW-gap-2*pad-12)/2):0;
   if(offset)for(const p of allPorts)coords.get(p).x+=offset;
   const startX=left+offset+rootW+gap,terminalX=startX+midDepth*(nodeW+gap),terminalW=termCols*nodeW+(termCols-1)*gap;
   const terminalH=compactDirect?groupH:Math.max(0,Math.ceil(terminals.length/termCols)*(nodeH+terminalGap)-terminalGap);
   const maxMidH=Math.max(0,...Array.from(midCols.values()).map(a=>a.reduce((sum,n)=>sum+(isInfra(n)?infraH:nodeH)+cardGap,0)-cardGap));
   const baseH=Math.max(310,groupH+2*pad,Math.min(510,terminalH)+2*pad);
   sizeH=Math.max(baseH/Math.min(1,zoom),maxMidH+2*pad,terminalH+2*pad);
   const visibleH=sizeH-2*pad;
   // The left bank is centered in the visible desktop canvas, not tied
   // to the first terminal or a separately scrollable region.
   const lanTop=Math.max(pad,(Math.min(sizeH,590/zoom)-groupH)/2);
   for(const p of allPorts)coords.get(p).y=lanTop+coords.get(p).index*(lanH+cardGap);
   function descendants(n){if(n.kind==='terminal')return terminalIndex.has(n.id)?[terminalIndex.get(n.id)]:[];return children(n.id).flatMap(descendants);}
   for(const [depth,items] of [...midCols].sort((a,b)=>a[0]-b[0])){
    const rows=items.map((n,i)=>{
     const seq=descendants(n),h=isInfra(n)?infraH:nodeH;
     let fraction=seq.length?(seq[0]+seq.at(-1))/2/Math.max(1,terminals.length-1):items.length===1?.5:i/(items.length-1);
     // A switch with an AP/router child occupies a distinct visual level,
     // even when that child's endpoints are its only descendants. Bias the
     // upstream toward the middle while leaving children near their clients.
     const nested=children(n.id).filter(isInfra);
     if(isInfra(n)&&nested.some(k=>{const z=descendants(k);const f=z.length?(z[0]+z.at(-1))/2/Math.max(1,terminals.length-1):.5;return Math.abs(f-fraction)<.14;})){
      // Only bias when the natural positions would converge. A switch
      // already centered over multiple distinct terminal branches stays
      // centered rather than being pushed to the bottom of the canvas.
      fraction=fraction<.47?Math.min(.5,fraction+.22):fraction>.53?Math.max(.5,fraction-.22):Math.max(.04,Math.min(.96,fraction+(depth%2?.16:-.16)));
     }
     let want=pad+fraction*Math.max(0,visibleH-h);
     const parent=coords.get(n.parent),step=Math.min(62,infraH*.58);
     if(parent&&!parent.port&&Math.abs(want+h/2-parent.y-parent.h/2)<step){
      const cy=parent.y+parent.h/2,above=cy-step-h/2,below=cy+step-h/2;
      want=fraction<=.5&&above>=pad||below>pad+visibleH-h?above:below;
     }
     return {n,h,want:Math.max(pad,Math.min(pad+visibleH-h,want))};
    }).sort((a,b)=>a.want-b.want);
    let cursor=pad;
    for(const r of rows){r.y=Math.max(cursor,Math.min(pad+visibleH-r.h,r.want));cursor=r.y+r.h+cardGap;}
    let end=pad+visibleH;
    for(const r of rows.slice().reverse()){r.y=Math.min(r.y,end-r.h);end=r.y-cardGap;}
    for(const r of rows){const x=startX+(depth-1)*(nodeW+gap);coords.set(r.n.id,{x,y:Math.max(pad,r.y),w:nodeW,h:r.h});maxX=Math.max(maxX,x+nodeW);}
   }
   if(terminals.length){
    maxX=Math.max(maxX,terminalX+terminalW+12);
    terminals.forEach((n,i)=>{const column=i%termCols,row=Math.floor(i/termCols),x=terminalX+column*(nodeW+gap),y=compactDirect?coords.get(n.parent).y+(lanH-nodeH)/2:pad+Math.max(0,(visibleH-terminalH)/2)+row*(nodeH+terminalGap);
     coords.set(n.id,{x,y,w:nodeW,h:nodeH,terminal:true});
    });
   }
  }
  const sizeW=Math.max(maxX+pad+(mobile?28:0),viewportW);
  intrinsicW=sizeW;intrinsicH=sizeH;canvas.style.width=sizeW+'px';canvas.style.height=sizeH+'px';canvas.style.setProperty('background','radial-gradient(circle at 6px 8px, var(--pg-stroke) .7px, transparent .85px) 0 0 / 16px 16px, var(--pg-surface2)','important');updateScale();if(mobile){extent.style.width='100%';extent.style.height='auto';canvas.style.width='100%';canvas.style.height='auto';canvas.style.transform='none';}canvas.replaceChildren();
  const wires=svg('svg',{class:'pg-graph-wires',viewBox:'0 0 '+sizeW+' '+sizeH,'aria-hidden':'true'});wires.style.setProperty('background','transparent','important');
  const branch=n=>n.local?LOCAL_AP:routes.get(n.id)?.port||null;
  const portRow=p=>portSamples?.rows?.get(p)||null;
  const color=p=>colors[p]||'#858b94';
  const positive=r=>!!r&&(Number.isFinite(r.up)&&r.up>0||Number.isFinite(r.down)&&r.down>0);
  const rateText=n=>{
   if(!Number.isFinite(n)||n<0)return '—';const bps=n*8;if(!bps)return '0 Mbps';
   return bps>=1e9?(bps/1e9).toFixed(2)+' Gbps':bps>=1e5?(bps/1e6).toFixed(2)+' Mbps':bps>=1e3?(bps/1e3).toFixed(1)+' Kbps':bps.toFixed(0)+' bps';
  };
  const staleMemo=new Map();
  const staled=n=>{if(n.local||n.localClient)return false;if(!staleMemo.has(n.id)){const o=observed(n);staleMemo.set(n.id,!!(o&&M.observedLocation(nodes,o,devs(),allPorts)?.stale));}return staleMemo.get(n.id);};
  const sampledMemo=new Map(),activeMemo=new Map(),statusMemo=new Map();
  function ownRate(n){const o=observed(n);return o&&o.key===M.endpoint(n)?opts.rate?.(o)||null:null;}
  // Aggregate only measured terminal observations on the annotated ingress.
  // Unknown direction or stale/missing endpoints propagates to an unavailable
  // aggregate; link-rate data are never invented for unmanaged devices.
  function leaves(n){if(n.kind==='terminal')return [n];return children(n.id).flatMap(leaves);}
  function measured(n){
   if(sampledMemo.has(n.id))return sampledMemo.get(n.id);
   let r=ownRate(n);
   if(isInfra(n)&&children(n.id).length){
    const terminals=leaves(n),root=branch(n),vals=terminals.map(k=>{const o=observed(k);return root&&(root===LOCAL_AP?localAssociated(o):o?.routerPort===root)&&!staled(k)?ownRate(k):null;});
    r={scope:'partial',source:'aggregate',up:vals.length&&vals.every(x=>Number.isFinite(x?.up))?vals.reduce((a,x)=>a+x.up,0):null,down:vals.length&&vals.every(x=>Number.isFinite(x?.down))?vals.reduce((a,x)=>a+x.down,0):null};
   }
   sampledMemo.set(n.id,r||null);return r||null;
  }
  function observedActive(n){
   if(activeMemo.has(n.id))return activeMemo.get(n.id);
   const p=branch(n),o=observed(n),own=p&&(p===LOCAL_AP?localAssociated(o):o?.routerPort===p)&&!staled(n)&&positive(ownRate(n));
   const value=!!own||children(n.id).some(observedActive);activeMemo.set(n.id,value);return value;
  }
  function online(n){
   if(n.local)return localAp()?.state||'unknown';
   if(statusMemo.has(n.id))return statusMemo.get(n.id);
   const o=observed(n),p=branch(n),lp=p&&live?.topology?.ports?.find(x=>x.port===p);
   // Confirmed LLDP first hop or an actually reachable/associated endpoint;
   // merely drawing a virtual switch/AP does not establish its online status.
   const peer=n.parent===p&&lp?.uplinkKnown&&lp.neighbor&&(n.id==='n-peer-'+p||n.mac&&n.mac===lp.neighbor.mac)&&portRow(p)?.carrier==='1';
   const state=(o&&o.key===M.endpoint(n)&&reachable(o)||!staled(n)&&peer)?'up':o?'recent':'unknown';
   statusMemo.set(n.id,state);return state;
  }
  const visibleRect=id=>coords.get(id)||null;
  function wire(a,b,p,state,flow=false){
   const f=visibleRect(a),q=visibleRect(b);if(!f||!q)return;
   const cy=q.y+q.h/2;
   let d;
   const obstacles=[...coords.keys()].filter(id=>id!==a&&id!==b).map(visibleRect).filter(Boolean);
   d=M.wirePath(f,q,obstacles,sizeH,cy);
   if(!d)return;
   const path=svg('path',{class:'pg-graph-wire pg-wire-'+state,d,'data-from':a,'data-to':b});path.style.setProperty('--pg-branch',color(p));wires.append(path);
   if(flow){const motion=svg('path',{class:'pg-wire-flow',d});motion.style.setProperty('--pg-branch',color(p));wires.append(motion);}
  }
 const wireSpecs=nodes.filter(n=>n.parent).map(n=>{
   const p=branch(n),stale=staled(n),manual=n.manual||n.legacy,active=!!p&&!stale&&(p===LOCAL_AP?localAp()?.state==='up':portRow(p)?.carrier==='1')&&observedActive(n);
   return [n.parent,n.id,p,stale?'stale':manual?'manual':active?'actual':'unknown',active];
  });
  function drawWires(){if(mobile)return;wires.replaceChildren();for(const args of wireSpecs)wire(...args);}
  if(!mobile)canvas.append(wires);
  const flex=(...a)=>E('span',{class:'pg-graph-row'},a);
  const dot=(v,label)=>E('i',{class:'pg-graph-dot pg-graph-dot-'+v,title:label,role:'img','aria-label':label});
  const val=(v,down,scope=null)=>E('span',{class:'pg-graph-rate'+(down&&Number.isFinite(v)&&v>0?' pg-graph-rate-active':''),title:scope==='qdma-g2'?tr('已计量 IPv4 硬件流量','Measured IPv4 hardware traffic'):scope==='conntrack'?tr('已计量软件流量','Measured software traffic'):scope==='aggregate'?tr('下游已计量流量合计','Measured downstream traffic subtotal'):null},(down?'↓ ':'↑ ')+rateText(v));
  function position(el,c,p,tone){el.style.left=c.x+'px';el.style.top=c.y+'px';el.style.width=c.w+'px';el.style.height=c.h+'px';el.style.setProperty('--pg-branch',color(p));el.dataset.tone=tone;return el;}
  function interaction(el,id,n,isPort){
   if(readOnly)return;
   const move=()=>editable()&&canPlace(id),accept=()=>editable()&&canParent(id);
   el.addEventListener('click',e=>{if(suppressClick===id){suppressClick=null;e.preventDefault();return;}select(id,!!picked);});
   el.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&picked){e.preventDefault();picked=null;render();note(hint);return;}
    if(e.key===' '&&editable()){e.preventDefault();if(picked){if(picked===id){picked=null;render();note(hint);}else connect(id,picked);}else if(move())choose(id);}
   });
   el.addEventListener('dragstart',e=>{if(!move()){e.preventDefault();return;}dragFrom=id;picked=null;e.dataTransfer.setData('text/plain',id);e.dataTransfer.effectAllowed='move';el.classList.add('pg-graph-connecting','pg-graph-moving');});
   el.addEventListener('dragend',()=>{dragFrom=null;canvas.querySelectorAll('.pg-graph-connecting,.pg-graph-drop,.pg-graph-moving').forEach(x=>x.classList.remove('pg-graph-connecting','pg-graph-drop','pg-graph-moving'));});
   el.addEventListener('dragover',e=>{if(dragFrom&&canMove(dragFrom)&&accept()&&dragFrom!==id){e.preventDefault();e.dataTransfer.dropEffect='move';el.classList.add('pg-graph-drop');}});
   el.addEventListener('dragleave',e=>{if(!el.contains(e.relatedTarget))el.classList.remove('pg-graph-drop');});
   el.addEventListener('drop',e=>{e.preventDefault();e.stopPropagation();const from=dragFrom;dragFrom=null;if(from&&canMove(from)&&accept()){if(!connect(id,from))render();}else render();});
   // Long press picks a downstream device without consuming normal touch
   // scrolling. Release and tap the new parent; ordinary short taps select.
   const clear=()=>{if(touch){clearTimeout(touch.timer);touch=null;}}
   el.addEventListener('pointerdown',e=>{if(e.pointerType!=='touch'||!move())return;clear();touch={id:e.pointerId,x:e.clientX,y:e.clientY,timer:setTimeout(()=>{touch=null;suppressClick=id;choose(id);setTimeout(()=>{if(suppressClick===id)suppressClick=null;},650);},500)};});
   el.addEventListener('pointermove',e=>{if(touch?.id===e.pointerId&&Math.hypot(e.clientX-touch.x,e.clientY-touch.y)>12)clear();});
   el.addEventListener('pointerup',clear);el.addEventListener('pointercancel',clear);
   el.addEventListener('contextmenu',e=>{if(picked||touch)e.preventDefault();});
  }
  const lanGroup=E('div',{class:'pg-graph-compact-group'}),infraGroup=E('div',{class:'pg-graph-compact-group'}),termGroup=E('div',{class:'pg-graph-compact-group'});
  if(mobile)canvas.append(E('strong',{class:'pg-graph-compact-heading'},tr('LAN 端口','LAN ports')),lanGroup);
  for(const p of allPorts){
   const v=portRow(p),state=v?.carrier==='1'?'up':v?.carrier==='0'?'down':'unknown',desc=state==='up'?tr('已连接','Link up'):state==='down'?tr('未连接','Link down'):tr('状态未知','Unknown');
   const speed=state==='down'?tr('未连接','Disconnected'):state==='up'&&Number.isFinite(v.speed)?(v.speed>=1000?(v.speed/1000)+' Gbps':v.speed+' Mbps'):'—';
   const a=E(readOnly?'div':'button',{type:readOnly?null:'button',class:'pg-graph-card pg-graph-lan'+(picked===p?' pg-graph-connecting':''),'data-node':p,'aria-label':p.toUpperCase()+' · '+desc,'aria-pressed':readOnly?null:String(selected===p),draggable:'false'},[
    flex(E('span',{class:'pg-graph-title'},E('strong',{},p.toUpperCase())),E('small',{class:'pg-graph-speed'},speed)),val(v?.down,true),val(v?.up,false),dot(state,desc)]);
   position(a,coords.get(p),p,state);interaction(a,p,null,true);(mobile?lanGroup:canvas).append(a);
  }
  function card(n){
   const c=coords.get(n.id);if(!c)return;
   const o=observed(n),p=branch(n),stale=staled(n),state=online(n),r=measured(n),label=nodeName(n),up=by.get(n.parent);
   const stateLabel=state==='up'?tr('在线','Online'):state==='down'?tr('未启用','Disabled'):state==='recent'?tr('近期出现','Seen recently'):tr('状态未知','Unknown');
   const meta=n.local?state==='up'?tr('本机无线','Local Wi-Fi'):state==='down'?tr('无线未启用','Wi-Fi disabled'):tr('无线状态未知','Wi-Fi status unknown'):stale?tr('实际端口已变更','Port changed'):n.model||up&&nodeName(up)||o?.wifi&&'Wi-Fi'||(n.manual&&!n.mac?kindName(n.kind)+' · '+tr('手工标注','Manual'):kindName(n.kind));
   const upstream=up?nodeName(up):allPorts.includes(n.parent)?n.parent.toUpperCase():n.local?tr('本机无线','Local Wi-Fi'):tr('未连接','Unconnected');
   const shownMeta=mobile?upstream+(n.model?' · '+n.model:''):meta;
   const active=!stale&&observedActive(n),tone=stale?'stale':active?'active':'quiet';
   const el=E(readOnly?'div':'button',{type:readOnly?null:'button',class:'pg-graph-card pg-graph-device'+(isInfra(n)?' pg-graph-infra':'')+(picked===n.id?' pg-graph-connecting':''),'data-node':n.id,'aria-label':label+' · '+meta,'aria-pressed':readOnly?null:String(selected===n.id),draggable:String(editable()&&canPlace(n.id)),title:stateLabel},[
    flex(E('span',{class:'pg-graph-title'},[icons.node(nodeIcon(n)),E('strong',{},t(label)),isInfra(n)?null:dot(state,stateLabel)]),val(r?.down,true,r?.source)),
    flex(E('small',{class:'pg-graph-meta',title:shownMeta},t(shownMeta)),val(r?.up,false,r?.source)),
    isInfra(n)?E('small',{class:'pg-graph-count',title:tr('拓扑中的直接下游设备','Direct downstream nodes in the diagram')},[E('b',{},String(children(n.id).length)),tr(' 台下游设备',' downstream devices')]):null,
    isInfra(n)?dot(state,stateLabel):null
   ]);
   position(el,c,p,tone);interaction(el,n.id,n,false);(mobile?(isInfra(n)?infraGroup:termGroup):canvas).append(el);
  }
  nodes.forEach(card);
  if(mobile){if(infraGroup.childElementCount)canvas.append(E('strong',{class:'pg-graph-compact-heading'},tr('中继设备','Network devices')),infraGroup);if(termGroup.childElementCount)canvas.append(E('strong',{class:'pg-graph-compact-heading'},tr('终端设备','Clients')),termGroup);}
  centerBank=()=>{
   if(mobile)return;
   const visible=Math.min(sizeH,viewport.clientHeight/zoom),top=visible>=groupH+2*pad?Math.max(pad,Math.min(sizeH-groupH-pad,viewport.scrollTop/zoom+(visible-groupH)/2)):Math.max(pad,(sizeH-groupH)/2);
   let changed=false;
   for(const p of allPorts){const c=coords.get(p),y=top+c.index*(lanH+cardGap);if(Math.abs(c.y-y)>.25){c.y=y;const el=canvas.querySelector('[data-node="'+p+'"]');if(el)el.style.top=y+'px';changed=true;}}
   if(changed)drawWires();
  };
  drawWires();viewport.scrollLeft=autoFit?0:oldScroll;viewport.scrollTop=autoFit?0:oldTop;centerBank();if(active)canvas.querySelector('[data-node="'+active+'"]')?.focus({preventScroll:true});
  if(readOnly)return;
  const n=by.get(selected),port=allPorts.includes(selected);
  inspector.replaceChildren(E('div',{class:'pg-graph-selection'},[E('strong',{},selected?port?selected.toUpperCase():nodeName(n):tr('选择图中的设备','Select a device in the diagram')),E('small',{},picked?tr('已拾取 '+nodeName(by.get(picked))+'，选择新的上游','Picked '+nodeName(by.get(picked))+'; choose an upstream'):mobile?tr('紧凑视图 · 卡片显示上游设备。','Compact view · cards show upstream devices.'):tr('实线：检测路径；虚线：手工拓扑；流动：观测流量。','Solid: observed access path. Dashed: manual topology. Motion: measured activity.'))]),E('div',{class:'pg-graph-actions'},[
   n&&!n.local&&(!n.localClient||!!nodeProfile(n)&&!nodeProfile(n).conflict)?button(tr('编辑设备','Edit device'),()=>edit(n),'secondary',!editable()):null,
   n?.manual&&!n.localClient?button(n.mac||n.neighbor?tr('删除标注','Remove annotation'):tr('删除设备','Delete device'),()=>{draft=M.remove(draft,n.id);dirty=true;selected=null;picked=null;propagate();},'secondary',!editable()):null,
   n&&!n.local&&profileTarget(n)?.mac&&opts.onForget?button(tr('忘记设备','Forget device'),()=>opts.onForget(profileTarget(n)),'danger',!forgetPlan(profileTarget(n))):null
  ]));

 }
 // Separate revision-gated display-only save used by Forget. Refuse
 // uncommitted edits rather than silently including or discarding them.
 function forgetPlan(d){
  if(!editable()||dirty||pendingProfiles.size||!d?.mac)return null;
  const plan=M.forget(saved,savedPositions,d.mac,ports);
  return plan?{...plan,revision}:null;
 }
 async function forget(d,expected){
  const plan=forgetPlan(d);
  if(!plan||JSON.stringify(plan)!==JSON.stringify(expected))throw Error('stale');
  saving=true;render();
  try{
   const latest=await read();
   if(!latest?.ok||latest.revision!==plan.revision)throw Error('stale');
   if(plan.removed||plan.positionsRemoved){
    const r=await save(plan.revision,JSON.stringify(plan.nodes),JSON.stringify(plan.positions));
    if(!r?.ok||r.revision!==plan.revision+1)throw Error('stale');
    saved=M.copy(plan.nodes);draft=M.copy(plan.nodes);savedPositions=plan.positions;revision=r.revision;
   }
   selected=null;picked=null;propagate();opts.onChange?.();return true;
  }finally{saving=false;render();}
 }
 function update(inv,namer,samples){live=inv;portSamples=samples||null;labels=namer||labels;if(!dragFrom&&!touch){visual=viewNodes();render();}}
 function focus(d){if(readOnly)return;const n=visual.find(x=>M.endpoint(x)===d.key);if(!n)return;selected=n.id;render();canvas.querySelector('[data-node="'+n.id+'"]')?.focus();holder.scrollIntoView({block:'nearest'});}
 function location(d,ds){return localAssociated(d)?{kind:'wifi',radio:d.wifi}:M.observedLocation(saved.map(n=>({...n,name:nodeName(n)})),d,ds,ports);}
 visual=viewNodes();render();load();
 if(typeof ResizeObserver!=='undefined'){let width=0;new ResizeObserver(()=>{const w=viewport.clientWidth;if(w&&w!==width&&!dragFrom&&!touch){width=w;render();}}).observe(viewport);}
 return {node:holder,update,location,focus,forgetPlan,forget};
}
return baseclass.extend({create});
