'use strict';
'require view';
'require rpc';
'require ui';

const status = rpc.declare({object:'ponwrt.local',method:'usb_status',expect:{'':{}}});
const draft = rpc.declare({object:'ponwrt.local',method:'draft',params:['device','proto','apn'],expect:{'':{}}});
function link(path, desc) { return E('a',{class:'btn',href:L.url(path)},desc); }
function rows(items) {
    return items.length ? E('ul',{},items.map(x=>E('li',{},String(x)))) : E('p',{},'未检测到设备');
}
return view.extend({
    handleSave:null,handleSaveApply:null,handleReset:null,
    load:status,
    render(data) {
        const modems=(data.modems||[]).filter(m=>m.available);
        const select=E('select',{class:'cbi-input-select'}, modems.map((m,i)=>E('option',{value:String(i)},m.device+' · '+m.proto.toUpperCase())));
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
        return E('div',{},[
            E('h2',{},'USB 扩展 / 4G·5G 网卡'),
            E('p',{},'仅显示系统实际识别的 USB 设备。若未检测到网卡，请确认板型 USB 接口、供电、数据线及匹配本固件内核 ABI 的驱动；本页不会自动安装模块。'),
            E('h3',{},'USB 设备'),rows((data.usb||[]).map(x=>x.path+' · '+x.id+' '+(x.product||''))),
            E('h3',{},'USB 打印机'),rows(data.printers||[]),link('admin/system/p910nd','打印机共享设置'),
            E('h3',{},'移动网络设备'),rows((data.modems||[]).map(x=>x.device+' · '+x.proto.toUpperCase()+(x.available?'':'（缺少协议支持）'))),
            E('p',{},'串口：'+(data.serial||[]).join(', ')),
            E('p',{},'QMI/MBIM 仅使用识别到的控制节点，ECM/RNDIS 网卡通过 DHCP。SIM PIN、APN 用户名密码、IPv6/双栈及网卡专用设置请使用原生接口配置。'),
            E('div',{class:'control-group'},[select,apn,button]),
            E('p',{},'备用接口默认禁止自动启动，不添加默认路由或 DNS，不加入防火墙区，不更改 PON 认证、VLAN 或现有 WAN。它也不会自动接管流量；如需真正的备份线路，请在网络 → 接口中配置运营商参数、灰度验证 IPv4/IPv6、加入适当的 WAN 防火墙区，并显式启用默认路由及高于主线路的 metric。'),
            data.draft?E('p',{},'已有 ponwrt_cellular 接口；不会覆盖。'):'',
            link('admin/network/network','网络 → 接口'),E('button',{class:'btn',click:()=>location.reload()},'重新检测')
        ]);
    }
});
