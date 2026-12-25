"""What the tool says about the languages and the scripts of the ROM: docs/formats/script-commands.md, `stats`, `uses`, `flags`, `room`."""
import collections
import re

import scriptfiles as F
import scriptlang as S
import romdata

PAGE = "docs/formats/script-commands.md"
TITLES = {("event", False): "Commands of the events", ("event", True): "Commands of the events, second page: the byte `FD`, then the code",
          ("act", False): "Commands for an object, in an event: the object (`00` to `2F`), then the code",
          ("action", False): "Commands of the scripts of objects", ("action", True): "Commands of the scripts of objects, second page: the byte `FD`, then the code"}
TABLES = {("event", False): (0xC0C6A5, 0), ("event", True): (0xC0C8A5, 0x30), ("act", False): (0xC0C685, 0xF0), ("action", False): (0xC0EEB1, 0), ("action", True): (0xC0F0B1, 0)}
TYPES = (("n, n2", "a number of one byte, of two bytes"), ("x, x2", "the same, written `$1F`"), ("s, s2", "a number with a sign"), ("label", "a label of the same bank"),
         ("obj", "an object: `hero`, `camera`, `thing5`, a member by its name, or a number"), ("obj8", "an object; `squares` behind it asks for squares instead of pixels"),
         ("var", "a word: `w7000` to `w71FE`"), ("byte", "a byte: `b70A0` to `b719F`"), ("flag", "a flag: `f7040.0` to `f709F.7`"), ("code", "a number that lies in the code of the command"),
         ("item, song, effect, map, text", "their numbers, or a name of `names.txt`"), ("event, action", "number of an event, of a script of objects"), ("bit", "a word that may stand there or not"))


def all_commands(rom):
    """(bank, offset, owner, command or block, language) of all commands of the ROM; the owner is the first number of the script it stands in"""
    for spec in F.BANKS:
        bank, language, first, count, end, _most = spec
        begins = {}
        for i, a in enumerate(F.table(rom, bank, count)):
            begins.setdefault(a, first + i)
        owner = first
        for at, i, lang in S._walk(S.decode(rom[F.offset(bank):F.offset(bank) + end], 2 * count, end, language)):
            owner = begins.get(at, owner)
            yield bank, at, owner, i, i.command.language if isinstance(i, S.Op) else lang


def used(rom):
    out = collections.Counter()
    for _b, _a, _o, i, _lang in all_commands(rom):
        if isinstance(i, S.Op):
            out[i.command.language, i.command.name] += 1
        elif i.kind:
            out["block", i.kind] += 1
    return out


def codes(c):
    lo, hi = c.codes[0], c.codes[-1]
    text = ("FD " if c.second else "") + ("%02X" % lo if lo == hi else "%02X-%02X" % (lo, hi) if len(c.codes) == hi - lo + 1 else ", ".join("%02X" % x for x in c.codes))
    if c.pick:
        bits = "bit %d" % c.pick.low if c.pick.bits == 1 else "bits %d-%d" % (c.pick.low, c.pick.low + c.pick.bits - 1)
        text += ", %s = %d" % (bits, c.pick.value)
    return text


def whole(c):
    """Every value has its own bytes"""
    return not c.pick and all(q.low % 8 == 0 and q.bits % 8 == 0 for q in c.params if q.low is not None)


def page(rom):
    count = used(rom)
    out = ["# Commands of the scripts of the field", "",
           "Made by `python tools/formats/script/cli.py docs` from `tools/formats/script/commands.txt`. The languages, the memory and how to change a script: [script.md](../script.md).",
           "`python tools/formats/script/cli.py uses NAME` lists the scripts that have a command.", "",
           "A command is a code of one byte (behind `FD`: of two) and its values, one behind the other; several values can share a byte or a word, and then their bits are given.",
           "What stands in [ ] may be left out: a word alone sets its bit, `[name=type]` is written as `name=value` when it is not 0.",
           "The words `w` lie at `40:3000 + 2n` and are called `7000` and on; `result` is the word of the place of the event, or `700C` for the scripts of objects.", "",
           "| Type of a value | |", "|---|---|"] + ["| %s | %s |" % t for t in TYPES] + ["",
           "An event gives commands to an object with one of these heads; the lines behind it, indented, are commands of the scripts of objects:", "",
           "| In a script file | Stored | What it does |", "|---|---|---|",
           "| `act OBJECT:` | object, length | the object runs them; the event goes on at once |", "| `act OBJECT, wait:` | object, length and bit 7 | the event goes on when the object is done |",
           "| `act_after OBJECT:` | object, `F0`, length | the same, but behind what an event told the object before |", "| `act_drop OBJECT:` | object, `F1`, length | what an event told the object before is dropped |"]
    for key, title in TITLES.items():
        language, second = key
        base, low = TABLES[key]
        rows = [c for c in S.COMMANDS if c.language == language and c.second == second]
        out += ["", "## " + title, "", "| Code | In a script file | Handler | Uses | What it does |", "|---|---|---|---|---|"]
        for c in sorted(rows, key=lambda c: (c.codes[0], c.pick.value if c.pick else 0)):
            values = []
            for q in c.params:
                bits = "" if q.type == "code" or whole(c) else ", bit %d" % q.low if q.bits == 1 else ", bits %d-%d" % (q.low, q.low + q.bits - 1)
                values.append("[%s%s]" % (q.name, bits.replace(", ", ": ")) if q.type == "bit" else "[%s=%s%s]" % (q.name, q.type, bits) if q.optional else "%s (%s%s)" % (q.name, q.type, bits))
            at = romdata.word(rom, F.offset(0xC0, (base & 0xFFFF) + 2 * (c.codes[0] - low)))
            n = count[language, c.name]
            out.append("| %s | `%s`%s | `C0:%04X` | %s | %s |" % (codes(c), c.name, " " + ", ".join(values) if values else "", at, n or "-", c.what.strip().replace("|", "/")))
        size = {"act": 16}.get(language, 208 if key == ("event", True) else 256)
        known = {x for c in rows for x in c.codes} | (set(range(0x30)) | {0xFD} if key == ("event", False) else {0xF0, 0xF1} if language == "act" else {0xFD} if key == ("action", False) else set())
        none = [low + i for i in range(size) if low + i not in known]
        if none:
            what = "the event" if language != "action" else "the script"
            out += ["", "No command, %s ends: %s." % (what, ", ".join("`%s`" % x for x in runs(none)))]
    return "\n".join(out) + "\n"


