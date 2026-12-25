"""Do the scripts of a job read the same commands in a moved ROM as in the original, where the picture differs by timing or by a random number?

    python tools/emu/samecommands.py LIST --ids ID,ID...|@FILE --rom build/x/rot/smrpg.sfc --states build/x/states [--name rot] [--out build/samecommands] [--workers 4] [--steady]

LIST is a job list, STATES the folder of movedcheck.py with the start states of the original (base) and of the moved ROM (NAME, by default the name of the ROM's folder).
Both ROMs play the job, and each fetch of a command is noted: battle objects at C2:0C4F, scripts of the field at C0:3E93, objects of a map at C0:CE41 on the SA-1. The addresses
of the moved ROM are turned back with the shift map beside it. For each job:

  wrong     fetches of the moved ROM at a place that is no start of a command in the script files. Such a one is a fault: of the ROM, or of the original, when that has it too
            (then it is not counted, but named)
  parted    how many scripts read other commands than in the original from some point on, and the command after which the first of them did. A command that waits
            is read again each frame, alone or in a loop; what repeats at once (up to 12 commands) counts once
  end       what the RAM says at the end: map, formation, life of the fighters, coins, things, members, flags of the story

--steady: random numbers come from a seed that never changes, in both ROMs. The game takes one each frame on the SA-1 and more where something needs one, on both processors, so a
single frame more moves all that follow. With it, a command that chooses by chance chooses the same.
"""
import argparse
import collections
import json
import multiprocessing as mp
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(HERE))
for _p in ([_ROOT] + [os.path.join(_ROOT, "tools", *p) for p in ((), ("game",), ("formats", "battle_script"), ("formats", "script"))]):
    if _p not in sys.path:
        sys.path.append(_p)

LUA = r"""
local sa1 = "cart.coprocessor.cpu."
local out, frame, last = assert(io.open(OUT_PATH, "w")), 0, {}
local function word(a) return emu.read(a, emu.memType.snesDebug) | emu.read(a + 1, emu.memType.snesDebug) << 8 end
local function note(kind, who, at)
  local k = kind .. " " .. who
  if last[k] ~= at then out:write(frame, " ", k, " ", at, "\n"); last[k] = at end
end
emu.addEventCallback(function() frame = frame + 1 end, emu.eventType.endFrame)
emu.addMemoryCallback(function() note("battle", word(0x7E0066), word(0x7E0060) | (word(0x7E0062) & 0xFF) << 16) end, emu.callbackType.exec, BATTLE, BATTLE)
local place, object = 0, 0
emu.addMemoryCallback(function() place = emu.getState()["cpu.x"] end, emu.callbackType.exec, PLACE, PLACE)
emu.addMemoryCallback(function()
  local s = emu.getState()
  note("field", place, (s["cpu.dbr"] << 16) | s["cpu.y"])
end, emu.callbackType.exec, FIELD, FIELD)
emu.addMemoryCallback(function() object = emu.getState()[sa1 .. "x"] end, emu.callbackType.exec, OBJECT, OBJECT, emu.cpuType.sa1, emu.memType.sa1Memory)
emu.addMemoryCallback(function()
  local s = emu.getState()
  note("object", object * 2 + emu.read(0x306F, emu.memType.sa1Memory), (s[sa1 .. "dbr"] << 16) | s[sa1 .. "y"])
end, emu.callbackType.exec, ACT, ACT, emu.cpuType.sa1, emu.memType.sa1Memory)
emu.addEventCallback(function() out:close() end, emu.eventType.scriptEnded)
"""
HOOKS = {"BATTLE": 0xC20C4F, "PLACE": 0xC03E60, "FIELD": 0xC03E93, "OBJECT": 0xC0CE00, "ACT": 0xC0CE41}
STEADY = (0xC06B27, 2), (0xC06B9D, 3)           # where the seed is written back, on the SA-1 and on the main processor
SEED = 0x302E
LOOP = 12                                       # commands of a loop that waits, at most


def end_of(w):
    from snesdis.emu import jobs
    G = types.SimpleNamespace(**type(jobs.GAME).ready.__globals__)             # the plug-in as the tools have it: it knows the ROM that runs
    out = {"map": "%03X" % G.get(w, G.MAP, 2), "coins": G.get(w, G.W + G.COINS, 2), "things": G.bags(w), "members": G.members(w)}
    if not G.fighting(w):                                   # a battle has the records of its objects there
        out["flags"] = bytes(G.get(w, G.FLAGS + i) for i in range(0x60)).hex()
    else:
        out.update(formation="%03X" % G.get(w, G.W + G.FORMATION, 2), life=[G.life(w, a) for a in G.FIGHTERS + G.FOES])
    return out


def play(queue, done, a, number):
    from snesdis.emu import jobs, mesen
    from snesdis.emu.ram import put
    G = jobs.GAME
    m = mesen.Mesen(os.path.join(a.out, "home%d" % number))
    while True:
        item = queue.get()
        if item is None:
            break
        job, side, rom, state = item
        jobs.use_rom(rom)
        m.load(rom)
        text = LUA.replace("OUT_PATH", '"%s"' % os.path.join(a.out, "%s.%s.txt" % (job["id"], side)).replace("\\", "/"))
        for k, v in HOOKS.items():
            text = text.replace(k + ",", "%d," % (0xC00000 | G.image(v))).replace(k + ")", "%d)" % (0xC00000 | G.image(v)))
        script, end = m.load_script("commands", text), {}

        def each(m_, f, w):
            if a.steady and f == 1:
                for at, n in STEADY:
                    for i in range(n):
                        m_.write(G.image(at) + i, 0xEA, mesen.MEM_PRGROM)
                put(m_, SEED, b"\x34\x12")
            if f >= int(job["frames"]) - 1:
                end.update(end_of(w))
        try:
            r = jobs.run_job(m, dict(job, state=state), on_frame_extra=each)
            r = {"end": end, "crash": r.get("crash")}
        except Exception as e:
            r = {"error": repr(e)}
        m.remove_script(script)
        done.put((job["id"], side, r))
    m.close()


