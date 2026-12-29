'use strict';
'require baseclass';
'require rpc';
'require fs';
'require poll';
'require ponwrt.maintenance as m';
const {tr:t,el,button,card,header,layout,metric}=m;
const log=rpc.declare({object:'log',method:'read',params:['lines','stream','oneshot'],reject:true});
const facilities=['kern','user','mail','daemon','auth','syslog','lpr','news','uucp','cron','authpriv','ftp','ntp','security','console','clock','local0','local1','local2','local3','local4','local5','local6','local7'];
const severity=['emerg','alert','crit','err','warning','notice','info','debug'];
async function retrieve(kernel){
 if(!kernel){
  const v=await log(1000,false,true); if(!Array.isArray(v?.log))throw new Error(t('系统日志读取失败。','System log unavailable.'));
  return v.log.map(x=>{const p=Number(x.priority),date=new Date(x.time),message=String(x.msg??'');return {priority:Number.isFinite(p)?p%8:-1,facility:facilities[Math.floor(p/8)]||'unknown',time:Number.isFinite(+date)?+date:null,body:message};});
 }
 const raw=await fs.exec_direct('/bin/dmesg',['-r']);if(typeof raw!=='string')throw new Error(t('内核日志读取失败。','Kernel log unavailable.'));
 let previous=-1,ptime=null;
 return raw.slice(-1024*1024).trimEnd().split('\n').filter(Boolean).slice(-3000).map(line=>{
   const v=line.match(/^<([0-9]+)>\s*(?:\[\s*([0-9.]+)\]\s*)?(.*)$/);
   if(v){previous=Number(v[1])%8;ptime=v[2]==null?ptime:Number(v[2]);return{priority:previous,facility:'kern',time:ptime,body:v[3]};}
   return {priority:previous,facility:'kern',time:ptime,body:line};
 });
}
return baseclass.extend({
  load(kernel){return retrieve(kernel).then(rows=>({rows})).catch(error=>({error}));},
  render(kernel,d){
   let rows=d.rows??[],busy=false,paused=false,mounted=false;
   const q=el('input',{type:'search','aria-label':t('筛选文字','Filter text'),placeholder:t('输入文字','Text filter')});
   const select=(label,values)=>el('select',{'aria-label':label},...values.map(([k,v])=>el('option',{value:k},v)));
   const sev=select(t('级别','Severity'),[['',t('所有级别','All levels')],...severity.map((v,i)=>[i,v])]);
   const fac=select(t('来源','Facility'),[['',t('全部来源','All facilities')],...facilities.map(v=>[v,v])]);
   const inputDate=type=>el('input',{type,'aria-label':type==='number'?t('启动秒数','Seconds after boot'):t('日志日期','Log date'),step:kernel?'0.001':null});
   const from=inputDate(kernel?'number':'datetime-local'),to=inputDate(kernel?'number':'datetime-local');
   const inverse=el('input',{type:'checkbox'}),desc=el('input',{type:'checkbox'});
   const label=(n,c)=>el('label',{},c,n);
   const pre=el('pre',{class:'pg-maint-log',tabindex:'0'}),stats=el('div',{class:'pg-maint-metrics'}),note=el('p',{role:'status',class:'pg-muted'});
   const pause=button(t('暂停刷新','Pause refresh'),()=>{paused=!paused;pause.textContent=paused?t('继续刷新','Resume refresh'):t('暂停刷新','Pause refresh');if(!paused)refresh();});
   function draw(){
    const str=q.value.toLowerCase(),a=from.value===''?null:kernel?Number(from.value):new Date(from.value).valueOf(),b=to.value===''?null:kernel?Number(to.value):new Date(to.value).valueOf();
    const shown=rows.filter(x=>{let match=(!str||x.body.toLowerCase().includes(str))&&(sev.value===''||x.priority===Number(sev.value))&&(kernel||fac.value===''||x.facility===fac.value)&&(a==null||x.time!=null&&x.time>=a)&&(b==null||x.time!=null&&x.time<=b);return inverse.checked?!match:match;});
    if(desc.checked)shown.reverse();
    stats.replaceChildren(metric(t('最新日志条目','Recent records'),d.error?'—':String(rows.length)),metric(t('筛选结果','Matches'),d.error?'—':String(shown.length)));
    pre.textContent=shown.map(x=>(x.time==null?'—':kernel?'['+x.time.toFixed(3)+']':new Date(x.time).toLocaleString())+' '+x.facility+'.'+(severity[x.priority]||'unknown')+' '+x.body).join('\n');
    note.textContent=d.error?t('读取失败。','Read failed.'):t('最近取样：','Last sample: ')+new Date().toLocaleTimeString();
   }
   async function refresh(){if(busy)return;busy=true;try{rows=await retrieve(kernel);d.error=null;}catch(e){rows=[];d.error=e;}finally{busy=false;draw();}}
   for(const a of [q,sev,fac,inverse,desc,from,to])a.addEventListener('input',draw);
   const root=layout(header(kernel?t('内核日志','Kernel log'):t('系统日志','System log'),kernel?t('查看本机内核环形缓冲区中的近期消息。','Recent messages from the local kernel ring buffer.'):t('查看本机 logd 环形缓冲区中的最新 1,000 条；不会访问外部服务。','The latest 1,000 records of the local logd ring buffer; no external service is queried.')),
    card(t('日志概览','Log overview'),'',stats),
    card(t('事件列表','Events'),kernel?t('启动后的秒数可用于过滤内核消息。','Filter by time in seconds after boot.'):t('按本地时间、日志来源和级别筛选。','Filter by local time, facility and severity.'),[
     el('div',{class:'pg-maint-controls'},q,sev,kernel?null:fac,label(t('反转筛选','Invert filters'),inverse),label(t('最新在前','Newest first'),desc)),
     el('div',{class:'pg-maint-controls'},el('label',{},t('起始','From'),from),el('label',{},t('结束','To'),to)),
     el('div',{class:'pg-maint-controls'},button(t('刷新','Refresh'),refresh),pause,note),pre]));
   draw();const tick=()=>{if(!root.isConnected){if(mounted)poll.remove(tick);return;}mounted=true;if(!paused&&!document.hidden&&!busy)return refresh();};poll.add(tick,10);return root;
  }
});
