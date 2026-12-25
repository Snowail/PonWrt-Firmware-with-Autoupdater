"""Check actual ADB metadata, not just filenames, before signing."""
import json
import sys
import subprocess
from pathlib import Path

cfg = json.loads(Path(sys.argv[1]).read_text())
selected = Path(sys.argv[2])
for f in selected.glob("*.apk"):
    obj = json.loads(subprocess.check_output([sys.argv[3], "adbdump", "--format", "json", str(f)]))
    info = obj["info"]
    name, version, arch = (info[k] for k in ("name", "version", "arch"))
    allowed = {"lucky": {cfg["arch"]}, "luci-app-lucky": {"all", "noarch", cfg["arch"]},
               "luci-i18n-lucky-zh-cn": {"all", "noarch", cfg["arch"]}}
    if arch not in allowed.get(name, ()) or f.name != f"{name}-{version}.apk":
        raise ValueError(f"Unexpected package metadata in {f.name}")
