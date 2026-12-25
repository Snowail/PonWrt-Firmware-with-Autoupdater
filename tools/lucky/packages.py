"""Only copy the expected three packages for the pinned OpenWrt ABI."""
import json
import re
import shutil
import sys
from pathlib import Path


def packages(cfg, src):
    expected = {"lucky": cfg["core"] + "-r" + str(cfg["package_release"]),
                "luci-app-lucky": cfg["luci"], "luci-i18n-lucky-zh-cn": None}
    result = {}
    for name, version in expected.items():
        matches = [(f, m[1]) for f in src.rglob(name + "-*.apk")
                   if (m := re.fullmatch(re.escape(name) + r"-([0-9][0-9A-Za-z.+_~-]*)\.apk", f.name))]
        if len(matches) != 1 or (version and matches[0][1] != version):
            raise ValueError(f"Expected one {name} {version or 'translation'}, saw {matches}")
        path, _ = matches[0]
        if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size < 95 * 1024**2:
            raise ValueError("Invalid package file")
        result[name] = path
    return result


if __name__ == "__main__":
    cfg, source, dest = map(Path, sys.argv[1:])
    cfg = json.loads(cfg.read_text())
    for pkg in packages(cfg, source / cfg["arch"] / "lucky").values():
        shutil.copyfile(pkg, dest / pkg.name)
