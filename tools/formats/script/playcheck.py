"""Do the interpreters of the running game read the commands where this codec reads them?

    python tools/emu/mkstate.py --states build/states/base
    python tools/formats/script/playcheck.py --out build/scriptplay [--workers 4] [--maps] [--events] [--only $0E17,...]
    python tools/formats/script/playcheck.py --out build/scriptplay --summary
    python tools/formats/script/playcheck.py --out build/scriptforced --forced [--summary]

Plays maps and events (tools/game/emu.py, actions `warp` and `event`) and notes at each fetch of a command its address, on the main processor at C0:3E93 and on the
SA-1 at C0:CE41, with the fetch before it of the same place or object. Then:

  * each address must be the start of a command, in the language of the interpreter that reads it;
  * the command before must lead there: by its length, by one of its labels, or as one of the TRANSFERS, which go to another script or back. Behind a wait a command
    may come again. Behind a start of an event in the same place nothing is expected. An object has two scripts, its own and one that was given to it, and each is followed
    alone; where it goes on elsewhere, because an event or another object gave it another script, that has to be the start of a script or of the commands behind `act`.

A map is entered at a square where a way out of another map or a command leads to; a map without one is named and not played.

--forced plays each command alone, also those that no script uses and those that the game reaches only late in the story: a copy of the ROM gets an event for each, with the
values it has in the first script that uses it (else 1), and behind it a `wait`. Its next fetch has to be that `wait`, or the place of its label.

The summary says how many commands ran, how many went on to the byte behind them (their length is seen), and which commands of the scripts did not run.
"""
import argparse
import collections
import json
import multiprocessing as mp
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (_ROOT, os.path.join(_ROOT, "tools"), os.path.join(_ROOT, "tools", "game"), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import scriptfiles as F         # noqa: E402
import scriptlang as S          # noqa: E402
import romdata                  # noqa: E402
from snesdis import profile     # noqa: E402

TRANSFERS = {("event", n) for n in ("goto_event", "goto_event_result", "call_event", "return", "again", "restart", "reset")} | \
            {("action", n) for n in ("goto_script", "goto_script_result", "return", "again")}
ASTRAY = {("event", "tiles_drop")}      # C0:4D68 and C0:4DDB: MVN changes Y, the pointer of the event, and nothing brings it back
LUA = r"""
local out = OUT_PATH
local sa1 = "cart.coprocessor.cpu."
local pairs_seen, place, last, object, lastOf = {}, 0, {}, 0, {}
local function note(kind, from, to)
  local k = kind .. " " .. (from or -1) .. " " .. to
  pairs_seen[k] = (pairs_seen[k] or 0) + 1
end
local fresh, given = true, 0
emu.addMemoryCallback(function() place = emu.getState()["cpu.x"]; fresh = true end, emu.callbackType.exec, 0xC03E60, 0xC03E60)
emu.addMemoryCallback(function()
  local s = emu.getState()
  local at = (s["cpu.dbr"] << 16) | s["cpu.y"]
  note(fresh and "w" or "e", last[place], at)
  last[place], fresh = at, false
end, emu.callbackType.exec, 0xC03E93, 0xC03E93)
emu.addMemoryCallback(function() last[emu.getState()["cpu.x"]] = nil end, emu.callbackType.exec, 0xC0B92F, 0xC0B92F)
emu.addMemoryCallback(function() last[emu.getState()[sa1 .. "x"]] = nil end, emu.callbackType.exec, 0xC0B92F, 0xC0B92F, emu.cpuType.sa1, emu.memType.sa1Memory)
emu.addMemoryCallback(function()
  local o = emu.getState()[sa1 .. "x"]
  lastOf[o * 2], lastOf[o * 2 + 1] = nil, nil
end, emu.callbackType.exec, 0xC09455, 0xC09455, emu.cpuType.sa1, emu.memType.sa1Memory)       -- a new object gets its script
local first, before = true, nil
emu.addMemoryCallback(function() object = emu.getState()[sa1 .. "x"]; first = true end, emu.callbackType.exec, 0xC0CE00, 0xC0CE00, emu.cpuType.sa1, emu.memType.sa1Memory)
emu.addMemoryCallback(function()
  local s = emu.getState()
  local bank = s[sa1 .. "dbr"]
  local at = (bank << 16) | s[sa1 .. "y"]
  local who = object * 2 + emu.read(0x306F, emu.memType.sa1Memory)        -- actionIsGiven
  note((first or who ~= before) and "o" or "a", lastOf[who], at)
  lastOf[who], first, before = at, false, who
end, emu.callbackType.exec, 0xC0CE41, 0xC0CE41, emu.cpuType.sa1, emu.memType.sa1Memory)
emu.addEventCallback(function()
  local f = assert(io.open(out, "w"))
  for k, n in pairs(pairs_seen) do f:write(k, " ", n, "\n") end
  f:close()
end, emu.eventType.scriptEnded)
"""


def commands(rom):
    """{address: (language, name, behind it, [labels])} of all commands"""
    out = {}
    for spec in F.BANKS:
        bank, language, _first, count, end, _most = spec
        for at, i, lang in S._walk(S.decode(rom[F.offset(bank):F.offset(bank) + end], 2 * count, end, language)):
            if isinstance(i, S.Block):
                if i.kind is not None:
                    out[bank << 16 | at] = (language, i.kind, bank << 16 | at + S._size(i), [])
            elif lang == "act" or i.command.language == "act":
                out[bank << 16 | at] = (language, i.command.name, bank << 16 | at + i.size, [bank << 16 | t for t in i.targets()])
            else:
                out[bank << 16 | at] = (i.command.language, i.command.name, bank << 16 | at + i.size, [bank << 16 | t for t in i.targets()])
    return out


def squares(rom):
    """{map: the parts of an action `warp` for its first way in}"""
    out = {n: dict(zip(("at", "z", "half", "face"), ([x, y], z, half, way))) for n, ((x, y, z, half, way), *_more) in romdata.arrivals(rom).items()}
    for spec in F.BANKS[:3]:
        bank, language, _first, count, end, _most = spec
        for _at, i, _lang in S._walk(S.decode(rom[F.offset(bank):F.offset(bank) + end], 2 * count, end, language)):
            if isinstance(i, S.Op) and i.command.name == "go_map":
                v = i.values
                out.setdefault(v["map"], {"at": [v["x"], v["y"]], "z": v["z"], "half": v["half"], "face": v["way"]})
    return {n: v for n, v in out.items() if n < romdata.MAPS - 1}


FORCED = (0xDF, 0x600, 0x0C00)          # the bank whose scripts give way, its first event, where the commands go


def forced(rom):
    """(ROM, {event: [language, name, where it stands, the place behind it, the place of its labels]})"""
    found = {}
    for spec in F.BANKS:
        bank, language, _first, count, end, _most = spec
        for _at, i, _lang in S._walk(S.decode(rom[F.offset(bank):F.offset(bank) + end], 2 * count, end, language)):
            if isinstance(i, S.Op):
                found.setdefault((i.command.language, i.command.name), i)
    bank, number, at = FORCED
    out, jobs = bytearray(rom), {}
    for c in S.COMMANDS:
        i = found.get((c.language, c.name)) or S.Op(c, c.codes[0], {q.name: 0 if q.type == "code" else 1 for q in c.params}, 0 if c.language == "act" else None)
        values = {q.name: S.Label("there") if q.type == "label" else i.values[q.name] for q in c.params}
        values.update({k: v for k, v in i.values.items() if k in ("variant", "rest")})
        language = "action" if c.language == "action" else "event"
        wait, end = (S.Op(S.BY_NAME[language, n], S.BY_NAME[language, n].codes[0], {q.name: 1 for q in S.BY_NAME[language, n].params}) for n in ("wait", "return"))
        items = [(0, x) for x in (S.Op(c, i.code, values, i.who), wait, end, S.Label("there"), wait, end)]
        if language == "action":
            items = [(0, S.Block("act", 0, True, items))] + [(0, S.Op(S.BY_NAME["event", "return"], S.BY_NAME["event", "return"].codes[0], {}))]
        labels = {}
        S.layout(items, at, labels)
        data = S.assemble(items, at, labels, [])
        out[F.offset(bank, 2 * (number - 0x600)):F.offset(bank, 2 * (number - 0x600)) + 2] = at.to_bytes(2, "little")
        out[F.offset(bank, at):F.offset(bank, at) + len(data)] = data
        first = (bank << 16 | at) + (2 if language == "action" else 0)
        jobs["%03X" % number] = [c.language, c.name, first, first + i.size, bank << 16 | labels["there"]]
        number, at = number + 1, at + len(data)
    return bytes(out), jobs


def forced_summary(a, jobs):
    count, rest = collections.Counter(), collections.defaultdict(list)
    for number, (language, name, at, behind, there) in jobs.items():
        path = os.path.join(_ROOT, a.out, "f%s.txt" % number)
        steps = [tuple(map(int, line.split()[1:3])) for line in _file(path)] if os.path.exists(path) else []
        to = {t for f, t in steps if f == at and t != at}
        if behind in to:
            kind = "went on to the byte behind it"
        elif there in to:
            kind = "jumped to its label"
        elif (language, name) in TRANSFERS and any(t == at for _f, t in steps):
            kind = "went to another script or back"
        elif any(t == at for _f, t in steps):
            kind = "went astray, as the code says" if to and (language, name) in ASTRAY else "FAULT: went elsewhere" if to else "was fetched, but nothing after it"
        else:
            kind = "did not run"
        count[kind] += 1
        rest[kind].append("%s %s" % (language, name) + ("".join(" %06X" % t for t in sorted(to)) if kind.startswith("FAULT") else ""))
    for kind, n in count.most_common():
        print("%d commands: %s%s" % (n, kind, "" if kind.startswith("went on") else ": " + ", ".join(rest[kind])))
    return int(any(k.startswith("FAULT") for k in count))


def starts(rom):
    """The places where the script of an object can begin"""
    out = {0xE10000 | v for v in F.table(rom, 0xE1, 0x400)}
    for bank, language, _first, count, end, _most in F.BANKS[:3]:
        for at, i, _lang in S._walk(S.decode(rom[F.offset(bank):F.offset(bank) + end], 2 * count, end, language)):
            if isinstance(i, S.Block) and i.kind:
                out.add(bank << 16 | at + i.head)
    return out


def same(rom, at, c, want):
    """A piece that events and objects both run: the byte is the same command in both languages"""
    if not c or want not in ("event", "action"):
        return None
    try:
        i = S.command_at(rom[F.offset(at >> 16, at & 0xFFFF):F.offset(at >> 16, at & 0xFFFF) + 16], 0, want)
    except S.ScriptError:
        return None
    return (want,) + c[1:] if (i.command.name, i.size) == (c[1], c[2] - at) else None


def jobs_for(rom, a):
    out = []
    if a.only:
        return [{"id": "e%03X" % int(n.strip("$"), 16), "action": {"event": n.strip("$")}} for n in a.only.split(",")]
    if a.maps:
        there = squares(rom)
        out += [{"id": "m%03X" % n, "action": dict({"warp": "%03X" % n}, **there[n]), "frames": a.frames} for n in sorted(there)]
        print("maps without a way in, not played: " + " ".join("%03X" % n for n in range(romdata.MAPS - 1) if n not in there))
    if a.events:                        # so many events that each command stands in several of them
        kinds, where = collections.defaultdict(set), collections.defaultdict(set)
        known = commands(rom)
        for bank, language, first, count, end, _m in F.BANKS[:3]:
            begins = sorted((v, first + i) for i, v in enumerate(F.table(rom, bank, count)))
            for (s, n), (e, _n) in zip(begins, begins[1:] + [(end, 0)]):
                for at in range(s, e):
                    c = known.get(bank << 16 | at)
                    if c:
                        kinds[n].add(c[:2])
        for n in sorted(kinds, key=lambda n: -len(kinds[n])):
            if any(len(where[k]) < a.each for k in kinds[n]):
                out.append({"id": "e%03X" % n, "action": {"event": "%03X" % n}, "frames": a.frames * 2})
                for k in kinds[n]:
                    where[k].add(n)
    return out


def play(number, a, queue, done):
    from snesdis.emu import jobs, mesen
    rom = a.rom or os.path.join(_ROOT, "baserom.sfc")
    m = mesen.Mesen(os.path.join(_ROOT, a.out, "home%d" % number))
    jobs.use_rom(rom)
    m.load(rom)
    while True:
        job = queue.get()
        if job is None:
            break
        log = os.path.join(_ROOT, a.out, job["id"] + ".txt")
        script = m.load_script("scripts", LUA.replace("OUT_PATH", '"%s"' % log.replace("\\", "/")))
        try:
            r = jobs.run_job(m, dict({"frames": a.frames, "state": os.path.join(_ROOT, a.state), "profile": "keys", "seed": 1}, **job))
        except Exception as e:          # the emulator goes on with the next job; the summary shows this one
            r = {"id": job["id"], "error": repr(e)}
        m.remove_script(script)
        done.put(r)
    m.close()
    done.put(None)


def summary(rom, a):
    known, faults, soft = commands(rom), collections.Counter(), collections.Counter()
    ran, length, jobs, fetches = collections.Counter(), collections.Counter(), 0, 0
    elsewhere, begins, shared = 0, starts(rom), set()
    for name in sorted(os.listdir(os.path.join(_ROOT, a.out))):
        if not name.endswith(".txt"):
            continue
        jobs += 1
        with open(os.path.join(_ROOT, a.out, name), encoding="utf-8") as f:
            for line in f:
                kind, was, at, n = line.split()
                was, at, n = int(was), int(at), int(n)
                if not 0xDE0000 <= at < 0xE20000:
                    elsewhere += n
                    continue
                fetches += n
                c, want = known.get(at), "event" if kind in "ew" else "action"
                if c and c[0] != want:
                    c = same(rom, at, c, want)
                    shared.add(at)
                if not c:
                    faults["%s: no command of the language %s begins at %06X" % (name, want, at)] += n
                    continue
                ran[c[:2]] += n
                p = known.get(was)
                if p and p[0] != want:
                    p = same(rom, was, p, want)
                if was < 0 or p is None or p[0] != want:
                    continue
                if at == p[2]:
                    length[p[:2]] += n
                elif at in p[3] or p[:2] in TRANSFERS or kind in "wo" and at == was:
                    pass
                elif kind == "o" and at in begins:
                    soft[p[:2]] += n
                else:
                    faults["%s: `%s` at %06X leads to %06X" % (name, p[1], was, at)] += n
    stand = collections.Counter(c[:2] for c in known.values())
    never = sorted(k for k in stand if not ran[k])
    unseen = sorted(k for k in stand if ran[k] and not length[k])
    print("%d jobs, %d fetches of commands in the banks DE to E1 (%d elsewhere): %d faults; an object got another script %d times" % (jobs, fetches, elsewhere, sum(faults.values()), sum(soft.values())))
    print("commands that the scripts use: %d; run: %d; gone on to the next one: %d" % (len(stand), len(stand) - len(never), len(stand) - len(never) - len(unseen)))
    print("places that both languages run: " + (" ".join("%06X" % x for x in sorted(shared)) or "none"))
    print("places of commands: %d of %d run" % (len({int(x.split()[2]) for x in _lines(a)} & set(known)), len(known)))
    print("run, but never to the next one: " + ", ".join("%s %s" % k for k in unseen))
    print("not run: " + ", ".join("%s %s" % k for k in never))
    for text, n in faults.most_common(40):
        print("FAULT %s (%d times)" % (text, n))
    return int(bool(faults))


def _file(path):
    with open(path, encoding="utf-8") as f:
        yield from f


def _lines(a):
    for name in os.listdir(os.path.join(_ROOT, a.out)):
        if name.endswith(".txt"):
            yield from _file(os.path.join(_ROOT, a.out, name))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="build/scriptplay")
    ap.add_argument("--state", default="build/states/base/party.mss")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--frames", type=int, default=300)
    ap.add_argument("--each", type=int, default=6, help="in how many of the events each command shall stand")
    ap.add_argument("--maps", action="store_true")
    ap.add_argument("--events", action="store_true")
    ap.add_argument("--only", help="these events: $0E17,$0E18")
    ap.add_argument("--forced", action="store_true", help="each command alone, in a copy of the ROM")
    ap.add_argument("--summary", action="store_true", help="only look at what was played")
    a = ap.parse_args()
    rom, a.rom = profile.current().read_rom(), None
    os.makedirs(os.path.join(_ROOT, a.out), exist_ok=True)
    if a.forced:
        changed, alone = forced(rom)
        a.rom = os.path.join(_ROOT, a.out, "forced.sfc")
        if not a.summary:
            with open(a.rom, "wb") as f:
                f.write(changed)
    if not a.summary:
        todo = [{"id": "f" + n, "action": {"event": n}, "frames": a.frames} for n in alone] if a.forced else jobs_for(rom, a)
        queue, done, results = mp.Queue(), mp.Queue(), []
        for j in todo + [None] * a.workers:
            queue.put(j)
        workers = [mp.Process(target=play, args=(n, a, queue, done), daemon=True) for n in range(a.workers)]
        for w in workers:
            w.start()
        left = a.workers
        while left and any(w.is_alive() for w in workers):
            try:
                r = done.get(timeout=30)
            except Exception:
                continue
            left -= r is None
            results += [r] if r else []
        with open(os.path.join(_ROOT, a.out, "results.json"), "w", encoding="utf-8") as f:
            json.dump(results, f, indent=0)
        bad = [r["id"] for r in results if r.get("error") or r.get("crash") or r.get("fired") is None]
        print("%d of %d jobs played, %d without their action or with an error: %s" % (len(results), len(todo), len(bad), " ".join(bad[:30])))
        for r in results:
            if r.get("error"):
                print("%s: %s" % (r["id"], r["error"]))
    return forced_summary(a, alone) if a.forced else summary(rom, a)


if __name__ == "__main__":
    sys.exit(main())
