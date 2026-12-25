"""Places and heights of the objects of a map, computed frame by frame as docs/actors.md tells it, against the RAM of the running game.

    python tools/game/objectmoves.py run [--maps 010,098] [--frames 300] [--workers 4] [--out build/objectmoves] [--rom ROM]     plays the maps with a pad script, headless
    python tools/game/objectmoves.py check [--out build/objectmoves] [--show 20]

`check` carries place, height, speed of the jump and the way that is left on its own from the first frame to the last. What it takes from the log, and counts: a movement or a jump that a script
starts, the way of motions (Object_AddMotions), a place that a script or event sets, and what the test of the ground takes off or gives to a way (C9:79C7, module map). All else is computed:
pad, walking, running, jumping, gravity, landing, movements to a place, edges of the map, things that ride on or go with others. The first difference of an object ends its count.
"""
import argparse
import collections
import multiprocessing
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import objectcheck as O                 # noqa: E402  (finds the toolkit)

SIZE, WORD = O.OBJECT_SIZE, O.word
WAY = {0: (1, 0), 1: (1, 1), 2: (0, 1), 3: (-1, 1), 4: (-1, 0), 5: (-1, -1), 6: (0, -1), 7: (1, -1)}
SPEEDS = (0x10, 0x20, 0x30, 0x40, 0x80, 8, 4, 4)                       # Actor_GetSpeed
PAD = """wait 160
hold Right 40
hold Y+Down 40
wait 10
press B 4 40
hold Left+Up 40
hold Y+B+Right+Down 20
hold Right 20
press B 12 30
hold Up 30
hold Y+Left+Down 40
wait 20
hold Y+Right+Up 40
press B 20 40
wait 400
"""

LUA = """
local out = assert(io.open("%s", "w"))
local most, map = %d, %d
local sa1 = "cart.coprocessor.cpu."
local iram, bwram = emu.memType.sa1InternalRam, emu.memType.snesSaveRam
local clock, on = 0, false
local function dump(kind, from, count)
  local t = {}
  for i = from, from + count - 1 do t[#t + 1] = string.format("%%02X", emu.read(i, kind)) end
  return table.concat(t)
end
local function at(address, run)
  emu.addMemoryCallback(run, emu.callbackType.exec, address, address, emu.cpuType.sa1, emu.memType.sa1Memory)
end
at(%d, function()
  local lit = emu.read(0x180, iram) == 1 and (emu.read(0x30, iram) | (emu.read(0x31, iram) & 1) << 8) == map
  clock = lit and clock + 1 or 0
  on = clock > 1 and clock <= most + 1
  if on then out:write("S;", dump(iram, 0, 0x200), ";", dump(bwram, 0x2000, 0xD20), ";", dump(bwram, 0x30AB, 1), "\\n") end
end)
for tag, address in pairs({a = %d, p = %d, g = %d, k = %d, d = %d, r = %d, c = %d}) do
  at(address, function()
    if on then
      local x = emu.getState()[sa1 .. "x"]
      if x < 0x6120 or x >= 0x62A0 then
        out:write(tag, ";", string.format("%%d", (x - 0x6000) // 0x60), ";", dump(iram, 0x94, 6), ";", dump(bwram, x - 0x4000, 0x60), tag == "p" and ";" .. dump(iram, 0, 0x200) or "", "\\n")
      end
    end
  end)
end
at(%d, function()
  if on and emu.getState()[sa1 .. "x"] == 0x6000 then out:write("E;;", dump(bwram, 0x2000, 0xD20), "\\n") out:flush() end
end)
"""


def behind_collision():
    """The places in Actor_FindWays, _FindWaysOfRiders and _FindWaysOfCompanions right behind the call of C9:79C7"""
    rom = O.romdata.rom()
    out, at = [], -1
    while (at := rom.find(bytes.fromhex("22C779C9"), at + 1)) >= 0:
        out.append(0xC00000 + at + 4)
    assert len(out) == 3, "calls of C9:79C7: %d" % len(out)
    return out


