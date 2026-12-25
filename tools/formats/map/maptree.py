"""assets/map/: all files of the maps, written from the ROM, and the bytes for the build from them (docs/formats/map.md).

    maps/1F3.txt                a map: its record, ways out, floors, objects, masks, changes
    graphics.txt                the graphics sets: which blocks belong together
    sets/017/layers.tmx         the three layers of a set, for Tiled; layer1.png to layer3.png are its tilesets
    sets/017/ground.tmx         its ground, for Tiled; the kinds of ground are ground0.txt and ground1.txt; picture.png lies behind it
    metatiles/, tiles/          the blocks these are made of
    colours.txt ...             tables that maps share
    seen.txt                    what each block was when the files were written: tells an edited copy of a shared block from the others

A picture for Tiled is only looked at: `refresh` draws them again from the other files, and writes a changed shared block into all its files.
"""
import hashlib
import os
import shutil
from concurrent.futures import ProcessPoolExecutor

import mapblocks as B
import maplayout as L
import mappng as G
import maprecords as R
import maptext as T
import maptiled as D
import mapviews as V

JOBS = min(4, os.cpu_count() or 1)
ERRORS = (T.TextError, B.BlockError, D.TiledError, G.PngError)


def path(top, *names):
    return os.path.join(top, *names)


def set_dir(top, n):
    return path(top, "sets", "%03d" % n)


def digest(data):
    return hashlib.sha1(data).hexdigest()[:16]


