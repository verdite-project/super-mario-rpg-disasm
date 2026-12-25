"""The two languages of the field, events and actions: bytes <-> commands <-> text (docs/script.md, docs/formats/script-commands.md; commands.txt says what there is).

    items = decode(data, start, end, "event")       Op, Block and Label objects, one behind the other
    lines = show(items, names)
    items = parse(lines, language, names)           ScriptError has the line
    data, places = assemble(items, labels)
"""
import collections
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = {"label": 2, "x2": 2, "n2": 2, "s2": 2, "event2": 2, "action2": 2}
FLAGS, BYTES, WORDS = 0x7040, 0x70A0, 0x7000
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")
# The numbers of objects in a script (C0:E3F8; C0:3EA5-3EE7)
OBJECTS = {**{n: "member%d" % n for n in range(7)}, 7: "self", 8: "first", 9: "second", 10: "third", 11: "leader", 12: "camera", 13: "layer1", 14: "layer2", 15: "layer3",
           **{0x10 + n: "in_%04X" % (0x70A8 + n) for n in range(4)}, **{0x14 + n: "thing%d" % n for n in range(28)}}
# How many there are of the numbers a value names, and how a number without a name is written
KINDS = {"obj": 0x40, "item": 0x100, "song": 0x100, "effect": 0x100, "map": 0x200, "text": 0x1000, "event": 0x1000, "action": 0x400}
HEX = {"map": 3, "text": 4, "event": 3, "action": 3}


class ScriptError(Exception):
    def __init__(self, text, line=None):
        super().__init__(text)
        self.line = line


Param = collections.namedtuple("Param", "name type low bits optional")
Label = collections.namedtuple("Label", "name")                             # in decoded items the name is an offset
Pick = collections.namedtuple("Pick", "value low bits")                     # which form of a command: the bits of its parameters that say so


