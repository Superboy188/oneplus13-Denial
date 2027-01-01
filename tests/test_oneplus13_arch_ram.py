# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import subprocess
import unittest

REPO = Path(__file__).resolve().parents[1]
BUILD = REPO / "tools/oneplus13/build-arch-plasma.sh"


class ArchRam(unittest.TestCase):
    def test_no_implicit_download(self):
        result = subprocess.run(["bash", str(BUILD)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Offline by default", result.stdout)

    def test_usb_server_defaults_and_arch_port(self):
        import json
        import hashlib
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "image"
            p.write_bytes(bytes(1048576))
            cmd = ["python3", str(BUILD.with_name("serve-rootfs.py")), "--check-only",
                   "--image", str(p), "--sha256", hashlib.sha256(p.read_bytes()).hexdigest()]
            for port, extra in [(8000, []), (8013, ["--port", "8013"]), (8014, ["--port", "8014"]),
                                (8015, ["--port", "8015"]), (8016, ["--port", "8016"]),
                                (8017, ["--port", "8017"])]:
                result = json.loads(subprocess.check_output(cmd + extra))
                self.assertEqual(result["bind"], f"172.16.13.2:{port}")

    def test_arch_uses_existing_display_and_audio_path(self):
        packages = (REPO / "devices/oneplus13/arch/packages.txt").read_text().split()
        for name in ("plasma-desktop", "plasma-keyboard", "sddm", "wireplumber",
                     "pipewire-pulse", "mesa", "python-gobject", "upower"):
            self.assertIn(name, packages)
        self.assertNotIn("linux-aarch64", packages)
        self.assertNotIn("gnome", packages)

    def test_denial_does_not_replace_kde(self):
        script = BUILD.with_name("build-denial-ram.sh")
        result = subprocess.run(["bash", str(script)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("offline cache", result.stdout)
        cmd = ["python3", str(BUILD.with_name("build-standard-boot.py")),
               "--arch-ram", "--denial-ram"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("not allowed with argument", result.stderr)

    def test_ram_desktop_disables_sleep(self):
        import configparser
        entry = configparser.ConfigParser(interpolation=None)
        entry.read(REPO / "devices/oneplus13/arch/ram-sleep.conf")
        for key in ('AllowSuspend', 'AllowHibernation', 'AllowHybridSleep', 'AllowSuspendThenHibernate'):
            self.assertFalse(entry['Sleep'].getboolean(key, fallback=True))
        self.assertFalse((REPO / 'devices/oneplus13/arch/system-suspend.desktop').exists())

    def test_denial_power_policy(self):
        import configparser
        build = BUILD.with_name("build-denial-ram.sh").read_text()
        self.assertNotIn("arch/20-battery-ready.conf", build)
        self.assertIn("rm -f root/usr/bin/erhai-bt-address root/etc/systemd/system/upower.service.d/20-battery-ready.conf", build)
        self.assertIn("root/etc/systemd/logind.conf.d/80-oneplus13-standard-power.conf", build)
        config = configparser.ConfigParser()
        config.read(REPO / "devices/oneplus13/arch/denial-power.conf")
        for key in ("HandlePowerKey", "HandlePowerKeyLongPress", "HandleSuspendKey"):
            self.assertEqual(config["Login"][key], "ignore")

    def test_denial_portrait_desktop_fits_internal_panel(self):
        import json
        import re
        build = BUILD.with_name("build-denial-ram.sh").read_text()
        settings = json.loads((REPO / "devices/oneplus13/arch/denial-settings.json").read_text())
        self.assertIn("root/etc/xdg/denial/settings.json", build)
        scale = float(re.search(r"printf 'scale=DSI-1,([0-9.]+)", build)[1])
        self.assertEqual(1440 / scale, 576)
        desktop = settings["appearance"]["shellScales"]["DSI-1"]
        self.assertGreaterEqual(desktop, 0.75)
        # Denial 0.7.12 uses 8 units of margin on either side of the launcher.
        width = settings["overlays"]["launcher"]["width"]
        self.assertGreaterEqual(width, 420)
        self.assertLessEqual((width + 16) * scale * desktop, 1440)

    def test_denial_bluetooth_has_no_address_service(self):
        build = BUILD.with_name("build-denial-ram.sh").read_text()
        self.assertIn("test ! -e root/var/lib/erhai/bt-address", build)
        self.assertIn("enable bluetooth.service\n", build)
        self.assertNotIn("install -Dm755 \"$bt", build)
        self.assertIn("bluetooth.service.wants/$unit", build)
        self.assertNotIn("denial-cycle-label.py", build)
        self.assertIn("wireless-regdb", build)
