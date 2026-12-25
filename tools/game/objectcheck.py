"""The objects of the maps in the running game against the files of the sprites and the reading of the code (docs/actors.md).

    python tools/game/objectcheck.py run [--maps 60|all|010,012] [--party 0,1,2] [--workers 4] [--out build/objectcheck] [--rom ROM]     plays the maps, headless
    python tools/game/objectcheck.py pictures [--out build/objectcheck] [--rom ROM]       each object as the tables of the ROM give it, against sprites, video memory and colours of the PPU

The start state is `party` of `python tools/emu/mkstate.py --states build/states/base`. `run` goes to a map by one of its ways in and writes down, three times on each map: the records of the
objects, the list of the sprites as the SA-1 makes it, and which object each sprite came from (the calls of Actor_Draw); then sprites, video memory and colours of the picture that shows them.
"""
import argparse
import collections
import json
import multiprocessing
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(HERE), HERE, os.path.join(os.path.dirname(HERE), "formats", "sprites")):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
import romdata                          # noqa: E402

ROOT = profile.current().root
OBJECTS, OBJECT_SIZE, OBJECT_COUNT = 0x2000, 0x60, 35                    # from 40:0000 on
LISTS = 0x3660                                                           # 5 bytes a sprite
DRAW, SHADOWS, MASKS, MAKE = "Actor_Draw", "Actor_DrawShadow", "Actor_DrawMask", "Oam_MakeList"

LUA = """
local out = assert(io.open("%s", "w"))
local every, most, map = %d, %d, %d
local frame, calls, waits, done, clock = 0, {}, 0, 0, 0
local function dump(kind, from, count)
  local t = {}
  for i = from, from + count - 1 do t[#t + 1] = string.format("%%02X", emu.read(i, kind)) end
  return table.concat(t)
end
local sa1 = "cart.coprocessor.cpu."
local iram, bwram = emu.memType.sa1InternalRam, emu.memType.snesSaveRam
for tag, a in pairs({o = %d, s = %d, m = %d}) do
  emu.addMemoryCallback(function()
    calls[#calls + 1] = string.format("%%s%%04X:%%d", tag, emu.getState()[sa1 .. "x"], emu.read(0x92, iram))
  end, emu.callbackType.exec, a, a, emu.cpuType.sa1, emu.memType.sa1Memory)
end
emu.addMemoryCallback(function()
  local lit = emu.read(0x180, iram) == 1 and (emu.read(0x30, iram) | (emu.read(0x31, iram) & 1) << 8) == map
  clock = lit and clock + 1 or 0
  if clock > 60 and clock %% every == 0 and done < most then
    out:write(string.format("list;%%d;%%d;%%s;%%s;%%s;%%s\\n", frame, emu.read(0x92, iram), table.concat(calls, " "), dump(iram, 0, 0x800), dump(bwram, 0x2000, 0xD20), dump(bwram, 0x3660, 0x3A0)))
    waits, done = 3, done + 1
  end
  calls = {}
end, emu.callbackType.exec, %d, %d, emu.cpuType.sa1, emu.memType.sa1Memory)
emu.addEventCallback(function()
  frame = frame + 1
  if waits > 0 then
    waits = waits - 1
    out:write(string.format("ppu;%%d;%%s;%%s;%%s\\n", frame, dump(emu.memType.snesSpriteRam, 0, 0x220), dump(emu.memType.snesVideoRam, 0xC000, 0x4000), dump(emu.memType.snesCgRam, 0, 0x200)))
    if waits == 2 then
      local f = assert(io.open(string.format("%s/%%d.png", done), "wb"))
      f:write(emu.takeScreenshot())
      f:close()
    end
    out:flush()
  end
end, emu.eventType.endFrame)
"""


def labels():
    """{name: address} of the module actor and system"""
    out = {}
    for module in ("actor", "system"):
        with open(os.path.join(ROOT, "db", "modules", module, "labels.txt"), encoding="utf-8") as f:
            for t in map(str.split, f):
                if len(t) >= 3 and not t[0].startswith("#") and t[1] != "local":
                    out[t[2]] = int(t[0].replace(":", ""), 16)
    return out


