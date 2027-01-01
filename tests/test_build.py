import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


prepare = module("prepare-config").prepare
collect = module("collect-artifacts").collect
patcher = module("patch-flash")
DEVICE = "nokia_xg-040g-md-ubi"
PREFIX = f"ponwrt-airoha-an7581-{DEVICE}"


class ConfigurationTests(unittest.TestCase):
    def test_storage_packages_and_samba_exclusions(self):
        packages = (ROOT / "public-packages.txt").read_text().splitlines()
        self.assertTrue({"fdisk", "e2fsprogs", "resize2fs"}.issubset(packages))
        self.assertEqual(packages, [name.strip() for name in packages])
        removed = {"samba4-server", "luci-app-samba4", "luci-i18n-samba4-zh-cn"}
        self.assertTrue(removed.isdisjoint(packages))
        config = "".join(f"CONFIG_PACKAGE_{name}=y\n" for name in removed)
        extras = [f"CONFIG_PACKAGE_{name}=y" for name in packages]
        for soc in ("an7581", "an7583"):
            result = prepare(config, soc, "all", extras).splitlines()
            self.assertIn("CONFIG_PACKAGE_e2fsprogs=y", result)
            for name in removed:
                self.assertIn(f"CONFIG_PACKAGE_{name}=n", result)
                self.assertNotIn(f"CONFIG_PACKAGE_{name}=y", result)

    def test_lucky_duplicates_disabled_even_when_upstream_enables_them(self):
        config = f"CONFIG_TARGET_DEVICE_airoha_an7581_DEVICE_{DEVICE}=y\nCONFIG_PACKAGE_luci-app-ddns=y\nCONFIG_PACKAGE_frpc=y\n"
        result = prepare(config, "an7581", DEVICE, [])
        self.assertIn("CONFIG_PACKAGE_luci-app-ddns=n", result)
        self.assertIn("CONFIG_PACKAGE_frpc=n", result)

    def test_lucky_is_optional_but_feed_only_build_can_select(self):
        from unittest.mock import patch
        config=f"CONFIG_TARGET_DEVICE_airoha_an7581_DEVICE_{DEVICE}=y\nCONFIG_PACKAGE_lucky=y\nCONFIG_PACKAGE_luci-app-lucky=y\n"
        with patch.dict(os.environ,{"PONWRT_LUCKY_ONLY":"0"}):
            result=prepare(config,"an7581",DEVICE,[])
            self.assertIn("CONFIG_PACKAGE_lucky=n",result)
            self.assertIn("CONFIG_PACKAGE_luci-app-lucky=n",result)
        with patch.dict(os.environ,{"PONWRT_LUCKY_ONLY":"1"}):
            result=prepare(config,"an7581",DEVICE,["CONFIG_PACKAGE_lucky=y","CONFIG_PACKAGE_luci-app-lucky=y","CONFIG_PACKAGE_luci-i18n-lucky-zh-cn=y"])
            self.assertIn("CONFIG_PACKAGE_lucky=y",result)
            self.assertIn("CONFIG_PACKAGE_luci-app-lucky=y",result)
            self.assertIn("CONFIG_PACKAGE_luci-i18n-lucky-zh-cn=y",result)

    def test_only_requested_device_and_required_package(self):
        base = "\n".join([
            f"CONFIG_TARGET_DEVICE_airoha_an7581_DEVICE_{DEVICE}=y",
            f"CONFIG_TARGET_DEVICE_airoha_an7581_DEVICE_{DEVICE}-usb-sfp=y",
            "CONFIG_PACKAGE_kmod-pon=y",
            "# CONFIG_PACKAGE_curl is not set",
        ])
        result = prepare(base, "an7581", DEVICE, ["CONFIG_PACKAGE_curl=y"])
        self.assertNotIn("usb-sfp", result)
        self.assertIn("CONFIG_PACKAGE_kmod-pon=y", result)
        self.assertIn("CONFIG_PACKAGE_curl=y", result)
        self.assertIn("CONFIG_DEVEL=y", result)
        self.assertIn("CONFIG_CCACHE=y", result)
        self.assertNotIn("# CONFIG_PACKAGE_curl", result)

    def test_unknown_device_rejected(self):
        with self.assertRaises(ValueError):
            prepare("", "an7581", "wrong", [])

    def test_imagebuilder_base_keeps_all_enabled_devices(self):
        devices = ["first", "second"]
        config = "\n".join(f"CONFIG_TARGET_DEVICE_airoha_an7583_DEVICE_{d}=y" for d in devices)
        config += '\n# CONFIG_DEVEL is not set\n'
        result = prepare(config, "an7583", "all", [])
        for device in devices:
            self.assertIn(f"CONFIG_TARGET_DEVICE_airoha_an7583_DEVICE_{device}=y", result)
        for setting in ("CONFIG_IB=y", "CONFIG_IB_STANDALONE=y", "CONFIG_DEVEL=y", "CONFIG_CCACHE=y"):
            self.assertIn(setting, result)
        self.assertNotIn("DEVICE_all=y", result)


