// SPDX-License-Identifier: MIT
'use strict';
'require baseclass';
'require rpc';
'require ui';
'require ponwrt.network-page as net';
'require ponwrt.controls as controls';

const tr=net.tr;
const status=rpc.declare({object:'ponwrt.mirror',method:'status',reject:true});
const start=rpc.declare({object:'ponwrt.mirror',method:'start',params:['source','dest','direction','confirm'],reject:true});
const stop=rpc.declare({object:'ponwrt.mirror',method:'stop',reject:true});
const access=rpc.declare({object:'session',method:'access',params:['scope','object','function'],expect:{access:false}});
const directions=[['both',tr('双向','Both')],['ingress',tr('接收','Receive')],['egress',tr('发送','Transmit')]];
const label=v=>directions.find(x=>x[0]===v)?.[1]||'—';
const errors={hardware:tr('此端口组合暂不支持硬件镜像，请更换来源或目标端口。','This port pair does not support hardware mirroring. Choose another source or destination.'),cleanup:tr('镜像尚未完全停止，请再次尝试停止。','Mirroring has not fully stopped. Try stopping again.'),collision:tr('来源端口已有占用的镜像规则，请先检查现有配置。','Existing mirroring rules occupy this source port. Review the configuration first.'),active:tr('已有镜像运行，请先停止。','Stop the current mirroring session first.')};
const explanation=r=>errors[r?.error]||tr('操作未完成，请重新读取状态后重试。','Operation incomplete. Refresh status and try again.')+(r?.error?' ('+r.error+')':'');
async function load(){
 try{
  if(!await access('ubus','ponwrt.mirror','status'))return null;
  const [state,writeStart,writeStop]=await Promise.all([status(),access('ubus','ponwrt.mirror','start').catch(()=>false),access('ubus','ponwrt.mirror','stop').catch(()=>false)]);
  return {state,writeStart,writeStop};
 }catch(e){return null;}
}
function build(initial){
 if(!initial||(initial.state?.supported===false&&initial.state?.active!==true))return null;
 const body=E('div',{class:'pg-switch-mirror-body'}),notice=E('p',{class:'pg-muted','aria-live':'polite',role:'status'}),actions=E('div',{class:'pg-toolbar-row'});
 let state=initial.state,busy=false;
 const source=E('select'),dest=E('select'),direction=E('select',{},directions.map(([v,t])=>E('option',{value:v},t)));
 const fields=E('div',{class:'pg-basic-form pg-switch-mirror-fields'},[controls.field(tr('来源端口','Source port'),source),controls.field(tr('目标端口','Destination port'),dest),controls.field(tr('方向','Direction'),direction)]);
 const btn=(text,fn,kind='secondary')=>controls.button(text,{onClick:fn,kind});
 const ready=()=>state?.ok===true&&state.available===true&&state.active!==true&&initial.writeStart===true&&L.hasViewPermission();
 const canStop=()=>state?.ok===true&&state.active===true&&initial.writeStop===true&&L.hasViewPermission();
 const pairs=()=>Array.isArray(state?.pairs)?state.pairs.filter(p=>typeof p.source==='string'&&typeof p.dest==='string'&&p.source!==p.dest):[];
 function setOptions(node,values,prev){node.replaceChildren(...values.map(x=>E('option',{value:x},x.toUpperCase())));if(values.includes(prev))node.value=prev;}
 function syncDest(){const old=dest.value;setOptions(dest,[...new Set(pairs().filter(x=>x.source===source.value).map(x=>x.dest))],old);controlsState();}
 function controlsState(){source.disabled=dest.disabled=direction.disabled=busy||!ready();startButton.disabled=busy||!ready()||!pairs().some(p=>p.source===source.value&&p.dest===dest.value);stopButton.disabled=busy||!canStop();refreshButton.disabled=busy;stopButton.hidden=state?.active!==true;startButton.hidden=state?.active===true||state?.available!==true;fields.hidden=state?.active===true||state?.available!==true;}
 source.addEventListener('change',syncDest);dest.addEventListener('change',controlsState);
 async function run(fn,success){
  if(busy)return;busy=true;notice.textContent='';controlsState();
  try{const r=await fn();if(r?.ok!==true)notice.textContent=explanation(r);else if(success)notice.textContent=success;state=await status();}
  catch(e){notice.textContent=tr('状态读取失败，请重新读取。','Status unavailable; refresh again.');state={ok:false};}
  finally{busy=false;draw();}
 }
 const refreshButton=btn(tr('刷新镜像状态','Refresh mirror status'),()=>run(status));
 const startButton=btn(tr('启动镜像','Start mirroring'),()=>{
  if(!ready()||busy||!pairs().some(p=>p.source===source.value&&p.dest===dest.value))return;
  const args=[source.value,dest.value,direction.value];
  ui.showModal(tr('启动端口镜像','Start port mirroring'),[E('p',{},tr('镜像将把所选方向的网络帧复制到目标端口。请确认目标已连接你管理的诊断设备。','Frames in the selected direction will be copied to the destination. Confirm it is connected to a diagnostic device you administer.')),
   net.facts([[tr('来源端口','Source port'),args[0].toUpperCase()],[tr('目标端口','Destination port'),args[1].toUpperCase()],[tr('方向','Direction'),label(args[2])]]),
   E('div',{class:'pg-toolbar-row'},[btn(tr('取消','Cancel'),()=>ui.hideModal()),btn(tr('确认启动','Start'),()=>{if(!ready()||busy)return;ui.hideModal();return run(()=>start(...args,'mirror-own-network'),tr('镜像已启动。','Mirroring started.'));},'primary')])]);
 },'primary');
 const stopButton=btn(tr('停止镜像','Stop mirroring'),()=>{if(canStop()&&!busy)return run(stop,tr('镜像已停止。','Mirroring stopped.'));},'danger');
 actions.append(refreshButton,startButton,stopButton);
 function draw(){
  const active=state?.active===true,hw=state?.state==='hardware';
  const statusText=state?.ok!==true?net.badge(tr('待检测','Unknown'),'warn'):active?net.badge(hw?tr('硬件镜像运行中','Hardware mirroring active'):tr('需要检查','Check required'),hw?'ok':'warn'):net.badge(tr('关闭','Off'));
  body.replaceChildren(net.facts([[tr('镜像状态','Mirror status'),statusText],[tr('来源','Source'),state?.source?.toUpperCase()||'—'],[tr('目标','Destination'),state?.dest?.toUpperCase()||'—'],[tr('方向','Direction'),label(state?.direction)]]));
  if(state?.ok!==true)body.append(E('p',{class:'pg-muted'},explanation(state)));
  else if(!state.available&&!active)body.append(E('p',{class:'pg-muted'},tr('本机未检测到可用于镜像的同芯片物理端口。','No supported same-chip physical port pair is available.')));
  const old=source.value;setOptions(source,[...new Set(pairs().map(p=>p.source))],old);syncDest();
 }
 draw();
 return net.section('network',tr('端口镜像','Port mirroring'),tr('默认关闭。用于抓包与网络诊断，复制同一交换芯片上的端口流量，重启后停止。','Off by default. Copy traffic within the same switch for packet capture and diagnostics; stops after reboot.'),[body,fields,notice,actions]);
}
return baseclass.extend({load,build});
