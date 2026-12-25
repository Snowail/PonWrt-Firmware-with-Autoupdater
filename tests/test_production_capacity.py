import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

repo=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("capacity",repo/"tools/apk-proxy/capacity-check.py")
capacity=importlib.util.module_from_spec(spec);spec.loader.exec_module(capacity)
policy=json.loads((repo/"tools/apk-proxy/capacity-policy.json").read_text())

class CapacityTests(unittest.TestCase):
    def test_all_current_profiles(self):
        published=json.loads((repo/"version.json").read_text())
        self.assertEqual(set(policy["devices"]),set(published["devices"]))
        self.assertEqual(len(policy["devices"]),19)
    def test_conservative_budget_rejects_oversize_and_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);dev="fiberhome_hg5382a";name="fixture.itb"
            (p/"version.json").write_text(json.dumps({"device":dev,"file":name}))
            with (p/name).open("wb") as f:f.truncate(75*1024*1024)
            self.assertIsNone(capacity.check(policy,dev,p)["known_raw_capacity_bytes"])
            with (p/name).open("wb") as f:f.truncate(97*1024*1024)
            with self.assertRaises(ValueError):capacity.check(policy,dev,p)
            with self.assertRaises(ValueError):capacity.check(policy,"unreviewed-device",p)
    def test_stock_mf_kernel_limit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);dev="nokia_xg-040g-mf";name="fixture.bin"
            (p/"version.json").write_text(json.dumps({"device":dev,"file":name}))
            def make_tar(size):
                with tarfile.open(p/name,"w") as t:
                    for member,n in (("kernel",size),("root",1)):
                        i=tarfile.TarInfo("sysupgrade-fixture/"+member);i.size=n
                        t.addfile(i,io.BytesIO(b"x"*n))
            make_tar(8*1024*1024)
            self.assertEqual(capacity.check(policy,dev,p)["kernel_bytes"],8*1024*1024)
            make_tar(8*1024*1024+1)
            with self.assertRaises(ValueError):capacity.check(policy,dev,p)

if __name__=="__main__":unittest.main()
