"""What the generic tools ask the codec of the sound (toolkit/snesdis/codec/registry.py)."""
import bisect
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import soundlayout as L             # noqa: E402
from snesdis import profile         # noqa: E402

whole = True
TABLES = {L.SETS: ("effect_sets", 3), L.PRIORITY_SETS: ("priority_sets", 3), L.SAMPLE_TABLE: ("sample_table", L.SAMPLES), L.SONG_TABLE: ("song_table", L.SONGS)}


def fields(rom, data):
    """[(offset, (start of a range, offset in it), form)] of the addresses in a table. An entry that leads out of the pools
    is none: song 0, sample 10 to 15, set 0."""
    starts = sorted(a for pool in L.pool_windows(rom) for _n, a, _b in pool)
    out = []
    for at in range(0, len(data), 3):
        target = int.from_bytes(data[at:at + 3], "little")
        if any(a <= target < b for a, b in L.POOLS):
            begin = starts[bisect.bisect_right(starts, target) - 1]
            out.append((at, (begin, target - begin), "ptr24"))
    return out


def pointer_fields(rom):
    return [(base + at, begin + offset, "sound: " + name, form) for base, (name, count) in TABLES.items()
            for at, (begin, offset), form in fields(rom, rom[L.offset(base):L.offset(base) + 3 * count])]


def edited_fields(address, data, _tree):
    return fields(profile.current().read_rom(), data) if address in TABLES else []
