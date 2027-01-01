#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Apply the reviewed PON userspace delta only to the exact locked feed."""
import hashlib
import json
import pathlib
import subprocess
import sys

source = pathlib.Path(sys.argv[1]).resolve()
directory = pathlib.Path(__file__).resolve().parent
manifest = json.loads((directory / "inputs.json").read_text())
patch = directory / "0001-pond-observe-and-reset-ctc.patch"
incremental = directory / "0002-explicit-optical-auth-mode.patch"

def git(*args):
    return subprocess.check_output(["git", "-C", str(source), *args], text=True).strip()

def digest(path):
    if path.is_symlink():
        raise SystemExit(f"Unexpected symlink: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

if git("rev-parse", "HEAD") != manifest["commit"]:
    raise SystemExit("PON userspace base commit mismatch")
if digest(patch) != manifest["patch_sha256"] or digest(incremental) != manifest["incremental_patch_sha256"]:
    raise SystemExit("PON userspace patch checksum mismatch")

def state():
    return {name: digest(source / name) for name in manifest["files"]}

before = {name: info["before"] for name, info in manifest["files"].items()}
previous = {name: info["previous"] for name, info in manifest["files"].items()}
after = {name: info["after"] for name, info in manifest["files"].items()}
current = state()
if current == after:
    print("PON userspace delta already applied")
elif current in (before, previous):
    chosen = patch if current == before else incremental
    git("apply", "--check", str(chosen))
    git("apply", str(chosen))
    if state() != after:
        raise SystemExit("PON userspace patched content mismatch")
    print("PON userspace delta applied")
else:
    raise SystemExit("PON userspace files have unrecognized local changes")
