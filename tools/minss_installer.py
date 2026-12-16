#!/usr/bin/env python3
"""One-command host tool for ZV-1 2.01 Min SS: review / apply / restore.

It connects through a Sony service session (PMCA-RE, vendored under
vendor/Sony-PMCA-RE), verifies the camera state, backs up the full target
library to the local output directory, writes only the 8 manifest hunks with
the prebuilt ARM helper, verifies the whole-file SHA-256, keeps /usr read-only
on exit, and logs every step. It never writes Backup or WBI.
"""
from __future__ import annotations

import argparse
import sys
import os
import io
import json
import time
import hashlib
import secrets
import functools
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
VENDOR_PMCA = ROOT / "vendor" / "Sony-PMCA-RE"
HELPER_DIR = ROOT / "camera"
MANIFEST_PATH = ROOT / "manifest.json"

# Make vendored PMCA importable and configure libusb backend before importing usb.
sys.path[:0] = [str(VENDOR_PMCA), str(TOOLS)]
import libusb_package  # noqa: E402
_dll_dir = os.path.dirname(libusb_package.get_library_path())
os.environ["PATH"] = _dll_dir + os.pathsep + os.environ.get("PATH", "")
if hasattr(os, "add_dll_directory"):
    try:
        os.add_dll_directory(_dll_dir)
    except OSError:
        pass
import usb.core  # noqa: E402
import usb.backend.libusb1  # noqa: E402

_backend = usb.backend.libusb1.get_backend(find_library=libusb_package.find_library)
if _backend is None:
    raise RuntimeError("USB backend unavailable (install pyusb + libusb-package)")
usb.core.find = functools.partial(usb.core.find, backend=_backend)

from pmca.commands.usb import senserShellCommand  # noqa: E402

MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
HUNKS = [(int(h["offset"], 16), bytes.fromhex(h["old"]), bytes.fromhex(h["new"]))
         for h in MANIFEST["hunks"]]
SIZE = MANIFEST["file_size"]
TARGET = "/usr/lib/viewUnified2.so"
HASHES = MANIFEST["hashes"]
STOCK = HASHES["stock"]
STOCK_FTP = HASHES["stock_with_ftp_icon"]
MINSS = HASHES["minss_only"]
MINSS_FTP = HASHES["minss_with_ftp_icon"]
CC_STOCK = "5b0152c3c936a26b2638023916bc739e2ec54804240296fe8f16af36d22cd11a"
CC_WIFI5 = "34ff075845b6b897ed6b0af7e310d209ea7d4eb8ac9afbcedcddabd45823367f"
HELPER_INFO = json.loads((HELPER_DIR / "helpers.json").read_text(encoding="utf-8"))
VERSION = "29114_04.2021031701"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def classify_view(h: str) -> str:
    return {
        STOCK: "stock",
        STOCK_FTP: "stock_with_ftp_icon",
        MINSS: "minss_only",
        MINSS_FTP: "minss_with_ftp_icon",
    }.get(h, "unknown")


def classify_cc(h: str) -> str:
    return {CC_STOCK: "stock", CC_WIFI5: "wifi_5ghz_patched"}.get(h, "unknown")


def diff_runs(a: bytes, b: bytes):
    if len(a) != len(b):
        return None
    runs = []
    st = pr = None
    for i, (x, y) in enumerate(zip(a, b)):
        if x == y:
            continue
        if st is None:
            st = pr = i
        elif i == pr + 1:
            pr = i
        else:
            runs.append((st, a[st:pr + 1], b[st:pr + 1]))
            st = pr = i
    if st is not None:
        runs.append((st, a[st:pr + 1], b[st:pr + 1]))
    return runs


def verify_transition(before: bytes, after: bytes, action: str):
    bh, ah = sha(before), sha(after)
    if action == "apply":
        if bh == STOCK:
            want = MINSS
        elif bh == STOCK_FTP:
            want = MINSS_FTP
        else:
            raise ValueError(f"not a known stock baseline: {bh}")
        expected = [(off, old, new) for off, old, new in HUNKS]
    else:
        if bh == MINSS:
            want = STOCK
        elif bh == MINSS_FTP:
            want = STOCK_FTP
        else:
            raise ValueError(f"not a Min SS candidate: {bh}")
        expected = [(off, new, old) for off, old, new in HUNKS]
    runs = diff_runs(before, after)
    if runs != expected:
        raise ValueError(f"full-file diff mismatch ({len(runs) if runs is not None else None} runs)")
    if ah != want:
        raise ValueError(f"full-file SHA-256 mismatch: {ah} != {want}")
    return want


