"""Use proven signed existing packages when only one upstream version advanced."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import atexit
from pathlib import Path

from daily import require, apply
from packages import packages

cfg, lock, plan_file, src, feed, pub, out = map(Path, sys.argv[1:])
old = json.loads(cfg.read_text())
plan = json.loads(plan_file.read_text())
new, _ = apply(plan, old, json.loads(lock.read_text()))
apk = os.environ["APK"]
base = feed / old["arch"]
# The original index and every retained APK must authenticate with the deployed
# key. No untrusted package metadata or filesystem paths select anything here.
keydir=Path(tempfile.mkdtemp(prefix="lucky-feed-keys-"))
atexit.register(shutil.rmtree,keydir)
shutil.copyfile(pub,keydir/"lucky.pem")
subprocess.run([apk, "--keys-dir", str(keydir), "verify", str(base/"packages.adb")], check=True)


def dump(p):
    return json.loads(subprocess.check_output([apk, "adbdump", "--format", "json", str(p)]))


index = dump(base/"packages.adb")
known = {"lucky": old["core"]+"-r"+str(old["package_release"]),
         "luci-app-lucky": old["luci"], "luci-i18n-lucky-zh-cn": None}
require(index.get("pkgname-spec") == "${name}-${version}.apk", "Unexpected deployed index layout")
require(len(index["packages"]) == len(known) and set(p["name"] for p in index["packages"]) == set(known),
        "Unexpected existing package index")
incoming = packages(new, src)
out.mkdir(exist_ok=False)
selected = {}
for info in index["packages"]:
    n,v,a = (info[k] for k in ("name", "version", "arch"))
    require(re.fullmatch(r"[0-9][0-9A-Za-z.+_~-]*",v), "Unsafe index version")
    require(known[n] is None or known[n]==v, "Existing index/config mismatch")
    require(a in ({old["arch"]} if n=="lucky" else {"all","noarch",old["arch"]}), "Wrong deployed architecture")
    previous = base / f"{n}-{v}.apk"
    require(previous.is_file() and not previous.is_symlink(), "Missing original package")
    subprocess.run([apk,"--keys-dir",str(keydir),"verify",str(previous)],check=True)
    metadata=dump(previous)["info"]
    require((metadata["name"],metadata["version"],metadata["arch"])==(n,v,a), "Original APK disagrees with index")
    changed = plan["core_changed"] if n=="lucky" else plan["luci_changed"]
    candidate=incoming[n]
    if changed:
        new_info=dump(candidate)["info"]
        require(new_info["name"]==n and new_info["arch"] in ({new["arch"]} if n=="lucky" else {"all","noarch",new["arch"]}), "Unexpected build metadata")
        result=subprocess.check_output([apk,"version","-t",new_info["version"],v],text=True).strip()
        # Core and LuCI must advance. Translation may remain unchanged, but
        # existing publish.sh only reuses same-version metadata if identical.
        require(result==">" or (n=="luci-i18n-lucky-zh-cn" and result=="="), "Non-monotonic APK revision")
        selected[n]=candidate
    else:
        selected[n]=previous
for n,p in selected.items():
    shutil.copyfile(p,out/p.name)
# Re-run the existing filename allowlist before any signing.
packages(new,out)
