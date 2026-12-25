"""Does the interpreter of the running game read the commands of the battle objects where this codec reads them?

    python tools/emu/mkstate.py --states build/states/base
    python tools/formats/battle_script/objplay.py --out build/objplay [--workers 4] [--frames 2400] [--formations 0-1FF | 130,0F2 | cover] [--profile fight]
    python tools/formats/battle_script/objplay.py --out build/objjobs --jobs tools/emu/joblists/skills.jsonl,tools/emu/joblists/long.jsonl#credits
    python tools/formats/battle_script/objplay.py --out build/objplay --summary

Plays battles (tools/game/emu.py, the actions `formation`) and notes each fetch of a command at C2:0C4F: its address ($60, $62), the object ($66), and the fetch before
it of the same object. Then:

  * each address must be the start of a command of the codec;
  * the command before must lead there: by its length, by a label or a table in it, or as one of TRANSFERS, which go back or into another script. A command that waits comes
    again. Other objects can give an object a new script (a hit, a turn): then it has to be the start of a script in one of the tables, or where a script had stopped.

A number that the table of a `call_by` does not have leads the game itself out of the scripts; the summary lists these apart.

`--jobs` plays job lists of tools/emu/joblists instead (LIST#ID one job of it): there a level is gained, the party runs away, somebody is revived, and `credits` is the parade
at the end of the game. A folder that is there already keeps its results, so several calls with the same --out add up.

`cover` takes formations until each monster and each event of a battle is among them. The summary says how many commands ran, how many went on to the byte behind them
(their length is seen), and which commands of the scripts did not run.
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

import objlang as L             # noqa: E402
import objtree as T             # noqa: E402
from snesdis import profile     # noqa: E402

FETCH = 0xC20C4F
TRANSFERS = {"return", "end_lent", "resume_after_hit", "return_event", "call_event", "end", "member_turn", "monster_turn", "choose_action", "choose_other", "choose_enemy",
             "choose_special", "choose_thing", "show_members", "end_battle", "run_away", "level_up", "lead_battle"}
BY_NUMBER = ("call_by", "jump_by", "call_by_first", "jump_by_first", "create_own", "create_by_variables")
LUA = r"""
local seen, last = {}, {}
local function word(a) return emu.read(a, emu.memType.snesDebug) | emu.read(a + 1, emu.memType.snesDebug) << 8 end
emu.addMemoryCallback(function()
  local at = word(0x7E0060) | (word(0x7E0062) & 0xFF) << 16
  local who = word(0x7E0066)
  local k = (last[who] or -1) .. " " .. at
  seen[k] = (seen[k] or 0) + 1
  last[who] = at
end, emu.callbackType.exec, FETCH, FETCH)
emu.addEventCallback(function()
  local f = assert(io.open(OUT_PATH, "w"))
  for k, n in pairs(seen) do f:write(k, " ", n, "\n") end
  f:close()
end, emu.eventType.scriptEnded)
"""


def commands(rom):
    """{address: (Op, [where it can lead by itself])}"""
    out = {}
    for name, r in T.RANGES.items():
        items, bank = T.scans(rom)[name][0], r.first & 0xFF0000
        for a, i in items.items():
            if isinstance(i, L.Op):
                goals = [] if i.command.ends else [a + i.size]
                for _o, kind, k in i.pointers():
                    if kind == "script":
                        goals.append(i.values[k])
                    elif kind == "table" and i.command.name in ("call_by", "jump_by", "call_by_first", "jump_by_first"):
                        goals += items[i.values[k]].values
                out[bank | a] = i, [bank | g for g in goals]
    return out


def starts(rom):
    """All scripts that a table names, those lent to fighters, and the places behind a call."""
    out = set()
    for name, r in T.RANGES.items():
        bank = r.first & 0xFF0000
        for a, i in T.scans(rom)[name][0].items():
            if isinstance(i, L.List) and i.kind == "table":
                out |= {bank | v for v in i.values}
            elif isinstance(i, L.Op):
                if i.command.name in ("lend", "create_here"):
                    out.add(bank | i.field("script"))
                if "call" in i.command.name:
                    out.add(bank | a + i.size)
    return out


def cover(rom):
    """Formations until each monster and each event is among them, the ones with the most new things first."""
    import battlefile
    folder = T.B.assets_dir()
    sections = battlefile.parse(os.path.join(folder, "formations.txt"), {"formation": 512})["formation"]
    things = {}
    for n, s in sections.items():
        have = {v[0].split(",")[0].strip() for k, v in s.fields.items() if k.startswith("place")}
        if have:
            things[n] = have | ({"event " + s.fields["event"][0]} if "event" in s.fields else set())
    left, out = set().union(*things.values()), []
    while left:
        n = max(things, key=lambda x: (len(things[x] & left), -x))
        out.append(n)
        left -= things[n]
    return out


def jobs_for(rom, a):
    if a.jobs:
        out = []
        for part in a.jobs.split(","):
            path, _, one = part.partition("#")
            with open(os.path.join(_ROOT, path), encoding="utf-8") as f:
                out += [j for j in map(json.loads, filter(str.strip, f)) if one in ("", j["id"])]
        for j in out:
            j["state"] = j.get("state") and os.path.join(os.path.dirname(os.path.join(_ROOT, a.state)), j["state"])
        return out
    numbers = []
    for part in ([] if a.formations == "cover" else a.formations.split(",")):
        low, _, high = part.partition("-")
        numbers += range(int(low, 16), int(high or low, 16) + 1)
    out = []
    for i, n in enumerate(numbers or cover(rom)):
        members = ([0, 4, 3], [0, 1, 2], [0, 2, 3], [0, 1, 4], [0, 4, 2])[i % 5]
        out.append({"id": "%03X_%s" % (n, a.profile), "frames": a.frames, "seed": i + a.seed, "profile": a.profile,
                    "action": {"party": members, "level": {"all": 10 + i % 21}, "spells": "all", "flower": 99, "formation": "%03X" % n, "ground": "%02X" % (2 + i % 0x30),
                               "bag": ["%02X" % (0x60 + (i * 7 + k) % 0x29) for k in range(12)]}})
    return out


def play(number, a, queue, done):
    from snesdis.emu import jobs, mesen
    rom = os.path.join(_ROOT, a.rom)
    m = mesen.Mesen(os.path.join(_ROOT, a.out, "home%d" % number))
    jobs.use_rom(rom)
    m.load(rom)
    while True:
        job = queue.get()
        if job is None:
            break
        log = os.path.join(_ROOT, a.out, job["id"] + ".txt")
        script = m.load_script("objects", LUA.replace("OUT_PATH", '"%s"' % log.replace("\\", "/")).replace("FETCH", str(FETCH)))
        try:
            r = jobs.run_job(m, dict({"state": os.path.join(_ROOT, a.state)}, **job))
        except Exception as e:          # the emulator goes on with the next job; the summary shows this one
            r = {"id": job["id"], "error": repr(e)}
        m.remove_script(script)
        done.put(r)
    m.close()
    done.put(None)


def summary(rom, a):
    known, begins = commands(rom), starts(rom)
    faults, ran, length, places, given, strays = collections.Counter(), collections.Counter(), collections.Counter(), set(), 0, set()
    folder, files, fetches = os.path.join(_ROOT, a.out), 0, 0
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".txt"):
            continue
        files += 1
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            lines = [tuple(map(int, line.split())) for line in f]
        been = {was for was, _at, _n in lines}
        lost = {at for was, at, _n in lines if at not in known and was in known and known[was][0].command.name in BY_NUMBER}
        while True:                     # what an object reads after a number that is not in its table, until it is back in a script
            more = {at for was, at, _n in lines if was in lost and at not in known} - lost
            if not more:
                break
            lost |= more
        strays.update("%s: `%s` at %06X, by a number that the table does not have, to %06X" % (name, known[was][0].command.name, was, at)
                      for was, at, _n in lines if at in lost and was in known)
        for was, at, n in lines:
            fetches += n
            if at in lost or was in lost:
                continue
            if at not in known:
                faults["%s: no command begins at %06X (behind %06X)" % (name, at, max(was, 0))] += n
                continue
            op = known[at][0]
            ran[op.command.name] += n
            places.add(at)
            if was not in known or at == was:
                continue
            before, goals = known[was]
            if at == was + before.size:
                length[before.command.name] += n
            elif at in goals or before.command.name in TRANSFERS:
                pass
            elif at in begins or at in been:
                given += n
            else:
                faults["%s: `%s` at %06X leads to %06X" % (name, before.command.name, was, at)] += n
    stand = collections.Counter(op.command.name for op, _g in known.values())
    never = [c.name for c in L.COMMANDS if stand[c.name] and not ran[c.name]]
    unseen = [c.name for c in L.COMMANDS if ran[c.name] and not length[c.name]]
    print("%d battles, %d fetches of commands: %d faults; %d times an object got another script" % (files, fetches, sum(faults.values()), given))
    print("places of commands: %d of %d run" % (len(places), len(known)))
    for name, r in T.RANGES.items():
        mine = [x for x in known if r.first <= x < r.end]
        if mine:
            print("  %-10s %5d of %5d" % (name, len(places & set(mine)), len(mine)))
    print("kinds of commands in the scripts: %d; run: %d; gone on to the next one: %d" % (len(stand), len(stand) - len(never), len([n for n in stand if length[n]])))
    print("run, but never to the byte behind: " + ", ".join(unseen))
    print("not run: " + ", ".join(never))
    for text in sorted(strays):
        print("the game leaves the scripts, " + text)
    for text, n in faults.most_common(40):
        print("FAULT %s (%d times)" % (text, n))
    return int(bool(faults))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="build/objplay")
    ap.add_argument("--rom", default="baserom.sfc")
    ap.add_argument("--state", default="build/states/base/party.mss")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--frames", type=int, default=2400)
    ap.add_argument("--formations", default="cover")
    ap.add_argument("--jobs", help="job lists in place of formations: FILE or FILE#ID, with commas between")
    ap.add_argument("--profile", default="fight")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--summary", action="store_true", help="only look at what was played")
    a = ap.parse_args()
    rom = profile.current().read_rom()
    os.makedirs(os.path.join(_ROOT, a.out), exist_ok=True)
    if not a.summary:
        todo, queue, done, results = jobs_for(rom, a), mp.Queue(), mp.Queue(), []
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
    return summary(rom, a)


if __name__ == "__main__":
    sys.exit(main())