def play(task):
    job, out, rom, frames = task
    from snesdis.emu import jobs, mesen
    at = O.labels()
    folder = os.path.join(out, job["id"])
    os.makedirs(folder, exist_ok=True)
    jobs.use_rom(rom)
    m = mesen.Mesen(os.path.join(folder, "home"))
    m.load(rom)
    lua = LUA % ((os.path.join(folder, "log.txt").replace("\\", "/"), frames, int(job["action"]["warp"], 16), at["Actor_MoveAll"], 0xC0EA36, at["Actor_ReadPad"], at["Actor_AddGravity"], at["Actor_KeepInMap"])
                 + tuple(behind_collision()) + (at["Actor_AnimateAll"],))
    script = m.load_script("moves", lua)
    try:
        got = jobs.run_job(m, job, timeout=280)
        said = [t for t in m.script_log(script).split("\n") if "rror" in t]
        if said:
            print("%s: %s" % (job["id"], said[0]), flush=True)
    finally:
        m.close()
    return job["id"], got.get("fired"), got.get("crash")


def run(a):
    os.makedirs(a.out, exist_ok=True)
    pad = os.path.join(a.out, "pad.inp").replace("\\", "/")
    with open(pad, "w", encoding="ascii", newline="\n") as f:
        f.write(PAD)
    todo = O.job_list(a.maps, [0, 1, 2], False, a.states)
    for job in todo:
        job["inputs"], job["frames"] = pad, 260 + 2 * a.frames
    with multiprocessing.get_context("spawn").Pool(a.workers, maxtasksperchild=1) as pool:
        for name, fired, crash in pool.imap_unordered(play, [(j, a.out, a.rom, a.frames) for j in todo]):
            if fired is None or crash:
                print("%s: the action did not start%s" % (name, " (crash %s)" % crash if crash else ""), flush=True)
    print("%d maps played" % len(todo))


# ------------------------------------------------------------------------------------------------ the model

def s16(v):
    return O.signed(v & 0xFFFF)


class Rec:
    """The fields of MapObject that the model asks for"""
    def __init__(self, d):
        self.d = d
        self.place = [WORD(d, 0), WORD(d, 2), WORD(d, 4)]
        self.moving, self.showing, self.way, self.ground, self.air = d[6], d[7], d[8], d[0x0B], d[0x0C]
        self.goes, self.stands, self.move, self.values = d[0x0E], d[0x0F], d[0x29], [WORD(d, i) for i in (0x2A, 0x2C, 0x2E)]
        self.running, self.speed, self.result, self.step = d[0x30], s16(WORD(d, 0x38)), d[0x3C], d[0x40]
        self.slope, self.conveyor, self.ground_z = d[0x46], d[0x47], WORD(d, 0x4E)
        self.offset = [WORD(d, 0x5C), WORD(d, 0x5E)]

    def outside(self):
        """What scripts and events can set and the model carries on"""
        return self.place, self.move, self.values if self.move else None, self.air & 0x70, self.speed if self.air & 0x40 else 0


class Thing:
    def __init__(self, rec):
        self.used, self.frames, self.gone, self.went = collections.Counter(), 0, None, 0
        self.load(rec)

    def load(self, rec):
        self.place, self.move, self.values, self.air, self.speed = list(rec.place), rec.move, list(rec.values), rec.air & 0x70, rec.speed


def bend(direction, slope):
    """Object_TurnAlongSlope"""
    if not slope & 0x80 or not slope & 1:
        return direction
    if slope & 2:                                           # slopes 3 and 7
        return direction if direction in (1, 5) else 3 if 1 <= direction <= 4 else 7
    return direction if direction in (3, 7) else 1 if direction < 3 else 5


