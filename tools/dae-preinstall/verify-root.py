#!/usr/bin/env python3
"""Final image gate: exact official userspace, matching kernel provider, no legacy default."""
import hashlib,json,re,stat,sys
from pathlib import Path
here=Path(__file__).resolve().parent
root,manifest=map(Path,sys.argv[1:])
lock=json.loads((here/"inputs.json").read_text())
rows=dict(l.split(" - ",1) for l in manifest.read_text().splitlines())
att=json.loads((root/"usr/share/ponwrt/dae-packages.json").read_text())
helpers={"coreutils","coreutils-timeout","flock"}
assert set(att["packages"])=={p["name"] for p in lock["packages"]}
assert set(att["payload_sha256"])==set(lock["payload_sha256"])
assert att["kernel_abi"]==rows["kernel"]
for p in lock["packages"]:
    name=p["name"];ap=att["packages"][name]
    assert rows.get(name)==ap["version"],name
    if ap["source"]=="ponwrt-base":
        assert name in helpers and re.fullmatch("[0-9a-f]{64}",ap["archive_sha256"])
    else:
        assert ap=={"version":p["version"],"source":"pinned-official","archive_sha256":p["sha256"]},name
for rel,h in lock["payload_sha256"].items():
    helper={"usr/bin/util-linux-flock":"flock","usr/libexec/timeout-coreutils":"coreutils-timeout"}.get(rel)
    actual=att["payload_sha256"][rel]
    if not helper or att["packages"][helper]["source"]!="ponwrt-base":
        assert actual==h,rel
    with (root/rel).open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==actual,rel
for n in ("kernel","kmod-sched-core","kmod-sched-bpf","kmod-veth","vmlinux-btf-builtin","lucky","luci-app-lucky","zerotier","luci-app-zerotier","luci-app-ponwrt-update"):
    assert n in rows,n
for n in rows:
    assert not re.match(r"^(adguardhome|luci-app-adguardhome|luci-i18n-adguardhome-.*|tailscale|luci-app-tailscale-community|luci-i18n-tailscale-community-.*|luci-app-openclash|luci-i18n-openclash-.*|ruby|ruby-.*|libruby.*)$",n),n
for path in ("usr/bin/AdGuardHome","usr/sbin/tailscaled","etc/openclash/core/clash_meta","usr/lib/debug/boot/vmlinux","etc/init.d/openclash"):
    assert not (root/path).exists(),path
assert (root/"etc/dae/config.dae").read_bytes()==(here/"config.dae").read_bytes()
assert stat.S_IMODE((root/"etc/dae/config.dae").stat().st_mode)==0o600
assert re.search(r"^\s*option enabled ['\"]0['\"]", (root/"etc/config/dae").read_text(),re.M)
assert (root/"etc/apk/keys/daeuniverse.pem").read_bytes()==(here/"daeuniverse.pem").read_bytes()
assert (root/"etc/apk/repositories.d/daeuniverse.list").read_text()=="@daeuniverse "+lock["repositories"]["dae"]["url"]+"/packages.adb\n"
assert (root/"etc/apk/keys/ponwrt-lucky-v1.pem").is_file()
assert not (root/"etc/apk/keys/openwrt-25.12.pem").exists(), "Do not import unrelated release key into router"
for path in ("www/luci-static/resources/view/dae/main.js","www/luci-static/resources/daeuniverse/service.js","usr/share/luci/menu.d/luci-app-dae.json","usr/share/rpcd/acl.d/luci-app-dae.json","usr/lib/lua/luci/i18n/daeuniverse.zh-cn.lmo"):
    assert stat.S_IMODE((root/path).stat().st_mode)==0o644,path
for path in ("usr/bin/dae","etc/init.d/dae","usr/libexec/daeuniverse-pkg"):
    assert stat.S_IMODE((root/path).stat().st_mode)==0o755,path
print("PASS preinstalled DAE exact packages, disabled and neutral config, tagged feed and Lucky, optional legacy services absent")
