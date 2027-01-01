'use strict';
'require baseclass';
'require dom';
return baseclass.extend({
 render:function(run,btn,field,download,upload,note,original,info){
  var host=E('details',{class:'cbi-section'},[E('summary',{},'高级 · 恢复刷机前保存的旧 BOSA / RI 文件')]);
  var t=E('select',{},[E('option',{value:'pair'},'BOSA + RI（双卷缺失或都需恢复）'),E('option',{value:'bosa'},'仅 BOSA（完整 RI 原件仍需核对）'),E('option',{value:'ri'},'仅 RI（完整 BOSA 原件仍需核对）')]);
  var honest=E('input',{type:'checkbox'}),stage=E('div');
  host.appendChild(E('div',{class:'alert-message warning'},'请使用这台光猫出厂时备份的完整 BOSA、RI，并对照机身铭牌核对身份信息。错误的光学校准可能损坏光模块或导致断网；没有原件时请联系专业维修，重新校准后再接入光纤。'));
  host.appendChild(E('p',{},'适用机型：标准 XG-040G-MD UBI。请通过有线 LAN 管理、准备稳定供电、保存本机原厂备份，拔掉光纤并停用 pon0。'));
  host.appendChild(field('本次范围',t));host.appendChild(field('我确认两份完整原件来自手中这台设备，并保留原始备份及可用恢复手段',honest));
  host.appendChild(btn('进入旧备份人工恢复',async function(){
   if(!honest.checked)throw new Error('请先确认来源与恢复条件。');
   dom.content(stage,[]);var r=await run('legacyStart',['ORIGINAL-RAW-HIGH-RISK',t.value]);
   var direct=E('input',{type:'checkbox'}),rb=E('input',{type:'file'}),bs=E('input',{type:'file'}),ri=E('input',{type:'file'}),model=E('input',{type:'text',autocomplete:'off'}),sn=E('input',{type:'text',autocomplete:'off',spellcheck:'false'}),mac=E('input',{type:'text',autocomplete:'off',spellcheck:'false'}),ack=E('input',{type:'checkbox'}),submit=E('div'),result=E('p',{role:'status'});
   function size(n){return n===-1?'缺失（无旧卷可备份）':n===0?'已存在但为空':n+' 字节';}
   dom.content(stage,[E('p',{},'写前状态：BOSA '+size(r.before_bosa)+'，RI '+size(r.before_ri)+'。请同时保存当前状态记录，以便后续恢复。'),btn('下载旧备份恢复前的完整快照',function(){return download(r.token,'rollback',r.rollback_bytes,'PonWrt-MD-legacy-before.pwb',note,true);}),
    field('重新选回刚刚保存的 .pwb',rb),field('同机原始 BOSA.bin（262144 字节，或 380928 字节且尾部为 FF）',bs),field('同机原始 RI.bin（262144 字节，或 380928 字节且尾部为 FF）',ri),
    E('p',{},'请按机身铭牌填写 PON SN 和板级 MAC；标签缺失时请暂停恢复。'),
    field('标签型号（标准 XG-040G-MD）',model),field('标签 PON SN（含 VSSN，12 字符或 16 个十六进制字符）',sn),field('标签板级 MAC',mac),
    field('请核对本机原件和恢复条件。',ack),
    info.free<6?E('div',{class:'alert-message warning'},[E('p',{},'直接更新需要写入现有动态卷。断电或中断可能损坏原卷，且无法自动回滚；请准备本机原件、写前快照、稳定供电和离线恢复手段，拔掉光纤并停用 pon0。'),field('我另行允许在确实不能原子切换时直接更新原卷，并接受不可自动回滚的风险',direct)]):null,
    btn('核对原件、铭牌及写前快照' ,async function(){
      if(!ack.checked||model.value.trim()!=='XG-040G-MD'||!sn.value.trim()||!mac.value.trim())throw new Error('请从实物铭牌独立填写完整资料并确认。');
      if(!rb.files[0]||rb.files[0].size!==r.rollback_bytes||!bs.files[0]||![262144,380928].includes(bs.files[0].size)||!ri.files[0]||![262144,380928].includes(ri.files[0].size))throw new Error('请先选好写前快照及两份完整的 262144 字节原件。');
      if(!stage._uploaded){var bsrc=await original(bs.files[0]),rsrc=await original(ri.files[0]);await upload(r.token,'verify-rollback',rb.files[0],r.rollback_bytes,note,true);await upload(r.token,'bosa',bsrc,262144,note,true);await upload(r.token,'ri',rsrc,262144,note,true);stage._uploaded=[rb.files[0],bs.files[0],ri.files[0]];}
      if(stage._uploaded[0]!==rb.files[0]||stage._uploaded[1]!==bs.files[0]||stage._uploaded[2]!==ri.files[0])throw new Error('文件已更换，请重新进入高级恢复建立新的会话。');
      var p=await run('legacyPreview',[r.token,model.value.trim(),sn.value.trim(),mac.value.trim(),true,direct.checked]);var phrase=E('input',{type:'text',autocomplete:'off',spellcheck:'false'}),confirm=E('input',{type:'checkbox'}),last=E('input',{type:'checkbox'});
      dom.content(submit,[E('div',{class:'alert-message warning'},'即将更换 '+p.changes+'。来源由用户核对，RI 结构、校验和及铭牌检查（'+p.masked_sn+' / '+p.masked_mac+'）。'+(p.direct?'此处是直接写入，没有备用卷、没有自动回滚。双卷分步更新，中断可能只完成一个。':'写前原卷存在时将保留。')+'恢复前请确保稳定供电，准备离线恢复手段。'),E('p',{},'BOSA SHA-256：'+p.bosa),E('p',{},'RI SHA-256：'+p.ri),E('p',{},'请在两分钟内手动输入：'+p.phrase),field('高风险确认文本',phrase),field('我已断开光纤并做好离线恢复准备，确认只写上述目标',confirm),p.direct?field('再次确认直接写入、原卷可能失效并将通过独立恢复环境处理失败',last):null,btn('确认恢复旧原件并回读',async function(){
       if(!confirm.checked||p.direct&&!last.checked||phrase.value!==p.phrase)throw new Error('请核对恢复范围、确认文本和风险。');var o=await run('legacyCommit',[r.token,phrase.value,true,p.direct&&last.checked]);dom.content(submit,[]);result.textContent=o.changes+(o.direct?' 已直接更新并完整回读。':' 已切换并完整回读。')+'请妥善保存原件和写前备份，维护窗口内重新启动后再确认 PON 注册。';
      })]);
    }),submit,result]);stage._uploaded=false;
  }));host.appendChild(stage);return host;
 }
});