def starts_of_commands(rom):
    import objplay
    import playcheck
    return {**{k: v[0].command.name for k, v in objplay.commands(rom).items()}, **{k: v[1] for k, v in playcheck.commands(rom).items()}}


def read(path, back):
    out = collections.OrderedDict()
    with open(path, encoding="ascii") as f:
        for line in f:
            frame, kind, who, at = line.split()
            at = int(at)
            v = out.setdefault(kind + " " + who, [])
            if back and at >= 0xC00000:
                o = back(at & 0x3FFFFF)
                at = 0xC00000 | o if o >= 0 else -at        # below 0: filler, which has no place in the original
            v.append((int(frame), at))
            for n in range(1, LOOP + 1):
                if len(v) >= 2 * n and all(v[-k][1] == v[-k - n][1] for k in range(1, n + 1)):
                    del v[-n:]
                    break
    return out


def report(jid, a, back, names, ends):
    base, other = read(os.path.join(a.out, jid + ".a.txt"), None), read(os.path.join(a.out, jid + ".b.txt"), back)
    seen = {at for v in base.values() for _, at in v}
    count = sum(map(len, other.values()))
    wrong = sorted({at for v in other.values() for _, at in v if at not in names})
    parted = []
    for who in {**base, **other}:
        x, y = base.get(who, []), other.get(who, [])
        n = next((k for k, (p, q) in enumerate(zip(x, y)) if p[1] != q[1]), min(len(x), len(y)))
        if n < min(len(x), len(y)) or abs(len(x) - len(y)) > 0 and n < max(len(x), len(y)):
            parted.append(((x + y)[-1][0] if n >= min(len(x), len(y)) else min(x[n][0], y[n][0]), who, x[n - 1][1] if n else None, n >= min(len(x), len(y))))
    real = sorted(p for p in parted if not p[3])
    ea, eb = ends[jid, "a"], ends[jid, "b"]
    diff = [k for k in ea["end"] if ea["end"][k] != eb["end"].get(k)] if "end" in ea and "end" in eb else ["error"]
    first = real[0] if real else None
    print("%-14s %6d commands, %3d scripts; wrong %d%s; parted %d%s; end: %s%s" % (
        jid, count, len(other), sum(w not in seen for w in wrong), " (and %d in both)" % sum(w in seen for w in wrong) if any(w in seen for w in wrong) else "",
        len(real), " (first in frame %d, %s, after %s at %s)" % (first[0], first[1], names.get(first[2], "?"), "%02X:%04X" % (first[2] >> 16, first[2] & 0xFFFF) if first[2] else "its start") if first else
        " (%d only end earlier or later)" % len(parted) if parted else "", "the same" if not diff else "other " + ", ".join(diff), "; CRASH %s" % eb["crash"] if eb.get("crash") else ""))
    for w in wrong:
        if w not in seen:
            print("    no command: %06X%s" % (abs(w), "" if w >= 0 else " of the moved ROM, where nothing of the original is"))
    return any(w not in seen for w in wrong) or bool(eb.get("crash"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("list")
    ap.add_argument("--ids", required=True)
    ap.add_argument("--rom", required=True)
    ap.add_argument("--states", required=True)
    ap.add_argument("--name")
    ap.add_argument("--out", default="build/samecommands")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--steady", action="store_true")
    a = ap.parse_args()
    a.out, a.rom = os.path.abspath(a.out), os.path.abspath(a.rom)
    os.makedirs(a.out, exist_ok=True)
    os.environ.setdefault("GAME_PROFILE", _ROOT)
    from snesdis import cli             # noqa: F401
    from snesdis.emu import diverge, jobcmp
    name = a.name or os.path.basename(os.path.dirname(a.rom))
    ids = open(a.ids[1:], encoding="utf-8").read().split() if a.ids.startswith("@") else a.ids.split(",")
    jobs_ = {j["id"]: j for j in jobcmp.load_list(a.list)}
    lacking = [i for i in ids if i not in jobs_]
    if lacking:
        raise SystemExit("not in the list: " + ", ".join(lacking))
    base = os.path.join(_ROOT, "baserom.sfc")
    queue, done = mp.Queue(), mp.Queue()
    for i in ids:
        for side, rom, folder in (("a", base, "base"), ("b", a.rom, name)):
            st = jobs_[i].get("state")
            queue.put((jobs_[i], side, rom, os.path.abspath(os.path.join(a.states, folder, os.path.basename(st))) if st else None))
    ps = [mp.Process(target=play, args=(queue, done, a, n)) for n in range(a.workers)]
    for p in ps:
        queue.put(None)
        p.start()
    ends = {}
    while len(ends) < 2 * len(ids):
        jid, side, r = done.get()
        ends[jid, side] = r
        if "error" in r:
            print(jid, side, r["error"])
    for p in ps:
        p.join()
    with open(base, "rb") as f:
        names = starts_of_commands(f.read())
    back = diverge.Back(a.rom)
    with open(os.path.join(a.out, "ends.json"), "w", encoding="utf-8") as f:
        json.dump({"%s.%s" % k: v for k, v in ends.items()}, f, indent=1)
    bad = [report(i, a, back, names, ends) for i in ids]
    print("%d job(s), %d with a fault" % (len(ids), sum(bad)))
    return int(any(bad))


if __name__ == "__main__":
    sys.exit(main())
