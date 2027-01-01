# SPDX-License-Identifier: GPL-2.0-only
# Sourced inside enable_standard_udev for earlier rootfs builds only.
    # Disable legacy modprobe blacklists so standard udev autoloads all drivers.
    for bl in \
        /newroot/etc/modprobe.d/90-oneplus13-display-manual.conf \
        /newroot/etc/modprobe.d/91-oneplus13-unreviewed-peripherals.conf \
        /newroot/etc/modprobe.d/92-oneplus13-manual-bringup.conf; do
        [ -e "$bl" ] || continue
        if [ "$ram_mode" = 1 ]; then
            rm -f "$bl"
        else
            mount --bind /dev/null "$bl" 2>/dev/null || true
        fi
    done

    # Disable legacy WirePlumber blanket ALSA block and enable standard UCM rule.
    wp_block=/newroot/etc/wireplumber/wireplumber.conf.d/90-oneplus13-manual-audio.conf
    if [ -e "$wp_block" ] || [ -L "$wp_block" ]; then
        if [ "$ram_mode" = 1 ]; then
            rm -f "$wp_block"
        else
            mount --bind /dev/null "$wp_block" 2>/dev/null || true
        fi
    fi
    wp_ucm_src=/newroot/usr/lib/oneplus13-audio/95-oneplus13-desktop-audio.conf
    wp_ucm_dst=/newroot/etc/wireplumber/wireplumber.conf.d/95-oneplus13-desktop-audio.conf
    if [ -f "$wp_ucm_src" ] && [ ! -e "$wp_ucm_dst" ]; then
        mkdir -p /newroot/etc/wireplumber/wireplumber.conf.d 2>/dev/null || true
        cp "$wp_ucm_src" "$wp_ucm_dst" 2>/dev/null || true
        chmod 0644 "$wp_ucm_dst" 2>/dev/null || true
    fi

    # Disable legacy GNOME display-power / power-key compatibility wrappers so
    # native AA569 DRM DPMS and standard logind/compositor power key take over.
    for compat in \
        /newroot/usr/lib/systemd/user/org.gnome.SettingsDaemon.Power.service.d/80-oneplus13-backlight.conf \
        /newroot/usr/lib/udev/rules.d/82-oneplus13-power-key.rules \
        /newroot/etc/systemd/logind.conf.d/50-oneplus13-bringup.conf \
        /newroot/etc/systemd/logind.conf.d/80-oneplus13-power-key.conf; do
        [ -e "$compat" ] || [ -L "$compat" ] || continue
        if [ "$ram_mode" = 1 ]; then
            rm -f "$compat"
        else
            mount --bind /dev/null "$compat" 2>/dev/null || true
        fi
    done

    # Unmask standard Linux sleep/suspend targets if masked to /dev/null.
    for tgt in sleep.target suspend.target hibernate.target hybrid-sleep.target; do
        p="/newroot/etc/systemd/system/$tgt"
        if [ -L "$p" ] && [ "$(readlink "$p")" = "/dev/null" ]; then
            rm -f "$p" 2>/dev/null || true
        fi
    done

    # Identify hardware chassis as handset so systemd-hostnamed / GNOME do not
    # misclassify Qualcomm Gunyah hypervisor (/proc/device-tree/hypervisor) as a VM
    # (which causes gsd-media-keys to force PowerOff on power-button press).
    if [ ! -f /newroot/etc/machine-info ] || ! grep -q '^CHASSIS=' /newroot/etc/machine-info 2>/dev/null; then
        mkdir -p /newroot/etc 2>/dev/null || true
        printf 'CHASSIS=handset\n' >> /newroot/etc/machine-info 2>/dev/null || true
        chmod 0644 /newroot/etc/machine-info 2>/dev/null || true
    fi

    # Configure standard cross-distro logind policy: short press emits KEY_SLEEP
    # (suspend), long press emits KEY_POWER (compositor power menu; TTY long-press poweroff).
    mkdir -p /newroot/run/systemd/logind.conf.d
    # Native KEY_POWER must not also trigger logind's long-press poweroff.
    cat > /newroot/run/systemd/logind.conf.d/80-oneplus13-standard-power.conf <<EOF
