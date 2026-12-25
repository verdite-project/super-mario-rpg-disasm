"""assets/battle_script/ as a whole: out of the ROM and back into the ranges (docs/formats/battle-scripts.md)."""
import functools
import os
import re
import sys
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), os.path.join(os.path.dirname(HERE), "battle"), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
import battletree as B                  # noqa: E402
import objlang as L                     # noqa: E402
from battletext import BattleError      # noqa: E402
from objlang import ObjError            # noqa: E402
from objscan import HEAD, LIST, SETS, Scan, word        # noqa: E402

CODEC = "battle_script"
MEMBER_SETS, SETS_OF_FIGHTERS = 5, 512


class Range:
    """files: [(name, address of its first line, what it holds)]; roots and unused: as in objscan.Scan."""

    def __init__(self, first, end, label, files, roots=(), unused=(), counted=None):
        self.first, self.end, self.label, self.files, self.roots, self.unused, self.counted = first, end, label, files, roots, unused, counted


RANGES = {
    "common": Range(0xC2E654, 0xC2F967, "BattleScript_Common", [
        ("common_sets", 0xE654, "The sets of create_common: number 0 first."),
        ("common", 0xE6C4, "The leader of a battle, the level-up screen, cursors, numbers, letters, menus.")], [(0xE654, SETS, None)]),
    "words": Range(0xC2F967, 0xC2F9A3, "BattleScript_Words", [
        ("words", 0xF967, "The words of show_word: the letters of each, as numbers of scripts of the letters.")], counted=(7, "letters")),
    "fighters": Range(0xF50000, 0xF5FEEB, "BattleScript_Fighters", [
        ("sets", 0x0000, "The sets of all fighters: 0 to 4 the members, from 256 on the monsters."),
        ("members", 0x0402, "What members do: scripts 0 stands, 1 is hit, 2 is out, 3 weapon, 4 special move, 5 thing, 6 has won, 7 runs away."),
        ("monsters", 0x058A, "What monsters do: scripts 0 stands, 1 is hit, 2 is out, 3 spell, 4 attack, 5 another order of its script."),
        ("attacks", 0x1026, "The attacks of the monsters, by the number of the attack less 64."),
        ("spells", 0x1493, "The spells of the monsters, by the number of the spell."),
        ("pieces", 0x2128, "How monsters come in, and pieces that their attacks and spells share."),
        ("spell_objects", 0x3706, "Objects of the spells of the monsters."),
        ("attack_objects", 0x5F1D, "Objects of the attacks of the monsters."),
        ("spell_pieces", 0x77E0, "Pieces of the spells of the monsters."),
        ("member_actions", 0x8072, "What members do with weapons, special moves and things."),
        ("specials", 0x924C, "Objects of the special moves."),
        ("things", 0xC761, "Things, by their number less 96, and special moves, with their objects."),
        ("weapons", 0xECA2, "Weapons, by their number, with their objects.")],
        [(0x0000, HEAD, 1), (0x0002, SETS, SETS_OF_FIGHTERS)], [(0x0452, LIST, 8), (0xC712, SETS, 1)]),
    "events": Range(0xFA6000, 0xFAED44, "BattleScript_Events", [
        ("event_sets", 0x6000, "The sets of the events of the battle: number 0 first. Behind the first address the one for backgrounds."),
        ("events", 0x60D0, "The events of the battle."),
        ("event_pieces", 0x7120, "Pieces that the events share."),
        ("event_objects", 0x87CA, "Objects of the events."),
        ("event_fighters", 0xA6A7, "What events have fighters do."),
        ("backgrounds", 0xECF7, "What a background brings with it.")], [(0x6000, HEAD, 2)]),
    "parade": Range(0xFFBBFF, 0xFFE8E4, "BattleScript_Parade", [
        ("parade_sets", 0xBBFF, "The sets of the parade."),
        ("parade", 0xBC61, "The parade."),
        ("parade_names", 0xDB9E, "The names in the parade: when and where.")], [(0xBBFF, SETS, None)]),
    "parade_words": Range(0xFFE8E4, 0xFFF105, "BattleScript_ParadeWords", [
        ("parade_words", 0xE8E4, "The words of `write`, by their number.")], counted=(117, "name")),
}
# which range has the sets of a command, and at which address of the ROM their table is
SETS_OF = {"create": ("fighters", 0x0002), "create_common": ("common", 0xE654), "create_event": ("events", 0x6004), "call_event": ("events", 0x6004),
           "create_parade": ("parade", 0xBBFF)}
NAMES = "names.txt"
KINDS = {"effect": 256, "song": 256, "sprite": 1024, "picture": 256, "ground": 256, "common": 256, "event": 256}      # what names.txt can name
NAMES_HEAD = """# Your own words for numbers in the scripts: `<kind> <number> = <word>`, for example `effect 13 = jump`; kinds: %s.
# The words for monsters and members are those of assets/battle/monsters.txt and members.txt.
""" % ", ".join(KINDS)


