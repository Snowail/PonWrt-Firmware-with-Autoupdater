#!/usr/bin/env python3
"""Generate an APK3 dependency lock from the solver-selected firmware owners.

The APK3 signed index hashes are SHA256 ADB identities. apk-tools 3.0.5 uses
their first 160 bits (Q1 checksum constraint), not the embedded package info
hash, which is intentionally a different value for locally mkpkg APKs.
"""
import base64, hashlib, json, os, re, subprocess
from pathlib import Path

NAME = "ponwrt-firmware-lock"
# These are firmware-built components and the native Graphite runtime surface,
# not arbitrary dependencies or feed imports. Actual selected versions and
# identities are always derived from verified APKs/indexes below.
CORE = {
    "kernel": "firmware kernel ABI",
    "vmlinux-btf-builtin": "firmware-built BTF package",
    "apk-openssl": "firmware-built APK proxy runtime",
    "rtp2httpd": "commissioned Graphite IPTV relay and service controller",
    "airoha-ponctl": "source-pinned PON identity and authentication control component",
    "airoha-pond": "source-pinned PON mapping recovery component",
    "luci-app-pon": "source-pinned native PON configuration",
    "luci-i18n-pon-zh-cn": "source-pinned PON translations",
    "omcproxy": "source-pinned dual-stack proxy",
    "ponwrt-vlan-probe": "source-pinned native bounded VLAN diagnostic",
    "ponwrt-fileshare-grant": "source-built native bounded directory permission helper",
    "luci-app-ponwrt-update": "firmware updater source package",
    "luci-base": "native Graphite dispatcher/runtime",
    "luci-mod-admin-full": "native Graphite route aggregation",
    "luci-mod-network": "native Graphite network views",
    "luci-mod-status": "native Graphite status views",
    "luci-mod-system": "native Graphite system views",
    "luci-app-package-manager": "native Graphite package management",
}
DERIVED_IPTV = ("luci-app-ponwrt-iptv", "luci-i18n-ponwrt-iptv-zh-cn")

def dump(apk, p):
    return json.loads(subprocess.check_output([str(apk), "adbdump", "--format", "json", str(p)]))

def index_rows(apk, indexes):
    rows = {}
    for ix in indexes:
        for row in dump(apk, ix)["packages"]:
            key = row["name"], row["version"]
            sha = row["hashes"]
            assert re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha), (key, sha)
            # Identical copies in both repositories are fine; ambiguous same
            # name/version with different identity must never silently win.
            assert key not in rows or rows[key] == sha, ("ambiguous archive identity", key)
            rows[key] = sha
    return rows

def identity(sha):
    return "Q1" + base64.b64encode(bytes.fromhex(sha)[:20]).decode("ascii")

def reasons_for(files, selected, packages, firstparty, declared, proxy_stage):
    reasons = {}
    def add(name, why):
        assert name in selected, ("firmware owner not selected", name, why)
        assert name not in {"lucky", "luci-app-lucky", "luci-i18n-lucky-zh-cn"}, name
        reasons.setdefault(name, set()).add(why)
    for name, why in CORE.items():
        if name in selected:
            add(name, why)
    if selected.get("firewall4") == "2026.11.08~3722eadc-r3":
        add("firewall4", "source-proven native dual-WAN PPE firewall guard")
    for name in firstparty:
        add(name, "generated first-party provider")
    for path, name in declared.items():
        add(name, "declared native override: " + path)
    # NPU and IPTV packages have explicit source-derived build receipts.
    np = proxy_stage / "npu/pin.txt"
    if np.is_file():
        name, version = np.read_text().strip().split("=", 1)
        assert selected.get(name) == version
        add(name, "generated NPU provider")
    ip = proxy_stage / "iptv-ui/pins.txt"
    if ip.is_file():
        pins = dict(line.split("=", 1) for line in ip.read_text().splitlines())
        assert set(pins) == set(DERIVED_IPTV)
        for n, v in pins.items():
            assert selected.get(n) == v
            add(n, "generated IPTV provider")
    elif all((proxy_stage / "iptv-ui" / n).is_dir() for n in DERIVED_IPTV):
        # Previous source-built archives had equivalent per-provider payload
        # directories; support audit of that exact staging evidence.
        for n in DERIVED_IPTV:
            add(n, "generated IPTV provider")
    # Scan actual selected archive file ownership, not installed-name regex.
    # Only changed payloads (bytes/mode/link) add a native owner. New overlay
    # paths without an APK owner are not falsely attributed to an unrelated APK.
    staged = {p.relative_to(files).as_posix(): p for p in files.rglob("*")
              if p.is_file() or p.is_symlink()}
    for name, data in packages.items():
        for row in data.get("paths", []):
            for entry in row.get("files", []):
                rel = "/".join(x for x in (row.get("name", ""), entry["name"]) if x)
                p = staged.get(rel)
                if p is None:
                    continue
                sha = entry.get("hash")
                if p.is_symlink():
                    same = entry.get("target") == os.readlink(p)
                elif sha:
                    algo = {40: hashlib.sha1, 64: hashlib.sha256}.get(len(sha))
                    same = bool(algo and algo(p.read_bytes()).hexdigest() == sha
                                and p.stat().st_mode & 0o7777 == entry["acl"]["mode"] & 0o7777)
                else:
                    same = False
                if not same:
                    add(name, "changed native payload: " + rel)
    return {n: sorted(v) for n, v in sorted(reasons.items())}

