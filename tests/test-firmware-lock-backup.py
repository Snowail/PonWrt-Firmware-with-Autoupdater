#!/usr/bin/env python3
"""Exercise only extracted sysupgrade backup filter and first-boot world guard."""
import os, pathlib, re, subprocess, tempfile, sys
repo=pathlib.Path(__file__).resolve().parents[1]
up=pathlib.Path(sys.argv[1]).read_text()
fn=re.search(r"^ponwrt_filter_firmware_backup\(\) \{.*?^\}",up,re.M|re.S).group()
assert up.count("| ponwrt_filter_firmware_backup >")==2
old=["/etc/apk/world","/lib/apk/db/installed","/lib/apk/packages/ponwrt-firmware-lock.list",
     "/usr/share/ponwrt/firmware-lock.json","/usr/share/ponwrt/firmware-lock.names",
     "/usr/share/ponwrt/firmware-lock.version"]
kept=["/etc/config/network","/etc/config/dhcp","/etc/ponwrt-package-restore.state",
      "/etc/apk/repositories.d/customfeeds.list","/etc/ponwrt-update.proxy"]
res=subprocess.run(["sh","-c",fn+"\nponwrt_filter_firmware_backup"],input="\n".join(old+kept)+"\n",text=True,capture_output=True,check=True)
assert res.stdout.splitlines()==kept
source=repo/"overlay/etc/uci-defaults/97-ponwrt-firmware-lock-world"
with tempfile.TemporaryDirectory() as td:
    r=pathlib.Path(td);rom=r/"rom";world=r/"world";version=r/"version"
    version.write_text("1.0-r42\n")
    new="ponwrt-firmware-lock=1.0-r42\nnew-firmware-package\n";rom.write_text(new)
    script=source.read_text().replace("/rom/etc/apk/world",str(rom)).replace("/rom/usr/share/ponwrt/firmware-lock.version",str(version)).replace("/etc/apk/world",str(world)).replace("/etc/apk/.ponwrt-lock-world.",str(r/".lock-world."))
    p=r/"guard.sh";p.write_text(script)
    env={**os.environ,"IPKG_INSTROOT":""}
    def run():subprocess.run(["sh",str(p)],env=env,check=True)
    world.write_text("ponwrt-firmware-lock=1.0-r1\nold-firmware-package\noptional-from-old-world\n")
    run();assert world.read_text()==new
    # Normal first boot and subsequent explicit optional-package restore
    # retain the exact new pin and must never discard additional user roots.
    world.write_text(new+"already-restored-optional\n")
    run();assert "already-restored-optional" in world.read_text()
    world.write_text("stale\n")
    env["IPKG_INSTROOT"]="/imagebuilder"
    run();assert world.read_text()=="stale\n"
print("PASS both native backup paths exclude old lock/world/DB, preserve config and optional restore intent; stale boot world replaced using immutable new image; valid new world with optional roots untouched")