# ---- tiles as PNG -------------------------------------------------------------------------------------------------------------------------------
def tile_uses(all_sets, blocks, moving, maps):
    """{block of tiles: (colours, [row of the palette for each tile])}: as the first set that has the block shows them"""
    out = {}
    for s in all_sets:
        rows = {}
        for k in (0, 1, 2):
            for q in B.metatiles(blocks[s.metatiles[k]]):
                for w in q:
                    n = (w & 0x3FF) + (0x1000 if k == 2 else 0)
                    if n not in rows:
                        rows[n] = w >> 10 & 7
        for (first, _size), name in zip(B.SLOTS, s.tiles):
            if name and name not in out:
                out[name] = (s.colours, [rows.get(first - 0x100 + i, 0) for i in range(len(blocks[name]) // 32)])
        if s.tiles3 and s.tiles3 not in out:
            out[s.tiles3] = (s.colours, [rows.get(0x1000 + i, 0) for i in range(len(blocks[s.tiles3]) // 16)])
    for pair, colours in zip(moving, maps):
        for name in pair:
            if name and name not in out:
                out[name] = (colours, [1] * (len(blocks[name]) // 32))
    return out


def tile_sheet(data, bits, rows):
    size = 8 * bits
    px = [B.pixels(data[i:i + size]).translate((V._ROWS if bits == 4 else V._ROWS3)[r]) for i, r in zip(range(0, len(data), size), rows)]
    px += [bytes(64)] * (-len(px) % 16)
    return [b"".join(t[y:y + 8] for t in px[i:i + 16]) for i in range(0, len(px), 16) for y in range(0, 64, 8)]


def read_tiles(file, bits):
    """The bytes of a block of tiles. A tile keeps to one row of colours; which one does not matter: the metatiles say it"""
    width, rows = G.read(file)
    count = len(rows) // 8 * 16
    if width != 128 or len(rows) % 8 or not 0 < count <= 256:
        raise B.BlockError("%s: the picture is 128 pixels wide and at most 128 high, in steps of 8, not %d x %d" % (file, width, len(rows)))
    each, low, out, done = 1 << bits, (1 << bits) - 1, bytearray(), {}
    mask = bytes(v & low for v in range(256))
    for i in range(count):
        x, y = i % 16 * 8, i // 16 * 8
        px = b"".join(rows[y + r][x:x + 8] for r in range(8))
        tile = done.get(px)
        if tile is None:
            if len({v // each for v in px if v}) > 1 or max(px) >= 8 * each:
                raise B.BlockError("%s: the tile at column %d, row %d mixes rows of the palette; a tile has the %d colours of one row" % (file, i % 16, i // 16, each))
            tile = done[px] = B.planes(px.translate(mask), 8 * bits)
        out += tile
    return bytes(out)


# ---- writing ------------------------------------------------------------------------------------------------------------------------------------
def _users(all_sets):
    out = {}
    for n, s in enumerate(all_sets):
        for name in s.tilemaps + [s.cells]:
            out.setdefault(name, []).append(n)
    return {k: sorted(set(v)) for k, v in out.items()}


def _write_sets(job):
    top, numbers, all_sets, blocks, colours, row0, by_set, only_files = job
    users = _users(all_sets)
    for n in numbers:
        s, there = all_sets[n], set_dir(top, n)
        os.makedirs(there, exist_ok=True)
        layers = [B.numbers(blocks[s.tilemaps[k]], "tilemap" if k < 2 else "tilemap3") for k in range(3)]
        T.write(path(there, "layers.tmx"), D.layers_file(n, s, layers, by_set.get(n, []), users))
        T.write(path(there, "ground.tmx"), D.ground_file(n, s, B.numbers(blocks[s.cells], "cells"), users))
        if only_files:
            continue
        video, palette = B.vram(s, blocks), V.palette(colours, row0, s.colours)
        pictures = [V.metatile_pictures(B.metatiles(blocks[s.metatiles[k]]), video, k == 2) for k in range(3)]
        for k in range(3):
            G.write(path(there, "layer%d.png" % (k + 1)), 256, V.sheet(pictures[k], (512, 512, 256)[k]), palette, {0})
        G.write(path(there, "picture.png"), 16 * s.width, V.whole_picture(s, layers[:2], pictures), palette)


def _deal(job, numbers, *rest):
    parts = [numbers[i::JOBS] for i in range(JOBS)]
    if JOBS < 2 or len(numbers) < 8:
        job[0]((job[1], numbers) + rest)
        return
    with ProcessPoolExecutor(JOBS) as pool:
        list(pool.map(job[0], [(job[1], p) + rest for p in parts]))


def write_tree(top, texts, tables, blocks, only_files=False):
    """texts: {path: rows}; tables: {range: bytes}; blocks: {name: bytes}. only_files: without the pictures that nothing reads"""
    os.makedirs(path(top, "maps"), exist_ok=True)
    for name, rows in texts.items():
        T.write(path(top, *name.split("/")), rows)
    for name in ("tiles", "metatiles", "sets"):
        os.makedirs(path(top, name), exist_ok=True)
    data = tables["GraphicsSets"]
    all_sets = [B.Set(data[15 * i:15 * i + 15]) for i in range(L.SETS)]
    records = tables["Records"]
    by_set, first = {}, {}
    for m in range(L.MAPS):
        n = (records[18 * m] | records[18 * m + 1] << 8) & 0x1FF
        by_set.setdefault(n, []).append(m)
        first.setdefault(records[18 * m + 15], all_sets[n].colours)
    moving = B.sources(tables["MovingTiles"])
    uses = tile_uses(all_sets, blocks, moving, [first.get(i + 1, 0) for i in range(len(moving))])
    kinds = B.owned(L.rom())
    for name, block in blocks.items():
        if kinds[name] == "metatiles" and texts:
            T.write(path(top, "metatiles", name + ".txt"), B.metatile_rows(name, block))
        elif kinds[name] in ("tiles", "tiles3"):
            colours, rows = uses.get(name, (0, [0] * 4096))
            bits = 2 if kinds[name] == "tiles3" else 4
            G.write(path(top, "tiles", name + ".png"), 128, tile_sheet(block, bits, rows), V.palette(tables["Colours"], tables["ColourRow0"], colours))
    G.write(path(top, "masks.png"), 256, V.mask_rows(tables["MaskPictures"]), [(255, 255, 255), (0, 0, 0)])
    if not only_files:
        for g in (0, 1):
            width, high, rows = V.ground_picture(tables["Ground%d" % g], tables["CellQuarters"])
            G.write(path(top, "ground%d.png" % g), width, rows, V.GROUND_COLOURS, {0})
            T.write(path(top, "ground%d.tsx" % g), D.ground_tileset(g, width, high, len(rows), [R.ground_text(tables["Ground%d" % g][6 * i:6 * i + 6])[7:] for i in range(L.GROUND)]))
    _deal((_write_sets, top), list(range(L.SETS)), all_sets, blocks, tables["Colours"], tables["ColourRow0"], by_set, only_files)
    T.write(path(top, "seen.txt"), ["# Written by cli.py: what the shared blocks were when these files were made."] + ["%s %s" % (n, digest(blocks[n])) for n in sorted(blocks)])


def extract(top, only_files=False):
    rom = L.rom()
    kinds = B.owned(rom)
    write_tree(top, R.decode(rom), {n: L.original(rom, n) for n in L.RANGES}, B.originals(rom, kinds), only_files)


# ---- reading ------------------------------------------------------------------------------------------------------------------------------------
def _seen(top):
    try:
        with open(path(top, "seen.txt"), encoding="utf-8") as f:
            return dict(line.split() for line in f if line.strip() and line[0] != "#")
    except (OSError, ValueError):
        return {}


def _read_sets(top, all_sets, strict):
    """[(name of a block, bytes, file)]"""
    out = []
    for n, s in enumerate(all_sets):
        file = path(set_dir(top, n), "layers.tmx")
        for k, (name, values) in enumerate(D.read_layers(file, s, strict)):
            out.append((name, B.number_bytes(values, "tilemap" if k < 2 else "tilemap3"), file))
        file = path(set_dir(top, n), "ground.tmx")
        name, values = D.read_ground(file, s, strict)
        out.append((name, B.number_bytes(values, "cells"), file))
    return out


def read_blocks(top, graphics=None, strict=True):
    """({name: bytes} of all blocks with files here, [notes]). Files that show the same block may differ in one way only: one that was edited
    counts, one that is as it was written does not. strict: each file must show the blocks that graphics.txt names."""
    rom = L.rom()
    data = graphics or b"".join(R.read_graphics(top))
    all_sets = [B.Set(data[15 * i:15 * i + 15]) for i in range(L.SETS)]
    kinds, seen, notes = B.owned(rom), _seen(top), []
    for n, s in enumerate(all_sets):
        if s.shape > 2:
            raise B.BlockError("%s: set %d: the shape is tall, square or wide" % (path(top, "graphics.txt"), n))
        for name, what in s.blocks():
            if kinds.get(name) != what:
                raise B.BlockError("%s: set %d: %s has no file here for that use; the blocks that a set of the game uses have one" % (path(top, "graphics.txt"), n, name))
    found = {}
    for name, block, file in _read_sets(top, all_sets, strict):
        found.setdefault(name, {}).setdefault(block, []).append(file)
    out = {}
    for name, versions in found.items():
        new = {b: files for b, files in versions.items() if digest(b) != seen.get(name)}
        if len(new) > 1:
            raise B.BlockError("%s is one block, but these files show it in different ways: %s. Edit one of them and run `cli.py refresh`" % (
                name, "; ".join(f[0] for f in new.values())))
        if new and len(versions) > 1:
            notes.append("%s: edited in %s; %d other file(s) still show it as it was (`cli.py refresh` writes them again)" % (
                name, next(iter(new.values()))[0], sum(len(f) for b, f in versions.items() if b not in new)))
        out[name] = next(iter(new or versions))
    originals = None
    for name, what in kinds.items():
        if what == "metatiles":
            out[name] = B.read_metatiles(path(top, "metatiles", name + ".txt"))
        elif what in ("tiles", "tiles3"):
            bits = 2 if what == "tiles3" else 4
            out[name] = read_tiles(path(top, "tiles", name + ".png"), bits)
        elif name not in out:           # no set shows it any more
            originals = originals or B.originals(rom, [n for n in kinds if n not in found and kinds[n] in ("tilemap", "tilemap3", "cells")])
            out[name] = originals[name]
    return out, notes


def read_tables(top):
    out = R.encode(top)
    width, rows = G.read(path(top, "masks.png"))
    out["MaskPictures"] = V.mask_bytes(width, rows, path(top, "masks.png"))
    return out


def refresh(top):
    """Draw everything again from the files that are edited, with all copies of a shared block alike."""
    tables = read_tables(top)
    blocks, notes = read_blocks(top, tables["GraphicsSets"], strict=False)
    write_tree(top, {}, tables, blocks)
    return notes


def build(top, out):
    """A file for each range of the manifest"""
    tables = read_tables(top)
    os.makedirs(out, exist_ok=True)
    for name in L.RANGES:
        with open(path(out, name + ".bin"), "wb") as f:
            f.write(tables[name])
    return []


def verify(where):
    """Write all files that are read, build from them, compare with the ROM. -> [differences]"""
    top = path(where, "verify", "map")
    shutil.rmtree(path(where, "verify"), ignore_errors=True)
    extract(top, only_files=True)
    rom = L.rom()
    tables = read_tables(top)
    blocks, notes = read_blocks(top, tables["GraphicsSets"])
    bad = [n for n in L.RANGES if tables[n] != L.original(rom, n)]
    was = B.originals(rom, blocks)
    return bad + [n for n in sorted(blocks) if blocks[n] != was[n]] + notes, len(blocks), sum(map(len, blocks.values()))
