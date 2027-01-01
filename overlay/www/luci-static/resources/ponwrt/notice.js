'use strict';
'require baseclass';
'require fs';
'require poll';
'require ui';

var readKey = 'ponwrt-firmware-announcement-read-v1', remembered = '';
function parse(version, state) {
 var device = /^device=([^\r\n]+)$/m.exec(version), built = /^built=([^\r\n]+)$/m.exec(version);
 var lines = String(state).replace(/\r/g, '').split('\n');
 if (!device || !built || lines[0] !== device[1] + '/' + built[1] || lines.length < 4) return null;
 var tag = /^[a-zA-Z0-9._-]{1,160}$/.test(lines[4] || '') ? lines[4] : (lines[2] || lines[3] || '').slice(0,256);
 var text = lines.slice(5).join('\n').trim().slice(0,8192);
 if (text === 'automated build') text = '';
 return { identity: lines[0], available: !!lines[2], display: (lines[2] || lines[3] || '').slice(0,256), tag: tag, checked: Number(lines[1]) || 0, notes: text };
}
function read() {
 return Promise.all([fs.read('/etc/ponwrt-version'), fs.read('/etc/ponwrt-update.state')])
  .then(function(files) { return parse(files[0],files[1]); }).catch(function(){return undefined;});
}
function signature(r) { return r.identity + '/' + r.tag; }
function wasRead(r) {
 try { return remembered === signature(r) || localStorage.getItem(readKey) === signature(r); }
 catch(e) { return remembered === signature(r); }
}
function markRead(r) {
 remembered = signature(r);
 try { localStorage.setItem(readKey, remembered); } catch(e) {}
}
function updateUrl() {
 try { if (document.querySelector?.('.ponwrt-graphite') && localStorage.getItem('ponwrt.mode') !== 'pro') return L.url('admin','ponwrt','basic','system','backup')+'#ponwrt-update'; } catch(e) {}
 return L.url('admin','system','flash')+'#ponwrt-update';
}
function show(r) {
 if (!r || !r.available) return;
 markRead(r);
 ui.showModal('PonWrt 版本更新公告', [
  E('h4',{},[document.createTextNode(r.display)]),
  E('div',{'style':'white-space:pre-wrap;overflow-wrap:anywhere;max-height:45vh;overflow:auto;line-height:1.55','class':'ponwrt-release-notes'},[
   document.createTextNode(r.notes || '当前发布未提供详细更新说明。')]),
  E('div',{'class':'button-row'},[
   E('button',{'class':'btn cbi-button-neutral',click:function(){ui.hideModal();}},'关闭'),
   ' ', E('a',{'class':'btn cbi-button-action',href:updateUrl()},'前往备份与更新')
  ])
 ]);
}
return baseclass.extend({
 parse: parse, read: read, show: show, markRead: markRead,
 start: function() {
  var banner, displayed;
  function remove() { if (banner) { banner.remove(); banner = null; } }
  function refresh() {
   return read().then(function(r) {
    if (r === undefined) return; // A transient RPC failure must not redisplay an unread banner.
    if (!r || !r.available || wasRead(r)) { remove(); displayed = ''; return; }
    var key = signature(r); if (key === displayed) return;
    remove(); displayed = key;
    banner=ui.addNotification('发现新的 PonWrt 固件', E('div',{},[
     E('p',{},[document.createTextNode(r.display)]),
     E('div',{'class':'button-row'},[
      E('button',{'class':'btn cbi-button-action',click:function(){show(r);remove();}},'查看更新公告'),
      ' ',E('button',{'class':'btn cbi-button-neutral',click:function(){markRead(r);remove();}},'标记已读')
     ])
    ]),'warning');
   });
  }
  refresh().then(function(){poll.add(refresh,60);});
 }
});
