'use strict';
'require view';
'require fs';
'require ponwrt.maintenance as m';
const {tr:t,el,button,confirm,card,header,layout,metric,writable,read,compareWrite,success}=m;
const path='/etc/crontabs/root';
return view.extend({
 async load(){try{return{raw:await read(path,'')};}catch(error){return{error};}},
 render(d){
  let raw=d.raw??'';const editor=el('textarea',{class:'pg-maint-code',rows:20,'aria-label':t('计划任务内容','Scheduled task contents'),readonly:!writable()||!!d.error||null},raw);
  const stats=el('div',{class:'pg-maint-metrics'}),note=el('p',{role:'status',class:'pg-muted'});
  const update=()=>stats.replaceChildren(metric(t('非注释行','Non-comment lines'),d.error?'—':String(editor.value.split('\n').filter(x=>x.trim()&&!x.trimStart().startsWith('#')).length)));
  editor.addEventListener('input',update);update();
  const save=button(t('保存并重载','Save and reload cron'),()=>confirm(t('保存计划任务','Save scheduled tasks'),t('此文件中的任务将以 root 执行。保存后会重载 cron。','Tasks in this file run as root. Cron will reload after saving.'),async()=>{
   const next=editor.value.replace(/\r\n/g,'\n');if(next.length>65536||next.includes('\x00'))throw new Error(t('文件过长或包含 NUL。','File too large or contains NUL.'));
   const final=next&&!next.endsWith('\n')?next+'\n':next;
   await compareWrite(path,raw,final,384);raw=final;editor.value=final;
   const res=await fs.exec('/etc/init.d/cron',['reload']);if(res.code!==0){note.textContent=t('文件已保存，但重载失败。','File saved, but reload failed.');throw new Error(res.stderr||'cron reload failed');}
   update();note.textContent=t('已保存并重载任务。','Saved and reloaded.');success(note.textContent);
  }),true,!writable()||!!d.error);
  return layout(header(t('计划任务','Scheduled tasks'),t('编辑系统 crontab，确认后立即重载。已有任务不会被格式化或丢弃。','Edit system crontab and reload after confirmation. Existing entries are preserved.')),
   card(t('任务概览','Task overview'),t('非注释行包含任务及可能的变量声明。','Non-comment lines may include jobs and environment declarations.'),stats),
   card('/etc/crontabs/root',t('标准格式：分钟 小时 日 月 星期 命令。仅添加你理解的命令。','Format: minute hour day month weekday command. Add only commands you understand.'),[d.error?el('p',{},t('读取失败；已禁止保存。','Read failed; saving disabled.')):null,editor,note,save]));
 },handleSave:null,handleSaveApply:null,handleReset:null
});
