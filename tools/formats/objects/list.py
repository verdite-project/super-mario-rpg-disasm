"""The objects of the maps with words for their numbers: figure and sprite, what their script does, how they are started (docs/actors.md).

    python tools/formats/objects/list.py show 010 [MAP ...]     the groups and objects of maps
    python tools/formats/objects/list.py figures                every figure that a map uses, with its sprite and how many objects have it
    python tools/formats/objects/list.py scripts                every script that an object of a map starts with, its word, and how many have it
    python tools/formats/objects/list.py stats                  counts
    python tools/formats/objects/list.py check                  every number has a word, every group is read to its last byte

A codec of the maps can take the words from words(), figures() and scripts(). The files of the sprites and scripts are not needed: all comes from the ROM.
"""
import argparse
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FORMATS = os.path.dirname(HERE)
for _p in (os.path.dirname(FORMATS), os.path.join(os.path.dirname(FORMATS), "game"), os.path.join(FORMATS, "sprites"), os.path.join(FORMATS, "script")):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402
import romdata                          # noqa: E402
import scriptlang                       # noqa: E402
import spritefiles                      # noqa: E402

GROUPS, FIGURES, SCRIPTS, NO_SPRITE = 0xD48000, 0xDDB800, 0xE10000, 0x3FF
Group = collections.namedtuple("Group", "kind speed bits meets stop figure script event start more objects")
Thing = collections.namedtuple("Thing", "x y height half way there figure script event inside")


