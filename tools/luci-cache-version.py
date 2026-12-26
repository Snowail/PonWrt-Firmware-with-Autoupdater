#!/usr/bin/env python3
"""Derive LuCI's cache generation from locked sources and final overlay bytes."""
import argparse
import hashlib
import json
from pathlib import Path
import re

HEADER = "usr/share/ucode/luci/template/header.ut"
MARKER = b"luci.js?v={# PKG_VERSION #}"
TIMESTAMP = b"-{{ pkgs_update_time }}"
# All LuCI-facing overlay resources, templates, rpc ACLs/menu data and UI backend.
DIRS = ("www", "usr/share/ucode/luci", "usr/lib/lua/luci", "usr/share/luci",
        "usr/share/rpcd/acl.d")
EXTRA = ("usr/bin/ponwrt-update-check", "usr/libexec/ponwrt-package-restore",
         "etc/init.d/ponwrt-package-restore", "lib/upgrade/keep.d/ponwrt-update",
         "usr/libexec/rpcd/luci.airoha_npu", "usr/libexec/rpcd/ponwrt.local",
         "usr/libexec/rpcd/ponwrt.setup", "usr/libexec/rpcd/ponwrt.gameblock", "usr/libexec/ponwrt-gameblock.lua",
         "usr/libexec/daeuniverse-pkg", "usr/share/ponwrt/dae-packages.json",
         "usr/bin/ddns", "etc/init.d/xfrpc",
         "usr/sbin/ponwrt-uboot", "usr/share/ponwrt/uboot/trust.conf",
         "usr/share/ponwrt/uboot/verify-fip.lua")
REQUIRED = (HEADER, "www/luci-static/resources/view/network/interfaces.js",
            "www/luci-static/resources/view/system/flash.js",
            "www/luci-static/resources/view/package-manager.js",
            "usr/share/rpcd/acl.d/luci-app-ponwrt-update.json")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def overlay_entries(root):
    files = {}
    for name in DIRS:
        parent = root / name
        for item in parent.rglob("*") if parent.is_dir() else ():
            if item.is_symlink():
                raise ValueError(f"Unexpected symlink in LuCI overlay: {item.relative_to(root)}")
            if item.is_file():
                files[item.relative_to(root).as_posix()] = sha(item.read_bytes())
    for name in EXTRA:
        if (root / name).is_file():
            files[name] = sha((root / name).read_bytes())
    for name in REQUIRED:
        if name not in files:
            raise ValueError(f"Missing required LuCI resource: {name}")
    return dict(sorted(files.items()))


def locks_entries(locks):
    result = {}
    for name, path in locks.items():
        if not re.fullmatch(r"[\w.-]+", name):
            raise ValueError("Unexpected lock label")
        result[name] = sha(Path(path).read_bytes())
    return dict(sorted(result.items()))


def generation(pin, files, locks):
    if not re.fullmatch(r"[0-9a-f]{40}", pin):
        raise ValueError("Invalid pinned LuCI commit")
    # Stable path names, stable order, content only. No timestamp or absolute
    # workspace paths. Header input is the unversioned template (no recursion).
    d = hashlib.sha256(pin.encode())
    for category, entries in (("overlay", files), ("lock", locks)):
        for name, digest in sorted(entries.items()):
            d.update(category.encode()+b"\0"+name.encode()+b"\0"+bytes.fromhex(digest))
    return "pon-"+d.hexdigest()[:16]


def generate(root, pin, locks):
    root = Path(root)
    header = root / HEADER
    template = header.read_bytes()
    if template.count(MARKER) != 1 or template.count(MARKER+TIMESTAMP) != 1:
        raise ValueError("Unexpected LuCI header version marker")
    files = overlay_entries(root)
    pinned = locks_entries(locks)
    token = generation(pin, files, pinned)
    header.write_bytes(template.replace(MARKER, b"luci.js?v="+token.encode()))
    return {"pin": pin, "generation": token, "files": files, "locks": pinned}


def verify(root, document, locks):
    root = Path(root)
    pinned = locks_entries(locks)
    if pinned != document["locks"]:
        raise ValueError("LuCI resource input lock changed during assembly")
    actual = {}
    token = document["generation"]
    if not re.fullmatch(r"pon-[0-9a-f]{16}", token):
        raise ValueError("Invalid LuCI generation format")
    stamped = b"luci.js?v="+token.encode()
    for name in document["files"]:
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("Unsafe resource manifest path")
        f = root / rel
        if not f.is_file() or f.is_symlink():
            raise ValueError(f"Installed LuCI resource missing: {name}")
        data = f.read_bytes()
        if name == HEADER:
            if data.count(stamped) != 1 or data.count(stamped+TIMESTAMP) != 1 or MARKER in data:
                raise ValueError("Installed LuCI header generation mismatch")
            data = data.replace(stamped, MARKER)
        actual[name] = sha(data)
    if actual != document["files"] or generation(document["pin"], actual, pinned) != token:
        raise ValueError("Installed LuCI resources do not match generated cache version")
    return token


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["generate","verify"])
    p.add_argument("root", type=Path)
    p.add_argument("manifest", type=Path)
    p.add_argument("--pin")
    p.add_argument("--lock", action="append", default=[])
    args = p.parse_args()
    locks = dict(v.split("=",1) for v in args.lock)
    if args.action == "generate":
        doc = generate(args.root,args.pin,locks)
        args.manifest.write_text(json.dumps(doc,indent=2,sort_keys=True)+"\n")
        print(doc["generation"])
    else:
        doc = json.loads(args.manifest.read_text())
        if args.pin is not None and args.pin != doc["pin"]:
            raise ValueError("LuCI pin changed during generation")
        print("Verified installed LuCI resource version:",verify(args.root,doc,locks))


if __name__ == "__main__":
    main()
