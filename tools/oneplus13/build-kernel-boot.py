#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fast kernel-only boot image builder (boot.img, boot-debug.img, boot-ram.img).

Builds persistent/USB boot images directly from out/oneplus13 (kernel job) and
devices/oneplus13/qualified-data without rebuilding rootfs, Mesa, or SSC.
"""
import argparse
import gzip
import importlib
import json
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from common import boot_sections, make_cpio, read_cpio, sha256
from desktop import derive
from native import build_initramfs
from stock import Fdt

REPO = Path(__file__).resolve().parents[2]


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", type=Path, default=REPO / "out/oneplus13")
    parser.add_argument(
        "--qualified-data",
        type=Path,
        default=REPO / "devices/oneplus13/qualified-data",
    )
    parser.add_argument(
        "--output", type=Path, default=REPO / "out/oneplus13-kernel-boot"
    )
    args = parser.parse_args()

    kernel = args.kernel.resolve()
    qdata = args.qualified_data.resolve()
    out = args.output.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    km = json.loads((kernel / "manifest.json").read_text(encoding="utf-8"))
    release = km["kernel_release"]
    commit = km["integration_commit"]

    native_helper = (REPO / "devices/oneplus13/start-native-display").read_bytes()
    packed, _ = build_initramfs(
        (kernel / "initramfs.cpio.gz").read_bytes(),
        (kernel / "modules.tar.gz").read_bytes(),
        release,
        None,
        native_helper,
        encoded_profile=(qdata / "display-profile.bin").read_bytes(),
    )
    packed, _ = derive(packed)
    files = read_cpio(gzip.decompress(packed))
    init = files["init"]["data"]
    old_sleep = b"  sleep 900 &\n"
    if init.count(old_sleep) == 1:
        files["init"]["data"] = init.replace(old_sleep, b"  sleep 600 &\n")
    # Bundle ADSP firmware into initramfs so external USB OTG boot can start
    # ADSP + pmic_glink + VBUS 5V before mounting PARTLABEL=linux_rootfs.
    adsp_dir = qdata / "firmware/qcom/sm8750/erhai"
    for d in (
        "lib",
        "lib/firmware",
        "lib/firmware/qcom",
        "lib/firmware/qcom/sm8750",
        "lib/firmware/qcom/sm8750/erhai",
    ):
        files.setdefault(
            d, {"mode": 0o040755, "major": 0, "minor": 0, "data": b""}
        )
    adsp_files = sorted(p for p in adsp_dir.glob("adsp*") if p.is_file())
    if not adsp_files:
        raise ValueError("Missing ADSP firmware files for early USB OTG bringup")
    for fw in adsp_files:
        files["lib/firmware/qcom/sm8750/erhai/" + fw.name] = {
            "mode": 0o100644,
            "major": 0,
            "minor": 0,
            "data": fw.read_bytes(),
        }
    packed = gzip.compress(
        make_cpio(
            [
                (n, e["mode"], e["data"], e["major"], e["minor"])
                for n, e in sorted(files.items())
            ]
        ),
        mtime=0,
    )

    graph = importlib.import_module("camera-gnss-ir-usb-dtb")
    dtb_blob, _ = graph.derive((qdata / "calibrated.dtb").read_bytes())

    nonce = secrets.token_hex(12)
    ram_cmdline = (
        "rdinit=/init panic=15 mem_sleep_default=s2idle oneplus13.desktop=1 "
        "oneplus13.usb_host_probe=1 qcom_battmgr.oneplus13_otg_auto=1 "
        "oneplus13.first_user_audio=1 oneplus13.session=" + nonce
    )
    tree = Fdt(dtb_blob)
    tree.nodes["/chosen"]["bootargs"] = (ram_cmdline + "\0").encode()
    ram_dtb = tree.to_blob()

    geometry = json.loads((qdata / "boot-geometry.json").read_text(encoding="utf-8"))
    locks = json.loads((REPO / "kernel/source.json").read_text(encoding="utf-8"))[
        "tool_inputs"
    ]

    with tempfile.TemporaryDirectory(prefix="op13-kernel-boot-") as temp:
        tmp = Path(temp)
        for name in ("mkbootimg.py", "avbtool.py"):
            pin = locks[name]
            archive = REPO / pin["bundled_archive"]
            if sha256(archive) != pin["archive_sha256"]:
                raise ValueError("AOSP build input changed: " + name)
            with tarfile.open(archive) as source:
                if name == "mkbootimg.py":
                    source.extractall(tmp, filter="data")
                else:
                    (tmp / name).write_bytes(
                        source.extractfile(pin["archive_path"]).read()
                    )
            if sha256(tmp / name) != pin["sha256"]:
                raise ValueError("AOSP tool hash mismatch: " + name)

        ramdisk_path = tmp / "initramfs-desktop.cpio.gz"
        ramdisk_path.write_bytes(packed)
        dtb_path = tmp / "sm8750-oneplus13-automatic-usb.dtb"
        dtb_path.write_bytes(ram_dtb)

        boot_ram = out / "boot-ram.img"
        run(
            sys.executable,
            tmp / "mkbootimg.py",
            "--header_version",
            "2",
            "--pagesize",
            "4096",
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
            kernel / "Image.gz",
            "--ramdisk",
            ramdisk_path,
            "--dtb",
            dtb_path,
            "--cmdline",
            ram_cmdline,
            "--output",
            boot_ram,
        )
        if boot_sections(boot_ram.read_bytes()) != {
            "kernel": (kernel / "Image.gz").read_bytes(),
            "ramdisk": packed,
            "dtb": ram_dtb,
        }:
            raise ValueError("boot-ram.img section readback mismatch")

        key = tmp / "avb.pem"
        run("openssl", "genrsa", "-out", key, "4096")

        run(
            sys.executable,
            REPO / "tools/oneplus13/persistent.py",
            "--base-boot",
            boot_ram,
            "--output",
            out / "boot.img",
            "--mkbootimg",
            tmp / "mkbootimg.py",
            "--avbtool",
            tmp / "avbtool.py",
            "--key",
            key,
        )
        run(
            sys.executable,
            REPO / "tools/oneplus13/persistent.py",
            "--base-boot",
            boot_ram,
            "--output",
            out / "boot-debug.img",
            "--mkbootimg",
            tmp / "mkbootimg.py",
            "--avbtool",
            tmp / "avbtool.py",
            "--key",
            key,
            "--debug",
        )

    shutil.copyfile(kernel / "modules.tar.gz", out / "modules.tar.gz")
    shutil.copyfile(kernel / "kernel.config", out / "kernel.config")

    file_hashes = {
        p.name: sha256(p) for p in sorted(out.iterdir()) if p.is_file()
    }
    manifest = {
        "scope": "ONEPLUS13_FAST_KERNEL_BOOT_IMAGES",
        "source_commit": commit,
        "kernel_release": release,
        "root_spec": "PARTLABEL=linux_rootfs",
        "files": file_hashes,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    file_hashes["manifest.json"] = sha256(out / "manifest.json")
    (out / "SHA256SUMS").write_text(
        "".join(f"{h}  {n}\n" for n, h in sorted(file_hashes.items())),
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
