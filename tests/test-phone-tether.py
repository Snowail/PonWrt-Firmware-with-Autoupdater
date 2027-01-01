#!/usr/bin/env python3
import os
import argparse
import json
import subprocess
import tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[1]
P=argparse.ArgumentParser();P.add_argument('--qemu');P.add_argument('--rootfs');a=P.parse_args()
sh=['sh'] if not a.qemu else [a.qemu,'-L',a.rootfs,a.rootfs+'/bin/busybox','ash']
code=(R/'overlay/usr/libexec/rpcd/ponwrt.local').read_text()
lib=code.replace('. /usr/share/libubox/jshn.sh', ':',1).split('case "$1:$2" in')[0]
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    for i,name in enumerate(('ipheth','rndis_host','cdc_ncm','cdc_ether','r8152','ax88179_178a','asix','unknown_driver')):
        u=10 if name=='unknown_driver' else i+1
        node=root/'devices'/f'usb{u}'/f'{u}-1'/f'{u}-1:1.0'
        node.mkdir(parents=True)
        driver=root/'drivers'/name;driver.mkdir(parents=True)
        (node/'driver').symlink_to(driver)
        net=root/'class/net'/f'eth{9 if name=="unknown_driver" else i}';net.mkdir(parents=True)
        (net/'device').symlink_to(node)
    bus=root/'bus/usb/devices';bus.mkdir(parents=True)
    # ipheth interface belongs to exact physical parent, including hub depth.
    parent=root/'devices/usb1/1-1'
    (parent/'idVendor').write_text('05ac');(parent/'idProduct').write_text('12a8')
    (bus/'1-1').symlink_to(parent)
    parent2=root/'devices/usb7/7-1/7-1.3'
    i2=parent2/'7-1.3:4.2';i2.mkdir(parents=True)
    (i2/'driver').symlink_to(root/'drivers/ipheth')
    (parent2/'idVendor').write_text('05ac');(parent2/'idProduct').write_text('12a8')
    (bus/'7-1.3').symlink_to(parent2)
    n2=root/'class/net/eth7';n2.mkdir();(n2/'device').symlink_to(i2)
    # Ambiguous ipheth path should remain a network device, not be merged.
    parent3=root/'devices/usb8/8-1';i3=parent3/'8-1:4.2';i3.mkdir(parents=True)
    (i3/'driver').symlink_to(root/'drivers/ipheth')
    (parent3/'idVendor').write_text('05ac');(parent3/'idProduct').write_text('12a8')
    n3=root/'class/net/eth8';n3.mkdir();(n3/'device').symlink_to(i3)
    (bus/'8-1').symlink_to(parent2) # invalid ancestry
    local=root/'class/net/lan1';local.mkdir(parents=True)
    (local/'device').symlink_to(root/'drivers/ipheth')
    fixture=lib.replace('/sys/class/net', str(root/'class/net')).replace('/sys/bus/usb/devices',str(bus))
    def run(cmd,rc=0,out=None):
        p=subprocess.run(sh+['-c',fixture+'\n'+cmd],capture_output=True,text=True)
        assert p.returncode==rc,(cmd,p.returncode,p.stderr,p.stdout)
        if out is not None: assert p.stdout.strip()==out,(cmd,p.stdout)
    for i,n in enumerate(('ipheth','rndis_host','cdc_ncm','cdc_ether','r8152','ax88179_178a','asix')):
        run(f'usb_net_driver eth{i}',0,n)
        run(f'modem_type eth{i}',0,'dhcp')
    for x in ('eth9','lan1','missing','"eth0;echo bad"'):
        run(f'modem_type {x}',1)
    run('usb_iphone_path eth0',0,'1-1')
    run('usb_iphone_path eth7',0,'7-1.3')
    run('usb_iphone_path eth8',1)
    run('modem_type eth8',0,'dhcp')
    for n in ('eth1','eth2','eth3','lan1','missing'):
        run('usb_iphone_path '+n,1)
    # Isolated draft test: capture executed UCI commands, no writes to network.
    calls=root/'calls'
    mock=f"""
json_get_var() {{ case "$2" in device) eval "$1=eth0";; proto) eval "$1=dhcp";; apn) eval "$1=";; esac; }}
mode_available() {{ return 0; }}
iphone_tools() {{ return 0; }}
usb_zone() {{ echo wan_fixture; }}
cp() {{ return 0; }}
fw4() {{ return 0; }}
reply() {{ printf '%s\\n' "$1"; exit 0; }}
uci() {{
  case "$*" in 'changes network'|'changes firewall') return 0;; '-q get network.ponwrt_cellular') return 1;; esac
  printf '%s\\n' "$*" >> '{calls}'
}}
"""
    run(mock+'\ndraft',0,'1')
    log=calls.read_text()
    for option in ('proto=dhcp','device=eth0','auto=0','defaultroute=0','peerdns=0','metric=600'):
        assert f'network.ponwrt_cellular.{option}' in log
    assert 'firewall.wan_fixture.network=ponwrt_cellular' in log and 'apn=' not in log
    calls.unlink()
    run(mock+'\niphone_tools() { return 1; }\ndraft',0,'0')
    assert not calls.exists()
    run(mock+'\njson_get_var(){ case "$2" in device) eval "$1=eth0";; proto) eval "$1=dhcp";; apn) eval "$1=carrier";; esac; }\ndraft',0,'0')
    assert not calls.exists()
required={'kmod-usb-net-ipheth','usbmuxd','libimobiledevice','libimobiledevice-utils','kmod-usb-net-rtl8152','kmod-usb-net-asix-ax88179','kmod-usb-net-asix','r8152-firmware'}
for name in ('public-packages.txt','tools/local-services/packages.txt'):
    assert required <= set((R/name).read_text().split())
assert 'CONFIG_PACKAGE_kmod-usb-net-ipheth=y' in (R/'tools/local-services/kernel-packages.fragment').read_text()
assert 'usbmuxd' in (R/'tools/assemble-image.sh').read_text().split('disabled_services="')[1].split('"')[0]
assert 'ponwrt-iphone-tether event' in (R/'overlay/etc/hotplug.d/usb/40-usbmuxd').read_text()
assert '--no-preflight' in (R/'overlay/etc/init.d/usbmuxd').read_text()
acl=json.loads((R/'overlay/usr/share/rpcd/acl.d/luci-app-ponwrt-local.json').read_text())['luci-app-ponwrt-local']
assert set(acl['write']['ubus']['ponwrt.local'])=={'draft','usb_apply','wired_apply','wol','ntp_set'}
assert 'idevicepair pair' not in code and 'lockdown' not in code and '/serial"' not in code
print('PASS physical paths for two iPhones, ambiguous interface not hidden, seven USB driver routes, non-USB/unknown rejection, disabled DHCP draft, missing pairing tool/APN rejection, package/ABI/default-off/ACL gates')
