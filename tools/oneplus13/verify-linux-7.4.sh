#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Offline checks for both isolated components and the combined v7.4 board.
set -euo pipefail
work=$(realpath "${1:?build directory required}")
cd "$(dirname "$0")/../.."
src=$work/linux-7.4
obj=$work/obj
dtb=$obj/arch/arm64/boot/dts/qcom/sm8750-oneplus-dodge
python3 tools/oneplus13/check-wcn7860-peri.py "$src"
python3 tools/oneplus13/check-wcd-mbhc.py "$src" --dtb "$dtb-combined.dtb"
python3 tools/oneplus13/check-wcd-typec.py "$src"
python3 tools/oneplus13/check-pcie-resume.py "$src"
python3 tools/oneplus13/check-pcie-poweroff.py "$src"
python3 tools/oneplus13/check-radio-pm.py "$src"
python3 tools/oneplus13/check-gdsc-collapse.py "$src"
python3 tools/oneplus13/check-genpd-sync.py "$src"
python3 tools/oneplus13/check-bam-pm.py "$src"
python3 tools/oneplus13/check-gpu-thermal.py "$src" "$dtb-combined.dtb" "$obj/.config"
python3 tools/oneplus13/check-gunyah-wdt.py "$src"
python3 tools/oneplus13/check-dwc3-l2.py "$src"
grep -Fxq '7.4.0-oneplus13-port74' "$obj/include/config/kernel.release"
while IFS= read -r option; do
    [[ $option == CONFIG_*=* ]] || continue
    grep -Fxq "$option" "$obj/.config" || { echo "Missing $option" >&2; exit 1; }
done <devices/oneplus13/kernel-patches-7.4/peripherals.config
python3 tools/oneplus13/check-native-dtb.py --dtb "$dtb-native.dtb" --negative-controls \
    --output "$work/check-native-dtb.json"
python3 tools/oneplus13/check-wlan-dtb.py --dtb "$dtb-wlan.dtb" --config "$obj/.config" \
    --output "$work/check-wlan-dtb.json"
python3 tools/oneplus13/check-gpu-dtb.py --upstream-7-4 --dtb "$dtb-gpu.dtb" \
    --config "$obj/.config" --kernel-source "$src" --output "$work/check-gpu-dtb.json"
for check in wcn7860-scan wcn7860-priority; do
    python3 "tools/oneplus13/check-$check.py" --kernel-source "$src" --output "$work/check-$check.json"
done

python3 tools/oneplus13/check-wcn7860-qdss.py "$src"
python3 tools/oneplus13/check-abl-7.4.py "$src"
python3 tools/oneplus13/check-dodge-gauge.py --native-events --kernel-source "$src"
python3 tools/oneplus13/check-dodge-slider.py "$src"
# Run the actual HAP530 register paths, including the read-only calibration gate.
grep -Fq 'if (!device_property_present(dev, "read-only"))' "$src/drivers/nvmem/qcom-spmi-sdam.c"
python3 tools/oneplus13/check-batch2.py "$src"
python3 -B tools/oneplus13/check-batch3.py "$src" "$obj/.config"
python3 tools/oneplus13/check-q6apm-ready.py "$src"
python3 tools/oneplus13/audio-draft/check.py --output "$work/check-aw88461"
python3 tools/oneplus13/check-ucsi-pps.py "$src"
python3 tools/oneplus13/check-native-otg.py "$src"
python3 tools/oneplus13/combined74.py --dtb "$dtb-combined.dtb" >"$work/check-combined.json"
for check in cci display panel command-clock command-budget dpu dsi-batch fixed-phy spr-runtime; do
    extra=()
    if [[ $check == command-budget ]]; then extra=(--native-dtb "$dtb-combined.dtb"); fi
    python3 "tools/oneplus13/check-$check.py" --kernel-source "$src" --upstream-7-4 \
        --sanitize "${extra[@]}" --output "$work/check-$check.json"
done

# Persistent PM diagnostics must use real tracepoints, not ENOSYS stubs.
grep -Fxq CONFIG_PSTORE_PM_CALLBACKS=y "$obj/.config"
grep -Fxq CONFIG_TRACEPOINTS=y "$obj/.config"
grep -Fxq CONFIG_TRACING=y "$obj/.config"
grep -Fxq CONFIG_EVENT_TRACING=y "$obj/.config"

python3 -B tools/oneplus13/check-s2idle-routing.py "$src" "$dtb-combined.dtb"
python3 -B tools/oneplus13/check-rpmh-rsc.py "$src"
python3 -B tools/oneplus13/check-usb-supply-names.py "$src" "$dtb-combined.dtb"
python3 -B tools/oneplus13/check-llcc-island.py "$src"

python3 -B tools/oneplus13/check-native55.py "$src"

python3 -B tools/oneplus13/check-native56.py "$src" "$dtb-combined.dtb" "$obj/.config"
