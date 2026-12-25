"""Collect only generated binaries (not build keys, staging trees or logs)."""
import hashlib
from pathlib import Path
import shutil
import sys
source, out = map(Path, sys.argv[1:])
files = {}
for f in source.rglob("*.apk"):
    if not f.is_file() or f.is_symlink():
        continue
    digest = hashlib.sha256(f.read_bytes()).hexdigest()
    if f.name in files:
        assert files[f.name] == digest, f"Conflicting binaries for {f.name}"
        continue
    files[f.name] = digest
    shutil.copyfile(f, out / f.name)
assert "apk-openssl-3.0.5-r6.apk" in files
for name in ("bash", "ruby", "ruby-yaml", "unzip"):
    assert any(f.startswith(name+"-") for f in files), name
(out / "sha256sums").write_text("".join(f"{h}  {n}\n" for n,h in sorted(files.items())))
print(f"Collected {len(files)} userspace APKs")
