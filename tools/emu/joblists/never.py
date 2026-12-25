"""never.py -- the routines that no job ran, sorted by the place where the way into them parts from code that ran.

    python tools/emu/joblists/never.py OUT... [--out FILE] [--least 1]
    python tools/emu/joblists/never.py OUT... --tables         for each table of code addresses whose jump ran: the entries that were never taken

OUT as for coderun.py. A routine of which nothing ran is a root when code that did run refers to it, directly or through a table: the branch at that place never went there, and it
says why. The routines that only such routines refer to stand under their root, with their bytes counted there. "no way in": nothing that ran, and no root, refers to it.
"""
import argparse
import collections
import glob
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coderun                                                          # noqa: E402
from snesdis import show                                                # noqa: E402


ROOT = coderun.ROOT


def tables(ran):
    """The `jumptable` lines of the database. Two entries with one target cannot be told apart, and a jump that serves several tables counts for each of them"""
    with open(os.path.join(ROOT, "baserom.sfc"), "rb") as f:
        rom = f.read()
    flat = lambda b, a: (int(b, 16) & 0x3F) << 16 | a
    for path in sorted(glob.glob(os.path.join(ROOT, "db", "modules", "*", "code.txt"))):
        with open(path, encoding="utf-8") as f:
            for m in re.finditer(r"^jumptable (\w\w):(\w{4})-\w\w:(\w{4}) site=((\w\w):(\w{4}))", f.read(), re.M):
                start, n = int(m[2], 16), ((int(m[3], 16) or 0x10000) - int(m[2], 16)) // 2
                if ran[flat(m[5], int(m[6], 16))]:
                    o = flat(m[1], start)
                    cold = [i for i in range(n) if not ran[flat(m[1], rom[o + 2 * i] | rom[o + 2 * i + 1] << 8)]]
                    if cold:
                        yield "%s:%s  %-8s jump %s, %d of %d entries never: %s" % (m[1], m[2], os.path.basename(os.path.dirname(path)), m[4], len(cold), n,
                                                                                  " ".join("%02X" % i for i in cold))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+", metavar="OUT")
    ap.add_argument("--out", metavar="FILE")
    ap.add_argument("--least", type=int, default=1, help="leave out roots with fewer bytes")
    ap.add_argument("--tables", action="store_true")
    a = ap.parse_args()
    ran = np.logical_or.reduce([x for d in a.folders for x in coderun.logs(d).values()])
    if a.tables:
        print("\n".join(tables(ran)))
        return 0
    sa1 = coderun.second(len(ran))
    _, prog, _ = show.load()
    part = collections.defaultdict(list)                # routine -> its instructions
    for o in prog.insn_offs:
        r = prog.routine_of(o)
        if r is not None and o < len(ran):
            part[r].append(o)
    size = {r: sum(prog.insn[o].len for o in os_) if hasattr(prog.insn[os_[0]], "len") else prog.routine_end(r) - r for r, os_ in part.items()}
    cold = {r for r, os_ in part.items() if not any(ran[o] for o in os_)}

    def sites(o, seen):
        """Places in code that refer to a place, through tables too"""
        out = set()
        for site, _kind, _what in show.xrefs_rom(prog, o):
            if prog.kind[site] in (1, 2):
                out.add(site)
                continue
            d = site
            while d >= 0 and site - d < 0x400 and prog.kind[d] not in (1, 2) and d not in prog.labels:
                d -= 1
            if d not in seen and d in prog.labels:
                seen.add(d)
                out |= sites(d, seen)
        return out
    ways = {}
    for r in cold:
        ways[r] = {s for o in part[r] if o == r or o in prog.labels for s in sites(o, {o}) if prog.routine_of(s) != r}
    root = {r: r for r in cold if any(prog.routine_of(s) not in cold for s in ways[r])}
    queue = collections.deque(sorted(root))
    under = collections.defaultdict(set)
    for r in cold:
        for s in ways[r]:
            under[prog.routine_of(s)].add(r)
    while queue:
        r = queue.popleft()
        for n in sorted(under[r]):
            if n not in root:
                root[n] = root[r]
                queue.append(n)
    groups = collections.defaultdict(list)
    for r in sorted(cold):
        groups[root.get(r, -1)].append(r)

    def name(o):
        lab = prog.labels.get(o)
        return "%s %s" % (coderun.place(o), lab.name if lab else "")
    lines = []
    for r, them in sorted(groups.items(), key=lambda g: -sum(size[n] for n in g[1])):
        n = sum(size[k] for k in them)
        if n < a.least:
            continue
        if r < 0:
            lines.append("%5d bytes  no way in: %s" % (n, ", ".join(coderun.place(k) for k in them)))
            continue
        hot = sorted(s for s in ways[r] if prog.routine_of(s) not in cold)
        lines.append("%5d bytes  %-4s %-26s from %s%s" % (n, {0: "main", 1: "sa1", 2: "both"}[int(sa1[r])], name(r), ", ".join(
            "%s (%s)" % (coderun.place(s), "ran" if ran[s] else "did not run") for s in hot[:3]), "; under it %s" % " ".join(coderun.place(k) for k in them if k != r) if len(them) > 1 else ""))
    print("routines of which nothing ran: %d of %d, %d bytes, at %d places" % (len(cold), len(part), sum(size[r] for r in cold), len(groups)))
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
    else:
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
