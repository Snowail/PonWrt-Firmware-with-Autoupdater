// SPDX-License-Identifier: Apache-2.0
'use strict';
'require view';
'require rpc';

var status = rpc.declare({object:'ponwrt.iptv-playlist',method:'status',expect:{'':{}}});
var save = rpc.declare({object:'ponwrt.iptv-playlist',method:'save',params:['m3u'],expect:{'':{}}});
var clear = rpc.declare({object:'ponwrt.iptv-playlist',method:'clear',expect:{'':{}}});

return view.extend({
 load: status,
 render: function(s) {
  var current=s||{}, playing=null, selected=null, loaded=null;
  var msg=E('p',{'role':'status'}), source=E('textarea',{'rows':5,'style':'width:100%;','placeholder':'#EXTM3U\n#EXTINF:-1 group-title="示例",频道\nudp://@239.1.2.3:1234'});
  var group=E('select'), search=E('input',{'type':'search','placeholder':'搜索频道'}), list=E('div'), exportBox=E('input',{readonly:true,'style':'width:100%;'}), video=E('video',{controls:true,playsinline:true,'style':'width:100%;max-height:60vh;background:#111;'});
  function button(label,fn){var b=E('button',{'type':'button','class':'btn cbi-button'},[label]);b.addEventListener('click',fn);return b;}
  function stop(){selected=null;if(playing){playing.destroy();playing=null;}video.pause();video.removeAttribute('src');video.load();}
  function base(){return current.ready&&current.token&&location.hostname===current.addr ? location.origin+'/cgi-bin/ponwrt-iptv-list?token='+current.token : '';}
  function update(x){
   if(x&&x.ok===false){msg.textContent=x.error||"操作失败";return;}stop();current=x||{};msg.textContent=current.error||(!current.ready?'请先在 IPTV 设置页面启用并确认 HTTP 模式。':'');
   exportBox.value=base();
   group.replaceChildren(E('option',{value:''},['所有分组']));
   var groups=Array.from(new Set((current.rows||[]).map(function(r){return r.group;})));
   groups.forEach(function(g){group.appendChild(E('option',{value:g},[g]));});draw();
  }
  function play(i){
   stop();var url=base();if(!url){msg.textContent='请通过 IPTV 绑定的 LAN IPv4 地址登录。';return;}
   if(!loaded)loaded=new Promise(function(resolve,reject){
    var el=document.createElement('script');el.src=L.resource('iptv/mpegts-1.8.0.js');el.onload=resolve;el.onerror=reject;document.head.appendChild(el);
   });
   selected=i;
   loaded.then(function(){
    if(selected!==i)return;
    if(!window.mpegts||!window.mpegts.isSupported())throw Error('浏览器不支持 MSE MPEG-TS');
    playing=window.mpegts.createPlayer({type:'mse',isLive:true,url:url+'&channel='+i},{enableWorker:false,lazyLoad:false,liveBufferLatencyChasing:true});
    playing.attachMediaElement(video);playing.on(window.mpegts.Events.ERROR,function(){msg.textContent='无法解码此频道（可能为 MPEG-2/HEVC、音频编码或运营商线路问题）。请使用 VLC、IINA、Kodi。';stop();});
    playing.load();video.play().catch(function(){msg.textContent='请点击视频上的播放按钮。';});
   }).catch(function(){msg.textContent='网页播放不可用，请使用 VLC、IINA 或 Kodi。';});
  }
  function draw(){
   list.replaceChildren();(current.rows||[]).forEach(function(r,i){
    if(group.value&&group.value!==r.group)return;
    if(search.value&&!(r.name+' '+r.group).toLowerCase().includes(search.value.toLowerCase()))return;
    list.appendChild(E('div',{},[button(r.name,function(){play(i+1);}), ' '+r.group]));
   });
  }
  group.addEventListener('change',draw);search.addEventListener('input',draw);
  window.addEventListener('pagehide',stop,{once:true});update(current);
  return E('div',{'class':'cbi-map'},[
   E('h2',{},['IPTV 直播播放器']),
   E('p',{},['仅导入您有权使用的 IPv4 UDP/RTP 组播 M3U（256 KiB，最多500频道）。不提供频道源，不自动探测运营商，不转码。保存会轮换订阅密钥；仅在确认的私网 LAN 内可播放。']),
   E('p',{},[E('a',{href:L.url('admin/network/iptv')},['返回 IPTV 配置'])]),
   msg,source,
   button('校验并保存 M3U',function(){save(source.value).then(update).catch(function(){msg.textContent='保存失败';});}),
   ' ',button('删除频道并撤销订阅',function(){if(confirm('删除整个已导入频道列表并撤销链接？'))clear().then(update);}),
   E('h3',{},['LAN 订阅地址']), exportBox,
   button('下载 M3U / 打开订阅',function(){var u=base();if(u)window.open(u,'_blank','noopener,noreferrer');else msg.textContent='尚未生成有效的 LAN 订阅链接。';}),
   E('p',{},['在 VLC、IINA 或 Kodi 的网络串流／M3U 播放列表中填写订阅地址。请勿对外分享私人订阅密钥。网页不支持所有 MPEG-2/HEVC/AAC 音轨；建议优先使用客户端。']),
   E('h3',{},['频道']),group,' ',search,list,video,button('停止播放',function(){selected=null;stop();})
  ]);
 },
 handleSaveApply:null,handleSave:null,handleReset:null
});