# ------------------------------------------------------------------------------------------------ names

class Names:
    def __init__(self):
        self.words, self.back = {}, {}
        for n, w in enumerate(L.FX):
            self.add("fx", n, w)
        with open(os.path.join(HERE, "cells.txt"), encoding="utf-8") as f:
            for line in f:
                part = line.split("#")[0].split()
                if part:
                    kind, at, name = part[0], int(part[1][1:], 16), part[2]
                    many = int(part[3]) if len(part) > 3 else None
                    step = 2 if many and kind == "work" and at < 0xE000 else 1
                    for i in range(many or 1):
                        self.add(kind, at + i * step, name if many is None else "%s[%d]" % (name, i))

    def add(self, kind, n, name):
        if (kind, name) in self.back and self.back[kind, name] != n:
            raise ObjError("two %s are named '%s'" % (kind, name))
        old = self.words.get((kind, n))
        if old:
            del self.back[kind, old]
        self.words[kind, n], self.back[kind, name] = name, n

    def show(self, kind, n):
        return self.words.get((kind, n))

    def find(self, kind, name):
        return self.back.get((kind, name))


def names_of(rom, top=None):
    """The words of the codec `battle` (of the files beside top, or of the ROM) and those of names.txt."""
    names = Names()
    if top is None:
        battle = None
    elif os.path.normpath(top) == os.path.normpath(assets_dir()):
        battle = B.assets_dir()
    else:
        battle = os.path.join(os.path.dirname(top), "battle")
    tables = B.names(rom, battle).tables
    for kind in ("monster", "member"):
        for n, w in enumerate(tables[kind]):
            names.add(kind, n, w)
    path = os.path.join(top, NAMES) if top else ""
    if os.path.isfile(path):
        for n, line in enumerate(_lines(path), 1):
            text = line.split("#")[0].strip()
            if not text:
                continue
            m = re.fullmatch(r"(\w+)\s+(\S+)\s*=\s*([A-Za-z_]\w*)", text)
            try:
                if not m or m[1] not in KINDS:
                    raise ObjError("not `<kind> <number> = <word>` with a kind of: %s" % ", ".join(KINDS))
                names.add(m[1], L.number(m[2], 0, KINDS[m[1]] - 1), m[3])
            except ObjError as e:
                raise ObjError("%s:%d: %s" % (NAMES, n, e)) from None
    return names


def assets_dir():
    return os.path.join(os.path.dirname(B.assets_dir()), CODEC)


# ------------------------------------------------------------------------------------------------ ROM -> files

def original(rom):
    return {n: bytes(rom[B.offset(r.first):B.offset(r.end)]) for n, r in RANGES.items()}


@functools.lru_cache(maxsize=1)
def scans(rom):
    """{range: ({address: Op or List}, {address: kind of the table}, addresses that nothing leads to)}"""
    out = {}
    for name, r in RANGES.items():
        data, first = original(rom)[name], r.first & 0xFFFF
        if r.counted:
            n, kind = r.counted
            table = L.List("table", [word(data, 2 * i) for i in range(n)])
            items, at, used = {first: table}, first + 2 * n, set(table.values)
            while at < first + len(data):
                items[at] = L.list_at(kind, data, at - first)
                at += items[at].size
            out[name] = items, {first: SETS}, {a for a in items if a not in used and a != first}
            continue
        known = {}
        if name == "fighters":
            sets = [word(data, 2 + 2 * i) for i in range(SETS_OF_FIGHTERS)]
            known = {a: 6 for a in sets[2 ** 8:]}
            known.update({a: 8 for a in sets[:MEMBER_SETS]})
        s = Scan(data, first, r.roots, known, r.unused)
        out[name] = s.items, s.names, s.unused
    return out


def _numbers(rom, name):
    """{address of a set: [what has it]} for the remarks."""
    r, out = RANGES[name], {}
    if r.counted:
        return out
    items = scans(rom)[name][0]
    for table in {t for n, t in SETS_OF.values() if n == name}:
        for i, a in enumerate(items[table].values):
            out.setdefault(a, []).append(i)
    return out


def _remark(numbers, name, names):
    if name == "fighters":
        words = [names.show("member", n) for n in numbers if n < MEMBER_SETS] + [names.show("monster", n - 256) for n in numbers if n >= 256]
        text = ", ".join(words)
    else:
        text = "set " + ", ".join(map(str, numbers))
    return textwrap.wrap(text, 140, initial_indent="; ", subsequent_indent=";   ")


def label_name(kinds, address):
    return "%s%04X" % ({SETS: "sets_", LIST: "set_", "scripts": "table_"}.get(kinds.get(address), "s_"), address)


