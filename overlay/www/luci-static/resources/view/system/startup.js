'use strict';
'require view';
'require rpc';
'require ponwrt.maintenance as m';
const {tr:t,el,button,confirm,card,header,layout,table,metric,writable,read,compareWrite,success}=m;
const callList=rpc.declare({object:'rc',method:'list',reject:true});
const callInit=rpc.declare({object:'rc',method:'init',params:['name','action'],reject:true});
const path='/etc/rc.local';
const protectedNames=/^(?:network|firewall|uhttpd|dropbear|rpcd|ubus|system|boot|done|sysfixtime|urandom_seed|ponwrt[-_].*)$/;
return view.extend({
 async load(){return Promise.all([callList().then(list=>({list})).catch(error=>({error})),read(path,'').then(raw=>({raw})).catch(error=>({error}))]);},
 render(d){
  const [runtime,local]=d;let data=runtime.list??{},raw=local.raw??'';
  const list=el('div',{}),metrics=el('div',{class:'pg-maint-metrics'}),filter=el('input',{type:'search','aria-label':t('筛选服务','Filter services'),placeholder:t('服务名称','Service name')});
  const note=el('p',{class:'pg-muted',role:'status'}),write=writable();
  async function reload(){try{data=await callList();runtime.error=null;}catch(e){data={};runtime.error=e;}draw();}
  function action(name,op){if(!write||protectedNames.test(name))return;return confirm(t('确认服务操作','Confirm service action'),name+' · '+op+' / '+t('此操作可能中断该服务。','This can interrupt the service.'),async()=>{
    const fresh=await callList();if(!Object.hasOwn(fresh,name)||!Object.hasOwn(data,name)||protectedNames.test(name))throw new Error(t('服务已变化。','Service changed.'));
    const res=await callInit(name,op);if(res?.result!=null&&res.result!==0&&res.result!==false)throw new Error(t('命令未成功。','Command returned an error.'));
    await reload();});}
  function draw(){
   const all=Object.entries(data||{}).filter(([k,v])=>/^[a-zA-Z0-9_.+-]+$/.test(k)&&Number.isFinite(Number(v?.start))&&Number(v.start)<100).sort((a,b)=>Number(a[1].start)-Number(b[1].start)||a[0].localeCompare(b[0]));
   metrics.replaceChildren(metric(t('启动项','Services'),runtime.error?'—':String(all.length)),metric(t('开机启用','Enabled on boot'),runtime.error?'—':String(all.filter(v=>!!v[1].enabled).length)));
   const cell=(l,c)=>el('td',{'data-label':l},c);
   list.replaceChildren(table([t('顺序','Priority'),t('服务','Service'),t('开机启动','On boot'),t('操作','Action')],all.filter(([n])=>n.toLowerCase().includes(filter.value.toLowerCase())).map(([n,v])=>{
    const allow=write&&!protectedNames.test(n);
    return el('tr',{},cell(t('顺序','Priority'),String(v.start)),cell(t('服务','Service'),n),cell(t('开机启动','On boot'),v.enabled?t('已启用','Enabled'):t('已禁用','Disabled')),
       cell('',allow?el('div',{class:'pg-maint-controls'},...[[v.enabled?'Disable':'Enable',v.enabled?'disable':'enable'],['Start','start'],['Restart','restart'],['Reload','reload'],['Stop','stop']].map(([label,op])=>button(_(label),()=>action(n,op)))):t('只读 / 系统保护','Read-only / system protected')));
   })));
   note.textContent=runtime.error?t('服务列表读取失败。','Services unavailable.'):t('开机启用状态不代表服务当前正在运行。','Boot enablement does not imply current running state.');
  }
  filter.addEventListener('input',draw);const editor=el('textarea',{class:'pg-maint-code',rows:15,'aria-label':'/etc/rc.local',readonly:!write||!!local.error||null},raw);
  const save=button(t('保存开机脚本','Save startup script'),()=>confirm(t('保存脚本','Save script'),t('这些命令会在启动时以 root 执行，仅保存你理解的内容。','These commands run as root during boot. Only save commands you understand.'),async()=>{
   const next=editor.value;if(next.length>65536)throw new Error(t('脚本过长。','Script exceeds 64 KiB.'));
   await compareWrite(path,raw,next,493);raw=next;success(t('脚本已保存。','Script saved.'));
  }),true,!write||!!local.error);
  draw();return layout(header(t('启动与服务','Startup & services'),t('查看开机启动项并独立管理非关键服务。','Inspect boot services and manage non-critical services independently.')),
   card(t('启动概览','Startup overview'),'',metrics),
   card(t('系统服务','System services'),'',[el('div',{class:'pg-maint-controls'},filter,button(t('刷新','Refresh'),reload)),note,list]),
   card(t('自定义开机任务','Local startup script'),t('高级：/etc/rc.local 原始内容，保留用户已有脚本。读取失败不会覆盖文件。','Advanced: raw /etc/rc.local content. Read failure never overwrites the file.'),[editor,save]));
 },handleSave:null,handleSaveApply:null,handleReset:null
});
