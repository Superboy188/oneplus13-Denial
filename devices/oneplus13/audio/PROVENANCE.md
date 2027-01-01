# Phone amplifier candidate data

`aw88461_acf.bin` is the generic 1792-byte AWINIC ACF distributed as
`aw882xx_acf.bin` in the phone's ODM firmware. SHA256:
`941f23e9e315820a01170a97dbb0c88382c46a548993e5d2ca98c7619b1b1847`.
The four Music/Receiver channel profiles pass the restricted PID2308 parser.
They contain no per-unit calibration, credentials or hardware identifiers.
The file's existing proprietary vendor terms apply; it is not GPL relicensed.

The reviewed source copy is from
[the pinned dodge vendor repository](https://github.com/TheMuppets/proprietary_vendor_oneplus_dodge/tree/5cdea50164c2c9435e8612da132396877acd8730).
Its bytes match the saved owner ODM firmware measurement. The owner's supplied
C.93 full-package payload is byte-identical to the payload used for the earlier
phone image extraction: SHA256
`56f9116576b1c6428cc570c8eebeee2786a3eeea5597022b63fe08ecd563496e`.
This does not supply or establish the phone's dynamic DSP speaker protection.

Two bounded stock sysfs `rw` reads on 2026-10-28 returned register00=0x2308,
one from each bound AWINIC device, with stock driver v1.15.0.3. No selector,
register, gain, calibration or partition write was issued. The new mainline
driver independently checks the ID again before accepting the ACF.

The Linux card is explicitly named `OnePlus13-Speaker-Test`. Its initial graph
is 48kHz, stereo S16_LE; CPU and codec support that format. The 24bit Android
graph remains a separate source draft. Default amplifier attenuation is maximum;
the temporary test control is capped at256, at least72.1459dB below the ACF
profile level. Dynamic protection and ordinary-volume playback remain open.
All sound modules remain blocked until explicitly activated in a RAM test.

## Internal microphone sensitivity (2026-12-30)

PJZ110 17.0.2.300 DTBO overlay 5 routes AMIC1 and AMIC5 to MIC BIAS1
at 2700 mV. ODM `mixer_paths.xml` selects ADC1/AMIC1 for `main-mic-test`
and ADC4/AMIC5 for `sec-mic-test`. The native DT already describes these
connections. The stock handset path uses ADC codes 6 and TX_DEC codes 84;
its ACDB processing is not reproduced by the native capture graph.

Native capture on RAM session #31 was too quiet at 6/84. Reversible
hardware-only trials verified ADC codes 12 and LPASS TX_DEC codes 108
(+24 dB in the decimator), with no clipped samples in the measured speech.
`HiFi.conf` now sets those values for both internal channels. ADC_HIFI and
the original routes remain in use. No software boost, AGC or extra service
is involved. ADC gain is specified as a raw code because its advertised
dB scale has not been verified against WCD939x silicon.

These are measured capture defaults, not a calibrated acoustic sensitivity
or a decoded reconstruction of the Android ACDB gain chain. Direct ALSA
S24_LE capture also showed zero low eight sample bits; the origin of that
precision limit remains open. Measurements, restoration checks and the NFC
investigation are recorded in `out/port74/astra/fix32-mic-nfc-plan.md`.
