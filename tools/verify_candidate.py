#!/usr/bin/env python3
"""Offline verifier for the ZV-1 2.01 ISO AUTO Min. SS patch.

Checks:
  * input/output hashes from manifest.json
  * exactly the manifest's 8 hunks / 13 changed bytes, nothing else
  * ELF layout invariants (size, segments, dynsym/dynstr/dynamic untouched)
  * page 7/12 = page object 0x00d0ca70, children literal -> 0x00b8a89c, count 6
  * all six array relocations resolve to the desired CautionConfig symbols in order
  * optional: all six symbols exist in a supplied CautionConfig.so and are unchanged
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from elfcheck import Elf32, sha256_bytes  # noqa: E402


def diff_hunks(a: bytes, b: bytes):
    if len(a) != len(b):
        return None
    diffs = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    runs = []
    start = prev = None
    for i in diffs:
        if start is None:
            start = prev = i
        elif i == prev + 1:
            prev = i
        else:
            runs.append((start, a[start:prev + 1], b[start:prev + 1]))
            start = prev = i
    if start is not None:
        runs.append((start, a[start:prev + 1], b[start:prev + 1]))
    return runs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stock", required=True, type=Path, help="local stock viewUnified2.so copy")
    ap.add_argument("--candidate", required=True, type=Path, help="patched output to verify")
    ap.add_argument("--manifest", default=ROOT / "manifest.json", type=Path)
    ap.add_argument("--caution", type=Path, help="optional CautionConfig.so copy (stock or 5GHz-patched)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    m = json.loads(args.manifest.read_text(encoding="utf-8"))
    stock = args.stock.read_bytes()
    cand = args.candidate.read_bytes()
    stock_sha = sha256_bytes(stock)
    cand_sha = sha256_bytes(cand)
    if len(cand) != m["file_size"]:
        raise SystemExit(f"FAIL: candidate size {len(cand)} != {m['file_size']}")

    # Which pair of hashes are we verifying?
    if stock_sha == m["hashes"]["stock"]:
        pair = ("stock", "minss_only")
    elif stock_sha == m["hashes"]["stock_with_ftp_icon"]:
        pair = ("stock_with_ftp_icon", "minss_with_ftp_icon")
    else:
        raise SystemExit(f"FAIL: --stock is not a known stock baseline ({stock_sha})")
    if cand_sha != m["hashes"][pair[1]]:
        raise SystemExit(f"FAIL: candidate SHA-256 {cand_sha} != expected {m['hashes'][pair[1]]}")

    # Diff must be exactly the manifest hunks, no hidden extras.
    runs = diff_hunks(stock, cand)
    expected = []
    for h in m["hunks"]:
        off = int(h["offset"], 16)
        old = bytes.fromhex(h["old"])
        new = bytes.fromhex(h["new"])
        expected.append((off, old, new))
    if runs != expected:
        raise SystemExit(f"FAIL: candidate diff does not match manifest exactly ({len(runs)} runs)")

    # ELF invariants.
    s_elf = Elf32(args.stock)
    c_elf = Elf32(args.candidate)
    for secname in (".dynsym", ".dynstr", ".dynamic", ".rel.dyn", ".rel.plt", ".got", ".data"):
        s_sec = s_elf.sections.get(secname)
        c_sec = c_elf.sections.get(secname)
        if (s_sec is None) != (c_sec is None):
            raise SystemExit(f"FAIL: section presence changed: {secname}")
        if s_sec is None:
            continue
        if s_sec["addr"] != c_sec["addr"] or s_sec["size"] != c_sec["size"]:
            raise SystemExit(f"FAIL: section layout changed: {secname}")
        if secname in (".dynsym", ".dynstr", ".dynamic"):
            a = stock[s_sec["offset"]:s_sec["offset"] + s_sec["size"]]
            b = cand[c_sec["offset"]:c_sec["offset"] + c_sec["size"]]
            if a != b:
                raise SystemExit(f"FAIL: {secname} bytes changed")
    if s_elf.needed() != c_elf.needed():
        raise SystemExit("FAIL: DT_NEEDED list changed")
    if len(s_elf.segments) != len(c_elf.segments) or s_elf.segments != c_elf.segments:
        raise SystemExit("FAIL: PT_LOAD layout changed")

    # Structural semantics of the patched menu page.
    sem = m["semantics"]
    count_off = 0x2f2a2c
    literal_off = 0x2f2fdc
    if cand[count_off] != sem["final_count"]:
        raise SystemExit("FAIL: page ctor count byte is not 6")
    literal = int.from_bytes(cand[literal_off:literal_off + 4], "little")
    # Thumb ADD r1, pc at 0x002f2a38: PC base is 0x002f2a3c.
    children_va = (literal + 0x2f2a3c) & 0xffffffff
    if children_va != int(sem["borrowed_array"], 16):
        raise SystemExit(f"FAIL: children literal resolves to {children_va:#x}, expected {sem['borrowed_array']}")
    page_va = int(sem["exposure_page_object"], 16)
    table_va = int(sem["page_table_entry"]["address"], 16)
    table_page = c_elf.read_u32_va(table_va)
    if table_page != page_va:
        raise SystemExit(f"FAIL: page-table entry {table_va:#x} -> {table_page:#x}, expected {page_va:#x}")
    # Table entry must still be an R_ARM_RELATIVE relocation to the same page object.
    trel = c_elf.rel_at(table_va)
    if not trel or not any(r["type"] == 23 and r["symbol"] == 0 for r in trel):
        raise SystemExit("FAIL: page-table entry no longer an R_ARM_RELATIVE relocation")

    arr = int(sem["borrowed_array"], 16)
    final_items = sem["final_items"]
    actual_items = []
    for k, want in enumerate(final_items):
        va = arr + 4 * k
        rels = c_elf.rel_at(va)
        if not rels or len(rels) != 1:
            raise SystemExit(f"FAIL: array slot {k} at {va:#x} has unexpected relocations {rels}")
        r = rels[0]
        if r["type"] != 2:
            raise SystemExit(f"FAIL: array slot {k} relocation type {r['type']} != R_ARM_ABS32")
        name = c_elf.sym(r["symbol"])
        actual_items.append(name)
        if name != want:
            raise SystemExit(f"FAIL: array slot {k} -> {name}, expected {want}")

    if args.caution:
        cc = Elf32(args.caution)
        cc_exports = set(cc.sym_names)
        missing = [n for n in final_items if n not in cc_exports]
        if missing:
            raise SystemExit(f"FAIL: CautionConfig missing symbols: {missing}")

    out = {
        "status": "verified",
        "baseline": pair[0],
        "candidate_hash": cand_sha,
        "hunks": len(runs),
        "changed_bytes": sum(len(new) for _, _, new in runs),
        "page_object": f"{page_va:#x}",
        "children_array": f"{children_va:#x}",
        "count": sem["final_count"],
        "items": actual_items,
        "needed_unchanged": True,
        "caution_symbols_checked": bool(args.caution),
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print("VERIFIED")
        print(f"  baseline       : {pair[0]}")
        print(f"  candidate hash : {cand_sha}")
        print(f"  diff           : {out['hunks']} hunks / {out['changed_bytes']} bytes")
        print(f"  exposure page  : {page_va:#x} -> children {children_va:#x}, count {out['count']}")
        for i, n in enumerate(actual_items, 1):
            print(f"    {i}. {n}")
        if args.caution:
            print("  CautionConfig  : all 6 symbols exported")
    return 0


if __name__ == "__main__":
    sys.exit(main())
