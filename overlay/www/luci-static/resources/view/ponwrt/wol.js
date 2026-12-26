'use strict';
'require view';
'require rpc';
'require ui';
const hints=rpc.declare({object:'luci-rpc',method:'getHostHints',expect:{'':{}}});
const wake=rpc.declare({object:'ponwrt.local',method:'wol',params:['mac','zone'],expect:{'':{}}});
const KEY='ponwrt-wol-favorites-v1';
function valid(mac) { return /^[0-9a-f][02468ace](:[0-9a-f]{2}){5}$/i.test(mac)&&mac!=='00:00:00:00:00:00'; }
function getSaved() {
    try {
        const x=JSON.parse(localStorage.getItem(KEY)||'{}');
        return Object.assign(Object.create(null),Object.fromEntries(Object.entries(x).filter(([k,v])=>valid(k)&&typeof v==='string').slice(0,128)));
    } catch(e) { return Object.create(null); }
}
function save(x) { try {localStorage.setItem(KEY,JSON.stringify(x));return true;}catch(e){return false;} }
return view.extend({
    handleSave:null,handleSaveApply:null,handleReset:null,
    load:()=>L.resolveDefault(hints(),{}),
    render(hosts) {
        const saved=getSaved(), table=E('div'), mac=E('input',{class:'cbi-input-text',placeholder:'00:11:22:33:44:55',maxlength:17}), name=E('input',{class:'cbi-input-text',placeholder:'设备名称（可选）',maxlength:80});
        const notify=(s,error)=>ui.addNotification(null,E('p',{},s),error?'danger':'info');
        const send=addr=>{
            addr=addr.trim().toLowerCase();
            if(!valid(addr))return notify('请输入合法的单播 MAC 地址',true);
            return wake(addr,'lan').then(r=>notify(r.message||'唤醒请求失败',!r.ok));
        };
        function redraw() {
            const merged={};
            for(const [addr,h] of Object.entries(hosts||{})) {
                if(!valid(addr)) continue;
                const a=addr.toLowerCase(); merged[a]={name:h.name||'',ip:(h.ipaddrs||[]).join(', ')};
            }
            for(const [a,label] of Object.entries(saved)) merged[a]={...(merged[a]||{}),name:label||(merged[a]||{}).name||''};
            const rows=Object.entries(merged).map(([a,h])=>E('tr',{class:'tr'},[
                E('td',{class:'td'},h.name||'未知设备'),E('td',{class:'td'},a),E('td',{class:'td'},h.ip||'离线 / 未知'),
                E('td',{class:'td'},[
                    E('button',{class:'btn cbi-button-action',disabled:L.hasViewPermission()?null:'disabled',click:()=>send(a)},'唤醒'),
                    E('button',{class:'btn',click:()=>{if(Object.hasOwn(saved,a))delete saved[a];else saved[a]=h.name||a;if(!save(saved))notify('浏览器无法保存收藏',true);redraw();}},Object.hasOwn(saved,a)?'取消收藏':'收藏')
                ])
            ]));
            table.replaceChildren(E('table',{class:'table cbi-section-table'},[E('tr',{class:'tr table-titles'},['名称','MAC','DHCP / 邻居 IP','操作'].map(t=>E('th',{class:'th'},t))),...rows]));
        }
        redraw();
        return E('div',{},[
            E('h2',{},'网络唤醒 (WoL)'),E('p',{},'从 DHCP 和邻居记录获取已知设备，也可手动添加离线设备。收藏仅保存在当前浏览器。只向经过验证的 LAN 网桥发送以太网广播魔术包，不开放 UDP 端口，也不会对 WAN 发包。目标设备须支持并启用 WoL。'),
            table,E('div',{class:'control-group'},[mac,name,
                E('button',{class:'btn cbi-button-action',disabled:L.hasViewPermission()?null:'disabled',click:()=>send(mac.value)},'唤醒'),
                E('button',{class:'btn',click:()=>{const a=mac.value.trim().toLowerCase();if(!valid(a))return notify('MAC 地址无效',true);if(Object.keys(saved).length>=128&&!Object.hasOwn(saved,a))return notify('收藏已满',true);saved[a]=name.value.trim()||a;if(!save(saved))notify('浏览器无法保存收藏',true);redraw();}},'添加离线收藏')
            ])
        ]);
    }
});