def runs(ns):
    out, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append("%02X" % ns[i] if i == j else "%02X-%02X" % (ns[i], ns[j]))
        i = j + 1
    return out


def name_of(bank, owner):
    return "%s $%03X" % ("script" if bank == 0xE1 else "event", owner)


def stats(rom):
    count = used(rom)
    n = collections.Counter(k[0] for k in count.elements())
    print("%d events, %d scripts of objects" % (sum(b[3] for b in F.BANKS[:3]), F.BANKS[3][3]))
    print("commands of events: %d, for an object: %d, blocks for objects: %d, commands of objects: %d" % (n["event"], n["act"], n["block"], n["action"]))
    for language in ("event", "act", "action"):
        names = [c.name for c in S.COMMANDS if c.language == language]
        never = [x for x in names if not count[language, x]]
        print("%s: %d commands, %d of them in no script: %s" % (language, len(names), len(never), ", ".join(never)))


def uses(rom, names):
    known = {c.name for c in S.COMMANDS} | {k for k in S.BLOCKS}
    for name in names:
        if name not in known:
            raise F.FileError("there is no command `%s`" % name)
        where = collections.Counter()
        for bank, _at, owner, i, _lang in all_commands(rom):
            if (i.command.name if isinstance(i, S.Op) else i.kind) == name:
                where[name_of(bank, owner)] += 1
        print("%s: %d times" % (name, sum(where.values())))
        print("  " + ", ".join(k + (" (%d)" % n if n > 1 else "") for k, n in where.items()))


def flags(rom, wanted):
    """Which command names which flag"""
    where = collections.defaultdict(lambda: collections.defaultdict(list))
    for bank, _at, owner, i, _lang in all_commands(rom):
        if isinstance(i, S.Op):
            for q in i.command.params:
                if q.type == "flag" and q.name in i.values:
                    where[i.values[q.name]][i.command.name].append(name_of(bank, owner))
    if wanted:
        for f in wanted:
            m = re.match(r"f?([0-9A-Fa-f]{4})\.([0-7])$", f)
            if not m:
                raise F.FileError("`%s`: a flag is written f7044.3" % f)
            n = (int(m[1], 16) - 0x7040) * 8 + int(m[2])
            print("f%04X.%d: %s" % (0x7040 + (n >> 3), n & 7, "; ".join("%s: %s" % (k, ", ".join(dict.fromkeys(v))) for k, v in sorted(where[n].items())) if n in where else "in no command"))
        return
    sets, clears = {n for n, w in where.items() if any("set" in k or "flip" in k for k in w)}, {n for n, w in where.items() if any("clear" in k for k in w)}
    tests = {n for n, w in where.items() if any(k.startswith("if") for k in w)}
    print("%d of 768 flags stand in commands: set %d, cleared %d, tested %d" % (len(where), len(sets), len(clears), len(tests)))
    show = lambda ns: ", ".join("f%04X.%d" % (0x7040 + (n >> 3), n & 7) for n in sorted(ns))
    print("tested, never set by such a command: " + show(tests - sets))
    print("in no command: %d" % (768 - len(where)))


def room(rom):
    for bank, language, first, count, end, most in F.BANKS:
        print("bank %02X, %s $%03X to $%03X: %d bytes free" % (bank, "scripts of objects" if language == "action" else "events", first, first + count - 1, most - end))
