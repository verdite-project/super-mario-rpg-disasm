"""romdata.py -- what the ROM says about the places and the members: ways out, floors with an event, where one arrives, the camera; levels, spells, bags.

    python tools/game/romdata.py            counts
    python tools/game/romdata.py 004        one map (hexadecimal), as numbers

Read by the emulator plug-in, saveslot.py and the makers of the job lists; it prints addresses, coordinates and numbers of events, nothing else of the game.

The tables, with the code that reads them:

    ways out   DD:0034 holds the address of 512 words, one for each map: the place of its records in bank DD; the next word is their end (C9:6CBC).
               +0 word: bits 0-8 the map it leads to (bits 0-11: a point of the world map when bit 14 is set), bit 11 the name of the place is shown,
               bit 12 with a height, bit 14 to the world map, bit 15 a row of squares: a byte with their number less one is behind the record,
               +2 bits 0-6 x, bit 7 half a height, +3 bits 0-6 y, +4 bits 0-4 height, bits 5-7 how high the place is;
               and, not in those to the world map, where one arrives (C0:324A): +5 x, +6 bits 0-6 y, bits 7: half a height, +7 bits 0-4 height, bits 5-7 the direction.
    floors     E0:E000 holds 512 words like them (C9:6DFA): one byte for the music, a word for the event of the map (C9:6E20), then records of 5 bytes:
               +0 word: bits 0-11 the event, bit 15 a row of squares as above; +2 to +4 as above.
    objects    D4:8000 holds 512 words (C0:9870): one byte, then groups: 8 bytes, of which +0 bits 0-3 how many follow less one and bits 4-5 the kind, +6 word, bits 0-11
               the event (kind 0, seen for the save blocks and the shops); then 4 bytes for each object: +1 bits 0-6 x, bit 7 it is there, +2 bits 0-6 y,
               +3 bits 0-4 height, bits 5-7 the direction.
    maps       DD:0030 holds the address of 512 records of 18 bytes (C0:1AE0): the edges of the picture, how the layers follow the camera (camera(), C0:1E47).
    members    FA:000C the experience a level needs, FA:000E what a level gives, FA:0020 the spell learnt with it (C2:DCD8, C2:DF6B, C2:E0A5).
"""
import collections
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MAPS, EVENTS = 0x200, 0x1000
EXITS, FLOORS, OBJECTS = 0x1D0034, 0x20E000, 0x148000                      # file offsets
SCRIPT_BANKS = (0x1E0000, 0x1F0000, 0x200000)           # DE, DF, E0: a table of words at the start of each (C0:B94C)
Exit = collections.namedtuple("Exit", "to world name x y z row ax ay az half way")
Floor = collections.namedtuple("Floor", "event x y z row")


def rom(path=None):
    with open(path or os.path.join(ROOT, "baserom.sfc"), "rb") as f:
        return f.read()


def flat(a):
    return a & 0x3FFFFF


def word(r, o):
    return r[o] | r[o + 1] << 8


def exits(r, n):
    """The ways out of map n"""
    bank = EXITS & 0xFF0000
    t = bank + word(r, EXITS) + 2 * n
    a, end, out = bank + word(r, t), bank + word(r, t + 2), []
    while a < end:
        v = word(r, a)
        world, row = v >> 14 & 1, v >> 15
        size = 5 if world else 8
        out.append(Exit(v & (0xFFF if world else 0x1FF), world, v >> 11 & 1, r[a + 2] & 0x7F, r[a + 3] & 0x7F, r[a + 4] & 0x1F, r[a + size] if row else None,
                        *((None,) * 5 if world else (r[a + 5] & 0x7F, r[a + 6] & 0x7F, r[a + 7] & 0x1F, r[a + 6] >> 7, r[a + 7] >> 5))))
        a += size + row
    if a != end:
        raise ValueError("map %03X: the ways out do not end where the next ones begin" % n)
    return out


def floors(r, n):
    """(music, event of the map or None, [Floor])"""
    bank = FLOORS & 0xFF0000
    a, end, out = bank + word(r, FLOORS + 2 * n), bank + word(r, FLOORS + 2 * n + 2), []
    if a == end:
        return None, None, out
    music, a = r[a], a + 1
    if a == end:
        return music, None, out
    event, a = word(r, a) & 0xFFF, a + 2
    while a < end:
        v = word(r, a)
        row = v >> 15
        out.append(Floor(v & 0xFFF, r[a + 2] & 0x7F, r[a + 3] & 0x7F, r[a + 4] & 0x1F, r[a + 5] if row else None))
        a += 5 + row
    if a != end:
        raise ValueError("map %03X: the floors do not end where the next ones begin" % n)
    return music, event, out


Thing = collections.namedtuple("Thing", "event kind x y z way there")


