#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Offline extension of the staged Arch ARM Plasma root. Never edit the fallback.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
base=$repo/out/arch
work=$repo/out/denial
out=$repo/out/oneplus13-denial
# Keep the verified USB image available until the replacement passes checks.
case "${1:-}" in
    --candidate) out=$out/candidate ;;
    --install|--finish) ;;
    *) echo "Use --install from the signed offline cache or --finish/--candidate on an existing stage"; exit 2 ;;
esac
key=AE4108FA5E91E26BE0EE331E0F5B3AD16E023091
mkdir -p "$work" "$out"
cd "$work"
exec 9>build.lock
flock -n 9
case "$1" in
    --install)
        # pkgs holds the packages and detached signatures. Use local files only.
        [[ ! -e root && -s denial.db && -s denial.asc && -d pkgs ]]
        mkdir -m700 -p gpg
        [[ $(gpg --homedir "$PWD/gpg" --with-colons --show-keys denial.asc | awk -F: '$1=="fpr" && !seen++ {print $10}') == "$key" ]]
        gpg --homedir "$PWD/gpg" --batch --import "$base/root/usr/share/pacman/keyrings/archlinuxarm.gpg" denial.asc
        printf '%s:6:\n' 68B3537F39A313B3E574D06777193F152BDBE6A6 "$key" | gpg --homedir "$PWD/gpg" --import-ownertrust
        unshare -Ur cp -a "$base/root" root
        cp denial.db root/var/lib/pacman/sync/
        {
            printf '[options]\nArchitecture = aarch64\nSigLevel = Required DatabaseOptional\n'
            for db in core extra alarm denial; do printf '[%s]\nServer = file://%s/pkgs\n' "$db" "$PWD"; done
        } >offline.conf
        pacman=$(command -v pacman || echo "$base/utils/usr/bin/pacman")
        LD_LIBRARY_PATH="$base/utils/usr/lib/x86_64-linux-gnu" unshare -Ur "$pacman" --noconfirm \
            -r "$PWD/root" --config "$PWD/offline.conf" --gpgdir "$PWD/gpg" --cachedir "$PWD/pkgs" \
            -S --noscriptlet --needed denial bluez bluez-utils bluedevil zram-generator wireless-regdb
        ;;
esac
[[ -d root && ! -L root && ! root -ef "$base/root" && ! -e root/var/lib/pacman/db.lck ]]
grep -qx ID=archarm root/usr/lib/os-release
for desc in root/var/lib/pacman/local/*/desc; do
    grep -A1 '^%VALIDATION%$' "$desc" | grep -qx pgp || { echo "Unsigned package $desc" >&2; exit 1; }
done
if grep -Eq '^(boot/(Image[^/]*|vmlinuz[^/]*)|usr/lib/modules/[^/]+/(vmlinuz|modules\.builtin|kernel/.+\.ko(\..+)?))$' root/var/lib/pacman/local/*/files; then
    echo "Unexpected distro kernel in RAM rootfs" >&2
    exit 1
fi
install -m755 "$(command -v qemu-aarch64)" root/qemu
run() { unshare -Ur chroot root /qemu -E HOME=/root "/usr/bin/$@"; }
run pacman -Dk
run pacman -Q > "$out/packages.txt.tmp"
mv "$out/packages.txt.tmp" "$out/packages.txt"
run pacman -Q denial denial-flutter-engine bluez bluez-utils bluedevil zram-generator wireless-regdb
for f in usr/share/wayland-sessions/{denial,plasma}.desktop usr/lib/systemd/user/denial-session.target \
         usr/lib/denial/flutter/{data/icudtl.dat,lib/libapp.so,lib/libflutter_engine.so} \
         usr/bin/{Xwayland,denial-session,deniald,denialctl} usr/lib/dbus-daemon-launch-helper; do
    test -s "root/$f"
done
# Reject a stale locally patched settings binary in a reused staging tree.
settings=usr/lib/denial-apps/settings
digest=$(gzip -dc root/var/lib/pacman/local/denial-[0-9]*/mtree |
    awk -v path="./$settings" '$1 == path {for (i=2; i<=NF; i++) if (sub(/^sha256digest=/, "", $i)) print $i}')
