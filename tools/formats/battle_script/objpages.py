"""Numbers about the battle scripts, and the table of the commands in docs/formats/battle-scripts.md."""
import os

import objlang as L
import objtree as T

PAGE = "docs/formats/battle-scripts.md"
BEGIN, END = "<!-- commands: written by `cli.py docs` -->", "<!-- end of the commands -->"


def _ops(rom):
    """(range, address, Op) of all commands"""
    for name, (items, _kinds, _unused) in T.scans(rom).items():
        for a in sorted(items):
            if isinstance(items[a], L.Op):
                yield name, a, items[a]


def stats(rom, _what):
    count = {}
    for name, r in T.RANGES.items():
        items, kinds, unused = T.scans(rom)[name]
        ops = [i for i in items.values() if isinstance(i, L.Op)]
        for i in ops:
            count[i.command.name] = count.get(i.command.name, 0) + 1
        waste = 0
        for a in unused:                # each up to the next thing that something leads to
            while a in items and (a in unused or not _led(rom, name, a)):
                waste += items[a].size
                ends = isinstance(items[a], L.List) or items[a].command.ends
                a += items[a].size
                if ends:
                    break
        print("%-13s %02X:%04X  %6d bytes, %5d commands, %3d tables, %5d bytes without a way to them" % (name, r.first >> 16, r.first & 0xFFFF, r.end - r.first, len(ops), len(kinds), waste))
    print("%d commands, %d of the %d kinds" % (sum(count.values()), len(count), len(L.COMMANDS)))
    for c in L.COMMANDS:
        print("%6d  %s  %s" % (count.get(c.name, 0), ".".join("%02X" % x for x in c.code), c.name))


_LED = {}


def _led(rom, name, a):
    if name not in _LED:
        _LED[name] = {i.values[k] for i in T.scans(rom)[name][0].values() for _o, _k, k in i.pointers()}
    return a in _LED[name]


def uses(rom, what):
    names = T.names_of(rom)
    for w in what:
        if w not in L.BY_NAME:
            raise T.ObjError("no command '%s'" % w)
    for name, a, op in _ops(rom):
        if op.command.name in what:
            print("%-9s %04X  %s" % (name, a, op.show(names, lambda x: "%04X" % x)))


def room(_rom, _what):
    for bank, end, names in ((0xC2, 0x10000, "common, words"), (0xF5, 0x10000, "fighters"), (0xFA, 0x10000, "events"), (0xFF, 0xF800, "parade, parade_words")):
        last = max(r.end - 1 & 0xFFFF for r in T.RANGES.values() if r.first >> 16 == bank) + 1
        print("%02X: %5d bytes more for %s" % (bank, end - last, names))


def table():
    out = ["| | Command | Fields | |", "|---|---|---|---|"]
    for c in L.COMMANDS:
        fields = " ".join("`%s`" % n + ("" if t in ("u", "s", "h", "u2", "s2", "h2") else " (%s)" % {"words1": "words", "bytes1": "bytes"}.get(t, t)) for n, t in c.fields)
        out.append("| %s | `%s`%s | %s | %s |" % (" ".join("%02X" % x for x in c.code), c.name, " \u25a0" if c.ends else "", fields, c.text.replace("|", "/")))
    return "\n".join(out)


def words():
    """The words of the types with words of their own."""
    out = ["| Type | Words |", "|---|---|"]
    for name, t in L.TYPES.items():
        if isinstance(t, L.Parts):
            parts = []
            if t.choices and name not in ("sequence", "turned"):
                parts.append("one of " + ", ".join("`%s`" % w for w in t.choices.values()))
            elif t.choices:
                parts.append("`s0` to `s15`")
            if t.bits:
                parts.append(("and any of " if parts else "any of ") + ", ".join("`%s`" % w for w in t.bits.values()))
            out.append("| %s | %s |" % (name, "; ".join(parts)))
    out.append("| fx | " + ", ".join("`%s`" % w for w in L.FX) + " |")
    return "\n".join(out)


def docs(root, check):
    path = os.path.join(root, *PAGE.split("/"))
    with open(path, encoding="utf-8") as f:
        text = f.read()
    head, _b, rest = text.partition(BEGIN)
    _old, _e, tail = rest.partition(END)
    if not _b or not _e:
        raise T.ObjError("%s has no place for the table" % PAGE)
    new = head + BEGIN + "\n\n" + table() + "\n\n" + words() + "\n\n" + END + tail
    if check:
        print("%s: %s" % (PAGE, "the table is that of the tool" if new == text else "OLD: python tools/formats/battle_script/cli.py docs"))
        return int(new != text)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    return 0
