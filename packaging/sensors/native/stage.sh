#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Assemble a DESTDIR for the board package and the two paired runtime builds.
set -eu
[ "$#" = 4 ] || { echo 'usage: stage.sh rpc-root libssc-build proxy-build new-destdir' >&2; exit 2; }
umask 022
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
root=$4
mkdir -- "$root"
cp -R "$1/usr" "$root/"
for name in prepare hexagonrpcd libhexagonrpc.so.0.5; do
    test -s "$root/usr/lib/oneplus13-ssc/$name"
done
install -m755 "$2/src/libssc.so.2" "$root/usr/lib/"
install -m755 "$3/src/iio-sensor-proxy" "$root/usr/lib/"
unit=$root/usr/lib/systemd/system
install -Dm644 "$here/service/oneplus13-ssc.service" "$unit/oneplus13-ssc.service"
install -Dm644 "$here/service/iio-sensor-proxy-ssc.conf" "$unit/iio-sensor-proxy.service.d/20-ssc.conf"
install -Dm644 "$here/service/61-oneplus13-sensors.hwdb" "$root/usr/lib/udev/hwdb.d/61-oneplus13-sensors.hwdb"
install -Dm644 "$here/service/61-oneplus13-sensors.rules" "$root/usr/lib/udev/rules.d/61-oneplus13-sensors.rules"
install -Dm644 "$here/service/rear-lux.conf" "$root/usr/share/oneplus13-ssc/rear-lux.conf"
(cd "$root" && find usr -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS)
