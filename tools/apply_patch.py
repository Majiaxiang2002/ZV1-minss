#!/usr/bin/env python3
"""Offline, reproducible 13-byte Min SS patch for ZV-1 2.01 viewUnified2.so.

This tool ONLY reads/writes local files. It never opens a camera or USB device.
It accepts a user-supplied local copy of stock viewUnified2.so (with or without
the unrelated ZAKE-Z FTP icon byte), verifies all preconditions, writes a new
file atomically, and verifies the exact resulting SHA-256.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_manifest(path: Path) -> dict:
    m = json.loads(path.read_text(encoding="utf-8"))
    if m.get("schema") != 1:
        raise SystemExit("unsupported manifest schema")
    return m


def resolve_hunk(h: dict):
    off = int(h["offset"], 16)
    old = bytes.fromhex(h["old"])
    new = bytes.fromhex(h["new"])
    if len(old) != len(new):
        raise SystemExit(f"manifest hunk length mismatch at {h['offset']}")
    return off, old, new


def classify(inp: bytes, m: dict):
    h = sha256(inp)
    hs = m["hashes"]
    if h == hs["stock"]:
        return "stock", hs["minss_only"]
    if h == hs["stock_with_ftp_icon"]:
        return "stock_with_ftp_icon", hs["minss_with_ftp_icon"]
    if h == hs["minss_only"]:
        return "minss_only", hs["minss_only"]
    if h == hs["minss_with_ftp_icon"]:
        return "minss_with_ftp_icon", hs["minss_with_ftp_icon"]
    return "unknown", None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", "-i", required=True, type=Path, help="local stock viewUnified2.so copy")
    ap.add_argument("--output", "-o", type=Path, help="patched output file (must differ from input)")
    ap.add_argument("--manifest", default=ROOT / "manifest.json", type=Path)
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    ap.add_argument("--force", action="store_true", help="overwrite existing output")
    args = ap.parse_args()

    m = load_manifest(args.manifest)
    inp = args.input.read_bytes()
    size = len(inp)
    if size != m["file_size"]:
        raise SystemExit(f"ERROR: input size {size} != expected {m['file_size']}")

    state, expected_out = classify(inp, m)
    sha_in = sha256(inp)
    if state == "unknown":
        raise SystemExit(
            "ERROR: unknown input SHA-256. Expected stock, stock+FTP-icon, "
            "or an already-patched Min SS file.\n"
            f"  got:    {sha_in}\n"
            f"  stock:  {m['hashes']['stock']}\n"
            f"  +icon:  {m['hashes']['stock_with_ftp_icon']}"
        )
    if state in ("minss_only", "minss_with_ftp_icon"):
        result = {
            "status": "already_patched",
            "input_state": state,
            "input_sha256": sha_in,
            "output_written": False,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else
              f"Already patched ({state}): {sha_in}\nNo output written.")
        return 0

    if args.output is None:
        raise SystemExit("ERROR: --output is required when input is not already patched")
    out_path = args.output.resolve()
    in_path = args.input.resolve()
    if out_path == in_path:
        raise SystemExit("ERROR: refusing to overwrite the input file; choose a distinct --output path")
    if out_path.exists() and not args.force:
        raise SystemExit(f"ERROR: output exists: {out_path} (use --force to replace)")

    buf = bytearray(inp)
    for h in m["hunks"]:
        off, old, new = resolve_hunk(h)
        if off < 0 or off + len(old) > len(buf):
            raise SystemExit(f"hunk out of range at {h['offset']}")
        cur = bytes(buf[off:off + len(old)])
        if cur != old:
            raise SystemExit(
                f"ERROR: precondition failed at {h['offset']}: expected {old.hex()} got {cur.hex()}"
            )
        buf[off:off + len(new)] = new

    out = bytes(buf)
    sha_out = sha256(out)
    if sha_out != expected_out:
        raise SystemExit(
            f"ERROR: internal verification failed: output {sha_out} != expected {expected_out}"
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=out_path.name + ".", suffix=".tmp", dir=str(out_path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(out)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, out_path)
        try:
            shutil.copymode(args.input, out_path)
        except OSError:
            pass
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)

    result = {
        "status": "patched",
        "input_state": state,
        "input_sha256": sha_in,
        "output": str(out_path),
        "output_sha256": sha_out,
        "expected_output_sha256": expected_out,
        "changed_bytes": m["changed_bytes"],
        "changed_hunks": m["changed_hunks"],
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Input state : {state} ({sha_in})")
        print(f"Patched     : {out_path} ({sha_out})")
        print(f"Hunks/bytes : {m['changed_hunks']} hunks / {m['changed_bytes']} changed bytes")
        print("Offline patch only; no camera was accessed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