def moved(t, rec):
    """The way of the movement under way; ObjectMoveStart_*"""
    n, step = t.move, rec.step
    if 0x10 <= n <= 0x17:
        d = bend(n & 7, rec.slope)
        step = min(step, t.values[0])
        (x, y), slant = WAY[d], d & 1
        return x * step if x else None, y * (step >> 1 if slant else step) if y else None, None
    if n in (0x18, 0x19):
        step = min(step, t.values[0])
        return None, None, step if n == 0x18 else -step
    if n not in (0x0E, 0x0F):
        return None, None, None
    z = None
    if n == 0x0E:
        left = s16(t.values[2] - t.place[2])
        if left:
            z = min(step, abs(left)) * (1 if left > 0 else -1)
    dx, dy = (s16(t.values[i] - t.place[i] - rec.offset[i]) for i in (0, 1))
    if dx:
        half = step >> 1
        x = abs(dx) if half >= abs(dx) else step
        y = min(half, abs(dy)) * (1 if dy > 0 else -1) if dy else None
        return x * (1 if dx > 0 else -1), y, z
    if dy:                                                  # down: all of the step, also beyond the place
        return None, -min(step, abs(dy)) if dy < 0 else step, z
    if z is None:
        t.move = 0
    return None, None, z


def pad(t, rec, iram, way):
    """Actor_ReadPad, Actor_AddPadWay"""
    if iram[0x115] or not iram[0x178] and iram[0x111]:
        return
    held, new = (iram[0x112] & iram[0x113] & iram[i] for i in (0x11, 0x15))
    if new & 0x80 and not t.air & 0x40 and (t.air & 0x10 or not t.air & 0x20 or rec.air & 8):
        t.speed = 0x22 if t.air & 0x10 else 0x6C
        t.air = t.air & 0x10 | 0x40
    d = {8: 6, 4: 2, 2: 4, 1: 0}[next(b for b in (8, 4, 2, 1) if held & b)] if held & 15 else None
    if d is None:
        return
    if d in (2, 6):
        side = 2 if held & 2 else held & 1
        d = d if not side else {(6, 2): 5, (6, 1): 7, (2, 2): 3, (2, 1): 1}[d, side]
    d = bend(d, rec.slope)
    step, runs = SPEEDS[rec.moving & 7], held & 0x40
    if not t.air & 0x30:
        if not t.air & 0x40 and rec.ground & 0x10:
            if d not in (0, 4):
                way[2] += -step if d < 4 else step
            return
        half, step = (step, 2 * step) if runs else (step >> 1, step)
    elif runs:
        half = step >> 1
    else:
        half, step = step >> 2, step >> 1
    x, y = WAY[d]
    way[0] += x * step
    way[1] += y * (half if d & 1 else step)


def keep_in_map(rec, place, way, iram):
    """Actor_KeepInMap"""
    wide, deep = rec.d[0x55] << 8, rec.d[0x56]
    if not iram[0x118] or not deep:
        return
    deep = (deep - 1) << 8
    left, top, right, bottom = (WORD(iram, i) for i in (0x9F, 0xA1, 0xA7, 0xA9))
    if way[0] > 0:
        way[0] = min(place[0] + way[0], right - (wide >> 3)) - place[0]
    elif way[0] < 0:
        way[0] = max(place[0] + way[0], left + (deep >> 3) - 0x20) - place[0]
    if way[1] > 0:
        way[1] = min(place[1] + way[1], bottom - (wide + deep >> 4)) - place[1]
    elif way[1] < 0:
        way[1] = max(place[1] + way[1], top) - place[1]


