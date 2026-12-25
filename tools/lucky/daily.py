#!/usr/bin/env python3
"""Detect stable Lucky updates without running upstream code or using signing keys."""
import argparse
import copy
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

CORE_URL = "https://github.com/gdy666/lucky"
RECIPE_URL = "https://github.com/gdy666/luci-app-lucky.git"
RELEASE_API = "https://api.github.com/repos/gdy666/lucky/releases/latest?per_page=1"
BASE_URL = "https://raw.githubusercontent.com/Snowail/PonWrt-Firmware-with-Autoupdater/lucky-apk-v1/aarch64_cortex-a53"
ARCH = "aarch64_cortex-a53"
VER = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
HEX = r"[0-9a-f]{64}"
SHA = r"[0-9a-f]{40}"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version(s):
    require(isinstance(s, str) and re.fullmatch(VER, s), "Not a stable dotted version")
    return tuple(map(int, s.split(".")))


def release_revision(v):
    m = re.fullmatch(f"({VER})-r([1-9][0-9]*)", v)
    require(m, "Invalid release revision")
    return version(m[1]), int(m[2])


def literal(text, key):
    found = re.findall(r"(?m)^" + re.escape(key) + r"\s*:=\s*([^\n]*)$", text)
    require(len(found) == 1, f"Expected exactly one literal {key}")
    return found[0]


def recipe(core_text, luci_text, core_tree, luci_tree):
    core = literal(core_text, "PKG_VERSION")
    version(core)
    rel = literal(core_text, "PKG_RELEASE")
    require(re.fullmatch(r"[1-9][0-9]*", rel), "Unexpected core release syntax")
    lv = literal(luci_text, "PKG_VERSION") + "-r" + literal(luci_text, "PKG_RELEASE")
    release_revision(lv)
    require(literal(core_text, "PKG_SOURCE") == "lucky_$(PKG_VERSION)_Linux_$(LUCKY_ARCH).tar.gz", "Core asset recipe changed")
    require(literal(core_text, "PKG_SOURCE_URL") == CORE_URL + "/releases/download/v$(PKG_VERSION)", "Core asset URL changed")
    require(literal(core_text, "PKG_HASH") == "skip", "Core recipe hash handling changed; review source.py")
    require(re.fullmatch(SHA, core_tree) and re.fullmatch(SHA, luci_tree), "Invalid tree IDs")
    return dict(core=core, source_release=int(rel), luci=lv, core_tree=core_tree, luci_tree=luci_tree)


def stable_asset(release):
    require(release.get("draft") is False and release.get("prerelease") is False, "Not an official published stable release")
    tag = release.get("tag_name", "")
    require(isinstance(tag, str) and tag.startswith("v"), "Unexpected release tag")
    core = tag[1:]
    version(core)
    filename = f"lucky_{core}_Linux_arm64.tar.gz"
    matches = [a for a in release["assets"] if a.get("name") == filename]
    require(len(matches) == 1, "Expected exactly one official ARM64 asset")
    a = matches[0]
    url = f"{CORE_URL}/releases/download/{tag}/{filename}"
    require(a.get("browser_download_url") == url and a.get("state") == "uploaded", "Unexpected official asset URL/state")
    digest = a.get("digest")
    require(isinstance(digest, str) and re.fullmatch("sha256:"+HEX, digest), "Official SHA256 is missing/invalid")
    size = a.get("size")
    require(type(size) is int and 0 < size < 95*1024*1024, "Unexpected ARM64 asset size")
    return dict(core=core, digest=digest[7:], size=size, url=url)


def validate_baseline(cfg, lock):
    require(cfg.get("arch") == ARCH and cfg.get("base_url") == BASE_URL and re.fullmatch(SHA, cfg["abi_pin"]), "Unexpected ABI/repository")
    version(cfg["core"]); release_revision(cfg["luci"])
    require(re.fullmatch(HEX, cfg["arm64_tar_sha256"]), "Invalid current digest")
    for k in ("source_release", "package_release"):
        require(type(cfg[k]) is int and cfg[k] > 0, "Invalid current release")
    require(cfg["package_release"] > cfg["source_release"], "Downstream revision must exceed upstream")
    entry = lock["feeds"]["lucky"]
    require(entry["url"] == RECIPE_URL and re.fullmatch(SHA, entry["commit"]), "Unexpected recipe source")


