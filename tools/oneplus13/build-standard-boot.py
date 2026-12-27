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
import subprocess
import sys
import tarfile
import tempfile

from common import make_cpio, read_cpio, sha256
from stock import Fdt

REPO = Path(__file__).resolve().parents[2]
PARTITION_BYTES = 96 * 1024 ** 2


def build_standard_initramfs(base_initramfs: Path, modules_tar: Path) -> bytes:
    """Reuse the pinned BusyBox from base_initramfs with the decoupled standard init."""
    entries = read_cpio(gzip.decompress(base_initramfs.read_bytes()))
    init_bytes = (REPO / "devices/oneplus13/standard/init").read_bytes().replace(b"\r\n", b"\n")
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


def harden_standard_dtb(base_dtb: bytes) -> bytes:
    """Apply OnePlus 13 low-level power-rail protections for standard udev boot.

    On OnePlus 13, no panel consumer explicitly references vreg_l11b_1p0
    (ldob11); releasing its boot vote during rpmh-regulator sync_state()
    crashes the phone. Keep it pinned on.
    """
    tree = Fdt(base_dtb)
    l11b_path = "/soc@0/rsc@16500000/regulators-0/ldo11"
    node = tree.nodes.get(l11b_path)
    if node is None or node.get("regulator-name") != b"vreg_l11b_1p0\0":
        raise RuntimeError(f"Expected vreg_l11b_1p0 at {l11b_path}")
    node["regulator-boot-on"] = b""
    node["regulator-always-on"] = b""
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
    args = parser.parse_args()

    kdir = args.kernel_dir.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)

    kernel_gz = kdir / "Image.gz"
    base_initramfs = kdir / "initramfs.cpio.gz"
    modules_tar = kdir / "modules.tar.gz"
    for required in (kernel_gz, base_initramfs, modules_tar):
        if not required.is_file():
            raise SystemExit(f"Missing kernel artifact: {required}")

    qdata = REPO / "devices/oneplus13/qualified-data"
    geometry = json.loads((qdata / "boot-geometry.json").read_text())
    nfc_dtb = importlib.import_module("nfc-dtb")
    full_dtb, _ = nfc_dtb.derive((qdata / "calibrated.dtb").read_bytes())
    full_dtb = harden_standard_dtb(full_dtb)

    ramdisk_bytes = build_standard_initramfs(base_initramfs, modules_tar)
    ramdisk_path = out / "initramfs-standard.cpio.gz"
    ramdisk_path.write_bytes(ramdisk_bytes)
    (out / "oneplus13-standard.dtb").write_bytes(full_dtb)
    (out / "Image.gz").write_bytes(kernel_gz.read_bytes())
    (out / "modules.tar.gz").write_bytes(modules_tar.read_bytes())

    with tempfile.TemporaryDirectory(prefix="op13-mkboot-") as tmp:
        mkbootimg = extract_mkbootimg(Path(tmp))
        persistent_cmdline = (
            "rdinit=/init panic=15 fw_devlink=on oneplus13.standard=1 "
            "oneplus13.root=PARTLABEL=linux_rootfs "
            "qcom_battmgr.oneplus13_otg_auto=1"
        )
        ram_cmdline = (
            "rdinit=/init panic=15 fw_devlink=on oneplus13.standard=1 "
            "oneplus13.ram=1 qcom_battmgr.oneplus13_otg_auto=1"
        )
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
        for p in sorted(out.iterdir())
        if p.is_file() and p.name not in ("manifest.json", "SHA256SUMS")
    }
    manifest = {
        "scope": "ONEPLUS13_DECOUPLED_STANDARD_KERNEL",
        "kernel_release": kmanifest.get("kernel_release", "unknown"),
        "rootfs_decoupled": True,
        "standard_udev_autoload": True,
        "files": files,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (out / "SHA256SUMS").write_text(
        "".join(f"{info['sha256']}  {name}\n" for name, info in sorted(files.items()))
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
