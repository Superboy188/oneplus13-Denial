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

    def test_harden_standard_dtb_protects_ldob11(self):
        from stock import Fdt
        dtb_path = TOOLS.parents[1] / "devices/oneplus13/qualified-data/calibrated.dtb"
        hardened = std_boot.harden_standard_dtb(dtb_path.read_bytes())
        tree = Fdt(hardened)
        node = tree.nodes["/soc@0/rsc@16500000/regulators-0/ldo11"]
        self.assertEqual(node["regulator-name"], b"vreg_l11b_1p0\0")
        self.assertIn("regulator-boot-on", node)
        self.assertIn("regulator-always-on", node)


if __name__ == "__main__":
    unittest.main()
