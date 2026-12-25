"""Records what the rules of the battle do in the running game and compares it with the model in tools/game/battlemodel.py.

    python tools/game/battlecheck.py run [--jobs inputs/battles.jsonl] [--workers 4] [--out build/battlecheck]     plays the battles, headless
    python tools/game/battlecheck.py check [--out build/battlecheck]                                               compares, in a few seconds

The start states are those of `python tools/emu/mkstate.py --states build/states/base`. At each call of Action_Attack, Action_Spell, Action_Thing, Turn_Start, Timing_Weapon, Timing_Defence and Rewards_Collect,
and when the routine returns, a script in the emulator writes down the RAM of the battle: all records, the bags, the flags, the ring of presses. In between it writes each random
number with its range. `check` gives the first picture and the random numbers to the model and compares all of the RAM with the second one. A
difference in any byte is an error, a random number that one of the two does not use too.

Not in the model: what a timed press adds to a spell (Timing_Spell). When such a press makes the spell hit once more, this hit is compared.
"""
import argparse
import collections
import json
import multiprocessing
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
import battlemodel as Model             # noqa: E402

ROOT = profile.current().root
CALLS = {"Action_Attack": "attack", "Action_Spell": "spell", "Action_Thing": "thing", "Turn_Start": "turn", "Timing_Weapon": "press of a weapon",
         "Timing_Defence": "press of a defence", "Rewards_Collect": "rewards"}

LUA = """
local out = assert(io.open("%s", "w"))
local ranges = {%s}
local frame, open = 0, {}
local function byte(a) return emu.read(a, emu.memType.snesDebug) end
local function dump()
  local t = {}
  for _, r in ipairs(ranges) do for i = 0, r[2] - 1 do t[#t + 1] = string.format("%%02X", byte(r[1] + i)) end end
  return table.concat(t)
end
for name, a in pairs({%s}) do
  emu.addMemoryCallback(function()
    local s = emu.getState()
    local sp = s["cpu.sp"]
    open[#open + 1] = {name, frame, s["cpu.x"], dump(), sp, (byte(sp + 1) | byte(sp + 2) << 8) + 1, {}}
  end, emu.callbackType.exec, a, a, emu.cpuType.snes)
end
emu.addMemoryCallback(function(address)
  -- the routine has returned: the stack is two bytes higher, and the program goes on behind the call
  local o = open[#open]
  if o and (address & 0xFFFF) == o[6] and emu.getState()["cpu.sp"] == o[5] + 2 then
    out:write(string.format("%%s;%%d;%%d;%%s;%%s;%%s\\n", o[1], o[2], o[3], o[4], table.concat(o[7], " "), dump()))
    open[#open] = nil
  end
end, emu.callbackType.exec, 0xC2A000, 0xC2FFFF, emu.cpuType.snes)
emu.addMemoryCallback(function()
  local function w(c) return byte(0x7E0000 + c) | byte(0x7E0001 + c) << 8 end
  for _, o in ipairs(open) do o[7][#o[7] + 1] = string.format("%%d:%%d", w(%d), w(%d)) end
end, emu.callbackType.exec, %d, %d, emu.cpuType.snes)
if %d > 0 then
  local first = %d
  emu.addMemoryCallback(function(address) out:write(string.format("read;%%d;%%d\\n", frame, address - first)) end, emu.callbackType.read, first, %d, emu.cpuType.snes)
end
emu.addEventCallback(function()
  frame = frame + 1
  if frame %% 60 == 0 then out:flush() end
  if %d > 0 and frame %% %d == 0 then
    local f = assert(io.open(string.format("%s/%%05d.png", frame), "wb"))
    f:write(emu.takeScreenshot())
    f:close()
  end
end, emu.eventType.endFrame)
"""


def labels():
    """{name: (address, address of the next label)} of the module"""
    with open(os.path.join(Model.DB, "labels.txt"), encoding="utf-8") as f:
        rows = sorted((int(t[0].replace(":", ""), 16), t[2]) for t in map(str.split, f) if len(t) >= 3 and not t[0].startswith("#"))
    return {name: (a, b) for (a, name), (b, _n) in zip(rows, rows[1:])}


