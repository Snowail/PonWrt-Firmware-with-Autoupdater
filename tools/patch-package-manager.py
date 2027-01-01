#!/usr/bin/env python3
"""Patch pinned LuCI package-manager view: add APK shared proxy dialog."""
from pathlib import Path
import sys

source = Path(sys.argv[1])
text = source.read_text(encoding='utf-8')
helper = (Path(__file__).parent / 'ponwrt-proxy-dialog.js').read_text(encoding='utf-8')
def replace_once(before, after):
    global text
    if text.count(before) != 1:
        raise SystemExit('Unexpected LuCI package-manager.js anchor: ' + before[:80])
    text = text.replace(before, after)
replace_once('function handleConfig(ev)', helper + '\nfunction handleConfig(ev)')
button = "\t\t\t\t\t\tE('button', { 'class': 'btn cbi-button-neutral', 'click': handleConfig }, [ _('Configure %s').format(L.hasSystemFeature('apk') ? 'apk' : 'opkg') ])"
replace_once(button, button + """, ' ',
						L.hasSystemFeature('apk') ? E('button', { 'class': 'btn cbi-button-neutral', 'disabled': isReadonlyView, 'click': function () {
							return ponwrtProxyDialog(isReadonlyView);
						} }, [ ponwrtProxyText('Set proxy', '设置代理') ]) : null""")
# Immutable manifest, not package name patterns. The read-only command is
# granted by the native package-manager ACL staged with the Graphite image.
replace_once("function isPkgInstalled(pkg) {", """let ponwrtFirmwareLock = new Set();
function ponwrtFirmwareLocked(name) {
    return ponwrtFirmwareLock.has(name);
}
function isPkgInstalled(pkg) {""")
replace_once("\t\tname = '%h'.format(name);", """        if (ponwrtFirmwareLocked(name)) {
            btn = E('button', {'type':'button','class':'btn cbi-button-neutral',
                'disabled':'disabled','title':ponwrtProxyText('Upgrade through Backup & Update','请通过备份与更新升级固件')},
                [ponwrtProxyText('Updated with firmware','随固件更新')]);
            const current = packages.installed.pkgs[name];
            if (isPkgInstalled(current)) ver = truncateVersion(current.version || '-');
        }

\t\tname = '%h'.format(name);""")
replace_once("fs.exec_direct('/usr/libexec/package-manager-call', [ 'list-installed' ])",
             """fs.exec_direct('/usr/libexec/package-manager-call', [ 'list-installed' ]),
        fs.exec_direct('/usr/libexec/package-manager-call', [ 'list-lock' ]).catch(()=> '{"packages":[]}')""")
replace_once("else if (name_or_url.indexOf('/') !== -1) {",
             """else if (ponwrtFirmwareLocked(name_or_url.split('=')[0].trim())) {
        warning = E('p', {}, ponwrtProxyText('Updated with firmware. Use Backup & Update.','随固件更新，请通过备份与更新升级固件。'));
        install = '';
    }
    else if (name_or_url.indexOf('/') !== -1) {""")
replace_once("parsePackageData(data[2], packages.installed);", """parsePackageData(data[2], packages.installed);
        ponwrtFirmwareLock = new Set();
        try {
            const m = JSON.parse(data[3] || '{}');
            if (m.schema === 1 && m.lock === 'ponwrt-firmware-lock' &&
                isPkgInstalled(packages.installed.pkgs[m.lock]) && Array.isArray(m.packages)) {
                ponwrtFirmwareLock.add(m.lock);
                for (const row of m.packages)
                    if (row && typeof row.name === 'string' && /^[A-Za-z0-9][A-Za-z0-9+_.-]{0,127}$/.test(row.name))
                        ponwrtFirmwareLock.add(row.name);
            }
        } catch (err) { /* older images simply lack a lock manifest */ }""")
source.write_text(text, encoding='utf-8')

