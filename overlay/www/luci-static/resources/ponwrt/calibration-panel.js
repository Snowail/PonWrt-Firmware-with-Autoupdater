'use strict';
'require baseclass';
'require ui';
'require rpc';
'require dom';
'require ponwrt.calibration-legacy as legacy';

var specs={ modelBackup:['ack'],modelStart:['ack'],modelDownload:['token','which','offset'],modelChunk:['token','which','offset','hex'],modelPreview:['token','model','serial','mac','confirmed','direct'],modelCommit:['token','phrase','confirmed','direct'], legacyStart:['ack','target'],legacyDownload:['token','offset'],legacyChunk:['token','which','offset','hex'],legacyPreview:['token','model','serial','mac','confirmed','direct'],legacyCommit:['token','phrase','confirmed','direct'], status:[], backup:['ack'], register:['ack'], start:['target'], download:['token','which','offset'], chunk:['token','which','offset','hex'], preview:['token'], commit:['token','phrase','confirmed'] };
var access=rpc.declare({object:"session",method:"access",params:["scope","object","function"],expect:{access:false}});
var calls={}; Object.keys(specs).forEach(function(k){ calls[k]=rpc.declare({object:'ponwrt.calibration',method:k,params:specs[k],expect:{'':{}}}); });
var explain={
 direct_interrupted:'恢复写入或回读失败，分区可能已部分更新。请保持光纤断开，保存离机快照，并使用本机对应的 U-Boot 恢复环境。',unexpected_tail:'动态卷含额外数据，请完整备份并使用对应机型的独立恢复环境。',direct_confirm:'没有足够暂存空间。仅可在高级恢复中明确接受直接写入的额外风险。',
 full_pair:'必须提交成对的本机完整 BOSA、RI 原件，两者各 262144 字节且不可互换。',
 bosa_format:'BOSA 的光学校准区已擦除，或文件识别为其他格式。',label:'铭牌字段格式不正确，请按机身原样核对。',label_mismatch:'铭牌与 RI 不匹配，请核对本机备份。',live_identity_differs:'当前有效 RI 与原件身份不同；拒绝跨设备迁移。',
 ri_integrity:'RI 的 VSSN 副本或双记录校验未通过，不能作为本机原件登记。',unsupported:'此机型或变体没有经过验证的写入映射。',layout:'板型、镜像与分区布局不匹配。',readonly:'UBI 未就绪或正在只读运行。',volume_layout:'卷类型或几何参数与预期不同。',volume_length:'卷长度不符合该机型。',volume_unhealthy:'原卷损坏、未完成更新或长度不足。请保持现状，转到该机型的离线恢复流程。',not_enrolled:'请先登记本机正常工作时的原件指纹，再进行恢复。',not_verified_online:'登记要求当前光路注册成功、业务可用且驱动已加载光模块校准。',enrollment_mismatch:'当前内容与已登记指纹不同，拒绝替换原始登记。',companion:'另一个分区与原始整卷指纹不匹配，本机原件归属核验未通过。请核对原件与伴随分区。',already_original:'当前数据与登记原件一致，直接保留即可。',wrong_original:'所选文件与已登记的本机完整原件不匹配。',needs_recovery:'没有足够的空闲擦除块，或已存在暂存/保留卷。停止操作，请维护者核查后再继续。',pon_online:'请通过有线 LAN 管理，拔掉光纤并停用 pon0 后继续。',stale:'当前分区在预检后发生变化；本次恢复已阻止。',rollback_mismatch:'所选文件与刚下载的写前备份不匹配，请重新选择。',verify_backup:'先下载写前备份，再重新选取该文件进行逐字节核验。',confirm:'确认文本不匹配或已过期。',expired:'会话过期或已被新的操作替换，请重新开始。',busy:'其他板卡数据操作正在执行，请稍后再试。',readback:'连续两次读取内容不一致。',postcheck:'切换后的回读或保留卷校验失败。不要继续操作或拔电，请使用已保存的写前备份进行维护。',ubi_operation:'存储操作未成功。不要重复提交；请先重新查看卷状态。',stage_readback:'备用卷回读校验失败，原目标未主动替换。',device_node:'设备节点与本机布局不符。',factory_data:'原数据未通过完整性/基本格式检查。',unsafe_file:'本地临时文件或登记文件类型、权限不符合要求。'
};
function msg(e){return explain[e]||('操作未完成：'+(e||'无法读取结果')+'。');}
function invoke(k,args){return calls[k].apply(null,args||[]).then(function(r){if(!r.ok){var e=new Error(msg(r.error));e.code=r.error;throw e;}return r;});}
function decode(h){if(typeof h!=='string'||!/^([0-9a-f]{2})+$/.test(h))throw new Error('备份传输格式错误。');var a=new Uint8Array(h.length/2);for(var i=0;i<a.length;i++)a[i]=parseInt(h.slice(i*2,i*2+2),16);return a;}
function encode(a){var s='';for(var i=0;i<a.length;i++)s+=('0'+a[i].toString(16)).slice(-2);return s;}
async function original(file){
 if(!file||![262144,380928].includes(file.size))throw new Error('原件必须为 262144 字节，或结尾仅有 FF 擦除填充的 380928 字节整动态卷。');
 if(file.size===262144)return file;
 var tail=new Uint8Array(await file.slice(262144).arrayBuffer());if(tail.some(function(v){return v!==255;}))throw new Error('整卷末尾包含其他数据，请保留完整备份并使用独立恢复环境。');
 return file.slice(0,262144);
}
function field(title,input){return E('label',{class:'cbi-value'},[E('span',{class:'cbi-value-title'},title),E('span',{class:'cbi-value-field'},[input])]);}
var assessments={
 online:'光路已注册，校准已加载。保留现有数据即可继续。',
 plausible:'两份数据基本格式检查通过；建议保留现有数据并检查光纤状态。',
 missing:'检测到至少一个校准/身份卷缺失。正常上网前可能需要本机原件恢复。',
 empty:'检测到至少一个校准/身份卷为空白。仅能使用明确属于本机的完整原始备份恢复。',
 'read-error':'至少一个分区读取或校验失败，请保存现状并准备本机原件进行维修。',
 unverified:'已检测到校准数据，建议先保存备份，再检查光纤注册状态。',
 quarantine:'检测到上次恢复中断。请保持光纤断开，保存备份并通过独立恢复环境处理。'
};
return baseclass.extend({
 load:function(){
  // The editing permission of the setup route is NOT calibration permission.
  // Every writable RPC must be available to show the privileged workflows.
  return Promise.all([calls.status().catch(function(){return{ok:false,error:'status'};}),
   Promise.all(Object.keys(specs).filter(function(k){return k!=='status';}).map(function(k){return access('ubus','ponwrt.calibration',k).catch(function(){return false;});})).then(function(values){return values.every(function(v){return v===true;});})]).then(function(values){
    var info=values[0]||{ok:false,error:'status'};info.canWrite=values[1]===true;return info;
   });
 },
 render:function(info,opts){
  opts=opts||{};info=info||{ok:false,error:'status'};
  var wizard=opts.wizard===true,active=false,blocked=false,writeAllowed=function(){return !blocked&&info.canWrite===true&&L.hasViewPermission()===true;};
  var p=E('div',{class:'cbi-map ponwrt-calibration-panel',style:'overflow-wrap:anywhere','aria-busy':'false'},[E(wizard?'h3':'h2',{},wizard?'检查原始校准与身份数据':'校准与身份恢复'),E('p',{class:'cbi-map-descr'},info.ok&&!info.generic?'BOSA 保存光模块的校准数据，RI 保存出厂身份。上网正常时保留原件。':'不同机型使用不同的校准与身份分区，请保存本机完整原件。')]);
  function notify(name,value){if(typeof opts[name]==='function')try{opts[name](value);}catch(e){/* An embedding observer must never replay a write or break the lock. */}}
  function run(k,args){
   if(!writeAllowed())return Promise.reject(new Error('当前会话没有校准备份或写入权限。'));
   return invoke(k,args).then(function(r){
    if(k==='commit'||k==='legacyCommit'||k==='modelCommit')notify('onResult',{kind:'restored',direct:r.direct===true,target:r.changes||r.target});
    if(k==='preview'||k==='legacyPreview'||k==='modelPreview')notify('onResult',{kind:'backup-verified',target:r.changes||r.target});
    return r;
   }).catch(function(e){
    if((k==='commit'||k==='legacyCommit'||k==='modelCommit')&&(!e.code||['direct_interrupted','ubi_operation','postcheck','stage_readback'].includes(e.code))){
     blocked=true;
     p.appendChild(E('div',{class:'alert-message danger','role':'alert'},'恢复过程已暂停。请保持光纤断开并保存离机快照，使用对应机型的独立恢复环境。'));
     notify('onResult',{kind:'write-failed',error:e.code||'transport'});
    }
    throw e;
   });
  }
  function btn(label,fn){return E('button',{type:'button','class':'btn cbi-button',click:function(){
   if(active||!writeAllowed())return;
   active=true;p.setAttribute('aria-busy','true');
   var locked=Array.from(p.querySelectorAll('button,input,select,textarea')).map(function(el){var old=el.disabled;el.disabled=true;return[el,old];});
   notify('onBusy',true);
   Promise.resolve().then(fn).catch(function(e){ui.addNotification(null,E('p',{},e.message),'danger');}).finally(function(){
    locked.forEach(function(a){a[0].disabled=blocked||a[1];});if(blocked)Array.from(p.querySelectorAll('button,input,select,textarea')).forEach(function(el){el.disabled=true;});active=false;p.setAttribute('aria-busy','false');notify('onBusy',false);
   });
  }},label);}
async function download(token,which,total,name,note,manual){
 var parts=[],off=0;while(off<total){var r=await run(manual?'legacyDownload':'download',manual?[token,off]:[token,which,off]);var a=decode(r.hex);if(a.length!==Math.min(8192,total-off)||r.bytes!==total)throw new Error('备份长度变化，已中止。');parts.push(a);off+=a.length;note.textContent='读取备份 '+Math.round(off/total*100)+'%';}
 var u=URL.createObjectURL(new Blob(parts,{type:'application/octet-stream'}));var el=document.createElement('a');el.href=u;el.download=name;document.body.appendChild(el);el.click();el.remove();window.setTimeout(function(){URL.revokeObjectURL(u);},60000);note.textContent='请在电脑上确认文件已经保存。';notify('onResult',{kind:'backup-offered',name:name});
}
async function upload(token,which,file,size,note,manual){
 if(!file||file.size!==size)throw new Error('请选择规定长度的文件（'+size+' 字节）。');
 var raw=new Uint8Array(await file.arrayBuffer());for(var off=0;off<raw.length;off+=8192){await run(manual?'legacyChunk':'chunk',[token,which,off,encode(raw.subarray(off,off+8192))]);note.textContent='核验 '+Math.round(Math.min(raw.length,off+8192)/size*100)+'%';}
}
  if(!info.ok){p.appendChild(E('div',{class:'alert-message warning'},msg(info.error)));p.appendChild(E('p',{},(wizard?'请保留原厂数据。此向导无法直接恢复本机校准；可以先配置网络，再按本机恢复流程核对光路注册。':'核对预览信息。')+'请核对机身型号与闪存布局，保存本机原厂 NAND、分区备份与卷清单，再参照对应机型的恢复指南。'));return p;}
  if(wizard&&info.migration_verified===true&&info.profile==='nokia_xg-040g-md-ubi'&&info.format_valid===true&&!info.quarantine){
   p.appendChild(E('div',{class:'alert-message success',role:'status'},[
    E('strong',{},'已通过刷机助手恢复'),
    E('p',{},'校准和身份数据已核对，可以继续检查光路。')
   ]));
  }
  if(info.generic){
   const vols=Array.isArray(info.volumes)?info.volumes:[];
   const state=v=>v.bytes<0?'缺失':!v.healthy?'读取状态异常':v.bytes===0?'空卷':v.bytes+' 字节';
   const name=v=>v.name==='factory'?'factory · 原厂综合数据':v.name==='bosa'?'bosa · 光学校准':'ri · 设备身份';
   p.appendChild(E('div',{class:'cbi-section'},[E('h3',{},info.model+(info.variant?' · '+info.variant:'')),
    E('p',{},info.storage==='mtd'?'原厂 MTD 分区布局（仅备份）':'UBI 校准存储 · '+(info.ready?'光路已注册':'等待光路注册')),
    ...vols.map(v=>E('p',{},name(v)+' · '+v.kind+' · '+state(v))),
    info.quarantine?E('div',{class:'alert-message warning'},'上次恢复留下旧卷或中断标记；先核对离机备份与现有卷。'):null]));
   if(!writeAllowed()||!vols.length)return p;
   const note=E('p',{role:'status'});
   async function getModel(t,k,total,filename){
    const parts=[];
    for(let off=0;off<total;off+=8192){
     const r=await run('modelDownload',[t,k,off]),a=decode(r.hex);
     if(a.length!==Math.min(8192,total-off)||r.bytes!==total)throw Error('备份长度变化。');
     parts.push(a);note.textContent='读取 '+Math.round((off+a.length)*100/total)+'%';
    }
    const url=URL.createObjectURL(new Blob(parts,{type:'application/octet-stream'})),el=document.createElement('a');
    el.href=url;el.download=filename;document.body.appendChild(el);el.click();el.remove();window.setTimeout(()=>URL.revokeObjectURL(url),60000);
    notify('onResult',{kind:'backup-offered',name:filename});
   }
   async function putModel(token,kind,file,n){
    if(!file||file.size!==n)throw Error('请选择完整的 '+n+' 字节文件。');
    const data=new Uint8Array(await file.arrayBuffer());
    for(let off=0;off<data.length;off+=8192){await run('modelChunk',[token,kind,off,encode(data.subarray(off,off+8192))]);note.textContent='核验 '+Math.round(Math.min(off+8192,n)*100/n)+'%';}
   }
   async function normalize(file,v){
    if(!file||![v.size,v.cap].includes(file.size))throw Error(name(v)+' 请选择 '+v.size+' 字节原件或完整卷。');
    if(file.size===v.size)return file;
    const tail=new Uint8Array(await file.slice(v.size).arrayBuffer());
    if(tail.some(x=>x!==255))throw Error(name(v)+' 的额外卷空间包含非擦除数据，请保留完整原件并使用独立维修环境。');
    return file.slice(0,v.size);
   }
   const downloads=E('div'),backup=E('section',{class:'cbi-section'},[E('h3',{},'保存本机原始分区'),
    E('p',{},'保存完整快照或各原始分区文件到电脑。包含本机校准、身份等私有数据。'),
    btn('读取并生成备份',async()=>{
     const r=await run('modelBackup',['EXPORT-MY-PRIVATE-BACKUP']);
     dom.content(downloads,[btn('下载完整快照',()=>getModel(r.token,'rollback',r.rollback_bytes,'PonWrt-'+info.profile+'.pwb')),
      ...vols.filter(v=>r.before[v.name]>=0).map(v=>btn('下载 '+v.name+'.bin',()=>getModel(r.token,v.name,r.before[v.name],v.name+'.bin')))]);
    }),downloads,note]);
   p.appendChild(backup);
   if(!info.restoreAllowed){
    p.appendChild(E('p',{},info.storage==='mtd'?'该机型使用原厂 raw NAND 布局，可下载备份；恢复请使用对应机型的独立恢复环境。':'请先处理只读状态、暂存卷或中断标记，再进行恢复。'));return p;
   }
   const host=E('details',{class:'cbi-section'},[E('summary',{},'高级 · 恢复本机完整校准原件')]);
   const sourceAck=E('input',{type:'checkbox'}),stage=E('div');
   host.appendChild(E('p',{},'准备独立恢复环境、稳定供电和本机原件；物理拔掉光纤并停用 pon0。完整卷中的校准、身份、无线等数据均来自这台设备。'));
   host.appendChild(field('我确认所选文件来自手中这台光猫，并保留原始备份',sourceAck));
   host.appendChild(btn('开始高级恢复',async()=>{
    if(!sourceAck.checked)throw Error('请先核对原件来源。');
    const r=await run('modelStart',['ORIGINAL-MODEL-HIGH-RISK']);
    const rb=E('input',{type:'file'}),files=vols.map(v=>E('input',{type:'file'})),profile=E('input',{type:'text',autocomplete:'off'}),sn=E('input',{type:'text',autocomplete:'off'}),mac=E('input',{type:'text',autocomplete:'off'}),ack=E('input',{type:'checkbox'}),dir=E('input',{type:'checkbox'}),submit=E('div');
    let uploaded=false;
    dom.content(stage,[btn('下载写前完整快照',()=>getModel(r.token,'rollback',r.rollback_bytes,'PonWrt-'+info.profile+'-before.pwb')),
     field('重新选回刚下载的快照',rb),...vols.map((v,i)=>field(name(v)+' 完整原件（'+v.size+' 字节）',files[i])),
     E('p',{},'确认实体型号与界面一致后输入机型标识：'+info.profile+'。独立抄录机身 PON SN 和板级/PON MAC（按原厂标签），不要用文件或网页显示的值代替。'),
     field('机型标识',profile),field('机身 PON SN',sn),field('机身 MAC',mac),field('实体标签已核对，所有原件来自本机',ack),
     field('若无足够暂存空间，允许直接更新健康的现有动态卷（断电可能损坏原卷）',dir),
     btn('核验快照、原件及铭牌',async()=>{
      if(!ack.checked||profile.value.trim()!==info.profile||!sn.value.trim()||!mac.value.trim())throw Error('请核对实体标签、机型及来源。');
      if(!uploaded){
       const originals=await Promise.all(vols.map((v,i)=>normalize(files[i].files[0],v)));
       await putModel(r.token,'verify-rollback',rb.files[0],r.rollback_bytes);
       for(let i=0;i<vols.length;i++)await putModel(r.token,'source-'+vols[i].name,originals[i],vols[i].size);
       uploaded=[rb.files[0],...files.map(f=>f.files[0])];
      }
      if(uploaded[0]!==rb.files[0]||files.some((f,i)=>uploaded[i+1]!==f.files[0]))throw Error('文件已更换，请重新开始高级恢复。');
      const x=await run('modelPreview',[r.token,profile.value.trim(),sn.value.trim(),mac.value.trim(),true,dir.checked]);
      const phrase=E('input',{type:'text',autocomplete:'off'}),finalAck=E('input',{type:'checkbox'}),directAck=E('input',{type:'checkbox'});
      dom.content(submit,[E('div',{class:'alert-message warning'},'恢复 '+x.changes+'。'+(x.mode==='direct'?'直接写入原卷，没有自动回滚。':'先写备用卷并验证，再切换，原卷保留。')+' 请保持光纤隔离和稳定供电。'),
       E('p',{},'两分钟内输入：'+x.phrase),field('恢复确认文本',phrase),field('已断开光纤，并确认恢复本机原件',finalAck),
       x.mode==='direct'?field('再次确认直接更新及不可自动回滚风险',directAck):null,
       btn('确认恢复并完整回读',async()=>{
        if(!finalAck.checked||phrase.value!==x.phrase||x.mode==='direct'&&!directAck.checked)throw Error('请核对确认文本和恢复方式。');
        const o=await run('modelCommit',[r.token,phrase.value,true,x.mode==='direct'&&directAck.checked]);
        dom.content(submit,[E('p',{},o.changes+' 恢复完成，已通过完整回读。请在维护窗口重启后检查光路。')]);
       })]);
     }),submit]);
   }));host.appendChild(stage);p.appendChild(host);return p;
  }
  if(info.assessment)p.appendChild(E('div',{class:'alert-message '+(info.ready?'notice':'warning'),'role':'status'},assessments[info.assessment]||assessments.unverified));
  var states={missing:'缺失',empty:'空白','read-error':'读取异常','unknown-tail':'尾部需核对',present:'可读取'};
  var coreState='BOSA 光模块校准：'+(states[info.bosa_state]||(info.bosa?'存在':'缺失'))+'；RI 设备身份：'+(states[info.ri_state]||(info.ri?'存在':'缺失'));
  var detail=info.profile+' · '+(info.enrolled?'本机已登记':'尚未登记')+' · BOSA '+(info.bosa_type||'—')+' · RI '+(info.ri_type||'—')+' · UBI 未分配擦除块 '+(info.free==null?'—':info.free)+'（区别于 /overlay 文件系统空间）';
  var stat=E('p',{},wizard?coreState:coreState+' · '+detail);
  if(info.ready&&!info.format_valid&&info.assessment==='online')p.appendChild(E('p',{class:'alert-message warning'},'光路已注册，当前整卷格式待核对。请保留原样备份和现有数据。'));
  p.appendChild(stat);
  if(wizard){
   p.appendChild(E('details',{class:'cbi-section ponwrt-calibration-metadata'},[E('summary',{},'查看校准检测细节'),E('p',{},detail)]));
   p.appendChild(E('p',{},'将本机备份保存到自己的电脑，妥善保管。'));
  }else{
   p.appendChild(E('p',{},'普通恢复使用已登记原件。初装用户如持有本机完整 BOSA/RI 和机身铭牌，可使用下方高级手动恢复。请通过可信有线 LAN 或 HTTPS 操作，妥善保管设备身份备份。'));
   if(info.free<3)p.appendChild(E('div',{class:'alert-message warning'},'UBI 暂存空间不足。请先导出备份；健康动态卷可在高级恢复中选择直接写入。'));
  }
  if(info.direct_pending)p.appendChild(E('div',{class:'alert-message warning'},'存在上一次直接写入的中断标记。不要连接光纤、重复提交或清除标记。保留离机快照，使用经核对的独立 U-Boot 恢复环境。'));
  if(info.quarantine)p.appendChild(E('div',{class:'alert-message warning'},'检测到暂存/保留卷：停止重复写入，保留离机备份并请维护者复核。'));
  if(!writeAllowed()){p.appendChild(E('p',{},'当前会话为只读权限。'));return p;}
  var rawNote=E('p',{role:'status'});
  var rawBox=E('section',{class:'cbi-section'},[E('h3',{},'完整卷备份'),E('p',{},wizard?'将当前分区完整备份到电脑。':'完整导出本机双卷（每个动态卷 380928 字节）。'),btn('导出当前完整双卷快照',async function(){var r=await run('backup',['EXPORT-MY-PRIVATE-BACKUP']);await download(r.token,'rollback',r.bytes,'PonWrt-MD-current.pwb',rawNote);}),rawNote]);
  var regBox=E('section' ,{class:'cbi-section'},[E('h3',{},wizard?'保存本机的两个原件（推荐）':'1 · 通网正常时：登记并导出原件'),E('p',{},'确认本机正在使用有效的原厂数据后，登记两个整卷指纹。请下载并妥善保存两份原件。')]);
  var regExtra=E('div'),note=E('p',{'role':'status','aria-live':'polite'});
  regBox.appendChild(btn(info.enrolled?'重新校验并导出原件':'确认是本机正常原件并登记',async function(){
   var r=await run('register',['MY-OWN-ONLINE-ONU']);info.enrolled=true;stat.textContent=coreState+' · 本机已登记';
   dom.content(regExtra,[E('p',{},'BOSA SHA-256：'+r.bosa),btn('下载 BOSA.bin',function(){return download(r.token,'bosa',r.size,'BOSA.bin',note);}),E('p',{},'RI SHA-256：'+r.ri),btn('下载 RI.bin',function(){return download(r.token,'ri',r.size,'RI.bin',note);})]);
  }));regBox.appendChild(regExtra);
  var sel=E('select',{},[E('option',{value:'bosa'},'BOSA · 光模块校准'),E('option',{value:'ri'},'RI · 出厂身份')]);
  var work=E('div');var rec=E('section',{class:'cbi-section'},[E('h3',{},'2 · 仅在故障恢复时使用'),E('p',{},'每次恢复一个卷，请核对本机登记和另一完整卷。适用标准 Nokia XG-040G-MD UBI；请准备本地有线管理、稳定供电和离机备份。'),field('待恢复分区',sel)]);
  rec.appendChild(btn('预检本机与当前分区',async function(){
   dom.content(work,[]);var r=await run('start',[sel.value]);var backup=E('input',{type:'file'}),source=E('input',{type:'file'}),att=E('div'),result=E('p',{'role':'status'});var oldName='PonWrt-'+r.profile+'-'+r.target+'-before.pwb';
   dom.content(work,[E('p',{},'本次目标：'+r.target+'，原件 SHA-256：'+r.expected),btn('下载写前备份',function(){return download(r.token,'rollback',r.rollback_bytes,oldName,note);}),field('重新选回刚保存的 .pwb 写前备份',backup),field('选择本机原始 '+r.target+'.bin（262144 字节，或 380928 字节且尾部为 FF）',source),btn('核验两份文件并预览',async function(){
     if(!backup.files[0]||backup.files[0].size!==r.rollback_bytes||!source.files[0]||![262144,380928].includes(source.files[0].size))throw new Error('请先选择正确长度的两份文件。');
     if(!att._sent){var normalized=await original(source.files[0]);await upload(r.token,'verify-rollback',backup.files[0],r.rollback_bytes,note);await upload(r.token,'source',normalized,262144,note);att._sent=[backup.files[0],source.files[0]];}
     if(att._sent[0]!==backup.files[0]||att._sent[1]!==source.files[0])throw new Error('文件已更换。请重新预检，建立新的会话。');
     var v=await run('preview',[r.token]);var phrase=E('input',{type:'text',autocomplete:'off',spellcheck:'false'});var ack=E('input',{type:'checkbox'});
     dom.content(att,[E('div',{class:'alert-message warning'},'即将写入独立备用卷，完整校验后切换，原卷保留。请准备稳定电源、离机备份和可用恢复手段。'),E('p',{},'请在两分钟内手动输入：'+v.phrase),field('确认文本',phrase),field('我已保管离机备份，确认本机、分区、可靠供电，并接受短时断网风险',ack),btn('确认写入并回读',async function(){
       if(!ack.checked||phrase.value!==v.phrase)throw new Error('请核对确认文本及风险提示。');
       var d=await run('commit',[r.token,phrase.value,true]);dom.content(att,[]);result.textContent=d.target+' 已完成切换和完整回读。请保存备份，安排重启后检查光路。';
     })]);
   }),att,result]);
  }));rec.appendChild(work);
  var old=legacy.render(run,btn,field,download,upload,note,original,info);old.classList.add('ponwrt-calibration-legacy');
  if(!wizard){p.appendChild(rawBox);p.appendChild(regBox);p.appendChild(rec);p.appendChild(old);p.appendChild(note);return p;}
  // The ordinary wizard asks a concrete question before revealing the exact
  // same guarded restore controls. Nothing choosing an answer writes flash.
  var guidance=E('p',{role:'status','aria-live':'polite'}),choices=E('div',{class:'cbi-section'}),decision=null;
  var downState=E('p',{role:'status','aria-live':'polite'});
  function setDown(r){downState.textContent=r.offline===true?'pon0 已停用，请拔掉光纤后继续。':'当前未检测到 pon0 已安全停用；不要尝试最终写入。';}
  setDown(info);
  var prepBox=E('section',{class:'cbi-section'},[E('h4',{},'恢复前准备'),
   info.free<3?E('div',{class:'alert-message warning'},'暂存空间不足；健康动态卷可选择高级直接恢复。请先备份并确认断电风险。'):null,E('p',{},'请通过有线 LAN 管理、拔掉光纤并准备稳定供电与离线恢复手段。以下 SSH 命令可临时停用 pon0；完成后回到本页面。'),E('code',{},'ip link set dev pon0 down'),downState,
   btn('重新检查 pon0 是否已停用',async function(){var r=await invoke('status',[]);setDown(r);})]);
  var keep=E('input',{type:'radio',name:'ponwrt-calibration-choice',value:'keep'}),restore=E('input',{type:'radio',name:'ponwrt-calibration-choice',value:'restore'}),none=E('input',{type:'radio',name:'ponwrt-calibration-choice',value:'no-original'});
  if(info.quarantine){restore.disabled=true;}
  function show(el,visible){el.hidden=!visible;el.style.display=visible?'':'none';}
  function choose(k,manual){
   if(active||k==='restore'&&info.quarantine)return;
   decision=k;keep.checked=k==='keep';restore.checked=k==='restore';none.checked=k==='no-original';
   show(rawBox,k!=='restore');show(prepBox,k==='restore'&&!info.quarantine);
   show(regBox,k==='keep'&&info.ready===true&&info.format_valid===true&&!info.quarantine);
   show(rec,k==='restore'&&info.enrolled===true&&info.free>=3&&!info.quarantine);
   show(old,k==='restore'&&!info.quarantine);
   if(k==='restore'&&!info.quarantine)old.open=true;
   guidance.textContent=k==='keep'?'保留现有校准，建议先将备份保存至电脑。':
    k==='restore'?'下载并核验写前快照，再选择本机成对原件。核对预览并确认后开始恢复。':
    k==='no-original'?(info.ready||info.assessment==='plausible'?'没有旧备份时，建议保留当前数据并先保存完整卷快照。可以继续下一步，必要时请维护人员核对。':'有本机刷机前的完整 NAND 备份时，可按机型提取校准与身份分区；原厂备份丢失时，请联系厂商或运营商恢复身份并进行专业光学校准。完成修复后再连接光纤。'):
    '请选择当前校准状态。';
   if(manual)notify('onResult',{kind:'decision',decision:decision});
  }
  [[keep,'保留现有校准，不需要恢复'],[restore,'我有这台光猫的原始 BOSA 和 RI，需要恢复'],[none,'没有原件或不确定来源，暂不写入']].forEach(function(item){
   var input=item[0];input.addEventListener('change',function(){if(input.checked)choose(input.value,true);});
   choices.appendChild(E('label',{class:'cbi-value'},[input,' ',item[1]]));
  });
  p.appendChild(E('section',{class:'cbi-section'},[E('h3',{},'你现在的情况是哪一种？'),choices,guidance]));
  p.appendChild(rawBox);p.appendChild(regBox);p.appendChild(prepBox);p.appendChild(rec);p.appendChild(old);p.appendChild(note);
  choose(info.ready===true||info.assessment==='plausible'?'keep':info.quarantine?'no-original':null,false);
  return p;
 }
});