def profile_magic(rng, ctx, opt):
    """As the profile fight of tools/game/emu.py, but with spells, and with things opt["things"] out of 100 times"""
    import emu as G
    while True:
        w = ctx.m.ram()
        if not (G.fighting(w) and G.chooses(w)):
            yield from G.press("A", 3, rng.randrange(5, 25))
            continue
        button = "X" if rng.randrange(100) < opt.get("things", 0) else "Y"
        yield from G.press(button, 4, 24)
        for _ in range(rng.randrange(7)):
            yield from G.press(rng.choice(("Down", "Down", "Down", "Right", "Left", "Up")), 4, 10)
        yield from G.press(button, 4, 24)
        for _ in range(rng.randrange(3)):
            yield from G.press(rng.choice(("Right", "Left", "Up", "Down")), 4, 10)
        yield from G.press("A", 4, 30)


def play(task):
    job, out, rom, shots, watch = task
    from snesdis.emu import explore, jobs, mesen
    at = labels()
    folder = os.path.join(out, job["id"])
    os.makedirs(folder, exist_ok=True)
    log = os.path.join(folder, "log.txt").replace("\\", "/")
    if os.path.exists(log):
        os.remove(log)
    jobs.use_rom(rom)
    explore.PROFILES["magic"] = profile_magic
    m = mesen.Mesen(os.path.join(folder, "home"))
    m.load(rom)
    m.load_script("rules", LUA % (
        log, ", ".join("{%d, %d}" % r for r in Model.RANGES),
        ", ".join('["%s"] = %d' % (kind, at[name][0]) for name, kind in CALLS.items()),
        0x44, 0x46, at["Rules_Random"][1] - 1, at["Rules_Random"][1] - 1, watch[1], watch[0], watch[0] + watch[1] - 1,
        shots, shots or 1, folder.replace("\\", "/")))
    try:
        got = jobs.run_job(m, job, timeout=580)
    finally:
        m.close()
    return job["id"], got.get("formations"), got.get("crash")


def events(path):
    """[(kind, frame, X, RAM before, random numbers, RAM after)] of a log; a call that the run ended in is not in it"""
    with open(path, encoding="ascii") as f:
        for line in f:
            t = line.rstrip("\n").split(";")
            if len(t) == 6:
                yield t[0], int(t[1]), int(t[2]), bytes.fromhex(t[3]), [tuple(map(int, d.split(":"))) for d in t[4].split()], bytes.fromhex(t[5])


def reads(path):
    """[(frame, place)] of the bytes of --watch in the order in which the game read them"""
    with open(path, encoding="ascii") as f:
        return [tuple(map(int, line.split(";")[1:])) for line in f if line.startswith("read;")]


def where(i):
    """The name of a byte of the dump"""
    for a, n in Model.RANGES:
        if i < n:
            a += i
            if a >> 16 == 0x7E and a & 0xFFFF in range(0xFA80, 0xFC00) or a >= 0x7EFC00 and a < 0x7F0000:
                at = a & 0x7F
                name = next((k for k, (o, s) in Model.FIGHTER.items() if o <= at < o + s), "+%02X" % at)
                return "%04X.%s" % (a & 0xFF80, name)
            return "%06X" % a
        i -= n


HITS = ("weapon", "member's spell", "member's thing", "monster's attack", "monster's spell", "monster's thing")


def compare(rules, event):
    """(what the call was, [differences])"""
    kind, _frame, x, before, draws, after = event
    s = Model.State(before, draws)
    what = kind
    if kind in ("attack", "spell", "thing"):
        if Model.Fighter(s, s.cell("actingFighter")).member:
            what = "weapon" if kind == "attack" else "member's " + kind
        elif kind == "spell":
            what = "monster's spell"
        else:
            what = "monster's " + kind

        def run(st):
            rules.do_action(st, kind)
    elif kind == "turn":
        def run(st):
            rules.start_turn(st, x)
    else:
        run = {"rewards": rules.collect, "press of a weapon": rules.judge_weapon, "press of a defence": rules.judge_defence}[kind]
    try:
        run(s)
    except Model.Unexpected as e:
        return what, [str(e)]
    out = [] if s.used == len(draws) else ["%d random numbers, %d used" % (len(draws), s.used)]
    end = sum(n for _a, n in Model.RANGES[:-1])                # the ring goes on with each frame, and with the picture of the time
    clock = {s.at(Model.CELLS["padRingPosition"][0]) + i for i in (0, 1)}
    out += ["%s: %02X, not %02X" % (where(i), after[i], s.data[i]) for i in range(end) if after[i] != s.data[i] and not (i in clock and not kind.startswith("press"))]
    return what, out


