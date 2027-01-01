#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build decoupled standard-Linux OnePlus 13 boot images (kernel + modules only).

Produces both:
  - boot-standard.img      (persistent ext4 rootfs: Ubuntu / Arch ARM / Denial)
  - boot-ram-standard.img  (RAMOS: boots any rootfs.squashfs from 172.16.13.2:8000)

Both images embed /op13-modules.tar.gz inside the initramfs so kernel updates
never require rebuilding the rootfs.
"""
import argparse
import gzip
import importlib
import json
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile

from common import make_cpio, read_cpio, sha256
from stock import Fdt

REPO = Path(__file__).resolve().parents[2]
PARTITION_BYTES = 96 * 1024 ** 2


def build_standard_initramfs(
    base_initramfs: Path,
    modules_tar: Path,
    spr_profile: Path | None = None,
    *, legacy_rootfs: bool = True, regdb_dir: Path | None = None,
    ram_digest: str | None = None,
) -> bytes:
    """Reuse the pinned BusyBox from base_initramfs with the decoupled standard init."""
    entries = read_cpio(gzip.decompress(base_initramfs.read_bytes()))
    init_bytes = (REPO / "devices/oneplus13/standard/init").read_bytes().replace(b"\r\n", b"\n")
    entries.pop("ram-rootfs.sha256", None)
    if ram_digest is not None:
        if len(ram_digest) != 64 or any(c not in '0123456789abcdef' for c in ram_digest):
            raise ValueError("Invalid RAM rootfs digest")
        if 'bin/sha256sum' not in entries:
            raise ValueError("Missing initramfs sha256sum")
        entries['ram-rootfs.sha256'] = dict(mode=stat.S_IFREG | 0o400, major=0, minor=0,
                                            data=(ram_digest + '\n').encode('ascii'))
    entries["init"] = {
        "mode": stat.S_IFREG | 0o755,
        "major": 0,
        "minor": 0,
        "data": init_bytes,
    }
    entries["op13-modules.tar.gz"] = {
        "mode": stat.S_IFREG | 0o644,
        "major": 0,
        "minor": 0,
        "data": modules_tar.read_bytes(),
    }
    for name in ("battery-refresh.py", "oneplus13-battery-refresh.service",
                 "oneplus13-auto-otg.py", "legacy-rootfs.sh"):
        entries.pop(name, None)
    files = ["70-oneplus13-peripherals.rules"]
    if legacy_rootfs:
        files.append("legacy-rootfs.sh")
    for name in files:
        entries[name] = dict(mode=stat.S_IFREG | 0o644, major=0, minor=0,
                             data=(REPO / "devices/oneplus13/standard" / name).read_bytes())
    if regdb_dir is not None:
        for name in ("lib", "lib/firmware"):
            if name in entries and not stat.S_ISDIR(entries[name]["mode"]):
                raise ValueError(f"Unexpected entry at {name}")
            entries[name] = dict(mode=stat.S_IFDIR | 0o755, major=0, minor=0, data=b"")
        for name in ("regulatory.db", "regulatory.db.p7s"):
            data = (regdb_dir / name).read_bytes()
            if not data:
                raise ValueError(f"Empty {name}")
            entries["lib/firmware/" + name] = dict(mode=stat.S_IFREG | 0o644,
                                                   major=0, minor=0, data=data)
    if spr_profile is None:
        spr_profile = REPO / "devices/oneplus13/qualified-data/display-profile.bin"
    if spr_profile.is_file():
        entries["op13-aa569-spr-v1.bin"] = {
            "mode": stat.S_IFREG | 0o644,
            "major": 0,
            "minor": 0,
            "data": spr_profile.read_bytes(),
        }
    raw = make_cpio(
        [
            (name, entry["mode"], entry["data"], entry["major"], entry["minor"])
            for name, entry in sorted(entries.items())
        ]
    )
    return gzip.compress(raw, mtime=0)


def extract_mkbootimg(cache_dir: Path) -> Path:
    source = json.loads((REPO / "kernel/source.json").read_text())
    mk = source["tool_inputs"]["mkbootimg.py"]
    archive = REPO / mk["bundled_archive"]
    if sha256(archive) != mk["archive_sha256"]:
        raise RuntimeError("mkbootimg archive checksum mismatch")
    target = cache_dir / "mkbootimg"
    with tarfile.open(archive) as tf:
        tf.extractall(target, filter="data")
    script = target / "mkbootimg.py"
    if sha256(script) != mk["sha256"]:
        raise RuntimeError("mkbootimg script checksum mismatch")
    return script


def configure_cpu_power(tree: Fdt) -> None:
    """Use SCMI policy maxima for Oryon capacity and bind TSENS to CPU cooling."""
    fresh = max(tree.phandles) + 1
    for cluster, cores in enumerate((6, 2)):
        base = cluster << 16
        leader = tree.nodes[f"/cpus/cpu@{base:x}"]
        for core in range(cores):
            cpu = tree.nodes[f"/cpus/cpu@{base + (core << 8):x}"]
            # Same Oryon core type. arch_topology multiplies this relative
            # weight by each policy's max frequency before normalizing.
            cpu.setdefault("capacity-dmips-mhz", struct.pack(">I", 1024))

        # Each core has two sensors. The two CPUSS sensors cover shared logic.
        zones = [f"cpu-{cluster}-{core}-{i}" for core in range(cores) for i in range(2)]
        zones.extend(f"cpuss-{cluster}-{i}" for i in range(2))
        for name in zones:
            zone = f"/thermal-zones/{name}-thermal"
            maps = zone + "/cooling-maps"
            if maps in tree.nodes:
                continue
            # Keep the SoC's existing hot and critical trips intact.
            tree.nodes[zone]["polling-delay-passive"] = struct.pack(">I", 250)
            trip = struct.pack(">I", fresh)
            fresh += 1
            tree.nodes[zone + "/trips/cpu-passive"] = {
                "phandle": trip,
                "type": b"passive\0",
                "temperature": struct.pack(">I", 90000),
                "hysteresis": struct.pack(">I", 5000),
            }
            tree.nodes[maps] = {}
            tree.nodes[maps + "/map0"] = {
                "trip": trip,
                "cooling-device": leader["phandle"] + struct.pack(">II", 0xffffffff, 0xffffffff),
            }


def configure_ramoops(tree: Fdt) -> None:
    """Use the PJZ110 Android console and pmsg layout on the calibrated RAM map."""
    # Android allocates this region dynamically. Mainline ramoops requires reg,
    # so use the observed base only on the matching high memory bank.
    start = 0x880000000
    console, pmsg = 256 * 1024, 2 * 1024 * 1024
    size = console + pmsg
    path = f"/reserved-memory/ramoops@{start:x}"
    banks = [region for name, props in tree.nodes.items()
             if props.get("device_type") == b"memory\0"
             for region in tree.ranges(name)]
    if not any(lo == start and length >= size for lo, length in banks):
        raise ValueError("ramoops requires the calibrated PJZ110 high memory bank")

    def overlaps(lo, length):
        return length > 0 and lo < start + size and start < lo + length

    if any(overlaps(lo, length) for lo, length in tree.reservations):
        raise ValueError("ramoops overlaps a firmware memory reservation")
    for name, props in tree.nodes.items():
        if name == path:
            if props.get("compatible") != b"ramoops\0":
                raise ValueError(f"Unexpected reservation at {path}")
            continue
        if b"ramoops" in props.get("compatible", b"").split(b"\0"):
            raise ValueError(f"Conflicting ramoops device at {name}")
        if (name.startswith("/reserved-memory/") and "reg" in props
                and any(overlaps(lo, length) for lo, length in tree.ranges(name))):
            raise ValueError(f"ramoops overlaps {name}")

    # No record-size: the console must start at offset zero, before pmsg.
    tree.nodes[path] = {
        "compatible": b"ramoops\0",
        "reg": struct.pack(">QQ", start, size),
        "no-map": b"",
        "console-size": struct.pack(">I", console),
        "pmsg-size": struct.pack(">I", pmsg),
    }


def harden_standard_dtb(base_dtb: bytes, *, native_power_key: bool = False,
                        legacy_cpu_power: bool = True) -> bytes:
    """Apply OnePlus 13 P0 power-rail, ramoops, and sync_state hardening.

    1. Keep vreg_l11b_1p0 (ldob11) pinned on: no panel consumer references it,
       and releasing its boot vote during rpmh-regulator sync_state() crashes.
    2. Match the Android console and pmsg buffers in reserved RAM.
    3. Disable unfinished experimental camera probe nodes so they do not
       block rpmhpd, dispcc, and interconnects from reaching state_synced=1.
    """
    tree = Fdt(base_dtb)
    if legacy_cpu_power:
        configure_cpu_power(tree)
    l11b_path = "/soc@0/rsc@16500000/regulators-0/ldo11"
    node = tree.nodes.get(l11b_path)
    if node is None or node.get("regulator-name") != b"vreg_l11b_1p0\0":
        raise RuntimeError(f"Expected vreg_l11b_1p0 at {l11b_path}")
    node["regulator-boot-on"] = b""
    node["regulator-always-on"] = b""

    configure_ramoops(tree)

    # Disable incomplete P3 camera probe stubs that leave rpmhpd/interconnects unsynced.
    for cam_path in (
        "/soc@0/cci@ac7b000",
        "/soc@0/isp@ad27000",
        "/soc@0/phy@0ada9000",
        "/soc@0/phy@0adab000",
        "/soc@0/phy@0adad000",
        "/soc@0/phy@0adaf000",
        "/soc@0/phy@0adb1000",
        "/soc@0/phy@0adb3000",
    ):
        if cam_path in tree.nodes:
            tree.nodes[cam_path]["status"] = b"disabled\0"

    # Emit standard Linux KEY_SLEEP (142) on short press (< 800 ms), KEY_POWER
    # (116) on long press (>= 800 ms), and KEY_WAKEUP (143) when waking from sleep.
    pwrkey_path = "/soc@0/spmi@c400000/pmic@0/pon@1300/pwrkey"
    if native_power_key:
        # Let the compositor measure press duration, including while DPMS is off.
        key = tree.nodes[pwrkey_path]
        key["linux,code"] = struct.pack(">I", 116)
        key.pop("linux,short-press-code", None)
        key.pop("long-press-ms", None)
    elif pwrkey_path in tree.nodes:
        tree.nodes[pwrkey_path]["linux,short-press-code"] = struct.pack(">I", 142)
        tree.nodes[pwrkey_path]["long-press-ms"] = struct.pack(">I", 800)

    return tree.to_blob()


def make_boot_image(
    mkbootimg: Path,
    kernel_gz: Path,
    ramdisk_gz: Path,
    base_dtb: bytes,
    cmdline: str,
    output: Path,
    geometry: dict,
) -> None:
    tree = Fdt(base_dtb)
    tree.nodes["/chosen"]["bootargs"] = cmdline.encode() + b"\0"
    dtb_blob = tree.to_blob()
    with tempfile.TemporaryDirectory(prefix="op13-std-boot-") as tmp:
        dtb_path = Path(tmp) / "dtb"
        dtb_path.write_bytes(dtb_blob)
        subprocess.run(
            [
                sys.executable,
                str(mkbootimg),
                "--header_version",
                str(geometry.get("header_version", 2)),
                "--pagesize",
                str(geometry.get("page_size", 4096)),
                "--base",
                "0",
                "--kernel_offset",
                str(geometry["kernel_addr"]),
                "--ramdisk_offset",
                str(geometry["ramdisk_addr"]),
                "--tags_offset",
                str(geometry["tags_addr"]),
                "--dtb_offset",
                str(geometry["dtb_addr"]),
                "--kernel",
                str(kernel_gz),
                "--ramdisk",
                str(ramdisk_gz),
                "--dtb",
                str(dtb_path),
                "--cmdline",
                cmdline,
                "--output",
                str(output),
            ],
            check=True,
        )
    if output.stat().st_size > PARTITION_BYTES:
        raise RuntimeError(
            f"{output.name} ({output.stat().st_size} bytes) exceeds 96 MiB boot partition"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel-dir", type=Path, default=REPO / "out/oneplus13")
    parser.add_argument("--output", type=Path, default=REPO / "out/oneplus13-standard-kernel")
    desktops = parser.add_mutually_exclusive_group()
    desktops.add_argument("--denial-ram", action="store_true",
                          help="Denial Mobile on USB port 8014 with native KEY_POWER")
    desktops.add_argument("--arch-ram", action="store_true",
                          help="Use USB port 8013 and allow 45s for RAM rootfs driver loading")
    parser.add_argument("--native-power-key", action="store_true",
                        help="Pass KEY_POWER down/up to the compositor without synthesized sleep")
    args = parser.parse_args()
    if args.denial_ram:
        args.native_power_key = True

    kdir = args.kernel_dir.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)

    kernel_gz = kdir / "Image.gz"
    base_initramfs = kdir / "initramfs.cpio.gz"
    modules_tar = kdir / "modules.tar.gz"
    for required in (kernel_gz, base_initramfs, modules_tar):
        if not required.is_file():
            raise SystemExit(f"Missing kernel artifact: {required}")

    # The calibrated board graph still uses the 7.2 GMU aperture. Check
    # the kernel itself even when the caller supplies an old manifest.
    with gzip.open(kernel_gz, 'rb') as image:
        if b'Linux version 7.2.0-oneplus13' not in image.read(128 * 1024 * 1024):
            raise SystemExit('The calibrated DTB requires a OnePlus 13 Linux 7.2 kernel')

    qdata = REPO / "devices/oneplus13/qualified-data"
    geometry = json.loads((qdata / "boot-geometry.json").read_text())
    # Use the full peripheral DTB graph (same as build-kernel-boot.py):
    # OnePlus13-Audio-Probe + mic + NFC + camera + video + modem/GNSS + IR + USB OTG.
    full_graph = importlib.import_module("camera-gnss-ir-usb-dtb")
    full_dtb, _ = full_graph.derive((qdata / "calibrated.dtb").read_bytes())
    full_dtb = harden_standard_dtb(full_dtb, native_power_key=args.native_power_key)

    ramdisk_bytes = build_standard_initramfs(base_initramfs, modules_tar)
    ramdisk_path = out / "initramfs-standard.cpio.gz"
    ramdisk_path.write_bytes(ramdisk_bytes)
    (out / "oneplus13-standard.dtb").write_bytes(full_dtb)
    (out / "Image.gz").write_bytes(kernel_gz.read_bytes())
    (out / "modules.tar.gz").write_bytes(modules_tar.read_bytes())

    with tempfile.TemporaryDirectory(prefix="op13-mkboot-") as tmp:
        mkbootimg = extract_mkbootimg(Path(tmp))
        persistent_cmdline = (
            "rdinit=/init panic=15 mem_sleep_default=s2idle fw_devlink=on fw_devlink.sync_state=timeout "
            "gnome.is_vm=0 oneplus13.standard=1 oneplus13.root=PARTLABEL=linux_rootfs "
            "qcom_battmgr.oneplus13_otg_auto=1"
        )
        ram_cmdline = (
            "rdinit=/init panic=15 mem_sleep_default=s2idle fw_devlink=on fw_devlink.sync_state=timeout "
            "gnome.is_vm=0 oneplus13.standard=1 oneplus13.ram=1 "
            "qcom_battmgr.oneplus13_otg_auto=1"
        )
        if args.native_power_key:
            persistent_cmdline += " oneplus13.native_power_key=1"
            ram_cmdline += " oneplus13.native_power_key=1"
        if args.arch_ram or args.denial_ram:
            port = 8014 if args.denial_ram else 8013
            ram_cmdline += f" oneplus13.ram_port={port} deferred_probe_timeout=45"
        make_boot_image(
            mkbootimg, kernel_gz, ramdisk_path, full_dtb,
            persistent_cmdline, out / "boot-standard.img", geometry,
        )
        make_boot_image(
            mkbootimg, kernel_gz, ramdisk_path, full_dtb,
            ram_cmdline, out / "boot-ram-standard.img", geometry,
        )

    kmanifest = json.loads((kdir / "manifest.json").read_text()) if (kdir / "manifest.json").is_file() else {}
    files = {
        p.name: {"sha256": sha256(p), "size": p.stat().st_size}
        for p in (out / "Image.gz", out / "boot-ram-standard.img", out / "boot-standard.img",
                  ramdisk_path, out / "modules.tar.gz", out / "oneplus13-standard.dtb")
    }
    manifest = {
        "scope": "ONEPLUS13_DECOUPLED_STANDARD_KERNEL",
        "kernel_release": kmanifest.get("kernel_release", "unknown"),
        "rootfs_decoupled": True,
        "standard_udev_autoload": True,
        "power_key": "native" if args.native_power_key else "split",
        "files": files,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (out / "SHA256SUMS").write_text(
        "".join(f"{info['sha256']}  {name}\n" for name, info in sorted(files.items()))
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
