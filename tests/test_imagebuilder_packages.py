import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("ib_packages", Path(__file__).resolve().parents[1] / "tools/imagebuilder-packages.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ImageBuilderPackagesTests(unittest.TestCase):
    def test_cached_samba_packages_are_excluded(self):
        names = ["e2fsprogs", "samba4-server", "luci-app-samba4", "luci-i18n-samba4-zh-cn"]
        metadata = "\n\n".join("Package: " + name for name in names)
        archives = [name + "-1.apk" for name in names]
        self.assertEqual(module.resolve(set(names), metadata, archives), ["e2fsprogs"])

    def test_cached_nlbwmon_and_translations_are_excluded(self):
        names = ["luci-base","nlbwmon","luci-app-nlbwmon","luci-i18n-nlbwmon-zh-cn","luci-i18n-nlbwmon-es"]
        metadata = "\n\n".join("Package: " + name for name in names)
        self.assertEqual(module.resolve(set(names), metadata, [name+"-1.apk" for name in names]),["luci-base"])

    def test_old_base_does_not_restore_lucky_duplicates(self):
        names = ["lucky", "ddns-scripts", "ddns-scripts-cloudflare", "luci-app-wol", "etherwake", "frpc"]
        metadata = "\n\n".join("Package: " + name + "\nVersion: 1" for name in names)
        self.assertEqual(module.resolve(set(names), metadata, [name + "-1.apk" for name in names]), ["ddns-scripts", "ddns-scripts-cloudflare", "etherwake"])

    def test_old_heavy_defaults_are_excluded_but_other_features_remain(self):
        names = ["luci-base", "adguardhome", "luci-app-adguardhome", "luci-i18n-adguardhome-zh-cn", "tailscale", "luci-app-tailscale-community", "luci-app-openclash", "ruby-yaml", "libruby4.0", "zerotier", "lucky", "etherwake"]
        metadata="\n\n".join("Package: "+n for n in names)
        self.assertEqual(module.resolve(set(names),metadata,[n+"-1.apk" for n in names]),["etherwake","luci-base","zerotier"])

    def test_only_real_binary_packages_are_installed(self):
        metadata = "Package: dnsmasq-full\nVersion: 1\n\nPackage: u-boot-test\nBuild-Only: 1\n\nPackage: libexample\nABIVersion: 2026\n"
        selected = {"dnsmasq-full", "dnsmasq_full_auth", "u-boot-test", "libexample", "TAR_ZSTD"}
        self.assertEqual(module.resolve(selected, metadata,
                         ["dnsmasq-full-1.apk", "libexample2026-1.apk", "u-boot-test-1.apk"]),
                         ["dnsmasq-full", "libexample"])
