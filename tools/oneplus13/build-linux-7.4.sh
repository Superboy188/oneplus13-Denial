#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Offline upstream 7.4 port. This does not package a phone boot image.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
cd "$repo"
archive=$repo/out/oneplus13-74-check/linux-7.4.tar.xz
series=$repo/devices/oneplus13/kernel-patches-7.4
jobs=${ONEPLUS13_BUILD_JOBS:-$(nproc)}
[[ $jobs =~ ^[1-9][0-9]*$ ]]
if (( $# > 2 )) || [[ -n ${2:-} && $2 != --fresh ]]; then
    echo "Usage: $0 --components|--full [--fresh]" >&2
    exit 2
fi
case ${1:-} in --components|--full) ;; *) echo "Usage: $0 --components|--full"; exit 2;; esac
echo "59e4a4492710120c2bbbb4308a230137d40e5c3addfda656ef443153f02c5db6  $archive" | sha256sum -c -
root=$repo/out/oneplus13-7.4
mkdir -p "$root"
# Only reuse trees managed by this script. Preserve earlier manual builds.
exec 9>"$root/incremental.lock"
flock 9
if [[ ${2:-} == --fresh || ! -s $root/current ]]; then
    work=$(mktemp -d "$root/build.XXXXXXXX")
    printf '%s\n' "${work##*/}" >"$root/current.new"
    mv "$root/current.new" "$root/current"
else
    read -r name <"$root/current"
    [[ $name =~ ^build\.[[:alnum:]]{8}$ && ! -L $root/$name ]]
    work=$root/$name
fi
echo "Building in $work"
src=$work/linux-7.4
obj=$work/obj
mkdir -p "$obj"
# Fingerprint all board inputs. The archive was verified above. Keep the
# absolute paths and mtimes of unchanged sources for Kbuild dependency checks.
inputs() {
    echo "7.4 board inputs v1"
    sha256sum tools/oneplus13/{kernel_reference.py,integrate-board.sh,combined74.py}
    find devices/oneplus13/kernel "$series" -type f -print0 | sort -z | xargs -0 sha256sum
    sha256sum devices/oneplus13/sm8750-oneplus-dodge*.dts{,i} devices/oneplus13/oneplus13.config \
        tools/oneplus13/audio-draft/aw88461{.c,-profile.h} tools/oneplus13/infrared-draft/ir-dodge-spi.c \
        tools/oneplus13/usb-draft/otg-*.h
    while IFS= read -r patch; do sha256sum "$series/$patch"; done <"$series/series"
}
inputs >"$work/inputs.next"
if [[ ! -f $src/Makefile || ! -f $work/inputs || ! -f $obj/.config ]] ||
   ! cmp -s "$work/inputs.next" "$work/inputs"; then
    # Apply patches to a pristine staging tree. Never patch a previously
    # patched source in place. Invalidate the stamp before synchronizing.
    stage=$(mktemp -d "$work/stage.XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    (
        src=$stage/linux-7.4
        tar -xf "$archive" -C "$stage"
        python3 tools/oneplus13/kernel_reference.py "$src"
        source tools/oneplus13/integrate-board.sh
        cp tools/oneplus13/usb-draft/otg-native.h "$src/drivers/power/supply/oneplus13-otg-native.h"
        python3 tools/oneplus13/combined74.py --compose "$src/arch/arm64/boot/dts/qcom"
        while IFS= read -r patch; do
            GIT_CEILING_DIRECTORIES="$stage" git -C "$src" apply --whitespace=error "$series/$patch"
        done <"$series/series"
    )
    inputs | cmp - "$work/inputs.next"
    rm -f "$work/inputs"
    if [[ -d $src ]]; then
        rsync -rlpc --delete "$stage/linux-7.4/" "$src/"
        rsync -rlpc --delete "$stage/reference/" "$work/reference/"
    else
        mv "$stage/linux-7.4" "$src"
        mv "$stage/reference" "$work/reference"
    fi
    rm -rf -- "$stage"
    trap - EXIT
else
    echo "Reusing prepared Linux 7.4 sources and objects"
fi
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
source tools/oneplus13/cache-linux-7.4.sh
kmake() {
    make -C "$src" O="$obj" -j"$jobs" 'CC=ccache aarch64-linux-gnu-gcc' LOCALVERSION=-port74 "$@"
}
if [[ ! -f $work/inputs ]]; then
    kmake defconfig >"$work/configure.log"
    "$src/scripts/kconfig/merge_config.sh" -m -O "$obj" "$obj/.config" devices/oneplus13/oneplus13.config "$series/peripherals.config" >>"$work/configure.log"
    kmake olddefconfig >>"$work/configure.log"
    mv "$work/inputs.next" "$work/inputs"
fi
# The project's Pogo keyboard driver is absent upstream.
while IFS= read -r config; do
    case $config in CONFIG_KEYBOARD_ONEPLUS_POGO=*) continue ;; CONFIG_QCOM_Q6V5_PAS=*) config=CONFIG_QCOM_Q6V5_PAS=m ;; CONFIG_*=*) ;; *) continue ;; esac
    grep -Fxq "$config" "$obj/.config" || { echo "Missing $config" >&2; exit 1; }
