"""Package/ACL/cache policy, without executing any router command."""
import importlib.util,json,os,stat,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P=ROOT/"package/ponwrt-iptv-ui"
spec=importlib.util.spec_from_file_location("version",ROOT/"tools/luci-cache-version.py")
cache=importlib.util.module_from_spec(spec);spec.loader.exec_module(cache)

class IPTVSourceTests(unittest.TestCase):
    def test_no_default_configuration_and_provider_conflict(self):
        folder=P/"root/etc/config"
        self.assertEqual([x.name for x in folder.iterdir()], ["ponwrt_iptv_proxy"])
        self.assertTrue(all(not x.strip() or x.lstrip().startswith("#") for x in (folder/"ponwrt_iptv_proxy").read_text().splitlines()))
        self.assertIn("LUCI_EXTRA_DEPENDS:=!luci-app-iptv (>=0)",(P/"Makefile").read_text())
        boot=(P/"root/etc/init.d/ponwrt-iptv-recovery").read_text()
        self.assertIn("[ ! -f /etc/ponwrt-iptv-manager/pending.json ] ||",boot)
        self.assertNotIn("uci commit",boot)
    def test_least_privilege_and_right_modes(self):
        acl=json.loads((P/"root/usr/share/rpcd/acl.d/luci-app-ponwrt-iptv.json").read_text())["luci-app-ponwrt-iptv"]
        self.assertEqual(acl["read"],{"ubus":{"ponwrt.iptv":["status"]}})
        self.assertEqual(acl["write"],{"ubus":{"ponwrt.iptv":["preview","apply","confirm","rollback"]}})
        for rel in ("usr/libexec/rpcd/ponwrt.iptv","usr/libexec/ponwrt-iptv-private","usr/libexec/ponwrt-iptv-manager.lua","etc/init.d/ponwrt-iptv-recovery"):
            self.assertEqual(stat.S_IMODE((P/"root"/rel).stat().st_mode),0o755)
        self.assertEqual(stat.S_IMODE((P/"htdocs/luci-static/resources/view/iptv/config.js").stat().st_mode),0o644)
        acl_wrapper=(P/"root/usr/libexec/rpcd/ponwrt.iptv").read_text()
        self.assertNotIn("call:boot",acl_wrapper);self.assertNotIn("call:timeout",acl_wrapper)
    def test_any_ui_source_change_invalidates_cache(self):
        pin="df794c7f69361641195a4b336634d1b1c918099c"
        files={str(q.relative_to(P)).replace("/","_"):q for q in P.rglob("*") if q.is_file() and "tests" not in q.parts}
        entries=cache.locks_entries(files)
        original=cache.generation(pin,{},entries)
        for label in ("htdocs_luci-static_resources_view_iptv_config.js","po_zh_Hans_iptv.po","root_usr_libexec_ponwrt-iptv-manager.lua"):
            self.assertIn(label,entries)
            changed=dict(entries);changed[label]="0"*64
            self.assertNotEqual(original,cache.generation(pin,{},changed))
    def test_staging_uses_private_package_aliases(self):
        manager=(P/"root/usr/libexec/ponwrt-iptv-manager.lua").read_text()
        self.assertIn('local prefix="iptv_"..A.random()',manager)
        self.assertIn('cur:set_conf2dir(dir.."/conf2")',manager)
        self.assertIn("c:get_all(aliases[k])",manager)
        self.assertIn("c:commit(aliases[k])",manager)
        self.assertNotIn("c:commit(k)",manager)
    def test_signed_import_scope_is_exact_and_side_effect_free(self):
        env = dict(os.environ, GITHUB_REF="refs/heads/ponwrt-v5-md-test",
                   PONWRT_LUCKY_IPTV_TEST="1", PONWRT_DAE_KERNEL_TEST="1",
                   PONWRT_DUAL_UI="1", PONWRT_SOC="an7581",
                   PONWRT_DEVICE="nokia_xg-040g-md-ubi")
        command = ["bash", str(ROOT/"tools/iptv/install.sh"), "--check-scope"]
        env.pop("PONWRT_LOCAL_EXACT_SOURCE",None)
        self.assertEqual(subprocess.run(command, env=env).returncode, 0)
        for k, v in (("GITHUB_REF", "refs/heads/main"), ("GITHUB_REF", "refs/heads/other"),
                     ("PONWRT_LUCKY_IPTV_TEST", "0"), ("PONWRT_DAE_KERNEL_TEST", "0"),
                     ("PONWRT_DUAL_UI", "0"), ("PONWRT_SOC", "an7583"),
                     ("PONWRT_DEVICE", "nokia_xg-040g-mf-ubi")):
            self.assertNotEqual(subprocess.run(command, env=dict(env, **{k:v})).returncode, 0)
        self.assertEqual(subprocess.run(command, env=dict(env,GITHUB_REF="refs/heads/ponwrt-v2-native-ui-test")).returncode,0)

    def test_source_branch_has_no_push_build(self):
        for f in (ROOT/".github/workflows").glob("*.yml"):
            data=f.read_text()
            if "\n  push:" in data:
                branch=next((l for l in data.splitlines() if l.startswith("    branches:")),None)
                self.assertIsNotNone(branch,f.name)
                self.assertNotIn("iptv-unified-ui-test",branch)
