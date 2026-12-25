"""Saved games in a battery file (32 KB): show them, make them from a few lines of text, and prove their layout on the running game.

    python tools/game/saveslot.py show FILE.srm                  every slot with a right checksum
    python tools/game/saveslot.py make TEXT.txt FILE.srm [SLOT]  a saved game from a description, into slot 1-4 (1); the other slots of an existing file stay
    python tools/game/saveslot.py prove                          the layout on the running game (needs the state party of docs/emulator-runs.md; half a minute)

The description, one thing on a line; all numbers of maps, things and flags are hexadecimal, `#` begins a remark, what is not said is as at the start of a game:

    map 010               at 10 95 [z 3] [half] [face 7]      (at stands on the same line; the square as the ways out of maps have it, tools/game/romdata.py)
    party 0 4 3           0 is the hero, always first
    level 0 12            a member and a level; `level all 20`. With what the levels give without the bonus, and the spells
    wear 0 05 41 60       weapon, armor, accessory (FF: nothing)
    bag 60 61 0A          each goes where its kind belongs
    coins 500             frogs 10          flower 40 (now and at most)
    flags 70442 -70430    bits of 7040-709F; `byte 70DF 02` sets one of 7000-70FF
    name PLAYER

**The file** (40:0000-1FFF of the BW-RAM, all that keeps its content is in it): slot n from 40:0800 * n, 0-3. 40:07FE number of the slot used last, FF none; 40:07FF sound, 0 or 1 (C3:4CD3);
both lie in the first slot behind what its checksum covers.

**A slot** is the memory 7F:F800-FFFD as it is (C3:4B70), and comes back so (C3:4C99):

    +000   FF: the slot is empty (C3:4C4A writes that into a slot with a wrong checksum). Else the level of the hero:
    +000   five records of 20 bytes, hero 0, 1, 2, 3, 4: level, life, most life (words), speed, attack, defence, attack and defence of spells, experience (word),
           weapon, armor, accessory, a byte, four bytes with a bit for each spell known
    +064   30 things to wear, +082 30 to use, +0A0 15 of the story; FF is an empty place (C0:C555)
    +0AF   coins (word), +0B1 points for spells now, +0B2 at most, +0B3 the other coins (word), +0B5 the name, eight letters
    +0BD   16 bytes: the last variables of the monsters' scripts; +0CD the best time in the mine cart (word, FFFF before the first ride); +0CF how the pattern behind the menu moves
    +3C0   what C0:0B43 puts there and C0:0C4E, C0:0D31 fetch: map (word), number of members, five members, 3176, 7E:0330, 0334, 0335, 0336, 0333, a byte, direction,
           x, y, height of the hero (words, 16 to a pixel), a word, camera (romdata.camera, 12 words)
    +3F0   40:3000-30FF, the words and flags of the events (the scripts call them 7000-70FF): so +4C5 and +4CF, which the menu shows, are 70D5 and 70DF
    +4F0   40:2D20-2ECB, a bit for each object of all maps: it is there. +69C 40:3D80-3D9F, one for each object of kind 1: it has something inside; +6BC 40:3DA0-3DAF and +6CC 40:3DB0-3DBF,
           changes of the ground
    +7FC   the sum of the bytes before it, all bits turned round (word)

prove   1. The game saves by its own menu page; the slot is what the RAM cells above hold, byte by byte, and its checksum is right by the rule.
        2. A file made from a description is loaded with inputs/load.inp; then map, place, party, levels, things, flags are what the description says.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import romdata                                          # noqa: E402

SIZE, SLOT, SLOTS, SUM = 0x8000, 0x800, 4, 0x7FC
LAST, NEW_GAME = 0x7FE, 0xFA0000                        # the word at FA:0000: the records of a new game (C0:0817 on), 181 bytes
RECORD, BAGS, COINS, FLOWER, FROGS, NAME = 20, ((0x64, 30), (0x82, 30), (0xA0, 15)), 0xAF, 0xB1, 0xB3, 0xB5
WHERE, CELLS, OBJECTS, OTHERS = 0x3C0, 0x3F0, 0x4F0, 0x69C


def checksum(slot):
    return ~sum(slot[:SUM]) & 0xFFFF


def right(slot):
    return slot[0] != 0xFF and slot[SUM] | slot[SUM + 1] << 8 == checksum(slot)


def words(values):
    return b"".join((v & 0xFFFF).to_bytes(2, "little") for v in values)


def make(r, lines):
    s = bytearray(SLOT)
    base = romdata.table(r, NEW_GAME)
    s[:NAME] = r[base:base + NAME]
    s[NAME:NAME + 8] = b"A".ljust(8)
    s[0xCD:0xD0] = b"\xFF\xFF\xFF"
    party, where, cells, levels, worn = [0], None, bytearray(0x100), [], []
    for text in lines:
        q = text.split("#")[0].split()
        if not q:
            continue
        key, v = q[0], q[1:]
        if key == "map":
            n = int(v[0], 16)
            at = {"z": 0, "face": 7}
            k = v.index("at")
            x, y = int(v[k + 1]), int(v[k + 2])
            for name in at:
                if name in v:
                    at[name] = int(v[v.index(name) + 1])
            where = n, x, y, at["z"], int("half" in v), at["face"]
        elif key == "party":
            party = [int(a) for a in v]
        elif key == "level":
            levels += [(m, int(v[1])) for m in (range(5) if v[0] == "all" else (int(v[0]),))]
        elif key == "wear":
            worn += [(int(v[0]), i, int(a, 16)) for i, a in enumerate(v[1:])]
        elif key == "bag":
            for a in v:
                o, size = BAGS[romdata.bag(r, int(a, 16))]
                free = s.find(0xFF, o, o + size)
                if free < 0:
                    raise ValueError("no room for thing %s" % a)
                s[free] = int(a, 16)
        elif key == "coins":
            s[COINS:COINS + 2] = words([int(v[0])])
        elif key == "frogs":
            s[FROGS:FROGS + 2] = words([int(v[0])])
        elif key == "flower":
            s[FLOWER:FLOWER + 2] = bytes((int(v[0]),)) * 2
        elif key == "flags":
            for a in v:
                c, bit = int(a.lstrip("-")[:-1], 16) - 0x7000, 1 << int(a[-1])
                cells[c] = cells[c] & ~bit if a[0] == "-" else cells[c] | bit
        elif key == "byte":
            cells[int(v[0], 16) - 0x7000] = int(v[1], 16)
        elif key == "name":
            s[NAME:NAME + 8] = " ".join(v).encode("ascii")[:8].ljust(8)
        else:
            raise ValueError("what is %r?" % text)
    if where is None or party[:1] != [0] or not set(party) <= set(range(5)) or len(set(party)) != len(party):
        raise ValueError("a description needs a map with a square, and a party that begins with 0")
    for m, level in levels:
        s[RECORD * m:RECORD * (m + 1)] = romdata.grown(r, m, s[RECORD * m:RECORD * (m + 1)], level)
    for m, i, thing in worn:
        s[RECORD * m + 0xC + i] = thing
    n, x, y, z, half, face = where
    pos = romdata.square(x, y, z, half)
    s[WHERE:WHERE + 0x10] = words([n]) + bytes([len(party)]) + bytes(party).ljust(5, b"\0") + bytes((0, 0, 0, 0xFF, 0, 0x7F, 0, face))
    s[WHERE + 0x10:CELLS] = words(list(pos) + [0] + romdata.camera(r, n, *pos))
    s[CELLS:OBJECTS] = cells
    first, second = romdata.objects_there(r)
    s[OBJECTS:OBJECTS + len(first)] = first
    s[OTHERS:OTHERS + len(second)] = second
    s[SUM:SUM + 2] = words([checksum(s)])
    return bytes(s)


def empty_file():
    d = bytearray(SIZE)
    for n in range(SLOTS):
        d[SLOT * n] = 0xFF
    d[LAST] = 0xFF
    return d


def put(d, n, slot):
    d[SLOT * n:SLOT * n + LAST] = slot[:LAST]
    d[LAST] = n


def show(d):
    for n in range(SLOTS):
        s = d[SLOT * n:SLOT * (n + 1)]
        if s[0] == 0xFF:
            print("slot %d: empty" % (n + 1))
        elif not right(s):
            print("slot %d: wrong checksum" % (n + 1))
        else:
            w = [int.from_bytes(s[WHERE + i:WHERE + i + 2], "little") for i in range(0, 0x30, 2)]
            print("slot %d: map %03X, place %04X %04X %04X, direction %d, party %s" % (n + 1, w[0], w[8], w[9], w[10], s[WHERE + 0xF], " ".join(map(str, s[WHERE + 3:WHERE + 3 + min(5, s[WHERE + 2])]))))
            print("        levels %s, coins %d, frogs %d, points %d of %d, things %s" % (
                " ".join(str(s[RECORD * m]) for m in range(5)), s[COINS] | s[COINS + 1] << 8, s[FROGS] | s[FROGS + 1] << 8, s[FLOWER], s[FLOWER + 1],
                " ".join("%02X" % v for o, size in BAGS for v in s[o:o + size] if v != 0xFF) or "none"))
            print("        flags %s" % (" ".join("%04X%d" % (0x7040 + i, b) for i in range(0x60) for b in range(8) if s[CELLS + 0x40 + i] >> b & 1) or "none"))


# ---- the proof
# where the game takes a byte of the slot from (C0:0B43): place in the slot, address, bytes
SOURCES = ((0x3C0, 0x3030, 8), (0x3C8, 0x3176, 1), (0x3C9, 0x7E0330, 1), (0x3CA, 0x7E0334, 3), (0x3CD, 0x7E0333, 1), (0x3D0, 0x402000, 6),
           *((0x3D8 + 8 * i + 2 * k, 0x402120 + 0x60 * k + 2 * i, 2) for i in range(3) for k in range(4)),
           (0x3F0, 0x403000, 0x100), (0x4F0, 0x402D20, 0x1AC), (0x69C, 0x403D80, 0x40))
DESCRIPTION = """map 004 at 4 95
party 0 4 3 1
level all 12
level 2 15
wear 0 05 41
bag 60 61 80 05
coins 321
frogs 7
flower 40
name TESTER"""


def emulator(home, sram=None):
    sys.path[:0] = [os.environ.get("SNESDIS_TOOLKIT") or os.path.join(ROOT, "toolkit")]
    os.environ.setdefault("GAME_PROFILE", os.path.join(ROOT, "game.toml"))
    from snesdis.emu import mesen
    from snesdis.emu.game import GAME
    image = os.path.join(ROOT, "baserom.sfc")
    GAME.use_rom(image, None)
    home = os.path.join(ROOT, "build", "saveslot", home)
    os.makedirs(home, exist_ok=True)
    m = mesen.Mesen(home)
    m.load(image, sram=sram)
    return m, GAME


def saved():
    m, game = emulator("saved")
    m.load_state(os.path.join(ROOT, "build", "states", "base", "party.mss"))
    m.run(lambda m, f: m.set_input([]), 5)
    w = m.ram()
    from snesdis.emu.ram import get
    want = bytearray(w[0x1F800:0x20000])
    for o, a, n in SOURCES:
        want[o:o + n] = get(w, a, n).to_bytes(n, "little")
    want[0x3CF] = get(w, 0x402008) & 7
    want[SUM:SUM + 2] = words([checksum(want)])
    game.start(m, game.compile_action({"menu": 4}))

    def frame(m, f):
        game.advance(m, m.ram())
        m.set_input(["A"] if 130 <= f < 134 else [])
    m.run(frame, 220)
    d = bytes(m.ram().bwram)
    m.close()
    # C0:0B43 leaves out +3CE and +3D6; the last two bytes of 7F are not written
    bad = [i for i in range(LAST) if d[i] != want[i]]
    print("saved by the game: checksum %s; %d of %d bytes are what the memory holds%s" % (
        "right" if right(d) else "WRONG", LAST - len(bad), LAST, "; others at " + " ".join("%03X" % i for i in bad[:20]) if bad else ""))
    return int(bool(bad) or not right(d))


def loaded():
    r = romdata.rom()
    slot = make(r, DESCRIPTION.splitlines())
    d = empty_file()
    put(d, 0, slot)
    path = os.path.join(ROOT, "build", "saveslot", "made.srm")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(d)
    m, game = emulator("loaded", path)
    from snesdis.emu import inputs
    source = inputs.InputSource.from_file(os.path.join(ROOT, "inputs", "load.inp"))
    m.run(lambda m, f: m.set_input(inputs.mask_to_names(source.next(None)[0] or 0)), source.total_frames())
    w = m.ram()
    from snesdis.emu.ram import get
    m.close()
    checks = {"control": game.ready(w), "members, things, coins, name": w[0x1F800:0x1F800 + 0xBD] == slot[:0xBD]}
    for name, o, a, n in (("map and party", 0x3C0, 0x3030, 8), ("place", 0x3D0, 0x402000, 6), ("camera", 0x3D8, 0x402120, 2), ("objects", 0x4F0, 0x402D20, 0x1AC), ("changes of the ground", 0x6BC, 0x403DA0, 0x20)):
        checks[name] = get(w, a, n) == int.from_bytes(slot[o:o + n], "little")
    for name, good in checks.items():
        print("loaded from a made file: %-30s %s" % (name, "right" if good else "WRONG"))
    return int(not all(checks.values()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("show", "make", "prove"))
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    if a.what == "show":
        with open(a.args[0], "rb") as f:
            show(f.read())
    elif a.what == "make":
        with open(a.args[0]) as f:
            slot = make(romdata.rom(), f.read().splitlines())
        d = empty_file()
        if os.path.exists(a.args[1]):
            with open(a.args[1], "rb") as f:
                d = bytearray(f.read())
        put(d, int(a.args[2]) - 1 if len(a.args) > 2 else 0, slot)
        with open(a.args[1], "wb") as f:
            f.write(d)
        show(d)
    elif a.args:
        return {"saved": saved, "loaded": loaded}[a.args[0]]()
    else:                                               # one emulator in a process
        import subprocess
        runs = [subprocess.Popen([sys.executable, os.path.abspath(__file__), "prove", k]) for k in ("saved", "loaded")]
        return max([p.wait() for p in runs])


if __name__ == "__main__":
    sys.exit(main())
