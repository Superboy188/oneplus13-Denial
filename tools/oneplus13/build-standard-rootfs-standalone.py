#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Assemble a clean, kernel-decoupled standard-Linux OnePlus 13 rootfs.

Builds rootfs.squashfs from base Ubuntu GNOME rootfs + Mesa + firmware + audio
UCM/topology + optional SSC sensor runtime, without compiling the kernel.
Kernel modules are supplied at boot by boot-standard.img / boot-ram-standard.img.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from common import sha256

REPO = Path(__file__).resolve().parents[2]


def _load_sanitizer():
    spec = importlib.util.spec_from_file_location(
        "build_standard_rootfs",
        REPO / "tools/oneplus13/build-standard-rootfs.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _copy_file(src: Path, dst: Path, mode: int | None = None) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    if mode is not None:
        dst.chmod(mode)


def overlay_standard_components(
    stage: Path,
    mesa_dir: Path,
    qualified_data: Path,
    audio_tplg: Path,
    ssc_dir: Path | None = None,
) -> dict:
    """Install Mesa, firmware, ALSA UCM/topology, BT helper, and optional SSC."""
    debs = sorted(mesa_dir.glob("erhai-mesa_*.deb"))
    if len(debs) != 1:
        raise SystemExit(f"Expected 1 erhai-mesa_*.deb in {mesa_dir}, found {len(debs)}")
    subprocess.run(["dpkg-deb", "-x", str(debs[0]), str(stage)], check=True)

    # Bluetooth MAC helper
    bt_helper = REPO / "packaging/erhai-device-support/tree/usr/sbin/erhai-bt-address"
    if bt_helper.is_file():
        _copy_file(bt_helper, stage / "usr/sbin/erhai-bt-address", 0o755)

    # Qualified hardware firmware (ADSP, GPU, Wi-Fi, BT, Modem, AW88461 ACF, etc.)
    fw_src = qualified_data / "firmware"
    if not fw_src.is_dir():
        raise SystemExit(f"Missing firmware tree: {fw_src}")
    fw_dst = stage / "usr/lib/firmware"
    shutil.copytree(fw_src, fw_dst, dirs_exist_ok=True)

    # Audio ADSP topology + ALSA UCM + WirePlumber native UCM config
    if not audio_tplg.is_file():
        raise SystemExit(f"Missing audio topology: {audio_tplg}")
    _copy_file(
        audio_tplg,
        stage / "usr/lib/firmware/qcom/sm8750/OnePlus13-Audio-Probe-tplg.bin",
        0o644,
    )
    _copy_file(
        REPO / "devices/oneplus13/audio/OnePlus13-Audio-Probe.conf",
        stage / "usr/share/alsa/ucm2/conf.d/sm8750/OnePlus13-Audio-Probe.conf",
        0o644,
    )
    _copy_file(
        REPO / "devices/oneplus13/audio/HiFi.conf",
        stage / "usr/share/alsa/ucm2/Qualcomm/sm8750/OnePlus13/HiFi.conf",
        0o644,
    )
    _copy_file(
        REPO / "devices/oneplus13/audio/95-oneplus13-desktop-audio.conf",
        stage / "usr/lib/oneplus13-audio/95-oneplus13-desktop-audio.conf",
        0o644,
    )

    # Optional SSC sensor desktop stack
    ssc_installed = False
    if ssc_dir is not None and (ssc_dir / "sensor-inputs/phone-sensor-inputs.tar.gz").is_file():
        sensor_inputs = ssc_dir / "sensor-inputs"
        for name in ("phone-sensor-inputs.tar.gz", "phone-sensor-inputs-manifest.json"):
            _copy_file(sensor_inputs / name, stage / "usr/lib/oneplus13-sensors" / name, 0o644)
        for name in (
            "ram-sensor-attach-only.py",
            "ram-sensor-fileserver.py",
            "ram-sensor-discovery.py",
            "ram-ssc-proxy.py",
            "image-sensors-check.py",
            "ram-sensor-desktop.py",
        ):
            src = REPO / "tools/oneplus13" / name
            if src.is_file():
                _copy_file(src, stage / "usr/libexec" / f"oneplus13-{name}", 0o755)
        sensor_files = [
            ("10-oneplus13-fastrpc.rules", "etc/udev/rules.d/10-oneplus13-fastrpc.rules", 0o644),
            ("net.hadess.SensorProxy.conf", "usr/share/dbus-1/system.d/net.hadess.SensorProxy.conf", 0o644),
            ("net.hadess.SensorProxy.policy", "usr/share/polkit-1/actions/net.hadess.SensorProxy.policy", 0o644),
            ("49-oneplus13-sensor-proxy.rules", "etc/polkit-1/rules.d/49-oneplus13-sensor-proxy.rules", 0o644),
            ("net.hadess.SensorProxy.service", "usr/share/dbus-1/system-services/net.hadess.SensorProxy.service", 0o644),
            ("oneplus13-sensor-setup.service", "usr/lib/systemd/system/oneplus13-sensor-setup.service", 0o644),
            ("oneplus13-sensor-fileserver.service", "usr/lib/systemd/system/oneplus13-sensor-fileserver.service", 0o644),
            ("oneplus13-sensor-proxy.service", "usr/lib/systemd/system/oneplus13-sensor-proxy.service", 0o644),
            ("oneplus13-sensor-stack.target", "usr/lib/systemd/system/oneplus13-sensor-stack.target", 0o644),
        ]
        for src_name, dst_rel, mode in sensor_files:
            _copy_file(REPO / "devices/oneplus13/sensors" / src_name, stage / dst_rel, mode)
        distro_proxy = stage / "etc/systemd/system/iio-sensor-proxy.service"
        distro_proxy.parent.mkdir(parents=True, exist_ok=True)
        if not distro_proxy.exists() and not distro_proxy.is_symlink():
            distro_proxy.symlink_to("/dev/null")
        ssc_installed = True

    return {
        "mesa_deb": debs[0].name,
        "ssc_installed": ssc_installed,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True, help="Base rootfs.squashfs from rootfs.sh")
    parser.add_argument("--mesa", type=Path, required=True, help="Directory containing erhai-mesa_*.deb")
    parser.add_argument("--qualified-data", type=Path, default=REPO / "devices/oneplus13/qualified-data")
    parser.add_argument("--audio-tplg", type=Path, default=REPO / "out/phone-audio/speaker-microphone-probe.tplg")
    parser.add_argument("--ssc", type=Path, default=None, help="Optional out/phone-ssc directory")
    parser.add_argument("--output", type=Path, default=REPO / "out/oneplus13-standard-rootfs")
    args = parser.parse_args()

    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    sanitizer = _load_sanitizer()

    with tempfile.TemporaryDirectory(prefix="op13-std-rootfs-only-") as tmp:
        stage = Path(tmp) / "root"
        subprocess.run(
            ["unsquashfs", "-processors", "2", "-no-progress", "-d", str(stage), str(args.base.resolve())],
            check=True,
        )
        overlay_info = overlay_standard_components(
            stage,
            args.mesa.resolve(),
            args.qualified_data.resolve(),
            args.audio_tplg.resolve(),
            args.ssc.resolve() if args.ssc else None,
        )
        cleanup = sanitizer.sanitize_rootfs_tree(stage)
        dst = out / "rootfs.squashfs"
        subprocess.run(
            [
                "mksquashfs",
                str(stage),
                str(dst),
                "-noappend",
                "-comp",
                "zstd",
                "-processors",
                "2",
                "-mkfs-time",
                "0",
                "-all-time",
                "0",
                "-no-progress",
            ],
            check=True,
        )

    digest = sha256(dst)
    manifest = {
        "scope": "ONEPLUS13_DECOUPLED_STANDARD_ROOTFS_ONLY",
        "kernel_decoupled": True,
        "rootfs_sha256": digest,
        "rootfs_bytes": dst.stat().st_size,
        **overlay_info,
        **cleanup,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (out / "SHA256SUMS").write_text(f"{digest}  rootfs.squashfs\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
