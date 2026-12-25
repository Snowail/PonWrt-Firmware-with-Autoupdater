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
source.write_text(text, encoding='utf-8')

