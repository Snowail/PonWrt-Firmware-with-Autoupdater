#!/usr/bin/env python3
"""Keep the new image's APK world/database and lock out of config backups."""
import json, subprocess, sys, tempfile
from pathlib import Path
apk,base,overlay=map(Path,sys.argv[1:])
candidates=list(base.glob("base-files-*.apk"))
assert len(candidates)==1
source=candidates[0]
meta=json.loads(subprocess.check_output([str(apk),"adbdump","--format","json",str(source)]))
assert meta["info"]["name"]=="base-files"
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run([str(apk),"--allow-untrusted","extract","--no-chown","--destination",tmp,str(source)],check=True,stdout=subprocess.DEVNULL)
    original=Path(tmp)/"sbin/sysupgrade"
    text=original.read_text()
    def exact(a,b):
        global text
        assert text.count(a)==1, "upstream sysupgrade anchor changed"
        text=text.replace(a,b)
    exact("build_list_of_backup_config_files() {", r"""# APK lock metadata and package database belong to the target image.
ponwrt_filter_firmware_backup() {
    awk '$0 != "/etc/apk/world" && $0 !~ /^\/lib\/apk(\/|$)/ &&
         $0 !~ /^\/usr\/share\/ponwrt\/firmware-lock\.(json|names|version)$/'
}
build_list_of_backup_config_files() {""")
    exact("sort -u > \"$file\"\n\treturn 0\n}", "sort -u | ponwrt_filter_firmware_backup > \"$file\"\n\treturn 0\n}")
    exact("grep -v -x -F -f $packagesfiles > \"$file\"", "grep -v -x -F -f $packagesfiles | ponwrt_filter_firmware_backup > \"$file\"")
    path=overlay/"sbin/sysupgrade";assert not path.exists()
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text);path.chmod(0o755)
    subprocess.run(["sh","-n",str(path)],check=True)