def range_lines(rom, name, names):
    """[(address, lines)]"""
    items, kinds, unused = scans(rom)[name]
    targets = {i.values[k] for i in items.values() for _o, _k, k in i.pointers()}
    numbers, out = _numbers(rom, name), []

    def label(a):
        return label_name(kinds, a)
    lists = {i.values[k]: kind for i in items.values() for _o, kind, k in i.pointers() if kind not in (None, "script", "table")}
    ends = {a + i.size for a, i in items.items()}
    assert targets <= set(items) | ends, name
    for a in sorted(items):
        lines, i = [], items[a]
        if a in kinds or a in lists:
            lines.append("")
        if a in numbers:
            lines += _remark(numbers[a], name, names)
        if a in unused:
            lines.append("; nothing leads here")
        if a in targets:
            lines.append(label(a) + ":")
        lines += ["    " + x for x in ([i.show(names, label)] if isinstance(i, L.Op) else i.show(names, label))]
        if isinstance(i, L.List) and not RANGES[name].counted:
            lines.append("")
        out.append((a, lines))
    last = max(ends)
    if last in targets:
        out.append((last, [label(last) + ":"]))
    return out


def extract(rom, top):
    os.makedirs(top, exist_ok=True)
    names = names_of(rom)
    for name, r in RANGES.items():
        lines = range_lines(rom, name, names)
        starts = [f[1] for f in r.files] + [0x10000]
        assert starts[0] == r.first & 0xFFFF and set(starts[:-1]) <= {a for a, _l in lines}, name
        for (file, first, what), end in zip(r.files, starts[1:]):
            text = ["; " + what, "; docs/formats/battle-scripts.md describes the commands.", ""] + [x for a, part in lines if first <= a < end for x in part]
            _write(os.path.join(top, file + ".txt"), re.sub("\n{3,}", "\n\n", "\n".join(text).rstrip("\n") + "\n"))
    if not os.path.exists(os.path.join(top, NAMES)):
        _write(os.path.join(top, NAMES), NAMES_HEAD)


def _write(path, text):
    with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(path + ".new", path)


# ------------------------------------------------------------------------------------------------ files -> ROM

