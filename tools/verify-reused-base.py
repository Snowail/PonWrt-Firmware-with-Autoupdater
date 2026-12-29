"""Validate known ABI-compatible, checksum-verified older base artifact metadata."""
import json
import os
import re
import sys
from pathlib import Path

repo, base, diag = map(Path, sys.argv[1:4])
soc, pin, expected_run, expected_commit = sys.argv[4:8]
old = json.loads((diag / "sources.lock.json").read_text())
new = json.loads((repo / "sources.lock.json").read_text())
assert old["feeds"].pop("lucky")["commit"] == "91b506627c1d81fa323816e3aeafcbde493d03a9"
assert new["feeds"].pop("lucky")["commit"] == "6a45642e369c70d8eb4ecb7aba092e2787d42dfb"
assert old == new, "Other source/feed changed; cannot reuse"
workflow = dict(line.split("=",1) for line in (diag / "workflow.txt").read_text().splitlines())
assert workflow == {"run":expected_run,"commit":expected_commit}, "Wrong diagnostic import"
cfg = (diag / ".config").read_text().splitlines()
assert "CONFIG_TARGET_ARCH_PACKAGES=\"aarch64_cortex-a53\"" in cfg
assert f"CONFIG_TARGET_airoha_{soc}=y" in cfg
assert "CONFIG_IB_STANDALONE=y" in cfg and "CONFIG_SIGNATURE_CHECK=y" in cfg
meta=json.loads((base / "base.json").read_text())
assert meta["soc"]==soc and meta["commit"]==pin
devices={m[1] for s in cfg if (m:=re.fullmatch(rf"CONFIG_TARGET_DEVICE_airoha_{soc}_DEVICE_(.+)=y",s))}
assert devices==set(meta["devices"])
selected={m[1] for s in cfg if (m:=re.fullmatch(r"CONFIG_PACKAGE_(.+)=y",s))}
assert selected==set((base / "packages.txt").read_text().splitlines())
required=set((repo/"public-packages.txt").read_text().split())
if os.environ.get("PONWRT_LUCKY_IPTV_TEST")=="1":
    assert os.environ.get("GITHUB_REF")=="refs/heads/lucky-iptv-dae-test"
    external={p["name"] for p in json.loads((repo/"tools/iptv/inputs.json").read_text())["packages"]}
    assert required-selected <= external
else:
    assert required <= selected
if soc=="an7583":
    assert any("CONFIG_PACKAGE_kmod-airoha-paged-bosa="+mode in cfg for mode in ("m", "y"))
print(f"PASS reuse provenance: {soc}, {len(devices)} profiles, {pin}, locked non-Lucky sources, target package ABI and exact selection.")
