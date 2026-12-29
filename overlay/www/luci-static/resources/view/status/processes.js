'use strict';
'require view';
'require rpc';
'require fs';
'require poll';
'require ponwrt.maintenance as m';
const {tr:t,el,button,confirm,card,header,layout,table,metric,writable,display,failure}=m;
const list=rpc.declare({object:'luci',method:'getProcessList',reject:true});
const get=async()=>{let p=await list();if(!Array.isArray(p?.result))throw new Error(t('进程列表不可读。','Process list unavailable.'));return p.result;};
const number=v=>parseFloat(v);
const critical=/^(?:\[|\/sbin\/|\/usr\/sbin\/(?:dropbear|uhttpd)|(?:init|procd|ubusd|rpcd|netifd|uhttpd|dropbear|watchdog)(?:\s|$))/;
function maySignal(p){return Number.isInteger(Number(p.PID))&&Number(p.PID)>1&&!critical.test(String(p.COMMAND||'').trim())&&writable();}
return view.extend({
 async load(){try{return{list:await get()};}catch(e){return{error:e};}},
 render(d){
  let data=d.list??[],pause=false,busy=false,mounted=false,offset=0;
  const status=el('p',{role:'status',class:'pg-muted'}),query=el('input',{type:'search',placeholder:t('PID、用户或命令','PID, owner, or command'),'aria-label':t('筛选进程','Filter processes')});
  const sort=el('select',{'aria-label':t('排序','Sort')},...[[t('CPU 占用','CPU usage'),'%CPU'],[t('内存占用','Memory usage'),'%MEM'],['PID','PID']].map(v=>el('option',{value:v[1]},v[0])));
  const results=el('div',{}),stats=el('div',{class:'pg-maint-metrics'}),pageInfo=el('span',{class:'pg-muted'});
  const prev=button(t('上一页','Previous'),()=>{offset-=30;draw();}),next=button(t('下一页','Next'),()=>{offset+=30;draw();});
  const stop=button(t('暂停刷新','Pause'),()=>{pause=!pause;stop.textContent=pause?t('继续刷新','Resume'):t('暂停刷新','Pause');stop.setAttribute('aria-pressed',String(pause));if(!pause)refresh();});
  function signal(p,s){
   if(!maySignal(p))return;
   return confirm(t('发送进程信号','Send process signal'),t('仅对已选择 PID 发送 '+s+'，可能中断服务。管理与系统关键进程已保护。','Send '+s+' only to this PID; it may interrupt service. Critical management/system processes are protected.')+' PID='+p.PID,async()=>{
    const actual=(await get()).find(x=>Number(x.PID)===Number(p.PID));
    if(!actual||!maySignal(actual)||actual.COMMAND!==p.COMMAND||actual.USER!==p.USER)throw new Error(t('进程已变化。','The selected process changed.'));
    const r=await fs.exec('/bin/kill',['-'+s,String(Number(p.PID))]);if(r.code!==0)throw new Error(r.stderr||'kill exited '+r.code);
    await refresh();
   });
  }
  function draw(){
   const q=query.value.trim().toLowerCase();
   const selected=data.filter(p=>!q||[p.PID,p.USER,p.COMMAND].some(v=>String(v).toLowerCase().includes(q))).sort((a,b)=>sort.value==='PID'?Number(a.PID)-Number(b.PID):(number(b[sort.value])||0)-(number(a[sort.value])||0));
   offset=Math.max(0,Math.min(offset,Math.floor(Math.max(0,selected.length-1)/30)*30));
   stats.replaceChildren(metric(t('进程','Processes'),d.error?'—':String(data.length)),metric(t('筛选结果','Matches'),d.error?'—':String(selected.length)));
   const cell=(label,v)=>el('td',{'data-label':label},v);
   results.replaceChildren(table(['PID',t('用户','Owner'),t('命令','Command'),'CPU %','RAM %',t('操作','Action')],selected.slice(offset,offset+30).map(p=>el('tr',{},
    cell('PID',display(p.PID)),cell(t('用户','Owner'),display(p.USER)),cell(t('命令','Command'),el('code',{},display(p.COMMAND))),
    cell('CPU %',display(p['%CPU'])),cell('RAM %',display(p['%MEM'])),
    cell('',maySignal(p)?el('div',{class:'pg-maint-controls'},button('HUP',()=>signal(p,1)),button('TERM',()=>signal(p,15)),button('KILL',()=>signal(p,9))):t('只读 / 受保护','Read-only / protected'))))));
   pageInfo.textContent=selected.length?(offset+1)+'–'+Math.min(offset+30,selected.length)+' / '+selected.length:'0';
   prev.disabled=offset===0;next.disabled=offset+30>=selected.length;
   if(d.error)status.textContent=t('读取失败。','Read failed.');else status.textContent=t('最新取样：','Last sampled: ')+new Date().toLocaleTimeString();
  }
  async function refresh(){if(busy)return;busy=true;try{data=await get();d.error=null;}catch(e){d.error=e;data=[];}finally{busy=false;draw();}}
  query.addEventListener('input',()=>{offset=0;draw();});sort.addEventListener('change',()=>{offset=0;draw();});
  const root=layout(header(t('运行中进程','Running processes'),t('只读查看进程；显式确认后才能发送信号。PID 1 和关键服务不可操作。','Inspect active processes; signals require explicit confirmation. PID 1 and critical services are protected.')),
   card(t('进程概览','Process overview'),'',stats),
   card(t('进程列表','Process list'),t('每 10 秒取样，隐藏页面时暂停。','Samples every 10 seconds; hidden tabs suspend polling.'),
    [el('div',{class:'pg-maint-controls'},query,sort,stop,button(t('刷新','Refresh'),refresh)),status,results,el('div',{class:'pg-maint-controls'},prev,pageInfo,next)]));
  draw();const tick=()=>{if(!root.isConnected){if(mounted)poll.remove(tick);return;}mounted=true;if(!pause&&!document.hidden&&!busy)return refresh();};poll.add(tick,10);return root;
 },handleSave:null,handleSaveApply:null,handleReset:null
});