[[ $digest =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$digest" "root/$settings" | sha256sum -c -
bash -n root/usr/bin/denial-session
unshare -Ur systemd-sysusers --root="$PWD/root"
run ldconfig
run glib-compile-schemas /usr/share/glib-2.0/schemas
run gio-querymodules /usr/lib/gio/modules
run update-mime-database /usr/share/mime
# Refresh UCM on a reused stage as well as on a new installation.
install -Dm644 "$repo/devices/oneplus13/audio/OnePlus13-Audio-Probe.conf" \
    root/usr/share/alsa/ucm2/conf.d/sm8750/OnePlus13-Audio-Probe.conf
install -Dm644 "$repo/devices/oneplus13/audio/HiFi.conf" \
    root/usr/share/alsa/ucm2/Qualcomm/sm8750/OnePlus13/HiFi.conf
install -Dm644 "$repo/devices/oneplus13/arch/system-suspend.desktop" root/usr/share/applications/system-suspend.desktop
run desktop-file-validate /usr/share/applications/system-suspend.desktop
install -Dm755 "$repo/devices/oneplus13/arch/battery-details.py" root/usr/bin/oneplus13-battery-details
install -Dm644 "$repo/devices/oneplus13/arch/battery-details.desktop" root/usr/share/applications/battery-details.desktop
run desktop-file-validate /usr/share/applications/battery-details.desktop
run python3 -B /usr/bin/oneplus13-battery-details --json
test -s root/usr/lib/girepository-1.0/Gtk-3.0.typelib
run python3 -B -c "import gi"
run update-desktop-database /usr/share/applications
run gtk-query-immodules-3.0 --update-cache
for theme in root/usr/share/icons/*; do
    if [[ -f $theme/index.theme ]]; then run gtk-update-icon-cache -q -t "/${theme#root/}"; fi
done
run fc-cache -s
# Retire only the legacy image-wide clone. Preserve locally supplied policy.
clone=etc/NetworkManager/conf.d/90-oneplus13-wifi-identity.conf
if [[ -f root/$clone ]] && cmp -s "root/$clone" "$repo/devices/oneplus13/desktop/90-oneplus13-wifi-identity.conf"; then
    rm "root/$clone"
fi
# This image receives its local Bluetooth address via the firmware node.
test ! -e root/var/lib/erhai/bt-address
for unit in erhai-bt-address-generate.service erhai-bt-address.service; do
    rm -f "root/etc/systemd/system/bluetooth.service.wants/$unit" "root/usr/lib/systemd/system/$unit"
done
rm -f root/usr/bin/erhai-bt-address root/etc/systemd/system/upower.service.d/20-battery-ready.conf
unshare -Ur systemctl --root="$PWD/root" enable bluetooth.service
for file in regulatory.db regulatory.db.p7s; do
    test -s "root/usr/lib/firmware/$file"
done
# Install policy with the system it belongs to, never overmount a running helper.
install -Dm755 "$repo/tools/oneplus13/auto-otg.py" root/usr/libexec/oneplus13-auto-otg.py
install -Dm644 "$repo/devices/oneplus13/desktop/oneplus13-auto-otg.service" \
    root/usr/lib/systemd/system/oneplus13-auto-otg.service
install -Dm644 "$repo/devices/oneplus13/arch/otg-restart.conf" \
    root/etc/systemd/system/oneplus13-auto-otg.service.d/10-restart-on-resume.conf
install -Dm644 "$repo/devices/oneplus13/arch/denial-power.conf" \
    root/etc/systemd/logind.conf.d/80-oneplus13-standard-power.conf
printf 'CHASSIS=handset\n' >root/etc/machine-info
sed -i 's/^Session=plasma.desktop$/Session=denial.desktop/' root/etc/sddm.conf.d/10-oneplus13.conf
grep -qx 'Session=denial.desktop' root/etc/sddm.conf.d/10-oneplus13.conf
sed -i '/^DENIAL_SHELL_PROFILE=/d' root/etc/denial/session.conf
printf 'DENIAL_SHELL_PROFILE=mobile\n' >>root/etc/denial/session.conf
# Keep the full panel mode. Scale the desktop controls independently of
# the mobile UI and apps, using Denial's overridable XDG defaults.
install -Dm644 "$repo/devices/oneplus13/arch/denial-settings.json" root/etc/xdg/denial/settings.json
install -Dm644 "$repo/devices/oneplus13/arch/zram-generator.conf" root/etc/systemd/zram-generator.conf
test -x root/usr/lib/systemd/system-generators/zram-generator
sed -i '/^scale=DSI-1,/d' root/etc/denial/outputs.conf
printf 'scale=DSI-1,2.5\n' >>root/etc/denial/outputs.conf
run deniald --version
run bluetoothctl --version
unshare -Ur mksquashfs root "$out/rootfs.squashfs.tmp" -pf "$base/owners" -comp zstd -Xcompression-level 12 \
    -b 1M -processors 6 -noappend -no-progress -e qemu var/log/pacman.log "home/$(id -un)" root/.cache root/.config tmp/.config
mv "$out/rootfs.squashfs.tmp" "$out/rootfs.squashfs"
cd "$out"
sha256sum rootfs.squashfs packages.txt >SHA256SUMS.tmp
mv SHA256SUMS.tmp SHA256SUMS
