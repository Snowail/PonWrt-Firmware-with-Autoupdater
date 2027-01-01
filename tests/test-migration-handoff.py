#!/usr/bin/env python3
"""Offline first boot glue + proof endpoint, isolated paths."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]/"overlay"
class Boot(unittest.TestCase):
 def setUp(self):
    self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
    self.p=Path(self.t.name)
    self.setup=self.p/"setup";self.setup.write_text("pending")
    self.board=self.p/"board";self.board.write_text("nokia,xg-040g-md-ubi")
    self.prop=self.p/"chosen"
    self.receipt=self.p/"receipt"
    self.proof=self.p/"proof"
    self.uptime=self.p/"uptime";self.uptime.write_text("10.0 0.0")
    self.token="a"*64;self.tx="b"*32
    self.fields=[self.token,self.tx,"1"*64,"2"*64,"3"*64,"4"*64]
    self.write_prop()
    writer=self.p/"writer"
    # Stub separately qualified root writer; require exact transcript lines.
    writer.write_text("#!/bin/sh\ncat > '"+str(self.p/"input")+"'\n[ \"$(wc -l < '"+str(self.p/"input")+"')\" = 6 ] || exit 1\n[ ! -e '"+str(self.p/"deny")+"' ] || exit 1\n: > '"+str(self.receipt)+"'\n")
    writer.chmod(0o700)
    self.script=self.p/"handoff"
    code=(ROOT/"usr/libexec/ponwrt-migration-handoff").read_text()
    replacements={"/etc/ponwrt-setup.state":self.setup,"/tmp/sysinfo/board_name":self.board,
       "/sys/firmware/devicetree/base/chosen/ponwrt,install-handoff":self.prop,
       "/etc/ponwrt-calibration/migration-receipt.json":self.receipt,
       "/usr/sbin/ponwrt-migration-receipt":writer,
       "/tmp/ponwrt-install-proof":self.proof,"/tmp/.ponwrt-install-proof.XXXXXX":self.p/"stage.XXXXXX"}
    for a,b in replacements.items():code=code.replace(a,str(b))
    self.script.write_text(code)
    cgi=(ROOT/"www/cgi-bin/graphite-install-proof").read_text().replace("/tmp/ponwrt-install-proof",str(self.proof)).replace("/proc/uptime",str(self.uptime)).replace("/etc/ponwrt-setup.state",str(self.setup)).replace("= 0:0:600:1:65","= "+str(os.getuid())+":"+str(os.getgid())+":600:1:65")
    cgi=cgi.replace('/usr/bin/lua5.1 /usr/libexec/ponwrt-migration-stat.lua proof "$p"','[ "$(stat -c "%u:%g:%a:%h:%s" "$p")" = '+str(os.getuid())+':'+str(os.getgid())+':600:1:65 ]')
    self.cgi=self.p/"cgi";self.cgi.write_text(cgi)
 def write_prop(self):self.prop.write_bytes(":".join(self.fields).encode()+b"\0")
 def boot(self):return subprocess.run(["sh",str(self.script)],capture_output=True).returncode
 def get(self,method="GET",query="",remote="10.0.0.254",server="10.0.0.1"):
    return subprocess.check_output(["sh",str(self.cgi)],env={**os.environ,"REQUEST_METHOD":method,"QUERY_STRING":query,"REMOTE_ADDR":remote,"SERVER_ADDR":server})
 def test_success_repeat_expiry(self):
    self.assertEqual(self.boot(),0)
    self.assertEqual(self.proof.read_text(),self.token+"\n")
    self.assertEqual(self.get().split(b"\r\n\r\n")[-1],(self.token+"\n").encode())
    self.assertIn(b"404 Not Found",self.get("POST"))
    self.assertIn(b"404 Not Found",self.get(query="x=y"))
    self.assertIn(b"404 Not Found",self.get(remote="192.168.1.2"))
    self.assertIn(b"404 Not Found",self.get(server="192.168.1.1"))
    self.setup.write_text("quiet");self.assertIn(b"404 Not Found",self.get());self.setup.write_text("pending")
    self.assertNotEqual(self.boot(),0)
    self.uptime.write_text("601.0 0.0")
    self.assertIn(b"404 Not Found",self.get())
 def test_missing_power_loss_and_wrong_setup(self):
    self.prop.unlink()
    self.assertNotEqual(self.boot(),0)
    self.assertIn(b"404 Not Found",self.get())
    self.write_prop();self.setup.write_text("quiet")
    self.assertNotEqual(self.boot(),0);self.assertFalse(self.receipt.exists())
 def test_bad_capsule_and_writer_failure(self):
    self.fields[-1]="Z"*64;self.write_prop()
    self.assertNotEqual(self.boot(),0);self.assertFalse(self.proof.exists())
    self.fields[-1]="4"*64;self.write_prop();(self.p/"deny").touch()
    self.assertNotEqual(self.boot(),0);self.assertFalse(self.proof.exists());self.assertFalse(self.receipt.exists())
 def test_existing_receipt(self):
    self.receipt.write_text("existing")
    self.assertNotEqual(self.boot(),0);self.assertEqual(self.receipt.read_text(),"existing")
    self.assertIn(b"404 Not Found",self.get())
if __name__=="__main__":unittest.main()
