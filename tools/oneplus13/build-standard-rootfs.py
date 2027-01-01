#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Produce a clean standard-Linux OnePlus 13 rootfs without legacy bringup units."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from common import sha256

LEGACY_FILES = (
    # Modprobe blacklists that block standard udev autoloading.
    "etc/modprobe.d/90-oneplus13-display-manual.conf",
    "etc/modprobe.d/91-oneplus13-unreviewed-peripherals.conf",
    "etc/modprobe.d/92-oneplus13-manual-bringup.conf",
    # Blanket WirePlumber disable rule for ALSA cards.
    "etc/wireplumber/wireplumber.conf.d/90-oneplus13-manual-audio.conf",
    # GDM dependency on legacy firstboot hardware wrapper.
    "etc/systemd/system/gdm.service.d/60-oneplus13-hardware.conf",
    # Legacy user units and custom stereo-filter / sound-effect wrappers.
    "usr/lib/systemd/user/oneplus13-stereo-filter.service",
    "usr/lib/systemd/user/oneplus13-stereo-orientation.service",
    "usr/share/oneplus13/stereo-filter.conf",
    "usr/libexec/oneplus13-stereo-orientation.py",
    "usr/libexec/oneplus13-stereo-session.py",
    "usr/libexec/oneplus13-ram-desktop-volume-check.py",
    "usr/lib/oneplus13-audio/desktop-bindings.json",
    # Obsolete GNOME-bound display-power / power-key compatibility wrappers
    # (replaced by native AA569 DRM DPMS + standard logind/compositor power key).
    "usr/lib/systemd/user/org.gnome.SettingsDaemon.Power.service.d/80-oneplus13-backlight.conf",
    "usr/lib/aarch64-linux-gnu/oneplus13/gsd-backlight-compat.so",
    "usr/lib/udev/rules.d/82-oneplus13-power-key.rules",
    "usr/libexec/oneplus13-display-power.py",
    "usr/libexec/oneplus13-power-key.py",
    "etc/systemd/logind.conf.d/50-oneplus13-bringup.conf",
    "etc/systemd/logind.conf.d/80-oneplus13-power-key.conf",
    # Remove legacy masks from the standard image; Arch RAM has its own policy.
    "etc/systemd/system/sleep.target",
    "etc/systemd/system/suspend.target",
    "etc/systemd/system/hibernate.target",
    "etc/systemd/system/hybrid-sleep.target",
    # Legacy libexec bringup scripts.
    "usr/libexec/oneplus13-runtime-guard",
    "usr/libexec/oneplus13-runtime-usb",
    "usr/libexec/oneplus13-runtime-evidence",
    "usr/libexec/oneplus13-runtime-serial",
    "usr/libexec/oneplus13-qualified-bringup",
    "usr/libexec/oneplus13-native-display",
    "usr/libexec/oneplus13-first-user-audio.py",
    "usr/libexec/oneplus13-ram-desktop-audio.py",
)

LEGACY_SYSTEM_UNITS = (
    "oneplus13-ram-guard.service",
    "oneplus13-ram-deadline.timer",
    "oneplus13-ram-deadline.service",
    "oneplus13-ram-evidence.service",
    "oneplus13-firstboot-hardware.service",
    "oneplus13-persistent-hardware.service",
    "oneplus13-persistent-peripherals.service",
    "oneplus13-ram-usb.service",
    "oneplus13-ram-dhcp.service",
    "oneplus13-ram-http.service",
    "oneplus13-ram-shell.service",
    "oneplus13-ram-serial.service",
    "oneplus13-first-user-audio.service",
    "oneplus13-charger.service",
    "oneplus13-display-power.service",
    "oneplus13-display-power.socket",
    "oneplus13-power-key@.service",
    "oneplus13-nfc.service",
)

WANTS_DIRS = (
    "etc/systemd/system/sysinit.target.wants",
    "etc/systemd/system/multi-user.target.wants",
    "etc/systemd/system/sockets.target.wants",
    "etc/systemd/system/user@1000.service.wants",
)


def _unlink_if_present(path: Path) -> bool:
    if path.is_symlink() or path.exists():
        path.unlink()
        return True
    return False


