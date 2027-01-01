#!/usr/bin/env python3
"""Final image gate: exact official userspace, matching kernel provider, no legacy default."""
import hashlib,json,re,stat,sys
from pathlib import Path
from guard_patch import OVERRIDES
here=Path(__file__).resolve().parent
root,manifest=map(Path,sys.argv[1:])
lock=json.loads((here/"inputs.json").read_text())
rows=dict(l.split(" - ",1) for l in manifest.read_text().splitlines())
att=json.loads((root/"usr/share/ponwrt/dae-packages.json").read_text())
first_party=rows.get('ponwrt-ui-services')=='2.0.0-r1'
migration=json.loads((root/"usr/share/ponwrt/service-ui.json").read_text()) if first_party else None
helpers={"coreutils","coreutils-timeout","flock"}
assert set(att["packages"])=={p["name"] for p in lock["packages"]}
assert set(att["payload_sha256"])==set(lock["payload_sha256"])
assert att["kernel_abi"]==rows["kernel"]
for p in lock["packages"]:
    name=p["name"];ap=att["packages"][name]
    if first_party and name in migration['packages']:
        assert name not in rows and migration['packages'][name]['version']==ap['version'],name
        assert ap['archive_sha256']==p['sha256'],name
    else: assert rows.get(name)==ap["version"],name
    if name in lock["metacubex_geodata"]["assets"]:
        data=lock["metacubex_geodata"]["assets"][name]
        assert ap["source"]=="pinned-metacubex" and ap["version"]==lock["metacubex_geodata"]["version"] and re.fullmatch("[0-9a-f]{64}",ap["archive_sha256"]),name
        path=root/"usr/share/ponwrt/geodata"/data["name"].replace(".dat",".json")
        assert json.loads(path.read_text())=={"source":"MetaCubeX","date":lock["metacubex_geodata"]["release_epoch"],"sha256":data["sha256"],"size":data["size"]}
        assert (root/"usr/share/licenses"/name/"NOTICE").is_file()
        for lic,digest in lock["metacubex_geodata"]["license_sha256"].items():
            assert hashlib.sha256((root/"usr/share/licenses"/name/lic).read_bytes()).hexdigest()==digest,lic
        path=root/"usr/share/dae"/data["name"]
        assert path.is_symlink() and str(path.readlink())=="../v2ray/"+data["name"],path
    elif ap["source"]=="ponwrt-base":
        assert name in helpers and re.fullmatch("[0-9a-f]{64}",ap["archive_sha256"])
    else:
        assert ap=={"version":p["version"],"source":"pinned-official","archive_sha256":p["sha256"]},name
for rel,h in lock["payload_sha256"].items():
    helper={"usr/bin/util-linux-flock":"flock","usr/libexec/timeout-coreutils":"coreutils-timeout"}.get(rel)
    actual=att["payload_sha256"][rel]
    geodata=next((x for x in lock["metacubex_geodata"]["assets"].values() if rel=="usr/share/v2ray/"+x["name"]),None)
    if geodata:
        assert actual==geodata["sha256"] and (root/rel).stat().st_size==geodata["size"],rel
    elif not helper or att["packages"][helper]["source"]!="ponwrt-base":
        assert actual==h,rel
    if first_party and rel in ("usr/libexec/daeuniverse-pkg","www/luci-static/resources/daeuniverse/service.js","www/luci-static/resources/view/dae/main.js"):
        # These three actual UI/helper payloads were reviewed in the service
        # migration; old signed official archive remains exact staging input.
        actual=migration['ownership'][rel]['installed_sha256']
    if rows.get("ponwrt-ui-services")=="3.2.0-r11" and rel in OVERRIDES:
        owner,_=OVERRIDES[rel];override=att['guard_overrides'][rel]
        assert override['owner']==owner and override['source_sha256']==h and override['mode']=='0644'
        actual=override['sha256']
    with (root/rel).open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==actual,rel
for n in ("kernel","kmod-sched-core","kmod-sched-bpf","kmod-veth","vmlinux-btf-builtin","zerotier") + (("ponwrt-ui-services","ponwrt-ui-system") if first_party else ("luci-app-zerotier","luci-app-ponwrt-update")):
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
print("PASS preinstalled DAE exact packages, disabled and neutral config, tagged feed and optional Lucky key, legacy services absent")
