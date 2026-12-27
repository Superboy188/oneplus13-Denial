# SPDX-License-Identifier: GPL-2.0-only
import gzip
import importlib.util
from pathlib import Path
import stat
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools/oneplus13"
sys.path.insert(0, str(TOOLS))
from common import make_cpio, read_cpio

spec = importlib.util.spec_from_file_location(
    "build_standard_boot", TOOLS / "build-standard-boot.py"
)
std_boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(std_boot)

rootfs_spec = importlib.util.spec_from_file_location(
    "build_standard_rootfs", TOOLS / "build-standard-rootfs.py"
)
std_rootfs = importlib.util.module_from_spec(rootfs_spec)
rootfs_spec.loader.exec_module(std_rootfs)


class StandardBootTests(unittest.TestCase):
    def test_standard_init_embeds_modules_and_disables_legacy_locks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_ramdisk = root / "initramfs.cpio.gz"
            base_raw = make_cpio([
                ("bin", stat.S_IFDIR | 0o755, b"", 0, 0),
                ("bin/busybox", stat.S_IFREG | 0o755, b"ELF", 0, 0),
                ("init", stat.S_IFREG | 0o755, b"#!/bin/sh\necho old\n", 0, 0),
            ])
            base_ramdisk.write_bytes(gzip.compress(base_raw, mtime=0))
            mods = root / "modules.tar.gz"
            mods.write_bytes(b"fake-modules-tar-gz")

            packed = std_boot.build_standard_initramfs(base_ramdisk, mods)
            entries = read_cpio(gzip.decompress(packed))
            self.assertIn("bin/busybox", entries)
            self.assertIn("op13-modules.tar.gz", entries)
            self.assertEqual(entries["op13-modules.tar.gz"]["data"], b"fake-modules-tar-gz")
            init_text = entries["init"]["data"].decode()
            self.assertIn("ONEPLUS13_STANDARD_INIT_STARTED", init_text)
            self.assertIn("install_kernel_modules", init_text)
            self.assertIn("enable_standard_udev", init_text)
            self.assertNotIn("oneplus13.rootfs.sha256", init_text)
            self.assertNotIn("runtime-bindings.private.json", init_text)
            self.assertIn("90-oneplus13-display-manual.conf", init_text)
            self.assertIn("90-oneplus13-manual-audio.conf", init_text)
            self.assertIn("95-oneplus13-desktop-audio.conf", init_text)
            self.assertIn("oneplus13-first-user-audio.service", init_text)

    def test_sanitize_rootfs_tree_removes_legacy_and_preserves_standard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def touch(rel, text="x"):
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)

            def link(rel, target):
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.symlink_to(target)

            # Seed legacy files and units to be removed.
            for rel in std_rootfs.LEGACY_FILES:
                touch(rel)
            for unit in std_rootfs.LEGACY_SYSTEM_UNITS:
                touch(f"usr/lib/systemd/system/{unit}")
                link(f"etc/systemd/system/multi-user.target.wants/{unit}",
                     f"/usr/lib/systemd/system/{unit}")
            # Also seed a dangling wants symlink.
            link("etc/systemd/system/user@1000.service.wants/oneplus13-first-user-audio.service",
                 "/nonexistent/unit")

            # Seed native audio config source.
            touch("usr/lib/oneplus13-audio/95-oneplus13-desktop-audio.conf", "ucm-rule\n")

            # Seed standard/needed units to be preserved.
            keep = [
                "usr/lib/systemd/system/rmtfs.service",
                "usr/lib/systemd/system/tqftpserv.service",
                "usr/lib/systemd/system/ssh.service",
                "usr/lib/systemd/system/oneplus13-display-power.socket",
                "usr/lib/systemd/system/oneplus13-modem.service",
            ]
            for rel in keep:
                touch(rel, "keep")

            report = std_rootfs.sanitize_rootfs_tree(root)
            self.assertTrue(report["native_wireplumber_ucm_enabled"])
            self.assertEqual(
                (root / "etc/wireplumber/wireplumber.conf.d/95-oneplus13-desktop-audio.conf").read_text(),
                "ucm-rule\n",
            )
            for rel in std_rootfs.LEGACY_FILES:
                self.assertFalse((root / rel).exists(), rel)
            for unit in std_rootfs.LEGACY_SYSTEM_UNITS:
                self.assertFalse((root / f"usr/lib/systemd/system/{unit}").exists(), unit)
                for wdir in std_rootfs.WANTS_DIRS:
                    p = root / f"{wdir}/{unit}"
                    self.assertFalse(p.exists() or p.is_symlink(), f"{wdir}/{unit}")
            for rel in keep:
                self.assertTrue((root / rel).exists(), rel)

    def test_harden_standard_dtb_protects_ldob11(self):
        from stock import Fdt
        dtb_path = TOOLS.parents[1] / "devices/oneplus13/qualified-data/calibrated.dtb"
        hardened = std_boot.harden_standard_dtb(dtb_path.read_bytes())
        tree = Fdt(hardened)
        node = tree.nodes["/soc@0/rsc@16500000/regulators-0/ldo11"]
        self.assertEqual(node["regulator-name"], b"vreg_l11b_1p0\0")
        self.assertIn("regulator-boot-on", node)
        self.assertIn("regulator-always-on", node)

    def test_extract_mkbootimg_and_make_boot_image_e2e(self):
        import json
        from common import boot_sections
        qdata = TOOLS.parents[1] / "devices/oneplus13/qualified-data"
        geometry = json.loads((qdata / "boot-geometry.json").read_text())
        dtb = std_boot.harden_standard_dtb((qdata / "calibrated.dtb").read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mkbootimg = std_boot.extract_mkbootimg(root / "mk")
            self.assertTrue(mkbootimg.is_file())
            kernel_gz = root / "Image.gz"
            kernel_gz.write_bytes(gzip.compress(b"fake-kernel", mtime=0))
            ramdisk_gz = root / "initramfs.cpio.gz"
            ramdisk_gz.write_bytes(gzip.compress(b"fake-ramdisk", mtime=0))
            out_img = root / "boot-ram-standard.img"
            std_boot.make_boot_image(
                mkbootimg, kernel_gz, ramdisk_gz, dtb,
                "rdinit=/init fw_devlink=on oneplus13.ram=1",
                out_img, geometry,
            )
            self.assertTrue(out_img.is_file())
            sections = boot_sections(out_img.read_bytes())
            self.assertEqual(sections["kernel"], kernel_gz.read_bytes())
            self.assertEqual(sections["ramdisk"], ramdisk_gz.read_bytes())
            self.assertIn(b"fw_devlink=on", sections["dtb"])


if __name__ == "__main__":
    unittest.main()
