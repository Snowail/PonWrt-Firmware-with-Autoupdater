#!/usr/bin/env python3
"""Prove BTF and exact new kernel ABI; no synthetic/foreign BTF accepted."""
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

REQ_Y = set("""BPF BPF_SYSCALL BPF_JIT CGROUPS CGROUP_BPF KPROBES NET_INGRESS NET_EGRESS
NET_CLS_ACT BPF_STREAM_PARSER DEBUG_INFO DEBUG_INFO_BTF DEBUG_INFO_BTF_MODULES
KPROBE_EVENTS BPF_EVENTS PERF_EVENTS FTRACE TRACING TRACEPOINTS NET_NS
NETKIT XDP_SOCKETS BPF_UNPRIV_DEFAULT_OFF""".split())
REQ_M = set("NET_SCH_INGRESS NET_CLS_BPF NET_ACT_BPF VETH XDP_SOCKETS_DIAG".split())
REQ_N = set("DEBUG_INFO_REDUCED MODULE_ALLOW_BTF_MISMATCH".split())
KMODS = ("kmod-sched-core","kmod-sched-bpf","kmod-veth","kmod-xdp-sockets-diag")
MARKER = "vmlinux-btf-builtin"

def sha(path):
    with Path(path).open("rb") as fp:
        return hashlib.file_digest(fp,"sha256").hexdigest()

def config(path):
    d={}
    for l in Path(path).read_text().splitlines():
        if m:=re.fullmatch(r"CONFIG_(\w+)=(.*)",l):
            d[m[1]]=m[2]
        elif m:=re.fullmatch(r"# CONFIG_(\w+) is not set",l):
            d[m[1]]="n"
    return d

def verify_config(path):
    d=config(path)
    for keys,val in ((REQ_Y,"y"),(REQ_M,"m"),(REQ_N,"n")):
        for k in sorted(keys):
            assert d.get(k,"n")==val, (path,k,d.get(k),val)
    assert any(d.get(k)=="y" for k in ("DEBUG_INFO_DWARF_TOOLCHAIN_DEFAULT","DEBUG_INFO_DWARF4","DEBUG_INFO_DWARF5")), "No real DWARF"
    return d

def verify_btf(data):
    assert len(data)>1024
    mg,vers,flags,hl,to,tl,so,sl=struct.unpack_from("<HBBIIIII",data)
    assert mg==0xeb9f and vers==1 and flags==0 and hl>=24
    assert 0<=to<to+tl<=so and hl+so+sl==len(data)
    strings=set(data[hl+so:hl+so+sl].split(b"\0"))
    for required in (b"task_struct",b"sk_buff",b"sock",b"net_device",b"bpf_prog",b"bpf_map"):
        assert required in strings, "Missing CO-RE kernel type "+required.decode()
    return {"bytes":len(data),"type_bytes":tl,"string_bytes":sl}

def apk_info(apk,p):
    return json.loads(subprocess.check_output([str(apk),"adbdump","--format","json",str(p)]))["info"]

def find_one(paths):
    paths=list(paths)
    assert len(paths)==1,paths
    return paths[0]

def check_package_abi(apk,package_dir,manifest=None,expected=None):
    packages={}
    for p in package_dir.glob("*.apk"):
        if p.name.startswith("kmod-") or p.name.startswith("kernel-") or p.name.startswith(MARKER+"-"):
            info=apk_info(apk,p)
            name=info["name"]
            assert name not in packages, "Ambiguous "+name
            packages[name]=info
    kern=packages["kernel"]["version"]
    if expected:
        assert kern==expected, (kern,expected)
    for name,info in packages.items():
        if name.startswith("kmod-"):
            assert "kernel="+kern in info["depends"], (name,info.get("depends"),kern)
    for n in KMODS:
        assert n in packages,n
    marker=packages[MARKER]
    assert marker["version"]=="1-r1" and marker["arch"]=="noarch"
    assert any(re.match(r"^vmlinux-btf(?:$|[=<>])",x) for x in marker.get("provides",[])),marker
    if manifest:
        for l in Path(manifest).read_text().splitlines():
            if l.startswith("kernel - ") or l.startswith("kmod-") or l.startswith(MARKER+" - "):
                name,version=l.split(" - ",1)
                assert packages[name]["version"]==version,(name,version,packages.get(name))
    return kern

