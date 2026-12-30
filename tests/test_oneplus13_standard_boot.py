# SPDX-License-Identifier: GPL-2.0-only
import gzip
import importlib.util
from pathlib import Path
import stat
import subprocess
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
    def test_ram_storage_rechecked_before_mount(self):
        init = (TOOLS.parents[1] / "devices/oneplus13/standard/init").read_text()
        verify = init.index('    verify_ram_storage || rescue_shell')
        self.assertLess(init.index('    protect_storage_ro\n'), verify)
        self.assertLess(verify, init.index('mount -t squashfs'))
        func = init[init.index('verify_ram_storage() {'):init.index('find_part() {')]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for dev in ('sda', 'sda1', 'loop0', 'zram0'):
                (root / dev).mkdir()
                (root / dev / 'ro').write_text('0\n')
            (root / 'sda/ro').write_text('1\n')
            # No access to host devices. Simulate the read-only ioctl,
            # including a false success where sysfs still reports writable.
            func = func.replace('/sys/class/block/', './').replace('/dev/', './')
            for action, expected in [('return 1', 1), ('return 0', 1),
                                     ('echo 1 > "$2/ro"', 0)]:
                code = 'blockdev() { ' + action + '; }\n' + func + 'verify_ram_storage'
                result = subprocess.run(['sh', '-c', code], cwd=root)
                self.assertEqual(result.returncode, expected)
            self.assertEqual((root / 'sda1/ro').read_text(), '1\n')
            for dev in ('loop0', 'zram0'):
                self.assertEqual((root / dev / 'ro').read_text(), '0\n')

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
            self.assertIn("op13-aa569-spr-v1.bin", entries)
            self.assertEqual(len(entries["op13-aa569-spr-v1.bin"]["data"]), 176)
            init_text = entries["init"]["data"].decode()
            self.assertIn("ONEPLUS13_STANDARD_INIT_STARTED", init_text)
            self.assertIn("install_kernel_modules", init_text)
            self.assertIn("install_runtime_firmware", init_text)
            self.assertIn("aa569-spr-v1.bin", init_text)
            legacy = entries["legacy-rootfs.sh"]["data"].decode()
            self.assertIn("oneplus13-adsp-start.service", legacy)
            self.assertNotIn("telnetd", init_text)
            self.assertNotIn("battery-refresh", init_text + legacy)
            self.assertNotIn("battery-refresh.py", entries)
            self.assertNotIn("oneplus13-battery-refresh.service", entries)
            self.assertIn("enable_standard_udev", init_text)
            self.assertNotIn("oneplus13.rootfs.sha256", init_text)
            self.assertNotIn("runtime-bindings.private.json", init_text)
            self.assertIn("90-oneplus13-display-manual.conf", legacy)
            self.assertIn("90-oneplus13-manual-audio.conf", legacy)
            self.assertIn("95-oneplus13-desktop-audio.conf", legacy)
            self.assertIn("oneplus13-first-user-audio.service", legacy)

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
                "usr/lib/systemd/system/oneplus13-modem.service",
            ]
            for rel in keep:
                touch(rel, "keep")

            report = std_rootfs.sanitize_rootfs_tree(root)
            self.assertTrue(report["native_wireplumber_ucm_enabled"])
            self.assertTrue(report["native_dpms_and_suspend_enabled"])
            self.assertIn(
                "CHASSIS=handset",
                (root / "etc/machine-info").read_text(),
            )
            self.assertIn(
                "HandleSuspendKey=suspend",
                (root / "etc/systemd/logind.conf.d/80-oneplus13-standard-power.conf").read_text(),
            )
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
        pwrkey = tree.nodes["/soc@0/spmi@c400000/pmic@0/pon@1300/pwrkey"]
        self.assertEqual(pwrkey["linux,short-press-code"], b"\x00\x00\x00\x8e")
        self.assertEqual(pwrkey["long-press-ms"], b"\x00\x00\x03\x20")

    def test_ramoops_matches_android_console_and_pmsg(self):
        from stock import Fdt, cells
        base = (TOOLS.parents[1] / "devices/oneplus13/qualified-data/calibrated.dtb").read_bytes()
        path = "/reserved-memory/ramoops@880000000"
        for native in (False, True):
            tree = Fdt(std_boot.harden_standard_dtb(base, native_power_key=native))
            node = tree.nodes[path]
            self.assertEqual(node["compatible"], b"ramoops\0")
            self.assertEqual(tree.ranges(path), [[0x880000000, 0x240000]])
            self.assertEqual(node["no-map"], b"")
            self.assertEqual(cells(node["console-size"]), [0x40000])
            self.assertEqual(cells(node["pmsg-size"]), [0x200000])
            for key in ("record-size", "ftrace-size", "ecc-size", "mem-type"):
                self.assertEqual(cells(node.get(key, bytes(4))), [0])
            # Replacing a previously hardened tree must remove old crash slots.
            node["record-size"] = (0x40000).to_bytes(4, "big")
            std_boot.configure_ramoops(tree)
            self.assertNotIn("record-size", tree.nodes[path])

    def test_ramoops_rejects_unsafe_placement(self):
        from stock import Fdt
        import struct
        base = (TOOLS.parents[1] / "devices/oneplus13/qualified-data/calibrated.dtb").read_bytes()
        start = 0x880000000
        tree = Fdt(base)
        tree.nodes["/memory@a0000000"]["reg"] = struct.pack(">QQ", start, 0x23ffff)
        with self.assertRaisesRegex(ValueError, "memory bank"):
            std_boot.configure_ramoops(tree)
        tree = Fdt(base)
        tree.reservations.append([start - 4096, 8192])
        with self.assertRaisesRegex(ValueError, "firmware"):
            std_boot.configure_ramoops(tree)
        tree = Fdt(base)
        other = "/reserved-memory/other@88023f000"
        tree.nodes[other] = {"reg": struct.pack(">QQ", start + 0x23f000, 4096)}
        with self.assertRaisesRegex(ValueError, "overlaps"):
            std_boot.configure_ramoops(tree)
        tree = Fdt(base)
        tree.nodes["/reserved-memory/ramoops@880000000"] = {"compatible": b"shared-dma-pool\0"}
        with self.assertRaisesRegex(ValueError, "Unexpected reservation"):
            std_boot.configure_ramoops(tree)
        tree = Fdt(base)
        tree.nodes["/reserved-memory/another"] = {"compatible": b"ramoops\0"}
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            std_boot.configure_ramoops(tree)

    def test_native_power_key_removes_existing_split_press_policy(self):
        from stock import Fdt
        base = (TOOLS.parents[1] / "devices/oneplus13/qualified-data/calibrated.dtb").read_bytes()
        split = std_boot.harden_standard_dtb(base)
        native = std_boot.harden_standard_dtb(split, native_power_key=True)
        key = Fdt(native).nodes["/soc@0/spmi@c400000/pmic@0/pon@1300/pwrkey"]
        self.assertEqual(key["linux,code"], (116).to_bytes(4, "big"))
        self.assertNotIn("linux,short-press-code", key)
        self.assertNotIn("long-press-ms", key)

    def test_standard_full_graph_power_domains_and_thermal_maps(self):
        from stock import Fdt, cells
        qdata = TOOLS.parents[1] / "devices/oneplus13/qualified-data"
        graph = importlib.import_module("camera-gnss-ir-usb-dtb")
        blob, _ = graph.derive((qdata / "calibrated.dtb").read_bytes())
        original = Fdt(blob)
        result = std_boot.harden_standard_dtb(blob)
        tree = Fdt(result)
        self.assertEqual(Fdt(std_boot.harden_standard_dtb(result)).nodes, tree.nodes)
        camera = ["/soc@0/cci@ac7b000", "/soc@0/isp@ad27000"] + [
            f"/soc@0/phy@0{address:x}" for address in range(0xada9000, 0xadb4000, 0x2000)
        ]
        for path in camera:
            self.assertEqual(tree.text(path, "status"), ["disabled"])
        cpus = [props for p, props in tree.nodes.items() if p.startswith("/cpus/cpu@")
                and props.get("device_type") == b"cpu\0"]
        self.assertEqual(len(cpus), 8)
        self.assertEqual({cells(cpu["capacity-dmips-mhz"])[0] for cpu in cpus}, {1024})
        maps = [p for p in tree.nodes if p.startswith("/thermal-zones/cpu")
                and p.endswith("/cooling-maps/map0")]
        self.assertEqual(len(maps), 20)
        for path in maps:
            zone = path.split("/cooling-maps")[0]
            cpu, low, high = cells(tree.nodes[path]["cooling-device"])
            leader = "10000" if zone.split("-")[2] == "1" else "0"
            self.assertEqual(tree.phandles[cpu], "/cpus/cpu@" + leader)
            self.assertEqual((low, high), (0xffffffff, 0xffffffff))
            trip = tree.phandles[cells(tree.nodes[path]["trip"])[0]]
            self.assertEqual(trip, zone + "/trips/cpu-passive")
            self.assertEqual(tree.text(trip, "type"), ["passive"])
            self.assertEqual(cells(tree.nodes[trip]["temperature"]), [90000])
        for path, props in original.nodes.items():
            if "/trips/" in path or path.startswith("/thermal-zones/gpuss"):
                self.assertEqual(tree.nodes[path], props)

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