def objects(r, n, at=flat):
    """The objects of map n. at: where a moved ROM has a place of the original (the table and what it leads to move together)"""
    t = at(0xC00000 | OBJECTS) + 2 * n
    a, end, out = t & 0xFF0000 | word(r, t), t & 0xFF0000 | word(r, t + 2), []
    a += a != end
    while a < end:
        kind, event, count = r[a] >> 4 & 3, word(r, a + 6) & 0xFFF, (r[a] & 15) + 1
        a += 8
        for _ in range(count):
            out.append(Thing(event, kind, r[a + 1] & 0x7F, r[a + 2] & 0x7F, r[a + 3] & 0x1F, r[a + 3] >> 5, r[a + 1] >> 7))
            a += 4
    if a != end:
        raise ValueError("map %03X: the objects do not end where the next ones begin" % n)
    return out


def arrivals(r):
    """{map: [(x, y, height, half, direction)]}: where the ways out of all maps lead to"""
    out = collections.defaultdict(list)
    for n in range(MAPS - 1):
        for e in exits(r, n):
            p = (e.ax, e.ay, e.az, e.half, e.way)
            if not e.world and p not in out[e.to]:
                out[e.to].append(p)
    return dict(out)


def events(r):
    """[(place in the file, end)] of the 4096 events (C0:B94C). Many numbers share a script; an end is where the event with the next number begins, so it can lie before."""
    out = []
    for b in SCRIPT_BANKS:
        n = word(r, b) // 2
        at = [b + word(r, b + 2 * i) for i in range(n)] + [b + 0x10000]
        out += list(zip(at, at[1:]))
    return out


def monster_scripts(r):
    """Where the scripts of the 256 monsters begin (C2: the word at F9:0010 leads to their table)"""
    at = table(r, 0xF90010)
    return [(at & 0xFF0000) + word(r, at + 2 * n) for n in range(256)]


def script_end(r, a):
    """The end of a script behind which no other begins: the next table for a monster, else where the filling of the bank begins"""
    if a >> 16 == 0x39:
        return table(r, 0xF90012)
    end = (a | 0xFFFF) + 1
    while r[end - 1] == 0xFF:
        end -= 1
    return end + 1


def sent(r):
    """{map: [(x, y, height, half, direction)]}: squares that command 68 of an event goes to, the frequent ones first. The commands are not read one by one: every byte 68
    counts that has a map and a square behind it, so some of the places are none."""
    out = collections.defaultdict(collections.Counter)
    for a, end in events(r):
        o = r.find(0x68, a, max(a, end))
        while 0 <= o and o + 6 <= end:
            v = word(r, o + 1)
            if not v & 0x7600:
                out[v & 0x1FF][r[o + 3] & 0x7F, r[o + 4] & 0x7F, r[o + 5] & 0x1F, r[o + 4] >> 7, r[o + 5] >> 5] += 1
            o = r.find(0x68, o + 1, max(a, end))
    return {m: [p for p, _ in c.most_common()] for m, c in out.items()}


def homes(r):
    """{event: [map]}: the maps that start it, as their own event, from a floor, from an object"""
    out = collections.defaultdict(list)
    for n in range(MAPS - 1):
        _, own, fl = floors(r, n)
        for e in [own] * (own is not None) + [f.event for f in fl] + [t.event for t in objects(r, n) if t.kind == 0]:
            if n not in out[e]:
                out[e].append(n)
    return dict(out)


# ---- the camera of a map
def square(x, y, z=0, half=0):
    """Square and height, as ways out and command 68 have them -> x, y, height of the hero, 16 to a pixel (C0:32E5, C0:F62E; +5E of the hero is $30)"""
    return x << 9 | (y & 1) << 8, (y >> 1 << 8 | (y & 1) << 7) - 0x30, z << 8 | half << 7


def signed7(v):
    return (v & 0x7F) - 0x80 if v & 0x40 else v & 0x7F


def camera(r, n, x, y, z):
    """The words 40:2120, 2180, 21E0, 2240, 2122, 2182, 21E2, 2242 and four 0 (heights) for the hero at x, y, z: C0:1E47 with the record of the map (C0:1AE0)"""
    o = (EXITS & 0xFF0000) + word(r, 0x1D0030) + 18 * n
    edges = bool(r[o + 2] & 0x80)
    low = [(r[o + 2 + i] & 0x7F) << 8 for i in (0, 1)]
    high = [((r[o + 4 + i] & 0x7F) + 1) << 8 for i in (0, 1)]
    want = [x - 0x800, y - z - 0x750]
    if edges:
        want = [low[i] if want[i] < low[i] else min(want[i], high[i] - (0xF00, 0xD00)[i]) for i in (0, 1)]
    layers = [list(want)]
    for k in (0, 1):                                    # the other two layers
        out = []
        for i in (0, 1):
            shift, mode = signed7(r[o + 6 + 2 * k + i]) << 8, r[o + 0xB] >> 2 * (2 * k + i) & 3
            v = want[i]
            if mode:
                middle = (high[i] - low[i]) // 2 + low[i]
                d = v - middle
                size = abs(d) * 2 if mode == 1 else abs(d) >> (1 if mode == 2 else 2)
                v = middle + (size if d >= 0 else -size)
            out.append(v + shift)
        layers.append(out)
    main, second, third = layers
    return [v & 0xFFFF for v in (main[0], main[0], second[0], third[0], main[1], main[1], second[1], third[1], 0, 0, 0, 0)]


