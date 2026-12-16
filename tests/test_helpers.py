#!/usr/bin/env python3
"""Unicorn syscall simulation for camera/minss_patch.arm and minss_restore.arm.

Optional developer test: requires `unicorn` and `pyelftools`.
"""
from __future__ import annotations

import io
import json
import struct
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_INTR
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R7

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
HUNKS = [(int(h["offset"], 16), bytes.fromhex(h["old"]), bytes.fromhex(h["new"])) for h in MANIFEST["hunks"]]
TARGET_NAME = b"/usr/lib/viewUnified2.so\0"
FILE_SIZE = MANIFEST["file_size"]


def run_helper(path: Path, mode: str, scenario: str):
    blob = path.read_bytes()
    e = ELFFile(io.BytesIO(blob))
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    segments = [s for s in e.iter_segments() if s["p_type"] == "PT_LOAD"]
    lo = min(s["p_vaddr"] for s in segments) & ~4095
    hi = (max(s["p_vaddr"] + s["p_memsz"] for s in segments) + 4095) & ~4095
    u.mem_map(lo, hi - lo)
    for s in segments:
        u.mem_write(s["p_vaddr"], s.data())

    # Sparse simulated file: only the 8 hunk windows matter; positions outside are zero.
    old_bytes = bytearray(FILE_SIZE)
    for off, old, _ in HUNKS:
        old_bytes[off:off + len(old)] = old
    # Corrupt one old hunk for wrong-byte tests.
    if scenario == "wrong_old":
        off, old, _ = HUNKS[-1]
        old_bytes[off] ^= 0x40
    file_data = bytearray(old_bytes)

    state = {"pos": 0, "writes": 0, "exit": None, "reads": 0, "fsyncs": 0}
    fd = 3

    def syscall(uc, number, user_data):
        n = uc.reg_read(UC_ARM_REG_R7)
        a = uc.reg_read(UC_ARM_REG_R0)
        b = uc.reg_read(UC_ARM_REG_R1)
        c = uc.reg_read(UC_ARM_REG_R2)
        if n == 1:  # exit
            state["exit"] = a
            uc.emu_stop()
            return
        if n == 5:  # open
            assert bytes(uc.mem_read(a, len(TARGET_NAME))) == TARGET_NAME and b == 2 and c == 0
            result = 0xFFFFFFFF if scenario == "open_error" else fd
        elif n == 19:  # lseek
            assert a == fd and c == 0
            if scenario == "seek_error":
                result = 0xFFFFFFFF
            else:
                state["pos"] = b
                result = b
        elif n == 3:  # read
            assert a == fd
            length = c
            if scenario == "short_read":
                result = 0
            else:
                chunk = bytes(file_data[state["pos"]:state["pos"] + length])
                if len(chunk) != length:
                    result = len(chunk)
                else:
                    uc.mem_write(b, chunk)
                    state["pos"] += length
                    state["reads"] += 1
                    result = length
        elif n == 4:  # write
            assert a == fd
            chunk = bytes(uc.mem_read(b, c))
            if scenario == "short_write":
                result = 0
            else:
                if scenario == "verify_error":
                    # Simulate a stuck bit on the first replacement byte.
                    chunk = bytes([chunk[0] ^ 0xFF]) + chunk[1:]
                file_data[state["pos"]:state["pos"] + c] = chunk
                state["pos"] += c
                state["writes"] += 1
                result = c
        elif n == 118:  # fsync
            assert a == fd
            state["fsyncs"] += 1
            result = -1 if scenario == "sync_error" else 0
        elif n == 6:  # close
            assert a == fd
            result = 0
        else:
            raise AssertionError(f"unexpected syscall {n}")
        uc.reg_write(UC_ARM_REG_R0, result & 0xFFFFFFFF)

    u.hook_add(UC_HOOK_INTR, syscall)
    u.emu_start(e.header["e_entry"], 0, count=200000)

    # Expected file state for successful normal case.
    want = bytearray(old_bytes)
    if mode == "patch":
        for off, old, new in HUNKS:
            want[off:off + len(new)] = new
    else:
        # restore expects a freshly patched file; rebuild expected separately below
        pass
    return state, file_data, want


