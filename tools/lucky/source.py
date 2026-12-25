"""Pin binary hash, release and fail-closed default for both build entrypoints."""
import json
import re
import sys
from pathlib import Path


def replace(path, old, new):
    text = path.read_text()
    if text.splitlines().count(old) != 1:
        raise ValueError("Unexpected upstream input: " + str(path))
    path.write_text("\n".join(new if line == old else line for line in text.splitlines()) + "\n")


def prepare(config, src):
    recipe = src / "lucky/Makefile"
    if not re.fullmatch(r"[0-9a-f]{64}", config["arm64_tar_sha256"]):
        raise ValueError("Invalid core digest")
    if f"PKG_VERSION:={config['core']}" not in recipe.read_text().splitlines():
        raise ValueError("Core lock mismatch")
    luci = (src / "luci-app-lucky/Makefile").read_text().splitlines()
    ver, rel = config["luci"].rsplit("-r", 1)
    if f"PKG_VERSION:={ver}" not in luci or f"PKG_RELEASE:={rel}" not in luci:
        raise ValueError("LuCI lock mismatch")
    replace(recipe, "PKG_HASH:=skip", "PKG_HASH:=" + config["arm64_tar_sha256"])
    replace(recipe, f"PKG_RELEASE:={config['source_release']}", f"PKG_RELEASE:={config['package_release']}")
    uci = src / "lucky/files/luckyuci"
    text = uci.read_text()
    if text.count("option enabled '1'") != 1:
        raise ValueError("Unexpected upstream service default")
    uci.write_text(text.replace("option enabled '1'", "option enabled '0'"))


if __name__ == "__main__":
    prepare(json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]))
