"""The packed blocks of the maps: which there are, and what is in them (docs/formats/graphics.md).

    MapTilemap      numbers of metatiles: words for the layers 1 and 2, bytes for layer 3
    MapCells        numbers of ground records, words: a row of 33 cells, one of 32 between them, and so on
    MapMetatiles    16 x 16 pixels each, words of tiles: 16 metatiles in a row, all upper halves of a row in front of the lower ones
    Tiles           8 x 8 pixels, 4 bits a pixel for the layers 1 and 2, 2 bits for layer 3
"""
import re
import struct

import maplayout as L
import maptext as T
import packed_list
import packing

SIZES = ((32, 128), (64, 64), (128, 32))                # of the tile maps in metatiles, by the shape in the graphics set
# Where the blocks of a set go: tile number of the layers 1 and 2 (the metatiles count from $100), and bytes
SLOTS = ((0x100, 0x2000), (0x200, 0x1000), (0x280, 0x1000), (0x300, 0x1000), (0x380, 0x1000))
FIRST = 0x2000                                          # VRAM address of tile 0 of all layers


class BlockError(Exception):
    pass


class Set:
    """The parts of a graphics set by name"""

    def __init__(self, data):
        self.data = bytes(data)
        d = self.data
        self.tiles = [None if n == 0xFF else "Tiles%03d" % (n + 72) for n in d[:5]]
        self.tiles3 = None if d[11] == 0xFF else "Tiles%03d" % d[11]
        self.metatiles = ["MapMetatiles%03d" % ((d[5] & 127) + 32), "MapMetatiles%03d" % ((d[6] & 127) + 32), "MapMetatiles%03d" % d[12]]
        self.tilemaps = ["MapTilemap%03d" % (d[7] + 64), "MapTilemap%03d" % (d[8] + 64), "MapTilemap%03d" % (d[13] & 63)]
        self.cells = "MapCells%03d" % d[9]
        self.ground, self.colours = d[10] >> 7, d[10] & 127
        self.shape = d[13] >> 6
        self.width, self.height = SIZES[min(self.shape, 2)]

    def blocks(self):
        """[(name, what)]"""
        return ([(n, "tiles") for n in self.tiles if n] + [(self.tiles3, "tiles3")] * bool(self.tiles3) + [(n, "metatiles") for n in self.metatiles] +
                [(self.tilemaps[0], "tilemap"), (self.tilemaps[1], "tilemap"), (self.tilemaps[2], "tilemap3"), (self.cells, "cells")])


def sets(rom):
    data = L.original(rom, "GraphicsSets")
    return [Set(data[15 * n:15 * n + 15]) for n in range(L.SETS)]


def sources(moving):
    """The blocks of tiles that move, from the bytes of the range MovingTiles"""
    at = [moving[2 * i] | moving[2 * i + 1] << 8 for i in range(127)]
    out = []
    for a, b in zip(at, at[1:]):
        if a < b:
            v = moving[a - L.bank_offset("MovingTiles")]
            out.append(["Tiles%03d" % (n + first) if n != 15 else None for n, first in ((v & 15, 0x38), (v >> 4, 0x28))])
        else:
            out.append([None, None])
    return out


def owned(rom):
    """{name: what} of the blocks that are files here: all that a graphics set of the original or a list of moving tiles names"""
    out = {}
    for s in sets(rom):
        for name, what in s.blocks():
            if out.setdefault(name, what) != what:
                raise BlockError("%s is %s and %s" % (name, out[name], what))
    for pair in sources(L.original(rom, "MovingTiles")):
        for name in pair:
            if name:
                out.setdefault(name, "tiles")
    return out


def originals(rom, names):
    """{name: unpacked bytes}"""
    by = {b.name[len("Packed_"):]: b for b in packed_list.blocks(rom)}
    return {n: packing.unpack(rom, by[n].off)[0] for n in names}


# ---- metatiles as text: four tiles, each number.palette and h, v, ! ----------------------------------------------------------------------
def tile_text(w):
    return "%d.%d%s%s%s" % (w & 0x3FF, w >> 10 & 7, "h" if w & 0x4000 else "", "v" if w & 0x8000 else "", "!" if w & 0x2000 else "")


