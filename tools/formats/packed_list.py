"""The packed blocks: their tables, their numbers, who loads them and what they hold (docs/formats/packing.md).

    python tools/formats/packed_list.py list            every block: name, address, length, unpacked length, table and number, contents, users
    python tools/formats/packed_list.py runs            the runs of tables, with the number of blocks and what the loaders do with them
    python tools/formats/packed_list.py unnamed         the blocks that no record and no loader names
    python tools/formats/packed_list.py banks           each bank: bytes of packed blocks, of tables, and the bytes behind the last block
    python tools/formats/packed_list.py search          read the ROM for a block that no table names
"""
import bisect
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import packing as P                             # noqa: E402
from snesdis import profile                     # noqa: E402
from snesdis.c816 import fa, to_off             # noqa: E402

TILES, MAP, COLOURS, OTHER = "tiles", "tile map", "palettes", "other"


class Table:
    """A table of words at the start of a run of blocks. base: what is added to a word to get the address in the bank."""

    def __init__(self, address, run, kinds=None, base=None):
        self.address, self.run, self.kinds = address, run, kinds
        self.base = address & 0xFFFF if base is None else base
        self.relative = bool(self.base)


class Run:
    """Tables whose blocks are numbered through (Packing_UnpackNumber), or one table with its own loader."""

    def __init__(self, label, first, last, text):
        self.label, self.first, self.last, self.text = label, first, last, text


RUNS = {r.label: r for r in (
    Run("Tiles", 0xCA0000, 0xD40000, "tiles of the maps and of the battle backgrounds, number from CA:0000 on"),
    Run("BattleTilemap", 0xD50000, 0xD50000, "tile maps of the battle backgrounds, number from D5:0000 on; unpacked to 7E:7000"),
    Run("MapTilemap", 0xD60000, 0xDA0000, "layers of the maps, number from D6:0000 on"),
    Run("MapCells", 0xDB0000, 0xDC0000, "for each cell of a map the number of a 12-byte record at 7F:8000, number from DB:0000 on"),
    Run("MapMetatiles", 0xFB0000, 0xFD0000, "16 x 16 tiles of the maps, number from FB:0000 on"),
    Run("Picture", 0xDA8000, 0xDA8000, "0-7: the picture behind the last star; 8-15: the two pictures of program 16; index of the table with bit 15 set"),
    Run("StarScreen", 0xE1C000, 0xE1C000, "0-7: the stars, program 13; 8-11: program 15; index of the table plus $C000"),
    Run("TitleScreen", 0xF70000, 0xF70000, "the title, program 14"),
    Run("MineCart", 0xF88000, 0xF88000, "the mine carts, programs 9 and 11; index of the table with bit 15 set"),
    Run("MenuScreen", 0xFE0000, 0xFE0000, "menus, shops, file list, world map and program 16"),
    Run("IntroScreen", 0xFF0248, 0xFF0248, "the scenes of bank C9 before and behind the title"))}

T, M, C, X = TILES, MAP, COLOURS, OTHER
# What a screen block holds: where the loader sends it (VRAM of a tile set, VRAM of a tile map, CGRAM); X is described in the document
SCREENS = {
    0xDA8000: [X, T, C, T, M, M, M, C, T, C, T, T, M, M, C, C],
    0xE1C000: [T, T, T, M, M, M, C, C, T, M, X, C],
    0xF70000: [M, T, C, M, T, M, M, C, C, T, M, M, C, X, T, T, C, X],
    0xF88000: [T, X, C, X, X, X, M, T, C, X, T, X, C, M, X],
    0xFE0000: [T, T, T, T, M, M, C, T, T, T] + [M] * 9 + [C] * 6 + [T, M, C, T, T, M, C, M, M, M, C, T, C],
    0xFF0248: [X, T, X]}
TABLES = [Table(b << 16, r.label) for r in RUNS.values() if not r.first & 0xFFFF for b in range(r.first >> 16, (r.last >> 16) + 1)]
TABLES += [Table(r.first, r.label) for r in RUNS.values() if r.first & 0xFFFF]
for _t in TABLES:
    _t.kinds = SCREENS.get(_t.address)
