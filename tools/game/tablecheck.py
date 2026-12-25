"""Does every pointer of every table lead to the same thing in a moved ROM?

    python tools/game/tablecheck.py --rom build/x/pad/smrpg.sfc [--rom ...] [-v]

No emulator: a table has records that no job of the emulator reads, and this looks at all of them. For each word in data that is an address (shift-fields.tsv beside the ROM), it goes
where the moved ROM's own word leads and compares what lies there with what lies at the address in the original, up to the next thing that has a pointer or a label, 64 bytes at least.
Words in there that are addresses themselves are compared by the place they mean; operands of code are left to the build, which checks each of them. Then the lengths: a table of 16 words or more whose next word would be an address in the same range
too, and that ends neither where its first target begins nor at a label, is named; it may be longer than the database knows, and its last records would then keep old addresses.
"""
import argparse
import bisect
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(HERE))
if os.path.join(_ROOT, "tools") not in sys.path:
    sys.path.append(os.path.join(_ROOT, "tools"))
DATA = ("ptr16", "ptr24", "codec16", "codec24", "packed24", "jumptable", "jumptab")
ONE = ("branch8", "imm-bank", "mvn-bank", "imm-lo", "imm-hi")
VECTORS = range(0x7FE4, 0x8000)         # they lead into bank 00, which shows C0:0000 at 8000
CHECKSUM = range(0x7FDC, 0x7FE0)
SHOWN = 20


def show(o):
    return "%02X:%04X" % (0xC0 | o >> 16, o & 0xFFFF)


def fields_of(folder):
    """{file offset in the original: bytes of the address} of the words in data; the same of the addresses in code, which the build has checked"""
    out, code = {}, {}
    with open(os.path.join(folder, "shift-fields.tsv"), encoding="utf-8") as f:
        for line in f:
            t = line.split("\t")
            if len(t) > 2 and t[2] in DATA and ":" in t[1]:
                out[int(t[1].replace(":", ""), 16) & 0x3FFFFF] = 3 if t[2].endswith("24") else 2
            elif len(t) > 2 and ":" in t[1]:
                code[int(t[1].replace(":", ""), 16) & 0x3FFFFF] = 1 if t[2] in ONE else 3 if t[2] in ("jump24", "long") else 2
    return out, code


def check(base, path, verbose):
    from snesdis.emu.wramptr import ShiftMap
    folder = os.path.dirname(os.path.abspath(path))
    sm, (fields, code) = ShiftMap(os.path.join(folder, "shift-map.tsv")), fields_of(folder)
    with open(path, "rb") as f:
        rom = f.read()
    word = lambda data, o, n, bank: int.from_bytes(data[o:o + n], "little") & 0x3FFFFF if n == 3 else bank << 16 | int.from_bytes(data[o:o + 2], "little")
    goals, wrong, closed, compared, moved = {}, [], [], 0, 0
    for o, n in fields.items():
        goals[o] = word(base, o, n, o >> 16) & (0x7FFF if o in VECTORS else 0x3FFFFF)
    ends = sorted(set(goals.values()) | {p[1] for p in sm.pieces} | {p[0] for p in sm.pieces})
    at, operands = sorted(fields), sorted(code)
    for o, n in fields.items():
        new = sm.off(o)
        a = goals[o]
        if new is None:
            wrong.append("%s: the word itself has no place in the moved ROM" % show(o))
            continue
        # the bank of a word is that of the table: a table and what it names stay in one bank
        b = word(rom, new, n, new >> 16) & (0x7FFF if o in VECTORS else 0x3FFFFF)
        moved += a != b
        if b != sm.off(a) and b == sm.image_end(0xC00000 | a):
            closed.append(o)                        # the end of what lies in front: a record without anything in it
            continue
        last = max(ends[bisect.bisect_right(ends, a)] if bisect.bisect_right(ends, a) < len(ends) else a + 64, a + 1)
        x, y = bytearray(base[a:last]), bytearray(rom[b:b + last - a])
        for z in CHECKSUM:
            if a <= z < last:
                x[z - a] = y[z - a] = 0
        i = bisect.bisect_left(at, a - 2)
        while i < len(at) and at[i] < last:         # addresses in there: by the place they mean
            q, k = at[i], fields[at[i]]
            i += 1
            if q + k <= a or q < a or q + k > last:
                for z in range(max(q, a), min(q + k, last)):
                    x[z - a] = y[z - a] = 0
                continue
            v = word(rom, b + q - a, k, b >> 16) & (0x7FFF if q in VECTORS else 0x3FFFFF)
            if v in (sm.image(0xC00000 | goals[q]), sm.image_end(0xC00000 | goals[q])):
                x[q - a:q - a + k] = y[q - a:q - a + k] = bytes(k)
        for i in range(bisect.bisect_left(operands, a - 2), bisect.bisect_left(operands, last)):
            for z in range(max(operands[i], a), min(operands[i] + code[operands[i]], last)):
                x[z - a] = y[z - a] = 0
        compared += last - a
        if x != y:
            k = next(k for k in range(len(x)) if k >= len(y) or x[k] != y[k])
            wrong.append("%s: %s leads to %s in the moved ROM; byte %d of %d differs" % (show(o), show(a), show(b), k, last - a))
    print("%s: %d addresses in data, %d of them changed; %d bytes compared where they lead; %d wrong" % (path, len(fields), moved, compared, len(wrong)))
    alone = [o for o in closed if goals.get(o + 2, goals[o]) != goals[o]]
    print("  %d of them name the end of what lies in front of them, not the next thing%s" % (len(closed), "; NOT as the last of a table: " + ", ".join(map(show, alone)) if alone else ", each as the last of a table"))
    for w in wrong[:None if verbose else SHOWN]:
        print("  " + w)
    return len(wrong)


def longer(base, fields, known):
    """Tables that may go on behind the last word that the database knows."""
    out, at = [], sorted(o for o, n in fields.items() if n == 2)
    i = 0
    while i < len(at):
        j = i + 1
        while j < len(at) and at[j] == at[j - 1] + 2:
            j += 1
        if j - i >= 16:
            end = at[j - 1] + 2
            goals = [int.from_bytes(base[o:o + 2], "little") for o in at[i:j]]
            nxt = int.from_bytes(base[end:end + 2], "little")
            if end & 0xFFFF not in goals and end not in known and min(goals) <= nxt <= max(goals):
                out.append("%s to %s, %d words: the next is $%04X" % (show(at[i]), show(end), j - i, nxt))
        i = j
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", action="append", required=True)
    ap.add_argument("-v", action="store_true", help="all wrong ones, not the first %d" % SHOWN)
    a = ap.parse_args()
    from snesdis import cli             # noqa: F401
    with open(os.path.join(_ROOT, "baserom.sfc"), "rb") as f:
        base = f.read()
    bad = sum(check(base, p, a.v) for p in a.rom)
    fields = fields_of(os.path.dirname(os.path.abspath(a.rom[0])))[0]
    known = set()
    for path in glob.glob(os.path.join(_ROOT, "db", "modules", "*", "labels.txt")):
        with open(path, encoding="utf-8") as f:
            known |= {int(m[1] + m[2], 16) & 0x3FFFFF for m in re.finditer(r"^([C-F][0-9A-F]):([0-9A-F]{4})\b", f.read(), re.M)}
    for line in longer(base, fields, known):
        print("  longer? " + line)
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
