import copy
import json
import sys
import unittest
from pathlib import Path

REPO=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(REPO/"tools/lucky"))
from daily import plan_update, stable_asset, apply, recipe


class DailyTest(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((REPO/"lucky-feed.json").read_text())
        self.lock=json.loads((REPO/"sources.lock.json").read_text())
        self.old=dict(core=self.cfg["core"],source_release=self.cfg["source_release"],
                      luci=self.cfg["luci"],core_tree="1"*40,luci_tree="2"*40)
        self.asset=dict(core=self.cfg["core"],digest=self.cfg["arm64_tar_sha256"],
                        url="unused",size=1)
        self.new_commit="3"*40
        self.vnext=self.cfg["core"].rsplit(".",1)[0]+"."+str(int(self.cfg["core"].rsplit(".",1)[1])+1)
        self.lnext=self.cfg["luci"].rsplit("-r",1)[0]+"-r"+str(int(self.cfg["luci"].rsplit("-r",1)[1])+1)

    def plan(self,new=None,asset=None):
        return plan_update(self.cfg,self.lock,self.old,new or self.old,asset or self.asset,self.new_commit)

    def test_no_change(self):
        p=self.plan()
        self.assertFalse(p["changed"])
        self.assertEqual(p["config"],self.cfg)
        self.assertEqual(p["lock"],self.lock)

    def test_core_only(self):
        p=self.plan(dict(self.old,core=self.vnext,source_release=1,core_tree="4"*40),
                    dict(self.asset,core=self.vnext,digest="a"*64))
        self.assertTrue(p["core_changed"]); self.assertFalse(p["luci_changed"])
        n,l=apply(p,self.cfg,self.lock)
        self.assertEqual(n["core"],self.vnext); self.assertEqual(n["luci"],self.cfg["luci"])
        self.assertEqual(n["package_release"],2)
        self.assertEqual(l["feeds"]["lucky"]["commit"],self.new_commit)
        self.assertEqual(l["feeds"]["packages"],self.lock["feeds"]["packages"])

    def test_luci_only(self):
        p=self.plan(dict(self.old,luci=self.lnext,luci_tree="4"*40))
        self.assertFalse(p["core_changed"]);self.assertTrue(p["luci_changed"])
        n,l=apply(p,self.cfg,self.lock)
        self.assertEqual(n["package_release"],self.cfg["package_release"]);self.assertEqual(n["luci"],self.lnext)

    def test_core_recipe_only(self):
        p=self.plan(dict(self.old,source_release=self.old["source_release"]+1,core_tree="4"*40))
        n,_=apply(p,self.cfg,self.lock)
        self.assertEqual(n["package_release"],self.cfg["package_release"]+1)

    def test_core_feed_lag_mismatch(self):
        with self.assertRaises(ValueError):
            self.plan(asset=dict(self.asset,core=self.vnext,digest="a"*64))

    def test_same_release_mutated_asset(self):
        with self.assertRaises(ValueError): self.plan(asset=dict(self.asset,digest="c"*64))

    def test_unversioned_recipe_change(self):
        for key in ("core_tree","luci_tree"):
            with self.assertRaises(ValueError): self.plan(dict(self.old,**{key:"f"*40}))

    def test_downgrades(self):
        with self.assertRaises(ValueError): self.plan(asset=dict(self.asset,core="0.0.0"))
        with self.assertRaises(ValueError): self.plan(dict(self.old,luci="0.0.0-r1"))

    def test_api_validation(self):
        c=self.cfg["core"]; filename=f"lucky_{c}_Linux_arm64.tar.gz"
        asset={
          "name":filename,"digest":"sha256:"+self.cfg["arm64_tar_sha256"],"size":100,
          "state":"uploaded","browser_download_url":f"https://github.com/gdy666/lucky/releases/download/v{c}/{filename}"}
        data=dict(tag_name="v"+c,draft=False,prerelease=False,assets=[asset])
        self.assertEqual(stable_asset(data)["digest"],self.cfg["arm64_tar_sha256"])
        for altered in [dict(data,prerelease=True),dict(data,draft=True),dict(data,tag_name="v"+c+"-rc1"),
                        dict(data,assets=[]),dict(data,assets=[asset,asset]),
                        dict(data,assets=[dict(asset,digest=None)]),
                        dict(data,assets=[dict(asset,browser_download_url="https://example.com/fake")])]:
            with self.assertRaises(ValueError): stable_asset(altered)

    def test_apply_rejects_mutation(self):
        p=self.plan(dict(self.old,luci=self.lnext,luci_tree="4"*40))
        for modify in (lambda x:x["config"].update(abi_pin="5"*40),
                       lambda x:x["config"].update(arm64_tar_sha256="a"*64),
                       lambda x:x["lock"]["feeds"]["packages"].update(commit="7"*40),
                       lambda x:x.update(core_changed=True)):
            altered=copy.deepcopy(p);modify(altered)
            with self.assertRaises(ValueError): apply(altered,self.cfg,self.lock)

if __name__=="__main__":unittest.main()
