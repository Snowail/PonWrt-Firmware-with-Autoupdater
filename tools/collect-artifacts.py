#!/usr/bin/env python3
"""Fail closed: only publish exact device images with verified hashes and packages."""
import hashlib
import fnmatch
import json
import os
import re
import shutil
import sys
from pathlib import Path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def collect(mode, source, output, soc, device):
    source, output = Path(source), Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output directory must be empty")
    files = []
    if mode == "packages":
        for name in ("luci-app-ponwrt-update", "curl", "jsonfilter"):
            # APK uses name-version; legacy IPK uses name_version.
            matches = [p for p in (source / "bin/packages").rglob("*") if p.is_file()
                       and re.fullmatch(re.escape(name) + r"(?:-[0-9].*\.apk|_[0-9].*\.ipk)", p.name)]
            if len(matches) != 1:
                raise ValueError(f"Expected one {name} package, found {matches}")
            files.extend(matches)
        metadata = None
    elif mode in ("firmware", "imagebuilder"):
        binary = source / "bin/targets/airoha" / soc
        prefix = f"ponwrt-airoha-{soc}-{device}"
        profiles = json.loads((binary / "profiles.json").read_text())
        profile = profiles["profiles"][device]
        sysupgrade = f"{prefix}-squashfs-sysupgrade"
        names = [image["name"] for image in profile["images"]]
        candidates = [name for name in names if name in (sysupgrade + ".bin", sysupgrade + ".itb")]
        if len(candidates) != 1:
            raise ValueError(f"Missing image or ambiguous sysupgrade: {device}")
        images = [binary / candidates[0]]
        if mode == "firmware" and candidates[0].endswith(".itb"):
            images.append(binary / f"{prefix}-initramfs-recovery.itb")
        for name in names:
            if mode == "imagebuilder" and "initramfs" in name:
                continue
            if (name.startswith(prefix + "-") and re.fullmatch(r"[a-zA-Z0-9_.-]+\.(bin|itb)", name)
                    and binary / name not in images):
                images.append(binary / name)
        checksums = {}
        for line in (binary / "sha256sums").read_text().splitlines():
            match = re.fullmatch(r"([0-9a-f]{64})\s+\*?(.+)", line)
            if match:
                checksums[match[2]] = match[1]
        for path in images:
            if not path.is_file() or path.stat().st_size == 0:
                raise ValueError(f"Missing image: {path.name}")
            if checksums.get(path.name) != digest(path):
                raise ValueError(f"SHA256 mismatch: {path.name}")
        manifest = binary / f"{prefix}.manifest"
        if not manifest.is_file():
            # Multi-profile OpenWrt writes IMG_PREFIX.manifest without a device
            # suffix. Only accept it when this build contains exactly our device.
            if set(profiles["profiles"]) != {device}:
                raise ValueError("Target-level manifest requires exactly one device profile")
            manifest = binary / f"ponwrt-airoha-{soc}.manifest"
        if not manifest.is_file():
            raise ValueError(f"Missing package manifest: {manifest.name}")
        packages = {line.split()[0] for line in manifest.read_text().splitlines() if line.strip()}
        if soc == "an7583" and device in {"fiberhome_hg5380a-ubi", "fiberhome_hg5580a-ubi"}:
            if "kmod-airoha-paged-bosa" not in packages:
                raise ValueError("Missing required kmod-airoha-paged-bosa")
        excluded = (Path(__file__).resolve().parents[1] / "excluded-packages.txt").read_text().split()
        forbidden = {name for name in packages if any(fnmatch.fnmatchcase(name, pattern) for pattern in excluded)}
        if forbidden:
            raise ValueError(f"Excluded packages present: {sorted(forbidden)}")
        required = ({"ponwrt-ui","ponwrt-ui-system","ponwrt-ui-network","ponwrt-ui-services","ponwrt-ui-hardware","curl","jsonfilter","ca-bundle"}
                    if mode == "imagebuilder" and os.environ.get("PONWRT_FIRST_PARTY_UI") == "1"
                    else {"luci-app-ponwrt-update", "curl", "jsonfilter", "ca-bundle", "luci-mod-system"})
        if mode == "imagebuilder" and os.environ.get("PONWRT_DUAL_UI") == "1":
            required |= {"ponwrt-ui","ponwrt-ui-network","ponwrt-ui-services","ponwrt-ui-system","luci-app-airoha-npu","luci-mod-admin-full","ponwrt-firmware-lock"}
        if required - packages:
            raise ValueError(f"Missing image packages: {sorted(required - packages)}")
        advertised = {image["name"]: image["sha256"] for image in profile["images"]}
        for path in images:
            if advertised.get(path.name) != digest(path):
                raise ValueError(f"Profile image mismatch: {path.name}")
        version = source / "files/etc/ponwrt-version"
        info = dict(line.split("=", 1) for line in version.read_text().splitlines() if "=" in line)
        if info.get("device") != device or info.get("target") != soc:
            raise ValueError("Embedded device/target mismatch")
        if not re.fullmatch(r"[0-9a-f]{40}", info.get("commit", "")) or not re.fullmatch(r"[0-9]{8}-[0-9]{6}", info.get("built", "")):
            raise ValueError("Invalid embedded version")
        build_id = os.environ.get("GITHUB_RUN_ID", "local") + "-" + os.environ.get("GITHUB_RUN_ATTEMPT", "1")
        tag = f"{device}-{info['built']}-{build_id}"
        repo = os.environ.get("GITHUB_REPOSITORY", "Snowail/PonWrt-Graphite")
        metadata = dict(version=tag, device=device, target=soc, commit=info["commit"], built=info["built"],
                        file=images[0].name, sha256=digest(images[0]), notes="automated build",
                        download_url=f"https://github.com/{repo}/releases/download/{tag}/{images[0].name}")
        for field in ("kernel", "upstream_time", "display_version", "graphite_version"):
            if field in info:
                metadata[field] = info[field]
        # A required U-Boot dependency originates in the actual native
        # sysupgrade image metadata, not an editable release-note string.
        if "minimum_uboot" in info:
            required = info["minimum_uboot"]
            if not re.fullmatch(r"(?:0|[1-9][0-9]{0,3})\.(?:0|[1-9][0-9]{0,3})\.(?:0|[1-9][0-9]{0,3})", required):
                raise ValueError("Invalid minimum U-Boot version")
            import subprocess, tempfile
            with tempfile.TemporaryDirectory() as td:
                meta = Path(td) / "metadata.json"
                subprocess.run(["fwtool","-q","-i",str(meta),str(images[0])], check=True)
                if json.loads(meta.read_text()).get("minimum_uboot") != required:
                    raise ValueError("Firmware image and catalog U-Boot dependency differ")
            metadata["minimum_uboot"] = required
        files = images + [manifest, version, binary / "profiles.json"]
    else:
        raise ValueError(f"Unknown mode: {mode}")
    # Do not create a publishable output until all validation has passed.
    output.mkdir(parents=True, exist_ok=True)
    for path in files:
        shutil.copy2(path, output / path.name)
    if metadata:
        (output / "version.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    (output / "sha256sums").write_text("".join(
        f"{digest(path)}  {path.name}\n" for path in sorted(output.iterdir()) if path.is_file()), encoding="utf-8")


if __name__ == "__main__":
    collect(*sys.argv[1:])
