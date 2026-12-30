# SPDX-License-Identifier: GPL-2.0-only
# Source after setting work to the absolute build directory.
export CCACHE_BASEDIR="${work:?}"
export CCACHE_TEMPDIR="$work/tmp"
export CCACHE_MAXSIZE="${CCACHE_MAXSIZE:-15G}"
CCACHE_STATSLOG=$(mktemp "$work/ccache.XXXXXXXX.log")
export CCACHE_STATSLOG
mkdir -p "$CCACHE_TEMPDIR"
echo "Build cache statistics: $CCACHE_STATSLOG"
