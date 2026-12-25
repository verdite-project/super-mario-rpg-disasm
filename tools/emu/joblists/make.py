"""make.py -- writes the job lists of this directory from the tables of the ROM and from the rules below.

    python tools/emu/joblists/make.py [LIST...]

maps_a to _d     each map, entered at a square where the game puts the hero, with the event of the map; then the input profile `visit`
maps_still       the maps whose own event is a scene that does not end with control in the time, without that event
groups_a to _f   each formation of monsters; the members take the four choices in turn
skills           each spell of the members, each thing for a battle, each weapon; the ends of a battle: a level gained, run away, lost
pages            the shops, every entry of the shop and of the menu, the points of the world map, saving, and the scenes with a program of their own
events_a to _f   the scripts of the 4096 events, in groups on the map they belong to; a script that several numbers share is played once
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "game"))
import romdata                                                         # noqa: E402

RUNS = {"runs": True}
GROUPS = 0x39C000                  # 512 formations of 26 bytes
MAPS = 0x1FF                        # 1FF is no map: its place in the tables lies behind their end

# maps where the event of the map takes longer until the player has control, and the frames it took with the button A
SLOW = {0x00C: 273, 0x011: 333, 0x012: 324, 0x04C: 749, 0x04D: 233, 0x04E: 712, 0x06E: 621, 0x099: 333, 0x09E: 686, 0x0CE: 650, 0x0CF: 582, 0x0FF: 1261, 0x146: 793,
        0x14D: 569, 0x184: 794, 0x196: 379, 0x199: 1153, 0x1C6: 1270, 0x1D1: 578, 0x1D2: 638, 0x1D4: 1035, 0x1DC: 399}
# maps whose event is a scene without control, or one that leads to another map or back into itself, in 1500 frames
SCENES = {0x002, 0x00D, 0x00E, 0x00F, 0x018, 0x019, 0x01C, 0x01D, 0x036, 0x03D, 0x044, 0x045, 0x046, 0x047, 0x048, 0x049, 0x055, 0x063, 0x067, 0x078, 0x0CA, 0x0EE,
          0x0F9, 0x10A, 0x10D, 0x10F, 0x114, 0x13A, 0x15E, 0x160, 0x165, 0x177, 0x18E, 0x19F, 0x1AE, 0x1B7, 0x1B9, 0x1CF, 0x1E6, 0x1F0, 0x1F9, 0x1FA, 0x1FD}
CHOICES = ("special attack item defend", "defend special attack item", "attack item special defend", "item defend special attack")
OWN_SPELLS = {0: range(0, 6), 1: range(6, 12), 2: range(12, 16), 3: range(16, 21), 4: range(21, 27)}
HURT = {**{"%06X" % (0x7FF801 + 20 * n): "2800" for n in range(5)}, "7FF8B1": "28"}      # so that things and spells that heal have something to do
BAG = ["60", "61", "6C", "0E", "41", "5B", "77", "9B", "80"]
SHOPS, POINTS = 0x1A, 0x38          # shop 19 stands for the empty ones to 20; a point from 38 on starts the game anew
SHOP_KEYS = {"buy": "A A Down A Down A B B", "sell": "Down A A A Down A B B", "wear": "Down Down A A Down A B B", "equip": "Down Down Down A A A Down A B B B"}
MENU_KEYS = {"item": "A Down A A A Down A Down A B B B", "item2": "A Right A Y Select A B B", "status": "Down A A Down A Down A B B B", "special": "Down Down A A Right A A Down A B B B",
             "equip": "Down Down Down A A Down A A Right A A B B B", "story": "Up A Down A Right A B B", "switch": "Right A Down A Left A Y Down Y B B", "leave": "Down Up X"}
EASY = "001"                        # weak monsters
ALONE = "168"                       # one monster with 1000 of life: its rounds are short, and it lives long
# entries the menu has only with a flag: bits 0 to 3 of 7062 (C3:1572); the new one stands last
MORE_KEYS = {"map": ("70620", "Up A Right Down Left Up A B B"), "note": ("70621", "Up A Down A Right B B"), "order": ("70622", "Up A A Down Down A Right A Up B B"),
             "stars": ("70623", "Up A Right A B B")}
EVENTS, EACH = 6, 150               # events in a job, frames for each
LAST = set()


def job(i, action, frames, require, state="party", **more):
    d = {"id": i, "state": state + ".mss"}
    if action:
        d["action"] = action
    d.update({"frames": frames, "set": "forced"}, **more)
    d["require"] = require + [RUNS]
    return d


class Rom:
    def __init__(self):
        self.d = romdata.rom()
        self.arrivals, self.sent = romdata.arrivals(self.d), romdata.sent(self.d)

    def place(self, n):
        """The part of an action that brings the hero to the map: where a floor of another map leads, else where an event does, else beside an object, else the middle"""
        if self.arrivals.get(n):
            p = self.arrivals[n][0]
        elif self.sent.get(n):
            p = self.sent[n][0]
        else:
            t = [t for t in romdata.objects(self.d, n) if t.there]
            p = (min(t[0].x + 1, 127), t[0].y, t[0].z, 0, 7) if t else (10, 40, 0, 0, 7)
        x, y, z, half, way = p
        return {"warp": "%03X" % n, "at": [x, y], "z": z, "face": way, **({"half": 1} if half else {})}


def map_jobs(r):
    for n in range(MAPS):
        name = "%03X" % n
        scene = n in SCENES
        yield job("map_" + name, r.place(n), 900 if scene else max(480, SLOW.get(n, 0) + 150), [{"map": name} if scene else {"control": name}], profile="visit", input_after=100)


def still_jobs(r):
    for n in sorted(SCENES):
        yield job("still_%03X" % n, dict(r.place(n), **{"map event": False}), 420, [{"control": "%03X" % n}], profile="visit", input_after=100)


def group_jobs(r):
    d = r.d
    things_at = romdata.table(d, 0xFA0004)
    ids = [n for n in range(0x200) if d[GROUPS + 26 * n]]
    things = [n for n in range(0x60, 0xB0) if d[things_at + 18 * n] & 8]
    for i, n in enumerate(ids):
        bag = ["%02X" % things[(i + k) % len(things)] for k in (0, 17, 31)]
        yield job("group_%03X" % n, {"bag": bag, "formation": "%03X" % n, "ground": "%02X" % (i % 0x40)}, 1000, [{"formation": "%03X" % n}, {"command": 1}], profile="fight",
                  profile_opt={"choices": CHOICES[i % 4]})


def skill_jobs(r):
    for i in range(6):                                  # one spell for each member, so that each choice is that one
        for team in ((0, 1, 2), (0, 3, 4)):
            spells = {}
            for n in team:
                own = OWN_SPELLS[n]
                spells[str(n)] = "%08X" % int.from_bytes((1 << own[i % len(own)]).to_bytes(4, "little"), "big")
            yield job("spell_%d_%d" % (i, team[1]), {"party": order(team), "spells": spells,
                      "formation": ALONE}, 1700, [{"command": 2}, {"spent": 2}], profile="fight", profile_opt={"choices": "special", "first": 1, "mash": "Y Y A Left Up Right Down"})
    d = r.d
    at = romdata.table(d, 0xFA0004)
    things = [n for n in range(0x60, 0xB0) if d[at + 18 * n] & 8]
    for i in range(0, len(things), 2):
        some = ["%02X" % n for n in things[i:i + 2]]
        yield job("thing_" + some[0], {"poke": HURT, "bag": some, "formation": ALONE}, 1000, [{"command": 1}], profile="fight", profile_opt={"choices": "item", "first": 1})
    arms = [[n for n in range(0x25) if d[at + 18 * n] & 3 == 0 and d[at + 18 * n + 2] == 1 << k] for k in range(5)]
    for i in range(max(map(len, arms))):
        for team in ((0, 1, 2), (0, 3, 4)):
            if any(i < len(arms[n]) for n in team):
                wear = {str(n): ["%02X" % arms[n][i]] for n in team if i < len(arms[n])}
                yield job("weapon_%d_%d" % (i, team[1]), {"party": order(team), "wear": wear, "formation": ALONE},
                          1000, [{"command": 2}, {"hurt": 1}], profile="fight", profile_opt={"choices": "attack"})


def order(team):
    return [0] + [n for n in team[1:] + tuple(k for k in (1, 2, 3, 4) if k not in team)]


def end_jobs(r):
    """The ends of battles: a level gained by all, with each kind of bonus; run away; lost; won with full bags"""
    full = ["%02X" % n for n in range(0x60, 0x7D)] + ["%02X" % n for n in range(5, 0x23)]
    for i, n in enumerate((1, 3, 5, 7, 9, 11, 13, 15, 17, 19)):
        team = ((0, 1, 2), (0, 3, 4))[i % 2]
        need = romdata.word(r.d, romdata.table(r.d, 0xFA000C) + 2 * (n + 1) - 4) - 1      # one point of experience is missing
        short = {"%06X" % (0x7FF80A + 20 * k): need.to_bytes(2, "little").hex().upper() for k in range(5)}
        yield job("level_%02d" % n, {"party": order(team), "level": {"all": n}, "formation": EASY}, 1500, [{"won": True}, {"level": [0, n + 1]}], profile="fight",
                  profile_opt={"choices": "special attack", "mash": "A A A Right Left"}, late_pokes=[[80, a, h] for a, h in short.items()])
    yield job("run", {"formation": "0D2"}, 900, [{"command": 1}, {"control": True}], profile="fight", profile_opt={"choices": "run"})
    yield job("lost", {"poke": {"%06X" % (0x7FF801 + 20 * n): "0100" for n in range(5)}, "formation": "0D2"}, 1500, [{"command": 1}], profile="fight", profile_opt={"choices": "defend"})
    yield job("bags_full", {"bag": full, "formation": EASY}, 900, [{"won": True}], profile="fight", profile_opt={"choices": "attack"})


def page_jobs(r):
    def page(i, action, frames, keys, n, after=100, gap=36, stop=1, **more):
        return job(i, action, frames, [{"page": n}], profile="keys", input_after=after, profile_opt={"keys": keys, "gap": gap, **({"stop": 1} if stop else {})}, **more)
    for n in range(SHOPS):
        yield page("shop_%02X" % n, {"bag": BAG, "shop": "%02X" % n}, 480, "A A Down A A B B", 3)
    for name, keys in SHOP_KEYS.items():
        yield page("shop_" + name, {"bag": BAG, "shop": "01"}, 760, keys, 3)
    for name, keys in MENU_KEYS.items():
        yield page("menu_" + name, {"poke": HURT, "bag": BAG, "menu": 1}, 760, keys, 1)
    for name, (flag, keys) in MORE_KEYS.items():
        yield page("menu_" + name, {"bag": BAG, "flags": [flag], "menu": 1}, 760, keys, 1)
    for n in range(POINTS):
        yield page("world_%02X" % n, {"world": "%02X" % n}, 400, "Up Right Down Left A" if n % 2 else "Left Down Right Up A", 2, 130, 20)
    yield page("save", {"menu": 4}, 500, "A Down A A B", 4, 200)
    yield page("files", {"script": "4F00"}, 1500, "Down Up A A Right Down A A A Left Up A X Y Select Start A A A A", 0, 200, 24, 0)
    yield page("full", {"bag": ["%02X" % n for n in range(0x60, 0x7D)], "script": "4F05"}, 700, "A Down A A Up A B A A", 5, 120, 36, 0)
    yield page("full_worn", {"bag": ["%02X" % n for n in range(5, 0x23)], "script": "4F05"}, 700, "Down A A A Down A A B", 5, 120, 36, 0)
    yield page("lesson", {"script": "4F07"}, 1200, "", 7)
    yield page("stars", {"script": "4F08", "flags": ["70700"]}, 500, "A B", 8, 300)
    yield page("cart", {"script": "4F09"}, 5000, "", 9, 160, 12, 0)
    yield page("cart_way", {"script": "4F0B"}, 500, "", 11)
    yield page("title", {"script": "4F0E"}, 3500, "", 14)
    yield page("road", {"script": "4F0F"}, 500, "", 15)
    for n in range(7):
        yield page("star_%d" % n, {"script": "4E0D%02X" % n}, 600, "", 13)
    for n in range(3):
        yield page("flight_%d" % n, {"script": "4E10%02X" % n}, 700, "", 16)
    for n in (6, 10, 12):
        yield page("page_%02X" % n, {"script": "4E%02X00" % n}, 400, "A B", n)
    yield job("show", {"script": "FD67"}, 5000, [], profile="keys", input_after=200, profile_opt={"keys": "", "gap": 12})
    yield job("reload", {"script": "FD65"}, 500, [{"control": True}])


def event_jobs(r):
    """Groups of scripts with the same map. A script without a map of its own goes to the map of the number before it"""
    d, home, first, groups = r.d, romdata.homes(r.d), {}, {}
    last = 0x10
    for n, (a, _end) in enumerate(romdata.events(d)):
        if n in home and home[n][0] < MAPS:
            last = min(home[n])
        if a in first or d[a] in (0xFE, 0xFF):
            continue
        first[a] = n
        groups.setdefault(last, []).append(n)
    for at, them in sorted(groups.items()):
        alone = [n for n in them if n in LAST]
        rows = [[n] for n in alone]
        rest = [n for n in them if n not in LAST]
        rows += [rest[i:i + EVENTS] for i in range(0, len(rest), EVENTS)]
        for row in rows:
            hard = row[0] in LAST
            yield job("event_%03X" % row[0], dict(r.place(at), **{"map event": False, "events": ["%03X" % n for n in row], "each": 700 if hard else EACH}), 900 if hard else 200 + 260 * len(row),
                      [{"started": len(row)}] if row[0] not in LAST else [{"started": 1}], profile="scene", profile_opt={"choices": "defend attack"}, input_after=100)


def write(name, jobs):
    jobs = list(jobs)
    with open(os.path.join(HERE, name + ".jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for j in jobs:
            f.write(json.dumps(j) + "\n")
    print("%-12s %4d jobs %7d frames" % (name, len(jobs), sum(j["frames"] for j in jobs)))


def parts(name, jobs, n):
    """The jobs in n files, dealt out in turn, so that each file has some of every kind"""
    jobs = list(jobs)
    for i in range(n):
        write(name + "_" + "abcdefghijklmnop"[i], jobs[i::n])


LISTS = {
    "maps": lambda r: parts("maps", map_jobs(r), 4),
    "maps_still": lambda r: write("maps_still", still_jobs(r)),
    "groups": lambda r: parts("groups", group_jobs(r), 6),
    "skills": lambda r: write("skills", [*skill_jobs(r), *end_jobs(r)]),
    "pages": lambda r: write("pages", page_jobs(r)),
    "events": lambda r: parts("events", event_jobs(r), 6),
}


def main():
    r = Rom()
    for name in sys.argv[1:] or LISTS:
        LISTS[name](r)


if __name__ == "__main__":
    main()