TABLES.sort(key=lambda t: t.address)


def move_tables(labels):
    """The tables of a build in which the data moved: the addresses from its file of labels (NAME.labels)."""
    with open(labels, encoding="utf-8") as f:
        at = {t[2]: int(t[1], 16) for t in map(str.split, f) if len(t) == 3 and t[0] == "al"}
    for t in TABLES:
        if t.relative:
            t.address = at[".Packed_%sTable" % t.run]
            t.base = t.address & 0xFFFF


RUN_KIND = {"Tiles": TILES, "BattleTilemap": MAP, "MapTilemap": MAP, "MapCells": OTHER, "MapMetatiles": MAP}


class Block:
    def __init__(self, table, index, number, address, size):
        self.table, self.index, self.number, self.address, self.size = table, index, number, address, size
        self.off, self.end = to_off(address), to_off(address) + size
        self.name = "Packed_%s%03d" % (table.run, number)
        self.kind = table.kinds[index] if table.kinds else RUN_KIND[table.run]


# Blocks in bank C1 that nothing loads: two old tables of two blocks each (tiles, tile map; the words count from the table on) and two blocks without one.
# No call of the unpacker names the bank (docs/formats/packing.md); they stay bytes of the bank.
LEFTOVERS = (0xC1D004, 0xC1D59C, 0xC1D818, 0xC1E004, 0xC1E1BC, 0xC1E342)

_CACHE = {}


def blocks(rom=None):
    """All blocks in the order of the ROM."""
    rom = rom or profile.current().read_rom()
    key = hash(rom)
    if key not in _CACHE:
        out, counted = [], {}
        for t in TABLES:
            at = to_off(t.address)
            count = int.from_bytes(rom[at:at + 2], "little") // 2
            for i in range(count):
                a = (t.address & 0xFF0000) + t.base + int.from_bytes(rom[at + 2 * i:at + 2 * i + 2], "little")
                out.append(Block(t, i, counted.get(t.run, 0) + i, a, P.unpack(rom, to_off(a))[1]))
            counted[t.run] = counted.get(t.run, 0) + count
        _CACHE[key] = sorted(out, key=lambda b: b.off)
    return _CACHE[key]


def numbered(bank, number, rom=None):
    """The block Packing_UnpackNumber takes: the numbers run on through the tables of the banks from `bank` on."""
    lst = blocks(rom)
    while True:
        mine = sorted((b for b in lst if b.table.address == bank << 16), key=lambda b: b.index)
        if not mine:
            raise P.PackError("bank $%02X has no table of blocks" % bank)
        if number < len(mine):
            return mine[number]
        number, bank = number - len(mine), bank + 1


# ---- the records that hold numbers ----------------------------------------------------------------------------------------------------------------

MAPS, SETS, ANIMATIONS, BATTLES = 0xDD0040, 0xDD2440, 0xDD9AAF, 0xF9B644
MAP_COUNT, SET_COUNT, BATTLE_COUNT = 512, 156, 64
SCREEN_LOADERS = {0xC36D4E: (0xFE0000, 0), 0xC3B5E7: (0xF88000, 0x8000), 0xC3C1A5: (0xF70000, 0), 0xC3CD0F: (0xE1C000, 0xC000), 0xC3D0FF: (0xDA8000, 0x8000)}
# Index of the table that is not a constant in front of the call, or a call through another way: (call, table, numbers)
SCREEN_CALLS = [(0xC38581, 0xFE0000, range(10, 17)), (0xC36CCF, 0xFE0000, (22, 23, 24)), (0xC3A605, 0xF88000, (4, 5)), (0xC3D3EA, 0xDA8000, (12, 13)),
                (0xC3D42E, 0xDA8000, (10, 11)), (0xC3D4AB, 0xDA8000, (14, 15)), (0xC3B697, 0xF70000, (13,)), (0xC3D16B, 0xE1C000, (10,)), (0xC3B84A, 0xF70000, (0,)), (0xC3B9B5, 0xF70000, (17,)),
                (0xC3CEE2, 0xDA8000, (0,)), (0xC0735F, 0xFF0248, (0,)), (0xC073EB, 0xFF0248, (1,)), (0xC07427, 0xFF0248, (2,)), (0xC0744B, 0xFF0248, (2,))]


