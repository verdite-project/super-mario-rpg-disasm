"""The ground of the maps in the running game against the files: where the hero can walk, and at what height.

    python tools/emu/mkstate.py --states build/states/base          # once, half a minute
    python tools/formats/map/mapwalk.py [--maps 40] [--tests 60] [--again]
    python tools/formats/map/mapwalk.py --ways [--maps 512]         # walk out of maps: the new map, place and height are those of the files
    ... --rom build/map-mod/smrpg.sfc --assets build/map-mod-assets/map         # the same with an edited build and its files

For each map (one for each block of the ground, spread over all of them) the hero is put on a cell by chance, at the height that the files give for it, and
one of the eight directions is held. Every frame then answers two questions, from the files alone (class Ground):
    height   the ground below the four sides of the hero is as high as the game says (field groundZ), slopes included
    way      the hero moved: nothing on the new place is higher than their feet; the hero stood against something: the next step meets a higher cell, or an edge
A place whose answer changes when the hero is 1 pixel smaller or larger is counted apart, and so is one with another object close by.
"""
import argparse
import collections
import os
import random
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (ROOT, os.path.join(ROOT, "tools"), os.path.join(ROOT, "tools", "game"), os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import mapblocks as B           # noqa: E402
import mapemu                   # noqa: E402
import maplayout as L           # noqa: E402
import maptree as M             # noqa: E402
from snesdis import profile     # noqa: E402

WALL = 0x7F00                   # the game's own number for no ceiling, higher than all ground
LEVEL = 0x80                    # half a unit of height: 8 pixels, 16 to a pixel
# (buttons, way in x and y of one step) for the directions 0 to 7 of the game, clockwise from the right
WAYS = (("Right", 2, 0), ("Down+Right", 2, 1), ("Down", 0, 1), ("Down+Left", -2, 1), ("Left", -2, 0), ("Up+Left", -2, -1), ("Up", 0, -1), ("Up+Right", 2, -1))
OBJECTS, OBJECT, HERO = 40, 0x60, 0x402000
FRAMES = 24


class Ground:
    """The cells of a map as heights"""

    def __init__(self, files, n, states=bytes(32)):
        self.record, self.set = files.of(n)
        self.cells = mapemu.changed(files, n, states)[1]
        self.kinds, self.slopes = files.ground[self.set.ground], files.tables["Slopes"]
        self.edges = mapemu.screen(self.record, 0)
        self.wraps = self.edges[4] if not self.record[2] & 0x80 else 0

    def kind(self, x, y):
        i = B.cell_index(self.set, x, y)
        k = self.cells[i] if 0 <= i < len(self.cells) else 0
        return self.kinds[12 * k:12 * k + 12]

    def surfaces(self, x, y):
        """The heights on which one can stand in a cell without a slope or missing quarters, in levels; None for the other cells"""
        g = self.kind(x, y)
        if g[0] & 0x30 or g[1] & 4 or g[0] & 4:
            return None
        return [g[4]] + ([g[8]] if g[0] & 0x80 else [])

    def slopes_in(self):
        """How many cells inside the edges are slopes"""
        left, top, right, bottom, _k = self.edges
        return sum(bool((g := self.kind(x, y))[0] & 0x30 and (g[5] | g[9]) & 0x80) for y in range(2 * top, 2 * bottom) for x in range(left // 2, right // 2))

    def height(self, g, quarter, z, head, inside=None):
        """Height of the ground of one cell, 16 to a pixel, None: none in this quarter. `inside`: place in the pair of cells, for a slope"""
        bit = 1 << quarter
        if g[0] & 0x40 and g[11] & bit and head >= g[2]:
            return WALL
        if g[0] & 0x80 and (not g[0] & 0x20 or g[11] & bit) and head >= g[2]:
            return g[8] * LEVEL + self.rise(g[9], inside)
        if not g[0] & 0x10 or g[7] & bit:
            return g[4] * LEVEL + self.rise(g[5], inside)
        return None

    def rise(self, slope, inside):
        if not slope & 0x80 or inside is None:
            return 0
        x, y = inside                                           # pixels in a pair of cells, 32 x 16
        v = self.slopes[(slope & 6) << 8 | (y & 15) << 5 | x & 31]
        return v * (8 if slope & 0x60 else 16)

    def below(self, x, y, z, w, d, high, grown, inside=None):
        """[(cell, height, slope)] below an object whose upper corner is at the pixel x, y"""
        u, v = x + 2 * y, 2 * y - x
        head = z + (high - 1) * 16 >> 7
        out = []
        for a in range((u + 16 - grown) // 16, (u + 4 * w - 1 + 16 + grown) // 16 + 1):
            for b in range((v + 16 - grown) // 16, (v + 4 * d - 1 + 16 + grown) // 16 + 1):
                cy = (a >> 1) + (b >> 1)
                cx = ((a >> 1) - (b >> 1) - (cy & 1)) // 2
                quarter = {(0, 0): 0, (0, 1): 1, (1, 0): 2, (1, 1): 3}[a & 1, b & 1]
                g = self.kind(cx, cy) if 0 <= cx <= self.set.width // 2 else bytes(12)
                out.append(((cx, cy), self.height(g, quarter, z, head, inside), bool((g[0] & 0x30) and (g[5] | g[9]) & 0x80), g))
        return out

    def outside(self, x, y, w, d):
        """An object whose upper corner is at the pixel x, y reaches over an edge"""
        left, top, right, bottom, _k = self.edges
        return x - 2 * d + 2 < 16 * left or x + 2 * w - 1 >= 16 * right or y < 16 * top or y + w + d - 1 >= 16 * bottom


def choose(files, n, count):
    """[(x, y, height in levels, direction)] by chance: flat cells without a way out or a floor, inside the edges"""
    dice, g = random.Random(n), Ground(files, n)
    left, top, right, bottom, _kind = g.edges
    marks = set()
    for name in ("Ways", "Floors"):
        for (x, y) in places(files, name, n):
            marks.add((x, y))
    cells = []
    for y in range(2 * top + 2, 2 * bottom - 2):
        for x in range(left // 2 + 1, right // 2 - 1):           # a cell is two metatiles wide, a row half of one high
            s = g.surfaces(x, y)
            if s and not any(abs(x - a) < 2 and abs(y - b) < 4 for a, b in marks):
                cells += [(x, y, v) for v in s if 0 < v < 30]
    dice.shuffle(cells)
    # a part of them beside a slope, half beside a cell of another height: there it is decided
    edge = [c for c in cells if any(c[2] not in (g.surfaces(c[0] + i, c[1] + j) or ()) for i, j in ((0, 1), (0, -1), (1 if c[1] & 1 else -1, 1), (1 if c[1] & 1 else -1, -1)))]
    def slope(x, y):
        k = g.kind(x, y)
        return k[0] & 0x30 and (k[5] | k[9]) & 0x80
    chosen = [c for c in cells if any(slope(c[0] + i, c[1] + j) for i, j in ((0, 1), (0, -1), (1 if c[1] & 1 else -1, 1), (1 if c[1] & 1 else -1, -1)))][:count // 3]
    chosen += [c for c in edge if c not in chosen][:count // 2]
    chosen += [c for c in cells if c not in chosen][:count - len(chosen)]
    return [c + (dice.randrange(8),) for c in chosen]


def ways(files, n):
    """[(cells, level, levels, map, x, y, height in levels, facing)] of the ways of a map that lead to another map"""
    data, base, out = files.tables["Ways"], L.bank_offset("Ways"), []
    at, end = ((data[2 * n + i] | data[2 * n + i + 1] << 8) - base for i in (0, 2))
    for cells, r in _lists(data, at, end, False):
        if not r[1] & 0x40:
            out.append((cells, (r[4] & 31) * 2 + (r[3] >> 7), r[4] >> 5, (r[0] | r[1] << 8) & 0x1FF, r[5] & 0x7F, r[6] & 0x7F, (r[7] & 31) * 2 + (r[6] >> 7), r[7] >> 5))
    return out


def places(files, name, n):
    """The cells of the ways or floors of a map"""
    data, base = files.tables[name], L.bank_offset(name)
    at, end = ((data[2 * n + i] | data[2 * n + i + 1] << 8) - base for i in (0, 2))
    if n >= L.MAPS - 1:
        return []
    return [c for cells, _r in _lists(data, at + (3 if name == "Floors" else 0), end, name == "Floors") for c in cells]


def _lists(data, at, end, floors):
    """[(cells, bytes of the record)]"""
    out = []
    while at < end:
        word = data[at] | data[at + 1] << 8
        x, y = data[at + 2] & 0x7F, data[at + 3] & 0x7F
        size = 5 if floors or word & 0x4000 else 8
        many, cells = data[at + size] if word & 0x8000 else 0, []
        for _ in range((many & 0x7F) + 1):
            cells.append((x, y))
            x, y = (x + (y & 1), y + 1) if many & 0x80 else (x + (y & 1), y - 1)
        out.append((cells, data[at:at + size]))
        at += size + bool(word & 0x8000)
    return out


def choose_ways(files, n):
    """[(x, y, height in levels, direction, what the files say about the way)]: cells from which one step leads on a cell of a way"""
    g, out = Ground(files, n), []
    for number, way in enumerate(ways(files, n)):
        cells, level, _levels, *to = way
        if to[0] == n or set(cells) & set(places(files, "Floors", n)):              # an event of a floor may lead elsewhere
            continue
        marks = {c for name in ("Ways", "Floors") for c in places(files, name, n)}
        found = [(x, y, level, k, number, *to) for cx, cy in cells for x, y, k in
                 ((cx - (cy & 1 ^ 1), cy - 1, 1), (cx + (cy & 1), cy - 1, 3), (cx + (cy & 1), cy + 1, 5), (cx - (cy & 1 ^ 1), cy + 1, 7))
                 if (x, y) not in marks and not any(g.outside(32 * a + 16 * (b & 1), 8 * b, 3, 3) for a, b in ((x, y), (cx, cy))) and level in (g.surfaces(x, y) or ()) and level in (g.surfaces(cx, cy) or ()) and x > 0]
        out += found[:1]
    return out


# ---- in the emulator ----------------------------------------------------------------------------------------------------------------------------------
def play(job):
    """Walk on some maps; the frames go to a file for each"""
    home, rom, state, jobs = job
    from emu import GAME
    from snesdis.emu import inputs as inp, mesen
    from snesdis.emu.ram import get, put
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(home)
    m = mesen.Mesen(home)
    m.load(rom)
    GAME.use_rom(rom, None)
    masks = [inp.mask_to_names(inp.parse_buttons(w[0])) for w in WAYS]
    done = []
    for n, start, tests in jobs:
        m.load_state(state)
        GAME.clear()
        GAME.start(m, GAME.compile_action({"warp": "%03X" % n, "at": [start[0], start[1] >> 1], "half": start[1] & 1, "z": min(start[2] >> 1, 31), "map event": False}))
        run = {"test": None, "frame": 0, "todo": list(tests), "wait": 0}
        with open(os.path.join(home, "%03X.bin" % n), "wb") as out:
            def on_frame(m, frame):
                w = m.ram()
                if run["test"] is None:
                    m.set_input([])
                    if GAME.stages or not (GAME.ready(w) and get(w, 0x3030, 2) == n):
                        GAME.advance(m, w)
                        return frame > 1500
                    run["wait"] += 1
                    if run["wait"] < 3:
                        return False
                    if not run["todo"]:
                        return True
                    run["wait"], run["test"], run["frame"] = 0, run["todo"].pop(0), 0
                    x, y, z, way = run["test"]
                    px, py = x * 0x200 + (y & 1) * 0x100, y * 0x80 - get(w, HERO + 0x5E, 2)     # the middle of the hero in the middle of the cell
                    new = px, py, z * LEVEL
                    put(m, HERO, b"".join((v & 0xFFFF).to_bytes(2, "little") for v in new))
                    m.set_input(masks[way])
                    return False
                x, y, z, way = run["test"]
                hero = bytes(get(w, HERO + i) for i in range(OBJECT))
                near = bytearray()
                for k in range(1, OBJECTS):
                    if k not in (3, 4, 5, 6):
                        near += bytes(get(w, HERO + OBJECT * k + i) for i in (0, 1, 2, 3, 4, 5, 7))
                good = get(w, 0x3030, 2) == n and GAME.ready(w)
                out.write(bytes([x, y, z, way, run["frame"], good]) + hero + bytes(get(w, 0x403DA0 + i) for i in range(32)) + near)
                run["frame"] += 1
                if not good or run["frame"] == FRAMES:
                    run["test"] = None
                    m.set_input([])
                return False
            m.run(on_frame, 60000, timeout=600)
        done.append((n, len(run["todo"])))
    m.close()
    return done


ROW = 6 + OBJECT + 32 + 7 * (OBJECTS - 5)


def go(job):
    """Walk out of maps -> [(map, test, the map that came, x, y, height, facing), or None when nothing came]"""
    home, rom, state, jobs = job
    from emu import GAME
    from snesdis.emu import inputs as inp, mesen
    from snesdis.emu.ram import get, put
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(home)
    m = mesen.Mesen(home)
    m.load(rom)
    GAME.use_rom(rom, None)
    out = []
    for n, test in jobs:
        x, y, z, way = test[:4]
        m.load_state(state)
        GAME.clear()
        GAME.start(m, GAME.compile_action({"warp": "%03X" % n, "at": [x, y >> 1], "half": y & 1, "z": min(z >> 1, 31), "map event": False}))
        run = {"put": 0, "end": None}

        def on_frame(m, frame):
            w = m.ram()
            if not run["put"]:
                if GAME.stages or not (GAME.ready(w) and get(w, 0x3030, 2) == n):
                    GAME.advance(m, w)
                    return frame > 1200
                px, py = x * 0x200 + (y & 1) * 0x100, y * 0x80 - get(w, HERO + 0x5E, 2)
                put(m, HERO, b"".join((v & 0xFFFF).to_bytes(2, "little") for v in (px, py, z * LEVEL)))
                run["put"] = frame
                m.set_input(inp.mask_to_names(inp.parse_buttons(WAYS[way][0])))
                return False
            if get(w, 0x3030, 2) != n:                      # Map_PlaceHero has set the place in the same frame; the map is not loaded yet
                run["end"] = tuple(get(w, a, 2) for a in (0x3030, HERO, HERO + 2, HERO + 4)) + (get(w, HERO + 8) & 7,)
                return True
            run["last"] = [get(w, HERO + i, 2) for i in (0, 2, 4)] + [get(w, a) for a in (0x3115, 0x316C, 0x3180, 0x3174)] + [near_objects(w)]
            return frame > run["put"] + 240
        m.run(on_frame, 60000, timeout=600)
        m.set_input([])
        out.append((n, test, run["end"] or run.get("last", ())))
    m.close()
    return out


def near_objects(w):
    """How many things of the map are within two cells of the hero"""
    from snesdis.emu.ram import get
    x, y = get(w, HERO, 2), get(w, HERO + 2, 2)
    return sum(abs(get(w, HERO + OBJECT * k, 2) - x) < 0x400 and abs(get(w, HERO + OBJECT * k + 2, 2) - y) < 0x200 for k in range(7, OBJECTS))


def judge_ways(done):
    count, wrong = collections.Counter(), []
    for n, (x, y, z, way, number, to, tx, ty, tz, face), end in done:
        want = to, tx * 0x200 + (ty & 1) * 0x100, ty * 0x80, tz * LEVEL, face
        if not end:
            count["maps that did not get ready"] += 1
        elif len(end) != 5 and end[-1]:
            count["ways with a thing of the map in front"] += 1
        elif len(end) != 5 and max(abs(end[0] - x * 0x200), abs(end[1] - y * 0x80)) > 0x800:
            count["maps that took the hero elsewhere"] += 1
        elif len(end) != 5:
            count["ways where nothing happened"] += 1
            wrong.append((n, number, (x, y, z, way), "nothing; at the end: place, leaving, scripts, light, way touched", end))
        elif end[0] != to or end[1] != want[1] or (want[2] - end[2] & 0xFFFF) > 0x40 or end[3:] != want[3:]:
            count["ways WRONG"] += 1
            wrong.append((n, number, (x, y, z, way), want, end))
        else:
            count["ways that led to map, place, height and direction of the files"] += 1
    return count, wrong


def judge(files, path):
    """Counter of the answers for one map"""
    out, n, wrong = collections.Counter(), int(os.path.basename(path)[:3], 16), []
    with open(path, "rb") as f:
        data = f.read()
    ground, before = None, None
    for at in range(0, len(data), ROW):
        x, y, z, way, frame, good = data[at:at + 6]
        o = data[at + 6:at + 6 + OBJECT]
        states, near = data[at + 6 + OBJECT:at + 38 + OBJECT], data[at + 38 + OBJECT:at + ROW]

        def word(i):
            v = o[i] | o[i + 1] << 8
            return v - (v << 1 & 0x10000)
        if ground is None or ground[0] != states:
            ground = states, Ground(files, n, states)
        g = ground[1]
        now = (word(0), word(2), word(4))
        last, before = before, now
        if frame == 0 or not good:
            before = now if good else None
            continue
        if last is None:
            continue
        size = o[0x55], o[0x56], o[0x57]
        close = any(near[i + 6] & 0x80 and abs((near[i] | near[i + 1] << 8) - o[0] - o[1] * 256) < 0x300 and abs((near[i + 2] | near[i + 3] << 8) - o[2] - o[3] * 256) < 0x200
                    for i in range(0, len(near), 7))
        px, py = now[0] >> 4, now[1] >> 4                       # the place is that of the upper corner; the middle is at xOffset, yOffset
        if o[0x0F] & 0x80 or now[2] != last[2] or now[2] > word(0x4E) + LEVEL // 2:
            out["in the air or on an object"] += 1
            continue
        # height
        answers = []
        for grown in (0, -3, 3):
            cells = g.below(px, py, now[2], *size, grown)
            heights = [h for _c, h, _s, _g in cells if h is not None and h <= now[2] + LEVEL]
            slope = any(s for _c, _h, s, _g in cells)
            answers.append(max(heights, default=0))
        there = word(0x4E)
        if slope:
            mx, my = now[0] + word(0x5C) >> 4, now[1] + word(0x5E) >> 4                 # the middle decides how far up it is
            here = [h for _c, h, _s, _g in g.below(mx, my, now[2], 1, 1, size[2], 0, (mx & 31, my & 15)) if h is not None]
            best = max(here + [h for h in heights if h <= max(here, default=0)], default=0)
            if abs(there - best) <= 16:
                out["height on a slope as in the files"] += 1
            elif there in range(min(answers), max(answers) + 2 * LEVEL + 1):
                out["height at the edge of a slope"] += 1
            else:
                out["height on a slope WRONG"] += 1
                wrong.append(("slope", frame, (x, y, z), way, now, there, best, answers))
        elif answers[0] == there:
            out["height as in the files"] += 1
        elif len(set(answers)) > 1:
            out["height at an edge"] += 1
        else:
            out["height WRONG" if not close else "height of an object close by"] += 1
            if not close:
                wrong.append(("height", frame, (x, y, z), way, now, there, answers))
        # way
        _b, sx, sy = WAYS[way]
        moved = now[:2] != last[:2]
        if moved:
            cells = g.below(px, py, last[2], *size, -3)
            slack = 2 * LEVEL if any(s for _c, _h, s, _g in cells) else 0           # beside a slope the game adds what the slope has there
            bad = [c for c, h, s, _g in cells if h is not None and not s and h > max(last[2], now[2]) + slack]
            if not bad:
                out["way: free as in the files"] += 1
            else:
                out["way: WRONG, went into a wall"] += 1
                wrong.append(("into", frame, (x, y, z), way, now, bad))
        elif frame > 3:
            stop = False
            cells = [c for step in range(5) for c in g.below(px + sx * step, py + sy * step, now[2], *size, 3)]
            moves, neighbours = any((c[3][6] | c[3][10]) & 0x80 for c in cells), any((c[3][7] | c[3][11]) & 0xF0 for c in cells)
            for step in range(1, 5):
                qx, qy = px + sx * step, py + sy * step
                cells = g.below(qx, qy, now[2], *size, 3)
                stop = stop or any(h is not None and h > now[2] for _c, h, _s, _g in cells) or g.outside(qx, qy, *size[:2])
            if stop:
                out["way: stopped as in the files"] += 1
            elif close:
                out["way: stopped beside an object"] += 1
            elif moves:
                out["way: stopped on ground that carries along"] += 1
            elif any(c[2] for c in cells):
                out["way: stopped at the side or the back of a slope"] += 1
            elif neighbours:
                out["way: stopped by ground that is not entered from every side"] += 1
            else:
                out["way: WRONG, stopped without a wall"] += 1
                wrong.append(("stopped", frame, (x, y, z), way, now, o[0x0B]))
    return n, out, wrong


def judge_part(job):
    assets, paths = job
    files = mapemu.Files(assets)
    return [judge(files, p) for p in paths]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--assets", default=L.assets_dir())
    ap.add_argument("--state", default="build/states/base/control.mss")
    ap.add_argument("--out", default="build/map-walk")
    ap.add_argument("--rom", help="an edited build; then --assets names its files")
    ap.add_argument("--ways", action="store_true")
    ap.add_argument("--maps", type=int, default=40)
    ap.add_argument("--sets", type=int, nargs="*", help="only maps with these graphics sets")
    ap.add_argument("--tests", type=int, default=60)
    ap.add_argument("--show", type=int, default=12, help="how many of the wrong answers to print")
    ap.add_argument("--again", action="store_true", help="judge the frames kept by the last run; do not play")
    a = ap.parse_args()
    where, files = os.path.join(ROOT, a.out), mapemu.Files(a.assets)
    rom, state = os.path.join(ROOT, a.rom) if a.rom else profile.current().rom_path, os.path.join(ROOT, a.state)
    if a.ways:
        tests = [(n, t) for n in range(L.MAPS - 2) for t in choose_ways(files, n)[:2]]
        tests = tests[::max(1, len(tests) // a.maps)]
        with ProcessPoolExecutor(M.JOBS, max_tasks_per_child=1) as pool:
            done = [x for part in pool.map(go, [(os.path.join(where + "-ways", "run%d" % k), rom, state, tests[k::M.JOBS]) for k in range(M.JOBS)]) for x in part]
        count, wrong = judge_ways(sorted(done))
        for k in sorted(count):
            print("%8d  %s" % (count[k], k))
        for w in wrong[:a.show]:
            print("   map %03X way %d from %s: %s" % (w[0], w[1], w[2], w[3:]))
        return int(bool(wrong))
    with ProcessPoolExecutor(M.JOBS, max_tasks_per_child=1) as pool:
        if not a.again:
            first = {}
            for n in range(L.MAPS - 2):
                tests = choose(files, n, a.tests) if files.of(n)[1].cells not in first and (not a.sets or files.set_number(n) in a.sets) else None
                if tests and len(tests) >= min(20, a.tests):
                    first[files.of(n)[1].cells] = n, tests[0], tests
            jobs = [first[k] for k in sorted(first)]
            jobs = [jobs[i * len(jobs) // a.maps] for i in range(a.maps)] if len(jobs) > a.maps else jobs
            shutil.rmtree(where, ignore_errors=True)
            parts = [(os.path.join(where, "run%d" % k), rom, state, jobs[k::M.JOBS]) for k in range(M.JOBS)]
            left = [x for part in pool.map(play, parts) for x in part]
            print("mapwalk: %d maps; tests not made on %s" % (len(left), ", ".join("%03X (%d)" % x for x in left if x[1]) or "none"))
        paths = sorted(os.path.join(d, x) for d, _s, names in os.walk(where) for x in names if x.endswith(".bin") and len(x) == 7)
        done = [x for part in pool.map(judge_part, [(a.assets, paths[k::M.JOBS]) for k in range(M.JOBS)]) for x in part]
    total = collections.Counter()
    for _n, c, _w in done:
        total.update(c)
    for k in sorted(total):
        print("%8d  %s" % (total[k], k))
    shown = 0
    for n, _c, wrong in sorted(done):
        for w in wrong[:3]:
            if shown < a.show:
                print("   map %03X %s" % (n, w))
                shown += 1
    print("mapwalk: %d maps with frames, %d wrong answers on %d maps" % (sum(bool(c) for _n, c, _w in done), sum(len(w) for _n, _c, w in done), sum(bool(w) for _n, _c, w in done)))
    return int(any(w for _n, _c, w in done))


if __name__ == "__main__":
    sys.exit(main())
