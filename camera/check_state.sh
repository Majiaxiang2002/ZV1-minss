#!/bin/sh
# Read-only state check for ZV-1 2.01 Min SS / LUT / 5GHz.
# Performs NO writes. Safe to run in a root service session.
set -u

STOCK_VIEW="6df626f5ea17970ddd48aeca52eeb924d119b22b8ed491ee643c907b033a840e"
STOCK_VIEW_FTP="44e67a527157c44a71f89aa526cbe09f248e3437a7a4326e2ab2e79e627f6e96"
MINSS_VIEW="47cea9e2da31dfce7a2e0955f2dc8725df77f47f348829692f319659aea98d73"
MINSS_VIEW_FTP="6f7c719f8d3828c690843c326b564fbd33f8c95e4f624421f59f61989c54b82f"
STOCK_CC="5b0152c3c936a26b2638023916bc739e2ec54804240296fe8f16af36d22cd11a"
WIFI5_CC="34ff075845b6b897ed6b0af7e310d209ea7d4eb8ac9afbcedcddabd45823367f"

echo "== ZV-1 Min SS read-only state check =="
echo -n "version: "; cat /version.txt 2>/dev/null || echo "(unreadable)"

VH=$(/bin/busybox sha256sum /usr/lib/viewUnified2.so 2>/dev/null | /bin/busybox awk '{print $1}')
case "$VH" in
  "$STOCK_VIEW") echo "viewUnified2: stock" ;;
  "$STOCK_VIEW_FTP") echo "viewUnified2: stock + FTP icon byte" ;;
  "$MINSS_VIEW") echo "viewUnified2: Min SS already applied" ;;
  "$MINSS_VIEW_FTP") echo "viewUnified2: Min SS + FTP icon already applied" ;;
  *) echo "viewUnified2: UNKNOWN ($VH)" ;;
esac

CH=$(/bin/busybox sha256sum /usr/lib/CautionConfig.so 2>/dev/null | /bin/busybox awk '{print $1}')
case "$CH" in
  "$STOCK_CC") echo "CautionConfig: stock" ;;
  "$WIFI5_CC") echo "CautionConfig: 5GHz patch (0xcafb00 15->0b)" ;;
  *) echo "CautionConfig: UNKNOWN ($CH)" ;;
esac

if [ -f /etc/ld.so.preload ]; then
  echo "ld.so.preload:"
  /bin/busybox cat /etc/ld.so.preload 2>/dev/null | /bin/busybox sed 's/^/  /'
else
  echo "ld.so.preload: (absent)"
fi

if [ -d /setting/zvc ]; then
  echo "LUT directory /setting/zvc: present"
  [ -f /setting/zvc/zvc.disable ] && echo "  zvc.disable: present (LUT disabled flag)"
  /bin/busybox sha256sum /setting/zvc/libzvc_preload.so /setting/zvc/style_menu.bin /setting/zvc/lut_view.bin /setting/zvc/zvc_boot.elf /setting/zvc/zvc_fl4.ko /setting/zvc/zve10_looks.bin 2>/dev/null | /bin/busybox sed 's/^/  /'
else
  echo "LUT directory /setting/zvc: absent"
fi

echo "usr mount:"
/bin/busybox grep ' /usr ' /proc/mounts 2>/dev/null | /bin/busybox sed 's/^/  /'
echo "== end read-only check =="
