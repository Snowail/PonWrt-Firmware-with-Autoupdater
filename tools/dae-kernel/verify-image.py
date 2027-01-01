#!/usr/bin/env python3
"""Verify exact new boot FIT, package ABI, installed module files and no DAE."""
import hashlib
import gzip
import importlib.util
import json
import lzma
import re
import struct
import sys
import tarfile
from pathlib import Path
spec=importlib.util.spec_from_file_location("proof",Path(__file__).with_name("prove-kernel.py"))
proofmod=importlib.util.module_from_spec(spec);spec.loader.exec_module(proofmod)

def fit_kernel(blob):
    magic,size,struct_off,strings_off,_,_,_,_,strings_size,struct_size=struct.unpack_from(">10I",blob)
    assert magic==0xd00dfeed and 40<=size<=len(blob)
    assert struct_off+struct_size<=size and strings_off+strings_size<=size
    i=struct_off; stack=[]; nodes={}
    def cstring(pos,limit):
        end=blob.index(0,pos,limit);return blob[pos:end].decode("ascii"),end+1
    while i<struct_off+struct_size:
        token,=struct.unpack_from(">I",blob,i);i+=4
        if token==1:
            key,end=cstring(i,struct_off+struct_size);stack.append(key);i=(end+3)&~3
        elif token==2:stack.pop()
        elif token==3:
            count,off=struct.unpack_from(">II",blob,i);i+=8
            assert i+count<=struct_off+struct_size and off<strings_size
            key,_=cstring(strings_off+off,strings_off+strings_size)
            nodes.setdefault(tuple(stack),{})[key]=blob[i:i+count];i=(i+count+3)&~3
        elif token==4:continue
        elif token==9:break
        else:raise ValueError(token)
    node,=[v for k,v in nodes.items() if len(k)==3 and k[:2]==("","images") and v.get("type")==b"kernel\0"]
    assert node["arch"]==b"arm64\0" and node["compression"] in (b"lzma\0",b"gzip\0")
    if "data" in node:
        data=node["data"]
    else:
        size_bytes,=struct.unpack(">I",node["data-size"])
        if "data-position" in node:
            pos,=struct.unpack(">I",node["data-position"])
        else:
            pos=((size+3)&~3)+struct.unpack(">I",node["data-offset"])[0]
        assert pos>=size and 0<size_bytes<=len(blob)-pos
        data=blob[pos:pos+size_bytes]
    if node["compression"]==b"gzip\0":
        raw=gzip.decompress(data)
    else:
        dec=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
        raw=dec.decompress(data,max_length=128*1024*1024)
        assert dec.eof
    assert len(raw)<128*1024*1024 and raw[:4] != b"\x7fELF" and raw[56:60]==b"ARM\x64"
    return raw,len(data)

def main(base,ib,root,out):
    manifest,=out.glob("*.manifest")
    meta=json.loads((out/"version.json").read_text())
    p=proofmod.verify_base(base,meta["target"],meta["commit"],Path(__file__).with_name("config.fragment"))
    # Every APK in the new base with dependency on the kernel must bind
    # exactly to its kernel APK version; no old precompiled kmods admitted.
    version=proofmod.check_package_abi(ib/"staging_dir/host/bin/apk",ib/"packages",manifest)
    assert "~"+p["vermagic"]+"-r" in version, (version,p["vermagic"])
    lines=manifest.read_text().splitlines()
    rows=dict(l.split(" - ",1) for l in lines)
    names=set(rows)
    previous=json.loads(Path(__file__).with_name("previous-manifests.json").read_text())[meta["device"]]
    assert previous["soc"]==meta["target"] and version!=previous["old_kernel_abi"], "Accidentally reused old kernel ABI"
    # Preserve every prior kernel module/package version incl PON r68.
    assert all(rows.get(k)==v for k,v in previous["kmods"].items()), [(k,v,rows.get(k)) for k,v in previous["kmods"].items() if rows.get(k)!=v]
    assert set(p["kmods"]+[p["btf_provider"]])<=names
    # The kernel proof remains identical; the new core userspace is a separate
    # verified layer. Never ship a detached mismatched debug vmlinux.
    if "dae" in names:
        import subprocess
        subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"dae-preinstall/verify-root.py"),str(root),str(manifest)],check=True)
    else:
        assert not any(n in ("luci-app-dae","v2ray-geoip","v2ray-geosite") or n.startswith(("dae-","luci-i18n-dae-")) for n in names)
        for f in ("usr/bin/dae","etc/init.d/dae","etc/config/dae","etc/dae","usr/share/dae"):
            assert not (root/f).exists(),f
        assert not list(root.glob("etc/rc.d/*dae"))
    assert not list(root.glob("usr/lib/debug/**/vmlinux*"))
    modules=root/"lib/modules"/p["kernel_release"]
    assert modules.is_dir(),modules
    for name in ("sch_ingress","cls_bpf","act_bpf","veth","xsk_diag"):
        found=list(modules.glob(name+".ko*"))
        assert len(found)==1 and found[0].is_file(),name
    image=out/meta["file"]
    assert image.stat().st_size<=96*1024*1024, "Conservative test size cap 96MiB"
    if image.suffix==".bin":
        with tarfile.open(image,"r:*") as tf:
            k,=[m for m in tf.getmembers() if m.isfile() and Path(m.name).name=="kernel"]
            assert 0<k.size<=8*1024*1024,"Stock MF kernel partition overflow"
            blob=tf.extractfile(k).read()
    else:
        blob=image.read_bytes()
    raw,compressed_bytes=fit_kernel(blob)
    assert compressed_bytes<=8*1024*1024,"Compressed kernel over conservative 8MiB"
    assert hashlib.sha256(raw).hexdigest()==p["normal_image_sha256"], "Final FIT not the verified normal kernel"
    data=(base/"vmlinux.btf").read_bytes()
    assert data in raw,"Final FIT lacks matching exact BTF"
    doc=dict(schema=1,soc=meta["target"],device=meta["device"],kernel_abi=version,kernel_compressed_bytes=compressed_bytes,
        image_bytes=image.stat().st_size,kernel_image_sha256=p["normal_image_sha256"],btf_sha256=p["btf_sha256"],
        btf_bytes=len(data),matching_packages=p["kmods"],previous_kmods_retained=len(previous["kmods"]),btf_provider=p["btf_provider"],dae_preinstalled=("dae" in names),
        hardware_boot_tested=False)
    (out/"dae-image-qa.json").write_text(json.dumps(doc,indent=2,sort_keys=True)+"\n")
    print("PASS final new kernel FIT exact BTF and matching APK/kernel ABI and declared DAE runtime policy",json.dumps(doc,sort_keys=True))

if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
