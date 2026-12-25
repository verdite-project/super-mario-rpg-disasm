"""Where the sound lies in the ROM, and what is one object there.

The tables have a place each. The objects lie in three pools without gaps; an object may lie over a bank edge. A pool keeps
its place: in an edited build its objects are laid out anew, and the tables get their addresses.
"""


class SoundError(Exception):
    pass


BANK = 0x10000
SETS, PRIORITY_SETS, SET_ENTRIES = 0xC40921, 0xC4092A, 3        # entry 0 leads to an address that is no ROM
PROGRAM, PROGRAM_END = 0xC40D0D, 0xC42333                       # a word with the length, then the program
PROGRAM_ORG, PROGRAM_LIMIT = 0x0200, 0x1824                     # sound memory: its place, and the first variable behind it
SAMPLES = 116
SAMPLE_TABLE, SAMPLE_LOOPS, SAMPLE_ENVELOPES, SAMPLE_TUNINGS = 0xC42333, 0xC4248F, 0xC42577, 0xC4265F
SONG_COUNT, SONG_TABLE = 0xC42747, 0xC42748
SONGS = 74                                                      # with song 0, which is none
EFFECT_SETS = ("effects_field", "effects_battle")
PRIORITIES = ("priorities_field", "priorities_battle")
EFFECT_SET_SIZE, PRIORITY_SIZE = 0x1600, 0x80
POOLS = ((0xC42826, 0xC94000), (0xD46000, 0xD48000), (0xDC8000, 0xDCEA00))
COMMON = tuple(range(10))                                       # C4:0915: always in the sound memory


def offset(addr):
    return addr & 0x3FFFFF


def long(rom, at):
    return int.from_bytes(rom[at:at + 3], "little")


def sample_size(rom, addr):
    at = offset(addr)
    return 2 + int.from_bytes(rom[at:at + 2], "little")


def objects(rom):
    """[[(name, address)] for each pool], in the order of the ROM. Behind the last one of a pool: its spare bytes."""
    found = [(long(rom, offset(SETS) + 3 * (i + 1)), n) for i, n in enumerate(EFFECT_SETS)]
    found += [(long(rom, offset(PRIORITY_SETS) + 3 * (i + 1)), n) for i, n in enumerate(PRIORITIES)]
    found += [(long(rom, offset(SONG_TABLE) + 3 * i), "song_%02d" % i) for i in range(1, SONGS)]
    samples = {}
    for i in range(SAMPLES):
        addr = long(rom, offset(SAMPLE_TABLE) + 3 * i)
        if addr >> 16:
            samples[addr] = "sample_%03d" % i
    found += [(a, n) for a, n in samples.items()]
    out = [[] for _ in POOLS]
    for addr, name in sorted(found):
        for pool, (a, b) in zip(out, POOLS):
            if a <= addr < b:
                pool.append((name, addr))
                break
        else:
            raise SoundError("%s lies at %06X, outside of the ranges of the sound" % (name, addr))
    for pool, (_a, _b) in zip(out, POOLS):
        name, addr = pool[-1]
        pool.append(("spare_%02x" % (_a >> 16), addr + sample_size(rom, addr)))
    return out


def tables():
    """[(name, address, end)] of the ranges with a place of their own."""
    return [("effect_sets", SETS, SETS + 3 * SET_ENTRIES), ("priority_sets", PRIORITY_SETS, PRIORITY_SETS + 3 * SET_ENTRIES),
            ("program", PROGRAM, PROGRAM_END), ("sample_table", SAMPLE_TABLE, SAMPLE_TABLE + 3 * SAMPLES),
            ("sample_loops", SAMPLE_LOOPS, SAMPLE_LOOPS + 2 * SAMPLES), ("sample_envelopes", SAMPLE_ENVELOPES, SAMPLE_ENVELOPES + 2 * SAMPLES),
            ("sample_tunings", SAMPLE_TUNINGS, SAMPLE_TUNINGS + 2 * SAMPLES), ("song_table", SONG_TABLE, SONG_TABLE + 3 * SONGS)]


def cut(name, a, b):
    """[(name, address, end)]: one piece for each bank."""
    out, part = [], 0
    while a < b:
        e = min(b, (a // BANK + 1) * BANK)
        out.append((name + ("" if a // BANK == (b - 1) // BANK and not part else "abc"[part]), a, e))
        a, part = e, part + 1
    return out


def pool_windows(rom):
    """[[(name, address, end)] for each pool]."""
    out = []
    for pool, (_a, end) in zip(objects(rom), POOLS):
        edges = [addr for _n, addr in pool] + [end]
        out.append([w for (name, a), b in zip(pool, edges[1:]) for w in cut(name, a, b)])
    return out


def windows(rom):
    return tables() + [w for pool in pool_windows(rom) for w in pool]