def build(src,soc,out,lock,fragment):
    from elftools.elf.elffile import ELFFile
    lock=json.loads(lock.read_text())
    head=subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"],text=True).strip()
    assert head==lock["ponwrt_pin"]
    kd=find_one(src.glob(f"build_dir/target-*/linux-airoha_{soc}"))
    linux=find_one(p for p in kd.glob("linux-6.18.*") if (p/".config").is_file())
    cfg=linux/".config"
    d=verify_config(cfg)
    out.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(cfg,out/"linux.config")
    # vmlinux.debug is the normal kernel (not the emergency initramfs).
    v=kd/"vmlinux.debug"; kernel=kd/"Image"
    assert v.is_file() and kernel.is_file()
    with v.open("rb") as f:
        elf=ELFFile(f)
        assert elf["e_machine"]=="EM_AARCH64" and elf.elfclass==64
        section=elf.get_section_by_name(".BTF")
        assert section and section["sh_flags"] & 2, "BTF must be ALLOC in actual kernel"
        assert elf.get_section_by_name(".debug_info"), "Missing full debug ELF"
        btf=section.data()
    stats=verify_btf(btf)
    assert btf in kernel.read_bytes(), "BTF does not occur in normal boot Image"
    (out/"vmlinux.btf").write_bytes(btf)
    # Save exact DWARF ELF compressed as separate CI-only artifact; never
    # stage it in files/ or the rootfs (the kernel already carries its BTF).
    subprocess.run(["zstd","-q","-T2","-3","-o",str(out/"vmlinux.debug.zst"),str(v)],check=True)
    ver=(linux/".vermagic").read_text().strip()
    assert re.fullmatch("[0-9a-f]{32}",ver),ver
    version=(linux/"include/config/kernel.release").read_text().strip()
    p=src/"staging_dir/host/bin/pahole"
    pahole=subprocess.check_output([str(p),"--version"],text=True).strip()
    assert pahole=="v"+lock["pahole"],pahole
    # Target package's virtual kernel version is constructed from this
    # exact vermagic. The Image Builder gate verifies APK identities itself.
    proof=dict(schema=1,soc=soc,pin=head,kernel_release=version,vermagic=ver,
               config_sha256=sha(cfg),fragment_sha256=sha(fragment),btf_sha256=sha(out/"vmlinux.btf"),
               debug_elf_sha256=sha(v),debug_elf_zst_sha256=sha(out/"vmlinux.debug.zst"),
               normal_image_sha256=sha(kernel),normal_image_bytes=kernel.stat().st_size,
               pahole=pahole,btf=stats,kmods=list(KMODS),btf_provider=MARKER)
    (out/"dae-kernel-proof.json").write_text(json.dumps(proof,indent=2,sort_keys=True)+"\n")
    print("PASS exact normal kernel contains BTF / full DWARF, kprobe, TC-BPF and network options",json.dumps(proof,sort_keys=True))

def verify_base(base,soc,pin,fragment):
    proof=json.loads((base/"dae-kernel-proof.json").read_text())
    assert proof["schema"]==1 and proof["soc"]==soc and proof["pin"]==pin
    assert proof["fragment_sha256"]==sha(fragment)
    assert proof["config_sha256"]==sha(base/"linux.config")
    verify_config(base/"linux.config")
    data=(base/"vmlinux.btf").read_bytes()
    assert proof["btf_sha256"]==sha(base/"vmlinux.btf") and proof["btf"]==verify_btf(data)
    assert proof["btf_provider"]==MARKER and proof["kmods"]==list(KMODS)
    assert re.fullmatch(r"[0-9a-f]{32}",proof["vermagic"])
    print("PASS selected Image Builder contains reviewed DAE kernel proof",soc,proof["vermagic"])
    return proof

def main():
    a=sys.argv[1:]
    fragment=Path(__file__).with_name("config.fragment")
    if a[0]=="--verify-base":
        _,base,soc,pin,frag=a
        verify_base(Path(base),soc,pin,Path(frag))
    else:
        src,soc,out,lock=a
        build(Path(src),soc,Path(out),Path(lock),fragment)
if __name__=="__main__":
    main()