def stage(ib, feed, files, work, selected, packages, firstparty, declared):
    apk = ib / "staging_dir/host/bin/apk"
    idx = index_rows(apk, (ib/"packages/packages.adb", feed/"packages.adb"))
    reasons = reasons_for(files, selected, packages, firstparty, declared, feed.parent)
    assert {"ponwrt-ui", "luci-base", "luci-mod-network", "luci-mod-status",
            "luci-mod-system", "luci-app-package-manager"} <= reasons.keys()
    rows = [{"name": n, "version": selected[n], "identity": identity(idx[n, selected[n]]),
             "index_hash": idx[n, selected[n]], "reasons": reasons[n]} for n in reasons]
    payload = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    version = "1.0-r%d" % int(hashlib.sha256(payload).hexdigest()[:7], 16)
    manifest = {"schema": 1, "lock": NAME, "version": version, "packages": rows}
    work.mkdir(parents=True, exist_ok=False)
    root = work/"payload"; folder = root/"usr/share/ponwrt"; folder.mkdir(parents=True)
    manifest_file = folder/"firmware-lock.json"
    manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True)+"\n")
    (folder/"firmware-lock.names").write_text("".join(n+"\n" for n in sorted([NAME,*reasons])))
    (folder/"firmware-lock.version").write_text(version+"\n")
    inv = root/"lib/apk/packages"/(NAME+".list"); inv.parent.mkdir(parents=True)
    inv.write_text("".join("/"+str(p.relative_to(root))+"\n" for p in sorted(folder.iterdir())))
    for f in sorted(root.rglob("*")):
        f.chmod(0o755 if f.is_dir() else 0o644)
    (work/"pin.txt").write_text(NAME+"="+version+"\n")
    # A checksum dependency pins name/version and exact archive identity.
    # Explicit version dependency additionally documents the required version.
    deps = [dep for row in rows for dep in (
        row["name"]+"="+row["version"], row["name"]+"><"+row["identity"])]
    dst = feed/(NAME+"-"+version+".apk")
    assert not dst.exists()
    host = ib/"staging_dir/host"
    cmd = [host/"bin/fakeroot", "--", apk, "mkpkg", "-I", "name:"+NAME,
           "-I", "version:"+version, "-I", "arch:noarch", "-I", "depends:"+" ".join(deps),
           "-I", "description:Graphite firmware components managed by firmware upgrades",
           "-I", "license:MIT", "-I", "origin:"+NAME, "-F", root, "-o", dst]
    subprocess.run([str(x) for x in cmd], check=True, env=dict(os.environ, STAGING_DIR_HOST=str(host)))
    data = dump(apk, dst)
    assert data["info"]["name"] == NAME and data["info"]["arch"] == "noarch"
    assert data["info"]["version"] == version and set(data["info"]["depends"]) == set(deps)
    assert not data["info"].get("provides")
    for row in data.get("paths", []):
        for ent in [row]+row.get("files", []):
            assert ent["acl"]["user"] == ent["acl"]["group"] == "root" and not ent["acl"]["mode"] & 0o022
    print("PASS staged firmware lock", version, "owners", len(rows))

def verify(ib, feed, work, selected, packages):
    apk = ib/"staging_dir/host/bin/apk"
    manifest = json.loads((work/"payload/usr/share/ponwrt/firmware-lock.json").read_text())
    idx = index_rows(apk, (ib/"packages/packages.adb", feed/"packages.adb"))
    assert selected.get(NAME) == manifest["version"]
    deps = set(packages[NAME]["info"]["depends"])
    expected = set()
    for row in manifest["packages"]:
        n, v = row["name"], row["version"]
        assert selected.get(n) == v and idx[n,v] == row["index_hash"]
        assert identity(idx[n,v]) == row["identity"]
        expected |= {n+"="+v, n+"><"+row["identity"]}
    assert expected == deps
    print("PASS signed final solver identity lock", len(manifest["packages"]), "owners")

def installed_db(root):
    # APK3 on OpenWrt still serializes the installed DB in native record form.
    # C: is the Q1 index identity, not a re-hash of mutable overlay files.
    db={}
    for block in (root/"lib/apk/db/installed").read_text().split("\n\n"):
        fields={}
        for line in block.splitlines():
            if line[:2] in ("P:","V:","C:","D:"):
                assert line[0] not in fields
                fields[line[0]]=line[2:]
        if "P" in fields:
            assert fields["P"] not in db
            db[fields["P"]]=fields
    return db

def verify_installed(root, work):
    doc=json.loads((work/"payload/usr/share/ponwrt/firmware-lock.json").read_text())
    db=installed_db(root)
    assert db[NAME]["V"]==doc["version"]
    deps=set(db[NAME].get("D","").split())
    expected=set()
    for row in doc["packages"]:
        n,v,q=row["name"],row["version"],row["identity"]
        assert db[n]["V"]==v and db[n]["C"]==q, (n,db.get(n),q)
        expected |= {n+"="+v,n+"><"+q}
    assert expected==deps
    print("PASS installed APK DB exact lock dependencies and all identities",len(doc["packages"]))

if __name__=="__main__":
    import sys
    assert len(sys.argv)==4 and sys.argv[1]=="verify-installed"
    verify_installed(Path(sys.argv[2]),Path(sys.argv[3]))
