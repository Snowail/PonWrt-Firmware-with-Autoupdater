#!/usr/bin/env python3
"""Real APK3 solver proof in a disposable signed local root, never host APK DB.

Run as root on an isolated test machine; every apk transaction has an explicit
fresh --root, local repository indexes, no scripts and no network.
Usage: python3 tests/test-firmware-lock.py /path/to/apk-3.0.5
"""
import base64, hashlib, json, os, pathlib, subprocess, sys, tempfile
apk=pathlib.Path(sys.argv[1]).resolve()
assert os.geteuid()==0, "run this isolated APK transaction fixture as root"
def run(*args, check=True):
    p=subprocess.run([str(apk),*map(str,args)],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if check and p.returncode: raise RuntimeError(p.stdout)
    return p
assert "3.0.5" in run("--version").stdout
with tempfile.TemporaryDirectory(prefix="ponwrt-lock-test-") as tmp:
    t=pathlib.Path(tmp); keys=t/"keys";keys.mkdir()
    good=t/"firmware";good.mkdir();bad=t/"upstream";bad.mkdir()
    key=t/"sign.pem"
    subprocess.run(["openssl","genpkey","-algorithm","EC","-pkeyopt","ec_paramgen_curve:prime256v1","-out",str(key)],check=True)
    subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(keys/"fixture.pem")],check=True)
    def make(repo,name,ver,payload,depends=()):
        folder=t/("payload-"+repo.name+"-"+name+"-"+ver);folder.mkdir()
        (folder/name).write_text(payload)
        dest=repo/(name+"-"+ver+".apk")
        cmd=["mkpkg","-I","name:"+name,"-I","version:"+ver,"-I","arch:noarch","-I",
             "description:fixture","-I","license:MIT","-I","origin:"+name,"-F",folder,"-o",dest]
        if depends: cmd.extend(["-I","depends:"+" ".join(depends)])
        run(*cmd);run("adbsign","--allow-untrusted","--reset-signatures","--sign-key",key,dest)
        run("--keys-dir",keys,"verify",dest)
        return dest
    def index(repo):
        run("--keys-dir",keys,"mkndx","--sign-key",key,"--output",repo/"packages.adb",*sorted(repo.glob("*.apk")))
        run("--keys-dir",keys,"verify",repo/"packages.adb")
        return {(r["name"],r["version"]):r["hashes"] for r in json.loads(run("adbdump","--format","json",repo/"packages.adb").stdout)["packages"]}
    goodpkg=make(good,"fw-owner","1-r1","Graphite firmware payload")
    make(good,"optional","1-r1","old optional")
    same=make(bad,"fw-owner","1-r1","same version different content")
    newer=make(bad,"fw-owner","2-r1","new upstream")
    make(bad,"optional","2-r1","updated optional")
    make(bad,"lucky","3-r1","unrelated signed package")
    h=index(good)["fw-owner","1-r1"]
    other=index(bad)
    assert h!=other["fw-owner","1-r1"] and h!=other["fw-owner","2-r1"]
    qi="Q1"+base64.b64encode(bytes.fromhex(h)[:20]).decode()
    lock=make(good,"ponwrt-firmware-lock","1.0-r42","manifest fixture",
              ["fw-owner=1-r1","fw-owner><"+qi])
    assert index(good)["fw-owner","1-r1"]==h
    root=t/"root";root.mkdir()
    a=["--root",root,"--no-network","--no-scripts","--arch","aarch64_cortex-a53","--keys-dir",keys]
    first=a+["--repository",good/"packages.adb"]
    next_=a+["--repository",bad/"packages.adb"]
    run(*first,"--initdb","add","ponwrt-firmware-lock=1.0-r42","optional")
    def retained():
        assert (root/"fw-owner").read_text()=="Graphite firmware payload"
        assert (root/"ponwrt-firmware-lock").is_file()
    retained()
    # Also check the installed database serializes the exact identity used by
    # the final firmware attestation, rather than package payload hash.
    import importlib.util
    generator=pathlib.Path(__file__).resolve().parents[1]/"tools/graphite/firmware_lock.py"
    spec=importlib.util.spec_from_file_location("firmware_lock",generator)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    staged=t/"lock-stage/payload/usr/share/ponwrt";staged.mkdir(parents=True)
    (staged/"firmware-lock.json").write_text(json.dumps({"version":"1.0-r42","packages":[
        {"name":"fw-owner","version":"1-r1","identity":qi}]}))
    mod.verify_installed(root,t/"lock-stage")
    # A native APK overlay can replace selected files without changing the
    # stock archive identity. Ordinary add/upgrade never reinstall that same
    # identity merely because an upper file differs from the shipped archive.
    (root/"fw-owner").write_text("overlay-patched content")
    run(*first,"add","fw-owner")
    assert (root/"fw-owner").read_text()=="overlay-patched content"
    run(*first,"upgrade","-a")
    assert (root/"fw-owner").read_text()=="overlay-patched content"
    (root/"fw-owner").write_text("Graphite firmware payload")
    # The firmware's ephemeral assembly repo is deliberately absent at runtime.
    run(*next_,"upgrade","-a");retained()
    assert (root/"optional").read_text()=="updated optional"
    run(*next_,"add","lucky");assert (root/"lucky").read_text()=="unrelated signed package";retained()
    for op in (("add","fw-owner=2-r1"),("add",same),("add",newer)):
        assert run(*next_,*op,check=False).returncode!=0
        retained()
    run(*next_,"add","fw-owner");retained()
    run(*next_,"del","fw-owner");retained()
    # Deliberate root removal of the real meta package releases the hold; no
    # immutable bit/CLI wrapper forbids an administrator from doing this.
    run(*next_,"del","ponwrt-firmware-lock")
    assert not (root/"ponwrt-firmware-lock").exists()
    run(*next_,"add","fw-owner=2-r1")
    assert (root/"fw-owner").read_text()=="new upstream"
    assert (root/"optional").read_text()=="updated optional"
    print("PASS real signed APK3: checksum+version dependencies, -a with no firmware feed, explicit higher and same-version different identities rejected, del retained, unrelated upgrade/install, deliberate root unhold")