def tile_word(text, where):
    m = re.fullmatch(r"(\d+)\.([0-7])(h?)(v?)(!?)", text)
    if not m or int(m[1]) > 0x3FF:
        raise T.TextError("%s: %s is no tile: number.row, then h and v for mirrored, ! for in front" % (where, text))
    return int(m[1]) | int(m[2]) << 10 | bool(m[3]) << 14 | bool(m[4]) << 15 | bool(m[5]) << 13


def metatiles(data):
    """[(above left, above right, below left, below right)]"""
    w = struct.unpack("<%dH" % (len(data) // 2), data)
    out = []
    for row in range(0, len(w), 64):
        out += [(w[i], w[i + 1], w[i + 32], w[i + 33]) for i in range(row, row + 32, 2)]
    return out


def metatile_bytes(quads):
    w = [0] * (4 * len(quads))
    for i, q in enumerate(quads):
        at = i // 16 * 64 + i % 16 * 2
        w[at], w[at + 1], w[at + 32], w[at + 33] = q
    return struct.pack("<%dH" % len(w), *w)


def metatile_rows(name, data):
    rows = ["# %s. metatile number, then its tiles: above left, above right, below left, below right. docs/formats/graphics.md" % name]
    return rows + ["metatile %d %s" % (i, " ".join(tile_text(w) for w in q)) for i, q in enumerate(metatiles(data))]


def read_metatiles(path):
    out = []
    for line in T.lines(path):
        words = line.plain + [n for n, _v in line.parts]
        if line.word != "metatile" or len(words) != 5 or words[0] != "%d" % len(out):
            raise T.TextError("%s: `metatile %d` and four tiles belong there" % (line.where, len(out)))
        out.append(tuple(tile_word(w, line.where) for w in words[1:]))
    if len(out) not in (128, 512):
        raise T.TextError("%s: %d metatiles; a block has 128 (layer 3) or 512" % (path, len(out)))
    return metatile_bytes(out)


# ---- tiles: 64 bytes, one a pixel -----------------------------------------------------------------------------------------------------------
_SPREAD = [int.from_bytes(bytes(b >> 7 - x & 1 for x in range(8)), "little") for b in range(256)]
_CACHE = {}


def pixels(tile):
    """The 8 rows of a tile of 32 or 16 bytes, as 64 bytes"""
    out = _CACHE.get(tile)
    if out is None:
        s = _SPREAD
        if len(tile) == 32:
            rows = [s[tile[y]] | s[tile[y + 1]] << 1 | s[tile[y + 16]] << 2 | s[tile[y + 17]] << 3 for y in range(0, 16, 2)]
        else:
            rows = [s[tile[y]] | s[tile[y + 1]] << 1 for y in range(0, 16, 2)]
        out = _CACHE[tile] = b"".join(r.to_bytes(8, "little") for r in rows)
    return out


def planes(px, size):
    """The tile of 32 or 16 bytes from 64 pixels"""
    out = bytearray(size)
    for y in range(8):
        row = px[8 * y:8 * y + 8]
        for k, at in ((0, 0), (1, 1), (2, 16), (3, 17))[:size // 8]:
            b = 0
            for v in row:
                b = b << 1 | v >> k & 1
            out[at + 2 * y] = b
    return bytes(out)


def vram(s, blocks):
    """VRAM from tile 0 on, as a set fills it: 1,024 tiles of 32 bytes"""
    out = bytearray(0x8000)

    def put(at, name, size):
        if name:
            data = blocks[name][:size]
            out[at:at + len(data)] = data
    put(0, s.tiles3, 0x800)
    for (first, size), name in zip(SLOTS, s.tiles):
        put(first * 32, name, size)
    return bytes(out)


# ---- the layers and the ground --------------------------------------------------------------------------------------------------------------
def numbers(data, what):
    return list(data) if what == "tilemap3" else list(struct.unpack("<%dH" % (len(data) // 2), data))


def number_bytes(values, what):
    return bytes(values) if what == "tilemap3" else struct.pack("<%dH" % len(values), *values)


def cell_places(s):
    """[(column, row)] of the cells in the order of the block. A row has width / 2 cells, the even ones one more"""
    half = s.width // 2
    return [(x, y) for y in range(2 * s.height + 1) for x in range(half + 1 - (y & 1))]


def cell_index(s, x, y):
    """The place of a cell in the block (Map_OffsetOfCellMain)"""
    return (y >> 1) * (s.width + 1) + (y & 1) * (s.width // 2 + 1) + x