def words():
    """{list: {number: word}} of names.txt"""
    out = collections.defaultdict(dict)
    with open(os.path.join(HERE, "names.txt"), encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            text = line.split("#")[0].partition(" ; ")[0].strip()
            if text:
                m = re.fullmatch(r"(\w+) (\d+) = (\w+)", text)
                if not m or int(m[2]) in out[m[1]]:
                    raise ValueError("names.txt:%d: %s" % (n, text))
                out[m[1]][int(m[2])] = m[3]
    return dict(out)


def groups(rom, number):
    """(number of the picture settings, [Group]) of a map; Actor_ReadGroup, Actor_ReadObject"""
    at, bank = romdata.flat(GROUPS), romdata.flat(GROUPS & 0xFF0000)
    a, end = (bank + romdata.word(rom, at + 2 * (number + i)) for i in (0, 1))
    if a == end:
        return None, []
    setting, a, out = rom[a], a + 1, []
    while a < end:
        b = rom[a:a + 8]
        kind, things = b[0] >> 4 & 3, []
        figure, script, event = (b[3] | b[4] << 8) >> 2 & 0x3FF, (b[4] | b[5] << 8) >> 4 & 0x3FF, b[6] | b[7] << 8
        for i in range((b[0] & 15) + 1):
            q = rom[a + 8 + 4 * i:a + 12 + 4 * i]
            f, s, e, inside = figure, script, event & 0xFFF, None
            if kind == 0:
                f, s, e = f + (q[0] & 7), s + (q[0] >> 3 & 3), e + (q[0] >> 5)
            elif kind == 1:
                inside = q[0]
            else:
                s, e = s + (q[0] & 15), (event & 0x1FF) + (q[0] >> 4)
            things.append(Thing(q[1] & 0x7F, q[2] & 0x7F, q[3] & 0x1F, q[2] >> 7, q[3] >> 5, q[1] >> 7, f, s, e, inside))
        out.append(Group(kind, b[1] & 7, b[1] >> 3, b[2], b[3] & 3, figure, script, event, b[7] >> 4, event >> 9 & 7 if kind == 2 else None, things))
        a += 8 + 4 * len(things)
    if a != end:
        raise ValueError("map %03X: the groups do not end where the next ones begin" % number)
    return setting, out


def figures(rom):
    """[(number of the sprite, word)] of the figures; a sprite without a word is sprite_NNN, none is `nothing`"""
    known, table = spritefiles.names(rom), romdata.flat(FIGURES)
    out = []
    for n in range(512):
        k = romdata.word(rom, table + 7 * n) & 0x3FF
        out.append((k, "nothing" if k == NO_SPRITE else known.get(("sprite", k), "sprite_%03x" % k)))
    return out


GOES = ("step", "walk", "move", "fly", "motion_chase")
CHANCE = ("turn_random", "random", "if_random2", "if_random3")


def does(ops):
    """What a script does, in a word: from the commands in it, not from their order"""
    names = [o.command.name for o in ops]
    has = lambda *some: any(n in some for n in names)                                       # noqa: E731
    starts = lambda *some: any(n.startswith(some) and n not in ("steps_on", "steps_off", "steps_always", "steps_moving") for n in names)      # noqa: E731
    hero = has("turn_to_hero", "turn_side", "motion_chase") or any(o.command.name in ("turn_to", "motion_to") and o.values["who"] == 0 for o in ops)
    if starts(*GOES):
        return "hunts" if hero else "wanders" if has(*CHANCE) else "walks"
    if starts("motion"):
        return "swings"
    if has("rise", "sink", "lift", "lower", "step_higher", "step_lower", "rise_result", "sink_result", "lift_result", "lower_result"):
        return "rises"
    if has("jump", "jump_sound"):
        return "jumps"
    if hero:
        return "watches"
    if starts("turn"):
        return "turns"
    if has("hide", "show"):
        return "blinks"
    if has("pose", "steps_always", "row", "row_add"):
        return "acts"
    return "stands" if not names or set(names) <= {"return", "in_front", "touches_set", "touches_add", "touches_drop", "ground_mode", "speed", "wait", "touch_on", "touch_off", "face_keep", "goto"} \
        else "works"


def scripts(rom):
    """[(address, word)] of the 1,024 scripts: <what it does>_<number>, one that only ends is `idle_<number>`"""
    bank, out = romdata.flat(SCRIPTS), []
    starts = [romdata.word(rom, bank + 2 * i) for i in range(1024)]
    for n, a in enumerate(starts):
        end = min((b for b in starts if b > a), default=0xBACC)
        ops = [o for _at, o in scriptlang.decode(rom[bank:bank + 0x10000], a, end, "action")] if a < end else []
        ops = [o for o in ops if isinstance(o, scriptlang.Op)]
        out.append((a, "%s_%03x" % ("idle" if not ops or ops[0].command.name == "return" else does(ops), n)))
    return out


def flags(names, value, count=8):
    return [names[i] for i in range(count) if value >> i & 1]


def show(rom, number):
    w, f, s = words(), figures(rom), scripts(rom)
    setting, all_groups = groups(rom, number)
    print("map %03X: %s" % (number, "no objects" if setting is None else "picture settings %d" % setting))
    n = 0
    for g in all_groups:
        print("  group %s: speed %d, starts by %s, stop %s, %s; meets %s%s" % (w["kind"][g.kind], g.speed, w["start"].get(g.start, "nothing"), w["stop"][g.stop],
              " ".join(flags({i - 3: t for i, t in w["bit"].items()}, g.bits, 5)) or "-", " ".join(flags(w["meets"], g.meets)) or "-", ", afterwards %d" % g.more if g.kind == 2 else ""))
        for t in g.objects:
            what = "battle %d" % t.event if g.kind == 2 else "event %03X" % t.event
            print("    %2d: x %3d y %3d height %2d%s way %d  %-28s %-14s %s%s%s" % (n, t.x, t.y, t.height, ".5" if t.half else "  ", t.way, "figure %d %s" % (t.figure, f[t.figure][1]), s[t.script][1], what,
                  "" if t.inside is None else ", holds %d" % t.inside, "" if t.there else ", not there at first"))
            n += 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("show", "figures", "scripts", "stats", "check"))
    ap.add_argument("maps", nargs="*")
    a = ap.parse_args()
    rom = profile.current().read_rom()
    if a.command == "show":
        for m in a.maps:
            show(rom, int(m, 16))
        return 0
    w, f, s = words(), figures(rom), scripts(rom)
    maps = [groups(rom, m)[1] for m in range(511)]
    everything = [(g, t) for gs in maps for g in gs for t in g.objects]
    if a.command == "figures":
        for n, c in sorted(collections.Counter(t.figure for _g, t in everything).items()):
            print("figure %3d sprite $%03X %-32s %3d objects" % (n, f[n][0], f[n][1], c))
    elif a.command == "scripts":
        for n, c in sorted(collections.Counter(t.script for _g, t in everything).items()):
            print("script $%03X %-14s %3d objects" % (n, s[n][1], c))
    else:
        missing = {"start %d" % g.start for g, _t in everything if g.start and g.start not in w["start"]} | {"kind %d" % g.kind for g, _t in everything if g.kind not in w["kind"]}
        if a.command == "stats":
            count = lambda values: ", ".join("%s %d" % q for q in collections.Counter(values).most_common())             # noqa: E731
            print("objects %d in %d groups on %d maps" % (len(everything), sum(map(len, maps)), sum(1 for m in maps if m)))
            print("kinds: " + count(w["kind"][g.kind] for g, _t in everything))
            print("starts by: " + count(w["start"].get(g.start, "nothing") for g, _t in everything))
            print("stop: " + count(w["stop"][g.stop] for g, _t in everything))
            print("bits: " + count(q for g, _t in everything for q in flags({i - 3: t for i, t in w["bit"].items()}, g.bits, 5)))
            print("meets: " + count(q for g, _t in everything for q in flags(w["meets"], g.meets)))
            print("scripts: " + count(s[t.script][1].rsplit("_", 1)[0] for _g, t in everything))
            print("figures used %d, of them without a word for the sprite: %d" % (len({t.figure for _g, t in everything}), len({t.figure for _g, t in everything if f[t.figure][1].startswith("sprite_")})))
            print("scripts used %d" % len({t.script for _g, t in everything}))
        if missing:
            print("no word: " + ", ".join(sorted(missing)))
            return 1
        print("objects of the maps: OK, %d objects" % len(everything))
    return 0


if __name__ == "__main__":
    sys.exit(main())
