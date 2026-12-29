'use strict';
'require baseclass';
'require rpc';
'require dom';
'require ui';
var status=rpc.declare({object:'ponwrt.wanvlan',method:'status',expect:{'':{}}});
var preview=rpc.declare({object:'ponwrt.wanvlan',method:'preview',params:['vid'],expect:{'':{}}});
var apply=rpc.declare({object:'ponwrt.wanvlan',method:'apply',params:['vid','expect'],expect:{'':{}}});
var confirm=rpc.declare({object:'ponwrt.wanvlan',method:'confirm',params:['token'],expect:{'':{}}});
var rollback=rpc.declare({object:'ponwrt.wanvlan',method:'rollback',params:['token'],expect:{'':{}}});
var access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
function text(s){return document.createTextNode(String(s));}
return baseclass.extend({
 render:function(known,zh){
  function t(a,b){return zh?a:b;}
  var body=E('div'),root=E('section',{class:'cbi-section'},[E('h3',{},text(t('运营商上网 VLAN','ISP internet VLAN'))),body]);
  var mode=E('select',{class:'cbi-input-select'},[
   E('option',{value:'tag'},text(t('使用运营商 VLAN ID','Tagged (ISP VLAN ID)'))),E('option',{value:'plain'},text(t('不加 VLAN 标签','Untagged')))]);
  var num=E('input',{class:'cbi-input-text',type:'number',min:'1',max:'4094',step:'1',placeholder:'1–4094'});
  var brief=E('p',{'aria-live':'polite'}),actions=E('div',{class:'cbi-page-actions'});
  var can=false,busy=false,pendingPlan=null,token=null,binding=null;
  var errs={vlan:t('请输入 1–4094 的整数，不要加前导零。','Enter a VLAN ID from 1 to 4094 without leading zeros.'),
   wan:t('当前 WAN 不是标准 pon0 上联，请使用高级接口页。','WAN is not a standard pon0 uplink; use advanced interfaces.'),
   lan:t('没有检测到独立、活动的 br-lan 管理桥。','A separate, active br-lan management bridge was not found.'),
   wan6:t('WAN6 单独绑定到其他设备，请在高级接口页核对。','WAN6 has a separate device; review advanced interfaces.'),
   no_pon:t('未检测到 pon0。','pon0 is unavailable.'),pending:t('已有待确认试用或尚未提交的网络配置。请先处理。','Resolve the pending trial or uncommitted network configuration first.'),
   stale:t('预览后配置已变化，请重新读取。','Configuration changed; read and preview again.'),
   expired:t('试用已过期或不属于此会话，请重新读取。','Trial expired or token does not match. Read the current binding again.'),
   state:t('无法安全保存事务状态。','Cannot safely maintain transaction state.')};
  function error(r){var k=r&&r.error||'rpc';return errs[k]||t('不能安全完成此操作，请检查权限、设备/VLAN 占用或高级接口配置。','Not safe to proceed. Inspect permissions, VLAN/device ownership and advanced interfaces.')+' ['+k+']';}
  function msg(s){dom.content(brief,text(s));}
  function button(s,fn,disabled,cls){return E('button',{type:'button',class:'btn '+(cls||'cbi-button'),disabled:disabled||null,click:fn},text(s));}
  function getVID(){return mode.value==='plain'?'':String(num.value||'');}
  function init(){
   if(busy)return;busy=true;dom.content(body,text(t('正在读取配置…','Reading configuration…')));
   return Promise.all([status(),access('ubus','ponwrt.wanvlan','apply').catch(function(){return false;})]).then(function(a){
    var r=a[0];can=!!a[1];if(!r.ok)throw new Error(error(r));
    if(r.pending)throw new Error(t('已有试用待确认；未确认将在约 ','A trial is pending; without confirmation it rolls back in about ')+r.remaining+t(' 秒后自动回滚。',' seconds.'));
    binding=r.device;mode.value=r.vid?'tag':'plain';num.value=r.vid||'';pendingPlan=null;token=null;
    dom.content(body,[E('p',{},text(t('当前绑定：','Current binding: ')+r.device+' · '+r.proto)),E('label',{class:'cbi-value'},[text(t('标签方式 ','Tagging ')),mode]),E('label',{class:'cbi-value'},[text('VLAN ID '),num]),brief,actions]);
    msg(t('仅调整 WAN 设备。原有拨号帐号、密码、防火墙与 LAN 管理地址保持不变。','Only WAN device binding changes. Credentials, firewall and LAN management address are preserved.'));
   }).catch(function(e){binding=null;dom.content(body,[E('p',{},text(e.message||error(null))),button(t('重新读取','Read again'),init,false)]);}).finally(function(){busy=false;if(binding)draw();});
  }
  function doPreview(){
   if(busy)return;var id=getVID();if(mode.value==='tag'&&!/^[1-9][0-9]{0,3}$/.test(id)){msg(errs.vlan);return;}
   busy=true;pendingPlan=null;draw();
   return preview(id).then(function(r){if(!r.ok)throw new Error(error(r));
    var p=r.plan;msg(p.old+' → '+p.target+' · '+(p.change?(p.create?t('新建 802.1Q 设备','Create 802.1Q device'):t('复用设备','Reuse device')):t('无需修改','No change'))+
     (p.wan6&&p.change?t('；同设备的 WAN6 随 WAN 一起调整。','; WAN6 follows WAN.'):''));
    if(p.change)pendingPlan=r;
   }).catch(function(e){msg(e.message||error(null));}).finally(function(){busy=false;draw();});
  }
  function start(){
   if(busy||!can||!pendingPlan||getVID()!==pendingPlan.plan.vid)return;
   var p=pendingPlan,ack=E('input',{type:'checkbox'});
   ui.showModal(t('试用 WAN VLAN 90 秒','Trial WAN VLAN for 90 seconds'),[
    E('p',{},text(p.plan.old+' → '+p.plan.target)),E('p',{},text(t('上网连接会短时中断。试用后请从独立有线 LAN 验证联网，再点「保留」；不确认则自动回滚。请勿在试用期间重启、断电或同时编辑网络。','Internet may disconnect briefly. Check connectivity from a separate wired LAN before keeping. Otherwise the trial rolls back. Do not reboot, power off or change other network settings during the trial.'))),
    E('label',{},[ack,text(t(' 我正在独立的本地有线 LAN 管理，已备份配置。',' I am on a separate local wired management LAN and have a backup.'))]),
    E('div',{class:'button-row'},[button(t('取消','Cancel'),ui.hideModal,false),button(t('开始试用','Start trial'),function(){
     if(!ack.checked||busy||!can||p!==pendingPlan||getVID()!==p.plan.vid)return;
     ui.hideModal();busy=true;draw();return apply(p.plan.vid,p.expect).then(function(r){
      if(!r.ok)throw new Error(error(r));token=r.token;pendingPlan=null;
      msg(t('已开始 90 秒试用。确认 PPPoE、IPv6、DNS 正常后保留；断开或离开本页会超时回滚。','90-second trial active. Verify PPPoE, IPv6 and DNS before keeping. Leaving without confirmation rolls back.'));
     }).catch(function(e){pendingPlan=null;msg(e.message||error(null));}).finally(function(){busy=false;draw();});
    },false,'cbi-button-apply')])]);
  }
  function finish(keep){
   if(!token||busy)return;busy=true;draw();
   return (keep?confirm:rollback)(token).then(function(r){if(!r.ok)throw new Error(error(r));
    token=null;msg(keep?t('已保留配置，请重新读取以查看最新绑定。','Configuration kept; reread to refresh.'):t('已回滚本次试用，请重新读取。','Trial rolled back. Reread to refresh.'));
    binding=null;
   }).catch(function(e){token=null;binding=null;msg(e.message||error(null));}).finally(function(){busy=false;draw();});
  }
  function draw(){
   num.disabled=busy||!!token||!binding||mode.value==='plain';mode.disabled=busy||!!token||!binding;
   dom.content(actions,token?[button(t('验证通过，保留','Verified: keep'),function(){return finish(true);},busy,'cbi-button-apply'),button(t('立即回滚','Roll back now'),function(){return finish(false);},busy)]:
    [button(t('读取当前绑定','Read current binding'),init,busy),button(t('预览变更','Preview changes'),doPreview,busy||!binding),
    pendingPlan&&can?button(t('试用 90 秒…','Trial for 90s…'),start,busy,'cbi-button-positive'):E('span')]);
  }
  function invalidate(){pendingPlan=null;msg(t('请预览当前输入。','Preview the current input.'));draw();}
  mode.addEventListener('change',invalidate);num.addEventListener('input',invalidate);
  dom.content(body,known?button(t('读取当前绑定','Read current binding'),init,false):text(t('机型与 PON 上联尚未确认，无法从向导更改。','The profile/PON uplink is not confirmed.')));
  return root;
 }
});
