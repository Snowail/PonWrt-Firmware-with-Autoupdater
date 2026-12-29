'use strict';
'require view';
'require rpc';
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
        const modems=(data.modems||[]).filter(m=>m.available);
        const select=E('select',{class:'cbi-input-select'}, modems.map((m,i)=>E('option',{value:String(i)},m.device+' · '+transport(m))));
        const apn=E('input',{class:'cbi-input-text',type:'text',maxlength:'100',placeholder:'APN'});
        const button=E('button',{class:'btn cbi-button-action',disabled:modems.length && !data.draft && L.hasViewPermission()?null:'disabled',click:ui.createHandlerFn(this,()=>{
            const m=modems[Number(select.value)]; if(!m)return;
            return draft(m.device,m.proto,m.proto==='dhcp'?'':apn.value.trim()).then(res=>{
                ui.addNotification(null,E('p',{},res.message||'操作失败'),res.ok?'info':'danger');
                if(res.ok) button.disabled=true;
            });
        })},'保存禁用的备用接口');
        function update() { const m=modems[Number(select.value)]; apn.disabled=!m||m.proto==='dhcp'; }
        select.addEventListener('change',update); update();
        const block=(title,contents)=>E('section',{class:'cbi-section'},[E('h3',{},title)].concat(contents));
        const phones=E('details',{class:'pg-guidance'},[E('summary',{},'手机接入说明（Android / iPhone）'),
            E('p',{},'Android：解锁手机，通过数据线连接，打开设置 → 热点和网络共享 → USB 网络共享。RNDIS/NCM/ECM 识别后选择 DHCP，无需 APN。'),
            E('p',{},'iPhone：解锁，打开设置 → 个人热点 → 允许其他人加入，使用数据线连接。出现「信任此电脑？」（Trust This Computer?）时，仅信任自己的光猫。'),
            E('p',{},'iPhone 首次配对：usbmuxd 默认关闭。仅连接自己的手机，在光猫 SSH 终端手动执行：'),
            E('pre',{},'/etc/init.d/usbmuxd start\nidevicepair pair'),
            E('p',{},'在手机确认信任后重新检测；结束后可执行 /etc/init.d/usbmuxd stop。配对记录仅留在本机，请勿复制、上传或共享；系统备份也可能包含记录。')]);
        const detected=(data.modems||[]).map(x=>x.device+' · '+transport(x)+(x.carrier==='up'?' · 链路已上':x.carrier==='down'?' · 链路未上':'')+(x.available?'':'（缺少协议支持）'));
        const modemContent=[
            E('div',{class:'pg-toolbar-row'},[E('strong',{},detected.length?detected.length+' 个网络设备':'暂未识别网络设备'),E('button',{class:'btn',click:()=>location.reload()},'重新检测')]),
            rows(detected),data.apple_usb?E('p',{},'检测到 Apple USB 设备。'+(data.apple_tools?'配对工具已安装。':'缺少配对工具。')):'',
            E('p',{},'链路状态不代表配对、DHCP 或互联网连接已成功。'),phones
        ];
        if(modems.length)modemContent.push(E('div',{class:'cbi-value'},[E('label',{class:'cbi-value-title'},'备用接口'),E('div',{class:'cbi-value-field'},[E('div',{class:'pg-toolbar-row'},[select,apn,button]),E('div',{class:'cbi-value-description'},'新接口默认禁用；不接管现有 WAN、默认路由、DNS 或防火墙。')])]));
        else modemContent.push(E('div',{hidden:true},[select,apn,button]));
        if(data.draft)modemContent.push(E('p',{},'已有 ponwrt_cellular 接口，不会覆盖。'));
        modemContent.push(link('admin/network/network','打开接口高级设置'),E('details',{class:'pg-guidance'},[E('summary',{},'运营商、SIM 与备用线路说明'),E('p',{},'QMI/MBIM 使用实际控制节点，ECM/RNDIS 通过 DHCP。SIM PIN、APN 用户名密码、IPv6/双栈及备用线路 metric 等使用原生接口配置。验证连接及防火墙后再显式启用；本页不改 PON 认证、VLAN 或现有 WAN。')]));
        const peripheral=(data.usb||[]).filter(x=>!/root hub|host controller/i.test(x.product||''));
        return E('div',{class:'cbi-map'},[
            E('h2',{},'4G / 5G 与手机共享'),
            E('p',{},'连接手机或 USB 移动上网卡，识别后创建独立备用接口。'),
            block('移动网络',modemContent),
            block('USB 外设',[rows(peripheral.map(x=>x.path+' · '+x.id+' '+(x.product||''))),E('details',{class:'pg-guidance'},[E('summary',{},'设备与驱动明细'),rows((data.usb||[]).map(x=>x.path+' · '+x.id+' '+(x.product||''))),E('p',{},'串口：'+((data.serial||[]).join(', ')||'无')),E('p',{},'请确认板型 USB 支持、供电、数据线和匹配内核 ABI 的驱动。本页不自动安装模块。')])]),
            block('打印机与存储',[E('p',{},(data.printers||[]).length?'已检测到 USB 打印机':'未检测到打印机'),rows(data.printers||[]),E('div',{class:'pg-toolbar-row'},[link('admin/system/usb/printer','打印机共享设置'),link('admin/system/usb/mounts','磁盘与挂载点')])])
        ]);
    }
});