def _lines(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read().split("\n")
    except FileNotFoundError:
        raise ObjError("%s is missing" % path) from None
    except UnicodeDecodeError as e:
        raise ObjError("%s: byte %d is no UTF-8" % (path, e.start)) from None


class Built:
    """A range out of its files: items [(where, offset, item)], labels {name: offset}, data, fields [(offset, offset it leads to)]."""

    def __init__(self, top, name, names):
        self.range, self.items, self.labels, self.at = RANGES[name], [], {}, {}
        size, self.wheres = 0, {}
        for file, _first, _what in self.range.files:
            for n, raw in enumerate(_lines(os.path.join(top, file + ".txt")), 1):
                text, where = _code(raw), "%s.txt:%d" % (file, n)
                if not text:
                    continue
                try:
                    m = re.fullmatch(r"([A-Za-z_]\w*):", text)
                    if m:
                        if m[1] in self.labels:
                            raise ObjError("the label %s is there already: %s" % (m[1], self.wheres[m[1]]))
                        self.labels[m[1]], self.wheres[m[1]] = size, where
                        continue
                    if not raw[0].isspace():
                        raise ObjError("a label ends with a colon, a command has blanks in front of it: '%s'" % text)
                    words = text.split()
                    item = L.parse_list(text) if words[0] in L.SIZES else L.parse_op(words, names)
                    self.items.append((where, size, item))
                    self.at[size] = item
                    size += item.size
                except ObjError as e:
                    raise ObjError("%s: %s" % (where, e)) from None
        first = self.range.first & 0xFFFF
        if first + size > 0x10000:
            raise ObjError("%s: the scripts are %d bytes too long for the bank" % (self.range.files[-1][0], first + size - 0x10000))
        self.size, self.fields, out = size, [], bytearray()
        for where, at, item in self.items:
            values = list(item.values)
            for offset, kind, i in item.pointers():
                goal = self.labels.get(values[i])
                if goal is None:
                    raise ObjError("%s: no label %s in these files: %s" % (where, values[i], ", ".join(f[0] for f in self.range.files)))
                self._check(where, item, kind, values[i], goal)
                self.fields.append((at + offset, goal))
                values[i] = first + goal
            out += type(item)(item.command, values).data() if isinstance(item, L.Op) else L.List(item.kind, values).data()
        self.data = bytes(out)
        assert len(self.data) == size

    def _check(self, where, item, kind, name, goal):
        """Is what stands at the label what the command wants?"""
        there = self.at.get(goal)
        if kind == "script":
            if not isinstance(there, L.Op):
                raise ObjError("%s: at %s stands no command" % (where, name))
        elif kind is not None:
            if not isinstance(there, L.List) or there.kind != kind:
                raise ObjError("%s: at %s stands no `%s`" % (where, name, kind))
            if kind not in ("table", "words"):
                n = item.field("steps" if kind == "steps" else "count")
                have, at = 0, goal
                while isinstance(self.at.get(at), L.List) and self.at[at].kind == kind:
                    have += len(self.at[at])
                    at += self.at[at].size
                if not n:
                    raise ObjError("%s: the list has to have a value: count is 1 at least" % where)
                if have < n:
                    raise ObjError("%s: %d values, but at %s stand %d" % (where, n, name, have))

    def table(self, offset):
        """The offsets in the lines `table` from here on."""
        leads, out = dict(self.fields), []
        while isinstance(self.at.get(offset), L.List) and self.at[offset].kind == "table":
            out += [leads[offset + 2 * i] for i in range(len(self.at[offset]))]
            offset += self.at[offset].size
            if offset in self.labels.values():
                break
        return out


def _code(line):
    quoted = False
    for i, c in enumerate(line):
        if c == '"':
            quoted = not quoted
        elif c == ";" and not quoted:
            return line[:i].strip()
    return line.strip()


def _check_tables(rom, built):
    """Do the tables lead to what the engine takes there, and is none shorter than in the ROM? The engine and the records of the monsters count the places."""
    old = scans(rom)
    for name, (range_, address) in SETS_OF.items():
        b, first = built[range_], RANGES[range_].first & 0xFFFF
        where = {at: w for w, at, _i in b.items}
        top = b.table(0)[0] if range_ in ("fighters", "events") else 0
        sets, have = b.table(top), len(old[range_][0][address & 0xFFFF].values)
        if len(sets) < have:
            raise ObjError("%s: this table has %d sets, the game needs %d" % (where.get(top, RANGES[range_].files[0][0]), len(sets), have))
        for n, a in enumerate(sets):
            if not isinstance(b.at.get(a), L.List) or b.at[a].kind != "table":
                raise ObjError("%s: set %d leads to no `table`" % (where[max(at for at in where if at <= top + 2 * n)], n))
            for k, script in enumerate(b.table(a)):
                if not isinstance(b.at.get(script), L.Op):
                    raise ObjError("%s: script %d of set %d is no command" % (where[a], k, n))
    for name, r in RANGES.items():
        if r.counted:
            b, (n, kind) = built[name], r.counted
            where = {at: w for w, at, _i in b.items}
            words = b.table(0)
            if len(words) < n:
                raise ObjError("%s: this table has %d words, the game needs %d" % (where.get(0, r.files[0][0]), len(words), n))
            for a in words:
                if not isinstance(b.at.get(a), L.List) or b.at[a].kind != kind:
                    raise ObjError("%s: here has to stand `%s`" % (where.get(a, where[0]), kind))


def _check_ends(rom, built):
    """A script that goes on into a list would run its numbers as commands. The ROM has some behind calls that never come back."""
    for name, b in built.items():
        for (where, _at, item), after in zip(b.items, b.items[1:] + [None]):
            if isinstance(item, L.Op) and not item.command.ends and item.command.name not in ("call", "join_monster") and (after is None or not isinstance(after[2], L.Op)):
                raise ObjError("%s: the script goes on behind %s, but no command stands there" % (where, item.command.name))


def _check_sets(built):
    """Has the set that a command asks for a script with this number?"""
    tables = {}
    for name, (range_, address) in SETS_OF.items():
        b = built[range_]
        first = b.table(0)[0] if range_ in ("fighters", "events") else 0
        tables[name] = b, b.table(first)
    for b in built.values():
        for where, _at, item in b.items:
            if isinstance(item, L.Op) and item.command.name in tables:
                other, sets = tables[item.command.name]
                n, entry = item.field("set"), item.field("entry")
                if n >= len(sets):
                    raise ObjError("%s: there are the sets 0 to %d, not %d" % (where, len(sets) - 1, n))
                have = len(other.table(sets[n]))
                if entry & 1 or entry // 2 >= have:
                    raise ObjError("%s: set %d has the scripts 0 to %d, not %s" % (where, n, have - 1, L.TYPES["entry"].show(entry, None)))


def build(rom, top):
    """{range: Built}"""
    names = names_of(rom, top)
    built = {name: Built(top, name, names) for name in RANGES}
    _check_tables(rom, built)
    _check_ends(rom, built)
    _check_sets(built)
    return built


def fields(rom):
    """[(address, address it leads to)] of the ROM's own scripts"""
    out = []
    for name, r in RANGES.items():
        for a, item in scans(rom)[name][0].items():
            out += [((r.first & 0xFF0000) + a + offset, (r.first & 0xFF0000) + item.values[i]) for offset, _kind, i in item.pointers()]
    return sorted(out)
