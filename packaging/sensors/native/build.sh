#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Build an uninstalled private runtime from a pinned, local archive.
set -eu
test "$#" -ge 2 || { echo "usage: $0 archive new-workdir [Meson options]" >&2; exit 2; }
umask 022
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
archive=$1
mkdir -- "$2"
work=$(CDPATH='' cd -- "$2" && pwd)
shift 2
src=$(python3 -B "$here/../../../tools/oneplus13/prepare-hexagonrpc-readonly.py" "$archive" "$work/source")
patch --batch --forward --fuzz=0 -d "$src" -p1 < "$here/registry-index.patch"
cp "$here/hexagonrpc/readiness/notify-ready.h" "$src/hexagonrpcd/"
patch --batch --forward --fuzz=0 -d "$src" -p1 < "$here/hexagonrpc/readiness/notify-ready.patch"
python3 -B "$here/data.py" "$work"
meson setup "$work/build" "$src" --wrap-mode=nofallback "$@" -Dhexagonrpcd_verbose=false
meson compile -C "$work/build"
meson test -C "$work/build" --print-errorlogs
# Use a private library next to the daemon, never the system search path.
root=$work/root
private=$root/usr/lib/oneplus13-ssc
install -d "$private" "$root/usr/share/hexagonrpc/dodge"
${CC:-cc} ${CPPFLAGS:-} ${CFLAGS:--O2} -Wall -Wextra -I"$work" "$here/prepare.c" \
    ${LDFLAGS:-} -o "$private/prepare"
install -m755 "$work/build/hexagonrpcd/hexagonrpcd" "$private/"
install -m644 "$work/build/libhexagonrpc/libhexagonrpc.so.0.5" "$private/"
cp -R "$work/config/." "$root/usr/share/hexagonrpc/dodge/"
