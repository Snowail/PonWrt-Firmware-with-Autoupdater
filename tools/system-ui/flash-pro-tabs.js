// Insert Graphite-only tabs for the native advanced operations. Keep all
// event-bound nodes in the same JSONMap; preserve every original save/export.
const zh = /^zh/i.test(document.documentElement.lang || '');
const label = (z,e) => zh ? z : _(e);
const sections = Array.from(node.querySelectorAll(':scope > .cbi-section'));
const config = sections.find(s=>s !== firstSection && s.querySelector('[data-name="editlist"]'));
if (!firstSection || !config) throw new Error('Missing native maintenance sections');
const mtd = firstSection.querySelector('[data-name="mtdselect"]')?.closest('.pg-basic-flash-task');
const boardOps = E('div',{'class':'pg-basic-flash-actions pg-board-maintenance'});
const uboot = ponwrtUbootCard(pgBasic);
boardOps.append(uboot.node);
if (mtd) {
  const original = mtd.closest('.cbi-value');
  boardOps.append(pgBasic.card(pgBasic.taskTitle('box',label('保存 MTD 分区','Save MTD partition')),
    label('选择闪存分区并将原始内容下载到电脑。','Select a flash partition to download its raw contents.'),original));
  const title=mtd.querySelector(':scope > h3,:scope > legend');
  if(title)title.remove();
  const desc=mtd.querySelector(':scope > .cbi-section-descr');
  if(desc)desc.remove();
  mtd.classList.add('pg-mtd-inline');
}
const configPanel=pgBasic.card(pgBasic.taskTitle('settings',label('保留文件配置','Preserved files')),
  label('管理升级时额外保留的文件及目录；/etc/config 中已修改的配置默认保留。','Manage extra files and directories retained during upgrades; modified /etc/config files are preserved by default.'),config);
const configTitle=config.querySelector(':scope > h3,:scope > legend');
if(configTitle)configTitle.remove();
const configDescr=config.querySelector(':scope > .cbi-section-descr');
if(configDescr)configDescr.remove();
node.append(configPanel,boardOps);
const tabs=E('div',{'class':'pg-maint-tabs','role':'tablist','aria-label':label('备份与更新','Backup & update')});
const common=[box,firstSection];
const panels=[common,[configPanel],[boardOps]];
const names=[label('备份与更新','Backup & update'),label('保留文件配置','Preserved files'),label('U-Boot 引导程序','U-Boot bootloader')];
let buttons=[];
function choose(active,focus=false){
  pgMaintTab=active;
  panels.forEach((group,i)=>group.forEach(p=>{p.hidden=i!==active;}));
  buttons.forEach((btn,i)=>{
    btn.setAttribute('aria-selected',String(i===active));
    btn.tabIndex=i===active?0:-1;
  });
  if(focus)buttons[active].focus();
  if(active===2)uboot.refresh();
}
buttons=names.map((name,i)=>E('button',{type:'button',role:'tab','aria-selected':String(i===0),
  click:()=>choose(i),keydown:e=>{
    const next=e.key==='ArrowRight'?(i+1)%3:e.key==='ArrowLeft'?(i+2)%3:e.key==='Home'?0:e.key==='End'?2:-1;
    if(next>=0){e.preventDefault();choose(next,true);}
  }},name));
for(let i=0;i<panels.length;i++){
  const panel=E('div',{role:'tabpanel',id:'pg-maint-panel-'+i,'aria-labelledby':'pg-maint-tab-'+i});
  buttons[i].id='pg-maint-tab-'+i;
  buttons[i].setAttribute('aria-controls',panel.id);
  node.insertBefore(panel,panels[i][0]);
  panel.append(...panels[i]);
  panels[i]=[panel];
}
tabs.append(...buttons);node.insertBefore(tabs,panels[0][0]);choose(pgMaintTab);
