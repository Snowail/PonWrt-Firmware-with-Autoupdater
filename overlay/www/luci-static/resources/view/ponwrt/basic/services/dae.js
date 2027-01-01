// SPDX-License-Identifier: MIT
'use strict';
'require view';
'require rpc';
'require fs';
'require ui';
'require ponwrt.basic.service as b';
'require ponwrt.dae-guard as guard';

const pathOK=p=>typeof p==='string'&&/^\/etc\/dae\/[A-Za-z0-9_-]+(?:\/[A-Za-z0-9_-]+)*\.dae$/.test(p);
const doonaStatus=rpc.declare({object:'ponwrt.doona',method:'status',expect:{'':{}}});
const doonaChange=method=>rpc.declare({object:'ponwrt.doona',method,params:['accept'],expect:{'':{}}});
const geoStatus=rpc.declare({object:'ponwrt.geodata',method:'status',expect:{'':{}}});
const geoUpdate=rpc.declare({object:'ponwrt.geodata',method:'update',params:['accept'],expect:{'':{}}});
const pkgStatus=rpc.declare({object:'file',method:'exec',params:['command','params'],reject:true});
async function files(current){
 try{const list=await fs.list('/etc/dae');return Array.from(new Set([current,...list.filter(x=>x.type==='file').map(x=>'/etc/dae/'+x.name)].filter(pathOK))).sort();}
 catch(e){return pathOK(current)?[current]:[];}
}
async function version(){
 try{const r=await pkgStatus('/usr/libexec/daeuniverse-pkg',['installed','dae']);if(r?.code!==0)return '—';
 const data=JSON.parse(r.stdout);return Array.isArray(data)?data.find(x=>x.name==='dae')?.version||'—':'—';}catch(e){return '—';}
}
async function validate(path){
 if(!pathOK(path))b.fail('从 /etc/dae 中选择要运行的 .dae 配置文件。');
 if(!await guard.check(path))throw new Error('SmartDNS bypass required');
 const r=await fs.exec('/usr/bin/dae',['validate','-c',path]);
 if(!r||r.code!==0)b.fail('DAE 配置验证未通过，请切换专业模式检查实际配置和日志。');
}
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 async load(){const [cfg,service,honk,ver,honkCfg,doona,geo]=await Promise.all([b.config('dae'),b.status('dae'),b.status('honk'),version(),b.config('honk'),doonaStatus().catch(()=>null),geoStatus().catch(()=>null)]);const row=b.named(cfg,'config','dae');return {cfg,row,service,honk,ver,honkCfg,doona,geo,files:await files(row?.config_file||'/etc/dae/config.dae')};},
 render(d){
 const {cfg,row,service,honk,ver,honkCfg,doona,geo}=d;const write=b.W()&&!!row;
 const current=row?.config_file||'/etc/dae/config.dae';
 const chosen=b.choose(d.files.map(p=>[p,p.split('/').pop()]),current);
 const autostart=b.toggle('开机时自动启动',b.yes(row?.enabled));
 const known=doona?.ok===true&&typeof doona.running==='boolean';
 const running=known?doona.running:service?.running;
 const busy=geo?.job?.state==='running'||doona?.job?.state==='running';
 const observed=typeof running==='boolean'?{running}:null;
 const action=b.button(running?'停止 DAE':'启动 DAE',()=>b.confirm(running?'停止 DAE？':'启动 DAE？',running?'代理连接可能中断。':'先验证当前配置，再启动服务。开机自启选项保持不变。',async()=>{
  await b.clean();const result=await doonaChange(running?'service_stop':'service_start')(true);
  if(!result?.ok)b.fail(({smartdns:'请先在专业模式添加 SmartDNS 直连规则。',peer:'Honk 正在运行或已开启自启。',iptv:'请先停用运营商 IPTV 专线。',validate:'配置验证未通过，请检查专业模式。',stale:'配置已改变，请重新读取。'})[result?.error]||'服务操作未成功，请重新读取状态。');b.reload();
 },running?'停止 DAE':'启动 DAE'),true,write&&known&&!busy&&(running||doona.guard_ok&&!doona.peer_conflict));
 const repair=doona?.stock&&!running?b.button('更新旧版示例',()=>b.confirm('更新旧版示例？','只替换未经修改的旧版出厂示例，并保留备份。',async()=>{await b.clean();const r=await doonaChange('repair')(true);if(!r?.ok)b.fail('未能更新示例，请进入专业模式检查配置。');b.reload();}),false,write):null;
 const databaseDate=kind=>{const g=geo?.[kind];if(!g)return {date:'—',source:null};const date=typeof g.date==='string'&&/^\d{4}-\d{2}-\d{2}T/.test(g.date)?g.date.slice(0,10):Number.isFinite(g.date)&&g.date>0?new Date(g.date*1000).toLocaleDateString('zh-CN'):'—';return {date,source:g.source==='MetaCubeX'?'MetaCubeX':g.source==='custom'?'自定义':null};};
 const ipDate=databaseDate('geoip'),siteDate=databaseDate('geosite');
 const dateValue=g=>E('div',{class:'pg-dae-date-value'},[E('strong',{},g.date),g.source?E('small',{},g.source):null]);
 const geoDates=ipDate.source==='MetaCubeX'&&siteDate.source==='MetaCubeX'&&ipDate.date!=='—'&&ipDate.date===siteDate.date?
  [['GeoIP / GeoSite 更新日期',dateValue(ipDate)]]:[['GeoIP 更新日期',dateValue(ipDate)],['GeoSite 更新日期',dateValue(siteDate)]];
 const updateDatabase=b.button('更新 GeoIP / GeoSite',()=>b.confirm('更新地理数据库？','下载并校验 MetaCubeX 同版数据库。若 DAE 正在运行，成功后自动重启，代理可能短暂中断；重启失败将回滚。',async()=>{
  await b.clean();const result=await geoUpdate(true);if(!result?.ok)b.fail(result?.error==='custom'?'当前使用自定义数据库，请保留并手动管理。':result?.error==='busy'?'已有更新正在处理。':'无法开始数据库更新，请重新读取。');
  b.notice('正在下载并验证地理数据库…');const end=Date.now()+600000;
  while(Date.now()<end){await new Promise(r=>setTimeout(r,2500));const now=await geoStatus().catch(()=>null);if(now?.job?.id!==result.id)continue;
   if(now.job.state==='running')continue;
   if(now.job.state==='done'||now.job.state==='unchanged'){b.notice(now.job.state==='done'?(now.job.restarted===true?'GeoIP 与 GeoSite 已更新，DAE 已重新启动。':'GeoIP 与 GeoSite 已更新。'):'两份数据库均已是最新版本。');b.reload();return;}
   b.fail(({download:'下载未完成，请检查网络后重试。',checksum:'数据库校验失败，请稍后重试。',release:'暂时无法读取上游版本，请稍后重试。',validate:'当前 DAE 配置未通过新数据库验证，旧数据库已保留。',custom:'当前使用自定义数据库。',stale:'配置发生变化，请重新读取。',storage:'存储空间或权限异常。',service:'DAE 重启失败，已恢复旧数据库与服务。',rollback:'自动恢复未完成，请检查 DAE 服务与系统日志。'})[now.job.error]||'更新未完成，旧数据库已保留。');
  }b.fail('更新仍在处理，请稍后重新读取状态。');
 },'更新数据库'),false,write&&geo?.ok===true&&geo?.geoip?.updatable===true&&geo?.geosite?.updatable===true&&!busy);
 const statusContent=[b.facts([['当前状态',b.statusPill(observed)],['引擎版本',ver],...geoDates]),known&&!running&&!doona.guard_ok?b.textNote(doona.stock?'检测到旧版出厂示例，需要更新。':'在专业模式配置 routing，首条规则应为 pname(smartdns) -> must_direct。'):null,doona?.peer_conflict?b.textNote('请先停用 Honk 及其自启。'):null,b.actions(action,repair,updateDatabase)];
 const save=b.button('保存并应用',()=>{if(!row||!pathOK(chosen.value))b.fail('请选择已有配置文件');
  const file=chosen.value,enabled=autostart.input.checked;
  return b.confirm('确认保存并应用','保存配置文件选择和开机启动设置。',async()=>{
   await b.clean();const now=await doonaStatus();if(!now?.ok||typeof now.running!=='boolean')b.fail('当前进程状态不可用');
   if(now.running&&file!==current)b.fail('请先停止 DAE，再更换配置文件。');
   if(file!==current&&!enabled)await validate(file);
   if(enabled){if(now.iptv_conflict)b.fail('请先停用运营商 IPTV 专线。');if(now.peer_conflict)b.fail('请在专业模式检查 Honk 服务并调整启动设置。');await validate(file);}
   await b.applyConfig('dae',cfg,[{op:'set',sid:'config',values:{config_file:file,enabled:enabled?'1':'0'}}]);
  },'保存并应用');
 },true,write&&d.files.length>0&&known&&!busy);
 const check=b.button('验证当前配置',async()=>{await validate(current);b.notice('配置检查通过，点击启动服务即可运行。');},false,write&&pathOK(current));
 const panelActions=[];
 if(doona?.installed){
  if(doona.ready&&doona.url==='https://router.lan:9528/ui/')panelActions.push(b.button('打开 Doona',()=>{window.open(doona.url,'_blank','noopener,noreferrer');},true));
  if(doona.configured)panelActions.push(b.button('查看登录令牌',()=>b.confirm('查看本机专用令牌','请妥善保管访问密钥，在自己的设备上使用。',async()=>{
   const r=await doonaChange('token')(true);if(!r.ok||!(/^[0-9a-f]{64}$/.test(r.token)))b.fail('无法读取本机令牌。');
   const n=E('input',{type:'password',readonly:true,value:r.token,autocomplete:'off',spellcheck:false});
   ui.showModal('Doona 登录令牌',[E('p',{},'复制访问密钥到 Doona 登录页，并妥善保管。'),n,E('div',{class:'pg-toolbar-row'},[b.button('复制令牌',async()=>{await navigator.clipboard.writeText(n.value);b.notice('已复制本机令牌。');}),b.button('关闭',ui.hideModal)])]);
  }),false,write));

 }
 const panelKnown=known&&typeof doona.panel_running==='boolean'&&typeof doona.autostart==='boolean';
 const panelError=r=>b.fail(({https:'请先启用管理 HTTPS。',custom:'高级选项可在专业模式管理。',port_in_use:'面板端口已被占用。',dae_off:'请先启动 DAE。',rollback:'自动恢复未完成，请检查 DAE 和日志。',service:'服务操作失败，请重新读取。'})[r?.error]||'未能更改 Doona 设置，请重新读取。');
 const panelOperation=async method=>{
  await b.clean();const r=await doonaChange(method)(true);if(!r?.ok)panelError(r);
  if(!r.id){b.reload();return;}
  b.notice('正在调整管理面板…');const end=Date.now()+180000;
  while(Date.now()<end){await new Promise(r=>setTimeout(r,1000));const now=await doonaStatus().catch(()=>null);if(now?.job?.id!==r.id||now.job.state==='running')continue;if(now.job.state==='done'){b.reload();return;}panelError(now.job);}
  b.fail('面板操作仍在处理，请重新读取状态。');
 };
 const provisionMessage=!doona?.configured?'首次配置面板时，若 DAE 正在运行需要重启，代理可能短暂中断。':'使用管理 HTTPS 与本机专用令牌。';
 const autoDoona=doona?.installed?b.switchAction('自动启动 Doona 管理面板',doona.autostart,next=>b.confirm(next?'启用自动启动 Doona？':'停用自动启动 Doona？',next?provisionMessage:'仅更改开机启动选项，当前面板保持原状态。',async()=>{
  await panelOperation(next?'auto_enable':'auto_disable');
 },next?'启用':'停用'),write&&panelKnown&&!busy&&(doona.autostart||doona.supported&&doona.https)):null;
 if(doona?.installed)panelActions.unshift(b.button(doona.panel_running?'停止 Doona':'启动 Doona',()=>b.confirm(doona.panel_running?'停止 Doona？':'启动 Doona？',doona.panel_running?'关闭管理面板，保留 DAE 服务和开机启动选项。':provisionMessage,async()=>{
  await panelOperation(doona.panel_running?'runtime_stop':'runtime_start');
 },doona.panel_running?'停止 Doona':'启动 Doona'),true,write&&panelKnown&&!busy&&(doona.panel_running||running&&doona.supported&&doona.https)));
 const panel=doona?.installed?E('div',{class:'pg-dae-panel-section'},[E('h3',{},'Doona 管理面板'),b.facts([['面板',b.pill(doona.ready?'已就绪':doona.panel_running?'正在等待 DAE / HTTPS':'未运行',doona.ready?'live':doona.panel_running?'warn':'off')],['原生配置写入','停用']]),!doona.https?b.textNote('请先启用管理 HTTPS。'):!doona.supported?b.textNote('完整规则可在专业模式管理面板编辑。'):!running?b.textNote('启动 DAE 后可打开面板。'):null,b.actions(...panelActions)]):E('div',{class:'pg-dae-panel-section'},[E('h3',{},'Doona 管理面板'),b.textNote('未读取到面板状态，请重新读取。')]);
 const layout=b.layout('DAE 透明代理','管理服务、配置与本地面板。',[b.card('服务状态',null,[...statusContent,panel]),
  E('div',{class:'pg-dae-settings-column'},[b.card('常用设置',null,[b.field('配置文件',chosen,'在专业模式编辑节点、订阅、路由和日志。'),autostart.node,autoDoona,b.actions(check,save)]),
  b.card('配置说明',null,[b.row('专业配置','节点、订阅与路由规则',[],{icon:'terminal'}),b.row('运行诊断','日志、地理数据与完整配置文件',[],{icon:'log'}),b.textNote('请切换专业模式编辑并验证配置。')])])],
  [b.button('重新读取',b.reload)]);
 layout.classList.add('pg-dae-page');Array.from(layout.querySelector('.pg-basic-service-grid').children).forEach(n=>n.style.setProperty('--pg-basic-span',6));
 return layout;
 }
});
