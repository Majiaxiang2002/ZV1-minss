#!/bin/sh
# Rebuild the two ARM in-place byte writers. Requires arm-none-eabi-as and arm-none-eabi-ld.
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
AS=${AS:-arm-none-eabi-as}
LD=${LD:-arm-none-eabi-ld}

"$AS" -march=armv5te -o "$HERE/patch.o" "$HERE/minss_write.s"
"$LD" -Ttext=0x10000 -o "$HERE/minss_patch.arm" "$HERE/patch.o"

"$AS" -march=armv5te --defsym RESTORE=1 -o "$HERE/restore.o" "$HERE/minss_write.s"
"$LD" -Ttext=0x10000 -o "$HERE/minss_restore.arm" "$HERE/restore.o"

rm -f "$HERE/patch.o" "$HERE/restore.o"
sha256sum "$HERE/minss_patch.arm" "$HERE/minss_restore.arm"
