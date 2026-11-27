#!/bin/sh
# A minimal static BusyBox keeps PID 1 recoverable if the RAM filesystem fails.
set -eu
BSP=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
WORK="$BSP/build/rescue"
CROSS_COMPILE=${CROSS_COMPILE:-mips-buildroot-linux-gnu-}
ARCHIVE="$BSP/sdk/rootfs/.work/busybox-1.38.0.tar.bz2"
SHA=34f9ea6ff8636f2c9241153b9114eefa9e65674a45318ae1ef95bb5f31c53bb2
echo "$SHA  $ARCHIVE" | sha256sum -c - >/dev/null
mkdir -p "$WORK"
if [ ! -d "$WORK/busybox" ]; then
    mkdir "$WORK/busybox"
    tar xf "$ARCHIVE" -C "$WORK/busybox" --strip-components=1
fi
make -C "$WORK/busybox" ARCH=mips CROSS_COMPILE="$CROSS_COMPILE" allnoconfig >/dev/null
python3 - "$WORK/busybox/.config" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); text=p.read_text()
enabled=['STATIC','BUSYBOX','SHOW_USAGE','LFS','LONG_OPTS','ASH','ASH_OPTIMIZE_FOR_SIZE','SH_IS_ASH','ASH_JOB_CONTROL',
         'ASH_ALIAS','ASH_BASH_COMPAT','ASH_ECHO','ASH_PRINTF','ASH_TEST',
         'ASH_GETOPTS','ASH_CMDCMD','FEATURE_SH_MATH','MOUNT','FEATURE_MOUNT_LOOP',
         'FEATURE_MOUNT_FLAGS','FEATURE_MOUNT_LOOP_CREATE','FEATURE_MOUNT_FAKE','LOSETUP','MKDIR','MKNOD',
         'SETSID','LS','CAT','DMESG','FEATURE_DMESG_PRETTY','PS','REBOOT']
for key in enabled:
    text=text.replace('# CONFIG_'+key+' is not set','CONFIG_'+key+'=y')
text=text.replace('CONFIG_CROSS_COMPILER_PREFIX=""','CONFIG_CROSS_COMPILER_PREFIX=""')
p.write_text(text)
PY
yes '' | make -C "$WORK/busybox" ARCH=mips CROSS_COMPILE="$CROSS_COMPILE" oldconfig >/dev/null
make -C "$WORK/busybox" ARCH=mips CROSS_COMPILE="$CROSS_COMPILE" -j4 >/dev/null
"${CROSS_COMPILE}readelf" -l "$WORK/busybox/busybox" | grep -q INTERP && {
    echo 'Rescue executable must be static' >&2; exit 1;
}
install -m 0755 "$WORK/busybox/busybox" "$WORK/busybox-static"
