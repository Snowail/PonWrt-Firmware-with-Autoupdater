'use strict';
'require view';
'require rpc';
'require ui';
'require dom';

var status = rpc.declare({ object: 'ponwrt.setup', method: 'status', expect: { '': {} } });
var mark = rpc.declare({ object: 'ponwrt.setup', method: 'mark', params: ['state'], expect: { '': {} } });

return view.extend({
    handleSave: null,
    handleSaveApply: null,
    handleReset: null,
    load: function() {
        return status().catch(function() { return { supported: false, targets: [], error: true }; });
    },
    render: function(initial) {
        var current = 0, data = initial || {}, busy = false;
        var lang = (document.documentElement.lang || '').toLowerCase();
        var chinese = !lang || /^(zh|cn)/.test(lang);
        var content = E('div'), header = E('div'), footer = E('div');
        var title = E('h2'), progress = E('p');
        var root = E('div', { 'class': 'cbi-map' }, [header, title, progress, content, footer]);
        function t(zh, en) { return chinese ? zh : en; }
        function paragraph(zh, en) { return E('p', {}, t(zh, en)); }
        function warning(zh, en) { return E('div', { 'class': 'alert-message warning' }, [paragraph(zh, en)]); }
        function link(path, zh, en) { return E('a', { 'class': 'btn', href: L.url.apply(L, path) }, t(zh, en)); }
        function external(url, zh, en) { return E('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, t(zh, en)); }
        function control(label, onClick, disabled) {
            return E('button', { type: 'button', 'class': 'btn cbi-button', click: onClick, disabled: disabled ? 'disabled' : null }, label);
        }
        function table(rows) {
            return E('table', { 'class': 'table cbi-section-table' }, rows.map(function(row) {
                return E('tr', { 'class': 'tr' }, [
                    E('th', { 'class': 'th' }, row[0]), E('td', { 'class': 'td' }, row[1])
                ]);
            }));
        }
        function layoutState(s) {
            return ({
                present: t('存在，元数据符合预期（内容未验证）', 'Present; metadata matches (contents not verified)'),
                missing: t('缺少目标卷', 'Volume missing'),
                'missing-or-ambiguous': t('目标缺失或不唯一', 'Target missing or ambiguous'),
                'not-attached': t('UBI 尚未挂载，不进行自动操作', 'UBI not attached; no automatic action'),
                'layout-mismatch': t('布局不符合预期', 'Unexpected layout'),
                'length-mismatch': t('镜像长度与预期不同', 'Image length differs'),
                'check-required': t('卷标志异常或不可读', 'Volume flags unhealthy or unreadable')
            })[s] || t('未知', 'Unknown');
        }
        function knownProfile() {
            return data.supported === true && typeof data.profile === 'string' &&
                /^[a-z0-9_-]{1,48}$/.test(data.profile) && /^an758[13]$/.test(data.soc || '');
        }
        function calibration() {
            return ({
                ready: t('驱动已加载（不代表确认了本机原件）', 'Loaded by driver; not proof of this device’s original data'),
                missing: t('未找到', 'Missing'),
                invalid: t('格式无效', 'Invalid format'),
                'not-required': t('驱动认为不需要', 'Driver reports not required')
            })[(data.pon || {}).calibration] || t('未知 / 暂未能读取', 'Unknown / unavailable');
        }
        function bool(s) {
            return s === 'yes' ? t('是', 'Yes') : s === 'no' ? t('否', 'No') : t('未知', 'Unknown');
        }
        function enumLabel(s, values) {
            return Object.prototype.hasOwnProperty.call(values, s) ? values[s] : t('未知', 'Unknown');
        }
        function refresh() {
            busy = true; draw();
            return status().then(function(next) { data = next || {}; }).catch(function() {
                data = { supported: false, targets: [], error: true };
            }).finally(function() { busy = false; draw(); });
        }
        function finish(which) {
            if (busy || !L.hasViewPermission()) return;
            busy = true; draw();
            return mark(which).then(function(result) {
                if (!result || result.ok !== true)
                    throw new Error('Setup state unavailable');
                data.state = which;
                ui.addNotification(null, paragraph(
                    '仅更新了向导状态。可以随时从菜单重新打开；没有更改校准、PON 或网络。',
                    'Only guide state changed. Reopen from the menu at any time; no calibration, PON or network settings changed.'), 'info');
            }).catch(function() {
                ui.addNotification(null, paragraph('无法保存向导状态，请稍后重试。', 'Unable to save guide state. Try again later.'), 'danger');
            }).finally(function() { busy = false; draw(); });
        }
        function stepWelcome() {
            var nodes = [
                paragraph('先了解这台光猫，再进行光纤注册与上网。每一步都可以跳过并随时返回。本向导不会修改校准分区、PON、LAN、WAN 或防火墙。',
                    'Identify the ONU first, then register the optical line and configure internet access. All steps can be revisited or skipped. This guide never changes calibration, PON, LAN, WAN or firewall settings.'),
                paragraph('新安装默认管理地址通常为 10.0.0.1。请使用本机有线 LAN 登录；不要为了跟随此向导改变当前管理地址。',
                    'The fresh-install management address is normally 10.0.0.1. Connect locally over a LAN cable; do not change your current management address merely to follow this guide.')
            ];
            if (knownProfile()) nodes.push(table([
                [t('已核对的机型', 'Recognized profile'), data.profile],
                [t('芯片系列', 'SoC'), data.soc],
                [t('光猫上联', 'Optical uplink'), 'pon0']
            ]));
            else nodes.push(warning('未能严格识别机型或镜像布局。可能是设备型号不支持、元数据异常或状态服务不可用。不要尝试恢复校准；先核对设备及固件。',
                'Could not strictly identify this device or image layout. The profile may be unsupported, metadata may differ, or the status service may be unavailable. Do not attempt calibration restoration; verify your hardware and image first.'));
            nodes.push(paragraph('如尚未设置管理密码，请在管理权页面先完成设置；不在向导中输入或储存密码。',
                'If the administrator password is not set, use the Administration page. This guide does not ask for or store passwords.'));
            nodes.push(link(['admin','system','admin'], '管理权 / 设置密码', 'Administration / Set password'));
            return nodes;
        }
        function stepBackup() {
            var nodes = [
                warning('本版本只提供检查与备份核对引导，不上传文件、不读写校准内容、不自动恢复。不要使用其他光猫（即使同型号）的校准或身份数据。',
                    'This version checks metadata and guides backup verification only. It does not upload, read or write calibration contents, or restore automatically. Never use data from another device, even of the same model.'),
                paragraph('校准/身份数据决定本机光模块、MAC、序列号，部分机型还包含无线 EEPROM。丢失时没有通用出厂文件。',
                    'Calibration and identity data are device-specific: optical settings, hardware addresses, serial numbers and, on some models, radio EEPROM. There is no universal factory file.')
            ];
            if (knownProfile()) {
                var names = { factory: true, bosa: true, ri: true };
                var rows = (Array.isArray(data.targets) ? data.targets : []).filter(function(r) {
                    return r && Object.prototype.hasOwnProperty.call(names, r.name) &&
                        /^(ubi|mtd)$/.test(r.type) && Number.isInteger(r.expected_bytes);
                }).map(function(r) {
                    return [r.name + ' · ' + r.type.toUpperCase(), r.expected_bytes + ' B · ' + layoutState(r.status)];
                });
                rows.push([t('驱动校准状态', 'Driver calibration state'), calibration()]);
                nodes.push(table(rows));
                if (data.source === 'reservearea')
                    nodes.push(paragraph('原厂通常称 reservearea；当前固件目标名为 factory，需核对原厂与当前布局格式，不能直接改名使用。',
                        'The stock source is usually reservearea; the firmware target is factory. Verify source/target format compatibility, never merely rename a file.'));
                else if (data.source === 'dsd')
                    nodes.push(paragraph('原厂来源叫 dsd；当前固件目标为 factory。必须核对原厂来源、布局及转换说明。',
                        'Stock source is dsd, while the firmware target is factory. Verify stock provenance, layout and conversion instructions.'));
                else if (data.source === 'factory')
                    nodes.push(paragraph('当前目标为 factory，可能包含光校准、身份及无线数据。原厂数据格式与本固件完整逻辑镜像不一定相同。',
                        'The factory target may contain optical calibration, identity and radio data. Stock format may differ from this firmware’s full logical volume image.'));
                else if (data.source === 'bosa-ri')
                    nodes.push(paragraph('bosa 为光模块校准，ri 为本机出厂身份。两个完整备份均需保存，不能用局部光参数、空白文件或他人数据代替。',
                        'bosa holds optical calibration; ri holds factory identity. Keep complete originals of both, not partial optical tables, blank files or data from another device.'));
                nodes.push(paragraph('表中为预期逻辑镜像字节数，不是 UBI 物理保留容量。“存在”只说明元数据符合预期，不代表文件真实或有效。',
                    'Sizes are expected logical image bytes, not UBI reserved capacity. Present only means metadata matched; it does not verify content or authenticity.'));
            } else nodes.push(warning('机型/布局未知：本向导不会建议任何目标文件或恢复操作。先查阅本机对应的项目说明。',
                'Unknown hardware or layout: this guide will not suggest any target file or recovery action. Check the instructions for your exact device first.'));
            nodes.push(E('ol', {}, [
                E('li', {}, t('确认曾在刷机、重建 UBI 前从自己的机器导出整片闪存备份（如设备有此能力）以及上述所有原厂分区备份。若没有，请停止恢复并联系该机型维护者。',
                    'Confirm a full-flash backup (where supported) and all required factory backups were saved from your own device before flashing or rebuilding UBI. If unavailable, stop and consult the maintainer for your exact profile.')),
                E('li', {}, t('在另一台电脑保留两份离机副本，记录型号、硬件版本、来源、完整大小与 SHA-256；不要上传含身份信息的备份到公开网站。',
                    'Keep two off-device copies; record profile, hardware revision, provenance, full length and SHA-256. Do not upload identity-containing backups publicly.')),
                E('li', {}, t('核对与本机原件的对应关系。不能证明匹配时，保持原状。恢复需要经验证的机型专用流程和可靠供电。',
                    'Confirm the original belongs to this device. If provenance cannot be established, leave the device untouched. Recovery requires a validated board-specific procedure and reliable power.'))
            ]));
            nodes.push(E('p', {}, [external('https://github.com/Snowail/PonWrt-Firmware-with-Autoupdater#四首次使用',
                '打开本项目首次使用说明（核对机型）', 'Read the project first-use instructions (check profile)')]));
            nodes.push(paragraph('恢复操作：尚未开放。此页没有写入按钮，也不会调用旧版分区写入工具。',
                'Restore action: not available. This page exposes no write button and never calls the older partition writer.'));
            return nodes;
        }
        function stepPon() {
            return [
                paragraph('连接光纤后，在原生光猫配置页面使用运营商为该线路提供的合法注册资料。线路模式先保留“驱动默认”，只有确定技术制式时才改（可用模式依设备和驱动而定）。',
                    'After connecting fiber, use the legitimate registration information provided for your line on the native PON config page. Keep the driver default line mode unless you know the required standard; available modes depend on the hardware and driver.'),
                paragraph('按运营商要求核对 SN、Registration-ID 或 LOID 与密码。不要猜测、修改本机硬件身份分区，或为获得认证而复制他人身份。已有参数保持原样，不确定的字段不要更改。',
                    'Check the SN, Registration-ID or LOID/password according to your provider. Do not guess, alter factory identity partitions or copy someone else’s identity. Keep existing or unknown settings unchanged.'),
                paragraph('XG(S)-PON 使用 OMCI；EPON 使用 OAM。不同模式不能混填。原生页面保存并应用或重启接口可能短时断开网络，请从本地有线管理口操作。',
                    'XG(S)-PON uses OMCI; EPON uses OAM. Do not mix modes. Saving/applying or restarting the line in the native view may interrupt the network; manage locally from a wired LAN port.'),
                E('div', { 'class': 'control-group' }, [
                    link(['admin','pon','config'], '打开光猫配置', 'Open PON configuration'),
                    link(['admin','pon','status'], '查看光猫状态', 'Open PON status')
                ]),
                warning('向导本身不保存任何认证或线路参数，不需要也不会访问高级校准写入操作。',
                    'This guide never saves authentication or line parameters and neither requires nor invokes advanced calibration writes.')
            ];
        }
        function stepWan() {
            return [
                paragraph('光纤注册成功后，选择你真正需要的上网方式。VLAN、拨号及地址均以运营商原设置为准；不要从示例猜测。',
                    'After optical registration, choose the connection type you actually need. VLAN, login and addressing must match your original ISP settings; do not guess from examples.'),
                E('ul', {}, [
                    E('li', {}, t('光猫路由模式：原生网络 → 接口的 WAN。无业务 VLAN 时设备通常为 pon0；有 VLAN 时使用已知的 pon0.<VLAN ID>（1–4094）。协议按运营商要求选择 PPPoE、DHCP 或其他已有配置。',
                        'Router mode: use WAN in native Network → Interfaces. Without a service VLAN, the device is normally pon0; with a known VLAN, use pon0.<VLAN ID> (1–4094). Select PPPoE, DHCP or the provider’s existing protocol.')),
                    E('li', {}, t('桥接模式：由下游路由器拨号。只选确切需要的 LAN 口，保留至少一个其他物理管理口。所有 VLAN 透传和单业务 VLAN 是不同设计；复杂 VLAN/网桥请在原生高级页面核对，FTTR 口不要擅自加入普通 LAN。',
                        'Bridge mode: the downstream router connects. Select only the intended LAN port and retain at least one other physical management port. Full VLAN passthrough differs from a single service VLAN; review complex bridges in the native view, and do not add FTTR ports to an ordinary LAN blindly.'))
                ]),
                warning('网络变更可能失去当前管理连接。保持本地有线管理、先备份现有配置，避免把当前登录端口划入 WAN 或改动管理 IP。此向导不创建或修改接口。',
                    'Network changes can disconnect management. Stay on a local wired LAN, back up existing settings first, and do not place the current management port into WAN or change the management IP. This guide never creates or edits interfaces.'),
                link(['admin','network','network'], '打开网络接口', 'Open network interfaces')
            ];
        }
        function stepCheck() {
            var p = data.pon || {}, w = data.wan || {};
            var mode = enumLabel(p.mode, {gpon:'GPON',xgpon:'XG-PON',xgspon:'XGS-PON','epon-1g':'EPON 1G/1G','epon-10g-1g':'10G-EPON 10G/1G','epon-10g-10g':'10G-EPON 10G/10G',none:t('未启用','Not active')});
            var line = enumLabel(p.line, {stopped:t('停止','Stopped'),'wait-optical-signal':t('等待光信号','Waiting for optical signal'),'pma-configured':t('物理层配置完成','PMA configured'),'wait-line-sync':t('等待同步','Waiting for sync'),'protocol-activating':t('正在注册','Activating'),operational:t('运行','Operational'),error:t('错误','Error')});
            var reg = enumLabel(p.registration, {O1:'O1',O2_3:'O2-3',O4:'O4',O5:t('O5（已注册）','O5 (operational)'),O7:'O7',wait:t('等待发现','Waiting for discovery'),registering:t('注册中','Registering'),'register-request':t('已发送请求','Request sent'),'register-pending':t('等待确认','Pending ACK'),registered:t('已注册','Registered'),denied:t('注册被拒绝','Registration denied')});
            return [
                paragraph('依次检查光信号、PON 注册、业务就绪与 WAN 地址/路由/DNS。XG(S)-PON 通常应为 O5，EPON 使用 MPCP 注册状态。已注册仍不等于已可上网。',
                    'Check optical signal, PON registration, service readiness and WAN address/routes/DNS in order. XG(S)-PON normally reaches O5; EPON uses MPCP registration. Registration alone does not establish internet access.'),
                table([
                    [t('校准', 'Calibration'), calibration()],
                    [t('线路模式', 'Line mode'), mode],
                    [t('线路状态', 'Line state'), line],
                    [t('物理层就绪', 'PHY ready'), bool(p.phy)],
                    [t('注册状态', 'Registration'), reg],
                    [t('PON 业务就绪', 'PON service ready'), bool(p.service)],
                    [t('WAN 可用 / 已连接', 'WAN available / up'), bool(w.available) + ' / ' + bool(w.up)],
                    [t('WAN 地址', 'WAN address present'), bool(w.address)],
                    [t('默认路由', 'Default route'), bool(w.default_route)],
                    [t('WAN DNS', 'WAN DNS present'), bool(w.dns)]
                ]),
                paragraph('这里仅显示本地状态，不进行外部探测。桥接模式的终端可能不需要光猫自身的 WAN 地址；该项未知/否不是单独的故障结论。需要进一步诊断可打开原生页面。',
                    'This is local status only; no external probe. In bridge mode the ONU may not need its own WAN address; no or unknown is not independently a fault. Use native pages for diagnostics.'),
                E('div', { 'class': 'control-group' }, [
                    control(t('重新检查', 'Refresh status'), refresh, busy),
                    link(['admin','pon','status'], '详细光猫状态', 'Detailed PON status'),
                    link(['admin','network','diagnostics'], '网络诊断', 'Network diagnostics')
                ])
            ];
        }
        var steps = [stepWelcome, stepBackup, stepPon, stepWan, stepCheck];
        function draw() {
            var names = [t('设备', 'Device'),t('校准与备份', 'Calibration & backup'),t('光纤注册', 'Registration'),t('上网方式', 'Internet setup'),t('检查连接', 'Connection check')];
            dom.content(header, E('div', { 'class': 'control-group' }, [
                control(t('English', '简体中文'), function() { chinese = !chinese; draw(); }, false),
                (data.state === 'complete' || data.state === 'skipped') ? paragraph('已关闭首次提示，可再次查阅向导。', 'First-use prompt was dismissed. You may revisit this guide.') : E('span')
            ]));
            dom.content(title, t('首次配置向导', 'First setup guide') + ' — ' + names[current]);
            dom.content(progress, E('span', {}, t('第 ', 'Step ') + (current + 1) + ' / ' + steps.length + ' · ' + names.join(' → ')));
            dom.content(content, E('div', { 'class': 'cbi-section' }, steps[current]()));
            var controls = [
                control(t('上一步', 'Back'), function() { if (current > 0) current--; draw(); }, current === 0 || busy),
                control(t('下一步', 'Next'), function() { if (current < steps.length - 1) current++; draw(); }, current === steps.length - 1 || busy)
            ];
            if (L.hasViewPermission()) {
                controls.push(control(t('稍后继续（关闭首页提示）', 'Later (dismiss prompt)'), function() { finish('skipped'); }, busy));
                if (current === steps.length - 1)
                    controls.push(control(t('完成向导（仅关闭提示）', 'Finish guide (dismiss prompt)'), function() { finish('complete'); }, busy));
            } else controls.push(paragraph('当前为只读会话，可浏览但不能保存向导状态。', 'This session is read-only; you can browse but cannot save guide state.'));
            dom.content(footer, E('div', { 'class': 'control-group' }, controls));
        }
        draw();
        return root;
    }
});
