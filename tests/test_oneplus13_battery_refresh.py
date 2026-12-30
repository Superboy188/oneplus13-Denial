# SPDX-License-Identifier: GPL-2.0-only
import gzip
import importlib
from pathlib import Path
import stat
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/oneplus13"))
boot = importlib.import_module("build-standard-boot")


class NativeRamBoot(unittest.TestCase):
    def test_repacking_drops_legacy_helpers_and_requires_complete_regdb(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "base.gz"
            old = ["battery-refresh.py", "oneplus13-battery-refresh.service",
                   "oneplus13-auto-otg.py", "legacy-rootfs.sh"]
            base.write_bytes(gzip.compress(boot.make_cpio(
                [(name, stat.S_IFREG | 0o644, b"obsolete", 0, 0) for name in old])))
            modules = root / "modules"
            modules.write_bytes(b"test")

            def pack():
                data = boot.build_standard_initramfs(base, modules, legacy_rootfs=False, regdb_dir=root)
                return boot.read_cpio(gzip.decompress(data))

            (root / "regulatory.db").write_bytes(b"db")
            sig = root / "regulatory.db.p7s"
            with self.assertRaises(FileNotFoundError):
                pack()
            sig.touch()
            with self.assertRaises(ValueError):
                pack()
            sig.write_bytes(b"signature")
            entries = pack()
            self.assertFalse(set(old).intersection(entries))
            self.assertEqual(entries["lib/firmware/regulatory.db"]["data"], b"db")
            self.assertEqual(entries["lib/firmware/regulatory.db.p7s"]["data"], b"signature")
            for name in (b"telnetd", b"battery-refresh", b"auto-otg.py", b"gnome", b"upower"):
                self.assertNotIn(name, entries["init"]["data"])
