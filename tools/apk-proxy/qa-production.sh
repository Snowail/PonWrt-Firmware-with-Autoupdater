#!/usr/bin/env bash
# Formal per-model gate. Only disposable chroots and signed APK fixtures;
# no real hardware flashing, no production signing key.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
work=${WORK_DIR:-$HOME/imagebuilder-work}
out=${OUT_DIR:-$HOME/out}
host_apk="$work/ib/staging_dir/host/bin/apk"
rootfs=$(cat "$work/test-rootfs-path")
test -x "$host_apk" && test -d "$rootfs"
feed="$work/lucky-reuse/feed"
if [[ ! -s "$feed/packages.adb" ]]; then
    # Fresh full builds already contain Lucky's pinned packages; still test
    # consumers against the real independently signed public feed.
    stage="$work/lucky-qa"; feed="$stage/feed"
    mkdir -p "$feed" "$stage/root/etc/apk/keys" "$stage/root/etc/apk/repositories.d" "$stage/root/var/cache/apk"
    cp "$rootfs/etc/apk/keys/ponwrt-lucky-v1.pem" "$stage/root/etc/apk/keys/"
    url=$(jq -er '.base_url+"/packages.adb"' "$repo/lucky-feed.json")
    printf '%s\n' "$url" > "$stage/root/etc/apk/repositories.d/test.list"
    curl -fsSL --retry 5 --retry-all-errors "$url" -o "$feed/packages.adb"
    "$host_apk" --keys-dir "$stage/root/etc/apk/keys" verify "$feed/packages.adb"
    client=("$host_apk" --root "$stage/root" --arch aarch64_cortex-a53)
    "${client[@]}" add --initdb --usermode
    fetched=0
    for delay in 0 3 10 20; do
        sleep "$delay"; rm -f "$feed"/*.apk
        if "${client[@]}" update --force-refresh && "${client[@]}" fetch --output "$feed" lucky luci-app-lucky luci-i18n-lucky-zh-cn; then fetched=1; break; fi
    done
    [[ "$fetched" == 1 ]]
    for f in "$feed"/*.apk; do "$host_apk" --keys-dir "$stage/root/etc/apk/keys" verify "$f"; done
    [[ $(find "$feed" -name '*.apk' | wc -l) == 3 ]]
fi
previous=""
if [[ "${PONWRT_REUSE_LUCKY_BASE:-0}" == 1 && "${PONWRT_DAE_KERNEL_TEST:-0}" != 1 ]]; then
    # Compare current exact per-model kernel/kmods against the existing
    # official release, not a different SoC or mutable latest URL.
    previous=$(python3 - "$repo/version.json" "$PONWRT_DEVICE" "$PONWRT_SOC" <<'PY'
import json,sys
data=json.load(open(sys.argv[1])); item=data["devices"][sys.argv[2]]
assert item["target"]==sys.argv[3]
base=f"https://github.com/Snowail/PonWrt-Firmware-with-Autoupdater/releases/download/{data['version']}/"
assert item["download_url"]==base+item["file"]
print(base+f"ponwrt-airoha-{sys.argv[3]}-{sys.argv[2]}.manifest")
PY
)
    curl -fsSL --retry 5 --retry-all-errors "$previous" -o "$work/previous.manifest"
    diff -u <(grep -E '^(kernel|kmod-[^ ]+) ' "$work/previous.manifest" | LC_ALL=C sort) <(grep -E '^(kernel|kmod-[^ ]+) ' "$out/"*.manifest | LC_ALL=C sort)
    echo "PASS exact previous kernel and module versions: $PONWRT_SOC/$PONWRT_DEVICE"
fi
baseline=-
original="$work/ib/packages/apk-openssl-3.0.5-r5.apk"
if [[ -f "$original" ]]; then
    "$host_apk" adbdump --format json "$original" | jq -e '.info.name=="apk-openssl" and .info.version=="3.0.5-r5" and .info.arch=="aarch64_cortex-a53"'
    baseline="$work/original-apk"; mkdir "$baseline"
    "$host_apk" --allow-untrusted extract --no-chown --destination "$baseline" "$original"
elif [[ "${PONWRT_REUSE_LUCKY_BASE:-0}" == 1 && "${PONWRT_DAE_KERNEL_TEST:-0}" != 1 ]]; then
    echo "Original r5 baseline missing from reused ImageBuilder"; exit 1
fi
sudo unshare --net -- python3 -u "$repo/tools/apk-proxy/test-arm.py" "$rootfs" "$feed" "$baseline" | tee "$out/arm-validation.log"
sudo unshare --net -- python3 -u "$repo/tools/apk-proxy/test-restore-arm.py" "$rootfs" "$host_apk" | tee "$out/restore-validation.log"
sudo unshare --net -- python3 -u "$repo/tools/apk-proxy/test-web-image.py" "$out" | tee "$out/web-validation.log"
# Attach the immutable evidence to the actual built image, after all tests.
python3 - "$out" "$rootfs" "$work" "$repo" "$previous" <<'PY'
import hashlib,json,os,sys
from pathlib import Path
out,root,work,repo=map(Path,sys.argv[1:5])
previous=sys.argv[5]
def digest(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def kernel_manifest(p):
    lines=sorted(l for l in p.read_text().splitlines() if l.startswith("kernel ") or l.startswith("kmod-"))
    assert lines and any(l.startswith("kernel ") for l in lines)
    return hashlib.sha256(("\n".join(lines)+"\n").encode()).hexdigest()
meta=json.loads((out/"version.json").read_text())
manifest,=out.glob("*.manifest")
cfg=json.loads((repo/"tools/apk-proxy/test-inputs.json").read_text())
npu=json.loads((repo/"tools/npu/inputs.json").read_text())
assert digest(root/"usr/lib/lua/luci/i18n/airoha-npu.zh-cn.lmo")==npu["translation_sha256"]
assert (root/"usr/libexec/rpcd/luci.airoha_npu").is_file()
assert "PASS actual ARM64 Airoha NPU gated RPC" in (out/"arm-validation.log").read_text()
cache=json.loads((out/"luci-resource-version.json").read_text())
if (root/"usr/bin/dae").is_file():
    dl=json.loads((repo/"tools/dae-preinstall/inputs.json").read_text())
    import subprocess
    subprocess.run([sys.executable,str(repo/"tools/dae-preinstall/verify-root.py"),str(root),str(manifest)],check=True)
    assert "PASS actual ARM64 DAE 2.1.3 validate" in (out/"arm-validation.log").read_text()
    runtime=dict(dae_version=next(x["version"] for x in dl["packages"] if x["name"]=="dae"),dae_core_sha256=digest(root/"usr/bin/dae"),dae_inputs_sha256=digest(repo/"tools/dae-preinstall/inputs.json"))
else:
    core=digest(root/"etc/openclash/core/clash_meta")
    assert core==cfg["openclash"]["core_sha256"]
    runtime=dict(openclash_version=cfg["openclash"]["version"],mihomo_version=cfg["openclash"]["core_version"],core_sha256=core)
kernel=kernel_manifest(manifest)
if previous:
    assert kernel==kernel_manifest(work/"previous.manifest")
files=[meta["file"],manifest.name,"capacity.json","luci-resource-version.json","arm-validation.log","restore-validation.log","web-validation.log"]
doc=dict(schema=1,device=meta["device"],soc=meta["target"],pin=meta["commit"],source_sha=os.environ["GITHUB_SHA"],
         run_id=os.environ["GITHUB_RUN_ID"],run_attempt=os.environ["GITHUB_RUN_ATTEMPT"],
         apk_version=cfg["apk_version"],**runtime,npu_version=npu["version"],npu_commit=npu["commit"],npu_source_sha256=npu["source_sha256"],npu_translation_sha256=npu["translation_sha256"],luci_generation=cache["generation"],kernel_kmods_sha256=kernel,kernel_reused=bool(previous),
         previous_kernel_kmods_sha256=kernel if previous else None,previous_manifest=previous or None,
         files={n:digest(out/n) for n in files})
assert doc["files"][meta["file"]]==meta["sha256"]
(out/"firmware-qa.json").write_text(json.dumps(doc,indent=2,sort_keys=True)+"\n")
print("PASS formal artifact QA",meta["device"],meta["sha256"],cache["generation"])
PY
(cd "$out"; sha256sum arm-validation.log restore-validation.log web-validation.log firmware-qa.json >> sha256sums; sha256sum -c sha256sums)