def set_terminal(camera, enable: bool):
    errors = []
    commands = (
        (camera._sendProductInfoPacket, camera.SONY_PRODUCT_INFO_TERM_CHANGE, bytes([1 if enable else 0])),
        (camera._sendAdjustControlPacket, camera.SONY_ADJUST_SENSER_TERM_MODE, bytes([2 if enable else 0])),
    )
    for method, ident, payload in commands:
        try:
            method(*ident, payload)
        except Exception as e:  # keep trying disable; stop enable on first failure
            errors.append(str(e))
            if enable:
                break
    if errors:
        raise RuntimeError("Terminal control not acknowledged: " + "; ".join(errors))


def exchange(camera, shell: str, tag: str, transcript: bytearray, *, seconds=90, limit=262144):
    begin, end = "ZVBEGIN_" + tag, "ZVEND_" + tag
    request = f"printf '\\n{begin}\\n'; {shell}; zvdev_rc=$?; printf '\\n{end}:%d\\n' \"$zvdev_rc\"\n"
    if len(request.encode("ascii")) > 2048:
        raise ValueError("Terminal command exceeds line bound")
    camera.dev.writeTerminal(request.encode("ascii"))
    raw = bytearray()
    deadline = time.monotonic() + seconds
    try:
        while time.monotonic() < deadline:
            block = camera.dev.readTerminal()
            if len(raw) + len(block) > limit:
                raise ValueError("Step output exceeds bound")
            raw.extend(block)
            lines = raw.decode("ascii", "replace").replace("\r", "").split("\n")[:-1]
            endings = [(i, line) for i, line in enumerate(lines)
                       if len(line) > len(end) + 1 and line.startswith(end + ":") and line[len(end) + 1:].isdigit()]
            if endings:
                starts = [i for i, line in enumerate(lines) if line == begin]
                if len(starts) != 1 or len(endings) != 1 or starts[0] >= endings[0][0]:
                    raise ValueError("Ambiguous step framing")
                status = int(endings[0][1].split(":")[1])
                body = "\n".join(lines[starts[0] + 1:endings[0][0]]).strip()
                if status:
                    raise RuntimeError(f"Step {tag} failed ({status}): {body}")
                return body
        raise TimeoutError("Step deadline exceeded: " + tag)
    finally:
        transcript.extend(raw)


