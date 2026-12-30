// SPDX-License-Identifier: Apache-2.0
'use strict';
'require baseclass';
'require rpc';
'require ui';
'require ponwrt.icons as icons';
'require ponwrt.controls as controls';
'require ponwrt.page as pg';
'require ponwrt.iptv-proxy as sharedProxy';
// This shared native module uses only the Graphite core, not the Basic
// service package, avoiding a dependency cycle with ponwrt-ui-services.
const b={
 W:()=>L.hasViewPermission()===true,
 fail(message){const e=new Error(message);e.safe=true;throw e},
 notice(message,error=false){ui.addNotification(null,E('p',{},message),error?'error':'info')},
 reload(){location.reload()},icon:name=>icons.node(name),
 ipv4(v){const a=String(v).split('.');return a.length===4&&a.every(x=>/^(0|[1-9][0-9]{0,2})$/.test(x)&&+x<=255)?a.map(Number):null},
 private4(v){const a=this.ipv4(v);return !!a&&(a[0]===10||a[0]===172&&a[1]>=16&&a[1]<=31||a[0]===192&&a[1]===168)},
 port(v){return /^(?:[1-9][0-9]{0,4})$/.test(v)&&+v<=65535},
 input(value='',placeholder='',type='text',max=128){const n=E('input',{type,class:'cbi-input-text',placeholder,maxlength:max,autocomplete:'off',spellcheck:'false'});n.value=value;return n},
 textNote(s){return E('p',{class:'pg-iptv-muted'},s)},empty(s){return E('p',{class:'pg-iptv-muted'},[icons.node('info'),E('span',{},s)])},
 actions(...children){return E('div',{class:'pg-iptv-actions'},children.filter(Boolean))},
 card(title,descr,children,buttons=[]){return pg.card(title,descr,children.filter(Boolean),buttons)},
 layout(title,desc,cards,top=[]){return E('div',{class:'pg-iptv-page'},[pg.header(title,desc,top),!this.W()?this.textNote('当前会话仅有读取权限。'):null,E('div',{class:'pg-iptv-grid'},cards)].filter(Boolean))},
 confirm(title,description,fn,label='确认'){modal(title,[E('p',{},description)],[cancel(),button(label,async()=>{ui.hideModal();await fn()},'primary',this.W())])}
};
const call=(object,method,params=[])=>rpc.declare({object,method,params,reject:true});
const list='ponwrt.iptv-playlist',tv='ponwrt.tv';
const read=call(list,'status'),save=call(list,'save',['m3u']),clear=call(list,'clear'),share=call(list,'subscription',['source']),exp=call(list,'export',['source']);
const addPreset=call(list,'preset_add'),refreshPreset=call(list,'preset_refresh'),removePreset=call(list,'preset_remove'),autoPreset=call(list,'preset_auto',['enabled']);
const catalogueAdd=call(list,'catalogue_add',['id']),catalogueRefresh=call(list,'catalogue_refresh',['id']),catalogueRemove=call(list,'catalogue_remove',['id']),catalogueAuto=call(list,'catalogue_auto',['id','enabled']);
const customSet=call(list,'custom_set',['name','url']),customRefresh=call(list,'custom_refresh'),customRemove=call(list,'custom_remove'),customAuto=call(list,'custom_auto',['enabled']);
const tvStatus=call(tv,'status'),tvPreview=call(tv,'ott_preview',['source']),tvCommit=call(tv,'ott_commit',['token']),tvClear=call(tv,'ott_clear',['source']);
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const mc=r=>!r.kind||r.kind==='multicast';
const kindName=r=>mc(r)?'UDP/RTP 组播':r.kind==='https'?'HTTPS 单播':'HTTP 单播';
const result=(r,msg='操作未确认成功，请刷新状态。')=>{if(!r?.ok)b.fail(msg);return r};
const when=v=>Number.isFinite(v)&&v>=1577836800?new Date(v*1000).toLocaleString():'—';
const subRows=s=>Array.isArray(s?.rows)?s.rows:[];
function download(text){const u=URL.createObjectURL(new Blob([text],{type:'audio/x-mpegurl;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download='iptv-channels.m3u';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
function button(label,fn,kind='secondary',enabled=true){const n=controls.button(label,{kind,disabled:!enabled});n.addEventListener('click',async()=>{if(n.disabled)return;n.disabled=true;try{await fn()}catch(e){b.notice(e?.safe?e.message:'操作未确认成功。请检查输入、权限或网络。',true)}finally{if(n.isConnected)n.disabled=!enabled}});return n;}
function modal(title,body,actions){ui.showModal(title,[...body,b.actions(...actions)]);}
function cancel(fn=()=>ui.hideModal()){return button('取消',fn);}
function safeRows(s){return subRows(s).filter(x=>typeof x?.name==='string'&&typeof x.group==='string').slice(0,500);}
function sourceCount(s){return safeRows(s).length;}
function sourceUnicast(s){return safeRows(s).filter(r=>!mc(r)).length;}
function sourceName(id){return id==='personal'?'本地 M3U':id==='preset'?'江苏移动 · 单播':'自定义 HTTPS 订阅';}
function approvedName(id){return id==='preset'?'jsyd':id;}
function route(path){return pg.isPro()?L.url('admin','network','iptv',path):L.url('admin','ponwrt','basic','services','iptv',path);}
function subURL(response,expected,source){
 if(!response?.ok||!expected?.ready||response.addr!==expected.addr||!b.private4(response.addr)||!(/^[0-9a-f]{64}$/.test(response.token||'')))b.fail('请从可信 LAN 获取订阅，或直接下载原始 M3U。');
 if(location.hostname!==response.addr&&location.hostname!=='router.lan')b.fail('请通过已验证的 router.lan 或 LAN IPv4 访问管理页。');
 return location.origin+'/cgi-bin/ponwrt-iptv-list?'+(source==='personal'?'':'source='+source+'&')+'token='+response.token;
}
return baseclass.extend({
 load:()=>Promise.all([read().catch(()=>null),tvStatus().catch(()=>null),Promise.all(['ott_preview','ott_commit','ott_clear'].map(m=>access('ubus',tv,m).catch(()=>false))),Promise.all(['read','write'].map(m=>access('file','/etc/ponwrt-update.proxy',m).catch(()=>false)))]),
 render([state,ts,tvACL,proxyACL]){
  const ok=state?.ok===true&&Array.isArray(state.rows),write=b.W()&&ok,canApprove=write&&ts?.ok===true&&Array.isArray(tvACL)&&tvACL.every(x=>x===true);
  state=state||{};const personal={...state,enabled:sourceCount(state)>0||!!state.personal_error};const ps=state.preset||{},cs=state.custom||{};
  const catalogue=(Array.isArray(state.catalogue)?state.catalogue:[]).filter(s=>s&&typeof s.title==='string'&&(s.id==='jsyd'||/^catalog-[a-z0-9-]+$/.test(s.id||''))&&['multicast','local_proxy','carrier_ott_hls'].includes(s.delivery));
  const listed=catalogue.filter(s=>s.id!=='jsyd'&&s.enabled);
  const sources={...(personal.enabled?{personal}:{}),...(ps.enabled?{preset:ps}:{}),...(cs.enabled?{custom:cs}:{}),...Object.fromEntries(listed.map(s=>[s.id,s]))};
  const cat=id=>catalogue.find(s=>s.id===id);
  const deliveryName=v=>v==='carrier_ott_hls'?'运营商单播':v==='local_proxy'?'组播转播模板':'原生组播';
  const sourceState=(r,id)=>id==='personal'?r:id==='preset'?r.preset:id==='custom'?r.custom:(r.catalogue||[]).find(s=>s.id===id);
  const alldata=()=>Object.values(sources).flatMap(safeRows),rows=key=>key==='all'?alldata():safeRows(sources[key]);
  const opts=[['all','全部来源'],...(personal.enabled?[['personal','本地 M3U']]:[]),...(ps.enabled?[['preset','江苏移动 · 单播']]:[]),...(cs.enabled?[['custom',cs.name||'自定义订阅']]:[]),...listed.map(s=>[s.id,s.title])];
  const select=(options,value)=>E('select',{class:'cbi-input-select'},options.map(([v,t])=>E('option',{value:v,selected:value===v||null},t)));
  const source=select(opts,'all'),type=select([['','全部类型'],['multicast','组播 UDP/RTP'],['http','HTTP(S) 单播']],'');
  const group=select([['','全部分组']],'');const search=E('input',{type:'search',class:'cbi-input-text',placeholder:'搜索频道或分组',autocomplete:'off'});
  const items=E('div',{class:'pg-iptv-rows'}),count=E('p',{class:'pg-iptv-muted'}),pager=E('div',{class:'pg-iptv-actions'});let page=0;const perPage=10;
  function groups(){group.replaceChildren(E('option',{value:''},'全部分组'),...Array.from(new Set(rows(source.value).map(x=>x.group))).sort().map(g=>E('option',{value:g},g)));}
  function redraw(){const all=rows(source.value),q=search.value.toLowerCase().trim(),g=group.value,t=type.value,show=all.filter(r=>(!g||r.group===g)&&(!t||(t==='multicast'?mc(r):!mc(r)))&&(r.name+' '+r.group).toLowerCase().includes(q));const pages=Math.max(1,Math.ceil(show.length/perPage));page=Math.min(page,pages-1);const chunk=show.slice(page*perPage,(page+1)*perPage);
   count.textContent=`${show.length?`显示 ${page*perPage+1}–${page*perPage+chunk.length} / ${show.length}`:'显示 0'} · 共 ${all.length} 个频道`;
   items.replaceChildren(...chunk.map((r,i)=>E('div',{class:'pg-iptv-list-row'},[E('span',{class:'pg-iptv-number'},String(page*perPage+i+1).padStart(2,'0')),b.icon('tv'),E('div',{class:'pg-iptv-list-text'},[E('strong',{},r.name),E('small',{},r.group)]),E('small',{class:'pg-iptv-kind'},kindName(r))])));
   if(!show.length)items.append(b.empty(ok?'尚无符合条件的频道。':'频道列表暂不可用。'));
   pager.replaceChildren();if(pages>1)pager.append(button('上一页',()=>{page--;redraw()},'secondary',page>0),E('span',{class:'pg-iptv-muted'},`${page+1} / ${pages}`),button('下一页',()=>{page++;redraw()},'secondary',page+1<pages));
   dl.disabled=!rows(source.value).length||(!write&&!rows(source.value).every(mc));
  }
  const dl=button('下载 M3U',async()=>{
   const chosen=rows(source.value);if(!chosen.length)return;
   // Original multicast addresses contain no private credentials; unicast
   // export remains the authenticated explicit native backend operation.
   if(chosen.every(mc)){const lines=chosen.map(r=>{const m=/^(udp|rtp)\/([0-9.]+):([0-9]+)$/.exec(r.channel||'');if(!m||!b.ipv4(m[2])||!b.port(m[3])||/[\r\n"]/.test(r.group)||/[\r\n]/.test(r.name))b.fail('频道格式异常。');return `#EXTINF:-1 group-title="${r.group}",${r.name}\n${m[1]}://@${m[2]}:${m[3]}`});download('#EXTM3U\n'+lines.join('\n')+'\n');return}
   if(!write)b.fail('单播地址可能含私有凭证，需要管理员显式导出。');const r=result(await exp(source.value),'无法导出 M3U。');if(typeof r.m3u!=='string'||!r.m3u.startsWith('#EXTM3U\n'))b.fail('无效导出结果。');download(r.m3u)
  },'secondary',ok);
  const refilter=()=>{page=0;redraw()};for(const x of [search,type,group])x.addEventListener(x===search?'input':'change',refilter);source.addEventListener('change',()=>{groups();refilter()});groups();redraw();
  async function review(id,saved=false){
   if(!canApprove){if(saved){b.notice('频道已保存。网页版单播需有TV配置权限的管理员批准。');b.reload()}return}
   let r;try{r=result(await tvPreview(approvedName(id)),'此来源没有可安全网页中转的单播地址。')}catch(e){if(saved){b.notice('频道已保存。没有可安全中转的单播地址，仍可用原生客户端。');b.reload();return}throw e}
   if(!(/^[a-f0-9]{64}$/.test(r.approvalToken||''))||!r.origins||typeof r.origins!=='object')b.fail('无法核对授权范围。');
   const origins=Object.entries(r.origins).slice(0,500).map(([origin,n])=>E('li',{class:'pg-iptv-origin'},[origin,E('small',{class:'pg-iptv-muted'},` · HLS ${Number(n?.hls||0)} / TS ${Number(n?.ts||0)}`)]));
   modal('允许 PonWrt TV 播放此来源',[E('p',{},`将批准当前 ${Number(r.approvedCount||0)} 个具体单播地址。只在选台时访问；不访问节目以作审批。`),b.textNote('后续刷新新增/修改的地址不会自动获准；已移除地址立即撤销。私有查询参数不会显示。'),E('ul',{class:'pg-iptv-origin-list'},origins),r.skippedUnsupported?b.textNote(`${r.skippedUnsupported} 个不支持的地址仍可使用原生客户端。`):null].filter(Boolean),[
    cancel(()=>{ui.hideModal();if(saved)b.reload()}),Number(ts?.approvedSources?.[approvedName(id)]||0)>0?button('撤销此来源 TV 授权',()=>b.confirm('撤销网页播放授权？','保留原始 M3U 和私网订阅，仅撤销本来源网页中转。',async()=>{result(await tvClear(approvedName(id)));b.reload()},'确认撤销'),'danger',canApprove):null,button('批准并完成',async()=>{result(await tvCommit(r.approvalToken),'批准失败：来源可能已改变，请重新核对。');ui.hideModal();b.reload()},'primary',canApprove)]);
  }
  async function after(resultValue,id,wantTV){result(resultValue,'来源操作失败，旧有效缓存保持不变。');ui.hideModal();const next=sourceState(resultValue,id);
   if(wantTV&&canApprove&&sourceUnicast(next)>0){await review(id,true);return}b.reload();}
  function showImport(){const input=E('textarea',{class:'cbi-input-text',rows:5,placeholder:'#EXTM3U',spellcheck:'false'}),file=E('input',{type:'file',accept:'.m3u,.m3u8,audio/x-mpegurl'});
   file.addEventListener('change',async()=>{const f=file.files?.[0];if(!f)return;if(f.size>262144){b.notice('M3U 不能超过 256 KiB。',true);return}try{input.value=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer())}catch{b.notice('文件不是有效 UTF-8。',true)}});
   async function put(wantTV){const raw=input.value;if(!raw||new Blob([raw]).size>262144)b.fail('请选择或粘贴不超过 256 KiB 的 M3U。');if(personal.enabled){/* The replacement is explicit in this modal. */}await after(await save(raw),'personal',wantTV)}
   modal(personal.enabled?'替换本地 M3U':'导入本地 M3U',[b.textNote(personal.enabled?'替换后旧私网订阅链接失效；不会覆盖其他订阅来源。':'只导入你有权使用的 M3U；不访问节目、EPG 或图标。'),controls.field('选择文件',file),controls.field('或粘贴内容',input)], [cancel(),button('仅用于原生客户端',()=>put(false),'secondary',write),button('导入并审核 TV',()=>put(true),'primary',write&&canApprove)]);
  }
  function showPreset(){modal('添加地区订阅',[E('p',{},'江苏移动 · 单播'),b.textNote('社区 cicivi/jsyd-iptv · GPL-2.0'),b.textNote('使用你有观看权限的江苏移动线路。按需下载频道清单，保留原有来源。')],[cancel(showCatalogue),button('仅添加来源',async()=>after(await addPreset(),'preset',false),'secondary',write),button('添加并审核 TV',async()=>after(await addPreset(),'preset',true),'primary',write&&canApprove)]);}
  function subscriptionTabs(mode){
   const tab=(label,key)=>{const n=button(label,()=>key==='region'?showCatalogue():showCustom(true),mode===key?'primary':'secondary',true);n.setAttribute('aria-pressed',mode===key?'true':'false');return n};
   return E('div',{class:'pg-iptv-subscription-tabs'},[tab('地区订阅','region'),tab('自定义 HTTPS','custom')]);
  }
  function showCatalogue(){
   const choices=field=>[['','全部'],...Array.from(new Set(catalogue.map(s=>s[field]))).sort().map(v=>[v,v])];
   const region=select(choices('region'),''),operator=select(choices('isp'),''),transport=select([['','全部'],['multicast','原生组播'],['local_proxy','组播转播模板'],['carrier_ott_hls','运营商单播']],'');
   const listView=E('div',{class:'pg-iptv-catalogue-list'});
   const redraw=()=>{listView.replaceChildren(...catalogue.filter(s=>(!region.value||s.region===region.value)&&(!operator.value||s.isp===operator.value)&&(!transport.value||s.delivery===transport.value)).map(s=>{
    const installed=s.id==='jsyd'?!!ps.enabled:!!s.enabled;
    const details=[E('strong',{},s.title),E('small',{},[s.repo,' · '+s.license,' · '+Number(s.observed_rows||0)+' 条（目录记录）',s.source_updated?' · 清单更新 '+s.source_updated:'',s.line_test_pending?' · 等待当地线路实测':'']),E('small',{class:'pg-iptv-muted'},s.delivery==='local_proxy'?'适用本地区组播；由本机转播服务生成地址':s.delivery==='multicast'?'适用本地区已开通 IPTV 的线路':'适用江苏移动单播线路')];
    const reference=typeof s.reference==='string'&&s.reference.startsWith('https://github.com/')?E('a',{href:s.reference,target:'_blank',rel:'noopener noreferrer',class:'pg-iptv-reference'},'来源'):null;
    return E('div',{class:'pg-iptv-source-row'},[E('div',{class:'pg-iptv-source-info'},[b.icon('tv'),E('div',{},details)]),E('div',{class:'pg-iptv-source-actions'},[reference,button(installed?'已添加':'添加',()=>s.id==='jsyd'?showPreset():showCatalogueAdd(s),installed?'secondary':'add',write&&!installed)].filter(Boolean))]);
   }));if(!listView.childElementCount)listView.append(b.empty('暂未收录符合条件的来源。'))};
   for(const n of [region,operator,transport])n.addEventListener('change',redraw);
   redraw();modal('添加订阅',[subscriptionTabs('region'),b.textNote('选择所在地及运营商的订阅。'),E('div',{class:'pg-iptv-catalogue-filters'},[controls.field('地区',region),controls.field('运营商',operator),controls.field('接入方式',transport)]),listView],[button('完成',()=>ui.hideModal())]);
  }
  function showCatalogueAdd(s){
   modal('添加地区订阅',[E('p',{},s.title),b.textNote(deliveryName(s.delivery)+' · '+s.repo+' · '+s.license),b.textNote('按需下载频道清单，保留原有来源。'+(s.delivery==='local_proxy'?'转播模板将转换成原生组播；若需 HTTP 播放，请在接入设置中开启本机转播。':'使用已开通 IPTV 的本地区线路观看。'))],[cancel(showCatalogue),button('添加订阅',async()=>after(await catalogueAdd(s.id),s.id,false),'primary',write)]);
  }
  function showCustom(fromAdd=false){const name=b.input(cs.name||'','例如：我的直播订阅','text',80),url=b.input('','https://…/playlist.m3u','url',2048);
   async function put(wantTV){const v=url.value.trim(),n=name.value.trim();if(!n||!v.startsWith('https://'))b.fail('请输入名称和完整 HTTPS M3U 订阅地址。');await after(await customSet(n,v),'custom',wantTV)}
   modal(fromAdd?'添加订阅':cs.enabled?'替换自定义订阅':'添加订阅',[fromAdd?subscriptionTabs('custom'):null,cs.enabled?b.textNote('已保存一条自定义订阅，提交新地址将替换当前自定义订阅。'):null,controls.field('名称',name),controls.field('HTTPS 文本地址',url,{hint:'仅允许公网 HTTPS 文本，禁止跳转、私网/管理地址及任意视频代理。私网文件可下载后本地导入。'}),b.textNote('地址可能含私有查询参数，保存后不回显。替换失败不动旧缓存。')].filter(Boolean),[cancel(),button(cs.enabled?'替换订阅':'仅添加订阅',()=>put(false),'secondary',write),button(cs.enabled?'替换并审核 TV':'添加并审核 TV',()=>put(true),'primary',write&&canApprove)]);
  }
  function showSubscription(id,s){return async()=>{const r=result(await share(id),'私网订阅未就绪。');const value=subURL(r,s,id),input=E('input',{type:'text',class:'cbi-input-text',readonly:true,autocomplete:'off',spellcheck:'false',value});
   modal('局域网 M3U 订阅',[b.textNote('仅给自己的 LAN 播放设备，勿公开分享。HTTP(S) 单播原样返回；组播仅在确认转播时转换。'),controls.field('订阅地址',input)],[button('复制地址',async()=>{try{await navigator.clipboard.writeText(value);b.notice('已复制订阅地址。')}catch{input.focus();input.select();b.notice('地址已选中，请手动复制。')}},'primary'),button('完成',()=>ui.hideModal())]);};}
  function refreshSource(id,fn){return async()=>{const r=result(await fn(),'更新失败，保留旧缓存。');const s=sourceState(r,id);if(s?.error)b.notice('来源更新失败，旧有效频道已保留。',true);b.reload()}}
  function removeSource(id,fn){return ()=>b.confirm('移除此来源？','只移除这一来源缓存并撤销对应私网订阅、网页审批；其他来源和 IPTV 网络配置不变。',async()=>{result(await fn());b.reload()},'确认移除')}
  function sourceCardRow(id,s){const entered=!!s.enabled,owner=approvedName(id),approved=Number(ts?.approvedSources?.[owner]||0),number=sourceCount(s),unicast=sourceUnicast(s);
   const known=cat(id==='preset'?'jsyd':id);const title=known?known.title:id==='custom'?(s.name||sourceName(id)):sourceName(id);let add=id==='personal'?showImport:id==='preset'?showPreset:id==='custom'?()=>showCustom(false):()=>showCatalogueAdd(s);
   const sourceActions=entered&&(id==='preset'||known)?[]:[button(entered?(id==='personal'?'替换':'编辑'):'添加',add,entered?'secondary':'add',write)];
   if(entered&&id!=='personal'){
    const fn=id==='preset'?refreshPreset:known?()=>catalogueRefresh(id):customRefresh,auto=id==='preset'?autoPreset:known?checked=>catalogueAuto(id,checked):customAuto;
    sourceActions.push(button('刷新',refreshSource(id,fn),'secondary',write&&s.error!=='storage'));
    const sw=controls.toggle(s.auto===true,{label:title+'每日刷新',disabled:!write||s.error==='storage',onChange:(checked,_e,node)=>{node.checked=s.auto===true;b.confirm(checked?'开启每日刷新？':'关闭每日刷新？',checked?'每天只下载已确认的 M3U 文本，不访问媒体，也不自动批准新增单播地址。':'保持已下载的频道。',async()=>{result(await auto(checked));b.reload()})}});
    sourceActions.push(controls.row('每日刷新',sw));
   }
   if(unicast&&canApprove)sourceActions.push(button(approved?'核对 TV 授权':'允许 TV 播放',()=>review(id),approved?'secondary':'primary',true));
   if(entered)sourceActions.push(button('私网订阅',showSubscription(id,s),'secondary',write&&number>0&&s.ready===true),button('移除',removeSource(id,id==='personal'?clear:id==='preset'?removePreset:known?()=>catalogueRemove(id):customRemove),'danger',write));
   const meta=entered?`${number} 个频道 · ${unicast} 单播 · ${approved} 个已批准 TV`:'未添加';
   return E('div',{class:'pg-iptv-source-row'},[E('div',{class:'pg-iptv-source-info'},[b.icon(id==='personal'?'download':'link'),E('div',{},[E('strong',{},title),E('small',{},meta),known?E('small',{},deliveryName(known.delivery)+' · '+known.repo):s.origin?E('small',{class:'pg-iptv-origin'},String(s.origin)):null,s.error?E('small',{class:'pg-iptv-muted'},'上次更新失败或存储异常；可刷新或移除。'):null,s.last_success?E('small',{},'更新 '+when(s.last_success)):null].filter(Boolean))]),E('div',{class:'pg-iptv-source-actions'},sourceActions)]);
  }
  // Source rows put import, preset/HTTPS subscription, per-source refresh,
  // TV authorization and private outbound subscription in one compact card.
  const proxyButton=button('设置代理',()=>sharedProxy.open(!write,null,true),'secondary',write&&proxyACL?.every(x=>x===true));
  const savedSources=Object.entries(sources);
  const sourcesCard=b.card('频道来源与订阅','GitHub 订阅下载与备份更新、软件包共用代理。',[...(savedSources.length?savedSources.map(([id,s])=>sourceCardRow(id,s)):[E('div',{class:'pg-iptv-source-empty'},[b.icon('info'),E('span',{},'当前没有订阅或本地频道列表')])]),savedSources.length?b.textNote('含组播的私网订阅需要确认 HTTP 转播；纯单播只需可信 LAN。新增/变更的单播须管理员授权后才可由 PonWrt TV 中转。'):null],[proxyButton,button('添加订阅',showCatalogue,'add',write||catalogue.length>0),button('上传M3U',showImport,'add',write)]);
  const listCard=b.card('频道列表',null,[count,items,pager],[dl]);
  const filterCard=b.card('筛选条件',null,[controls.field('来源',source),controls.field('类型',type),controls.field('分组',group),controls.field('搜索',search),button('清除筛选',()=>{source.value='all';type.value='';search.value='';groups();group.value='';refilter()},'ghost')]);
  sourcesCard.classList.add('pg-iptv-source-card');listCard.classList.add('pg-iptv-list-card');filterCard.classList.add('pg-iptv-filter-card');
  const layout=b.layout('IPTV 频道','管理频道来源和观看设备。',[listCard,filterCard,sourcesCard],[button('来源与订阅',()=>sourcesCard.scrollIntoView({block:'start',behavior:'smooth'}),'ghost'),E('a',{class:'btn',href:route('client')},'客户端'),button('重新读取',b.reload)]);layout.prepend(E('link',{rel:'stylesheet',href:L.resource('ponwrt/iptv-channels.css')+'?v='+encodeURIComponent(L.env?.resource_version||'')}));return layout;
 }
});
