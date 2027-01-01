"""Select only the new APK and dependency packages absent from proven base."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

apk, base_dir, incoming, output, oc = sys.argv[1:]
def dump(path):
    return json.loads(subprocess.check_output([apk, "adbdump", "--format", "json", str(path)]))
# The checksum-verified standalone IB archive contains APKs, not a prebuilt
# index. Its package_reload target creates packages.adb on the first make image.
# Read archive identities directly; never trust a guessed filename/prefix or
# a mutable remote index. Signature enforcement during image installation is
# unchanged.
old = {}
for path in sorted(Path(base_dir).glob("*.apk")):
    info = dump(path)["info"]
    name, version = info["name"], info["version"]
    assert path.name == f"{name}-{version}.apk", path.name
    assert name not in old or old[name] == version, f"Ambiguous base package {name}"
    old[name] = version
assert old.get("apk-openssl") in ("3.0.5-r5","3.0.5-r6")
assert "base-files" in old and "kernel" in old and "libc" in old
print(f"Read {len(old)} verified base package identities before local index generation")
seen = {}
if old["apk-openssl"] == "3.0.5-r5":
    assert incoming != "-", "Unpatched reused base requires verified userspace candidate"
else:
    assert incoming == "-", "Fresh patched base must not mix a precompiled userspace candidate"
for path in sorted(Path(incoming).glob("*.apk")) if incoming != "-" else []:
    info = dump(path)["info"]
    name, version, arch = info["name"], info["version"], info["arch"]
    assert path.name == f"{name}-{version}.apk"
    assert arch in ("aarch64_cortex-a53","noarch")
    # No kernel or base packages are imported from the package-only build.
    if name.startswith("kmod-") or name in ("kernel","base-files","libc"):
        assert name in old and old[name] == version, f"Base ABI mismatch for {name}: {old.get(name)} vs {version}"
        continue
    if oc == "-" and (name in ("bash","unzip","ruby") or name.startswith(("ruby-","libruby"))):
        continue
    if name in old and name != "apk-openssl":
        assert old[name] == version, f"Base ABI mismatch for {name}: {old[name]} vs {version}"
        continue
    if name == "apk-openssl":
        assert version == "3.0.5-r6" and old.get(name) == "3.0.5-r5"
    assert name not in seen, f"Duplicate {name}"
    seen[name] = version
    shutil.copyfile(path, Path(output)/path.name)
if oc != "-":
    assert all(n in seen or n in old for n in ("bash", "ruby", "ruby-yaml", "unzip"))
assert seen.get("apk-openssl",old["apk-openssl"]) == "3.0.5-r6"
if oc != "-":
    info=dump(oc)["info"]
    assert (info["name"],info["version"],info["arch"]) == ("luci-app-openclash","0.48.002","noarch")
    assert "luci-app-openclash" not in old
    shutil.copyfile(oc, Path(output)/"luci-app-openclash-0.48.002.apk")
print("New userspace packages (no existing base replacements except APK):", json.dumps(seen,sort_keys=True))
