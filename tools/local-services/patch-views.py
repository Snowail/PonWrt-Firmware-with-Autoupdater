#!/usr/bin/env python3
"""Fail-closed pinned LuCI changes; no wholesale system template replacement."""
import sys
from pathlib import Path


def replace(src, old, new):
    if src.count(old) != 1:
        raise SystemExit("Pinned LuCI anchor changed: "+old[:100])
    return src.replace(old,new)


def system(src):
    src=replace(src,"'require tools.widgets as widgets';","'require tools.widgets as widgets';\n'require ponwrt.ntp as ntpLocal';")
    src=replace(src,"uci.load('system')\n","uci.load('system'),\n\t\t\tntpLocal.status()\n")
    src=replace(src,"render([ntpd_enabled, timezones, unixtime])", "render([ntpd_enabled, timezones, unixtime, , , localNtp])")
    src=replace(src,"\t\t\t\to.rmempty = false;\n\t\t\to.ucisection = 'ntp';", """\t\t\t\to.rmempty = false;
\t\t\to.validate = function(section_id, value) {
                return localNtp.active && value !== '1' ? '请先关闭 NTP 重定向，再停用时间同步。' : true;
            };
\t\t\to.ucisection = 'ntp';""") if "\t\t\t\to.rmempty = false;\n\t\t\to.ucisection = 'ntp';" in src else replace(src,"\t\t\to.rmempty = false;\n\t\t\to.ucisection = 'ntp';","""\t\t\to.rmempty = false;
            o.validate = function(section_id, value) {
                return localNtp.active && value !== '1' ? '请先关闭 NTP 重定向，再停用时间同步。' : true;
            };
\t\t\to.ucisection = 'ntp';""")
    src=replace(src,"o = s.taboption('timesync', form.Flag, 'enable_server', _('Provide NTP server'));",
    """o = s.taboption('timesync', form.Flag, 'enable_server', _('Provide NTP server'));
            o.validate = function(section_id, value) {
                return localNtp.active && value !== '1' ? '请先关闭 NTP 重定向，再停用本地服务。' : true;
            };""")
    src=replace(src,"_('Provide the NTP server to the selected interface or, if unspecified, to all interfaces')",
    "'仅绑定经过验证的 LAN/guest 接口，不在 WAN 监听。'")
    src=replace(src,"o.nocreate = true;\n\t\t\to.optional = true;","""o.nocreate = true;
            o.optional = false;
            o.validate = function(section_id, value) {
                if (localNtp.active && value !== localNtp.bound) return '请先关闭重定向，再修改绑定接口。';
                return (localNtp.interfaces || []).includes(value) ? true : '需要绑定一个有效的 LAN/guest 接口。';
            };""")
    src=replace(src,"\t\t}\n\n\t\treturn m.render().then", """            o = s.taboption('timesync', form.DummyValue, '_ponwrt_ntp', '本地 NTP / UDP 123 重定向');
            o.renderWidget = function() { return ntpLocal.render(localNtp); };
\t\t}\n\n\t\treturn m.render().then""")
    return src


def printer(src):
    # Reuse the official native controls and p910nd daemon. Restrict device
    # choices to actual USB character nodes and the listening IP to LAN.
    src=replace(src,"network.getDevices(),", "network.getNetwork('lan'),")
    src=replace(src,"'-name', 'lp[0-9]'","'-name', 'lp[0-9]*'")
    src=replace(src,"return data.trim().split('\\n').sort();", "return data.trim().split('\\n').filter(p => /^\\/dev\\/usb\\/lp[0-9]+$/.test(p)).sort();")
    start=src.index("\t\tif ( !have_kmod_usb_printer")
    end=src.index("\n\t\ts = m.section(form.GridSection",start)
    src=src[:start]+"""        s = m.section(form.NamedSection, 'kmods', 'kmods', 'USB 打印机', '仅支持实际识别的 USB 打印机。没有打印机或匹配当前内核 ABI 的 kmod-usb-printer 时，请检查设备和固件，不会自动安装模块。');
"""+src[end:]
    src=replace(src,"o.placeholder = '/dev/usb/lp*';","o.placeholder = '/dev/usb/lp*';\n\t\to.validate = function(sid,val) { return (data[1]||[]).includes(val) ? true : '请选择实际已连接的 USB 打印机'; };")
    src=replace(src,"for (var i = 0; i < 10; i++)","for (var i = 0; i < 3; i++)")
    start=src.index("\t\to.placeholder = _('any');")
    end=src.index("\n\n\t\to = s.option(form.Flag, 'bidirectional'",start)
    src=src[:start]+"""        const lan = data[0];
        const lanIP = lan && lan.getIPAddr();
        o.rmempty = false;
        if (lanIP) o.value(lanIP.split('/')[0], lanIP.split('/')[0] + ' (LAN)');
        o.validate = function(sid,val) { return lanIP && val === lanIP.split('/')[0] ? true : '监听地址必须为当前 LAN IPv4 地址'; };
"""+src[end:]
    # Don't newly enable elevated printer execution from the UI; preserve user's
    # existing config. Native p910nd defaults disabled, non-root.
    src=replace(src,"o.modalonly = true;\n\n\t\to = s.option(form.Flag, 'mdns'","o.modalonly = true;\n\t\to.readonly = true;\n\n\t\to = s.option(form.Flag, 'mdns'")
    return src


if __name__=='__main__':
    kind,p=sys.argv[1:]
    path=Path(p)
    path.write_text({'system':system,'printer':printer}[kind](path.read_text()))
