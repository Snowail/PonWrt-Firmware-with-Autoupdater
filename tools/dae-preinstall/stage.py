#!/usr/bin/env python3
"""Stage only exact official DAE packages and signed-index-authenticated helpers.
No fetch from kmods feeds, no target scripts or binary execution. Index hashes
pin the repository snapshot; change requires explicit lock refresh and review.
"""
import argparse, hashlib, json, shutil, subprocess
import os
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
    basepkgs={}
    for p in sorted(base.glob("*.apk")):
        info=dump(apk,p)["info"];basepkgs[info["name"]]=info
    for n in ("kernel","kmod-sched-core","kmod-sched-bpf","kmod-veth","vmlinux-btf-builtin","libc","librt","ca-bundle","jshn","luci-base"):
        check(n in basepkgs,"missing matching base dependency "+n)
    abi=basepkgs["kernel"]["version"]
    for n in ("kmod-sched-core","kmod-sched-bpf","kmod-veth"):
        check("kernel="+abi in basepkgs[n]["depends"],"kernel ABI mismatch "+n)
    check("vmlinux-btf" in basepkgs["vmlinux-btf-builtin"].get("provides",[]),"invalid builtin BTF provider")
    # If existing exact base already supplies these helpers prefer it, but no
    # other versions may accidentally replace the proven base system.
    for row in LOCK["packages"]:
        tag=row["repository"];p=work/row["file"];name=row["name"]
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
        # No system ABI package imported. If the exact same helper exists in
        # proven base, reuse it, otherwise stage only audited portable userspace.
        if name in basepkgs and tag!="dae":
            check(basepkgs[name]["version"]==row["version"],"existing helper differs: "+name)
        else:
            check(not (out/p.name).exists(),"ambiguous package "+name)
            shutil.copyfile(p,out/p.name)
    # Cache generation includes the actual verified LuCI bytes, not only
    # version numbers. Copy the upstream UI files unchanged; no core copy.
    for rel,h in LOCK["payload_sha256"].items():
        if not rel.startswith(("www/","usr/share/luci/","usr/share/rpcd/","usr/lib/lua/luci/i18n/","usr/libexec/daeuniverse-pkg")): continue
        src=work/"dae-payload"/rel;check(src.is_file() and not src.is_symlink() and sha(src)==h,"DAE UI payload mismatch "+rel)
        dst=files/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst);dst.chmod(0o755 if rel.startswith("usr/libexec/") else 0o644)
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