def sanitize_rootfs_tree(root: Path) -> dict:
    """Remove legacy bringup units/blacklists and enable native ALSA UCM audio."""
    removed = []
    for rel in LEGACY_FILES:
        if _unlink_if_present(root / rel):
            removed.append(rel)

    for unit in LEGACY_SYSTEM_UNITS:
        unit_rel = f"usr/lib/systemd/system/{unit}"
        if _unlink_if_present(root / unit_rel):
            removed.append(unit_rel)
        for wants_dir in WANTS_DIRS:
            link_rel = f"{wants_dir}/{unit}"
            if _unlink_if_present(root / link_rel):
                removed.append(link_rel)

    enabled_audio = False
    ucm_src = root / "usr/lib/oneplus13-audio/95-oneplus13-desktop-audio.conf"
    if ucm_src.is_file():
        ucm_dst = root / "etc/wireplumber/wireplumber.conf.d/95-oneplus13-desktop-audio.conf"
        ucm_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ucm_src, ucm_dst)
        ucm_dst.chmod(0o644)
        enabled_audio = True

    # Identify hardware chassis as handset so systemd-hostnamed / GNOME do not
    # misclassify Qualcomm Gunyah hypervisor as a VM.
    machine_info = root / "etc/machine-info"
    machine_info.parent.mkdir(parents=True, exist_ok=True)
    if machine_info.is_file():
        mi_text = machine_info.read_text()
        if "CHASSIS=" not in mi_text:
            machine_info.write_text(mi_text.rstrip("\n") + "\nCHASSIS=handset\n")
    else:
        machine_info.write_text("CHASSIS=handset\n")
    machine_info.chmod(0o644)

    # Configure standard cross-distro logind power-key / suspend-key policy.
    logind_conf = root / "etc/systemd/logind.conf.d/80-oneplus13-standard-power.conf"
    logind_conf.parent.mkdir(parents=True, exist_ok=True)
    logind_conf.write_text(
        "[Login]\n"
        "HandlePowerKey=ignore\n"
        "HandlePowerKeyLongPress=poweroff\n"
        "HandleSuspendKey=suspend\n"
        "InhibitDelayMaxSec=5\n"
    )
    logind_conf.chmod(0o644)

    # Enable native power menu on long-press KEY_POWER ('interactive') and
    # battery idle suspend in GNOME schema override (short press emits KEY_SLEEP).
    schema_override = root / "usr/share/glib-2.0/schemas/90-oneplus13-mobile.gschema.override"
    if schema_override.is_file():
        text = schema_override.read_text()
        text = text.replace("power-button-action='nothing'", "power-button-action='interactive'")
        text = text.replace("sleep-inactive-battery-type='nothing'", "sleep-inactive-battery-type='suspend'")
        schema_override.write_text(text)
        schemas_dir = schema_override.parent
        if shutil.which("glib-compile-schemas"):
            subprocess.run(["glib-compile-schemas", str(schemas_dir)], check=False)

    return {
        "removed_count": len(removed),
        "removed": removed,
        "native_wireplumber_ucm_enabled": enabled_audio,
        "native_dpms_and_suspend_enabled": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("out/oneplus13-complete-image/rootfs.squashfs"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("out/oneplus13-standard-image"),
    )
    args = parser.parse_args()

    src = args.input.resolve()
    out = args.output.resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Input rootfs squashfs not found: {src}")
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="op13-std-rootfs-") as tmp:
        stage = Path(tmp) / "root"
        subprocess.run(
            ["unsquashfs", "-processors", "2", "-d", str(stage), str(src)],
            check=True,
        )
        report = sanitize_rootfs_tree(stage)
        dst_squashfs = out / "rootfs.squashfs"
        subprocess.run(
            [
                "mksquashfs",
                str(stage),
                str(dst_squashfs),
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

    rootfs_sha = sha256(dst_squashfs)
    manifest = {
        "scope": "ONEPLUS13_STANDARD_LINUX_ROOTFS",
        "source_rootfs_sha256": sha256(src),
        "rootfs_sha256": rootfs_sha,
        "rootfs_bytes": dst_squashfs.stat().st_size,
        **report,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (out / "SHA256SUMS").write_text(f"{rootfs_sha}  rootfs.squashfs\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
