/* SPDX-License-Identifier: Apache-2.0 */
'use strict';
const $ = id => document.getElementById(id);
const paths = {
 download:'<path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4"/>',help:'<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4 3c-1 .6-1 1.1-1 2M12 17h.01"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4.5 4.5"/>',
 grid:'<rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><rect x="14" y="14" width="6" height="6" rx="1"/>',
 star:'<path d="m12 3 2.7 5.7 6.3.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.3-.9z"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',refresh:'<path d="M20 10a8 8 0 1 0-2 8M20 4v6h-6"/>',
 tv:'<rect x="3" y="6" width="18" height="13" rx="2.5"/><path d="m8 2 4 4 4-4m-7 21h6"/>',
 prev:'<path d="M5 5v14m13-14L8 12l10 7z"/>',next:'<path d="M19 5v14M6 5l10 7-10 7z"/>',
 play:'<path fill="currentColor" stroke="none" d="M8 5v14l11-7z"/>',pause:'<path stroke-width="3" d="M9 5v14m6-14v14"/>',
 volume:'<path d="M4 9v6h4l5 4V5L8 9zM16 9a4 4 0 0 1 0 6m2-9a8 8 0 0 1 0 12"/>',
 muted:'<path d="M4 9v6h4l5 4V5L8 9zm12 1 5 5m0-5-5 5"/>',
 pip:'<rect x="3" y="5" width="18" height="14" rx="2"/><rect x="12" y="12" width="7" height="5" rx="1"/>',
 fullscreen:'<path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/>',
 shield:'<path d="m12 3 8 3v6c0 4-4 7-8 9-4-2-8-5-8-9V6zM8.5 12l2 2 5-5"/>',
 external:'<path d="M13 4h7v7m0-7-9 9m9 1v5H5V4h5"/>',info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10h.01"/>',
 close:'<path d="m6 6 12 12M18 6 6 18"/>',lock:'<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v2"/>',
 list:'<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>'
};
function icon(n){const s=document.createElement('span');s.className='icon';setIcon(s,n);return s}
function setIcon(el,n){el.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true">'+(paths[n]||paths.tv)+'</svg>'}
document.querySelectorAll('[data-icon]').forEach(n=>setIcon(n,n.dataset.icon));
function elem(tag,klass,text){const e=document.createElement(tag);if(klass)e.className=klass;if(text!=null)e.textContent=text;return e}
const api='./cgi-bin/tv-api';
let authorized=[],local=[],useLocal=false,localSourceName='',active=null,filter='all',player=null,hls=null,seq=0,pendingImport=null,installPrompt=null,ready=false,connected=false,watchdog=null;
let installed=matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
const video=$('video');
function getPrefs(k){try {let p=JSON.parse(localStorage.getItem('ponwrt-tv-'+k)||'[]');return Array.isArray(p)?p.filter(x=>typeof x==='string'&&/^((udp|rtp)-[0-9-]{5,28}|hls-[0-9a-f]{16}|ott-[0-9a-f]{24})$/.test(x)).slice(0,500):[]}catch{return []}}
function setPrefs(k,v){try{localStorage.setItem('ponwrt-tv-'+k,JSON.stringify(v.slice(0,500)))}catch{}}
let favorites=new Set(getPrefs('favorites')),recent=getPrefs('recent');
function list(){return useLocal?local:authorized}
function notify(message){$('message-text').textContent=message;$('message').hidden=false}
function dismiss(){$('message').hidden=true}
function connectLabel(text,ok){$('connection-label').textContent=text;$('connection-dot').classList.toggle('ok',ok)}
function showDialog(el){if(!el.open)el.showModal()}
function showScreen(title,description,action){$('screen-title').textContent=title;$('screen-desc').textContent=description;$('screen-action').hidden=!action;$('screen-action').textContent=action||'重试';$('placeholder').hidden=false;video.classList.remove('playing');$('live-badge').hidden=true;}
function stateLabel(text){$('playback-state').textContent=text}
async function req(path,opt={}){const res=await fetch(api+path,{cache:'no-store',credentials:'same-origin',...opt});if(!res.ok)throw new Error('电视服务拒绝请求');const value=await res.json();if(!value.ok)throw new Error('请求未完成');return value}
function cleanChannel(row){return row&&typeof row.id==='string'&&((/^(udp|rtp)-[0-9-]+$/.test(row.id)&&(!row.kind||row.kind==='ts'))||(/^ott-[0-9a-f]{24}$/.test(row.id)&&['ott-ts','ott-hls'].includes(row.kind)))&&typeof row.name==='string'&&row.name.length<=200&&typeof row.group==='string'&&row.group.length<=100}
async function refresh(){
 try {
  const value=await req('/channels');authorized=(Array.isArray(value.channels)?value.channels:[]).filter(cleanChannel).slice(0,2000).map(x=>({...x,kind:x.kind||'ts'}));
  ready=value.relayReady===true;connected=true;connectLabel(ready?'局域网在线':value.ottCount>0?'OTT 已配置':'组播待配置',ready||value.ottCount>0);
  // New administrator lists revoke removed channels even if the viewer imported a subset.
  if(useLocal)local=local.filter(x=>x.kind==='hls'||authorized.some(a=>a.id===x.id));
  if(active&&active.kind!=='hls'&&!authorized.some(x=>x.id===active.id)){stopPlayer();active=null;showScreen('频道已变更','管理员更新了频道白名单，请重新选择。');stateLabel('未播放');updateHeader()}
  if(!ready&&active?.kind==='ts'){stopPlayer();showScreen('组播中转未就绪','请开启 IPTV 的 HTTP 转播，再刷新频道。','重试');stateLabel('等待中转')}
  renderGroups();render();
 }catch(e){
  connected=false;ready=false;authorized=[];if(useLocal)local=local.filter(x=>x.kind==='hls');
  if(active&&active.kind!=='hls'){stopPlayer();active=null;showScreen('电视服务未连接','请确认已启用电视服务、可信局域网与本机证书。');updateHeader();stateLabel('未连接')}
  connectLabel('服务离线',false);renderGroups();render();
  notify('请检查电视服务是否已启用、本机 HTTPS 证书是否已导入，以及家庭网络连接。')
 }
}
function renderGroups(){const el=$('groups'),old=el.value;el.replaceChildren(new Option('全部分组',''));for(const g of [...new Set(list().map(x=>x.group))].sort((a,b)=>a.localeCompare(b,'zh-CN')))el.append(new Option(g,g));el.value=[...el.options].some(x=>x.value===old)?old:''}
function visibleList(){const q=$('search').value.trim().toLocaleLowerCase(),g=$('groups').value;let rows=list().filter(x=>(!g||x.group===g)&&(!q||(x.name+' '+x.group).toLocaleLowerCase().includes(q)));
 if(filter==='favorites')rows=rows.filter(x=>favorites.has(x.id));
 if(filter==='recent')rows=rows.filter(x=>recent.includes(x.id)).sort((a,b)=>recent.indexOf(a.id)-recent.indexOf(b.id));
 return rows
}
function starClass(b,row){const on=favorites.has(row.id);b.classList.toggle('starred',on);b.setAttribute('aria-pressed',String(on));b.title=on?'取消收藏':'收藏频道';b.setAttribute('aria-label',(on?'取消收藏 ':'收藏 ')+row.name)}
function toggleFavorite(row){if(!row)return;if(favorites.has(row.id))favorites.delete(row.id);else favorites.add(row.id);setPrefs('favorites',[...favorites]);render(true);updateHeader()}
function render(retainFocus=false){const previous=document.activeElement?.dataset?.focus,scroll=$('channels').scrollTop,rows=visibleList(),all=list();$('count-all').textContent=all.length;$('count-favorites').textContent=all.filter(r=>favorites.has(r.id)).length;$('count-recent').textContent=all.filter(r=>recent.includes(r.id)).length;
 document.querySelectorAll('[data-filter]').forEach(b=>{b.classList.toggle('active',b.dataset.filter===filter);b.setAttribute('aria-pressed',String(b.dataset.filter===filter))});
 $('list-note').textContent=useLocal?'本次导入 · '+all.length+' 个频道':all.length?'路由器频道库 · '+all.length+' 个频道':'频道由你提供，不预置源。';
 $('channels').replaceChildren();
 if(!rows.length)$('channels').append(elem('p','empty-list',all.length?'没有符合条件的频道。':connected?'在路由器 IPTV 频道页导入或订阅 M3U，也可点 + 导入本次播放列表。':'请开启电视服务，或导入 HTTPS HLS 播放列表。'))
 rows.forEach((r,i)=>{const row=elem('div','channel-row'+(active?.id===r.id?' selected':'')),b=elem('button','channel-tile');b.dataset.focus='channel-'+r.id;b.type='button';b.setAttribute('aria-label','播放 '+r.name);b.setAttribute('aria-current',String(active?.id===r.id));b.title=r.name;
  const mark=elem('span','channel-logo',Array.from(r.name.replace(/\s/g,'')).slice(0,2).join('').toUpperCase()||'TV');const data=elem('span','channel-data');data.append(elem('span','channel-name',r.name),elem('span','channel-group',r.group+(r.kind==='hls'?' · HLS':r.kind.startsWith('ott-')?' · OTT':'')));b.append(elem('span','channel-number',String(i+1).padStart(2,'0')),mark,data);b.addEventListener('click',()=>select(r));
  const star=elem('button','row-star');star.append(icon('star'));star.dataset.focus='star-'+r.id;starClass(star,r);star.addEventListener('click',()=>toggleFavorite(r));row.append(b,star);$('channels').append(row)
 });
 $('channels').scrollTop=scroll;if(retainFocus&&previous){const b=[...$('channels').querySelectorAll('button')].find(x=>x.dataset.focus===previous);b?.focus({preventScroll:true})}
 const n=rows.length;$('prev').disabled=n<1;$('next').disabled=n<1;
}
function switchFilter(f){filter=f;render()}
function updateHeader(){ $('now-name').textContent=active?.name||'选择频道';$('now-meta').textContent=active?(active.group+' · '+(active.kind==='ts'?'局域网组播中转':active.kind.startsWith('ott-')?'单播 OTT · HTTPS 中转':'HTTPS HLS · 设备直连')):'来自你的合法 IPTV 播放列表';$('now-star').disabled=!active;if(active)starClass($('now-star'),active);else $('now-star').classList.remove('starred');$('toggle').disabled=!active;updateControls()}
function remember(row){recent=[row.id,...recent.filter(x=>x!==row.id)].slice(0,50);setPrefs('recent',recent)}
function stopPlayer(){seq++;clearTimeout(watchdog);watchdog=null;video.pause();if(player){try{player.pause();player.unload();player.detachMediaElement();player.destroy()}catch{}player=null}if(hls){try{hls.destroy()}catch{}hls=null}video.removeAttribute('src');video.querySelectorAll('source').forEach(x=>x.remove());video.load();video.classList.remove('playing');$('live-badge').hidden=true;updateControls()}
function errorState(token,text,action='重试'){if(seq!==token)return;stopPlayer();showScreen('暂时无法播放',text,action);stateLabel('播放失败');updateControls()}
function isPip(){return document.pictureInPictureElement===video||video.webkitPresentationMode==='picture-in-picture'}
function supportsPip(){return Boolean(document.pictureInPictureEnabled&&video.requestPictureInPicture||video.webkitSupportsPresentationMode&&video.webkitSupportsPresentationMode('picture-in-picture'))}
function updateControls(){
 setIcon($('toggle').querySelector('.icon'),video.paused?'play':'pause');
 $('toggle').title=(video.paused?'播放':'暂停')+' · 空格';
 setIcon($('mute').querySelector('.icon'),video.muted||video.volume===0?'muted':'volume');
 $('volume').value=video.volume;
 $('pip').disabled=!(active&&video.readyState>=2&&supportsPip());
 $('pip').classList.toggle('starred',isPip());
 $('pip').title=supportsPip()?'画中画 · P':'当前浏览器不提供网页画中画';
}
function playPromise(token){const p=video.play();if(p?.catch)p.catch(e=>{if(seq!==token)return;if(e.name==='NotAllowedError'){showScreen('点击播放','浏览器要求手动开始播放。','播放');stateLabel('待播放');updateControls()}else if(e.name!=='AbortError')errorState(token,'当前浏览器或流编码不兼容，可尝试原生 IPTV 客户端。')})}
// HLS.js can treat HTTP 403 from a live variant/fragment as nonfatal, while
// native HLS does not expose its subrequest status. On the same-origin OTT
// relay only, prefer observable MSE/MMS and surface an explicit manual retry.
function ottResourceDenied(token,row,requestUrl,responseUrl,status){
 if(seq!==token||row?.kind!=='ott-hls'||active?.id!==row.id||active.kind!==row.kind||status!==403)return false;
 try{
  const endpoint=new URL(api+'/ott-resource',location.href);
  const url=new URL(requestUrl,location.href),response=new URL(responseUrl,location.href);
  return url.origin===endpoint.origin&&url.pathname===endpoint.pathname&&response.href===url.href&&/^\?key=[0-9a-f]{64}&n=[1-9][0-9]{0,2}$/.test(url.search)&&Number(url.searchParams.get('n'))<=120&&!url.hash;
 }catch{return false}
}
function showOttDenial(token,row,requestUrl,responseUrl,status){
 if(!ottResourceDenied(token,row,requestUrl,responseUrl,status))return false;
 errorState(token,'当前直播资源访问已被拒绝或到期。重试此频道可重新获取已批准的清单。');return true;
}
// Only a fixed server reason from the current same-origin authorized
// request is actionable. No source/Location/token is surfaced to viewers.
const OTT_REASONS={
 redirect_scope:'源返回了不安全或无法解析的跳转地址，例如协议降级、非法 URL。未访问该目标。可使用 VLC。',
 redirect_limit:'源发生循环跳转或超过 5 次跳转上限；本次已停止。请稍后重试或使用 VLC。',
 upstream_timeout:'源跳转、连接或清单读取超时。请检查运营商网络后重试。',
 upstream_unavailable:'已批准的源服务器没有返回有效 HTTP 响应。请检查运营商网络或稍后重试。',
 upstream_http:'频道源暂时不可用，请重试或使用 VLC。',
 segment_size:'此频道的单个直播分片超过 32 MiB 上限，可以尝试其他频道源或 VLC。',
 upstream_format:'源服务器响应头、编码或内容大小不受支持。此次未继续转播；可尝试 VLC。',
 network_policy:'源或 CDN 未通过公网 IPv4、DNS 或实际 WAN 路由安全核验；没有访问不安全地址。',
 encrypted:'此频道的 HLS 清单声明了加密或 DRM，本播放器不转译或绕过加密；请使用运营商授权客户端。',
 manifest_scope:'HLS 清单包含非法地址、协议降级或无法安全解析的资源；未访问该资源。',
 manifest_feature:'当前频道格式暂不支持，请使用 VLC 播放。',
 manifest_format:'源服务器没有返回完整、可识别的 HLS 清单，请检查频道源或尝试 VLC。',
 codec:'源没有返回可识别的 MPEG-TS 数据。本播放器不转码，建议 VLC。'
};
function ottDiagnostic(token,row,requestUrl,responseUrl,status,reason){
 if(seq!==token||row?.kind!=='ott-hls'||active?.id!==row.id||active.kind!==row.kind||status!==403||!Object.hasOwn(OTT_REASONS,reason))return null;
 try{
  const root=new URL(api+'/ott-manifest?id='+encodeURIComponent(row.id),location.href);
  const u=new URL(requestUrl,location.href),r=new URL(responseUrl,location.href);
  if(u.href!==r.href||u.hash||u.origin!==root.origin)return null;
  if(u.href===root.href||ottResourceDenied(token,row,requestUrl,responseUrl,status))return OTT_REASONS[reason];
 }catch{}
 return null;
}
function showOttDiagnostic(token,row,xhr,url){
 if(xhr.readyState!==4)return false;
 const reason=ottDiagnostic(token,row,url,xhr.responseURL,xhr.status,xhr.getResponseHeader('X-PonWrt-TV-Reason'));
 if(!reason)return false;
 errorState(token,reason);return true;
}
function select(row){if(!row)return;stopPlayer();dismiss();active=row;remember(row);render(true);updateHeader();const token=seq;
 if(row.kind==='ts'&&!ready){showScreen('组播中转未就绪','开启 IPTV 的 HTTP 转播后，刷新频道列表。','重试');stateLabel('等待中转');return}
 stateLabel('正在连接');showScreen('正在连接频道','稍等片刻，正在接收直播流。');
 try{
  if(row.kind==='ts'||row.kind==='ott-ts'){
   if(!window.mpegts?.isSupported()||!window.mpegts.getFeatureList().mseLivePlayback)throw new Error('浏览器没有可用的实时 MSE/MMS 播放能力，建议 iOS 17.1+ 或原生 IPTV 客户端。');
   player=window.mpegts.createPlayer({type:'mpegts',isLive:true,url:api+(row.kind==='ott-ts'?'/ott-stream?id=':'/stream?id=')+encodeURIComponent(row.id)},{enableWorker:false,enableStashBuffer:true,stashInitialSize:128*1024,autoCleanupSourceBuffer:true,liveBufferLatencyChasing:true});
   player.on(window.mpegts.Events.ERROR,()=>errorState(token,row.kind==='ott-ts'?'当前频道加载失败，请重试或使用 VLC。':'没有收到可解码的直播流。请检查 IPTV 转播、频道源及 H.264/AAC 支持，或使用原生 IPTV 客户端。'));player.attachMediaElement(video);player.load();playPromise(token)
  }else if(video.canPlayType('application/vnd.apple.mpegurl')&&!(row.kind==='ott-hls'&&window.Hls?.isSupported())){
   video.src=row.kind==='ott-hls'?api+'/ott-manifest?id='+encodeURIComponent(row.id):row.url;playPromise(token)
  }else if(window.Hls?.isSupported()){
   hls=new window.Hls({enableWorker:true,backBufferLength:30,progressive:row.kind==='ott-hls',startFragPrefetch:row.kind==='ott-hls',xhrSetup:(xhr,url)=>{if(new URL(url,location.href).protocol!=='https:')throw new Error('只允许 HTTPS');xhr.withCredentials=false;if(row.kind==='ott-hls')xhr.addEventListener('readystatechange',()=>{if(xhr.readyState===4&&!showOttDiagnostic(token,row,xhr,url))showOttDenial(token,row,url,xhr.responseURL,xhr.status)})},fetchSetup:(context,init)=>{if(new URL(context.url,location.href).protocol!=='https:')throw new Error('只允许 HTTPS');return new Request(context.url,{...init,credentials:new URL(context.url,location.href).origin===location.origin?'same-origin':'omit',referrerPolicy:'no-referrer'})}});
   hls.on(window.Hls.Events.ERROR,(_e,d)=>{if(row.kind==='ott-hls'&&d.response?.code===403){
    const n=d.networkDetails,url=d.context?.url||d.frag?.url||d.url,final=n?.responseURL||n?.url;
    const reason=ottDiagnostic(token,row,url,final,403,n?.headers?.get?.('X-PonWrt-TV-Reason')||n?.getResponseHeader?.('X-PonWrt-TV-Reason'));
    if(reason){errorState(token,reason);return}
    if(showOttDenial(token,row,url,final,403))return
   }if(d.fatal)errorState(token,row.kind==='ott-hls'?'当前频道暂时无法播放，请重试。加密流或不兼容编码可使用支持的原生客户端。':'HTTPS HLS 无法播放。源服务器需允许浏览器访问（CORS），全部分片也必须使用 HTTPS。')});hls.on(window.Hls.Events.MANIFEST_PARSED,()=>{if(seq===token)playPromise(token)});hls.loadSource(row.kind==='ott-hls'?api+'/ott-manifest?id='+encodeURIComponent(row.id):row.url);hls.attachMedia(video)
  }else throw new Error('当前浏览器不支持 HLS 或 MSE，请使用原生 IPTV 客户端。')
  // Nested OTT HLS has separate authorized master/media/segment fetches,
  // sometimes after old CGI slots are released. Keep the slower chain
  // bounded at 30s; browser/authorization errors still terminate immediately.
  const firstFrameMs=row.kind==='ott-hls'?30000:18000;
  watchdog=setTimeout(()=>{if(seq===token&&video.readyState<2)errorState(token,'频道在 '+(firstFrameMs/1000)+' 秒内未收到可播放画面。请检查合法频道源、网络及编码。')},firstFrameMs)
 }catch(e){errorState(token,String(e.message||'播放失败'))}
}
function adjacent(delta){const r=visibleList();if(!r.length)return;const i=r.findIndex(x=>x.id===active?.id);select(r[(i<0?(delta>0?0:r.length-1):(i+delta+r.length)%r.length)])}
async function toggle(){if(!active)return;if(!player&&!hls&&!video.getAttribute('src')){select(active);return}if(video.paused)playPromise(seq);else video.pause()}
async function pip(){if(!supportsPip()||!active||video.readyState<2){notify('当前浏览器或频道不支持画中画。');return}try{if(document.pictureInPictureElement)await document.exitPictureInPicture();else if(video.requestPictureInPicture&&document.pictureInPictureEnabled)await video.requestPictureInPicture();else if(video.webkitSetPresentationMode)video.webkitSetPresentationMode(isPip()?'inline':'picture-in-picture');else throw new Error();updateControls()}catch{notify('画中画未能开启，请使用支持该能力的浏览器或原生客户端。')}}
async function fullscreen(){try{if(document.fullscreenElement){await document.exitFullscreen();return}const card=document.querySelector('.player-card');if(card.requestFullscreen)await card.requestFullscreen();else if(video.webkitEnterFullscreen&&video.readyState>=2)video.webkitEnterFullscreen();else notify('当前设备需要先播放频道，或使用原生播放器的全屏功能。')}catch{if(video.webkitEnterFullscreen&&video.readyState>=2){try{video.webkitEnterFullscreen();return}catch{}}notify('当前浏览器无法进入全屏。')}}
video.addEventListener('playing',()=>{if(!active)return;clearTimeout(watchdog);$('placeholder').hidden=true;video.classList.add('playing');$('live-badge').hidden=false;stateLabel('直播中');updateControls()});
video.addEventListener('pause',()=>{if(active&&video.classList.contains('playing'))stateLabel('已暂停');updateControls()});video.addEventListener('loadeddata',updateControls);video.addEventListener('volumechange',updateControls);
video.addEventListener('waiting',()=>{if(active&&video.classList.contains('playing'))stateLabel('缓冲中')});
video.addEventListener('ended',()=>{if(active&&video.classList.contains('playing'))errorState(seq,'直播流已结束或中断，请重新连接。')});
video.addEventListener('error',()=>{if(active&&(player||hls||video.getAttribute('src')))errorState(seq,'播放器不支持此编码或频道无法访问，请尝试原生客户端。')});
for(const n of ['enterpictureinpicture','leavepictureinpicture','webkitpresentationmodechanged'])video.addEventListener(n,updateControls);
window.addEventListener('pagehide',()=>stopPlayer());

function multicast(s){
 const m=s.match(/^(udp|rtp):\/\/@?(?:([0-9.]+)|\[([0-9a-fA-F:]+)\]):([0-9]+)$/);if(!m||String(Number(m[4]))!==m[4]||+m[4]<1||+m[4]>65535)return null;
 if(m[2]){const v=m[2].split('.');if(v.length!==4||v.some(x=>!x||String(Number(x))!==x||Number(x)<0||Number(x)>255)||Number(v[0])<224||Number(v[0])>239)return null;return m[1]+'-'+v.join('-')+'-'+m[4]}
 const p=m[3].split('::');if(p.length>2)return null;
 const parts=x=>x===''?[]:x.split(':');const a=parts(p[0]),b=p.length===2?parts(p[1]):[];
 if(a.concat(b).some(x=>!/^([0-9a-fA-F]{1,4})$/.test(x))||(p.length===1?a.length!==8:a.length+b.length>=8))return null;
 const n=a.concat(Array(8-a.length-b.length).fill('0'),b).map(x=>parseInt(x,16));if(n[0]>>8!==255||n[0]%16<3||n[0]%16>14)return null;
 const group='['+n.map(x=>x.toString(16)).join(':')+']';return (m[1]+'/'+group+':'+m[4]).replace(/[^a-z0-9]/g,'-')
}
async function hlsRow(s,name,group){let u;try{u=new URL(s)}catch{return null}if(u.protocol!=='https:'||u.username||u.password||u.hash||!u.pathname.toLowerCase().endsWith('.m3u8')||s.length>2048)return null;
 const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(u.href));const id='hls-'+Array.from(new Uint8Array(bytes).slice(0,8),b=>b.toString(16).padStart(2,'0')).join('');
 return {id,name,group,kind:'hls',url:u.href}
}
// Match an exact administrator-approved URL without exposing the raw URL to
// LAN viewers or sending local import data to the router. Keep original path
// and query octets opaque; only the authority normalization matches the Lua
// validator (lowercase host, default port elided). Unknown HTTP is not fetched.
async function approvedOtt(s){
 const m=/^(https?):\/\/([^/]+)(\/.*)$/.exec(s);if(!m||s.length>2048||/[\x00-\x20\x7f-\uffff#\\]/.test(s))return null;
 try{const u=new URL(s);if(u.username||u.password||u.hash)return null;
  const normalized=m[1]+'://'+u.host.toLowerCase()+m[3];
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normalized));
  const fp=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
  return authorized.find(x=>x.kind.startsWith('ott-')&&x.fingerprint===fp)||null;
 }catch{return null}
}
function extinf(line){let quoted=false,comma=-1;for(let i=8;i<line.length;i++){const ch=line[i];if(ch==='"')quoted=!quoted;else if(ch===','&&!quoted){comma=i;break}}
 if(comma<0)throw new Error('频道名称无效。');const header=line.slice(0,comma),name=line.slice(comma+1).trim(),group=(header.match(/group-title="([^"]*)"/)||[])[1]||'未分组';
 if(!name||name.length>200||group.length>100||/[\x00-\x1f\x7f<>"\\]/.test(name+group))throw new Error('频道名称或分组无效。');return {name,group}
}
async function parseM3U(raw){if(new TextEncoder().encode(raw).byteLength>262144)throw new Error('M3U 文件最大 256 KiB。');let lines=raw.replace(/^\uFEFF/,'').replace(/\r\n/g,'\n').split('\n');const header=lines.shift()?.trim();if(header!=='#EXTM3U'&&!/^#EXTM3U +[^<>\\]+$/.test(header||''))throw new Error('需要标准 #EXTM3U 播放列表。');
 const rows=[];let meta=null,skipped=0,hlsCount=0,ottCount=0,unapproved=0,inputCount=0;
 for(const source of lines){const l=source.trim();if(!l)continue;
  if(l.startsWith('#EXTINF:')){if(meta)throw new Error('频道缺少地址。');meta=extinf(l);continue}
  if(l.startsWith('#')){if(/^#EXT-|^#EXTVLC|^#KODI/i.test(l))throw new Error('只导入频道清单，不接受 HLS/VLC/Kodi 执行指令。');continue}
  if(!meta)throw new Error('每个频道必须有 #EXTINF。');if(++inputCount>500)throw new Error('最多 500 个频道。');
  const id=multicast(l),found=id&&authorized.find(a=>a.id===id);let row=found?{...found}:null;
  if(!id){const approved=await approvedOtt(l);if(approved){row={...approved};ottCount++}else{row=await hlsRow(l,meta.name,meta.group);if(row)hlsCount++;else if(/^https?:\/\//i.test(l))unapproved++}}
  if(row&&!rows.some(x=>x.id===row.id))rows.push(row);else if(!row&&!/^https?:\/\//i.test(l)||row)skipped++;
  meta=null;
 }
 if(meta)throw new Error('最后一个频道缺少地址。');
 return {rows,skipped,hlsCount,ottCount,unapproved}
}
$('file').addEventListener('change',async()=>{const f=$('file').files[0];$('file').value='';if(!f)return;try{if(f.size>262144)throw new Error('M3U 文件最大 256 KiB。');const parsed=await parseM3U(await f.text());
 pendingImport={...parsed,name:f.name};$('import-summary').textContent=parsed.rows.length+' 个可用频道 · '+parsed.ottCount+' 个已批准 OTT · '+parsed.hlsCount+' 个 HTTPS HLS · '+parsed.skipped+' 个其他未知/重复频道。';
 $('import-unapproved').hidden=parsed.unapproved===0;$('import-unapproved-count').textContent=String(parsed.unapproved);$('confirm-import').disabled=!parsed.rows.length;showDialog($('import-dialog'))
 }catch(e){notify(e.message||'导入失败')}});
$('confirm-import').onclick=()=>{if(!pendingImport||!pendingImport.rows.length)return;local=pendingImport.rows;localSourceName=pendingImport.name;useLocal=true;pendingImport=null;$('import-dialog').close();filter='all';$('search').value='';renderGroups();render();notify('本次列表已导入；已批准 OTT 通过路由器安全中转，自己的 HTTPS 源在浏览器内直连。收藏与最近频道保留标识。')};
$('cancel-import').onclick=()=>{pendingImport=null;$('import-dialog').close()};
$('import-button').onclick=()=>$('file').click();
$('search').oninput=()=>render();$('groups').onchange=()=>render();
document.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>switchFilter(b.dataset.filter));
$('refresh').onclick=async()=>{if(useLocal){useLocal=false;local=[];localSourceName='';$('search').value='';filter='all'}await refresh()};
$('now-star').onclick=()=>toggleFavorite(active);$('prev').onclick=()=>adjacent(-1);$('next').onclick=()=>adjacent(1);$('toggle').onclick=toggle;$('mute').onclick=()=>{video.muted=!video.muted;updateControls()};$('volume').oninput=()=>{video.volume=Number($('volume').value);video.muted=false;updateControls()};$('pip').onclick=pip;$('fullscreen').onclick=fullscreen;$('dismiss').onclick=dismiss;
$('screen-action').onclick=()=>{if($('screen-action').textContent==='播放'&&(player||hls||video.getAttribute('src')))playPromise(seq);else if(active){if(active.kind==='ts'&&!ready)refresh().then(()=>{if(ready&&active)select(active)});else select(active)}else $('file').click()};
const nativeHelp='推荐使用 VLC（Android、iOS、电脑）或熟悉的 IPTV 客户端。网页播放器支持浏览器可解码的格式；MPEG-2、HEVC、AC-3 等可选择支持相应编码的客户端。';
function help(mode){const e=$('help-content');e.replaceChildren();
 if(mode==='install'){e.append(elem('p','',installed?'当前应用已经以独立窗口打开。':'Chrome / Edge / Android：在菜单中选择“安装应用”或“添加到主屏幕”。iPhone Safari：共享 → 添加到主屏幕。安装前需要信任本地 CA，HTTPS 安全连接才会启用 PWA。'),elem('p','','应用只离线缓存界面，不缓存频道、直播分片或密钥。'))}
 else{const p=elem('p','',nativeHelp);e.append(p);const dl=elem('dl');for(const [k,v] of [['↑ ↓ ← →','移动遥控焦点'],['Enter','选中 / 播放'],['PageUp / PageDown','上一台 / 下一台'],['空格','播放 / 暂停'],['M / F / P','静音 / 全屏 / 画中画'],['/','搜索频道']]){const dt=elem('dt');dt.append(elem('kbd','',k));dl.append(dt,elem('dd','',v))}e.append(dl,elem('p','','从路由器导入频道列表，或添加 HTTPS HLS 播放列表。需要播放 HTTP 单播频道时，在管理页的「频道」中添加并确认播放。'))}showDialog($('help-dialog'))
}
$('help').onclick=()=>help('keys');$('native-help').onclick=()=>help('keys');$('close-help').onclick=()=>$('help-dialog').close();
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();installPrompt=e});
window.addEventListener('appinstalled',()=>{installPrompt=null;installed=true;notify('PonWrt TV 已安装。')});
$('install').onclick=async()=>{if(installPrompt){await installPrompt.prompt();await installPrompt.userChoice;installPrompt=null}else help('install')};
document.addEventListener('keydown',e=>{
 if(e.defaultPrevented||e.ctrlKey||e.metaKey||e.altKey||e.isComposing)return;
 const a=document.activeElement,tag=a?.tagName,editing=['INPUT','TEXTAREA','SELECT'].includes(tag)||a?.isContentEditable;
 // Keep normal text-editing/select/range behavior. Search can exit with
 // vertical D-pad navigation, never treating typed letters as shortcuts.
 const arrowOut=a?.id==='search'&&['ArrowUp','ArrowDown'].includes(e.key);
 if(editing&&!arrowOut)return;
 const dialog=document.querySelector('dialog[open]');
 if(['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key)){
  const scope=dialog||document;const candidates=[...scope.querySelectorAll('button:not(:disabled),input:not([type=file]),select')].filter(x=>x.getClientRects().length&&getComputedStyle(x).visibility==='visible'&&!x.closest('[hidden]'));
  const r=a?.getBoundingClientRect();if(!r||r.width===0){candidates[0]?.focus();e.preventDefault();return}
  const x=r.x+r.width/2,y=r.y+r.height/2,vertical=e.key==='ArrowUp'||e.key==='ArrowDown',sign=(e.key==='ArrowUp'||e.key==='ArrowLeft')?-1:1;
  const next=candidates.filter(b=>b!==a).map(b=>{const p=b.getBoundingClientRect(),dx=p.x+p.width/2-x,dy=p.y+p.height/2-y,dist=(vertical?dy:dx)*sign,off=Math.abs(vertical?dx:dy);return{b,d:dist>3?dist+off*2.2:Infinity}}).sort((a,b)=>a.d-b.d)[0];if(next&&isFinite(next.d)){e.preventDefault();next.b.focus();next.b.scrollIntoView({block:'nearest',inline:'nearest'})}return
 }
 if(dialog)return;const key=e.key.toLowerCase();if(['pageup','channelup','pagedown','channeldown','m','f','p','/',' '].includes(key)&&(key!==' '||tag!=='BUTTON'||a?.classList.contains('channel-tile'))){
 e.preventDefault();if(key==='pageup'||key==='channelup')adjacent(-1);else if(key==='pagedown'||key==='channeldown')adjacent(1);else if(key==='m')$('mute').click();else if(key==='f')fullscreen();else if(key==='p')pip();else if(key==='/')$('search').focus();else toggle()}
});
if('serviceWorker' in navigator&&window.isSecureContext){navigator.serviceWorker.register('./sw.js?v=13',{updateViaCache:'none'}).catch(()=>notify('离线安装暂不可用，仍可在线观看。'))}
else notify('需要受信任的 HTTPS 连接才能安装此应用。');
render();updateHeader();refresh();