class Command:
    def __init__(self, language, line, number):
        head, _, self.what = line.partition(" ; ")
        words = head.split()
        m = re.match(r"(FD)?([0-9A-F]{2})(?:-(?:FD)?([0-9A-F]{2}))?(?:/(\d+)@(\d+)(?:-(\d+))?)?$", words[0])
        if not m or len(words) < 2:
            raise ValueError("commands.txt:%d: %s" % (number, line))
        self.language, self.second = language, bool(m[1])
        self.codes = range(int(m[2], 16), int(m[3] or m[2], 16) + 1)
        self.pick = Pick(int(m[4]), int(m[5]), int(m[6] or m[5]) - int(m[5]) + 1) if m[4] else None
        self.name, self.ends = words[1].rstrip("*"), words[1].endswith("*")
        rest = words[2:]
        self.size = int(rest.pop(0)[1:-1]) if rest and rest[0][0] == "[" else None
        self.params, at = [], 0
        for w in rest:
            name, kind = w.split(":")
            optional, kind = kind.endswith("?"), kind.rstrip("?")
            kind, _, bits = kind.partition("@")
            if kind == "code":
                self.params.append(Param(name, kind, None, 0, optional))
                continue
            if bits:
                low, _, high = bits.partition("-")
                low, high = int(low), int(high or low)
            else:
                low, high = at, at + 8 * SIZES.get(kind, 1) - 1
            self.params.append(Param(name, kind, low, high + 1 - low, optional or kind == "bit"))
            at = high + 1
        if self.size is None:
            self.size = (at + 7) // 8
        self.flags = any(p.type == "flag" for p in self.params)
        self.variant = len(self.codes) > 1 and not self.flags and not any(p.type == "code" for p in self.params)
        used = 0
        for p in self.params:
            if p.low is not None:
                mask = (1 << p.bits) - 1 << p.low
                if used & mask or p.low + p.bits > 8 * self.size:
                    raise ValueError("commands.txt:%d: the bits of %s" % (number, p.name))
                used |= mask
        if self.pick:
            used |= (1 << self.pick.bits) - 1 << self.pick.low
        self.rest = (1 << 8 * self.size) - 1 & ~used
        self.labels = [p.low // 8 for p in self.params if p.type == "label"]


def load():
    out, language = [], None
    with open(os.path.join(HERE, "commands.txt"), encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            line = line.rstrip()
            if line.startswith("== "):
                language = line[3:]
            elif line and line[0] != "#":
                out.append(Command(language, line, number))
    return out


COMMANDS = load()
BY_CODE, BY_NAME = collections.defaultdict(list), {}
for _c in COMMANDS:
    for _code in _c.codes:
        BY_CODE[_c.language, _c.second, _code].append(_c)
    if (_c.language, _c.name) in BY_NAME:
        raise ValueError("commands.txt: the name %s stands twice" % _c.name)
    BY_NAME[_c.language, _c.name] = _c
# Codes 00-2F of the events give an object something to do: a script of its own behind them, or a command of the language `act` (C0:3EA5, table C0:C685)
OBJECT_CODES, FIRST_ACT = 0x30, 0xF0
BLOCKS = {"act": None, "act_after": 0xF0, "act_drop": 0xF1}      # name: code behind the object; then the number of bytes, bit 7: the event waits


def most_bytes(block):
    return 0x6F if block.kind == "act" and block.wait else 0x7F         # from F0 on it would be another command


class Op:
    """A command: its code, the values by name; `who` is the object of a command of the language `act`."""

    def __init__(self, command, code, values, who=None, line=None):
        self.command, self.code, self.values, self.who, self.line = command, code, values, who, line

    @property
    def size(self):
        return self.command.size + (2 if self.command.language == "act" or self.command.second else 1)

    def targets(self):
        return [v.name for v in self.values.values() if isinstance(v, Label)]


class Block:
    """Commands for an object inside an event (`kind` of BLOCKS), or commands for objects between the events (kind None)."""

    def __init__(self, kind, who, wait, items, line=None):
        self.kind, self.who, self.wait, self.items, self.line = kind, who, wait, items, line

    @property
    def head(self):
        return 0 if self.kind is None else 2 if self.kind == "act" else 3

    @property
    def size(self):
        return self.head + sum(size(i) for i in self.items)


def size(item):
    return 0 if isinstance(item, Label) else item.size


# ------------------------------------------------------------------------------------------------ bytes -> items

def command_at(data, at, language, who=None):
    second = data[at] == 0xFD and language != "act"
    code = data[at + second]
    found = BY_CODE.get((language, second, code), ())
    start = at + 1 + second
    for c in found:
        packed = int.from_bytes(data[start:start + c.size], "little")
        if c.pick and packed >> c.pick.low & (1 << c.pick.bits) - 1 != c.pick.value:
            continue
        values = {}
        for p in c.params:
            if p.type == "code":
                values[p.name] = code - c.codes[0]
                continue
            v = packed >> p.low & (1 << p.bits) - 1
            if p.type == "label":
                v = Label(v)
            elif p.type == "flag":
                v |= code - c.codes[0] << 8
            elif p.type in ("s", "s2") and v >> p.bits - 1:
                v -= 1 << p.bits
            values[p.name] = v
        if c.variant and code != c.codes[0]:
            values["variant"] = code - c.codes[0]
        if packed & c.rest:
            values["rest"] = packed & c.rest
        return Op(c, code, values, who)
    raise ScriptError("no command %s%02X of the language %s at %04X" % ("FD " if second else "", code, language, at))


def _run(data, at, end, language, chunks, out):
    while at < end:
        if language == "event" and at in chunks:
            stop, items = _chunk(data, at, end)
            out.append((at, Block(None, None, False, items)))
            at = stop
        elif language == "event" and data[at] < OBJECT_CODES:
            who, b = data[at], data[at + 1]
            if b < FIRST_ACT + 2:
                kind = "act" if b < FIRST_ACT else "act_after" if b == FIRST_ACT else "act_drop"
                start = at + (2 if kind == "act" else 3)
                n = data[start - 1]
                items = []
                stop = _run(data, start, start + (n & 0x7F), "action", (), items)
                if stop != start + (n & 0x7F):
                    raise ScriptError("the commands of the object at %04X do not end with it" % at)
                out.append((at, Block(kind, who, n >> 7, items)))
                at = stop
            else:
                op = command_at(data, at + 1, "act", who)
                out.append((at, op))
                at += op.size
        else:
            op = command_at(data, at, language)
            out.append((at, op))
            at += op.size
    return at


def _chunk(data, at, end):
    """Commands for objects between the events: up to one that never goes on and that none of them jumps over"""
    far, items = at, []
    while at < end:
        op = command_at(data, at, "action")
        items.append((at, op))
        at += op.size
        far = max([far] + [t for t in op.targets() if t <= at + 0x200])
        if op.command.ends and at > far:
            break
    return at, items


def _walk(items):
    """(offset, item, language) of all commands"""
    for at, i in items:
        if isinstance(i, Block):
            yield at, i, "event"
            for a, o in i.items:
                yield a, o, "action"
        else:
            yield at, i, "event"


def decode(data, start, end, language):
    """[(offset, Op or Block)]; Blocks hold the same. Jumps out of the script of an object lead to commands for objects that stand between the events."""
    chunks = set()
    while True:
        out, error, stop = [], None, end
        try:
            stop = _run(data, start, end, language, chunks, out)
        except ScriptError as e:                    # commands for objects read as an event, or an end inside a command
            error = e
        except IndexError:
            error = ScriptError("the last command goes over the end")
        inside, ends, wanted = set(), set(), set()
        for at, i, lang in _walk(out):
            if lang == "action":
                inside.add(at)
            elif isinstance(i, Block):
                ends.add(at + _size(i))
        for _at, i, lang in _walk(out) if language == "event" else ():
            if lang == "action":
                wanted |= {t for t in i.targets() if t not in inside and t not in ends and t not in chunks}
        if not wanted:
            break
        # the first one only: behind it all may be read differently
        chunks.add(min(wanted))
    if error:
        raise error
    if stop != end:
        raise ScriptError("the last command does not end at %04X but at %04X" % (end, stop))
    return out


def _size(block):
    return block.head + sum(o.size for _a, o in block.items)


def starts(items):
    """Offsets where a label can stand: commands of the outer level, commands in a block, ends of blocks"""
    out = {}
    for at, i, lang in _walk(items):
        out.setdefault(at, lang)
        if isinstance(i, Block):
            out.setdefault(at + _size(i), "event")
    return out


# ------------------------------------------------------------------------------------------------ text

def _hex(v):
    return "$%X" % v if v >= 0 else "-$%X" % -v


def show_value(kind, v, names):
    if isinstance(v, Label):
        return str(v.name)
    if kind == "obj8":
        return show_value("obj", v & 0x7F, names) + (" squares" if v >> 7 else "")
    if kind == "label":
        return "$%04X" % v
    base = {"event2": "event", "action2": "action"}.get(kind, kind)
    if (base, v) in names:
        return names[base, v]
    if kind == "obj" and v in OBJECTS:
        return OBJECTS[v]
    if kind == "flag":
        return "f%04X.%d" % (FLAGS + (v >> 3), v & 7)
    if kind == "byte":
        return "b%04X" % (BYTES + v)
    if kind == "var":
        return "w%04X" % (WORDS + 2 * v)
    if kind in ("x", "x2", "obj"):
        return _hex(v)
    if base in HEX:
        return "$%0*X" % (HEX[base], v)
    return str(v)


def show_op(op, names):
    c, words = op.command, []
    for p in c.params:
        v = op.values[p.name]
        if p.type == "bit":
            if v:
                words.append(p.name)
        elif p.optional:
            if v:
                words.append("%s=%s" % (p.name, show_value(p.type, v, names)))
        else:
            words.append(show_value(p.type, v, names))
    for extra in ("variant", "rest"):
        if op.values.get(extra):
            words.append("%s=%s" % (extra, _hex(op.values[extra])))
    if op.who is not None:
        words.insert(0, show_value("obj", op.who, names))
    return (op.command.name + " " + ", ".join(words)).rstrip()


def show(items, names, labels):
    """Lines of [(offset, item)]; labels: {offset: [names]}, taken out as they are written."""
    out = []

    def at_place(at, indent):
        for n in labels.pop(at, ()):
            out.append("%s%s:" % (indent, n))

    for at, i in items:
        at_place(at, "")
        if isinstance(i, Block):
            if i.kind is None:
                out.append("    actions:")
            else:
                out.append("    %s %s%s:" % (i.kind, show_value("obj", i.who, names), ", wait" if i.wait else ""))
            for a, o in i.items:
                at_place(a, "      ")
                out.append("        " + show_op(o, names))
        else:
            out.append("    " + show_op(i, names))
    return out


# ------------------------------------------------------------------------------------------------ text -> items

def number(word, line, what):
    m = re.match(r"(-?)(?:\$([0-9A-Fa-f]+)|(\d+))$", word)
    if not m:
        raise ScriptError("%s: %s is no number and no name that is known" % (what, word), line)
    v = int(m[2], 16) if m[2] else int(m[3])
    return -v if m[1] else v


class Names(dict):
    """(kind, number) -> name; numbers: (kind, name) -> number"""

    def __init__(self):
        super().__init__()
        self.numbers = {}
        for n, name in OBJECTS.items():
            self.numbers["obj", name] = n

    def add(self, kind, n, name, line=None):
        if not IDENT.match(name) or re.match(r"[wbf]7[01][0-9A-F]{2}(\.\d)?$", name):
            raise ScriptError("%s is no name: letters, digits and _, no digit first" % name, line)
        if (kind, n) in self or (kind, name) in self.numbers and self.numbers[kind, name] != n:
            raise ScriptError("%s %s: this number or this name is there already" % (kind, name), line)
        self[kind, n] = name
        self.numbers[kind, name] = n


def read_value(p, word, names, line):
    what = p.name
    if p.type == "label":
        if re.match(r"\$[0-9A-F]{4}$", word):         # a jump of the original that leads to no command
            return int(word[1:], 16)
        if not IDENT.match(word):
            raise ScriptError("%s: %s is no label" % (what, word), line)
        return Label(word)
    if p.type == "obj8":
        w = word.split()
        if len(w) > 2 or len(w) == 2 and w[1] != "squares":
            raise ScriptError("%s: %s" % (what, word), line)
        return read_value(p._replace(type="obj"), w[0], names, line) | (len(w) == 2) << 7
    base = {"event2": "event", "action2": "action"}.get(p.type, p.type)
    if (base, word) in names.numbers:
        return names.numbers[base, word]
    m = re.match(r"([wbf])(7[01][0-9A-F]{2})(?:\.([0-7]))?$", word)
    if p.type in ("var", "byte", "flag"):
        if not m or m[1] != p.type[0].replace("v", "w") or (m[3] is None) == (p.type == "flag"):
            raise ScriptError("%s: %s is no %s" % (what, word, {"var": "word (w7000 to w71FE)", "byte": "byte (b70A0 to b719F)", "flag": "flag (f7040.0 to f709F.7)"}[p.type]), line)
        a = int(m[2], 16)
        v = (a - FLAGS) * 8 + int(m[3]) if p.type == "flag" else a - BYTES if p.type == "byte" else (a - WORDS) // 2 if not a & 1 else -1
        if not 0 <= v < (0x300 if p.type == "flag" else 0x100):
            raise ScriptError("%s: there is no %s" % (what, word), line)
        return v
    v = number(word, line, what)
    low, high = (-(1 << p.bits - 1), (1 << p.bits - 1) - 1) if p.type in ("s", "s2") else (0, (1 << p.bits) - 1)
    high = min(high, KINDS.get(base, 1 << 16) - 1)
    if not low <= v <= high:
        raise ScriptError("%s: %s is not from %d to %d" % (what, word, low, high), line)
    return v


def parse_op(language, name, words, names, line, who=None):
    c = BY_NAME.get((language, name))
    if c is None:
        other = [lang for lang in ("event", "action", "act") if (lang, name) in BY_NAME]
        raise ScriptError("no command %s%s" % (name, " here; it is one for %s" % ("events" if other[0] == "event" else "objects") if other else ""), line)
    values, code = {p.name: 0 for p in c.params if p.optional}, c.codes[0]
    plain, named = [w for w in words if "=" not in w and not any(p.type == "bit" and p.name == w for p in c.params)], [w for w in words if "=" in w]
    want = [p for p in c.params if not p.optional]
    if len(plain) != len(want):
        raise ScriptError("%s has %d values%s, here are %d" % (name, len(want), " (%s)" % ", ".join(p.name for p in want) if want else "", len(plain)), line)
    for p in c.params:
        if p.type == "bit":
            values[p.name] = int(p.name in words)
            if words.count(p.name) > 1:
                raise ScriptError("%s stands twice" % p.name, line)
    for p, w in zip(want, plain):
        if p.type == "code":
            values[p.name] = v = number(w, line, p.name)
            if not 0 <= v < len(c.codes):
                raise ScriptError("%s: %s is not from 0 to %d" % (p.name, w, len(c.codes) - 1), line)
            code += v
        else:
            values[p.name] = v = read_value(p, w, names, line)
            if p.type == "flag":
                code += v >> 8
    seen = set()
    for w in named:
        key, _, text = (x.strip() for x in w.partition("="))
        p = next((p for p in c.params if p.name == key and p.optional and p.type != "bit"), None)
        if key in seen:
            raise ScriptError("%s stands twice" % key, line)
        seen.add(key)
        if p:
            values[key] = read_value(p, text, names, line)
        elif key == "variant" and c.variant:
            v = number(text, line, key)
            if not 0 <= v < len(c.codes):
                raise ScriptError("variant is not from 0 to %d" % (len(c.codes) - 1), line)
            code += v
            values[key] = v
        elif key == "rest" and c.rest:
            values[key] = number(text, line, key)
            if values[key] & ~c.rest:
                raise ScriptError("rest can only have the bits %s" % _hex(c.rest), line)
        else:
            raise ScriptError("%s has no value %s" % (name, key), line)
    return Op(c, code, values, who, line)


OBJ = Param("the object", "obj", 0, 8, False)


def parse(lines, language, names, first=1):
    """[(line, ("event", number)) or Op, Block, Label] of the lines of a file. `event $105` or `action $105`: a script with this number starts here."""
    out, block = [], None
    for n, raw in enumerate(lines, first):
        text = raw.split("#")[0].rstrip()
        if not text:
            continue
        if "\t" in text:
            raise ScriptError("a tab: indent with spaces", n)
        indent = len(text) - len(text.lstrip())
        text = text.strip()
        if indent == 0 or block is None and indent <= 4 or indent <= 4:
            block = None
        elif block is None:
            raise ScriptError("this is indented as part of commands for an object, but there are none", n)
        here = out if block is None else block.items
        lang = language if block is None else "action"
        m = re.match(r"(event|action) (\S+)$", text)
        if m and indent == 0:
            if m[1] != language:
                raise ScriptError("this file is for %ss" % language, n)
            p = Param("the number", m[1], 0, 12 if m[1] == "event" else 10, False)
            out.append((n, read_value(p, m[2], names, n)))
        elif re.match(r"[A-Za-z_]\w*:$", text) and text != "actions:":
            here.append((n, Label(text[:-1])))
        elif text.endswith(":"):
            name, _, rest = text[:-1].partition(" ")
            words = [w.strip() for w in rest.split(",")] if rest else []
            if block is not None or language != "event" or name not in BLOCKS and name != "actions":
                raise ScriptError("no commands for an object can stand here" if name in BLOCKS or name == "actions" else "no command %s with a colon" % name, n)
            if name == "actions":
                if words:
                    raise ScriptError("actions has no values", n)
                block = Block(None, None, 0, [], n)
            else:
                if not 1 <= len(words) <= 2 or len(words) == 2 and words[1] != "wait":
                    raise ScriptError("%s has an object and perhaps `wait`" % name, n)
                who = read_value(OBJ, words[0], names, n)
                if who >= OBJECT_CODES:
                    raise ScriptError("%s: an event can only move the objects 0 to %d" % (words[0], OBJECT_CODES - 1), n)
                block = Block(name, who, int(len(words) == 2), [], n)
            out.append((n, block))
        else:
            name, _, rest = text.partition(" ")
            words = [w.strip() for w in rest.split(",")] if rest else []
            if "" in words:
                raise ScriptError("a value is missing between commas", n)
            if lang == "event" and (lang, name) not in BY_NAME and ("act", name) in BY_NAME:
                if not words:
                    raise ScriptError("%s needs an object" % name, n)
                who = read_value(OBJ, words[0], names, n)
                if who >= OBJECT_CODES:
                    raise ScriptError("%s: an event can only move the objects 0 to %d" % (words[0], OBJECT_CODES - 1), n)
                here.append((n, parse_op("act", name, words[1:], names, n, who)))
            else:
                here.append((n, parse_op(lang, name, words, names, n)))
    return out


# ------------------------------------------------------------------------------------------------ items -> bytes

def encode(op, labels, places, at):
    """Bytes of an Op at offset `at`; places gets the offsets of the words that are addresses, with the offset they lead to"""
    c, packed = op.command, op.values.get("rest", 0)
    head = bytes([op.who, op.code]) if c.language == "act" else bytes([0xFD, op.code]) if c.second else bytes([op.code])
    if c.pick:
        packed |= c.pick.value << c.pick.low
    for p in c.params:
        v = op.values[p.name]
        if p.type == "code":
            continue
        if isinstance(v, Label):
            if v.name not in labels:
                raise ScriptError("no label %s in this bank" % v.name, op.line)
            v = labels[v.name]
            places.append((at + len(head) + p.low // 8, v))
        packed |= (v & (1 << p.bits) - 1) << p.low
    return head + packed.to_bytes(c.size, "little")


def layout(items, at, labels):
    """Gives all labels their offsets. -> the end"""
    for line, i in items:
        if isinstance(i, Label):
            if i.name in labels:
                raise ScriptError("the label %s is there already in this bank" % i.name, line)
            labels[i.name] = at
        elif isinstance(i, Block):
            end = layout(i.items, at + i.head, labels)
            if i.kind and end - at - i.head > most_bytes(i):
                raise ScriptError("the commands for the object have %d bytes, %s can have %d; end this one and begin another"
                                  % (end - at - i.head, i.kind + (" with wait" if i.wait else ""), most_bytes(i)), line)
            at = end
        elif isinstance(i, Op):
            at += i.size
    return at


def assemble(items, at, labels, places):
    out = bytearray()
    for _line, i in items:
        if isinstance(i, Op):
            out += encode(i, labels, places, at + len(out))
        elif isinstance(i, Block):
            body = assemble(i.items, at + len(out) + i.head, labels, places)
            if i.kind:
                code = BLOCKS[i.kind]
                out += bytes([i.who]) + (b"" if code is None else bytes([code])) + bytes([len(body) | i.wait << 7])
            out += body
    return bytes(out)
