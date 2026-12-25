#!/usr/bin/env python3
"""Exercise actual ARM64 online flash entrypoint (stubbed sysupgrade) and signed first-boot restore."""
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

root, host_apk = map(Path, sys.argv[1:])
assert os.getuid() == 0 and root.resolve() != Path("/") and host_apk.is_file()
subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
env = {k:v for k,v in os.environ.items() if "proxy" not in k.lower()}
updater="/usr/bin/ponwrt-update-check"
restore="/usr/libexec/ponwrt-package-restore"
queue="etc/ponwrt-package-restore.state"
requests=[]
class Repo(http.server.BaseHTTPRequestHandler):
    fail=False
    def do_GET(self):
        url=urlsplit(self.path)
        if url.netloc:
            assert url.hostname=="127.0.0.1" and url.port==self.server.server_port
        requests.append((bool(url.netloc),url.path))
        if self.fail:
            self.send_error(503);return
        parts=url.path.strip("/").split("/")
        if len(parts)!=2 or parts[0] not in ("old","new") or not parts[1].endswith((".apk",".adb")):
            self.send_error(404);return
        f=fixture/parts[0]/parts[1]
        if not f.is_file():
            self.send_error(404);return
        data=f.read_bytes()
        self.send_response(200);self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def log_message(self,*_):pass

def cmd(*a):
    p=subprocess.run([str(x) for x in a],capture_output=True,text=True)
    assert p.returncode==0,(a[0],p.returncode,p.stdout,p.stderr)
    return p
def guest_cmd(g,*a,ok=True,timeout=180):
    p=subprocess.run(["chroot",str(g),*a],capture_output=True,text=True,env=env,timeout=timeout)
    if ok is not None:
        assert (p.returncode==0)==ok,(a,p.returncode,p.stdout,p.stderr)
    return p
def status(g):
    return json.loads(guest_cmd(g,updater,"--restore-status").stdout)
def wait(g,predicate,seconds=80):
    for _ in range(seconds*4):
        if predicate():return
        time.sleep(.25)
    raise AssertionError(("fixture did not reach expected state",status(g)))
def add(g,*names):
    guest_cmd(g,"/usr/bin/apk","--timeout","10","add","--",*names)
def info(g):
    return set(guest_cmd(g,"/usr/bin/apk","info").stdout.splitlines())

