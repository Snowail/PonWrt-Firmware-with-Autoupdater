#!/usr/bin/env python3
"""Actual final image uci-defaults, BusyBox shell and UCI in disposable ARM64 root."""
import io
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tarfile

def test(root, canonical):
    root,canonical=Path(root),Path(canonical)
    first_party=(root/'usr/share/ponwrt/retired-ui-packages.txt').is_file()
    scripts=list(sorted(canonical.iterdir()))
    if first_party:
        for n in ('30_luci-theme-argon','30_luci-theme-aurora'):
            assert not (root/'etc/uci-defaults'/n).exists(),n
        scripts=[f for f in scripts if f.name not in ('30_luci-theme-argon','30_luci-theme-aurora')]
    for f in scripts:
        installed=root/'etc/uci-defaults'/f.name
        expected=f.read_bytes()
        if first_party and f.name=='90-ponwrt-theme-lang':expected=expected.replace(b'/luci-static/aurora',b'/luci-static/ponwrt')
        assert installed.is_file() and installed.read_bytes()==expected,f.name
        assert stat.S_IMODE(installed.stat().st_mode)==0o755 and installed.stat().st_uid==0,f.name
    for name in ('99-ponwrt-service-defaults',):
        assert (root/'etc/uci-defaults'/name).read_bytes()==(canonical.parent/name).read_bytes()
    # Exercise the relevant S10boot defaults in the same lexical order and
    # real source/subshell semantics; do not start hardware/mount/network jobs.
    selected=sorted([f.name for f in scripts]+['15_odhcpd','99-ponwrt-service-defaults','luci-i18n-base-zh-cn']+(['99-ponwrt-graphite'] if first_party else []))
    for n in selected: assert (root/'etc/uci-defaults'/n).is_file(),n
    boot=(root/'etc/init.d/boot').read_text()
    done=(root/'etc/init.d/done').read_text()
    preinit=(root/'lib/preinit/80_mount_root').read_text()
    assert 'START=10' in boot and 'uci_apply_defaults' in boot and '( . "./$(basename $file)" )' in boot
    assert 'START=95' in done and 'rm -f /sysupgrade.tgz' in done and 'rm -f /tmp/sysupgrade.tar' in done
    assert 'tar xzf /sysupgrade.tgz' in preinit and 'tar xf /tmp/sysupgrade.tar' in preinit
    env=dict(os.environ,PATH='/usr/sbin:/usr/bin:/sbin:/bin',LC_ALL='C',PKG_UPGRADE='0')
    def guest(*args, **kw):
        return subprocess.run(['chroot',str(root),*args],env=env,check=True,text=True,**kw)
    def uci(key):
        return guest('/sbin/uci','-q','get',key,capture_output=True).stdout.strip()
    cfg=root/'etc/config'
    markers=[root/'sysupgrade.tgz',root/'tmp/sysupgrade.tar']
    rom=root/'rom/etc/config';rom.mkdir(parents=True,exist_ok=True)
    (root/'tmp/.uci').mkdir(parents=True,exist_ok=True)
    router_name=(canonical/'91-ponwrt-router-name').is_file()
    service_files={
        'adguardhome':"config adguardhome 'config'\n\toption enabled '1'\n",
        'upnpd':"config upnpd 'config'\n\toption enabled '1'\n",
        'tailscale':"config tailscale 'settings'\n\toption service_enabled '1'\n",
    }
    scenarios=(
        ('fresh',None,False,'192.168.1.1','255.255.255.0','100','150','auto','/luci-static/bootstrap'),
        ('clean',None,False,'192.168.0.1','255.255.255.0','20','30','auto','/luci-static/bootstrap'),
        ('preserve-gzip',markers[0],True,'192.168.50.1','255.255.255.128','40','60','en','/luci-static/bootstrap'),
        ('preserve-tar-legacy-registration',markers[1],False,'172.20.4.1','255.255.252.0','45','81','ja','/luci-static/bootstrap-dark'),
    )
    if router_name:scenarios+=(('preserve-old-default-name',markers[0],True,'10.0.0.1','255.255.255.0','100','150','en','/luci-static/bootstrap'),)
    for scenario,archive,registered,lan,mask,start,limit,language,theme in scenarios:
        for marker in markers: marker.unlink(missing_ok=True)
        for item in (root/'tmp/.uci').iterdir():
            if item.is_file():item.unlink()
        configs={
            'network':f"config interface 'lan'\n\toption proto 'static'\n\toption ipaddr '{lan}'\n\toption netmask '{mask}'\n\toption device 'br-lan'\nconfig interface 'wan'\n\toption proto 'pppoe'\n\toption username 'fixture-only'\n",
            'dhcp':f"config dhcp 'lan'\n\toption interface 'lan'\n\toption start '{start}'\n\toption limit '{limit}'\n\toption leasetime '8h'\nconfig odhcpd 'odhcpd'\n\toption leasedir '/tmp/odhcpd/leases'\nconfig host\n\toption name 'fixture-static'\n\toption ip '192.168.50.5'\n",
            'luci':f"config core 'main'\n\toption mediaurlbase '{theme}'\n\toption lang '{language}'\n\toption pollinterval '17'\nconfig internal 'themes'\n"+("\toption Argon '/luci-static/argon'\n\toption Aurora '/luci-static/aurora'\n\toption Bootstrap '/luci-static/bootstrap'\n" if registered else "")+"config internal 'languages'\n\toption ja 'Japanese'\n",
            'argon':"config global\n\toption online_wallpaper 'none'\n\toption transparency '0.37'\n\toption dark_primary_mode 'custom'\n\toption dark_glass_mode 'custom'\n",
            **service_files,
        }
        oldhost='mygateway' if scenario=='preserve-gzip' else 'ImmortalWrt' if scenario=='preserve-old-default-name' else 'ponwrt'
        if router_name:
            configs['system']="config system\n option hostname '"+oldhost+"'\n option timezone 'GMT0'\n"
            configs['dhcp']="config dnsmasq\n option domain 'lan'\n option local '/lan/'\n option expandhosts '1'\n option resolvfile '/tmp/resolv.conf.d/resolv.conf.auto'\n"+configs['dhcp']
        for name in service_files: (rom/name).write_text(configs[name])
        if archive:
            # Use a real archive and the exact extraction invocation from
            # preinit. The marker remains until S95done, as on target.
            with tarfile.open(archive,'w:gz' if archive==markers[0] else 'w') as tf:
                for name,content in configs.items():
                    b=content.encode();entry=tarfile.TarInfo('etc/config/'+name);entry.size=len(b);entry.mode=0o600;tf.addfile(entry,io.BytesIO(b))
            path='/sysupgrade.tgz' if archive==markers[0] else '/tmp/sysupgrade.tar'
            guest('/bin/tar','xzf' if archive==markers[0] else 'xf',path)
        else:
            for name,content in configs.items(): (cfg/name).write_text(content)
        for n in selected:
            guest('/bin/sh','-c',f'cd /etc/uci-defaults && ( . ./{n} )')
        guest('/sbin/uci','commit')
        expected=(lan,mask,start,limit,language,theme) if archive else ('10.0.0.1','255.255.255.0','100','150','zh_cn','/luci-static/aurora')
        if first_party:expected=expected[:-1]+('/luci-static/ponwrt',)
        keys=('network.lan.ipaddr','network.lan.netmask','dhcp.lan.start','dhcp.lan.limit','luci.main.lang','luci.main.mediaurlbase')
        got=tuple(uci(k) for k in keys);assert got==expected,(scenario,got,expected)
        if router_name:assert uci('system.@system[0].hostname')==('router' if not archive or scenario=='preserve-old-default-name' else oldhost),(scenario,'management hostname')
        unchanged={'network.wan.username':'fixture-only','network.wan.proto':'pppoe','dhcp.lan.leasetime':'8h','dhcp.@host[0].name':'fixture-static','luci.main.pollinterval':'17','argon.@global[0].transparency':'0.37','luci.themes.Aurora':'/luci-static/aurora','luci.themes.Argon':'/luci-static/argon','luci.themes.Bootstrap':'/luci-static/bootstrap','luci.themes.BootstrapDark':'/luci-static/bootstrap-dark','luci.themes.BootstrapLight':'/luci-static/bootstrap-light','luci.languages.ja':'Japanese'}
        if first_party:
            unchanged={k:v for k,v in unchanged.items() if not k.startswith('luci.themes.')}
            unchanged['luci.themes.PonWrt']='/luci-static/ponwrt'
            for k in ('Aurora','Argon','Bootstrap','BootstrapDark','BootstrapLight'):
                invalid=subprocess.run(['chroot',str(root),'/sbin/uci','-q','get','luci.themes.'+k],env=env,capture_output=True)
                assert invalid.returncode!=0,(scenario,k)
        for k,v in unchanged.items():
            assert uci(k)==v,(scenario,k,uci(k),v)
        for k in ('adguardhome.config.enabled','upnpd.config.enabled','tailscale.settings.service_enabled'):
            assert uci(k)==('1' if archive else '0'),(scenario,k)
        if archive: assert archive.is_file()
        print('PASS defaults fixture',scenario,expected,flush=True)
    print('PASS actual ARM64 first boot defaults: fresh/clean')
    print('PASS actual ARM64 keep-config defaults: sysupgrade.tgz and tmp/sysupgrade.tar; '+('single new Graphite registration' if first_party else 'legacy theme registration'))