def main():
    patch = ROOT / "camera" / "minss_patch.arm"
    restore = ROOT / "camera" / "minss_restore.arm"
    results = []

    # Forward patch scenarios.
    for scenario, exp_exit, exp_writes, exp_syncs in [
        ("normal", 0, 8, 8),
        ("open_error", 10, 0, 0),
        ("seek_error", 11, 0, 0),
        ("short_read", 12, 0, 0),
        ("wrong_old", 13, 0, 0),
        ("short_write", 14, 0, 0),
        ("sync_error", 15, 1, 1),
        ("verify_error", 16, 8, 8),
    ]:
        state, data, want = run_helper(patch, "patch", scenario)
        assert state["exit"] == exp_exit, (scenario, state)
        assert state["writes"] == exp_writes, (scenario, state)
        assert state["fsyncs"] == exp_syncs, (scenario, state)
        if scenario == "normal":
            assert bytes(data) == bytes(want)
        results.append({"helper": "patch", "scenario": scenario, "exit": state["exit"], "writes": state["writes"]})

    # Restore: create initial patched content and test normal + wrong-old.
    stock_expected = bytearray(FILE_SIZE)
    patched = bytearray(FILE_SIZE)
    for off, old, new in HUNKS:
        stock_expected[off:off + len(old)] = old
        patched[off:off + len(new)] = new

    def run_restore_scenario(scenario):
        # Reuse run_helper then overwrite its initial file with patched content by
        # adapting the helper's old/new expectation: run_helper builds stock first.
        # Simplest: temporarily monkey-patch HUNKS? Instead implement small wrapper.
        return None

    # Restore normal is tested by a small direct simulation mirroring run_helper,
    # using a patched initial file instead of stock.
    def run_restore(mode_scenario):
        blob = restore.read_bytes()
        e = ELFFile(io.BytesIO(blob))
        u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        segs = [s for s in e.iter_segments() if s["p_type"] == "PT_LOAD"]
        lo = min(s["p_vaddr"] for s in segs) & ~4095
        hi = (max(s["p_vaddr"] + s["p_memsz"] for s in segs) + 4095) & ~4095
        u.mem_map(lo, hi - lo)
        for s in segs:
            u.mem_write(s["p_vaddr"], s.data())
        file_data = bytearray(patched)
        if mode_scenario == "wrong_old":
            file_data[0x2f2a2c] = 0x05
        st = {"pos": 0, "writes": 0, "exit": None}
        fd = 3

        def sc(uc, number, user_data):
            n = uc.reg_read(UC_ARM_REG_R7)
            a, b, c = [uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
            if n == 1:
                st["exit"] = a; uc.emu_stop(); return
            if n == 5:
                assert bytes(uc.mem_read(a, len(TARGET_NAME))) == TARGET_NAME
                result = fd
            elif n == 19:
                st["pos"] = b; result = b
            elif n == 3:
                uc.mem_write(b, bytes(file_data[st["pos"]:st["pos"] + c])); st["pos"] += c; result = c
            elif n == 4:
                chunk = bytes(uc.mem_read(b, c)); file_data[st["pos"]:st["pos"] + c] = chunk
                st["pos"] += c; st["writes"] += 1; result = c
            elif n == 118:
                result = 0
            elif n == 6:
                result = 0
            else:
                raise AssertionError(n)
            uc.reg_write(UC_ARM_REG_R0, result & 0xFFFFFFFF)
        u.hook_add(UC_HOOK_INTR, sc)
        u.emu_start(e.header["e_entry"], 0, count=200000)
        return st, file_data

    st, data = run_restore("normal")
    assert st["exit"] == 0 and st["writes"] == 8 and bytes(data) == bytes(stock_expected)
    results.append({"helper": "restore", "scenario": "normal", "exit": st["exit"], "writes": st["writes"]})
    st, data = run_restore("wrong_old")
    # wrong_old only corrupts the count byte precondition; the helper must refuse before writing.
    assert st["exit"] == 13 and st["writes"] == 0
    results.append({"helper": "restore", "scenario": "wrong_old", "exit": st["exit"], "writes": st["writes"]})

    print(json.dumps({"passed": True, "cases": results}, indent=2))


if __name__ == "__main__":
    main()
