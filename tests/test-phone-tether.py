#!/usr/bin/env python3
import os
import json
import subprocess
import tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[1]
code=(R/'overlay/usr/libexec/rpcd/ponwrt.local').read_text()
lib=code.replace('. /usr/share/libubox/jshn.sh', ':',1).split('case "$1:$2" in')[0]
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    for i,name in enumerate(('ipheth','rndis_host','cdc_ncm','cdc_ether','r8152')):
        node=root/'devices'/f'usb{i+1}'/f'{i+1}-1'/f'{i+1}-1:1.0'
        node.mkdir(parents=True)
        driver=root/'drivers'/name;driver.mkdir(parents=True)
        (node/'driver').symlink_to(driver)
        net=root/'class/net'/f'eth{i}';net.mkdir(parents=True)
        (net/'device').symlink_to(node)
    local=root/'class/net/lan1';local.mkdir(parents=True)
    (local/'device').symlink_to(root/'drivers/ipheth')
    fixture=lib.replace('/sys/class/net', str(root/'class/net'))
    def run(cmd,rc=0,out=None):
        p=subprocess.run(['sh','-c',fixture+'\n'+cmd],capture_output=True,text=True)
        assert p.returncode==rc,(cmd,p.returncode,p.stderr,p.stdout)
        if out is not None: assert p.stdout.strip()==out,(cmd,p.stdout)
    for i,n in enumerate(('ipheth','rndis_host','cdc_ncm','cdc_ether')):
        run(f'usb_net_driver eth{i}',0,n)
        run(f'modem_type eth{i}',0,'dhcp')
    for x in ('eth4','lan1','missing','"eth0;echo bad"'):
        run(f'modem_type {x}',1)
    # Isolated draft test: capture executed UCI commands, no writes to network.
    calls=root/'calls'
    mock=f"""
json_get_var() {{ case "$2" in device) eval "$1=eth0";; proto) eval "$1=dhcp";; apn) eval "$1=";; esac; }}
mode_available() {{ return 0; }}
iphone_tools() {{ return 0; }}
reply() {{ printf '%s\\n' "$1"; exit 0; }}
uci() {{
  case "$*" in 'changes network') return 0;; '-q get network.ponwrt_cellular') return 1;; esac
  printf '%s\\n' "$*" >> '{calls}'
}}
"""
    run(mock+'\ndraft',0,'1')
    log=calls.read_text()
    for option in ('proto=dhcp','device=eth0','auto=0','defaultroute=0','peerdns=0','metric=500'):
        assert f'network.ponwrt_cellular.{option}' in log
    assert 'firewall' not in log and 'apn=' not in log
    calls.unlink()
    run(mock+'\niphone_tools() { return 1; }\ndraft',0,'0')
    assert not calls.exists()
    run(mock+'\njson_get_var(){ case "$2" in device) eval "$1=eth0";; proto) eval "$1=dhcp";; apn) eval "$1=carrier";; esac; }\ndraft',0,'0')
    assert not calls.exists()
required={'kmod-usb-net-ipheth','usbmuxd','libimobiledevice','libimobiledevice-utils'}
for name in ('public-packages.txt','tools/local-services/packages.txt'):
    assert required <= set((R/name).read_text().split())
assert 'CONFIG_PACKAGE_kmod-usb-net-ipheth=y' in (R/'tools/local-services/kernel-packages.fragment').read_text()
assert 'usbmuxd' in (R/'tools/assemble-image.sh').read_text().split('disabled_services="')[1].split('"')[0]
assert (R/'overlay/etc/hotplug.d/usb/40-usbmuxd').read_text().strip().endswith(':')
acl=json.loads((R/'overlay/usr/share/rpcd/acl.d/luci-app-ponwrt-local.json').read_text())['luci-app-ponwrt-local']
assert set(acl['write']['ubus']['ponwrt.local'])=={'draft','wol','ntp_set'}
assert 'idevicepair pair' not in code and 'lockdown' not in code and '/serial"' not in code
print('PASS four USB driver routes, non-USB/unknown rejection, disabled DHCP draft, missing pairing tool/APN rejection, package/ABI/default-off/ACL gates')
