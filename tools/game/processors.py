"""Which processor runs which code: follows the code map from the starts of both.

    python tools/game/processors.py                 -> numbers, and what differs from tools/game/processors.txt
    python tools/game/processors.py --write         writes tools/game/processors.txt
    python tools/game/processors.py --seen FILE...  compares with addresses that ran: JSON, {"S": [main], "A": [SA-1]}, hexadecimal
    python tools/game/processors.py --why ADDRESS   the way from a start to this instruction, for each processor that has one

ROOTS below names the places at which each processor enters the code, with the reason. From there every branch, jump, call, jump
table, pushed return address and call through a cell (`codetable`, `ijump` in db/) is followed; a call goes on behind itself.
The result is a set of routines each processor CAN reach. It does not know conditions: code that asks which one runs it, or a
table whose entries belong to one of them, is counted for both unless ONLY below cuts the way.
"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "toolkit"))
from snesdis import c816, cli  # noqa: E402
from snesdis.c816 import canon, fa, to_off  # noqa: E402
from snesdis.db import DB  # noqa: E402
from snesdis.trace import run  # noqa: E402

LIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "processors.txt")
MAIN, SA1 = "main", "sa1"

# a start: an address, or a cell whose contents are a code address (`hook`), or the argument of a routine (`immarg`)
ROOTS = {
    MAIN: [
        ("C0:7F90", "reset vector of the cartridge"),
        ("C0:02BE", "the other vectors of the cartridge"),
        ("cell $0009", "NMI vector of the cartridge leads to `jml` at 00:0008"),
        ("cell $000D", "IRQ vector of the cartridge leads to `jml` at 00:000C"),
        ("cell $3070", "called by the NMI handlers C2:0656 and FF:A4E2"),
        ("cell $3072", "called by the IRQ handlers C2:0674 and FF:A500"),
    ],
    SA1: [
        ("C0:7FA0", "reset vector of the SA-1, $2203 (C0:0208)"),
        ("cell $3005", "command 1 of the SA-1 calls the `jml` at 00:0004 of its I-RAM (C0:8188)"),
        ("arg C3:0651", "puts Y into this `jml` and gives command 1"),
        ("cell $3009", "NMI vector of the SA-1, $2205, leads to `jml` at 00:0008 of its I-RAM"),
        ("cell $300D", "IRQ vector of the SA-1, $2207, leads to `jml` at 00:000C of its I-RAM"),
        ("cell $306E", "called by the programs C2:0692 and FF:A51E of command 1"),
        ("C2:706C", "the other constant for this cell: C2:73CD, stored behind the `bra`"),
        ("cell $3076", "called by the IRQ handlers C2:06CC and FF:A558 of the SA-1"),
        ("cell $3098", "called by the program C1:02A0 of command 1"),
        ("arg C1:0262", "puts A into this cell"),
    ],
}
# instructions that one processor alone goes on from; the way of the other ends there
ONLY = {
    0xC1260E: MAIN,     # `bpl` in the program C1:25D0 of the SA-1, taken with a step above 0 ($3FA4): it leads into the main processor's part,
                        # which gives command 1 and waits in a loop that only the main processor has at 00:04F0. Not seen to happen
}


class Graph:
    def __init__(self):
        self.db = DB(load_code=False)
        self.img = run.load_image(self.db)
        self.t, _ = run.run_trace(self.img, self.db)
        self.flow = {}
        self.far = collections.defaultdict(set)
        for site, (_table, targets, _call) in self.t.tables.items():
            self.far[site].update(to_off(a) for a in targets if a)
        for entry in self.db.codetables:
            start, end, bank, minus1, sites, stride = entry[0], entry[1], entry[2], entry[5], entry[6], entry[9] or 2
            for a in range(to_off(start), to_off(end - 1) + 1, stride):
                word = int.from_bytes(self.img[a:a + 2], "little")
                if word:
                    for site in sites:
                        self.far[to_off(site)].add(to_off(bank << 16 | (word + minus1) & 0xFFFF))
        for site, _slot, targets, _file, _line in self.db.ijumps:
            self.far[to_off(site)].update(to_off(a) for a in targets)

    def ways(self, off):
        """-> offsets of the instructions that can follow the one at off"""
        if off in self.flow:
            return self.flow[off]
        out, img = set(), self.img
        op = img[off]
        pc = canon(off)
        bank = pc & 0xFF0000
        for m, x in self.t.iflags[off]:
            size = c816.oplen(op, m, x)
            value = int.from_bytes(img[off + 1:off + size], "little")
            behind = bank | (pc + size) & 0xFFFF
            to = []
            if op in (0x10, 0x30, 0x50, 0x70, 0x80, 0x90, 0xB0, 0xD0, 0xF0):
                to.append(bank | (behind + (value ^ 0x80) - 0x80) & 0xFFFF)
            elif op == 0x82:
                to.append(bank | (behind + value) & 0xFFFF)
            elif op in (0x20, 0x4C):
                to.append(bank | value)
            elif op in (0x22, 0x5C):
                to.append(value)
            elif op == 0xF4:                                    # a pushed return address
                to.append(bank | (value + 1) & 0xFFFF)
            elif op == 0x62:
                to.append(bank | (behind + value + 1) & 0xFFFF)
            if op not in (0x80, 0x82, 0x4C, 0x5C, 0x6C, 0x7C, 0xDC, 0x60, 0x6B, 0x40):
                to.append(behind)
            out.update(o for o in map(to_off, to) if o is not None)
        out |= self.far.get(off, set())
        self.flow[off] = out = {o for o in out if o in self.t.iflags}
        return out

    def starts(self, root, live):
        """-> offsets a root names; a constant counts only where `live`, the code that is reached, has it"""
        kind, _, rest = root.partition(" ")
        if kind == "cell":
            keep = self.db.hooks, self.db.immslots
            cell = int(rest[1:], 16)
            self.db.hooks = [h for h in keep[0] if h[0] & 0xFFFF == cell]
            found = [e for e in run.hook_scan(self.t, self.img, self.db.hooks)]
            self.db.hooks = []
            self.db.immslots = [s for s in keep[1] if s[2] == cell]
            found += [e for e in run.immslot_scan(self.t, self.img, self.db)]
            self.db.hooks, self.db.immslots = keep
        elif kind == "arg":
            keep = self.db.immargs
            routine = to_off(int(rest.replace(":", ""), 16))
            self.db.immargs = [a for a in keep if to_off(a[0]) == routine]
            found = [e for e in run.immarg_scan(self.t, self.img, self.db)]
            self.db.immargs = keep
        else:
            return [to_off(int(kind.replace(":", ""), 16))]
        return sorted({o for o in (to_off(e[1]) for e in found if e[0] in live) if o in self.t.iflags})

    def floods(self):
        """-> {processor: {offset of an instruction: offset of the one before it, or the text of a root}}"""
        came, size = {who: {} for who in ROOTS}, -1
        while size < sum(map(len, came.values())):              # each may set the cells of the other
            size = sum(map(len, came.values()))
            live = came[MAIN].keys() | came[SA1].keys()
            for who in ROOTS:
                self.flood(who, came[who], live)
        return came

    def flood(self, who, came, live):
        for root, why in ROOTS[who]:
            todo = []
            for o in self.starts(root, live):
                if o not in came:
                    came[o] = "%s: %s" % (root, why)
                    todo.append(o)
            while todo:
                o = todo.pop()
                for to in self.ways(o):
                    if to not in came and (ONLY.get(canon(o), who) == who or to == o + self.size(o)):
                        came[to] = o
                        todo.append(to)

    def size(self, off):
        return max(c816.oplen(self.img[off], m, x) for m, x in self.t.iflags[off])


def ranges(graph, offsets):
    """-> [[start, end]] of instructions that stand side by side"""
    out = []
    for o in sorted(offsets):
        if out and out[-1][1] == o and (o & 0xFFFF or o >= 0x400000):
            out[-1][1] = o + graph.size(o)
        else:
            out.append([o, o + graph.size(o)])
    return out


def listing(graph, came):
    both = came[MAIN].keys() & came[SA1].keys()
    lines = ["# Code that the SA-1 runs: alone (sa1), or as well as the main processor (both). All other code belongs to the main processor or is dead.",
             "# Written by tools/game/processors.py, which holds the starts and follows the code from there. Behind each range: how the SA-1 comes to it."]
    rows = [(a, b, "sa1") for a, b in ranges(graph, came[SA1].keys() - both)] + [(a, b, "both") for a, b in ranges(graph, both)]
    for a, b, word in sorted(rows):
        entry = next(o for o in sorted(came[SA1]) if o >= a and not (isinstance(came[SA1][o], int) and a <= came[SA1][o] < b))
        how = came[SA1][entry]
        if isinstance(how, int):
            how = "%s at %s" % (c816.OPS[graph.img[how]][0].lower(), fa(canon(how)))
        lines.append("%s-%s %s  # %s%s" % (fa(canon(a)), fa(canon(b - 1) + 1), word, how, "" if entry == a else ", at " + fa(canon(entry))))
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--seen", nargs="+", default=[])
    ap.add_argument("--why")
    args = ap.parse_args()
    os.chdir(cli.game())
    graph = Graph()
    came = graph.floods()
    if args.why:
        for who in ROOTS:
            o, steps = to_off(int(args.why.replace(":", ""), 16)), []
            while o in came[who]:
                before = came[who][o]
                if not isinstance(before, int):
                    steps.append("%s  %s" % (fa(canon(o)), before))
                elif before + graph.size(before) != o:
                    steps.append("%s  from %s at %s" % (fa(canon(o)), c816.OPS[graph.img[before]][0].lower(), fa(canon(before))))
                o = before
            print(who + (":" if steps else ": no way"))
            for step in reversed(steps):
                print("   " + step)
        return
    for name, group in (("main only", came[MAIN].keys() - came[SA1].keys()), ("sa1 only", came[SA1].keys() - came[MAIN].keys()),
                        ("both", came[MAIN].keys() & came[SA1].keys()), ("neither", graph.t.iflags.keys() - came[MAIN].keys() - came[SA1].keys())):
        print("%-10s %6d instructions %7d bytes in %d ranges" % (name, len(group), sum(map(graph.size, group)), len(ranges(graph, group))))
    text = listing(graph, came)
    if args.write:
        with open(LIST, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    else:
        with open(LIST, encoding="utf-8") as f:
            print("tools/game/processors.txt: " + ("up to date" if f.read() == text else "OUT OF DATE, run --write"))
    for path in args.seen:
        with open(path) as f:
            seen = json.load(f)
        for key, who in (("S", MAIN), ("A", SA1)):
            ran = {o for o in (to_off(int(a, 16)) for a in seen[key]) if o is not None}
            wrong = sorted(ran - came[who].keys())
            print("%s: %s ran %d instructions, %d of them not in its set %s" % (path, who, len(ran), len(wrong), " ".join(fa(canon(o)) for o in wrong[:12])))


if __name__ == "__main__":
    main()
