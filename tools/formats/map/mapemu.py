"""The maps in the running game against the files.

    python tools/formats/map/mapemu.py load [--assets assets/map]
        the game loads its 512 maps one after the other (a copy of the ROM whose loader begins again with the next number); behind each of them the
        video memory, the colours and the tables in RAM are compared with what the files say

What is compared for a map: the tiles in VRAM of all blocks of its set, bytes; the three tile maps in VRAM, all places in the picture and where the camera
is; the 112 colours of its set and row 0; the tile maps, metatiles and cells in work RAM, with the changes whose state the scripts have set. Work RAM
also has the kinds of ground, spread by the SA-1 (`spread` below does the same from the files).
"""
import argparse
import collections
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (ROOT, os.path.join(ROOT, "tools"), os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import mapblocks as B           # noqa: E402
import maplayout as L           # noqa: E402
import maprecords as R          # noqa: E402
import maptree as M             # noqa: E402
import packing_emu              # noqa: E402
from snesdis import profile     # noqa: E402

# (memory, first byte, bytes) that the script writes out for each map
PARTS = (("snesVideoRam", 0, 0xC000), ("snesWorkRam", 0x340, 0x20), ("snesWorkRam", 0x2000, 0x200), ("snesWorkRam", 0x10000, 0x7400), ("snesWorkRam", 0x18000, 0x3000),
         ("snesWorkRam", 0x1B000, 0x2122), ("sa1InternalRam", 0, 0x200),
         ("snesSaveRam", 0x2180, 0xD0), ("snesSaveRam", 0x3DA0, 0x50), ("snesWorkRam", 0x3800, 0x800))
SIZE = 4 + sum(p[2] for p in PARTS)
LUA = """
local out = assert(io.open(OUT_PATH, "wb"))
emu.addMemoryCallback(function()
  local n = emu.read(0x30, emu.memType.sa1InternalRam) | emu.read(0x31, emu.memType.sa1InternalRam) << 8
  local count = emu.read(0x702, emu.memType.sa1InternalRam) | emu.read(0x703, emu.memType.sa1InternalRam) << 8
  if n ~= FIRST + count - 1 then return end         -- a map of the game itself, before the first one asked for
  out:write(string.pack("<I4", n))
  for _, p in ipairs(PARTS) do
    local mem, first, size, t = emu.memType[p[1]], p[2], p[3], {}
    for i = 0, size - 1 do t[#t + 1] = string.char(emu.read(first + i, mem)) end
    out:write(table.concat(t))
  end
end, emu.callbackType.exec, PLACE, PLACE, emu.cpuType.snes, emu.memType.snesMemory)
emu.addEventCallback(function() out:close() end, emu.eventType.scriptEnded)
"""


# C0:02F9, three instructions in front of the place that packing_emu.py goes to: as at the start of a game the SA-1 makes the lists of the objects and of the
# changes again (command 8). They stand where the blocks are unpacked, so a second map without this reads its changes from what is left of the first.
GAME_START = 0xC002F9


def spread(data):
    """The 12 bytes of each kind of ground, as Map_SpreadGround makes them from the 6 of the file"""
    out = bytearray()
    for i in range(len(data) // 6):
        r = data[6 * i:6 * i + 6]
        flags, flags2 = r[3] >> 3 & 2 | r[3] >> 6 & 1, r[3] >> 4 & 2 | (~r[5] >> 2 & 1)
        if r[0] & 0x80:
            flags |= 0xE8
        lower, gap, thick = (r[0] & 15) * 2, (r[1] & 15) * 2, (r[2] & 15) * 2
        under, upper = lower + gap, lower + gap + thick
        flags |= 0x88 if thick else 0x08 if gap else 0
        if r[5] & 0xE0:
            flags2 |= (r[5] & 0xE0) >> 1 | (8 if i == 0x9C and r[3] & 0x80 else 0)
        flags2 |= (r[5] & 8) << 4
        water = 0
        if r[4] & 0x80:
            water, flags2 = lower + (r[4] & 15) * 2, flags2 | 4
        flags |= (r[4] & 0x10) >> 2
        shape = [0, 0, 15]                                      # slope, conveyor, quarters
        own, some = r[3] & 15, 0
        if own != 15:
            shape[2], some = own, 1
        if r[0] & 0x30:
            shape[1], some = r[0] & 0x30 | r[1] >> 4 & 7 | 0x80, 1
        elif r[1] & 0xF0:
            shape[2], some = shape[2] | r[1] & 0xF0, 3
        if r[2] & 0x80:
            half = r[4] & (8 if r[3] & 0x80 else 0x20)
            shape[0], some = r[2] >> 4 & 7 | 0x80 | ((0x20 if r[0] & 0x40 else 0x40) if half else 0), 3
        if r[3] & 0x80:
            if r[0] & 0x40:
                upper, flags = upper + 1, flags | 0x80
            flags |= 0x20 if some else 0
            flags |= 0x80 if some == 3 else 0
        else:
            lower += r[0] >> 6 & 1
            flags |= 0x10 if some else 0
        plain = [0, 0, 15]
        a, b = (plain, shape) if r[3] & 0x80 else (shape, plain)
        if lower == under and flags & 0x90 == 0x80 and not (flags & 0x20 and b[2] != 15):
            under = lower = 0
        out += bytes([flags & 0xFF, flags2 & 0xFF, under, water, lower, *a, upper, *b])
    return bytes(out)


def play(job):
    """Load the maps from `first` on. -> (home, how many were begun)"""
    from snesdis.emu import inputs as inp, mesen
    path, home, inputs = job
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(home)
    m = mesen.Mesen(home)
    m.load(path)
    parts = "{%s}" % ", ".join('{"%s", %d, %d}' % p for p in PARTS)
    sid = m.load_script("maps", "OUT_PATH = %r\nFIRST = %d\nPLACE = %d\nPARTS = %s\n%s" % (os.path.join(home, "maps.bin").replace("\\", "/"), int(os.path.basename(home)[3:6]), packing_emu.MAP_LOADED, parts, LUA))
    source = inp.InputSource.from_file(inputs)
    ctx = type("Ctx", (), {})()
    ctx.m, ctx.frame, ctx.rom = m, 0, path
    at = [0, 0]

    def on_frame(m, frame):
        ctx.frame = frame
        m.set_input(inp.mask_to_names(source.next(ctx)[0] or 0))
        shared = m.view(27)
        count = shared[0x702] | shared[0x703] << 8
        if count == at[0] + 1:
            at[:] = count, frame
        return count == at[0] and bool(shared[0x700] and shared[0x701]) or (at[0] and frame > at[1] + packing_emu.STUCK)
    on_frame(m, 0)
    m.run(on_frame, 60000, timeout=900)
    done = m.view(27)[0x700] == 1
    log = [x for x in m.script_log(sid).splitlines() if x.strip() and not x.startswith(("Loading script", "Registered", "Script loaded"))]
    m.remove_script(sid)
    m.close()
    return at[0], done, log


class Files:
    """What a tree of files says a map looks like in memory"""

    def __init__(self, top):
        self.tables = M.read_tables(top)
        self.blocks, _notes = M.read_blocks(top)
        data = self.tables["GraphicsSets"]
        self.sets = [B.Set(data[15 * i:15 * i + 15]) for i in range(L.SETS)]
        self.ground = [spread(self.tables["Ground%d" % g]) for g in (0, 1)]
        self.words = {}
        self.kept = {}                      # the number of the first change of each map that the game keeps the state of
        for name in ("TileChanges", "CellChanges"):
            total, first = 0, []
            for n in range(L.MAPS):
                first.append(total)
                total += sum(c.kept for c in self.changes(name, n))
            self.kept[name] = first

    def changes(self, name, n):
        """The changes in the list of a map: x, y, kept, width, height and layers {number or "cells": the numbers they put there}"""
        data, base = self.tables[name], L.bank_offset(name)
        at, end = ((data[2 * n + i] | data[2 * n + i + 1] << 8) - base for i in (0, 2))
        out = []
        while n < L.MAPS - 1 and at < end:
            c, at = (R.tile_change if name == "TileChanges" else R.cell_change)(data, at)
            out.append(c)
        return out

    def first_pictures(self, number):
        """[(first byte in the tiles, bytes)] of a list of moving tiles, as Map_SendMovingTiles sends them when a map is loaded"""
        if not number:
            return []
        data, base = self.tables["MovingTiles"], L.bank_offset("MovingTiles")
        at, end = ((data[2 * number + i] | data[2 * number + i + 1] << 8) - base for i in (-2, 0))
        blocks, out = B.sources(data)[number - 1], []
        for a in range(at + 1, end, 5):
            r = data[a:a + 5]
            count, picture, third = (r[3] & 0x7F) + 1, r[4] & 0x3F if r[3] & 0x80 else 0, r[4] >> 7
            size, block = (16, blocks[1]) if third else (32, blocks[0])
            start = (r[0] + picture * count) * size
            target = (r[1] | (r[2] & 3) << 8) * size + (0 if third else 0x2000)
            out.append((target, self.blocks[block][start:start + count * size]))
        return out

    def of(self, n):
        r = self.tables["Records"][18 * n:18 * n + 18]
        return r, self.sets[(r[0] | r[1] << 8) & 0x1FF]

    def expanded(self, name, layer3):
        """The metatiles as in RAM: four words each"""
        k = (name, layer3)
        if k not in self.words:
            add = 0 if layer3 else 0x100
            self.words[k] = [tuple(w + add & 0xFFFF for w in q) for q in B.metatiles(self.blocks[name])]
        return self.words[k]


def signed7(v):
    return (v & 0x7F) - (v << 1 & 0x80)


def changed(files, n, states):
    """Tile maps and cells of a map as (three lists of numbers, list of words), with the changes whose bit is set in the RAM of the game"""
    _record, s = files.of(n)
    maps = [list(B.numbers(files.blocks[s.tilemaps[k]], "tilemap3" if k == 2 else "tilemap")) for k in range(3)]
    data = files.blocks[s.cells]
    cells = [data[i] | data[i + 1] << 8 for i in range(0, len(data) - 1, 2)]
    for name, first in (("TileChanges", 0), ("CellChanges", 0x10)):
        number, data = files.kept[name][n], files.tables[name]
        for change in files.changes(name, n):
            if not change.kept:
                continue
            on = states[first + (number >> 3)] >> (number & 7) & 1
            number += 1
            if not on:
                continue
            for (k, version), numbers in change.layers.items():
                if (k, 1) in change.layers and not version:             # of two versions the second is that of a state that is set
                    continue
                target, step = (cells, None) if k == "cells" else (maps[k], s.width)
                for i, v in enumerate(numbers):
                    x, y = i % change.width, i // change.width
                    at = B.cell_index(s, change.x, change.y) + (s.width // 2 + 1) * x + s.width // 2 * y if step is None else (change.y + y) * step + change.x + x
                    if at < len(target):
                        target[at] = v
    return maps, cells


def screen(r, k):
    """(left, top, right, bottom, kind) of layer k + 1, from the record of the map"""
    x, y = (0, 0) if not k else (signed7(r[4 + 2 * k]), signed7(r[5 + 2 * k]))
    kind = (r[10] & 7, r[10] >> 3 & 7, r[10] >> 6 | r[9] >> 5 & 4)[k]
    return (r[2] & 0x7F) + x, (r[3] & 0x7F) + y, (r[4] & 0x7F) + 1 + x, (r[5] & 0x7F) + 1 + y, kind


def compare(files, n, got):
    """Counter of (what, "same" or "different") for one map"""
    out, at, part = collections.Counter(), 0, []
    for _mem, _first, size in PARTS:
        part.append(got[at:at + size])
        at += size
    video, shadow, colours, tables, ground, cells, shared, place, states, firsts = part
    record, s = files.of(n)

    def count(what, want, have):
        out[what, "same"] += sum(map(int.__eq__, want, have))
        out[what, "different"] += sum(map(int.__ne__, want, have))
    # tiles, with the first picture of those that move
    screens = files.tables["Screens"][3 * (record[14] & 15):][:2]
    on = screens[0] | screens[1]
    out["layers that are on", "same" if on == shared[0x11E] else "different"] += 1
    first, want = B.FIRST * 2, {}
    for (tile, size), name in zip(B.SLOTS, s.tiles):
        if name:
            want.update(enumerate(files.blocks[name][:size], first + 32 * tile))
    if s.tiles3 and on & 4:
        want.update(enumerate(files.blocks[s.tiles3][:0x800], first))
    for target, data in files.first_pictures(record[15]):
        want.update((first + target + i, v) for i, v in enumerate(data) if first + target + i in want)
    count("tiles", list(want.values()), [video[i] for i in want])
    # colours: 0, then the rows 1 to 7, then row 0
    c = files.tables["Colours"][0xD4 * s.colours:0xD4 * (s.colours + 1)]
    count("colours", c[:2] + files.tables["ColourRow0"], colours[:32])
    for r in range(7):
        count("colours", c[2 + 30 * r:32 + 30 * r], colours[32 * r + 34:32 * r + 64])
    for at, name in ((0, "TileChanges"), (0x400, "CellChanges")):
        count("numbers of the changes", b"".join(v.to_bytes(2, "little") for v in files.kept[name][:-1]), firsts[at:at + 0x3FE])
    # tables in RAM
    if n == L.MAPS - 2:                         # Map_StartChanges makes no number for the last map, so the one before it gets changes from what lies there
        out["maps with changes from anywhere", "same"] += 1
        return out
    maps, words = changed(files, n, states)
    for k, base in ((0, 0), (1, 0x2000), (2, 0x4000)):
        if on >> k & 1:
            want = bytes(maps[k]) if k == 2 else b"".join(v.to_bytes(2, "little") for v in maps[k])
            count("tile maps in RAM", want, tables[base:base + len(want)])
    for k, base, size in ((0, 0x5000, 0x1000), (1, 0x6000, 0x1000), (2, 0x7000, 0x400)):
        if on >> k & 1:
            quads = files.expanded(s.metatiles[k], k == 2)
            count("metatiles in RAM", b"".join(w.to_bytes(2, "little") for q in quads for w in q)[:size], tables[base:base + size])
    count("ground in RAM", b"".join(v.to_bytes(2, "little") for v in words), cells)
    count("kinds of ground in RAM", files.ground[s.ground], ground)
    # tile maps in VRAM: 16 x 14 metatiles from the place of the camera, or the whole screens of a layer that stays in VRAM
    for k in range(3):
        if not on >> k & 1:
            continue
        sc = shadow[2 + k]
        quads = files.expanded(s.metatiles[k], k == 2)
        left, top, right, bottom, kind = screen(record, k)
        x0, y0, z0 = (place[0x60 * k + i] | place[0x60 * k + i + 1] << 8 for i in (0, 2, 4))
        x0, y0 = x0 >> 8, (y0 - z0 & 0xFFFF) >> 8
        x0, y0 = x0 - (x0 << 1 & 256), y0 - (y0 << 1 & 256)
        wide, high = 32 << (sc & 1), 32 << (sc >> 1 & 1)
        rows, columns = 14, 16
        if kind & 4:
            x0, y0 = (0, 0) if k else (left, top)               # the layers 2 and 3 from the first metatile of their tile map
            rows, columns = 16 << (kind >> 1 & 1), 16 << (kind & 1)
        for row in range(rows):
            for column in range(columns):
                x, y = x0 + column, y0 + row
                if not kind & 4:
                    if kind & 1:
                        x = (x - left) % (right - left) + left
                    if kind & 2:
                        y = (y - top) % (bottom - top) + top
                    m = maps[k][y * s.width + x] if left <= x < right and top <= y < bottom else 0
                elif y * s.width + x < len(maps[k]):
                    m = maps[k][y * s.width + x]
                else:
                    out["places behind the end of the tile map", "same"] += 1
                    continue
                for quarter in range(4):
                    vx, vy = 2 * column + (quarter & 1), 2 * row + (quarter >> 1)
                    word = ((sc >> 2) << 10) + (vy >> 5) * (0x800 if wide == 64 else 0x400) + (vx >> 5) * 0x400 + (vy & 31) * 32 + (vx & 31)
                    have = video[2 * word] | video[2 * word + 1] << 8
                    if m >= len(quads):
                        out["metatiles behind the end of the block", "same"] += 1       # the game shows what is left in RAM there
                        continue
                    out["layer %d in VRAM" % (k + 1), "same" if quads[m][quarter] == have else "different"] += 1
    return out


def report_part(job):
    """{map: Counter} of one run; it is in a directory runFIRST-END"""
    home, assets = job
    files, seen = Files(assets), {}
    with open(os.path.join(home, "maps.bin"), "rb") as f:
        while len(data := f.read(SIZE)) == SIZE:
            n = int.from_bytes(data[:4], "little")
            seen[n] = data[4:]
    return {n: compare(files, n, data) for n, data in seen.items()}


def load(args):
    where = os.path.join(ROOT, args.out)
    with ProcessPoolExecutor(M.JOBS, max_tasks_per_child=1) as pool:
        if not args.again:
            packing_emu.MAP_LOAD = GAME_START
            rom, inputs, each = profile.current().read_rom(), os.path.join(ROOT, "inputs/power_on.inp"), L.MAPS // M.JOBS
            shutil.rmtree(where, ignore_errors=True)
            os.makedirs(where)

            def start(first, end):
                path = os.path.join(where, "maps%03d.sfc" % first)
                with open(path, "wb") as f:
                    f.write(packing_emu.maps_rom(rom, first, end - first))
                return first, end, pool.submit(play, (path, os.path.join(where, "run%03d-%03d" % (first, end)), inputs))
            todo = [start(k * each, (k + 1) * each if k < M.JOBS - 1 else L.MAPS) for k in range(M.JOBS)]
            while todo:
                first, end, part = todo.pop(0)
                count, done, log = part.result()
                if log:
                    print("\n".join(log[:10]))
                if not done and first + count < end:            # a map that the loader does not come to the end of: go on behind it
                    todo.append(start(first + count, end))
        seen = {}
        homes = [os.path.join(where, x) for x in sorted(os.listdir(where)) if x.startswith("run")]
        for part in pool.map(report_part, [(h, args.assets) for h in homes]):
            seen.update(part)
    total, bad = collections.Counter(), collections.defaultdict(list)
    for n, c in sorted(seen.items()):
        total.update(c)
        for (what, how), number in c.items():
            if how == "different" and number:
                bad[what].append("%03X (%d)" % (n, number))
    for what in sorted({w for w, _h in total}):
        print("%-26s %9d same, %6d different%s" % (what, total[what, "same"], total[what, "different"], ": " + ", ".join(bad[what][:40]) if bad[what] else ""))
    print("mapemu load: %d maps loaded and compared, %d with a difference; not loaded: %s" % (
        len(seen), len({x[:3] for v in bad.values() for x in v}), ", ".join("%03X" % n for n in range(L.MAPS) if n not in seen) or "none"))
    return int(not seen or bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("load",))
    ap.add_argument("--assets", default=L.assets_dir())
    ap.add_argument("--out", default="build/map-emu")
    ap.add_argument("--again", action="store_true", help="compare the memory kept by the last run; do not play")
    a = ap.parse_args()
    return load(a)


if __name__ == "__main__":
    sys.exit(main())
