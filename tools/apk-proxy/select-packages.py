"""Select only the new APK and dependency packages absent from proven base."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

apk, oldindex, incoming, output, oc = sys.argv[1:]
def dump(path):
    return json.loads(subprocess.check_output([apk, "adbdump", "--format", "json", str(path)]))
old = {x["name"]: x["version"] for x in dump(oldindex)["packages"]}
seen = {}
for path in sorted(Path(incoming).glob("*.apk")):
    info = dump(path)["info"]
    name, version, arch = info["name"], info["version"], info["arch"]
    assert path.name == f"{name}-{version}.apk"
    assert arch in ("aarch64_cortex-a53","noarch")
    # No kernel or base packages are imported from the package-only build.
    if name.startswith("kmod-") or name in ("kernel","base-files","libc"):
        continue
    if name in old and name != "apk-openssl":
        continue
    if name == "apk-openssl":
        assert version == "3.0.5-r6" and old.get(name) == "3.0.5-r5"
    assert name not in seen, f"Duplicate {name}"
    seen[name] = version
    shutil.copyfile(path, Path(output)/path.name)
assert all(n in seen or n in old for n in ("bash", "ruby", "ruby-yaml", "unzip"))
assert seen.get("apk-openssl") == "3.0.5-r6"
info=dump(oc)["info"]
assert (info["name"],info["version"],info["arch"]) == ("luci-app-openclash","0.48.002","noarch")
assert "luci-app-openclash" not in old
shutil.copyfile(oc, Path(output)/"luci-app-openclash-0.48.002.apk")
print("New userspace packages (no existing base replacements except APK):", json.dumps(seen,sort_keys=True))