def plan_update(cfg, lock, old_recipe, new_recipe, asset, commit):
    validate_baseline(cfg, lock)
    require(re.fullmatch(SHA, commit), "Invalid recipe commit")
    require(all(old_recipe[k] == cfg[k] for k in ("core", "source_release", "luci")), "Current lock and recipe disagree")
    require(version(asset["core"]) >= version(cfg["core"]), "Upstream core is older than published")
    require(new_recipe["core"] == asset["core"], "Stable core and official recipe do not match; wait for matching recipe")
    core_ver_changed = asset["core"] != cfg["core"]
    if not core_ver_changed:
        require(asset["digest"] == cfg["arm64_tar_sha256"], "Official asset changed without a version bump")
        require(new_recipe["source_release"] >= cfg["source_release"], "Upstream core recipe release went backward")
    core_changed = core_ver_changed or new_recipe["source_release"] > cfg["source_release"]
    luci_changed = release_revision(new_recipe["luci"]) > release_revision(cfg["luci"])
    require(release_revision(new_recipe["luci"]) >= release_revision(cfg["luci"]), "LuCI release went backward")
    require(core_changed or new_recipe["core_tree"] == old_recipe["core_tree"], "Core recipe changed without a release bump")
    require(luci_changed or new_recipe["luci_tree"] == old_recipe["luci_tree"], "LuCI recipe changed without a release bump")
    next_cfg, next_lock = copy.deepcopy(cfg), copy.deepcopy(lock)
    changed = core_changed or luci_changed
    if changed:
        next_cfg.update(core=asset["core"], source_release=new_recipe["source_release"],
                        luci=new_recipe["luci"], arm64_tar_sha256=asset["digest"])
        if core_changed:
            next_cfg["package_release"] = (new_recipe["source_release"]+1 if core_ver_changed
                                            else max(cfg["package_release"]+1, new_recipe["source_release"]+1))
        next_lock["feeds"]["lucky"]["commit"] = commit
    return dict(daily=True, changed=changed, core_changed=core_changed, luci_changed=luci_changed,
                config=next_cfg, lock=next_lock)


def get_release():
    # Dedicated read-only workflow token for API quotas; never pass it to asset
    # downloads, the repository clone, or untrusted package compilation.
    if os.environ.get("GH_TOKEN"):
        cmd=["gh","api","-H","Accept: application/vnd.github+json","repos/gdy666/lucky/releases/latest"]
    else:
        cmd=["curl","--proto","=https","--fail","--location","--silent","--show-error",
             "--connect-timeout","10","--max-time","30",RELEASE_API]
    raw=subprocess.check_output(cmd,timeout=60)
    require(len(raw)<=2*1024*1024, "Oversize release metadata")
    return json.loads(raw)


def git(repo, *args):
    return subprocess.check_output(["git","-C",str(repo),*args],text=True,timeout=180).strip()


def read_recipes(lock, d):
    # No checkout, hooks, package build, submodules or remote-supplied scripts.
    src=d/"recipe"
    subprocess.run(["git","-c","core.hooksPath=/dev/null","clone","--no-checkout","--filter=blob:none",RECIPE_URL,str(src)],check=True,timeout=180)
    old=lock["feeds"]["lucky"]["commit"]
    require(git(src,"symbolic-ref","HEAD") == "refs/heads/main", "Official recipe default branch changed")
    new=git(src,"rev-parse","HEAD")
    require(re.fullmatch(SHA,new), "Unexpected upstream revision")
    # Fail closed on rewritten/diverged upstream history.
    subprocess.run(["git","-C",str(src),"merge-base","--is-ancestor",old,new],check=True,timeout=30)
    def read(sha):
        return recipe(git(src,"show",sha+":lucky/Makefile"),
                      git(src,"show",sha+":luci-app-lucky/Makefile"),
                      git(src,"rev-parse",sha+":lucky"),
                      git(src,"rev-parse",sha+":luci-app-lucky"))
    return read(old),read(new),new