class Runner:
    def __init__(self, action: str, output: Path, assume_yes: bool):
        self.action = action
        self.output = output
        self.assume_yes = assume_yes
        self.raw = bytearray()
        self.ordinal = 0
        self.state = {
            "tool": "zv1-minss-installer", "action": action, "state": "not_connected",
            "write_mode": action in ("apply", "restore"), "wbi_write_requested": False,
        }

    def save(self):
        self.output.mkdir(parents=True, exist_ok=True)
        tmp = self.output / "state.tmp"
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.output / "state.json")
        (self.output / "terminal.bin").write_bytes(self.raw)

    def run(self, camera, command: str):
        self.ordinal += 1
        value = exchange(camera, command, "m" + str(self.ordinal), self.raw)
        (self.output / "terminal.bin").write_bytes(self.raw)
        return value

    def capture(self, camera, path: str, label: str, expected_size=None):
        info = self.run(camera, "/bin/busybox ls -ln " + path).split()
        if not info or not info[0].startswith("-"):
            raise ValueError("Expected regular file: " + path)
        size = int(info[4])
        if not 0 <= size <= 32 * 1024 * 1024 or (expected_size is not None and size != expected_size):
            raise ValueError("Unexpected regular file size")
        digest = self.run(camera, "/bin/busybox sha256sum " + path).split()[0]
        result = bytearray()

        class Sink:
            def write(self, b):
                if len(result) + len(b) > size:
                    raise ValueError("Read overflow")
                result.extend(b)
                return len(b)

        camera.readFile(path, Sink())
        data = bytes(result)
        if len(data) != size or sha(data) != digest:
            raise ValueError("Snapshot digest/length mismatch")
        local = self.output / label
        local.write_bytes(data)
        return data, digest

    def usr_ro(self, camera):
        rows = [r.split() for r in self.run(camera, "cat /proc/mounts").splitlines()
                if len(r.split()) == 6 and r.split()[1] == "/usr"]
        if len(rows) != 1 or rows[0][0] != "/dev/nflasha15" or rows[0][2] != "ext2" or "ro" not in rows[0][3].split(","):
            raise ValueError("Expected read-only /usr on /dev/nflasha15: %r" % (rows,))
        return rows[0]

    def review(self, camera):
        version = self.run(camera, "cat /version.txt")
        vh = self.run(camera, "/bin/busybox sha256sum " + TARGET).split()[0]
        ch = self.run(camera, "/bin/busybox sha256sum /usr/lib/CautionConfig.so").split()[0]
        preload = self.run(camera, "/bin/busybox cat /etc/ld.so.preload 2>/dev/null || true")
        zvc = self.run(camera, "/bin/busybox ls /setting/zvc 2>/dev/null || true")
        usr = self.usr_ro(camera)
        return {
            "version": version,
            "viewUnified2_sha256": vh,
            "viewUnified2_state": classify_view(vh),
            "caution_config_sha256": ch,
            "caution_config_state": classify_cc(ch),
            "usr": usr,
            "ld_so_preload": preload,
            "setting_zvc": zvc,
            "lut_detected": ("/setting/zvc/libzvc_preload.so" in preload) or ("libzvc_preload.so" in zvc),
            "wifi_5ghz_detected": ch == CC_WIFI5,
        }

    def connected(self, camera):
        try:
            camera.readHasp()
            set_terminal(camera, False)
            set_terminal(camera, True)
            for _ in range(20):
                if not camera.dev.readTerminal():
                    break
            if [self.run(camera, "cat /version.txt") for _ in range(2)] != [VERSION] * 2:
                raise ValueError("Unknown camera version; expected " + VERSION)
            state0 = self.review(camera)
            self.state["review_before"] = state0
            self.state["state"] = "connected"
            self.save()

            if self.action == "review":
                print(json.dumps(state0, ensure_ascii=False, indent=2))
                self.state["state"] = "closing"
                self.save()
                return

            if state0["viewUnified2_state"] == "unknown":
                raise ValueError("viewUnified2.so is not a known stock/FTP/MinSS baseline: " + state0["viewUnified2_sha256"])
            if state0["caution_config_state"] == "unknown":
                raise ValueError("CautionConfig.so is not a known ZV-1 2.01 baseline; stop for review")

            if self.action == "apply" and state0["viewUnified2_state"] in ("minss_only", "minss_with_ftp_icon"):
                print("Already patched: Min SS is already present. No write performed.")
                self.state.update(state="already_patched", changed=False, review=state0)
                self.state["state"] = "closing"
                self.save()
                return
            if self.action == "restore" and state0["viewUnified2_state"] in ("stock", "stock_with_ftp_icon"):
                print("Already stock: no Min SS patch present. No write performed.")
                self.state.update(state="already_stock", changed=False, review=state0)
                self.state["state"] = "closing"
                self.save()
                return

            print(json.dumps(state0, ensure_ascii=False, indent=2))
            if not self.assume_yes:
                answer = input("Type YES to write the 13-byte in-place update to camera: ").strip()
                if answer != "YES":
                    raise SystemExit("Cancelled by user")
            self.state["owner_confirmation"] = "interactive YES" if not self.assume_yes else "--yes"

            usr0 = self.usr_ro(camera)
            before, before_hash = self.capture(camera, TARGET, "viewUnified2.before.so", SIZE)
            state_before = classify_view(before_hash)
            helper_name = "minss_patch.arm" if self.action == "apply" else "minss_restore.arm"
            if self.action == "apply":
                if state_before not in ("stock", "stock_with_ftp_icon"):
                    raise ValueError("Not a known stock baseline: " + before_hash)
                want_after = MINSS if state_before == "stock" else MINSS_FTP
            else:
                if state_before not in ("minss_only", "minss_with_ftp_icon"):
                    raise ValueError("Not a Min SS candidate: " + before_hash)
                want_after = STOCK if state_before == "minss_only" else STOCK_FTP
            self.state.update(before_sha256=before_hash, before_state=state_before, expected_after_sha256=want_after)
            self.save()

            helper = (HELPER_DIR / helper_name).read_bytes()
            if sha(helper) != HELPER_INFO["helpers"][helper_name]["sha256"]:
                raise ValueError("Local helper hash mismatch; refusing to upload")

            mounts = [r.split() for r in self.run(camera, "cat /proc/mounts").splitlines()]
            ram = [r for r in mounts if len(r) == 6 and r[1] == "/tmp_network" and r[2] == "tmpfs" and "rw" in r[3].split(",")]
            if len(ram) != 1:
                raise ValueError("Verified rw tmpfs at /tmp_network required for RAM helper")

            directory = "/tmp_network/zv1minss_" + secrets.token_hex(8)
            remote = directory + "/" + helper_name
            inode = self.run(camera, "/bin/busybox ls -i " + TARGET).split()[0]
            created = uploaded = remounted = False
            try:
                self.run(camera, "/bin/busybox mkdir -m 700 " + directory)
                created = True
                camera.writeFile(remote, helper)
                uploaded = True
                back = io.BytesIO()
                camera.readFile(remote, back)
                if back.getvalue() != helper:
                    raise ValueError("Helper upload readback mismatch")
                self.run(camera, "/bin/busybox chmod 700 " + remote)
                remounted = True
                self.run(camera, "/bin/busybox mount -o remount,rw /usr")
                out = self.run(camera, remote + "; echo ZV1_MINSS_RC=$?")
                if "ZV1_MINSS_RC=0" not in out:
                    raise ValueError("ARM helper failed: " + out[-200:])
                self.run(camera, "/bin/busybox sync")
                after, after_hash = self.capture(camera, TARGET, "viewUnified2.after.so", SIZE)
                if self.run(camera, "/bin/busybox ls -i " + TARGET).split()[0] != inode:
                    raise ValueError("viewUnified2.so inode changed")
                verified_hash = verify_transition(before, after, self.action)
                if verified_hash != want_after or sha(after) != want_after:
                    raise ValueError("Final full-file verification failed")
            finally:
                try:
                    if remounted:
                        self.run(camera, "/bin/busybox mount -o remount,ro /usr")
                    if uploaded:
                        self.run(camera, "/bin/busybox rm -f " + remote)
                    if created:
                        self.run(camera, "/bin/busybox rmdir " + directory)
                    self.usr_ro(camera)
                except Exception as cleanup_error:
                    self.state["cleanup_error"] = repr(cleanup_error)
                    self.save()
                    raise

            final_review = self.review(camera)
            self.state.update(
                state="verified",
                after_sha256=sha(after),
                after_state=classify_view(sha(after)),
                inode=inode,
                helper=helper_name,
                helper_sha256=sha(helper),
                review_after=final_review,
                camera_restart_required=True,
                changed=True,
            )
            self.save()
            print(json.dumps({
                "status": "verified",
                "action": self.action,
                "before_sha256": before_hash,
                "after_sha256": sha(after),
                "diff_hunks": len(HUNKS),
                "diff_bytes": sum(len(new) for _, _, new in HUNKS),
                "backup_file": str(self.output / "viewUnified2.before.so"),
                "restart_required": True,
            }, ensure_ascii=False, indent=2))
            self.state["state"] = "closing"
            self.save()
        except SystemExit:
            raise
        except Exception as e:
            self.state.update(state="failed", error=repr(e))
            self.save()
            raise
        finally:
            try:
                set_terminal(camera, False)
                self.state["terminal_disabled"] = True
            except Exception as e:
                self.state["cleanup_error"] = repr(e)
            self.save()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["review", "apply", "restore"])
    ap.add_argument("--output-dir", type=Path, help="local directory for backup/logs (default: runs/<timestamp>-<action>)")
    ap.add_argument("--yes", action="store_true", help="skip interactive YES prompt for write actions")
    ap.add_argument("--self-test", action="store_true", help="only test imports/config; no camera access")
    args = ap.parse_args()

    if args.self_test:
        print(json.dumps({"self_test": "passed", "hunks": len(HUNKS), "changed_bytes": sum(len(x[2]) for x in HUNKS)}, indent=2))
        return 0

    if args.output_dir is None:
        out = ROOT / "runs" / (time.strftime("%Y%m%d-%H%M%S") + "-" + args.action)
    else:
        out = args.output_dir.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"ERROR: output directory is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    runner = Runner(args.action, out, args.yes)
    runner.save()
    try:
        senserShellCommand(driverName="libusb", complete=runner.connected)
    except Exception as e:
        runner.state.update(state="failed", error=repr(e))
        runner.save()
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    if runner.state.get("state") == "closing":
        runner.state.update(state="closed", service_returned=True)
        runner.save()
    return 0 if runner.state.get("state") == "closed" else 2 if runner.state.get("state") == "not_connected" else 1


if __name__ == "__main__":
    sys.exit(main())
