#!/usr/bin/env python3
"""Conservative formal image-size gate, separate from device metadata checks."""
import json
from pathlib import Path
import sys
import tarfile

def check(policy, device, folder):
    config=policy["devices"].get(device)
    if config is None:
        raise ValueError(f"No reviewed capacity policy for {device}")
    folder=Path(folder);metadata=json.loads((folder/"version.json").read_text())
    assert metadata["device"]==device
    image=folder/metadata["file"]
    limit=policy["sysupgrade_budget_bytes"]
    known=config["raw_bytes"]
    if known is not None:
        limit=min(limit,known-policy["reserved_nominal_bytes"])
    if not image.is_file() or not 0<image.stat().st_size<=limit:
        raise ValueError(f"{device}: sysupgrade image exceeds conservative {limit}-byte limit")
    if device=="nokia_xg-040g-mf":
        if image.suffix!=".bin":
            raise ValueError("Expected stock Nokia MF sysupgrade tar")
        with tarfile.open(image,"r:*") as archive:
            kernel=[m for m in archive.getmembers() if m.isfile() and Path(m.name).name=="kernel"]
            rootfs=[m for m in archive.getmembers() if m.isfile() and Path(m.name).name=="root"]
        if len(kernel)!=1 or len(rootfs)!=1 or not 0<kernel[0].size<=config["kernel_bytes"] or not 0<rootfs[0].size<=limit:
            raise ValueError("Stock MF fixed kernel or rootfs partition limit exceeded")
    assets={}
    for file in folder.glob("*.bin"):
        if file==image: continue
        if file.name.endswith("-factory-kernel.bin"):
            cap=config.get("kernel_bytes",limit)
        elif file.name.endswith("-factory-rootfs.bin"):
            cap=known-policy["reserved_nominal_bytes"] if known else limit
        else:
            cap=limit
        if not 0<file.stat().st_size<=cap:
            raise ValueError(f"{device}: oversized {file.name}")
        assets[file.name]=file.stat().st_size
    result={"device":device,"sysupgrade_bytes":image.stat().st_size,"sysupgrade_limit_bytes":limit,
            "layout":config["layout"],"known_raw_capacity_bytes":known,"other_assets_bytes":assets}
    if device=="nokia_xg-040g-mf":
        result.update(kernel_bytes=kernel[0].size,kernel_limit_bytes=config["kernel_bytes"],rootfs_bytes=rootfs[0].size)
    return result

if __name__=="__main__":
    policy, device, folder, output=sys.argv[1:]
    result=check(json.loads(Path(policy).read_text()),device,folder)
    Path(output).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print("PASS capacity gate",json.dumps(result,sort_keys=True))