def detect(cfg,lock):
    validate_baseline(cfg,lock)
    asset=stable_asset(get_release())
    os.environ.pop("GH_TOKEN",None)
    with tempfile.TemporaryDirectory(prefix="lucky-daily-") as tmp:
        d=Path(tmp)
        old,new,commit=read_recipes(lock,d)
        plan=plan_update(cfg,lock,old,new,asset,commit)
        if plan["core_changed"]:
            # Hash actual official release bytes independently before authorizing compilation.
            p=d/"lucky-arm64.tar.gz"
            subprocess.run(["curl","--proto","=https","--fail","--location","--retry","2",
                            "--connect-timeout","10","--max-time","180","--max-filesize",str(95*1024*1024),
                            "--silent","--show-error",asset["url"],"-o",str(p)],check=True,timeout=600)
            require(p.stat().st_size == asset["size"], "Official asset size mismatch")
            require(hashlib.sha256(p.read_bytes()).hexdigest()==asset["digest"], "Official asset SHA256 mismatch")
        return plan


def apply(plan,cfg,lock):
    """Independently constrain the trusted plan data in each runner."""
    validate_baseline(cfg,lock)
    new_cfg,new_lock=plan["config"],plan["lock"]
    validate_baseline(new_cfg,new_lock)
    require(set(new_cfg)==set(cfg), "Unexpected config shape")
    require({k:v for k,v in new_cfg.items() if k not in {"core","source_release","package_release","arm64_tar_sha256","luci"}} ==
            {k:v for k,v in cfg.items() if k not in {"core","source_release","package_release","arm64_tar_sha256","luci"}}, "ABI/repo mutation")
    expected=copy.deepcopy(lock)
    expected["feeds"]["lucky"]["commit"]=new_lock["feeds"]["lucky"]["commit"]
    require(new_lock==expected, "Non-Lucky source lock mutation")
    require(plan["daily"] is True and plan["changed"] is True, "Not a daily update")
    old_core=(version(cfg["core"]),cfg["package_release"])
    new_core=(version(new_cfg["core"]),new_cfg["package_release"])
    old_luci,new_luci=release_revision(cfg["luci"]),release_revision(new_cfg["luci"])
    require(new_core>=old_core and new_luci>=old_luci, "Daily downgrade")
    require(plan["core_changed"] is (new_core>old_core) and plan["luci_changed"] is (new_luci>old_luci) and (new_core>old_core or new_luci>old_luci), "Plan flags disagree")
    if new_cfg["core"]==cfg["core"]:
        require(new_cfg["arm64_tar_sha256"]==cfg["arm64_tar_sha256"], "Immutable core digest mutation")
        require(new_cfg["source_release"]>=cfg["source_release"], "Core recipe revision downgrade")
    if not plan["core_changed"]:
        require(all(new_cfg[k]==cfg[k] for k in ("core","source_release","package_release","arm64_tar_sha256")), "Unchanged core mutated")
    require(new_lock["feeds"]["lucky"]["commit"] != lock["feeds"]["lucky"]["commit"], "No distinct pinned source")
    return new_cfg,new_lock


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["detect","apply"])
    parser.add_argument("--config",default="lucky-feed.json",type=Path)
    parser.add_argument("--lock",default="sources.lock.json",type=Path)
    parser.add_argument("--plan",type=Path)
    args=parser.parse_args()
    cfg=json.loads(args.config.read_text()); lock=json.loads(args.lock.read_text())
    if args.mode=="detect":
        p=detect(cfg,lock)
        print(json.dumps(p,separators=(",",":")))
    else:
        p=json.loads(args.plan.read_text())
        cfg,lock=apply(p,cfg,lock)
        for path,data in ((args.config,cfg),(args.lock,lock)):
            path.write_text(json.dumps(data,indent=2)+"\n")


if __name__=="__main__":
    main()