with tempfile.TemporaryDirectory(prefix="ponwrt-package-restore-") as tmp:
    d=Path(tmp);fixture=d/"fixture";fixture.mkdir()
    key=d/"private.pem";pub=d/"fixture.pem";keydir=d/"keys";keydir.mkdir()
    cmd("openssl","genpkey","-algorithm","EC","-pkeyopt","ec_paramgen_curve:prime256v1","-out",key)
    cmd("openssl","pkey","-in",key,"-pubout","-out",pub)
    shutil.copy(pub,keydir/"fixture.pem")
    for stage in ("old","new"): (fixture/stage).mkdir()
    def mk(stage,name,version="1.0-r1",depends=None,provides=None):
        payload=d/"payload"/stage/(name+"-"+version)/"usr/share/ponwrt-fixture"
        payload.mkdir(parents=True,exist_ok=True);(payload/name).write_text(version)
        args=[host_apk,"mkpkg","--sign-key",key,"-I","name:"+name,"-I","version:"+version,"-I","arch:aarch64_cortex-a53","-F",payload.parents[2]]
        if depends:args+=["-I","depends:"+depends]
        if provides:args+=["-I","provides:"+provides,"-I","provider-priority:1"]
        out=fixture/stage/f"{name}-{version}.apk";cmd(*args,"-o",out)
        cmd(host_apk,"--keys-dir",keydir,"verify",out)
    def index(stage):
        folder=fixture/stage
        target=folder/"packages.adb"
        cmd(host_apk,"--keys-dir",keydir,"mkndx","--sign-key",key,"-o",target,*sorted(folder.glob("*.apk")))
        cmd(host_apk,"--keys-dir",keydir,"verify",target)
    core="restore-fixture-core";app="restore-fixture-app";dep="restore-fixture-dep";missing="restore-fixture-missing"
    alias="restore-fixture-alias";alternate="restore-fixture-alternate";unsafe="restore-fixture-unsafe"
    pinned="restore-fixture-pinned";module="kmod-restore-fixture";pre="restore-fixture-preinstalled";removed="restore-fixture-removed"
    parent="restore-fixture-aa-parent";explicit_dep="restore-fixture-zz-explicit";dotted="restore-fixture.dotted"
    mk("old",core);mk("old",dep);mk("old",app,depends=dep);mk("old",missing);mk("old",alias)
    mk("old",unsafe,depends=core);mk("old",pinned);mk("old",module);mk("old",pre);mk("old",removed)
    mk("old",parent,depends=explicit_dep);mk("old",explicit_dep);mk("old",dotted);index("old")
    mk("new",core);mk("new",core,"2.0-r1");mk("new",dep,"2.0-r1");mk("new",app,"2.0-r1",depends=dep)
    mk("new",alternate,provides=alias+"=1.0-r1")
    # Real APK pads "( 1/13)" for large transactions. An early protected
    # upgrade cannot be hidden from the parser by later non-padded installs.
    padded=[f"restore-fixture-pad-{i:02d}" for i in range(1,12)]
    for depname in padded:mk("new",depname)
    mk("new",unsafe,"2.0-r1",depends=" ".join([core+">=2.0-r1",*padded]))
    mk("new",pre,"2.0-r1");mk("new",parent,"2.0-r1",depends=explicit_dep);mk("new",explicit_dep,"2.0-r1");mk("new",dotted,"2.0-r1");index("new")
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Repo)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    port=server.server_port
    def repository(g,stage,proxy=False):
        repos=g/"etc/apk/repositories.d"
        for f in repos.glob("*"):
            if f.is_file() or f.is_symlink():f.unlink()
        (g/"etc/apk/repositories").unlink(missing_ok=True)
        (g/"etc/apk/repositories").write_text("")
        (repos/"fixture.list").write_text(f"http://127.0.0.1:{port}/{stage}/packages.adb\n")
        (g/"etc/ponwrt-update.proxy").write_text(f"http://127.0.0.1:{port}\n" if proxy else "\n")
    def copy_root(g):
        g.mkdir();cmd("cp","-a",str(root)+"/.",g)
        assert not (g/"rom").is_symlink() and not (g/"tmp").is_symlink()
        for x in ("tmp","tmp/lock","tmp/run","tmp/cache/apk","tmp/etc","rom","rom/etc/apk","rom/lib/apk","dev"):
            (g/x).mkdir(parents=True,exist_ok=True)
        for name,minor in (("null",3),("urandom",9)):
            p=g/"dev"/name
            if not p.exists():os.mknod(p,0o20666,os.makedev(1,minor))
        shutil.copy(pub,g/"etc/apk/keys/restore-fixture.pem")
        repository(g,"old")
        # Boot fixture must not contain a real hardware-flash command.
        path=g/"sbin/sysupgrade"
        path.unlink()
        path.write_text("#!/bin/sh\ncase \"$1\" in -T) exit 0;; esac\nprintf '%s\\n' \"$1\" > /tmp/fake-flash-completed\n")
        path.chmod(0o755)
        for x in ("sys/class/ubi/ubi0","sys/class/ubi/ubi0_0","sys/class/ubi/ubi0_1","sys/class/ubi/ubi0_2","sys/class/mtd/mtd0"):
            (g/x).mkdir(parents=True,exist_ok=True)
        for x,v in {"ubi/ubi0/mtd_num":"0","ubi/ubi0/eraseblock_size":"126976","ubi/ubi0/avail_eraseblocks":"200","ubi/ubi0_0/name":"fit","ubi/ubi0_0/reserved_ebs":"400","ubi/ubi0_1/name":"rootfs_data","ubi/ubi0_1/reserved_ebs":"800","ubi/ubi0_2/name":"bosa","ubi/ubi0_2/reserved_ebs":"100000","mtd/mtd0/name":"ubi"}.items():
            (g/"sys/class"/x).write_text(v+"\n")
    old=d/"old-root";new=d/"new-root";copy_root(old);copy_root(new)
    try:
        for g in (old,new):
            guest_cmd(g,"/usr/bin/apk","--timeout","10","update")
            add(g,core)
        # New ROM (what was shipped) contains old fixture core and all genuine
        # firmware packages, before any user's additions.
        shutil.copy(old/"etc/apk/world",old/"rom/etc/apk/world")
        cmd("cp","-a",old/"lib/apk/packages",old/"rom/lib/apk/")
        shutil.copy(old/"etc/ponwrt-version",old/"rom/etc/ponwrt-version")
        identity=dict(x.split("=",1) for x in (old/"etc/ponwrt-version").read_text().splitlines() if "=" in x)
        target_built="20990101-000001";target_commit="a"*40;device=identity["device"]
        guest_cmd(old,restore,"prepare",device,target_built,target_commit)
        assert status(old)["pending"]==[] and status(old)["manual"]==[]
        guest_cmd(old,restore,"cancel")
        # No extra software or default unchecked -> no restore request.
        add(old,app,missing,alias,unsafe,pinned+"=1.0-r1",module,pre,removed,parent,explicit_dep,dotted)
        guest_cmd(old,"/usr/bin/apk","del","--",removed)
        assert dep in info(old) and dep not in (old/"etc/apk/world").read_text().splitlines()
        def prepare_job(g,bad=False):
            job=g/"tmp/ponwrt-firmware";job.mkdir(exist_ok=True,mode=0o700)
            (job/"phase").write_text("ready\n")
            (job/"image.itb").write_bytes(b"test artifact only, never flashed")
            digest=hashlib.sha256((job/"image.itb").read_bytes()).hexdigest() if not bad else "0"*64
            (job/"checksum").write_text(digest+"  image.itb\n")
            (job/"target-built").write_text(target_built+"\n")
            (job/"target-commit").write_text(target_commit+"\n")
            (g/"tmp/fake-flash-completed").unlink(missing_ok=True)
        prepare_job(old)
        guest_cmd(old,updater,"--flash","--unexpected",ok=False)
        assert not (old/queue).exists()
        guest_cmd(old,updater,"--flash")
        wait(old,lambda:(old/"tmp/fake-flash-completed").exists())
        time.sleep(.25)
        assert status(old)["phase"]=="idle" and not (old/queue).exists()
        prepare_job(old,bad=True)
        guest_cmd(old,updater,"--flash","--restore-packages")
        wait(old,lambda:(old/"tmp/ponwrt-firmware/phase").read_text().strip()=="failed")
        time.sleep(.25)
        assert not (old/queue).exists() and not (old/"tmp/fake-flash-completed").exists()
        prepare_job(old)
        # For FIT-based models, insufficient usable UBI must be rejected
        # despite a huge protected bosa volume and valid image checksum.
        if device!="nokia_xg-040g-mf":
            for path in ("ubi0/avail_eraseblocks","ubi0_0/reserved_ebs","ubi0_1/reserved_ebs"):
                (old/"sys/class/ubi"/path).write_text("1\n")
            guest_cmd(old,updater,"--flash","--restore-packages")
            wait(old,lambda:(old/"tmp/ponwrt-firmware/phase").read_text().strip()=="failed")
            assert not (old/queue).exists() and not (old/"tmp/fake-flash-completed").exists()
            time.sleep(.25)
            for path,v in (("ubi0/avail_eraseblocks",200),("ubi0_0/reserved_ebs",400),("ubi0_1/reserved_ebs",800)):
                (old/"sys/class/ubi"/path).write_text(str(v)+"\n")
            prepare_job(old)
            print("PASS preflash UBI capacity gate excludes protected volumes",flush=True)
        guest_cmd(old,updater,"--flash","--restore-packages")
        wait(old,lambda:(old/"tmp/fake-flash-completed").exists())
        original=status(old)
        assert original["phase"]=="waiting" and not original["retryable"]
        assert set(original["pending"])=={app,missing,alias,unsafe,pre,parent,explicit_dep,dotted},original
        assert set(original["manual"])=={module,pinned},original
        assert dep not in original["pending"] and removed not in original["pending"]
        before=len(requests);guest_cmd(old,restore,"boot")
        assert len(requests)==before and status(old)==original
        print("PASS actual online updater opt-in/unchecked/failed verification, exact explicit roots vs ROM and dependencies, pinned/core manual, old firmware no restoration",flush=True)

        # Emulate sysupgrade's preserved queue only; never copy old world/DB.
        assert "/etc/ponwrt-package-restore.state" in (new/"lib/upgrade/keep.d/ponwrt-update").read_text().splitlines()
        assert status(new)["phase"]=="idle"
        before=len(requests);guest_cmd(new,restore,"boot");assert len(requests)==before
        repository(new,"new",proxy=True);guest_cmd(new,"/usr/bin/apk","--timeout","10","update")
        add(new,pre)
        shutil.copy(new/"etc/apk/world",new/"rom/etc/apk/world")
        cmd("cp","-a",new/"lib/apk/packages",new/"rom/lib/apk/")
        # Pin the test firmware's existing simulated base to its old version
        # by installing it already; the malicious dependency plan would need
        # to upgrade it, which must not occur.
        new_identity=identity.copy();new_identity.update(built=target_built,commit=target_commit)
        for p in (new/"etc/ponwrt-version",new/"rom/etc/ponwrt-version"):
            p.write_text("".join(f"{k}={v}\n" for k,v in new_identity.items()))
        # APK 3.0.5 interprets a dotted bare name in cwd as local archive.
        # A stale signed old APK in the initial cwd cannot become the source.
        shutil.copy(fixture/"old"/f"{dotted}-1.0-r1.apk",new/dotted)
        shutil.copy2(old/queue,new/queue)
        assert status(new)["retryable"]
        Repo.fail=True
        # Finite real network retry loop: the same explicit HTTP proxy and
        # direct fallback both see 503. No APK installation on failed refresh.
        before=len(requests);guest_cmd(new,restore,"boot",ok=False,timeout=180)
        first=status(new);assert first["phase"]=="failed" and first["retryable"] and pre in first["restored"],first
        assert app not in info(new) and any(p for p,_ in requests[before:])
        before=len(requests);guest_cmd(new,restore,"boot");assert len(requests)==before
        print("PASS first boot bounded proxy+direct failure, preinstalled root skipped, failed queue retained, reboot no automatic retry",flush=True)

        Repo.fail=False
        guest_cmd(new,updater,"--restore-retry")
        wait(new,lambda:status(new)["phase"]=="failed")
        second=status(new)
        assert set(second["restored"])=={app,pre,parent,explicit_dep,dotted} and set(second["failed"])=={missing,alias,unsafe},second
        assert set(second["manual"])=={pinned,module}
        assert {app,dep,pre,core}<=info(new) and not {alternate,unsafe,missing,pinned,module,*padded}.intersection(info(new))
        installed_world=(new/"etc/apk/world").read_text().splitlines()
        assert app in installed_world and dep not in installed_world
        assert parent in installed_world and explicit_dep in installed_world and dotted in installed_world
        assert (new/"usr/share/ponwrt-fixture"/dotted).read_text()=="2.0-r1"
        assert (new/"usr/share/ponwrt-fixture"/core).read_text()=="1.0-r1"
        print("PASS actual signed per-package restore; failed/missing/alias/unsafe plans isolated, existing core unchanged, dependency not promoted to world root",flush=True)
        # Recover the three previously failed roots from newly available,
        # compatible signed repository packages. User must explicitly retry.
        mk("new",missing,"2.0-r1");mk("new",alias,"2.0-r1");mk("new",unsafe,"3.0-r1",depends=core);index("new")
        before=sum(path.endswith("/"+app+"-2.0-r1.apk") for _,path in requests)
        guest_cmd(new,updater,"--restore-retry")
        wait(new,lambda:status(new)["phase"]=="complete")
        final=status(new)
        assert set(final["restored"])=={app,pre,missing,alias,unsafe,parent,explicit_dep,dotted} and not final["pending"] and not final["failed"] and not final["retryable"],final
        assert final["manual"]==sorted([pinned,module])
        assert sum(path.endswith("/"+app+"-2.0-r1.apk") for _,path in requests)==before
        assert (new/"usr/share/ponwrt-fixture"/core).read_text()=="1.0-r1"
        guest_cmd(new,updater,"--restore-retry",ok=False)
        before=len(requests);guest_cmd(new,restore,"boot");assert len(requests)==before
        # New/other firmware must never replay an old completed queue.
        (new/"rom/etc/ponwrt-version").write_text(f"device={device}\nbuilt=20990102-000001\ncommit={'b'*40}\n")
        guest_cmd(new,restore,"boot");assert status(new)["phase"]=="blocked" and not status(new)["retryable"] and len(requests)==before
        print("PASS explicit retry, queue completed without reinstall, manual roots retained, later firmware cannot replay stale queue",flush=True)
    finally:
        server.shutdown();server.server_close();thread.join()