def play(task):
    job, out, rom = task
    from snesdis.emu import jobs, mesen
    at = labels()
    folder = os.path.join(out, job["id"])
    os.makedirs(folder, exist_ok=True)
    log = os.path.join(folder, "log.txt").replace("\\", "/")
    jobs.use_rom(rom)
    m = mesen.Mesen(os.path.join(folder, "home"))
    m.load(rom)
    script = m.load_script("objects", LUA % (log, 41, 3, int(job["action"]["warp"], 16), at[DRAW], at[SHADOWS], at[MASKS], at[MAKE], at[MAKE], folder.replace("\\", "/")))
    try:
        got = jobs.run_job(m, job, timeout=280)
        said = [t for t in m.script_log(script).split("\n") if "format" in t or "rror" in t]
        if said:
            print("%s: %s" % (job["id"], said[0]), flush=True)
    finally:
        m.close()
    return job["id"], got.get("fired"), got.get("crash")


def job_list(which, party, members, states):
    r = romdata.rom()
    ways = romdata.arrivals(r)
    maps = sorted(m for m in ways if m < 510 and romdata.objects(r, m))
    if members:                                         # only maps whose setting has room for all three (PictureSettings, bits 5 and 6)
        lists = romdata.flat(0xD48000)
        maps = [m for m in maps if r[romdata.flat(0xDDDE00) + 4 * r[lists - 0x8000 + word(r, lists + 2 * m)]] >> 5 & 3 == 3]
    if which.isdigit() and len(which) < 3:
        maps = maps[::max(len(maps) // int(which), 1)]
    elif which != "all":
        maps = [int(t, 16) for t in which.split(",")]
    out = []
    for m in maps:
        x, y, z, half, way = ways[m][0]
        out.append({"id": "%03X_%s" % (m, "".join(map(str, party))), "state": states.replace("\\", "/") + "/party.mss", "frames": 700,
                    "action": {"party": party, "warp": "%03X" % m, "at": [x, y], "z": z, "half": half, "face": way, "map event": False}})
        if members:                                     # bit 7 of MapObject::showing of the two behind the hero, which are hidden most of the time
            out[-1]["repoke"] = [["%06X" % (0x402007 + OBJECT_SIZE * n), "C0"] for n in (1, 2)]
    return out


def run(a):
    todo = job_list(a.maps, [int(n) for n in a.party.split(",")], a.members, a.states)
    os.makedirs(a.out, exist_ok=True)
    with multiprocessing.get_context("spawn").Pool(a.workers, maxtasksperchild=1) as pool:
        for name, fired, crash in pool.imap_unordered(play, [(j, a.out, a.rom) for j in todo]):
            if fired is None or crash:
                print("%s: the action did not start%s" % (name, " (crash %s)" % crash if crash else ""), flush=True)
    print("%d maps played" % len(todo))


# ------------------------------------------------------------------------------------------------ pictures

SHOWN = 256, 224
EXTRA_COLOURS = {0x5B: 0, 0x60: 0, 0x80: 0, 0xAC: 0x19}                 # Actor_FindColours: these take the row of another sprite


def word(d, at):
    return d[at] | d[at + 1] << 8


def signed(v, bits=16):
    return v - (1 << bits) if v >> bits - 1 else v


class Record:
    """One moment of a map"""
    def __init__(self, line):
        t = line.split(";")
        self.frame, self.count = int(t[1]), int(t[2])
        self.iram, self.objects, entries = (bytes.fromhex(h) for h in t[4:7])
        calls = [(c[0], int(c[1:5], 16), int(c[6:])) for c in t[3].split()]
        ends = [c[2] for c in calls[1:]] + [self.count]
        self.entries = [entries[5 * i:5 * i + 5] for i in range(self.count)]
        self.calls = [(tag, x, range(first, end)) for (tag, x, first), end in zip(calls, ends)]
        self.ppu = []

    def object(self, x):
        at = x - 0x6000
        return self.objects[at:at + OBJECT_SIZE]

    def shown(self):
        """The first picture whose sprites are those of the list: (sprites, video memory, colours), and those behind it"""
        want = collections.Counter((e[1] | (e[0] & 1) << 8, e[2], e[3] | e[4] << 8, e[0] >> 1 & 1) for e in self.entries)
        for n, (oam, _vram, _colours) in enumerate(self.ppu):
            have = collections.Counter()
            for i in range(128):
                if oam[4 * i:4 * i + 4] != b"\0\xE0\0\0":
                    high = oam[0x200 + i // 4] >> 2 * (i % 4)
                    have[oam[4 * i] | (high & 1) << 8, oam[4 * i + 1], word(oam, 4 * i + 2), high >> 1 & 1] += 1
            if have == want:
                return self.ppu[n:]
        return None


def records(path):
    out = []
    with open(path, encoding="ascii") as f:
        for line in f:
            if line.startswith("list;"):
                out.append(Record(line.strip()))
            elif out:
                out[-1].ppu.append([bytes.fromhex(h) for h in line.strip().split(";")[2:]])
    return out


def of_ppu(entries, vram, tile_rows):
    """{(x, y): number of the colour} of sprites of 16 x 16, the front one first"""
    out = {}
    for e in entries:
        x, y, tile, attr = signed(e[1] | (e[0] & 1) << 8, 9), e[2] - 256 * (e[2] >= 0xF0), e[3] | (e[4] & 1) << 8, e[4]
        for i in range(4):
            n = tile & 0x100 | (tile & 0xF0) + 16 * (i >> 1) & 0xF0 | (tile & 0x0F) + (i & 1) & 0x0F
            sx, sy = x + 8 * (i & 1 ^ attr >> 6 & 1), y + 8 * (i >> 1 ^ attr >> 7)
            for j, row in enumerate(tile_rows(vram[32 * n:32 * n + 32])):
                for k, c in enumerate(row):
                    if c:
                        out.setdefault((sx + (7 - k if attr & 0x40 else k), sy + (7 - j if attr & 0x80 else j)), c)
    return out


def on_picture(points):
    return {p: c for p, c in points.items() if 0 <= p[0] < SHOWN[0] and 0 <= p[1] < SHOWN[1]}


def expected(record, x, sheet):
    """(what the object is, {(x, y): colour} by the files, sprite) as Actor_Draw reads the record"""
    o, iram = record.object(x), record.iram
    entry = 0x490 + 12 * (o[0x20] + (o[0x14] & 7))
    sprite, mould, mirrored = word(iram, entry), o[0x15] & 0x3F, o[0x15] >> 7
    left, up = word(iram, 0x6A), word(iram, 0x6C)
    at_x = (((word(o, 0) + word(o, 0x5C) & 0xFFF0) - left & 0xFFFF) >> 4) + 8 & 0xFFF
    at_y = (((word(o, 2) & 0xFFF0) - word(o, 0x5A) + word(o, 0x5E) - (word(o, 4) & 0xFFF0) - up & 0xFFFF) >> 4) + 8 & 0xFFF
    if iram[0xB0] & 5:
        at_x &= 0x3FF
    if iram[0xB0] & 6:
        at_y &= 0x3FF
    at_x, at_y = at_x - 0x1000 * (at_x > 0x800), at_y - 0x1000 * (at_y > 0x800)
    at_x, at_y = at_x - 0x400 * (0x380 < at_x < 0x400 and iram[0xB0] & 5 > 0), at_y - 0x400 * (0x380 < at_y < 0x400 and iram[0xB0] & 6 > 0)
    in_set = o[0x16] & 0x80 and not o[0x16] & 0x10
    beside = 0
    if in_set and o[0x16] & 0x0F < 8:                       # Actor_DrawSetMould: the left edge is at a fixed place, whatever the mould says
        left, wide = left_edge(sheet, sprite, mould), 32 if o[0x16] & 0x0F > 1 else 24
        fixed = -20 if mirrored and o[0x16] & 0x60 == 0x20 else -12
        beside = fixed - (-left - wide if mirrored else left)

    def keep(px, py):                                       # Actor_AddSprite leaves out what begins more than 8 pixels in front of the picture
        sx, sy = at_x + beside + (-16 - px if mirrored else px), at_y + py
        return -8 <= sx < 0x108 and -8 <= sy < 0xE8
    points = {(at_x + beside + (-1 - px if mirrored else px), at_y + py): c for (px, py), c in sheet.mould(sprite, mould, keep).items()}
    return (o[0x16] & 0x0F if in_set else None), points, sprite, mould, beside


def o_row_moves(rom, number, row):
    """Has the list of moving colours of the map a record for this row of the objects? (DD:9CF1, commands colours_turn to colours_fade)"""
    at = romdata.flat(0xDD0040) + 18 * number + 0x10
    if not rom[at]:
        return False
    table = romdata.flat(0xDD9CF1)
    a, end = (romdata.flat(0xDD0000) + word(rom, table + 2 * (rom[at] - 1 + k)) for k in (0, 1))
    while a < end:
        if rom[a + 1] & 0x0F == 8 + row:
            return True
        a += 4 if rom[a] >> 5 & 3 == 1 else 3
    return False


def left_edge(sheet, sprite, mould):
    """x of the first tile, or of the first of the four parts that a common set has room for"""
    import posetext as T
    poses = sheet.poses[sheet.sprites[sprite].poses]
    m = poses.moulds[mould]
    m = poses.moulds[m] if isinstance(m, int) else m
    return -4 * m.size[0] if isinstance(m, T.Grid) else min(q[0] for q in T.squares(poses, mould)[:4])


def pictures(a):
    """The ROM is read by the codec, so what holds here holds for the files"""
    import spritefiles as F
    import spriteviews as V
    with open(a.rom, "rb") as f:
        rom = f.read()
    sheet = V.Sheet(rom)
    total, maps, seen, odd, who = collections.Counter(), set(), set(), [], collections.Counter()
    for name in sorted(os.listdir(a.out)):
        path = os.path.join(a.out, name, "log.txt")
        if not os.path.isfile(path):
            continue
        for r in records(path):
            shown = r.shown()
            total["moments"] += 1
            if not shown:
                total["moments whose list is not in the PPU"] += 1
                odd.append("%s frame %d: the list of %d sprites is not that of the picture" % (name, r.frame, r.count))
                continue
            maps.add(name[:3])
            _oam, vram, colours = shown[0]
            for tag, x, own in r.calls:
                if tag != "o" or not len(own):
                    continue
                kind, want, sprite, mould, beside = expected(r, x, sheet)
                have, want = on_picture(of_ppu([r.entries[i] for i in own], vram, F.tile_rows)), on_picture(want)
                total["objects"] += 1
                seen.add(sprite)
                n = (x - 0x6000) // OBJECT_SIZE
                who["hero" if n == 0 else "member %d" % r.iram[0x33 + n] if n < 3 else "of the map" if n < 7 + r.iram[0x100] else "made in play"] += 1
                same = have == want
                way = ""
                if same and beside:
                    way = "%d pixels beside its place in the file" % beside
                late = 0
                while not same and kind is None and late + 1 < len(shown):          # half of the room for pictures is sent in one frame, the other half in the next
                    late += 1
                    same = on_picture(of_ppu([r.entries[i] for i in own], shown[late][1], F.tile_rows)) == want
                way = "%d frame later" % late if same and late else way
                row = r.object(x)[0x1B] & 7
                turned = o_row_moves(rom, int(name[:3], 16), row)
                loaded = (word(r.iram, 0x1F0 + 2 * (row & 3 if r.iram[0x1D3] else row)) - 0x3000) // F.ROW
                own_row = sheet.sprites[EXTRA_COLOURS.get(sprite, sprite)]
                further = loaded - sheet.sets[own_row.pictures][2] - own_row.row      # a script can ask for one of the rows behind it
                want_colours = sheet.colours[loaded]
                have_colours = [word(colours, 0x100 + 32 * row + 2 * i) & 0x7FFF for i in range(1, 16)]
                if not same and mould >= len(sheet.poses[sheet.sprites[sprite].poses].moulds):
                    total["a mould that the file does not have: the game draws bytes behind the table"] += 1
                elif same:
                    total["the same picture" + (", in a common set" if kind is not None else "") + (", " + way if way else "")] += 1
                else:
                    total["ANOTHER PICTURE"] += 1
                    odd.append("%s frame %d object %04X sprite $%03X mould %d set %s: %d pixels of %d differ" % (name, r.frame, x, sprite, mould, kind, sum(have.get(p) != want.get(p) for p in set(have) | set(want)), len(want)))
                good = have_colours == want_colours and 0 <= further < 8
                total["the same colours" + (", %d rows further" % further if further else "") if good else "colours that the map makes move" if turned else "OTHER COLOURS"] += 1
                if not good and not turned:
                    odd.append("%s frame %d object %04X sprite $%03X: other colours in row %d (%d)" % (name, r.frame, x, sprite, row, sum(p != q for p, q in zip(have_colours, want_colours))))
    print("maps %d, sprites %d; objects %s" % (len(maps), len(seen), ", ".join("%s %d" % q for q in sorted(who.items()))))
    for k, n in total.most_common():
        print("%6d %s" % (n, k))
    print("\n".join(odd[:a.show]))
    return int(bool(odd))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("run", "pictures"))
    ap.add_argument("--maps", default="60")
    ap.add_argument("--party", default="0,1,2")
    ap.add_argument("--members", action="store_true", help="run: show the members behind the hero, too")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "objectcheck"))
    ap.add_argument("--states", default="build/states/base", help="made on the same ROM")
    ap.add_argument("--rom", default=os.path.join(ROOT, "baserom.sfc"))
    ap.add_argument("--show", type=int, default=30)
    a = ap.parse_args()
    if a.command == "run":
        run(a)
        return 0
    return pictures(a)


if __name__ == "__main__":
    sys.exit(main())