done <devices/oneplus13/oneplus13.config
kmake qcom/sm8750-oneplus-dodge{,-touch,-native,-wlan,-gpu,-combined}.dtb 2>&1 | tee "$work/dtbs.log"
kmake drivers/gpu/drm/{msm/,panel/panel-aa569/,drm_mipi_dsi.o,drm_damage_helper.o} \
    drivers/input/{touchscreen/synaptics-dodge/,misc/pm8941-pwrkey.o,misc/dodge-slider.o,misc/qcom-spmi-haptics.o} \
    drivers/media/rc/ir-dodge-spi.o drivers/leds/flash/leds-qcom-flash.o drivers/media/platform/qcom/iris/ sound/soc/codecs/aw88461.o \
    sound/soc/codecs/{wcd-mbhc-v2,wcd939x}.o \
    sound/soc/qcom/qdsp6/{q6apm,q6prm,audioreach,topology}.o drivers/soc/qcom/apr.o \
    drivers/soundwire/qcom.o drivers/usb/typec/ucsi/{ucsi,ucsi_glink,psy}.o drivers/soc/qcom/pmic_glink.o \
    drivers/soc/qcom/pmic_glink_altmode.o drivers/rtc/rtc-pm8xxx.o \
    fs/exfat/ fs/ntfs3/ fs/isofs/ fs/udf/ fs/nls/ \
    drivers/usb/typec/mux/wcd939x-usbss.o drivers/phy/qualcomm/phy-qcom-eusb2-repeater.o \
    drivers/usb/dwc3/{core,dwc3-qcom}.o \
    drivers/pci/controller/dwc/{pcie-qcom,pcie-designware-host}.o \
    drivers/pci/pcie/bwctrl.o \
    drivers/gpu/drm/msm/disp/dpu1/dpu_crtc.o \
    drivers/dma/qcom/bam_dma.o drivers/misc/fastrpc.o drivers/nvmem/qcom-spmi-sdam.o drivers/power/supply/qcom_battmgr.o drivers/remoteproc/qcom_q6v5_pas.o \
    drivers/thermal/{gov_step_wise,devfreq_cooling}.o \
    drivers/clk/qcom/gdsc.o drivers/pmdomain/{core,qcom/rpmhpd}.o fs/pstore/ drivers/crypto/qce/core.o \
    drivers/soc/qcom/rpmh{,-rsc}.o drivers/irqchip/qcom-pdc.o drivers/cpuidle/cpuidle-psci.o drivers/interconnect/core.o \
    drivers/net/wireless/ath/ath12k/ drivers/iommu/arm/arm-smmu/arm-smmu-qcom.o \
    drivers/watchdog/gunyah_wdt.o drivers/firmware/qcom/qcom_scm.o drivers/uio/msm_sharedmem/ \
    drivers/bluetooth/{btqca,hci_qca}.o drivers/power/sequencing/pwrseq-qcom-wcn.o \
    drivers/pci/pwrctrl/pci-pwrctrl-pwrseq.o 2>&1 | tee "$work/components.log"
bash tools/oneplus13/verify-linux-7.4.sh "$work"
if [[ $1 == --full ]]; then
    kmake Image.gz modules 2>&1 | tee "$work/full.log"
    dest=$(mktemp -d "$work/artifacts.XXXXXXXX")
    kmake modules_install INSTALL_MOD_PATH="$dest/modules" INSTALL_MOD_STRIP=1 \
        DEPMOD="$(command -v depmod)" >"$work/modules.log"
    release=$(cat "$obj/include/config/kernel.release")
    depmod -ae -F "$obj/System.map" -b "$dest/modules" "$release" 2>"$work/depmod.log"
    if [[ -s $work/depmod.log ]]; then cat "$work/depmod.log" >&2; exit 1; fi
    cp "$obj/arch/arm64/boot/Image.gz" "$obj"/arch/arm64/boot/dts/qcom/sm8750-oneplus-dodge*.dtb "$dest/"
    cp "$obj/.config" "$dest/kernel.config"
    cd "$dest"
    gzip -t Image.gz
    find modules -name '*.ko*' -print0 | xargs -0 -r -n 100 modinfo -F vermagic | \
        awk '{print $1}' | sort -u >module-versions
    [[ $(cat module-versions) == "$release" ]]
    # Extracted under /usr. Leave the distribution's shared directories untouched.
    # modules_install refreshes mtimes even when every module is unchanged.
    tar --sort=name --mtime="@${SOURCE_DATE_EPOCH:-0}" --numeric-owner --owner=0 --group=0 --mode=u=rwX,go=rX \
        --exclude=build --exclude=source -C modules -czf modules.tar.gz "lib/modules/$release"
    sha256sum Image.gz kernel.config modules.tar.gz *.dtb >SHA256SUMS
    cd "$work"
    if [[ -d artifacts ]]; then
        mv artifacts "$dest.previous"
    fi
    if ! mv "$dest" artifacts; then
        if [[ -d "$dest.previous" ]]; then mv "$dest.previous" artifacts; fi
        exit 1
    fi
    rm -rf -- "$dest.previous"
fi
if [[ -s $CCACHE_STATSLOG ]]; then
    ccache --show-log-stats
fi
