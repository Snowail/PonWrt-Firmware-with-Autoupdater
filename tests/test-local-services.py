#!/usr/bin/env python3
import json
import re
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'overlay/usr/libexec/rpcd/ponwrt.local'
text=source.read_text()
lib=text.replace('. /usr/share/libubox/jshn.sh', ':',1).split('case "$1:$2" in')[0]
mock=r'''
uci() {
 case "$*" in
    '-q show firewall') printf "%s\n" 'firewall.@zone[0]=zone' 'firewall.@zone[1]=zone' 'firewall.@zone[2]=zone';;
    '-q get firewall.@zone[0].name') echo lan;;
    '-q get firewall.@zone[0].network') echo "${LAN_MEMBER:-lan}";;
    '-q get firewall.@zone[1].name') echo wan;;
    '-q get firewall.@zone[1].network') echo "${WAN_MEMBER:-wan}";;
    '-q get firewall.@zone[2].name') echo guest;;
    '-q get firewall.@zone[2].network') echo guest;;
    '-q get firewall.@zone[0].device') [ "${RAW:-0}" = 0 ] || echo '+';;
    *) return 1;;
 esac
}
net_status() {
 case "$1" in
 lan) printf '%s\n' "${LAN_DEVICE:-br-lan}";;
 wan) printf '%s\n' "${WAN_DEVICE:-pppoe-wan}";;
 guest) echo br-guest;;
 *) return 1;;
 esac
}
jsonfilter() {
 case "$*" in
 '-e @.up') if [ "${DOWN:-0}" = 0 ]; then echo true; else echo false; fi;;
 '-e @.l3_device') cat;;
 esac
}
ip() {
 if [ "${ROUTE_FAIL:-0}" = 1 ]; then return 1; fi
 if [ "${DEFAULT_ROUTE:-0}" = 1 ]; then echo 'default via 10.0.0.1'; fi
 return 0
}
'''
def test(cmd,expected=0,out=None):
    p=subprocess.run(['sh','-c',lib+'\n'+mock+'\n'+cmd],text=True,capture_output=True)
    assert p.returncode==expected,(cmd,p.returncode,p.stdout,p.stderr)
    if out is not None: assert p.stdout.strip()==out,(cmd,p.stdout)
for cmd in ["valid_mac 02:11:22:33:44:55","valid_mac A0:11:22:33:44:55","valid_id br-lan"]:
    test(cmd)
for cmd in ["valid_mac 01:11:22:33:44:55","valid_mac ff:ff:ff:ff:ff:ff","valid_mac 00:00:00:00:00:00","valid_mac 'aa:bb:cc:dd:ee:ff\nx'","valid_id 'ppp;reboot'","valid_id 'br-lan\nx'"]:
    test(cmd,1)
test('local_zone lan',0,'lan,br-lan')
test('local_zone guest',0,'guest,br-guest')
for cmd in [
 'local_zone wan','LAN_MEMBER="lan wan" local_zone lan','WAN_MEMBER=lan local_zone lan',
 'WAN_DEVICE=br-lan local_zone lan','DEFAULT_ROUTE=1 local_zone lan','ROUTE_FAIL=1 local_zone lan',
 'RAW=1 local_zone lan','DOWN=1 local_zone lan','LAN_MEMBER=wan local_zone lan',
]:
    test(cmd,1)
# RPC methods exactly declared in narrow ACL; no generic command exec.
acl=json.loads((ROOT/'overlay/usr/share/rpcd/acl.d/luci-app-ponwrt-local.json').read_text())['luci-app-ponwrt-local']
assert set(acl['write']['ubus']['ponwrt.local'])=={'draft','usb_apply','wired_apply','wol','ntp_set'}
assert 'file' not in acl['write']
assert 'network.ponwrt_cellular.auto=0' in text and 'network.ponwrt_cellular.defaultroute=0' in text and 'network.ponwrt_cellular.peerdns=0' in text
assert 'firewall.ponwrt_ntp_redirect.family=any' in text and 'firewall.ponwrt_ntp_redirect.src_dport=123' in text
assert 'fw4 check' in text and 'sha256sum /etc/config/firewall' in text
assert 'etherwake -i "$dev" -b "$mac"' in text
print('PASS RPC ACL, strict topology and MAC tests (20 cases); source-only firewall, disabled modem and rollback assertions')
