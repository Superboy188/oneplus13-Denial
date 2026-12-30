# SPDX-License-Identifier: GPL-2.0-only
# Sourced from the repository root with src set to a disposable kernel tree.
: "${src:?kernel source directory is required}"
cp devices/oneplus13/sm8750-oneplus-dodge*.dts{,i} "$src/arch/arm64/boot/dts/qcom/"
cp -a devices/oneplus13/kernel/synaptics-dodge "$src/drivers/input/touchscreen/"
cp -a devices/oneplus13/kernel/panel-aa569 "$src/drivers/gpu/drm/panel/"
cp tools/oneplus13/audio-draft/aw88461.c tools/oneplus13/audio-draft/aw88461-profile.h "$src/sound/soc/codecs/"
cp tools/oneplus13/infrared-draft/ir-dodge-spi.c "$src/drivers/media/rc/ir-dodge-spi.c"
cp tools/oneplus13/usb-draft/otg-protocol.h "$src/drivers/power/supply/oneplus13-otg-protocol.h"
cp tools/oneplus13/usb-draft/otg-lease.h "$src/drivers/power/supply/oneplus13-otg-lease.h"
cp tools/oneplus13/usb-draft/otg-kernel.h "$src/drivers/power/supply/oneplus13-otg-kernel.h"
cp tools/oneplus13/usb-draft/otg-supply-read.h "$src/drivers/power/supply/oneplus13-otg-supply-read.h"
cp tools/oneplus13/usb-draft/otg-supply-lease.h "$src/drivers/power/supply/oneplus13-otg-supply-lease.h"
cp tools/oneplus13/usb-draft/otg-auto-policy.h "$src/drivers/power/supply/oneplus13-otg-auto-policy.h"
cp tools/oneplus13/usb-draft/otg-auto-kernel.h "$src/drivers/power/supply/oneplus13-otg-auto-kernel.h"
if ! grep -q '^config IR_DODGE_SPI$' "$src/drivers/media/rc/Kconfig"; then
  cat >> "$src/drivers/media/rc/Kconfig" <<'KCONFIG'

config IR_DODGE_SPI
	tristate "Experimental OnePlus 13 SPI infrared transmitter"
	depends on SPI && OF && REGULATOR && PINCTRL
	help
	  Bounded rc-core transmitter candidate for the exact OnePlus 13 wiring.
	  Requires an explicit experimental DT node and exact shared-supply votes.
KCONFIG
  printf '\nobj-$(CONFIG_IR_DODGE_SPI) += ir-dodge-spi.o\n' >> "$src/drivers/media/rc/Makefile"
fi
if ! grep -q '^config SND_SOC_AW88461$' "$src/sound/soc/codecs/Kconfig"; then
  cat >> "$src/sound/soc/codecs/Kconfig" <<'KCONFIG'

config SND_SOC_AW88461
	tristate "Experimental AW88461 phone amplifier"
	depends on I2C && GPIOLIB
	select REGMAP_I2C
	select SND_SOC_AW88395_LIB
	help
	  PID 2308 only, bounded owner-matched ACF and default maximum attenuation.
	  No amplifier node is added to the qualified phone device tree.
KCONFIG
  printf '\nobj-$(CONFIG_SND_SOC_AW88461) += snd-soc-aw88461.o\nsnd-soc-aw88461-y := aw88461.o\n' >> "$src/sound/soc/codecs/Makefile"
fi
cp devices/oneplus13/kernel/spr-aa569/dpu_aa569_spr*.[ch] "$src/drivers/gpu/drm/msm/disp/dpu1/"
if ! grep -q DRM_PANEL_ONEPLUS_AA569_EXPERIMENTAL "$src/drivers/gpu/drm/panel/Kconfig"; then
  cat >> "$src/drivers/gpu/drm/panel/Kconfig" <<'KCONFIG'

config DRM_PANEL_ONEPLUS_AA569_EXPERIMENTAL
	tristate "Experimental OnePlus 13 AA569 panel component"
	depends on DRM_MIPI_DSI && OF && GPIOLIB && EXPERT
	help
	  Experimental fixed120Hz component for the isolated native-display DTB.
	  Requires the guarded SPR backend and the owner's private local profile.
KCONFIG
  printf '\nobj-$(CONFIG_DRM_PANEL_ONEPLUS_AA569_EXPERIMENTAL) += panel-aa569/\n' >> "$src/drivers/gpu/drm/panel/Makefile"
fi
if ! grep -q TOUCHSCREEN_DODGE_S3910 "$src/drivers/input/touchscreen/Kconfig"; then
  cat >> "$src/drivers/input/touchscreen/Kconfig" <<'KCONFIG'

config TOUCHSCREEN_DODGE_S3910
	tristate "Experimental OnePlus 13 Synaptics S3910 LBP"
	depends on SPI && OF && GPIOLIB && INPUT_TOUCHSCREEN
	depends on DRM_PANEL
	help
	  Isolated offline bring-up candidate, not hardware validated.
KCONFIG
  printf '\nobj-$(CONFIG_TOUCHSCREEN_DODGE_S3910) += synaptics-dodge/\n' >> "$src/drivers/input/touchscreen/Makefile"
fi
grep -q 'sm8750-oneplus-dodge.dtb' "$src/arch/arm64/boot/dts/qcom/Makefile" || \
  printf '\ndtb-$(CONFIG_ARCH_QCOM) += sm8750-oneplus-dodge.dtb\n' >> "$src/arch/arm64/boot/dts/qcom/Makefile"
grep -q 'sm8750-oneplus-dodge-touch.dtb' "$src/arch/arm64/boot/dts/qcom/Makefile" || \
  printf '\ndtb-$(CONFIG_ARCH_QCOM) += sm8750-oneplus-dodge-touch.dtb\n' >> "$src/arch/arm64/boot/dts/qcom/Makefile"
grep -q 'sm8750-oneplus-dodge-native.dtb' "$src/arch/arm64/boot/dts/qcom/Makefile" || \
  printf '\ndtb-$(CONFIG_ARCH_QCOM) += sm8750-oneplus-dodge-native.dtb\n' >> "$src/arch/arm64/boot/dts/qcom/Makefile"
grep -q 'sm8750-oneplus-dodge-wlan.dtb' "$src/arch/arm64/boot/dts/qcom/Makefile" || \
  printf '\ndtb-$(CONFIG_ARCH_QCOM) += sm8750-oneplus-dodge-wlan.dtb\n' >> "$src/arch/arm64/boot/dts/qcom/Makefile"
grep -q 'sm8750-oneplus-dodge-gpu.dtb' "$src/arch/arm64/boot/dts/qcom/Makefile" || \
  printf '\ndtb-$(CONFIG_ARCH_QCOM) += sm8750-oneplus-dodge-gpu.dtb\n' >> "$src/arch/arm64/boot/dts/qcom/Makefile"
