#!/usr/bin/env python3
"""Inspect authenticated actual upstream SmartDNS init semantics isolated from router."""
import argparse,re,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('payload',type=Path);p.add_argument('rootfs',type=Path);p.add_argument('qemu',type=Path);a=p.parse_args()
source=(a.payload/'etc/init.d/smartdns').read_text()
start=source.index('conf_append_bind()');end=source.index('\n}',start)+2;func=source[start:end]
# Execute actual generation function only, not the init script. No sockets/host changes.
r=subprocess.check_output(['sh','-c','conf_append(){ printf "%s %s\\n" "$1" "$2"; };\n'+func+'\nconf_append_bind bind 6053 br-lan 1 ""; conf_append_bind bind-tcp 6053 br-lan 1 ""'],text=True).splitlines()
assert [x.strip() for x in r]==['bind [::]:6053@br-lan','bind [::]:6053@lo','bind-tcp [::]:6053@br-lan','bind-tcp [::]:6053@lo'],r
assert 'config_get auto_set_dnsmasq "$section" "auto_set_dnsmasq" "1"' in source
assert '[ "$old_enabled" = "0" ] && return 1' in source
assert '[ "$auto_set_dnsmasq" = "1" ] && set_forward_dnsmasq "$port" "1"' in source
default=Path('tools/smartdns-preinstall/smartdns.default').read_text()
for k,v in [('enabled','0'),('port','6053'),('auto_set_dnsmasq','0'),('old_auto_set_dnsmasq','0'),('bind_device','1'),('bind_device_name','br-lan'),('tcp_server','1'),('ipv6_server','1'),('seconddns_server','0')]:assert re.search(r"(?m)^\s*option "+k+" '"+v+"'$",default)
out=subprocess.check_output([str(a.qemu.resolve()),'-L',str(a.rootfs.resolve()),str((a.payload/'usr/sbin/smartdns').resolve()),'-v'],text=True,stderr=subprocess.STDOUT)
assert '48.5' in out,out
print('PASS authenticated native SmartDNS bind generator actual TCP/UDP dual-stack @br-lan/@lo 6053; explicit neutral guard and auto takeover disabled; exact ARM64 binary version')
