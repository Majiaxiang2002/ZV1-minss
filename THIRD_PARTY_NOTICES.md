# Third-party notices and attribution

## Min SS research notes (upstream discovery)

This repository is an **independent reproduction, reproducible packaging, and
compatibility audit** of the ISO AUTO Min. SS unlock described by:

- **Shangjin-Xiao / `zv1-minss-ftp-unlock-notes`**
  https://github.com/Shangjin-Xiao/zv1-minss-ftp-unlock-notes
- The notes describe the stock/patched `viewUnified2.so` SHA-256 fingerprints,
  the "borrow an unreferenced menu slot array / add a relocation / modify the
  count" mechanism, the final menu order, the 26-item value list, and the AE
  verification method. The notes are published under CC BY 4.0 per that
  repository's README.
- This repository's new material is the exact 8-hunk / 13-byte offset manifest,
  offline patch/verification tools, ARM in-place write/restore helpers, Unicorn
  syscall tests, WSL-free host installer, and the static/real-camera
  compatibility audit with ZV1-Custom LUT and 5GHz Wi-Fi.

## ZAKE-Z FTP unlock (optional unrelated icon byte)

The optional FTP status-icon byte (`0x791a84: 0x03 -> 0x07`) referenced by
`manifest.json` comes from the public FTP patch catalog of:

- **ZAKE-Z / `sony-zv1-ftp-unlock`**
  https://github.com/ZAKE-Z/sony-zv1-ftp-unlock

The Min SS patch does not require FTP and does not modify any FTP engine file.

## Vendored Sony PMCA-RE

`vendor/Sony-PMCA-RE/` is a vendored subset/copy of `ma1co/Sony-PMCA-RE`
(MIT License, see `vendor/Sony-PMCA-RE/LICENSE.txt`), used for Sony USB service
mode authentication and terminal/file transfer.

## Windows driver helper

`vendor/wdi/x64/wdi-simple.exe` is a third-party standalone libwdi driver
installer (source: https://github.com/pbatard/libwdi; binary from the
`Mehanna98/Project-Wildcard-a6700` release bundle). It is used only temporarily
to bind WinUSB during a Windows service session; the installer removes the
temporary driver package and certificate afterwards.

## Sony firmware / system libraries

This repository does **not** contain or distribute any Sony firmware, firmware
images, `viewUnified2.so`, `CautionConfig.so`, or patched binaries. Users must
provide their own legally obtained device/firmware.
