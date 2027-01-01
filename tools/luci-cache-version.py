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
GRAPHITE = "usr/share/ucode/luci/template/themes/ponwrt/header.ut"
GRAPHITE_MARKER = b"{# PONWRT_UI_VERSION #}"
# All LuCI-facing overlay resources, templates, rpc ACLs/menu data and UI backend.
DIRS = ("www", "usr/share/ucode/luci", "usr/lib/lua/luci", "usr/share/luci",
        "usr/share/rpcd/acl.d")
EXTRA = ("usr/share/ponwrt/retired-ui-packages.txt", "usr/bin/ponwrt-update-check", "usr/libexec/ponwrt-package-restore",
         "etc/init.d/ponwrt-package-restore", "lib/upgrade/keep.d/ponwrt-update",
         "usr/libexec/rpcd/ponwrt.calibration", "usr/libexec/ponwrt-calibration.lua", "usr/libexec/airoha-pon-data", "usr/libexec/pon-board-identity",
         "usr/libexec/ponwrt-rpc-args.lua", "usr/libexec/ponwrt-dns-sync", "etc/init.d/ponwrt-dns", "etc/hotplug.d/iface/90-ponwrt-dns", "etc/uci-defaults/96-ponwrt-smartdns", "etc/ponwrt-smartdns-empty.resolv", "etc/ponwrt-smartdns-failclosed.conf", "usr/libexec/rpcd/ponwrt.connections", "usr/libexec/rpcd/ponwrt.topology", "usr/libexec/rpcd/ponwrt.ui", "usr/libexec/package-manager-call", "usr/libexec/rpcd/ponwrt.wanvlan", "usr/libexec/rpcd/ponwrt.diagnostics", "usr/libexec/ponwrt-wanvlan.lua", "usr/lib/lua/luci/ponwrt_registration.lua", "usr/libexec/ponwrt-diagnostics.lua",
         "usr/libexec/rpcd/luci.airoha_npu", "usr/libexec/rpcd/ponwrt.local",
         "usr/libexec/rpcd/ponwrt.setup", "usr/libexec/rpcd/ponwrt.gameblock", "usr/libexec/ponwrt-gameblock.lua", "etc/init.d/ponwrt-gameblock", "etc/uci-defaults/58-ponwrt-gameblock", "lib/upgrade/keep.d/ponwrt-gameblock",
         "usr/libexec/rpcd/ponwrt.account", "usr/libexec/rpcd/ponwrt.storage", "usr/libexec/rpcd/ponwrt.disks", "usr/libexec/ponwrt-disks-worker.lua", "usr/libexec/rpcd/ponwrt.zerotier", "usr/libexec/ponwrt-zerotier.lua",
         "usr/libexec/rpcd/ponwrt.fileshare", "usr/libexec/ponwrt-fileshare-run", "usr/libexec/ponwrt-fileshare-engine", "usr/share/ponwrt/fileshare-provider.json",
         "usr/libexec/rpcd/ponwrt.tls", "usr/libexec/ponwrt-tls.lua", "usr/libexec/ponwrt-tls-control",
         "etc/init.d/ponwrt-tls", "etc/init.d/uhttpd", "etc/uci-defaults/93-ponwrt-tls", "etc/hotplug.d/iface/95-ponwrt-tls", "etc/hotplug.d/ntp/95-ponwrt-tls", "lib/upgrade/ponwrt-tls.sh",
         "etc/config/ponwrt_fileshare", "etc/config/vsftpd", "etc/config/ksmbd", "etc/init.d/vsftpd", "etc/init.d/ksmbd", "etc/uci-defaults/98-ponwrt-fileshare-user",
         "etc/uci-defaults/55-ponwrt-zerotier", "etc/uci-defaults/91-ponwrt-router-name", "etc/config/smartdns", "usr/libexec/rpcd/ponwrt.smartdns",
         "usr/libexec/daeuniverse-pkg", "usr/libexec/rpcd/ponwrt.dae_guard", "usr/share/ponwrt/dae-packages.json",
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
    if GRAPHITE in files:
        theme=(root/GRAPHITE).read_bytes()
        if theme.count(GRAPHITE_MARKER)!=2: raise ValueError("Unexpected Graphite version marker")
        (root/GRAPHITE).write_bytes(theme.replace(GRAPHITE_MARKER,token.encode()))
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
        if name == GRAPHITE:
            if data.count(token.encode())!=2 or GRAPHITE_MARKER in data: raise ValueError("Graphite CSS/favicon generation mismatch")
            data=data.replace(token.encode(),GRAPHITE_MARKER)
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