def objects_there(r):
    """The 428 bytes of 40:2D20 and the 32 of 40:3D80 at the start of a game: which objects of all maps are there (C0:9870)"""
    base = 0x140000                                     # bank D4: the table of maps at 8000
    y = word(r, base + 0x8000)
    first, second = [], []
    for i in range((y - 0x8000) // 2 - 1):
        end = word(r, base + 0x8002 + 2 * i)
        if y == end:
            continue
        y += 1
        while y < end:
            kind, count = r[base + y] & 0x30, (r[base + y] & 15) + 1
            y += 8
            for _ in range(count):
                first.append(r[base + y + 1] >> 7)
                if kind == 0x10:
                    second.append(1)
                y += 4
    return [bytes(sum(b << j for j, b in enumerate(bits[i:i + 8])) for i in range(0, len(bits), 8)).ljust(size, b"\0") for bits, size in ((first, 0x1AC), (second, 0x20))]


# ---- members and things
def table(r, a, at=flat):
    """The place in the file of a table whose address is the word at a, in the same bank. In a moved ROM the word has the new address already."""
    return flat(a & 0xFF0000 | word(r, at(a)))


def grown(r, n, record, level, spells=True, at=flat):
    """The record of member n (20 bytes) with this level: what the levels up to it give without the bonus (C2:DF49-C2:E05C), the experience it needs (C2:DCD8) and the
    spells learnt on the way (C2:E0A5). A level below the one of the record changes the number and the experience only."""
    b = bytearray(record)
    gives, needs, learns = table(r, 0xFA000E, at), table(r, 0xFA000C, at), table(r, 0xFA0020, at)
    hp = word(b, 3)
    for up in range(b[0] + 1, level + 1):
        o = gives + 15 * (up - 2) + 3 * n
        hp = min(999, hp + r[o])
        for i, v in enumerate((r[o + 1] >> 4, r[o + 1] & 15, r[o + 2] >> 4, r[o + 2] & 15)):
            b[6 + i] = min(255, b[6 + i] + v)
        s = r[learns + 5 * (up - 2) + n]
        if spells and s != 0xFF:
            b[0x10 + s // 8] |= 1 << s % 8
    b[0] = level
    b[1:5] = hp.to_bytes(2, "little") * 2
    b[0x0A:0x0C] = r[needs + 2 * level - 4:needs + 2 * level - 2] if level > 1 else b"\0\0"
    return bytes(b)


def bag(r, thing):
    """Which bag a thing goes into (C0:C555): 0 to wear, 1 to use, 2 of the story"""
    if r[table(r, 0xFA0004) + 18 * thing] & 3 != 3:
        return 0
    return 1 if word(r, table(r, 0xFA001C) + 2 * thing) else 2


def main():
    r = rom()
    if len(sys.argv) > 1:
        n = int(sys.argv[1], 16)
        print("ways out:", *exits(r, n), sep="\n  ")
        music, event, fl = floors(r, n)
        print("music %s, event of the map %s, floors:" % (music, event), *fl, sep="\n  ")
        print("objects:", *objects(r, n), sep="\n  ")
        print("arrivals:", arrivals(r).get(n))
        return
    ex = [exits(r, n) for n in range(MAPS - 1)]
    fl = [floors(r, n) for n in range(MAPS - 1)]
    arr = arrivals(r)
    print("maps with ways out: %d (%d ways, %d of them to the world map)" % (sum(1 for e in ex if e), sum(map(len, ex)), sum(x.world for e in ex for x in e)))
    print("maps with an event of their own: %d; floors with an event: %d on %d maps" % (sum(1 for f in fl if f[1] is not None), sum(len(f[2]) for f in fl), sum(1 for f in fl if f[2])))
    print("maps some way leads to: %d" % len(arr))
    things = [t for n in range(MAPS - 1) for t in objects(r, n)]
    print("objects: %d, %d of them there at the start of a game" % (len(things), sum(t.there for t in things)))


if __name__ == "__main__":
    main()
