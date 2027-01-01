#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Offline RAM image integration. The sensor DESTDIR contains no per-device values.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
root=$(realpath -e "$1")
[[ $root == "$repo"/out/* && -f $root/usr/lib/os-release ]]
pkg=$(realpath -m "${OP13_SSC_STAGE:-$repo/out/oneplus13-ssc/stage}")
[[ -s $pkg/SHA256SUMS && -x $pkg/usr/lib/oneplus13-ssc/prepare ]] || {
    echo 'Set OP13_SSC_STAGE to the output of packaging/sensors/native/stage.sh' >&2
    exit 1
}
(cd "$pkg" && sha256sum --quiet -c SHA256SUMS)
# Require the distribution service, D-Bus policy and its existing ABI paths.
for file in usr/lib/systemd/system/iio-sensor-proxy.service usr/lib/iio-sensor-proxy usr/lib/libssc.so.2; do
    [[ -f $root/$file && ! -L $root/$file ]]
done
cp -R --no-preserve=ownership "$pkg/usr/." "$root/usr/"
(cd "$root" && sha256sum --quiet -c "$pkg/SHA256SUMS")
install -Dm644 "$pkg/SHA256SUMS" "$root/usr/share/oneplus13-ssc/SHA256SUMS"
unshare -Ur systemd-hwdb --root="$root" --strict update
unshare -Ur systemctl --root="$root" enable oneplus13-ssc.service
install -Dm644 "$repo/devices/oneplus13/audio/HiFi.conf" "$root/usr/share/alsa/ucm2/Qualcomm/sm8750/OnePlus13/HiFi.conf"
# Retire the old RAM desktop launcher and legacy OTG worker on reused stages.
rm -f "$root/usr/share/applications/system-suspend.desktop" \
    "$root/etc/systemd/system/multi-user.target.wants/oneplus13-auto-otg.service" \
    "$root/etc/systemd/system/oneplus13-auto-otg.service.d/10-restart-on-resume.conf" \
    "$root/usr/lib/systemd/system/oneplus13-auto-otg.service" \
    "$root/usr/libexec/oneplus13-auto-otg.py"
install -Dm644 "$repo/devices/oneplus13/arch/ram-sleep.conf" "$root/etc/systemd/sleep.conf.d/80-oneplus13-ram.conf"
install -Dm644 "$repo/devices/oneplus13/standard/71-oneplus13-media.rules" "$root/usr/lib/udev/rules.d/71-oneplus13-media.rules"
install -Dm644 "$repo/devices/oneplus13/standard/72-oneplus13-usb-pm.rules" "$root/usr/lib/udev/rules.d/72-oneplus13-usb-pm.rules"
for name in hw-test-demo.py hw-test-ui.py; do
    install -Dm755 "$repo/tools/oneplus13/$name" "$root/usr/lib/oneplus13-hw-test/$name"
done
install -Dm755 "$repo/tools/oneplus13/oneplus13-nfc-poll" "$root/usr/bin/oneplus13-nfc-poll"
policy=org.oneplus13.nfc.policy
install -Dm644 "$repo/tools/oneplus13/$policy" "$root/usr/share/polkit-1/actions/$policy"
ln -sfn ../lib/oneplus13-hw-test/hw-test-demo.py "$root/usr/bin/oneplus13-hw-test"
if [[ -s $root/usr/lib/girepository-1.0/Gtk-3.0.typelib ]]; then
    install -Dm644 "$repo/tools/oneplus13/hw-test.desktop" "$root/usr/share/applications/oneplus13-hw-test.desktop"
fi
