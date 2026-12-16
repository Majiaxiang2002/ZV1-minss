"""Minimal pure-stdlib ELF32 little-endian helpers for the ZV-1 Min SS patch."""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path

SHT_SYMTAB = 2
SHT_STRTAB = 3
SHT_REL = 9
SHT_DYNAMIC = 6
SHT_DYNSYM = 11
PT_LOAD = 1


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Elf32:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        d = self.data
        if len(d) < 52 or d[:4] != b"\x7fELF" or d[4] != 1 or d[5] != 1:
            raise ValueError("not an ELF32 little-endian file")
        (self.e_type, self.e_machine, self.e_version, self.e_entry,
         self.e_phoff, self.e_shoff, self.e_flags, self.e_ehsize,
         self.e_phentsize, self.e_phnum, self.e_shentsize, self.e_shnum,
         self.e_shstrndx) = struct.unpack_from("<HHIIIIIHHHHHH", d, 16)
        if self.e_machine != 40:  # EM_ARM
            raise ValueError("not an ARM ELF")

        self.segments = []
        for i in range(self.e_phnum):
            off = self.e_phoff + i * self.e_phentsize
            p_type, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_flags, p_align = \
                struct.unpack_from("<IIIIIIII", d, off)
            if p_type == PT_LOAD:
                self.segments.append({
                    "offset": p_offset, "vaddr": p_vaddr, "filesz": p_filesz,
                    "memsz": p_memsz, "flags": p_flags,
                })

        shdrs = []
        for i in range(self.e_shnum):
            off = self.e_shoff + i * self.e_shentsize
            sh = struct.unpack_from("<IIIIIIIIII", d, off)
            shdrs.append({
                "name_off": sh[0], "type": sh[1], "flags": sh[2], "addr": sh[3],
                "offset": sh[4], "size": sh[5], "link": sh[6], "info": sh[7],
                "addralign": sh[8], "entsize": sh[9],
            })
        shstr = shdrs[self.e_shstrndx]
        shstr_data = d[shstr["offset"]:shstr["offset"] + shstr["size"]]

        def cstr(buf: bytes, off: int) -> str:
            if off < 0 or off >= len(buf):
                return ""
            end = buf.find(b"\0", off)
            if end < 0:
                end = len(buf)
            return buf[off:end].decode("utf-8", "replace")

        self.sections = {}
        for sh in shdrs:
            sh["name"] = cstr(shstr_data, sh["name_off"])
            self.sections[sh["name"]] = sh

        dynsym = self.sections.get(".dynsym")
        dynstr = self.sections.get(".dynstr")
        if not dynsym or not dynstr:
            raise ValueError("missing .dynsym/.dynstr")
        self.symbols = []
        self.sym_names = []
        dstr = d[dynstr["offset"]:dynstr["offset"] + dynstr["size"]]
        ent = dynsym["entsize"] or 16
        for off in range(dynsym["offset"], dynsym["offset"] + dynsym["size"], ent):
            st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from("<IIIBBH", d, off)
            self.symbols.append({
                "name_off": st_name, "value": st_value, "size": st_size,
                "info": st_info, "other": st_other, "shndx": st_shndx,
                "type": st_info & 0xF, "bind": st_info >> 4,
            })
            self.sym_names.append(cstr(dstr, st_name))

        self.rel_dyn = self._read_rel(".rel.dyn")
        self.rel_plt = self._read_rel(".rel.plt")
        self.dynamic = self._read_dynamic()

    def _read_rel(self, name: str):
        sec = self.sections.get(name)
        if not sec:
            return {}
        d = self.data
        out = {}
        for off in range(sec["offset"], sec["offset"] + sec["size"], 8):
            r_offset, r_info = struct.unpack_from("<II", d, off)
            out.setdefault(r_offset, []).append({
                "table_offset": off,
                "r_info_offset": off + 4,
                "r_offset": r_offset,
                "r_info": r_info,
                "symbol": r_info >> 8,
                "type": r_info & 0xFF,
            })
        return out

    def sym(self, idx: int) -> str:
        return self.sym_names[idx] if 0 <= idx < len(self.sym_names) else "?"

    def _read_dynamic(self):
        sec = self.sections.get(".dynamic")
        if not sec:
            return []
        d = self.data
        out = []
        for off in range(sec["offset"], sec["offset"] + sec["size"], 8):
            tag, val = struct.unpack_from("<II", d, off)
            if tag == 0:
                break
            out.append((tag, val))
        return out

    def v2o(self, va: int):
        for s in self.segments:
            if s["vaddr"] <= va < s["vaddr"] + s["filesz"]:
                return s["offset"] + (va - s["vaddr"])
        return None

    def read_u32_va(self, va: int):
        o = self.v2o(va)
        if o is None or o + 4 > len(self.data):
            return None
        return struct.unpack_from("<I", self.data, o)[0]

    def rel_at(self, va: int):
        return self.rel_dyn.get(va)

    def needed(self):
        sec = self.sections.get(".dynamic")
        dynstr = self.sections.get(".dynstr")
        if not sec or not dynstr:
            return []
        dstr = self.data[dynstr["offset"]:dynstr["offset"] + dynstr["size"]]
        out = []
        for tag, val in self.dynamic:
            if tag == 1:
                end = dstr.find(b"\0", val)
                out.append(dstr[val:end].decode("utf-8", "replace"))
        return out

    def exported_names(self):
        return {self.sym_names[i] for i, s in enumerate(self.symbols)
                if s["bind"] != 0 and s["shndx"] != 0 and s["name_off"] != 0}
