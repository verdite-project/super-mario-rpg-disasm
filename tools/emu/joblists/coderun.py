"""coderun.py -- how much of the code in the database ran in the jobs, from the code/data log that jobcmp.py keeps.

    python tools/emu/joblists/coderun.py OUT... [--each] [--missing] [--routines [FILE]] [--ranges]

OUT is a folder of `jobcmp.py run`, or a folder with such folders in it. Printed is, for all of them together, how many bytes of the code map (`code` lines of
db/modules/*/code.txt) were executed, in all, per bank and for the processors, and how many executed bytes the code map does not have. The log is of the ROM and
does not say who executed a byte; which code the SA-1 runs is taken from `snesdis.py cpu`.
--each adds a line for every folder: what it ran, and what no other folder ran. --missing prints the executed ranges that the code map does not have.
--routines lists every routine (code from one label to the next) of which no byte ran, in the order of the ROM, to FILE when one is given; --ranges joins neighbours.
No trace is needed: the original alone plays the jobs. Which instruction ran with which register widths only a trace says (batch.py, coverage.py).
"""
import argparse
import bisect
import glob
import os
import re
import subprocess
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "toolkit"))
os.environ.setdefault("GAME_PROFILE", os.path.join(ROOT, "game.toml"))
from snesdis.emu.env import M                                          # noqa: E402

RANGE = r"(\w\w):(\w{4})-(\w\w):(\w{4,5})"


def span(bank, start, bank2, end):
    a = M.rom_off(int(bank + start, 16))
    if a is None:                       # the code that is copied to RAM
        return 0, 0
    return a, a + ((int(bank2, 16) - int(bank, 16)) << 16) + int(end, 16) - int(start, 16)


def code_map(size):
    """1 for every byte of the code map"""
    out = np.zeros(size, bool)
    for f in glob.glob(os.path.join(ROOT, "db", "modules", "*", "code.txt")):
        with open(f, encoding="utf-8") as s:
            for g in re.findall("^code " + RANGE, s.read(), re.M):
                a, b = span(*g)
                out[a:b] = True
    return out


def second(size):
    """The code the SA-1 can reach: 1 alone, 2 like the main processor"""
    out = np.zeros(size, np.uint8)
    text = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "snesdis.py"), "cpu"], capture_output=True, text=True, check=True).stdout
    for *g, who in re.findall("^" + RANGE + " (sa1|both)", text, re.M):
        a, b = span(*g)
        out[a:b] = 1 if who == "sa1" else 2
    return out


def logs(folder):
    """{folder with results: executed bytes}"""
    out = {}
    for f in sorted(glob.glob(os.path.join(folder, "**", "cdl_base_*.bin"), recursive=True)):
        x = (np.fromfile(f, np.uint8) & 1).astype(bool)
        d = os.path.dirname(f)
        out[d] = out[d] | x if d in out else x
    if not out:
        raise SystemExit("no code/data log in %s" % folder)
    return out


def place(o):
    a = M.canon(int(o))
    return "%02X:%04X" % (a >> 16, a & 0xFFFF)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", nargs="+")
    ap.add_argument("--each", action="store_true")
    ap.add_argument("--missing", action="store_true")
    ap.add_argument("--routines", nargs="?", const="-", metavar="FILE")
    ap.add_argument("--ranges", action="store_true")
    a = ap.parse_args()
    parts = {}
    for d in a.out:
        parts.update(logs(d))
    ran = np.logical_or.reduce(list(parts.values()))
    code = code_map(len(ran))
    sa1 = second(len(ran)) * code

    def row(name, m):
        if m.any():
            print("%-24s %7d of %7d bytes  %5.1f %%" % (name, (ran & m).sum(), m.sum(), 100.0 * (ran & m).sum() / m.sum()))
    for b in range(len(ran) >> 16):
        m = np.zeros(len(ran), bool)
        m[b << 16:(b + 1) << 16] = True
        row("bank " + place(b << 16)[:2], m & code)
    row("main processor or nobody", code & (sa1 == 0))
    row("SA-1 alone", sa1 == 1)
    row("both", sa1 == 2)
    row("all", code)
    if a.each:
        for d, x in parts.items():
            others = [y for e, y in parts.items() if e != d]
            alone = x & code & ~(np.logical_or.reduce(others) if others else np.zeros(len(x), bool))
            print("%-12s %7d bytes, %6d only here" % (os.path.basename(d), (x & code).sum(), alone.sum()))
    other = np.flatnonzero(ran & ~code)
    print("executed and not in the code map: %d bytes" % len(other))
    if a.missing and len(other):
        for r in np.split(other, np.flatnonzero(np.diff(other) > 1) + 1):
            print("  %s-%s %d" % (place(r[0]), place(r[-1]), len(r)))
    if a.routines:
        never(ran, sa1, a.routines, a.ranges)
    return 0


def never(ran, sa1, path, join):
    from snesdis import db as dbmod
    db = dbmod.DB()
    names = {}
    for at, lab in db.labels.items():
        if M.rom_off(at) is not None:
            lab = lab[0] if isinstance(lab, list) else lab
            names[M.rom_off(at)] = getattr(lab, "name", lab)
    starts = sorted(names)
    rows, total = [], 0
    ranges = [(M.rom_off(c.start), c.end - c.start, c.module) for c in db.code if M.rom_off(c.start) is not None]
    for lo, n, module in sorted(ranges):
        hi = lo + n
        cuts = [lo] + starts[bisect.bisect_right(starts, lo):bisect.bisect_left(starts, hi)] + [hi]
        for b, e in zip(cuts, cuts[1:]):
            total += 1
            if not ran[b:e].any():
                who = "sa1" if sa1[b] == 1 else "both" if sa1[b] == 2 else "main"
                if join and rows and rows[-1][1] == b and rows[-1][2:4] == [module, who]:
                    rows[-1][1], rows[-1][5] = e, rows[-1][5] + 1
                else:
                    rows.append([b, e, module, who, names.get(b, "(no name)"), 1])
    lines = ["%s-%s %5d  %-4s %-10s %s%s" % (place(b), place(e - 1), e - b, who, module, name, " and %d more" % (n - 1) if n > 1 else "") for b, e, module, who, name, n in rows]
    print("routines of which nothing ran: %d of %d, %d bytes" % (sum(r[5] for r in rows), total, sum(r[1] - r[0] for r in rows)))
    if path == "-":
        print("\n".join(lines))
    else:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
