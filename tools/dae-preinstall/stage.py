#!/usr/bin/env python3
"""Stage only exact official DAE packages and signed-index-authenticated helpers.
No fetch from kmods feeds, no target scripts or binary execution. Index hashes
pin the repository snapshot; change requires explicit lock refresh and review.
"""
import argparse, hashlib, json, shutil, subprocess
import os
from geodata import stage_asset
from pathlib import Path

HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/"inputs.json").read_text())
def sha(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def check(ok,msg):
    if not ok: raise RuntimeError(msg)
def dump(apk,p): return json.loads(subprocess.check_output([apk,"adbdump","--format","json",str(p)]))
def run(*xs): subprocess.run([str(x) for x in xs],check=True)
def stage(apk,base,files,out,work,offline=None):
    for p in (out,work):p.mkdir(parents=True,exist_ok=True)
    keys={}
    for name,key in (("dae","daeuniverse.pem"),("openwrt","openwrt-25.12.pem")):
        src=HERE/key;check(sha(src)==LOCK["keys"][name],"key pin mismatch "+name)
        d=work/"keys"/name;d.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,d/key);keys[name]=d
    def obtain(url,dest,expected,local):
        if offline:shutil.copyfile(offline/local,dest)
        else:run("curl","-fLsS","--retry","3","--retry-all-errors","--connect-timeout","15","--max-time","180",url,"-o",dest)
        check(sha(dest)==expected,"download hash mismatch "+str(dest))
    published={}
    for tag,repo in LOCK["repositories"].items():
        p=work/(tag+".adb")
        obtain(repo["url"]+"/packages.adb",p,repo["index_sha256"],{"dae":"packages.adb","packages":"openwrt-packages.adb","base":"openwrt-base.adb"}[tag])
        run(apk,"--keys-dir",keys["dae" if tag=="dae" else "openwrt"],"verify",p)
        published[tag]={i["name"]:i for i in dump(apk,p)["packages"]}
    pin=os.environ.get("PONWRT_PIN",LOCK["pin"])
    check(pin==LOCK["pin"],"DAE userspace lock is not approved for this PonWrt ABI pin")
    # Every kernel dependency comes from the existing verified PonWrt base.
    # Never download or install official OpenWrt 6.12 kmods/vmlinux on 6.18.
    basepkgs={};basepaths={}
    for p in sorted(base.glob("*.apk")):
        info=dump(apk,p)["info"];basepkgs[info["name"]]=info;basepaths[info["name"]]=p
    for n in ("kernel","kmod-sched-core","kmod-sched-bpf","kmod-veth","vmlinux-btf-builtin","libc","librt","ca-bundle","jshn","luci-base"):
        check(n in basepkgs,"missing matching base dependency "+n)
    abi=basepkgs["kernel"]["version"]
    for n in ("kmod-sched-core","kmod-sched-bpf","kmod-veth"):
        check("kernel="+abi in basepkgs[n]["depends"],"kernel ABI mismatch "+n)
    check("vmlinux-btf" in basepkgs["vmlinux-btf-builtin"].get("provides",[]),"invalid builtin BTF provider")
    # Pure userland helpers built with the pinned PonWrt SDK are preferable.
    # An older reused base missing all of these may use the exact audited
    # official OpenWrt fallback; never replace existing base helpers.
    helpers={"coreutils","coreutils-timeout","flock"}
    present=helpers & set(basepkgs)
    check(("coreutils" in present)==("coreutils-timeout" in present),"Incomplete coreutils pair in base")
    if "coreutils" in present:
        check(basepkgs["coreutils"]["version"]==basepkgs["coreutils-timeout"]["version"],"base coreutils version mismatch")
    resolved={};actual_payload=dict(LOCK["payload_sha256"])
    for row in LOCK["packages"]:
        tag=row["repository"];p=work/row["file"];name=row["name"]
        if name in LOCK["metacubex_geodata"]["assets"]:
            # The daemon still depends on and owns the original package names;
            # choose the immutable full MetaCubeX data, not duplicate files.
            check(name not in basepkgs,"existing base geodata package requires review: "+name)
            resolved[name]=stage_asset(apk,name,out,work,offline)
            data=LOCK["metacubex_geodata"]["assets"][name]
            actual_payload["usr/share/v2ray/"+data["name"]]=data["sha256"]
            continue
        i=published[tag].get(name,{})
        check((i.get("version"),i.get("arch"),i.get("hashes"),i.get("file-size"))==(row["version"],row["arch"],row["index_hash"],row["size"]),"signed index identity mismatch "+name)
        obtain(LOCK["repositories"][tag]["url"]+"/"+row["file"],p,row["sha256"],row["file"])
        check(p.stat().st_size==row["size"],"size mismatch "+name)
        info=dump(apk,p)["info"]
        check((info["name"],info["version"],info["arch"],info.get("depends",[]))==(name,row["version"],row["arch"],row["depends"]),"package identity/dependency mismatch "+name)
        if tag=="dae":
            run(apk,"--keys-dir",keys["dae"],"verify",p)
            ui=work/"dae-payload";ui.mkdir(exist_ok=True)
            run(apk,"--keys-dir",keys["dae"],"extract","--no-chown","--destination",ui,p)
        else:
            # Official OpenWrt APKs are authenticated through the signed ADB
            # repository, not per-package signatures. Recompute exact ADB hash.
            probe=work/(name+".adb")
            run(apk,"mkndx","--allow-untrusted","--output",probe,p)
            d=dump(apk,probe)["packages"]
            check(len(d)==1 and d[0]["hashes"]==row["index_hash"],"package/index ADB mismatch "+name)
        # Select exact local same-ABI helper without silently replacing it.
        # The entire standalone ImageBuilder archive is verified by the caller.
        if name in present:
            bi=basepkgs[name];bp=basepaths[name]
            check(bi["arch"] in (LOCK["arch"],"noarch"),"bad base helper arch "+name)
            check(set(bi.get("depends",[]))<=set(row["depends"]),"unexpected base helper dependency "+name)
            resolved[name]={"version":bi["version"],"source":"ponwrt-base","archive_sha256":sha(bp)}
            rel={"flock":"usr/bin/util-linux-flock","coreutils-timeout":"usr/libexec/timeout-coreutils"}.get(name)
            if rel:
                dest=work/("base-"+name);dest.mkdir(exist_ok=True)
                run(apk,"--allow-untrusted","extract","--no-chown","--destination",dest,bp)
                path=dest/rel;check(path.is_file() and not path.is_symlink(),"missing verified base helper "+rel)
                actual_payload[rel]=sha(path)
        else:
            check(name not in basepkgs or tag=="dae","existing data package version must be reviewed: "+name)
            check(not (out/p.name).exists(),"ambiguous package "+name)
            shutil.copyfile(p,out/p.name)
            resolved[name]={"version":row["version"],"source":"pinned-official","archive_sha256":row["sha256"]}
    # Cache generation includes the actual verified LuCI bytes, not only
    # version numbers. Copy the upstream UI files unchanged; no core copy.
    for rel,h in LOCK["payload_sha256"].items():
        if not rel.startswith(("www/","usr/share/luci/","usr/share/rpcd/","usr/lib/lua/luci/i18n/","usr/libexec/daeuniverse-pkg")): continue
        src=work/"dae-payload"/rel;check(src.is_file() and not src.is_symlink() and sha(src)==h,"DAE UI payload mismatch "+rel)
        dst=files/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst);dst.chmod(0o755 if rel.startswith("usr/libexec/") else 0o644)
    (work/"pins.txt").write_text("".join(n+"="+v["version"]+"\n" for n,v in sorted(resolved.items())))
    att=files/"usr/share/ponwrt/dae-packages.json";att.parent.mkdir(parents=True,exist_ok=True)
    att.write_text(json.dumps({"packages":resolved,"payload_sha256":actual_payload,"kernel_abi":abi},indent=2,sort_keys=True)+"\n");att.chmod(0o644)
    for dep,path in (("daeuniverse.pem","etc/apk/keys/daeuniverse.pem"),("config.dae","etc/dae/config.dae")):
        dst=files/path;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(HERE/dep,dst);dst.chmod(0o600 if dep=="config.dae" else 0o644)
    cfg=files/"etc/config/dae";cfg.parent.mkdir(parents=True,exist_ok=True);cfg.write_text("config dae 'config'\n\toption enabled '0'\n\toption config_file '/etc/dae/config.dae'\n");cfg.chmod(0o600)
    repo=files/"etc/apk/repositories.d/daeuniverse.list";repo.parent.mkdir(parents=True,exist_ok=True)
    repo.write_text("@daeuniverse "+LOCK["repositories"]["dae"]["url"]+"/packages.adb\n");repo.chmod(0o644)
    print("Verified official signed DAE, official OpenWrt signed-index packages; matched local kernel ABI",abi)
def main():
    p=argparse.ArgumentParser();p.add_argument("apk");p.add_argument("base",type=Path);p.add_argument("files",type=Path);p.add_argument("out",type=Path);p.add_argument("work",type=Path);p.add_argument("--offline",type=Path);a=p.parse_args()
    stage(a.apk,a.base,a.files,a.out,a.work,a.offline)
if __name__=="__main__":main()
