# wdi-simple (third-party Windows driver helper)

`x64/wdi-simple.exe` is the libwdi standalone driver installer used only to
temporarily bind the ZV-1 USB mass-storage/service-mode device IDs
(`VID_054C&PID_0C1A` / `0336`) to WinUSB during a service session. The Windows
installer removes the temporary driver package and its generated certificate
after the session.

Upstream projects / source:
- `pbatard/libwdi` — https://github.com/pbatard/libwdi
- binary obtained from the `Mehanna98/Project-Wildcard-a6700` release bundle
  (same tool used by the ZV1-Custom research workflow)

This repository's top-level `LICENSE` is GPL-3.0; see upstream notices for the
exact libwdi/wdi-simple licensing and source terms.
