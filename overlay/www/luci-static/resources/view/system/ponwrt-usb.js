'use strict';
'require view';
'require rpc';
'require poll';
'require ui';

const status = rpc.declare({object:'ponwrt.local',method:'usb_status',expect:{'':{}}});
const draft = rpc.declare({object:'ponwrt.local',method:'draft',params:['device','proto','apn'],expect:{'':{}}});
function link(path, desc) { return E('a',{class:'btn',href:L.url(path)},desc); }
function transport(m) {
    const map={ipheth:'iPhone USB / Apple ipheth',rndis_host:'Android / RNDIS',cdc_ncm:'USB NCM',cdc_ether:'USB ECM'};
    return map[m.driver] || m.proto.toUpperCase();
}
function rows(items) {
    return items.length ? E('ul',{},items.map(x=>E('li',{},String(x)))) : E('p',{},'未检测到设备');
}
return view.extend({
    handleSave:null,handleSaveApply:null,handleReset:null,
    load:status,
    render(data) {
        let current=data,modems=[];
        const select=E('select',{class:'cbi-input-select'}),apn=E('input',{class:'cbi-input-text',type:'text',maxlength:'100',placeholder:'APN'});
        const button=E('button',{class:'btn cbi-button-action',click:ui.createHandlerFn(this,()=>{
            const m=modems[Number(select.value)];if(!m||current.draft||!L.hasViewPermission())return;
            return draft(m.device,m.proto,m.proto==='dhcp'?'':apn.value.trim()).then(res=>{
                ui.addNotification(null,E('p',{},res.message||'操作失败'),res.ok?'info':'danger');
                if(res.ok) button.disabled=true;
            });
        })},'保存禁用的备用接口');
        function sync(){const m=modems[Number(select.value)];select.disabled=!L.hasViewPermission()||!modems.length;apn.disabled=!L.hasViewPermission()||!m||m.proto==='dhcp';}
        select.addEventListener('change',sync);
        const block=(title,contents)=>E('section',{class:'cbi-section'},[E('h3',{},title)].concat(contents));
        const phones=E('details',{class:'pg-guidance'},[E('summary',{},'手机接入说明（Android / iPhone）'),
            E('p',{},'Android：解锁手机，通过数据线连接，打开设置 → 热点和网络共享 → USB 网络共享。RNDIS/NCM/ECM 识别后选择 DHCP，无需 APN。'),
            E('p',{},'iPhone：解锁，打开设置 → 个人热点 → 允许其他人加入，使用数据线连接。首次连接自动配对，在手机上选择「信任」并完成密码验证。界面会自动更新配对和 USB 网络状态；配对记录留在本机。')]);
        const devices=E('div',{}),peripheral=E('div',{}),allUsb=E('div',{}),printer=E('div',{});
        const count=E('strong',{}),draftState=E('p',{}),serial=E('p',{});
        const draftForm=E('div',{class:'cbi-value'},[E('label',{class:'cbi-value-title'},'备用接口'),E('div',{class:'cbi-value-field'},[E('div',{class:'pg-toolbar-row'},[select,apn,button]),E('div',{class:'cbi-value-description'},'创建停用的备用接口，之后在专业模式配置并启用。')])]);
        const labels={detecting:'正在识别，请解锁手机',waiting_trust:'等待信任：请在手机选择信任并输入手机密码',unlock:'等待解锁 iPhone',trusted:'已配对，开启热点后检查 USB 链路',denied:'已拒绝信任；重新插拔后可重试',timeout:'等待超时；解锁后重新插拔',error:'配对不可用，请检查工具和数据线'};
        function update(next) {
            current=next||{};const list=Array.isArray(current.modems)?current.modems:[];
            const pairs=(Array.isArray(current.iphone_pairs)?current.iphone_pairs:[]).filter(x=>typeof x?.path==='string'&&/^\d+-\d+(?:\.\d+)*$/.test(x.path)&&labels[x.phase]);
            const matched=new Set();
            const connection=x=>x.device+(x.carrier==='up'?' · 链路已上':x.carrier==='down'?' · 链路未上':' · 已识别')+(x.available?'':'（缺少协议支持）');
            const deviceRows=pairs.map(x=>{
                const links=list.filter(m=>m.driver==='ipheth'&&m.usb_path===x.path);
                links.forEach(m=>matched.add(m));
                return 'iPhone / iPad · USB '+x.path+' · '+(x.phase==='trusted'&&links.length?'已配对':labels[x.phase])+' · '+(links.length?links.map(connection).join('、'):'等待 USB 网络接口');
            });
            deviceRows.push(...list.filter(x=>!matched.has(x)).map(x=>connection(x)+' · '+transport(x)));
            count.textContent=deviceRows.length?deviceRows.length+' 个网络设备':'暂未识别网络设备';
            devices.replaceChildren(rows(deviceRows));
            const old=modems[Number(select.value)]?.device;
            const before=modems.map(x=>x.device+'|'+x.proto+'|'+x.driver).join(',');
            modems=list.filter(m=>m.available);
            if(before!==modems.map(x=>x.device+'|'+x.proto+'|'+x.driver).join(',')||!select.options.length){
                select.replaceChildren(...modems.map((m,i)=>E('option',{value:String(i)},m.device+' · '+transport(m))));
                const i=modems.findIndex(x=>x.device===old);if(i>=0)select.value=String(i);
            }
            draftForm.hidden=!modems.length;button.disabled=!modems.length||!!current.draft||!L.hasViewPermission();
            draftState.textContent=current.draft?'备用接口已存在，请编辑现有接口。':'';draftState.hidden=!current.draft;sync();
            const usb=current.usb||[],label=x=>x.path+' · '+x.id+' '+(x.product||'');
            peripheral.replaceChildren(rows(usb.filter(x=>!/root hub|host controller/i.test(x.product||'')).map(label)));
            allUsb.replaceChildren(rows(usb.map(label)));serial.textContent='串口：'+((current.serial||[]).join(', ')||'无');
            printer.replaceChildren(E('p',{},(current.printers||[]).length?'已检测到 USB 打印机':'未检测到打印机'),rows(current.printers||[]));
        }
        const page=E('div',{class:'cbi-map'},[
            E('h2',{},'4G / 5G 与手机共享'),
            E('p',{},'连接手机或 USB 移动上网卡，识别后创建独立备用接口。'),
            block('移动网络',[E('div',{class:'pg-toolbar-row'},[count,E('button',{class:'btn',click:()=>location.reload()},'重新检测')]),devices,phones,draftForm,draftState,link('admin/network/network','打开接口高级设置'),
            E('details',{class:'pg-guidance'},[E('summary',{},'运营商、SIM 与备用线路说明'),E('p',{},'QMI/MBIM 使用实际控制节点，ECM/RNDIS 通过 DHCP。SIM PIN、APN 用户名密码、IPv6/双栈及备用线路 metric 等使用原生接口配置。验证连接及防火墙后再显式启用。')])]),
            block('USB 外设',[peripheral,E('details',{class:'pg-guidance'},[E('summary',{},'设备与驱动明细'),allUsb,serial,E('p',{},'请检查 USB 支持、供电、数据线与网卡驱动。')])]),
            block('打印机与存储',[printer,E('div',{class:'pg-toolbar-row'},[link('admin/system/usb/printer','打印机共享设置'),link('admin/system/usb/mounts','磁盘与挂载点')])])
        ]);
        update(data);
        let mounted=false;const refresh=()=>{if(!page.isConnected){if(mounted)poll.remove(refresh);return Promise.resolve();}mounted=true;return status().then(update).catch(()=>{});};
        poll.add(refresh,5);return page;
    }
});