def set_numbers(record):
    """Bank and number for each block of the 15 bytes of a graphics set."""
    out = [(0xCA, record[k] + 0x48, "tiles %d" % k) for k in range(5) if record[k] != 0xFF]
    if record[11] != 0xFF:
        out.append((0xCA, record[11], "tiles of layer 3"))
    out += [(0xFB, (record[5] & 0x7F) + 0x20, "metatiles 1"), (0xFB, (record[6] & 0x7F) + 0x20, "metatiles 2"), (0xFB, record[12], "metatiles 3"),
            (0xD6, record[7] + 0x40, "layer 1"), (0xD6, record[8] + 0x40, "layer 2"), (0xD6, record[13] & 0x3F, "layer 3"), (0xDB, record[9], "cells")]
    return out


def users(rom=None):
    """{address of a block: [who names it]}"""
    rom = rom or profile.current().read_rom()
    out = {b.address: [] for b in blocks(rom)}

    def word(a):
        return int.from_bytes(rom[to_off(a):to_off(a) + 2], "little")

    def add(bank, number, what):
        out[numbered(bank, number, rom).address].append(what)

    for n in range(SET_COUNT):
        at = to_off(SETS) + 15 * n
        for bank, number, what in set_numbers(rom[at:at + 15]):
            add(bank, number, "set %d %s" % (n, what))
    count = (word(ANIMATIONS) + 0xDD0000 - ANIMATIONS) // 2
    for n in range(count - 1):
        if word(ANIMATIONS + 2 * n) != word(ANIMATIONS + 2 * n + 2):
            v = rom[to_off(0xDD0000 + word(ANIMATIONS + 2 * n))]
            for nibble, base in ((v & 15, 0x38), (v >> 4, 0x28)):
                if nibble != 15:
                    add(0xCA, nibble + base, "animation %d" % n)
    for n in range(BATTLE_COUNT):
        r = rom[to_off(BATTLES) + 8 * n:to_off(BATTLES) + 8 * n + 8]
        for k in range(5):
            if r[k] != 0xFF:
                add(0xCA, r[k] + 0x48, "battle %d tiles %d" % (n, k))
        add(0xD5, r[6], "battle %d map" % n)
    for number, at in ((0x37, 0xC14717), (0x38, 0xC14717), (0x3A, 0xC14801), (0x39, 0xC14C77)):
        add(0xD5, number, fa(at))
    by = {(b.table.address, b.index): b.address for b in blocks(rom)}
    bank = rom[to_off(0xC30000):to_off(0xC30000) + 0x10000]
    for loader, (table, base) in SCREEN_LOADERS.items():            # ldx #index : ldy #target : jsr loader
        call = b"\x20" + (loader & 0xFFFF).to_bytes(2, "little")
        p = bank.find(call)
        while p >= 0:
            if bank[p - 6] == 0xA2 and bank[p - 3] == 0xA0:
                index = int.from_bytes(bank[p - 5:p - 3], "little") - base
                out[by[table, index // 2]].append(fa(0xC30000 + p))
            p = bank.find(call, p + 1)
    for at, table, numbers in SCREEN_CALLS:
        for n in numbers:
            out[by[table, n]].append(fa(at))
    return out


def map_blocks(rom=None):
    """The addresses of all blocks that loading the 512 maps can ask for: those of the graphics sets the maps name, and of the animations."""
    rom = rom or profile.current().read_rom()
    used = {int.from_bytes(rom[to_off(MAPS) + 18 * n:to_off(MAPS) + 18 * n + 2], "little") & 0x1FF for n in range(MAP_COUNT)}
    sets = {"set %d" % n for n in used if n < SET_COUNT}
    return {a for a, who in users(rom).items() if any(" ".join(w.split()[:2]) in sets or w.startswith("animation") for w in who)}


def _blocklike(places):
    """Those places where something stands that the original packer could have written: it unpacks, and packed again it is the same."""
    rom, out = profile.current().read_rom(), []
    for at in places:
        try:
            data, size = P.unpack(rom[at:(at & ~0xFFFF) + 0x10000])
        except (P.PackError, IndexError):
            continue
        # The start alone first: packing takes long, and code or tables fail at once.
        if len(data) >= 64 and P.pack(data[:1600])[:24] == rom[at:at + size][:24] and P.pack(data) == rom[at:at + size]:
            out.append((at, size, len(data)))
    return out


def main(argv=None):
    mode = (argv if argv is not None else sys.argv[1:])[:1]
    rom = profile.current().read_rom()
    lst, who = blocks(rom), users(rom)
    if mode == ["list"]:
        for b in lst:
            w = who[b.address]
            print("%-26s %s %5d %5d  table %s number %3d  %-8s  %s" % (b.name, fa(b.address), b.size, len(P.unpack(rom, b.off)[0]), fa(b.table.address), b.index, b.kind,
                                                                      ", ".join(w[:3]) + (" and %d more" % (len(w) - 3) if len(w) > 3 else "") or "-"))
    elif mode == ["runs"]:
        for r in RUNS.values():
            mine = [b for b in lst if b.table.run == r.label]
            print("%-14s %3d blocks, %6d bytes, %7d unpacked: %s" % (r.label, len(mine), sum(b.size for b in mine), sum(len(P.unpack(rom, b.off)[0]) for b in mine), r.text))
    elif mode == ["unnamed"]:
        rest = [b for b in lst if not who[b.address]]
        for b in rest:
            print("%-26s %s %5d bytes, %5d unpacked%s" % (b.name, fa(b.address), b.size, len(P.unpack(rom, b.off)[0]), "" if any(P.unpack(rom, b.off)[0]) else ", all zero"))
        for a in LEFTOVERS:
            data, size = P.unpack(rom, to_off(a))
            print("%-26s %s %5d bytes, %5d unpacked, %s" % ("(in no table that is read)", fa(a), size, len(data), "packs to the same bytes" if P.pack(data) == rom[to_off(a):to_off(a) + size] else "DIFFERENT"))
        print("%d of %d blocks are named by no record and no loader" % (len(rest), len(lst)))
    elif mode == ["banks"]:
        for bank in sorted({b.address >> 16 for b in lst}):
            mine = [b for b in lst if b.address >> 16 == bank]
            tables = [t for t in TABLES if t.address >> 16 == bank]
            print("%02X  %3d blocks, %5d bytes; tables of %d bytes; the last one ends at %04X" % (bank, len(mine), sum(b.size for b in mine),
                  2 * len(mine), (mine[-1].end & 0xFFFF) or 0x10000), "" if len(tables) == 1 else "; %d tables" % len(tables))
    elif mode == ["search"]:
        places = []
        spans = sorted([(b.off, b.end) for b in lst] + [(to_off(a), to_off(a) + P.unpack(rom, to_off(a))[1]) for a in LEFTOVERS])
        starts, ends = [a for a, _e in spans], [e for _a, e in spans]
        at = rom.find(b"\x01")
        while at >= 0:
            k = bisect.bisect_right(starts, at) - 1
            if k < 0 or at >= ends[k]:
                places.append(at)
            at = rom.find(b"\x01", at + 1)
        found = sorted(P.deal(_blocklike, places))
        for at, size, length in found:
            print("%s: %d bytes, %d unpacked" % (fa(0xC00000 + at), size, length))
        print("packed_list search: %d places with a 1 outside the blocks; %d of them unpack to 64 bytes or more and pack to the same bytes" % (len(places), len(found)))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
