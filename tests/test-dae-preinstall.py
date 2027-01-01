#!/usr/bin/env python3
"""Source-only regressions: actual shell guard entry points, no target execution."""
import json, os, subprocess, tempfile, unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
LOCK=json.loads((R/"tools/dae-preinstall/inputs.json").read_text())
class Guards(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.d=Path(self.tmp.name)
        (self.d/"bin").mkdir()
    def tearDown(self):self.tmp.cleanup()
    def executable(self,path,text):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text);path.chmod(0o755)
    def test_world_guard(self):
        world=self.d/"etc/apk/world";rom=self.d/"rom/etc/apk/world";world.parent.mkdir(parents=True);rom.parent.mkdir(parents=True)
        content='lucky=3.5.0-r2\n'+'\n'.join(p['name']+'='+(LOCK['metacubex_geodata']['version'] if p['name'] in LOCK['metacubex_geodata']['assets'] else p['version']) for p in LOCK["packages"])+'\n'
        original=(R/"overlay/etc/uci-defaults/98-ponwrt-dae-world").read_text()
        script=original.replace('/rom/etc/apk/world',str(rom)).replace('world=/etc/apk/world','world='+str(world)).replace('/etc/apk/.dae-world.',str(world.parent)+"/.dae-world.")
        p=self.d/"world.sh";self.executable(p,script)
        rom.write_text(content);world.write_text(content)
        subprocess.run(["sh",str(p)],check=True)
        expected={'dae','luci-app-dae','luci-lib-daeuniverse','luci-i18n-daeuniverse-zh-cn'}
        for n in expected:self.assertIn(n+'@daeuniverse\n',world.read_text())
        self.assertIn("lucky=3.5.0-r2\n",world.read_text())
        self.assertIn("v2ray-geoip="+LOCK["metacubex_geodata"]["version"]+"\n",world.read_text())
        saved=world.read_bytes();subprocess.run(["sh",str(p)],check=True);self.assertEqual(world.read_bytes(),saved)
        world.write_text(content+"custom-package\n")
        saved=world.read_bytes();subprocess.run(["sh",str(p)],check=True);self.assertEqual(world.read_bytes(),saved)
    def test_migration_states(self):
        b=self.d/"bin";init=self.d/"etc/init.d"
        for a in ("openclash","adguardhome","tailscale","lucky"):
            self.executable(init/a,"#!/bin/sh\nexit 0\n")
        self.executable(b/"uci",'''#!/bin/sh
if [ "$*" = "-q show dhcp" ]; then printf '%s\\n' "${DNS:-dhcp.@dnsmasq[0].port='53'}"; exit; fi
case "$*" in
    *openclash*) app=openclash;;
    *adguardhome*) app=adguardhome;;
    *tailscale*) app=tailscale;;
    *lucky*configdir*) echo "${LUCKY_DIR:-/etc/config/lucky.daji}"; exit;;
    *lucky*) app=lucky;;
esac
[ "$app" != "$UNKNOWN" ] || exit 1
if [ "$app" = "$ENABLED" ]; then echo 1; else echo 0; fi
''')
        self.executable(b/"pidof",'#!/bin/sh\n[ -n "$RUNNING" ] && [ "$*" = "$RUNNING" ]\n')
        self.executable(b/"ubus",'#!/bin/sh\n[ "$UBUSFAIL" != 1 ] || exit 1\necho "{}"\n')
        self.executable(b/"jsonfilter",'#!/bin/sh\ncat >/dev/null\nexit 1\n')
        s=(R/"tools/dae-preinstall/migration-check.sh").read_text().replace('PATH=/usr/sbin:/usr/bin:/sbin:/bin','PATH='+str(b)+':/usr/bin:/bin').replace('/etc/init.d/',str(init)+'/')
        p=self.d/"mig.sh";self.executable(p,s)
        for env,rc in [({},0),({"ENABLED":"openclash"},2),({"ENABLED":"lucky"},2),({"RUNNING":"lucky"},2),({"LUCKY_DIR":"/private/secret"},2),({"RUNNING":"tailscaled"},2),({"UNKNOWN":"adguardhome"},2),({"UBUSFAIL":"1"},2),({"DNS":"dhcp.@dnsmasq[0].port='0'\nprivate-key=secret"},2),({"DNS":"dhcp.@dnsmasq[0].server='127.0.0.1#5353'\nprivate-key=secret"},2)]:
            x=subprocess.run(["sh",str(p)],env=os.environ|env,capture_output=True,text=True)
            self.assertEqual(x.returncode,rc,(env,x.stdout,x.stderr))
            self.assertNotIn("secret",x.stdout+x.stderr)
    def test_lock_scope(self):
        self.assertEqual(LOCK["arch"],"aarch64_cortex-a53")
        packages={p["name"] for p in LOCK["packages"]}
        self.assertEqual(packages,{"dae","luci-app-dae","luci-lib-daeuniverse","luci-i18n-daeuniverse-zh-cn","v2ray-geoip","v2ray-geosite","coreutils","coreutils-timeout","flock"})
        self.assertNotIn("vmlinux-btf",packages)
        for r in LOCK["repositories"].values():self.assertNotIn("/kmods/",r["url"])
        selected=set((R/"public-packages.txt").read_text().split())
        self.assertTrue({"ddns-scripts","luci-app-ddns","natmap","luci-app-natmap","xfrpc","luci-app-xfrpc","wireguard-tools","luci-app-ponwrt-iptv"}<=selected)
        self.assertFalse(selected&{"adguardhome","tailscale","luci-app-openclash","lucky","luci-app-lucky"})
        cfg="\n".join(l for l in (R/"tools/dae-preinstall/config.dae").read_text().splitlines() if not l.lstrip().startswith("#"))
        self.assertNotIn("subscription {",cfg);self.assertNotIn("node {",cfg)
        self.assertNotIn("lan_interface:",cfg);self.assertNotIn("wan_interface:",cfg)
        self.assertIn("auto_config_kernel_parameter: false",cfg)
if __name__=="__main__":unittest.main()
