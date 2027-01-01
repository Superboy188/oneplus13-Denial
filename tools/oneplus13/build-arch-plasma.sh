#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Cross-build a RAM-only Arch Linux ARM Plasma image from a signed package cache.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
cd "$repo"
device=$repo/devices/oneplus13
work=$repo/out/arch
out=$repo/out/oneplus13-arch
mkdir -p "$work" "$out"
cd "$work"
packages=$(cat "$device/arch/packages.txt")
if [[ ${1:-} != --finish ]]; then
    [[ ${1:-} == --download ]] || { echo "Offline by default. Use --finish with staged packages or --download with OP13_DIRECT_IFACE and OP13_MIRROR_IP."; exit 2; }
fi
: "${OP13_UNLOCK_FILE:?Set OP13_UNLOCK_FILE to an absolute private RAM unlock file}"
[[ $OP13_UNLOCK_FILE = /* && -f $OP13_UNLOCK_FILE && ! -L $OP13_UNLOCK_FILE && -s $OP13_UNLOCK_FILE ]] || {
    echo "RAM unlock file must be an absolute, nonempty regular file, not a symlink" >&2; exit 1;
}
unlock_mode=$(stat -c '%a' -- "$OP13_UNLOCK_FILE")
[[ $(stat -c '%u' -- "$OP13_UNLOCK_FILE") == "$EUID" ]] && (( (8#$unlock_mode & 077) == 0 )) || {
    echo "RAM unlock file must belong to the current user and deny group/other access" >&2; exit 1;
}
if [[ $1 == --download ]]; then
    iface=${OP13_DIRECT_IFACE:?Set the physical network interface}
    address=${OP13_MIRROR_IP:?Set the real IPv4 address of the HTTPS mirror}
    python3 -c 'import sys,ipaddress; sys.exit(not ipaddress.IPv4Address(sys.argv[1]).is_global)' "$address"
    [[ $iface =~ ^[[:alnum:]_.-]+$ && -d /sys/class/net/$iface/device ]]
    ip -4 route get "$address" oif "$iface" | grep -Fq "dev $iface "
    unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
    direct_curl() {
        curl -q --proxy '' --interface "if!$iface" --resolve "mirrors.ustc.edu.cn:443:$address" \
            --proto '=https' --fail --silent --show-error --retry 3 "$@"
    }
    [[ ! -e root/usr ]] || { echo "Use a fresh out/arch/root or --finish"; exit 1; }
    mkdir -p pkgs root/var/lib/pacman/sync
    mkdir -m700 -p gpg
    mirror=https://mirrors.ustc.edu.cn/archlinuxarm/aarch64
    printf '[options]\nArchitecture = aarch64\nSigLevel = Required DatabaseOptional\nXferCommand = /usr/bin/curl -q --noproxy * --interface if!%s --resolve mirrors.ustc.edu.cn:443:%s --proto =https --fail --silent --show-error --retry 3 -o %%o %%u\n' "$iface" "$address" > pacman.conf
    for db in core extra alarm; do
        direct_curl "$mirror/$db/$db.db" -o "root/var/lib/pacman/sync/$db.db"
        printf '[%s]\nServer = %s/%s\n' "$db" "$mirror" "$db" >> pacman.conf
    done
    direct_curl "$mirror/core/archlinuxarm-keyring-20240419-2-any.pkg.tar.xz" -o keyring.tar.xz
    echo '3cb36869edfe413672a6e932cc55d7f8386e1a9d3b38663cfb3bc6fe0d146e21  keyring.tar.xz' | sha256sum -c
    tar xOf keyring.tar.xz usr/share/pacman/keyrings/archlinuxarm.gpg | gpg --homedir "$PWD/gpg" --batch --import
    echo '68B3537F39A313B3E574D06777193F152BDBE6A6:6:' | gpg --homedir "$PWD/gpg" --import-ownertrust
    # The first transaction into an empty root has no pre-install hooks.
    # Cross-architecture post-install cache generators are run explicitly below.
    unshare -Ur pacman --config "$PWD/pacman.conf" --gpgdir "$PWD/gpg" -r "$PWD/root" \
        --cachedir "$PWD/pkgs" --noconfirm --noscriptlet -S $packages >install.log 2>&1
fi
[[ -f root/usr/lib/os-release && ! -L root && ! -e root/var/lib/pacman/db.lck ]]
grep -qx ID=archarm root/usr/lib/os-release
for desc in root/var/lib/pacman/local/*/desc; do
    grep -A1 '^%VALIDATION%$' "$desc" | grep -qx pgp || { echo "Unsigned package $desc"; exit 1; }
done
install -m755 "$(command -v qemu-aarch64)" root/qemu
run() { unshare -Ur chroot root /qemu -E HOME=/root "/usr/bin/$@"; }
sed -i '/^\[aur\]$/,+1d' root/etc/pacman.conf
run pacman -Q > "$out/packages.txt"
run pacman -Dk
# The RAM boot image owns the kernel and its modules. Check installed files,
# including transitive packages, without rejecting linux-api-headers.
if grep -Eq '^(boot/(Image[^/]*|vmlinuz[^/]*)|usr/lib/modules/[^/]+/(vmlinuz|modules\.builtin|kernel/.+\.ko(\..+)?))$' root/var/lib/pacman/local/*/files; then
    echo "Unexpected distro kernel or modules in the Arch RAM rootfs" >&2
    exit 1
fi
for pkg in $packages; do grep -q "^$pkg " "$out/packages.txt"; done
unshare -Ur systemd-sysusers --root="$PWD/root"
run ldconfig
run glib-compile-schemas /usr/share/glib-2.0/schemas
unshare -Ur systemd-hwdb --root="$PWD/root" update
run gio-querymodules /usr/lib/gio/modules
run update-mime-database /usr/share/mime
for f in root/usr/share/fontconfig/conf.default/*; do
    ln -sfn "/${f#root/}" "root/etc/fonts/conf.d/${f##*/}"
done
run fc-cache -s
run trust extract --overwrite --comment --format=pem-bundle --filter=ca-anchors \
    --purpose=server-auth /etc/ca-certificates/extracted/tls-ca-bundle.pem
gzip -dc root/usr/share/i18n/charmaps/UTF-8.gz >root/usr/share/i18n/charmaps/UTF-8
for lang in zh_CN en_US; do
    run localedef -i "$lang" -f UTF-8 "$lang.UTF-8"
    sed -i "s/^#${lang}.UTF-8 /${lang}.UTF-8 /" root/etc/locale.gen
done
rm root/usr/share/i18n/charmaps/UTF-8
echo LANG=zh_CN.UTF-8 > root/etc/locale.conf
ln -sfn ../usr/share/zoneinfo/Asia/Shanghai root/etc/localtime
ln -sfn ../usr/lib/os-release root/etc/os-release
: >root/etc/machine-id
echo oneplus13-arch > root/etc/hostname
grep -q '^superboy:x:1000:1000:' root/etc/passwd ||
    run useradd -M -u 1000 -U -G wheel,audio,video,render -s /bin/bash superboy
# Keep the client key and local unlock password outside of the served directory.
mkdir -m700 -p private
if [[ ! -f private/id_ed25519 ]]; then
    ssh-keygen -q -t ed25519 -N '' -C op13-arch -f private/id_ed25519
fi
# Local RAM test account only. Read the secret from its private input file;
# do not place it in the environment, command line or served root directory.
# SSH still requires a key.
openssl passwd -6 -stdin <"$OP13_UNLOCK_FILE" | python3 -c '
import pathlib,sys
p=pathlib.Path("root/etc/shadow")
lines=p.read_text().splitlines()
entry=next(line for line in lines if line.startswith("superboy:"))
fields=entry.split(":")
fields[1]=sys.stdin.read().strip()
lines[lines.index(entry)]=":".join(fields)
p.write_text("\n".join(lines)+"\n")'
mkdir -p root/etc/{sddm.conf.d,xdg,NetworkManager/conf.d,sudoers.d,tmpfiles.d,systemd/system-preset,systemd/pstore.conf.d}
echo 'd /home/superboy 0700 superboy superboy -' > root/etc/tmpfiles.d/oneplus13.conf
echo 'superboy ALL=(ALL:ALL) ALL' >sudo-rule
install -m440 sudo-rule root/etc/sudoers.d/10-superboy
install -Dm644 private/id_ed25519.pub root/etc/ssh/authorized_keys/superboy
cat >root/etc/ssh/sshd_config.d/10-oneplus13.conf <<'CFG'
ListenAddress 0.0.0.0
PubkeyAuthentication yes
AuthenticationMethods publickey
AllowUsers superboy
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
AuthorizedKeysFile /etc/ssh/authorized_keys/%u
CFG
cat >root/etc/sddm.conf.d/10-oneplus13.conf <<'CFG'
[Autologin]
User=superboy
Session=plasma.desktop
[General]
DisplayServer=wayland
InputMethod=qtvirtualkeyboard
[Wayland]
CompositorCommand=kwin_wayland --no-lockscreen --no-global-shortcuts --locale1
CFG
cat >root/etc/xdg/kwinrc <<'CFG'
[Wayland]
InputMethod=/usr/share/applications/org.kde.plasma.keyboard.desktop
VirtualKeyboardEnabled=true
CFG
printf '[PStore]\nStorage=external\nUnlink=no\n' >root/etc/systemd/pstore.conf.d/10-ram.conf
printf '[keyfile]\nunmanaged-devices=mac:02:13:00:00:00:01\n' > root/etc/NetworkManager/conf.d/80-ram-usb.conf
cp "$device/desktop/90-oneplus13-wifi-identity.conf" root/etc/NetworkManager/conf.d/
install -Dm755 "$repo/tools/oneplus13/ram-usb-role-check.py" root/usr/libexec/oneplus13-ram-usb-role-check.py
cp -a "$device/qualified-data/firmware/." root/usr/lib/firmware/
install -Dm644 "$device/audio/aw88461_acf.bin" root/usr/lib/firmware/awinic/oneplus13/aw88461_acf.bin
tplg=usr/lib/firmware/qcom/sm8750/OnePlus13-Audio-Probe-tplg.bin
unsquashfs -cat "$repo/op13ubt/rootfs.squashfs" "$tplg" > "root/$tplg"
echo "22672b87e08bd51cc7e6cff5130d71a43222ee1994f1ef959d526505fdce8261  root/$tplg" | sha256sum -c
install -Dm644 "$device/audio/OnePlus13-Audio-Probe.conf" root/usr/share/alsa/ucm2/conf.d/sm8750/OnePlus13-Audio-Probe.conf
bash "$repo/tools/oneplus13/install-native-desktop.sh" root
# UCM sets up the DSP route before PCM probing. Use stock WirePlumber policy.
# Migrate --finish trees only when the file matches our previous generated rule.
legacy=root/etc/wireplumber/wireplumber.conf.d/95-oneplus13-desktop-audio.conf
if [[ -f $legacy ]] && cmp -s "$legacy" <(sed '/api.alsa.use-ucm = true/a\      device.profile = "HiFi"' "$device/audio/95-oneplus13-desktop-audio.conf"); then
    unlink "$legacy"
fi
printf 'Server = https://mirrors.ustc.edu.cn/archlinuxarm/$arch/$repo\n' >root/etc/pacman.d/mirrorlist
cat >root/etc/systemd/system/oneplus13-arch-keyring.service <<'CFG'
[Unit]
Description=Initialize Arch Linux ARM keyring on the RAM overlay
After=local-fs.target
ConditionPathExists=!/etc/pacman.d/gnupg/trustdb.gpg
[Service]
Type=oneshot
ExecStart=/usr/bin/pacman-key --init
ExecStart=/usr/bin/pacman-key --populate archlinuxarm
ExecStart=/usr/bin/update-ca-trust
[Install]
WantedBy=multi-user.target
CFG
unshare -Ur systemctl --root="$PWD/root" enable systemd-userdbd.socket sddm NetworkManager sshd systemd-pstore systemd-timesyncd oneplus13-arch-keyring
unshare -Ur systemctl --root="$PWD/root" set-default graphical.target
unshare -Ur systemctl --root="$PWD/root" --global enable pipewire.socket pipewire-pulse.socket wireplumber
run kwin_wayland --version
unshare -Ur chroot root /qemu -E QT_QPA_PLATFORM=offscreen -E HOME=/tmp /usr/bin/plasmashell --version
run python3 -I -c 'from gi.repository import Gio, GLib'
test -s root/usr/lib/dri/msm_dri.so
test -s root/usr/share/wayland-sessions/plasma.desktop
test -s root/etc/ca-certificates/extracted/tls-ca-bundle.pem
# Preserve the small set of nonzero groups that a single-ID user namespace cannot set.
cat >owners <<'CFG'
srv/ftp m 555 0 11
var/games m 775 0 50
usr/bin/wall m 2755 0 5
usr/bin/write m 2755 0 5
usr/lib/dbus-daemon-launch-helper m 4110 0 81
etc/polkit-1/rules.d m 750 0 102
CFG
sed -i "s/2755 0 5$/2755 0 $(awk -F: '/^tty:/{print $3}' root/etc/group)/" owners
unshare -Ur mksquashfs root "$out/rootfs.squashfs.tmp" -pf owners -comp zstd -Xcompression-level 15 \
    -b 1M -processors 6 -noappend -no-progress -e qemu var/log/pacman.log "home/$(id -un)" root/.cache root/.config tmp/.config
mv "$out/rootfs.squashfs.tmp" "$out/rootfs.squashfs"
cd "$out"
sha256sum rootfs.squashfs packages.txt >SHA256SUMS
