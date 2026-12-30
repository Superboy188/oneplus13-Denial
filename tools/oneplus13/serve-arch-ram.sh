#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# WSL mirrored networking: use the Windows listener for the USB NCM address.
set -euo pipefail
cd "$(dirname "$0")/../.."
case "${1:-}" in
    "") dir=out/oneplus13-arch; port=8013 ;;
    --denial) dir=out/oneplus13-denial; port=8014 ;;
    *) echo "Usage: $0 [--denial]" >&2; exit 2 ;;
esac
image=$dir/rootfs.squashfs
sha=$(awk '$2 == "rootfs.squashfs" { print $1 }' "$dir/SHA256SUMS")
[[ $sha =~ ^[a-f0-9]{64}$ ]]
exec python.exe -u "$(wslpath -w "$PWD/tools/oneplus13/serve-rootfs.py")" \
    --bind 172.16.13.2 --port "$port" --image "$(wslpath -w "$PWD/$image")" --sha256 "$sha"