def kinds(event, what):
    """What came of it, for the count: for every target hit, missed, healed, ..."""
    before, after = Model.State(event[3]), Model.State(event[5])
    if what not in HITS:
        return []
    out, a = [], Model.CELLS["battleTargets"][0]
    while before.get(a, 2):
        t, u = Model.Fighter(before, before.get(a, 2)), Model.Fighter(after, before.get(a, 2))
        out.append("not shown (missed, or cannot be hit)" if not u.turnFlags & Model.TURN_SHOW else "healed" if u.amount & 0x8000 else "hit" if u.amount else "0 points or no HP")
        if u.states != t.states and not u.status & Model.GONE:
            out.append("other states")
        if u.status & ~t.status & Model.FIGHTER_BEATEN:
            out.append("beaten")
        a += 2
    return out


def check(out, show, assets=None):
    rules = Model.Rules(profile.current().read_rom(), assets)
    calls, results, bad, seen, fights = collections.Counter(), collections.Counter(), 0, set(), 0
    for name in sorted(os.listdir(out)):
        path = os.path.join(out, name, "log.txt")
        if not os.path.isfile(path):
            continue
        fights += 1
        for event in events(path):
            what, differences = compare(rules, event)
            calls[what] += 1
            results.update((what, k) for k in kinds(event, what))
            if what in HITS:
                seen.add((what, Model.State(event[5]).cell("actionNumber") & 0xFF))
            if differences:
                bad += 1
                if bad <= show:
                    print("%s, frame %d, %s: %s" % (name, event[1], what, "; ".join(differences[:8])))
    print("%d battles, %d calls: %s" % (fights, sum(calls.values()), ", ".join("%d %s" % (n, k) for k, n in sorted(calls.items()))))
    for what in HITS:
        if calls[what]:
            print("  %-16s %s%s" % (what, ", ".join("%d %s" % (n, k) for (w, k), n in sorted(results.items()) if w == what),
                                   "" if what == "weapon" else "; %d different ones" % sum(1 for w, _n in seen if w == what)))
    judged = sum(calls.values())
    print("compared with the model: %d calls, %d targets hit, healed or missed; %d calls with a difference" % (
        judged, sum(n for (_w, k), n in results.items() if k not in ("other states", "beaten")), bad))
    return int(bad > 0 or not judged)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("run", "check"))
    ap.add_argument("--jobs", default=os.path.join(ROOT, "inputs", "battles.jsonl"))
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "battlecheck"))
    ap.add_argument("--rom", default=os.path.join(ROOT, "baserom.sfc"))
    ap.add_argument("--assets", metavar="DIR", help="check: the tables come from this edited asset tree (its folder battle), as in the ROM that was played")
    ap.add_argument("--shots", type=int, default=0, help="run: a picture every so many frames")
    ap.add_argument("--watch", default="0:0", metavar="ADDRESS:LENGTH", help="run: notes when the main processor reads one of these bytes of the ROM")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--show", type=int, default=20, help="differences to print")
    a = ap.parse_args()
    if a.command == "check":
        return check(a.out, a.show, a.assets)
    watch = tuple(int(x, 16) for x in a.watch.split(":"))
    with open(a.jobs, encoding="utf-8") as f:
        todo = [(json.loads(line), os.path.abspath(a.out), os.path.abspath(a.rom), a.shots, watch) for line in f if line.strip()]
    with multiprocessing.get_context("spawn").Pool(min(a.workers, len(todo)), maxtasksperchild=1) as pool:
        failed = 0
        for name, formations, crash in pool.imap_unordered(play, todo):
            failed += bool(crash or not formations)
            print("%-24s formations %s%s" % (name, ", ".join(formations or ["none"]), ", CRASH " + crash if crash else ""), flush=True)
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
