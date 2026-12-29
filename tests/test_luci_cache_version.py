import importlib.util
import tempfile
import unittest
from pathlib import Path

spec=importlib.util.spec_from_file_location("cache_version", Path(__file__).resolve().parents[1]/"tools/luci-cache-version.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class CacheVersion(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        self.lock=self.base/"lock.json";self.lock.write_text('{"lucky":"pin","luci":"pin"}')
        self.locks={"source-lock":self.lock}
        self.pin="a"*40
    def root(self,name,change=None):
        root=self.base/name
        resources=list(m.REQUIRED)+["www/luci-static/resources/ponwrt/notice.js","www/luci-static/resources/ponwrt/proxy.js","usr/bin/ponwrt-update-check","usr/libexec/rpcd/ponwrt.local","usr/libexec/rpcd/ponwrt.setup","www/luci-static/resources/ponwrt/setup-notice.js","www/luci-static/resources/view/system/ponwrt-setup.js"]
        for n in resources:
            p=root/n;p.parent.mkdir(parents=True,exist_ok=True)
            data=(b'<script src="{{ resource }}/luci.js?v={# PKG_VERSION #}-{{ pkgs_update_time }}"></script>\n' if n==m.HEADER else n.encode()+b"\n")
            p.write_bytes(data+(b"changed" if change==n else b""))
        return root
    def test_deterministic_and_each_resource_changes(self):
        one=self.root("one");base=m.generate(one,self.pin,self.locks)
        two=self.root("two");self.assertEqual(base,m.generate(two,self.pin,self.locks))
        self.assertEqual(m.verify(two,base,self.locks),base["generation"])
        for i,name in enumerate(base["files"]):
            doc=m.generate(self.root("mutated-"+str(i),name),self.pin,self.locks)
            self.assertNotEqual(doc["generation"],base["generation"],name)
        added=self.root("added");(added/"www/new.css").write_text("new")
        self.assertNotEqual(m.generate(added,self.pin,self.locks)["generation"],base["generation"])
        self.assertNotEqual(m.generate(self.root("new-pin"),"b"*40,self.locks)["generation"],base["generation"])
        self.lock.write_text("changed source lock")
        self.assertNotEqual(m.generate(self.root("new-lock"),self.pin,self.locks)["generation"],base["generation"])
    def test_header_and_installed_mutation(self):
        root=self.root("valid")
        doc=m.generate(root,self.pin,self.locks)
        self.assertIn(b"luci.js?v="+doc["generation"].encode()+m.TIMESTAMP,(root/m.HEADER).read_bytes())
        src=root/"www/luci-static/resources/view/package-manager.js"
        src.write_text("altered")
        with self.assertRaisesRegex(ValueError,"do not match"):m.verify(root,doc,self.locks)
    def test_missing_or_duplicate_marker_fails(self):
        for i,bad in enumerate([b"missing",m.MARKER+b" "+m.MARKER+m.TIMESTAMP,m.MARKER+b"-123"]):
            root=self.root("bad"+str(i));(root/m.HEADER).write_bytes(bad)
            with self.assertRaisesRegex(ValueError,"header version marker"):m.generate(root,self.pin,self.locks)
    def test_missing_required_fails(self):
        root=self.root("missing");(root/m.REQUIRED[1]).unlink()
        with self.assertRaisesRegex(ValueError,"Missing required"):m.generate(root,self.pin,self.locks)
if __name__=="__main__":unittest.main()
