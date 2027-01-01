#!/usr/bin/env python3
"""Verify and prepare pinned upstream NPU app, with guarded runtime-only controls."""
import argparse, hashlib, os, shutil, subprocess, tarfile
from pathlib import Path

PIN="6bfd3877bae156ce6376cedf307259eccd1693b2"
SHA="e5b61bbd5669113f064a370440ac591ee7bce75c08be0190972ef7b98fd77892"
FILES = ("Makefile", "LICENSE", "htdocs/luci-static/resources/view/airoha_npu/status.js",
         "root/usr/libexec/rpcd/luci.airoha_npu",
         "root/usr/share/luci/menu.d/luci-app-airoha-npu.json",
         "root/usr/share/rpcd/acl.d/luci-app-airoha-npu.json")
URL=f"https://codeload.github.com/Enceka/luci-app-airoha-npu/tar.gz/{PIN}"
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
    with (THIS/'safe-controls.patch').open("rb") as patch:
        subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p1"], cwd=source, stdin=patch, check=True)
    assert (THIS/'advanced.sh').read_bytes() in (source/'root/usr/libexec/rpcd/luci.airoha_npu').read_bytes(), 'Advanced test fragment differs from installed implementation'
    subprocess.run(["python3", str(THIS/"stress-integrate.py"),str(source)], check=True)
    subprocess.run(["python3", str(THIS/"profile-release-guard.py"),str(source/"root/usr/libexec/rpcd/luci.airoha_npu")], check=True)
    subprocess.run(["python3", str(THIS/"native-boost.py"),str(source/"root/usr/libexec/rpcd/luci.airoha_npu")], check=True)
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
    (lic/'PONWRT-NOTICE').write_text(f"Based on Enceka/luci-app-airoha-npu {PIN} (Apache-2.0). Retains read-only TokenInfo compatibility from 561263eb624912cd427f3f4a09f3994a76f2ec6a.\nModified by PonWrt: fixed-address read-only monitoring, guarded runtime-only standard CPU settings, exact-board native kernel/SMC boost maximum with powersave-protected transition; guarded raw PLL remains closed; no upstream boot/uci-defaults scripts or persistent CPU settings.\n")
    (lic/'PONWRT-NOTICE').chmod(0o644)
    if po2lmo:
        dest = payload / 'usr/lib/lua/luci/i18n'
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run([po2lmo, str(THIS/'zh_Hans.po'), str(dest/'airoha-npu.zh-cn.lmo')], check=True)
        (dest/'airoha-npu.zh-cn.lmo').chmod(0o644)
    return payload
if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('archive')
    p.add_argument('output')
    p.add_argument('--po2lmo')
    a=p.parse_args()
    print(prepare(a.archive,a.output,a.po2lmo))

