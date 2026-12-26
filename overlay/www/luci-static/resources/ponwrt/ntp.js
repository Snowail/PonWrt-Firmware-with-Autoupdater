'use strict';
'require baseclass';
'require rpc';
'require ui';
const status=rpc.declare({object:'ponwrt.local',method:'ntp_status',expect:{'':{}}});
const set=rpc.declare({object:'ponwrt.local',method:'ntp_set',params:['zone','enable'],expect:{'':{}}});
return baseclass.extend({
    status:()=>L.resolveDefault(status(),{}),
    render(data) {
        const container=E('div');
        function draw(d) {
            Object.assign(data, d);
            const zones=d.zones||[], select=E('select',{class:'cbi-input-select'}, zones.map(z=>E('option',{value:z,selected:z===d.active?'selected':null},z)));
            const apply=(enabled)=>{
                const zone=enabled?select.value:(d.active||'');
                if(enabled&&!zones.includes(zone))return;
                ui.showModal('确认 NTP 重定向',[
                    E('p',{},enabled?'启用 '+zone+' 区 UDP 123 IPv4/IPv6 本地重定向？仅修改 PonWrt 专属防火墙规则。':'关闭 PonWrt 专属 NTP 重定向？'),
                    E('div',{class:'right'},[
                        E('button',{class:'btn',click:ui.hideModal},'取消'),
                        E('button',{class:'btn cbi-button-action',click:ui.createHandlerFn(this,()=>set(zone,enabled?'1':'0').then(r=>{
                            ui.hideModal();ui.addNotification(null,E('p',{},r.message||'操作失败'),r.ok?'info':'danger');
                            return status().then(draw);
                        }))},'确认')
                    ])
                ]);
            };
            container.replaceChildren(E('p',{},'NTP 进程：'+(d.running?'运行':'未运行/未知')+'；本地服务：'+(d.server?'已配置':'未启用')+'；绑定：'+(d.bound||'未指定')+'。上游：'+(d.upstream||'未配置/由 DHCP 提供')+'。此处显示运行状态，不代表已经成功同步。'),
                E('p',{},'当前重定向：'+(d.active||'关闭')+'。请先在上面的原生设置中启用本地 NTP 服务，绑定指定的 LAN/guest 接口，然后保存并应用。本页仅对可验证的单接口 LAN/guest 区重定向，不影响路由器自身的 NTP 上游连接或其他区域。'),
                E('div',{class:'control-group'},[select,
                    E('button',{class:'btn cbi-button-action',disabled:zones.length&&d.running&&d.server&&L.hasViewPermission()?null:'disabled',click:()=>apply(true)},'启用重定向'),
                    E('button',{class:'btn',disabled:d.active&&L.hasViewPermission()?null:'disabled',click:()=>apply(false)},'关闭重定向'),
                    E('button',{class:'btn',click:()=>status().then(draw)},'刷新状态')
                ]));
        }
        draw(data||{}); return container;
    }
});