class ArtifactTests(unittest.TestCase):
    def test_duplicate_services_block_publication(self):
        path = self.binary / f"{PREFIX}.manifest"
        path.write_text(path.read_text() + "\nfrpc - 1\n")
        with self.assertRaisesRegex(ValueError, "Excluded packages"):
            self.build()
        self.assertFalse(self.out.exists())

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "source"
        self.out = Path(self.tmp.name) / "out"
        self.binary = self.source / "bin/targets/airoha/an7581"
        self.binary.mkdir(parents=True)
        images, hashes = [], []
        for suffix in ("squashfs-sysupgrade", "initramfs-recovery"):
            name = f"{PREFIX}-{suffix}.itb"
            (self.binary / name).write_bytes(b"synthetic test fixture: " + suffix.encode())
            sha = hashlib.sha256((self.binary / name).read_bytes()).hexdigest()
            images.append(dict(name=name, sha256=sha))
            hashes.append(f"{sha}  {name}")
        (self.binary / "sha256sums").write_text("\n".join(hashes))
        (self.binary / "profiles.json").write_text(json.dumps({"profiles": {DEVICE: {"images": images}}}))
        (self.binary / f"{PREFIX}.manifest").write_text("\n".join(
            f"{p} - 1.0" for p in ("luci-app-ponwrt-update", "curl", "jsonfilter", "ca-bundle", "luci-mod-system")))
        self.version = self.source / "files/etc/ponwrt-version"
        self.version.parent.mkdir(parents=True)
        self.version.write_text(f"device={DEVICE}\ntarget=an7581\ncommit={'a' * 40}\nbuilt=20261031-123456\n")

    def build(self):
        collect("firmware", self.source, self.out, "an7581", DEVICE)

    def test_success_and_complete_checksums(self):
        self.build()
        data = json.loads((self.out / "version.json").read_text())
        self.assertEqual(data["file"], f"{PREFIX}-squashfs-sysupgrade.itb")
        self.assertIn(f"/releases/download/{data['version']}/", data["download_url"])
        for line in (self.out / "sha256sums").read_text().splitlines():
            expected, name = line.split("  ")
            self.assertEqual(expected, hashlib.sha256((self.out / name).read_bytes()).hexdigest())

    def test_imagebuilder_accepts_sysupgrade_without_initramfs(self):
        (self.binary / f"{PREFIX}-initramfs-recovery.itb").unlink()
        from unittest.mock import patch
        # Test the legacy collector contract independently of CI's workflow
        # environment; a V3 manifest has its own explicit regression below.
        with patch.dict(os.environ, {"PONWRT_FIRST_PARTY_UI": "0", "PONWRT_DUAL_UI": "0"}):
            collect("imagebuilder", self.source, self.out, "an7581", DEVICE)
        self.assertTrue((self.out / f"{PREFIX}-squashfs-sysupgrade.itb").exists())
        self.assertFalse((self.out / f"{PREFIX}-initramfs-recovery.itb").exists())

    def test_first_party_imagebuilder_requires_each_new_module(self):
        from unittest.mock import patch
        manifest = self.binary / f"{PREFIX}.manifest"
        (self.binary / f"{PREFIX}-initramfs-recovery.itb").unlink()
        packages = ("ponwrt-ui", "ponwrt-ui-system", "ponwrt-ui-network",
                    "ponwrt-ui-services", "ponwrt-ui-hardware", "curl", "jsonfilter", "ca-bundle")
        with patch.dict(os.environ, {"PONWRT_FIRST_PARTY_UI": "1", "PONWRT_DUAL_UI": "0"}):
            with self.assertRaisesRegex(ValueError, "Missing image packages"):
                collect("imagebuilder", self.source, self.out, "an7581", DEVICE)
            for omitted in packages[:5]:
                manifest.write_text("\n".join(f"{p} - 1.0" for p in packages if p != omitted))
                with self.assertRaisesRegex(ValueError, omitted):
                    collect("imagebuilder", self.source, self.out, "an7581", DEVICE)
                self.assertFalse(self.out.exists())
            manifest.write_text("\n".join(f"{p} - 1.0" for p in packages))
            collect("imagebuilder", self.source, self.out, "an7581", DEVICE)
        self.assertTrue((self.out / f"{PREFIX}-squashfs-sysupgrade.itb").exists())

    def test_dual_imagebuilder_requires_original_native_owners_and_each_basic_module(self):
        from unittest.mock import patch
        manifest = self.binary / f"{PREFIX}.manifest"
        (self.binary / f"{PREFIX}-initramfs-recovery.itb").unlink()
        required = ("luci-app-ponwrt-update", "curl", "jsonfilter", "ca-bundle", "luci-mod-system",
                    "ponwrt-ui", "ponwrt-ui-network", "ponwrt-ui-services", "ponwrt-ui-system",
                    "luci-app-airoha-npu", "luci-mod-admin-full", "ponwrt-firmware-lock")
        with patch.dict(os.environ, {"PONWRT_FIRST_PARTY_UI": "0", "PONWRT_DUAL_UI": "1"}):
            for omitted in required:
                manifest.write_text("\n".join(f"{p} - 1.0" for p in required if p != omitted))
                with self.assertRaisesRegex(ValueError, omitted):
                    collect("imagebuilder", self.source, self.out, "an7581", DEVICE)
                self.assertFalse(self.out.exists())
            manifest.write_text("\n".join(f"{p} - 1.0" for p in required))
            collect("imagebuilder", self.source, self.out, "an7581", DEVICE)
        self.assertTrue((self.out / f"{PREFIX}-squashfs-sysupgrade.itb").exists())

    def test_target_manifest_layout_from_run16(self):
        # The pinned upstream's Image/Manifest writes this target-level name.
        target_manifest = self.binary / "ponwrt-airoha-an7581.manifest"
        (self.binary / f"{PREFIX}.manifest").rename(target_manifest)
        self.build()
        self.assertTrue((self.out / target_manifest.name).is_file())

    def test_target_manifest_rejects_multiple_profiles(self):
        (self.binary / f"{PREFIX}.manifest").rename(self.binary / "ponwrt-airoha-an7581.manifest")
        path = self.binary / "profiles.json"
        data = json.loads(path.read_text())
        data["profiles"][DEVICE + "-usb-sfp"] = data["profiles"][DEVICE]
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "exactly one device"):
            self.build()
        self.assertFalse(self.out.exists())

    def test_target_manifest_still_requires_plugin(self):
        (self.binary / f"{PREFIX}.manifest").unlink()
        (self.binary / "ponwrt-airoha-an7581.manifest").write_text("curl - 1.0\n")
        with self.assertRaisesRegex(ValueError, "Missing image packages"):
            self.build()

    def test_device_manifest_takes_precedence(self):
        (self.binary / "ponwrt-airoha-an7581.manifest").write_text("curl - 1.0\n")
        self.build()
        self.assertTrue((self.out / f"{PREFIX}.manifest").is_file())
        self.assertFalse((self.out / "ponwrt-airoha-an7581.manifest").exists())

    def test_missing_manifests_rejected(self):
        (self.binary / f"{PREFIX}.manifest").unlink()
        with self.assertRaisesRegex(ValueError, "Missing package manifest"):
            self.build()

    def test_similar_device_cannot_substitute(self):
        p = self.binary / f"{PREFIX}-squashfs-sysupgrade.itb"
        p.rename(self.binary / f"{PREFIX}-usb-sfp-squashfs-sysupgrade.itb")
        with self.assertRaisesRegex(ValueError, "Missing image"):
            self.build()
        self.assertFalse(self.out.exists())

    def test_modified_image_rejected(self):
        (self.binary / f"{PREFIX}-squashfs-sysupgrade.itb").write_bytes(b"corrupted")
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            self.build()

    def test_missing_plugin_rejected(self):
        (self.binary / f"{PREFIX}.manifest").write_text("curl - 1.0\n")
        with self.assertRaisesRegex(ValueError, "Missing image packages"):
            self.build()

    def test_profile_hash_mismatch_rejected(self):
        p = self.binary / "profiles.json"
        data = json.loads(p.read_text())
        data["profiles"][DEVICE]["images"][0]["sha256"] = "0" * 64
        p.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Profile image mismatch"):
            self.build()

    def test_embedded_device_mismatch_rejected(self):
        self.version.write_text(self.version.read_text().replace(DEVICE, "other"))
        with self.assertRaisesRegex(ValueError, "Embedded device"):
            self.build()

    def test_stale_output_rejected(self):
        self.out.mkdir()
        (self.out / "old.itb").touch()
        with self.assertRaisesRegex(ValueError, "must be empty"):
            self.build()

    def test_packages_can_be_in_base_feed(self):
        base = self.source / "bin/packages/aarch64_cortex-a53/base"
        base.mkdir(parents=True)
        for name in ("luci-app-ponwrt-update", "curl", "jsonfilter"):
            (base / f"{name}-1.0-r1.apk").write_bytes(b"fixture")
        (base / "curl-example-1.0-r1.apk").write_bytes(b"must not collect")
        collect("packages", self.source, self.out, "an7581", DEVICE)
        self.assertEqual(len(list(self.out.glob("*.apk"))), 3)

    def test_missing_package_rejected(self):
        with self.assertRaisesRegex(ValueError, "Expected one"):
            collect("packages", self.source, self.out, "an7581", DEVICE)


class PatchTests(unittest.TestCase):
    def test_patch_once_when_repeated(self):
        src = "return Promise.all(tasks);\nrender([a, b]) { m.readonly = isReadonlyView; }"
        once = patcher.patch(src)
        twice = patcher.patch(once)
        self.assertEqual(twice.count(patcher.BEGIN), 1)
        self.assertEqual(twice, once)
        self.assertEqual(patcher.undo(once), src)
        self.assertNotIn("tasks.push(fs.exec", twice)

    def test_missing_anchor_rejected(self):
        with self.assertRaises(SystemExit):
            patcher.patch("unsupported upstream source")


if __name__ == "__main__":
    unittest.main()
