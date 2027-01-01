#!/usr/bin/env python3
"""Review lock for upstream APK recipe, sources, translations and legacy script."""
import hashlib,json,subprocess,sys
from pathlib import Path
lock,source=map(Path,sys.argv[1:])
doc=json.loads(lock.read_text())
actual=subprocess.check_output(["git","-C",str(source.parent),"rev-parse","HEAD"],text=True).strip()
assert actual==doc["commit"]
files={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob("*") if p.is_file() and not p.is_symlink()}
assert files==doc["files"],"Reviewed upstream IPTV source changed"
assert not any(p.is_symlink() for p in source.rglob("*"))
print("PASS exact reviewed upstream IPTV recipe, source, translations and script",actual)
