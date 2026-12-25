#!/usr/bin/env python3
"""Verify and prepare pinned upstream NPU app, with a read-only PonWrt derivative."""
import argparse, hashlib, os, shutil, subprocess, tarfile
from pathlib import Path

PIN="561263eb624912cd427f3f4a09f3994a76f2ec6a"
SHA="4e127e4f8fff1ef072868c675d4b3db21cbd01ac3ed681845bacb84dbe441ef0"
FILES = ("Makefile", "LICENSE", "htdocs/luci-static/resources/view/airoha_npu/status.js",
         "root/usr/libexec/rpcd/luci.airoha_npu",
         "root/usr/share/luci/menu.d/luci-app-airoha-npu.json",
         "root/usr/share/rpcd/acl.d/luci-app-airoha-npu.json")
URL=f"https://codeload.github.com/rchen14b/luci-app-airoha-npu/tar.gz/{PIN}"
THIS = Path(__file__).resolve().parent
def prepare(archive, output, po2lmo=None):
    archive, output = Path(archive), Path(output)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise ValueError("Pinned NPU upstream archive hash mismatch")
    output.mkdir(parents=True, exist_ok=False)
    source = output / 'source'
    payload = output / 'payload'
    source.mkdir(); payload.mkdir()
    with tarfile.open(archive, 'r:gz') as z:
        for name in FILES:
            path = f'luci-app-airoha-npu-{PIN}/{name}'
            member = z.getmember(path)
            if not member.isfile():
                raise ValueError("Unexpected non-file source: "+path)
            target = source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.extractfile(member).read())
    with (THIS/'read-only.patch').open("rb") as patch:
        subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p1"], cwd=source, stdin=patch, check=True)
    for name in FILES:
        if name.startswith("htdocs/"):
            rel = "www/" + name[len("htdocs/"):]
        elif name.startswith("root/"):
            rel = name[len("root/"):]
        elif name == 'LICENSE':
            rel = 'usr/share/licenses/luci-app-airoha-npu/LICENSE'
        else:
            continue
        target = payload / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source/name, target)
        target.chmod(0o755 if rel.startswith('usr/libexec/') else 0o644)
    lic=payload/'usr/share/licenses/luci-app-airoha-npu'
    (lic/'PONWRT-NOTICE').write_text(f"Based on rchen14b/luci-app-airoha-npu {PIN} (Apache-2.0).\nModified by PonWrt: read-only monitoring; register access and all hardware control RPCs removed.\n")
    if po2lmo:
        dest = payload / 'usr/lib/lua/luci/i18n'
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run([po2lmo, str(THIS/'zh_Hans.po'), str(dest/'airoha-npu.zh-cn.lmo')], check=True)
    return payload
if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('archive')
    p.add_argument('output')
    p.add_argument('--po2lmo')
    a=p.parse_args()
    print(prepare(a.archive,a.output,a.po2lmo))

