#!/usr/bin/env python3
"""Isolated shell writer fixture, no device paths or root privileges."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE=Path(__file__).resolve().parents[1]/"overlay/usr/sbin/ponwrt-migration-receipt"
class Writer(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        p=Path(self.tmp.name); self.p=p
        self.b=p/"board";self.b.write_text("nokia,xg-040g-md-ubi\n")
        self.sys=p/"ubi";self.sys.mkdir()
        self.dev=p/"dev";self.dev.mkdir()
        self.dir=p/"receipt"
        self.script=p/"writer"
        # Substitute only path and primitive privilege checks in the test COPY.
        code=SOURCE.read_text().replace('/tmp/sysinfo/board_name',str(self.b)).replace('/sys/class/ubi',str(self.sys)).replace('/dev/${found##*/}',str(self.dev)+'/${found##*/}').replace('/etc/ponwrt-calibration',str(self.dir)).replace('[ "$(id -u)" = 0 ]','[ "$(id -u)" = '+str(os.getuid())+' ]').replace('[ -c "$dev" ]','[ -f "$dev" ]').replace('= 0:0:','= '+str(os.getuid())+':'+str(os.getgid())+':')
        code=code.replace('/usr/bin/lua5.1 /usr/libexec/ponwrt-migration-stat.lua dir "$dir"','[ "$(stat -c "%u:%g:%a" "$dir")" = '+str(os.getuid())+':'+str(os.getgid())+':700 ]').replace('/usr/bin/lua5.1 /usr/libexec/ponwrt-migration-stat.lua receipt "$target"','[ "$(stat -c "%u:%g:%a:%h" "$target")" = '+str(os.getuid())+':'+str(os.getgid())+':600:1 ]')
        code=code.replace('/tmp/ponwrt-migration-receipt.lock',str(p/'lock')).replace('/usr/bin/lua5.1 /usr/libexec/ponwrt-migration-stat.lua sync','true')
        self.script.write_text(code)
        self.fields=["0"*32,"1"*32]
        for i,name in enumerate(("bosa","ri"),3):
            d=self.sys/("ubi0_"+str(i));d.mkdir()
            for k,v in dict(name=name,type="dynamic",data_bytes=380928,reserved_ebs=3,usable_eb_size=126976,corrupted=0,upd_marker=0).items():
                (d/k).write_text(str(v)+"\n")
            data=bytes([i])*262144
            full=data+b"\xff"*(380928-262144)
            (self.dev/d.name).write_bytes(full)
            self.fields.extend(hashlib.sha256(x).hexdigest() for x in (data,full))
    def runwriter(self, fields=None):
        return subprocess.run(["sh",str(self.script)],input=("\n".join(fields or self.fields)+"\n").encode(),capture_output=True,timeout=10)
    def target(self):return self.dir/"migration-receipt.json"
    def test_success_retry_conflict(self):
        r=self.runwriter(); self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(r.stdout,("GRAPHITE_RECEIPT_OK "+self.fields[0]+"\n").encode())
        receipt=json.loads(self.target().read_bytes())
        self.assertEqual(receipt["provenance"],"same-session-stock-export")
        self.assertEqual(receipt["partitions"][1]["sha256"],self.fields[4])
        self.assertEqual(self.target().stat().st_mode & 0o777,0o600)
        self.assertEqual(self.target().stat().st_nlink,1)
        self.assertEqual(self.runwriter().returncode,0)
        original=self.target().read_bytes()
        modified=self.fields.copy(); modified[1]="2"*32
        self.assertNotEqual(self.runwriter(modified).returncode,0)
        self.assertEqual(self.target().read_bytes(),original)
    def test_bad_board_and_health(self):
        self.b.write_text("nokia,xg-040g-md-usb-sfp")
        self.assertNotEqual(self.runwriter().returncode,0)
        self.b.write_text("nokia,xg-040g-md-ubi")
        (self.sys/"ubi0_3"/"corrupted").write_text("1")
        self.assertNotEqual(self.runwriter().returncode,0)
        self.assertFalse(self.target().exists())
    def test_tail_and_hash(self):
        p=self.dev/"ubi0_4"; data=p.read_bytes()[:-1]+b"x"; p.write_bytes(data)
        fields=self.fields.copy();fields[-1]=hashlib.sha256(data).hexdigest()
        self.assertNotEqual(self.runwriter(fields).returncode,0)
        self.assertFalse(self.target().exists())
    def test_bad_payload_and_unsafe_path(self):
        self.assertNotEqual(self.runwriter(self.fields+["unexpected"]).returncode,0)
        self.dir.symlink_to(self.p/"not-a-directory")
        self.assertNotEqual(self.runwriter().returncode,0)
        self.assertFalse(self.target().exists())
if __name__=="__main__":unittest.main()