def frame(things, lines, number):
    start, end, inner = lines[0], lines[-1], lines[1:-1]
    iram, first, companion = bytes.fromhex(start[1]), bytes.fromhex(start[2]), int(start[3], 16)
    last = bytes.fromhex(end[2])
    recs = {i: Rec(first[SIZE * i:SIZE * i + SIZE]) for i in range(len(first) // SIZE)}
    after = {i: Rec(last[SIZE * i:SIZE * i + SIZE]) for i in recs}
    seen = collections.defaultdict(dict)
    for q in inner:
        seen[int(q[1])][q[0]] = ([s16(int(q[2][j + 2:j + 4] + q[2][j:j + 2], 16)) for j in (0, 4, 8)], Rec(bytes.fromhex(q[3])), bytes.fromhex(q[4]) if len(q) > 4 else None)
    ways = {}
    for i, got in sorted(seen.items()):
        if "g" not in got:
            continue
        rec, t = recs[i], things.get(i)
        if t is None:
            t = things[i] = Thing(rec)
        if t.gone:
            continue
        if t.last is not None and t.last != rec.outside():
            t.used["set between two frames"] += 1
            t.load(rec)
        way = [0, 0, 0]
        if rec.conveyor & 0x80:
            speed, d = {0x10: 0x20, 0x20: 8}.get(rec.conveyor & 0x30, 0x10), rec.conveyor & 7
            way[0] += WAY[d][0] * speed
            way[1] += WAY[d][1] * (speed >> 1 if d & 1 else speed)
        now = rec
        if "a" in got:
            now = got["a"][1]
            if now.place != rec.place:
                t.used["placed by its script"] += 1
                t.place = list(now.place)
            if not t.move and now.move or t.move and not now.move and t.move != 0x0E and t.move != 0x0F or t.move and now.move and (now.move, now.values) != (t.move, t.values):
                t.used["movement from its script"] += now.move != 0
                t.move, t.values = now.move, list(now.values)
            if now.air & 0x40 and not t.air & 0x40:
                t.used["jump from its script"] += 1
                t.air, t.speed = now.air & 0x70, now.speed
            if not now.result & 0x20:
                way = [w if m is None else m for w, m in zip(way, moved(t, now))]
            motion = [q - w for q, w in zip(got["p" if i == 0 else "g"][0], got["a"][0])]
            if any(motion):
                t.used["frames with motions"] += 1
                way = [w + q for w, q in zip(way, motion)]
        if i == 0:
            pad(t, got["p"][1], got["p"][2], way)
        if t.air & 0x40:                                    # Actor_AddGravity
            if t.air & 0x10:
                way[2] += t.speed
                t.speed = max(t.speed - 1, -0x70)
            else:
                way[2] += t.speed - 4
                t.speed = max(t.speed - 8, -0x70)
        ways[i] = tested(t, i, way, got.get("k"), got.get("d"), iram, after[i])
    for tag in ("r", "c"):
        for i, got in sorted(seen.items()):
            if tag in got and i in ways and not things[i].gone:
                rec = got[tag][1]
                if tag == "r":
                    other = got["k"][1].stands & 0x3F
                else:
                    n = rec.goes & 15
                    other = {12: 0, 13: 1, 14: 2, 15: companion & 0x3F}.get(n, i - n)
                base = ways.get(other) or [s16(WORD(after[other].d, j)) for j in (0x48, 0x4A, 0x4C)]
                things[i].used["frames on or with another"] += 1
                ways[i] = tested(things[i], i, [q + w for q, w in zip(base, ways[i])], got["k"], got[tag], iram, after[i])
    for i, way in ways.items():
        t, have = things[i], after[i]
        if t.gone:
            continue
        if not have.result & 0x80:                                                          # Actor_TakeWays passes over an object that has ended in this frame
            t.last = have.outside()
            continue
        if have.goes & 15 == 11:
            way = [way[j] + s16(WORD(after[4].d, at) - WORD(after[5].d, at)) if j < 2 else way[2] for j, at in enumerate((0x48, 0x4A, 0x4C))]
            t.used["frames on layer 1"] += 1
        t.went += any(way)
        t.place = [(p + w) & 0xFFFF for p, w in zip(t.place, way)]
        if iram[0xB0] & 5:
            t.place[0] &= 0x3FFF
        if iram[0xB0] & 6:
            t.place[1] &= 0x3FFF
        if t.place[2] & 0x8000:
            t.place[2], t.air = 0, t.air & ~0x40
        if have.running & 0x80 or not seen[i]["g"][1].moving & 0xE0:                      # Object_RunMove
            stays = have.result & 0x20 and (have.ground & 3 in (0, 2) or have.ground & 3 == 1 and have.ground & 0x80)
            if stays:
                t.used["stands in front of something"] += 1
                t.speed = s16(WORD(have.d, 0x50)) if t.air & 0x40 else t.speed
            elif 0x10 <= t.move <= 0x19:
                t.values[0] -= have.step
                if t.values[0] <= 0:
                    t.move = 0
            elif t.move and t.move not in (0x0E, 0x0F):
                t.move, t.values = have.move, list(have.values)
        if have.air & 0x40 and not t.air & 0x40:
            t.used["the ground is gone"] += 1
            t.speed = have.speed
        elif t.air & 0x40 and not have.air & 0x40:
            t.used["lands otherwise"] += 1
        t.air = have.air & 0x70
        if t.place != have.place or t.air & 0x40 and t.speed != have.speed or t.move != have.move or 0x10 <= t.move <= 0x19 and t.values[0] != have.values[0]:
            t.gone = "frame %d: computed %s speed %d movement %02X, RAM %s speed %d movement %02X" % (number, t.place, t.speed, t.move, have.place, have.speed, have.move)
        else:
            t.frames += 1
        t.last = have.outside()


Thing.last = None


def tested(t, i, way, before, behind, iram, after):
    """Edges of the map, and what the test of the ground makes of the way; landing is computed"""
    if not behind:
        return way
    rec = before[1] if before else after
    keep_in_map(rec, t.place, way, iram)
    had = list(way)
    got = behind[0]
    if t.air & 0x40 and way[2] <= 0 and t.place[2] + way[2] <= after.ground_z and not after.air & 0x40:
        way[2], t.air = after.ground_z - t.place[2], t.air & ~0x40
        t.used["landings"] += 1
    elif t.air & 0x40 and 0 <= got[2] < way[2]:             # it hits something above: the rise ends
        t.used["bumps from below"] += 1
        t.speed = 0
    if way != got:
        t.used["way changed by the test of the ground"] += 1
        t.used["of these only the height"] += had[:2] == got[:2]
    return list(got)


def check(a):
    total, odd, kinds = collections.Counter(), [], collections.Counter()
    for name in sorted(os.listdir(a.out)):
        path = os.path.join(a.out, name, "log.txt")
        if not os.path.isfile(path):
            continue
        with open(path, encoding="ascii") as f:
            lines = [t.strip().split(";") for t in f]
        starts = [i for i, q in enumerate(lines) if q[0] == "S"] + [len(lines)]
        things = {}
        for n, (i, j) in enumerate(zip(starts, starts[1:])):
            if lines[j - 1][0] == "E":
                frame(things, lines[i:j], n)
        for i, t in sorted(things.items()):
            if not t.went and i:
                continue
            total["hero" if i == 0 else "objects that move"] += 1
            total["frames of the hero" if i == 0 else "frames of the objects"] += t.frames
            total["the same to the end"] += not t.gone
            kinds.update(t.used)
            text = "%s object %2d: %3d frames, %3d with a way; %s" % (name, i, t.frames, t.went, ", ".join("%s %d" % q for q in t.used.items() if q[1]))
            print(text)
            if t.gone:
                odd.append("%s object %d %s" % (name, i, t.gone))
    print()
    for k, n in total.items():
        print("%6d %s" % (n, k))
    print("taken from the log: " + ", ".join("%s %d" % q for q in kinds.items()))
    for line in odd[:a.show]:
        print(line)
    return 1 if odd else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("run", "check"))
    ap.add_argument("--maps", default="12")
    ap.add_argument("--frames", type=int, default=300)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=os.path.join(O.ROOT, "build", "objectmoves"))
    ap.add_argument("--states", default="build/states/base")
    ap.add_argument("--rom", default=os.path.join(O.ROOT, "baserom.sfc"))
    ap.add_argument("--show", type=int, default=20)
    a = ap.parse_args()
    if a.command == "run":
        run(a)
        return 0
    return check(a)


if __name__ == "__main__":
    sys.exit(main())