[Login]
HandlePowerKey=ignore
HandlePowerKeyLongPress=$power_key_long
HandleSuspendKey=suspend
InhibitDelayMaxSec=5
EOF

    # Allow auto-otg service to recover if its keepalive expires across deep sleep.
    mkdir -p /newroot/run/systemd/system/oneplus13-auto-otg.service.d
    cat > /newroot/run/systemd/system/oneplus13-auto-otg.service.d/10-restart-on-resume.conf <<'EOF'
[Service]
Restart=on-failure
RestartSec=2
EOF

    # Neutralize legacy hash-locked systemd units via runtime overrides so
    # both existing OnePlus 13 Ubuntu rootfs and clean distro rootfs boot cleanly.
    units=/newroot/run/systemd/system
    mkdir -p "$units"
    for svc in \
        oneplus13-firstboot-hardware.service \
        oneplus13-persistent-hardware.service \
        oneplus13-persistent-peripherals.service \
        oneplus13-ram-guard.service \
        oneplus13-ram-deadline.service \
        oneplus13-first-user-audio.service \
        oneplus13-ram-evidence.service \
        oneplus13-ram-usb.service \
        oneplus13-ram-dhcp.service \
        oneplus13-ram-http.service \
        oneplus13-ram-shell.service \
        oneplus13-ram-serial.service \
        oneplus13-charger.service \
        oneplus13-display-power.service \
        oneplus13-nfc.service; do
        cat > "$units/$svc" <<'EOF'
[Unit]
Description=Disabled legacy bringup wrapper (standard udev active)
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/true
EOF
    done
    ln -sf /dev/null "$units/oneplus13-power-key@.service"
    ln -sf /dev/null "$units/oneplus13-display-power.socket"

    # Update legacy GNOME schema override on RAM sessions so long-press KEY_POWER
    # opens the native power menu ('interactive'), short-press KEY_SLEEP suspends
    # directly, and battery idle requests native DRM DPMS + system suspend.
    if [ "$ram_mode" = 1 ]; then
        mkdir -p "$units/sysinit.target.wants"
        cat > "$units/oneplus13-native-power-policy.service" <<'EOF'
[Unit]
Description=Apply native DRM DPMS and suspend defaults for desktop sessions
DefaultDependencies=no
After=local-fs.target
Before=display-manager.service gdm.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'f=/usr/share/glib-2.0/schemas/90-oneplus13-mobile.gschema.override; if [ -f "$f" ] && grep -q "power-button-action=.nothing." "$f"; then sed -i "s/power-button-action=.nothing./power-button-action='\''interactive'\''/; s/sleep-inactive-battery-type=.nothing./sleep-inactive-battery-type='\''suspend'\''/" "$f"; command -v glib-compile-schemas >/dev/null 2>&1 && glib-compile-schemas /usr/share/glib-2.0/schemas || true; fi'

[Install]
WantedBy=sysinit.target
EOF
        ln -sf ../oneplus13-native-power-policy.service "$units/sysinit.target.wants/oneplus13-native-power-policy.service"
    fi

    mkdir -p "$units/multi-user.target.wants"
    # With modular PAS, udev probes the ADSP after the firmware is mounted.
    # Only older built-in PAS images need the late firmware retry.
    if [ -f "/newroot/usr/lib/modules/$(uname -r)/kernel/drivers/remoteproc/qcom_q6v5_pas.ko" ]; then
        return 0
    fi
    cat > "$units/oneplus13-adsp-start.service" <<'EOF'
[Unit]
Description=Start Qualcomm ADSP remoteproc after rootfs firmware is mounted
After=systemd-udevd.service local-fs.target
Before=sound.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'for rp in /sys/class/remoteproc/remoteproc*; do [ -e "$rp/name" ] || continue; case "$(cat "$rp/name" 2>/dev/null)" in *adsp*) [ "$(cat "$rp/state" 2>/dev/null)" = offline ] && echo start > "$rp/state" 2>/dev/null || true ;; esac; done'

[Install]
WantedBy=multi-user.target
EOF
    ln -sf ../oneplus13-adsp-start.service "$units/multi-user.target.wants/oneplus13-adsp-start.service"
