#!/usr/bin/env python3
"""Fail-closed publication gate for formal proxy/OpenClash/restore images."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import sys

def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def verify(repo, artifacts, expected, runs, output):
    repo,artifacts=Path(repo),Path(artifacts)
    # This source candidate removes former ROM-default services; already
    # deployed updaters cannot see a migration gate on their first hop.
    # Deliberately forbid formal promotion until a separately approved and
    # hardware-tested migration/release policy replaces this guard.
    if (repo/"tools/dae-preinstall/inputs.json").is_file():
        raise RuntimeError("DAE core migration is source-only; automatic formal release is not authorized")
    cfg=json.loads((repo/"tools/apk-proxy/test-inputs.json").read_text())
    npu=json.loads((repo/"tools/npu/inputs.json").read_text())
    policy=json.loads((repo/"tools/apk-proxy/capacity-policy.json").read_text())
    luci=json.loads((repo/"sources.lock.json").read_text())["feeds"]["luci"]["commit"]
    cachelib=module("cache",repo/"tools/luci-cache-version.py")
    caplib=module("capacity",repo/"tools/apk-proxy/capacity-check.py")
    locks={"sources.lock.json":digest(repo/"sources.lock.json"),"lucky-feed.json":digest(repo/"lucky-feed.json"),"proxy-inputs.json":digest(repo/"tools/apk-proxy/test-inputs.json"),"public-source-fetch":digest(repo/"tools/fetch-pinned-github.sh")}
    locks.update({f"npu-{f}":digest(repo/"tools/npu"/f) for f in ("inputs.json","prepare.py","safe-controls.patch","advanced.sh","stress.sh","stress-integrate.py","stress-view.js","zh_Hans.po","package.sh")})
    expected_pairs={(x["soc"],x["device"]) for x in expected["include"]}
    assert len(expected_pairs)==len(expected["include"])
    records={}
    for version_file in sorted(artifacts.glob("*/version.json")):
        folder=version_file.parent
        assert not (folder/"test-version.json").exists()
        info=json.loads(version_file.read_text());qa=json.loads((folder/"firmware-qa.json").read_text())
        device=info["device"];soc=info["target"];pair=(soc,device)
        assert pair in expected_pairs and device not in records
        assert qa["schema"]==1 and qa["device"]==device and qa["soc"]==soc and qa["pin"]==info["commit"]
        run_id=str(qa["run_id"]);attempt=str(qa["run_attempt"])
        assert re.fullmatch(r"\d+",run_id) and re.fullmatch(r"\d+",attempt) and run_id in runs
        assert qa["source_sha"]==runs[run_id]["sha"]
        assert folder.name==f"ponwrt-{device}-{soc}-{run_id}-{attempt}"
        assert info["version"].endswith(f"-{run_id}-{attempt}")
        assert qa["apk_version"]==cfg["apk_version"] and qa["openclash_version"]==cfg["openclash"]["version"]
        assert qa["mihomo_version"]==cfg["openclash"]["core_version"] and qa["core_sha256"]==cfg["openclash"]["core_sha256"]
        manifest,=folder.glob("*.manifest")
        packages=dict(line.split(" - ",1) for line in manifest.read_text().splitlines() if line.strip())
        assert packages["apk-openssl"]==cfg["apk_version"] and packages["luci-app-openclash"]==cfg["openclash"]["version"]
        assert packages["luci-app-airoha-npu"]==npu["version"]==qa["npu_version"]
        assert qa["npu_commit"]==npu["commit"] and qa["npu_source_sha256"]==npu["source_sha256"] and qa["npu_translation_sha256"]==npu["translation_sha256"]
        assert not any(x=="nlbwmon" or x=="luci-app-nlbwmon" or x.startswith("luci-i18n-nlbwmon-") for x in packages)
        assert {"bash","ruby","ruby-yaml","unzip","dnsmasq-full","kmod-tun","luci-app-ponwrt-update"}<=packages.keys()
        k_lines=sorted(l for l in manifest.read_text().splitlines() if l.startswith("kernel ") or l.startswith("kmod-"))
        k_hash=hashlib.sha256(("\n".join(k_lines)+"\n").encode()).hexdigest()
        assert qa["kernel_kmods_sha256"]==k_hash
        if runs[run_id]["workflow"]==".github/workflows/reassemble.yml":
            assert qa["kernel_reused"] is True and qa["previous_kernel_kmods_sha256"]==k_hash
        image=folder/info["file"]
        assert digest(image)==info["sha256"]==qa["files"][info["file"]]
        assert packages.get("kernel") and info["kernel"]==json.loads((folder/"profiles.json").read_text())["linux_kernel"]["version"]
        cap=caplib.check(policy,device,folder)
        assert json.loads((folder/"capacity.json").read_text())==cap
        cache=json.loads((folder/"luci-resource-version.json").read_text())
        assert cache["pin"]==luci and cache["locks"]==locks and qa["luci_generation"]==cache["generation"]
        assert cachelib.generation(luci,cache["files"],locks)==cache["generation"]
        for rel in cachelib.REQUIRED:
            assert rel in cache["files"],rel
        for rel in ("www/luci-static/resources/view/airoha_npu/status.js","usr/libexec/rpcd/luci.airoha_npu","usr/share/luci/menu.d/luci-app-airoha-npu.json","usr/share/rpcd/acl.d/luci-app-airoha-npu.json","usr/lib/lua/luci/i18n/airoha-npu.zh-cn.lmo"):
            assert rel in cache["files"],rel
        assert cache["files"]["usr/lib/lua/luci/i18n/airoha-npu.zh-cn.lmo"]==npu["translation_sha256"]
        for rel in ("usr/bin/ponwrt-update-check","usr/libexec/ponwrt-package-restore","etc/init.d/ponwrt-package-restore","lib/upgrade/keep.d/ponwrt-update","usr/share/rpcd/acl.d/luci-app-ponwrt-update.json"):
            assert cache["files"][rel]==digest(repo/"overlay"/rel),rel
        arm=(folder/"arm-validation.log").read_text()
        restore=(folder/"restore-validation.log").read_text()
        for line in ("PASS real ARM64 APK HTTPS CONNECT, HTTP GET","PASS real ARM64 APK direct fallback","PASS real ARM64 APK: proxy HTTPS CONNECT","PASS actual ARM64 Mihomo v1.19.36, OpenClash first boot and disabled service guard","PASS actual ARM64 Airoha NPU gated RPC"):
            assert line in arm,line
        for line in ("PASS actual online updater opt-in/unchecked/failed verification","PASS first boot bounded proxy+direct failure","PASS actual signed per-package restore","PASS explicit retry, queue completed without reinstall"):
            assert line in restore,line
        if device!="nokia_xg-040g-mf":
            assert "PASS preflash UBI capacity gate excludes protected volumes" in restore
        web=(folder/"web-validation.log").read_text()
        assert f"PASS actual firmware ARM64 uhttpd static resources 200: {cache['generation']}" in web
        assert "PASS uhttpd 0600 negative control -> 403, restored 0644 -> 200" in web
        assert "PASS actual ARM64 first boot defaults: fresh/clean" in web
        assert "PASS actual ARM64 keep-config defaults: sysupgrade.tgz and tmp/sysupgrade.tar; legacy theme registration" in web
        names={info["file"],manifest.name,"capacity.json","luci-resource-version.json","arm-validation.log","restore-validation.log","web-validation.log"}
        assert set(qa["files"])==names
        for name,h in qa["files"].items():
            assert Path(name).name==name and digest(folder/name)==h
        sums=dict(line.split("  ",1)[::-1] for line in (folder/"sha256sums").read_text().splitlines())
        for name in names|{"version.json","firmware-qa.json","lucky-public.pem","lucky-feed.json","luci-unmanaged-addresses.patch","profiles.json"}:
            assert sums[name]==digest(folder/name),name
        records[device]={"device":device,"soc":soc,"file":info["file"],"sha256":info["sha256"],"bytes":image.stat().st_size,
                         "capacity":cap,"kernel_kmods_sha256":k_hash,"kernel_reused":qa["kernel_reused"],"luci_generation":cache["generation"],
                         "apk_version":qa["apk_version"],"openclash_version":qa["openclash_version"],"mihomo_version":qa["mihomo_version"],"npu_version":qa["npu_version"],"npu_commit":qa["npu_commit"],
                         "source_run":run_id,"attempt":attempt,"source_sha":qa["source_sha"],"luci_static_http_verified":True,"keep_config_verified":True}
    assert {(v["soc"],v["device"]) for v in records.values()}==expected_pairs,(len(records),len(expected_pairs))
    Path(output).write_text(json.dumps({"schema":1,"device_count":len(records),"devices":records},indent=2,sort_keys=True)+"\n")
    print("PASS formal per-device release evidence",len(records),"models")

if __name__=="__main__":
    repo,artifacts,matrix,runs,output=sys.argv[1:]
    verify(repo,artifacts,json.loads(matrix),json.loads(Path(runs).read_text()),output)
