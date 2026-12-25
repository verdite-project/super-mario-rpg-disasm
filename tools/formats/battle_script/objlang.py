"""The language of the battle objects, C2:0C4F (docs/formats/battle-scripts.md): bytes <-> lines of text.

commands.txt has the commands with their fields; TYPES below says how a field is shown and read.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))


class ObjError(ValueError):
    pass


def number(text, low=0, high=0xFFFF):
    m = re.fullmatch(r"(-?)(?:(\d+)|\$([0-9A-Fa-f]+))", text)
    if not m:
        raise ObjError("no number: '%s'" % text)
    v = (int(m[2]) if m[2] else int(m[3], 16)) * (-1 if m[1] else 1)
    if not low <= v <= high:
        raise ObjError("%s is not in %d to %d" % (text, low, high))
    return v


# --- the types of the fields: size, show(value, names), read(text, names) -> value; the value is the number without a sign ---

class Number:
    pointer = None

    def __init__(self, size=1, form="d"):
        self.size, self.form, self.most = size, form, (1 << 8 * size) - 1

    def show(self, v, names):
        if self.form == "x":
            return "$%0*X" % (2 * self.size, v)
        if self.form == "s" and v > self.most // 2:
            v -= self.most + 1
        return str(v)

    def read(self, text, names):
        half = self.most // 2 + 1
        return number(text, -half, self.most if self.form != "s" or text.startswith("$") else half - 1) & self.most


class Parts(Number):
    """Words joined by +: one of `choices` (below `mask`) and any of the bits in `bits`. What has no word is a number."""

    def __init__(self, choices, bits, mask=0, size=1):
        super().__init__(size)
        self.choices, self.bits, self.mask = choices, bits, mask
        self.back = {w: v for v, w in list(choices.items()) + list(bits.items())}
        assert len(self.back) == len(choices) + len(bits)

    def show(self, v, names):
        out, rest = [], v
        if self.mask and v & self.mask in self.choices:
            out, rest = [self.choices[v & self.mask]], v & ~self.mask
        for b, word in self.bits.items():
            if rest & b == b:
                out.append(word)
                rest &= ~b
        return "+".join(out + (["$%X" % rest] if rest else [])) or "0"

    def read(self, text, names):
        v, chosen = 0, None
        for word in text.split("+"):
            part = self.back.get(word)
            if part is None:
                try:
                    part = number(word, 0, self.most)
                except ObjError:
                    raise ObjError("no word '%s' here; there are %s" % (word, ", ".join(self.back))) from None
            elif word in self.choices.values():
                if chosen:
                    raise ObjError("%s and %s cannot stand together" % (chosen, word))
                chosen = word
            if v & part:
                raise ObjError("'%s': a bit of %s is there already" % (text, word))
            v |= part
        return v


class Named(Number):
    """A number for which names.txt or another codec has a word."""

    def __init__(self, kind, size=1, form="d", base=0):
        super().__init__(size, form)
        self.kind, self.base = kind, base

    def show(self, v, names):
        return names.show(self.kind, v - self.base) or super().show(v, names)

    def read(self, text, names):
        v = names.find(self.kind, text)
        if v is not None:
            return v + self.base
        if re.match(r"[A-Za-z_]", text):
            raise ObjError("no %s '%s'" % (self.kind, text))
        return super().read(text, names)


class SetNumber(Named):
    """A set of F5:0002: 0 to 4 the members, from 256 on the monsters."""

    def show(self, v, names):
        for kind, base in (("monster", 256), ("member", 0)):
            if v >= base and names.show(kind, v - base):
                return "%s:%s" % (kind, names.show(kind, v - base))
        return str(v)

    def read(self, text, names):
        kind, colon, word = text.partition(":")
        if not colon:
            return super().read(text, names)
        v = names.find(kind, word) if kind in ("monster", "member") else None
        if v is None:
            raise ObjError("no set '%s'" % text)
        return v + (256 if kind == "monster" else 0)


class Entry(Number):
    """The place of a script in a set: twice its number."""

    def show(self, v, names):
        return "$%02X" % v if v & 1 else str(v // 2)

    def read(self, text, names):
        return number(text, 0, 255) if text.startswith("$") else 2 * number(text, 0, 127)


class Variable(Number):
    def show(self, v, names):
        return "v%d" % v if v < 16 else str(v)

    def read(self, text, names):
        m = re.fullmatch(r"v(\d+)", text)
        if not m or int(m[1]) > 15:
            raise ObjError("a variable is v0 to v15, not '%s'" % text)
        return int(m[1])


class Pointer(Number):
    def __init__(self, kind):
        super().__init__(2)
        self.pointer = kind


SOURCES = ("number", "work", "work2", "own", "own_sprite", "own_fighter", "parent", "parent_sprite", "parent_fighter", "target", "target_sprite",
           "target_fighter", "bank0", "shared")
FIELD_OF = {"own": "object", "parent": "object", "target": "object", "own_sprite": "sprite", "parent_sprite": "sprite", "target_sprite": "sprite",
            "own_fighter": "fighter", "parent_fighter": "fighter", "target_fighter": "fighter", "work": "work", "bank0": "bank0", "shared": "shared"}


class Source(Number):
    """v3=5, v3=work:battleFlags, v3=target:$2E: a variable and what stands on the other side (C2:2A15)."""

    def __init__(self):
        super().__init__(3)

    def show(self, v, names):
        var, kind, value = v & 15, v >> 4 & 15, v >> 8
        if kind >= len(SOURCES):
            raise ObjError("no source %d" % kind)
        if kind == 0:
            return "v%d=%d" % (var, value - 0x10000 if value > 0xFF00 else value)
        word = SOURCES[kind]
        return "v%d=%s:%s" % (var, word, names.show(FIELD_OF.get(word, word), value) or "$%04X" % value)

    def read(self, text, names):
        m = re.fullmatch(r"(v\d+)=(?:(\w+):)?([^:]+)", text)
        if not m:
            raise ObjError("'variable=number' or 'variable=where:which', not '%s'" % text)
        var = Variable().read(m[1], names)
        if m[2] is None:
            return var | (number(m[3], -0x8000) & 0xFFFF) << 8
        if m[2] not in SOURCES[1:]:
            raise ObjError("no place '%s'; there are %s" % (m[2], ", ".join(SOURCES[1:])))
        kind = FIELD_OF.get(m[2], m[2])
        v = names.find(kind, m[3])
        if v is None:
            if not m[3].startswith("$"):
                raise ObjError("no word '%s' for %s" % (m[3], m[2]))
            v = number(m[3])
        return var | SOURCES.index(m[2]) << 4 | v << 8


AXES = {4: "x", 2: "y", 1: "height"}
WHOSE = {0: "own", 1: "target", 2: "parent"}
BATTLE = {0x0001: "over", 0x0002: "side_beaten", 0x0004: "white", 0x0020: "demo", 0x0040: "frozen", 0x0080: "reactions", 0x0100: "hit3", 0x0200: "hit2", 0x0400: "hit1",
          0x0800: "amount", 0x1000: "choosing", 0x2000: "turn", 0x4000: "event_over", 0x8000: "light"}
TYPES = {
    "u": Number(1), "s": Number(1, "s"), "h": Number(1, "x"), "u2": Number(2), "s2": Number(2, "s"), "h2": Number(2, "x"),
    "place": Parts({0: "screen", 0x10: "stand", 0x20: "target", 0x30: "parent"}, AXES, 0xF0),
    "path": Parts({0: "screen", 0x10: "stand", 0x20: "target", 0x30: "parent"}, {1: "on"}, 0xF0),
    "until": Parts({}, {4: "x", 2: "y", 1: "height", 8: "ground", 0x10: "frames"}),
    "axes": Parts({}, {**AXES, 0x80: "slow", 0x40: "reached"}),
    "speeds": Parts({}, {**AXES, 0x80: "speed", 0x40: "goal", 0x20: "change"}),
    "aim": Parts({0: "flat", 2: "space", 4: "jump", 6: "dip", 8: "leap"}, {}, 0xFF),
    "object": Parts({}, {0x80: "moves", 0x40: "turn", 0x20: "hit"}),
    "battle": Parts({}, BATTLE, size=2),
    "group": Parts({0: "first", 2: "second", 4: "third"}, {0x80: "child"}, 0x7F),
    "sequence": Parts({n: "s%d" % n for n in range(16)}, {0x10: "loop", 0x20: "stopped", 0x80: "mirrored"}, 0x0F),
    "turned": Parts({n: "s%d" % n for n in range(16)}, {0x80: "mirrored"}, 0x7F),
    "whose": Parts({**WHOSE, 3: "all"}, {0x80: "back"}, 0x7F),
    "lend": Parts({}, {0x08: "members", 0x04: "monsters", 0x40: "target", 0x20: "by_number", 0x80: "at_once"}),
    "end": Parts({0: "wipes", 1: "again", 2: "stopped", 4: "stays"}, {}, 0xFF),
    "message": Parts({0: "action", 1: "monster", 2: "party"}, {0x80: "two_lines", 0x40: "low", 0x20: "same_window"}, 0x1F),
    "tint": Parts({0x00: "picture", 0x10: "sprite", 0x20: "layer"}, {2: "back", 1: "half"}, 0xF0),
    "raise": Parts({0: "place", 0x10: "place1", 0x20: "goal"}, {4: "half"}, 0xF0),
    "shape": Parts({0: "none", 1: "points1", 2: "points2", 3: "circle", 4: "circle4", 5: "corners", 6: "ellipse", 7: "arc", 8: "arc8", 9: "beam", 10: "low_circle"},
                   {0x80: "second", 0x40: "kept"}, 0x3F),
    "layers": Parts({0: "plain", 0x10: "with_all", 0x20: "on_sprites", 0x30: "on_all"}, {2: "layer2", 4: "layer3", 1: "clipped", 8: "keep"}, 0xF0),
    "light": Parts({0: "above_comes", 1: "above_goes", 2: "below_comes", 3: "below_goes"}, {}, 0xFFFF, 2),
    "flags": Parts({}, {0x80: "used", 0x40: "behind", 0x01: "seen", 0x02: "copy", 0x04: "square16", 0x08: "square8", 0x10: "still"}),
    "flags2": Parts({}, {0x01: "first", 0x02: "copying", 0x04: "ended", 0x08: "loops", 0x10: "stopped", 0x20: "colours", 0x40: "keep", 0x80: "kept"}),
    "source": Source(), "set": SetNumber("set", 2), "entry": Entry(), "var": Variable(),
    "common": Named("common", 2), "event": Named("event", 2), "sprite": Named("sprite", 2), "effect": Named("effect"), "song": Named("song"),
    "picture": Named("picture"), "ground": Named("ground"), "monster": Named("monster"), "member": Named("member"), "fx": Named("fx"),
    "join": Parts({}, {0x80: "starts", 0x40: "own_script"}),
    "script": Pointer("script"), "scripts": Pointer("table"), "sets": Pointer("table"), "words": Pointer("words"), "steps": Pointer("steps"),
    "goals": Pointer("goals"), "colours": Pointer("colours"), "rows": Pointer("rows"),
}
FX = ("star_fall", "ball_of_light", "meteor", "circle", "nothing4", "star_shrinks", "floors", "turned_ground", "light_column", "ray", "rays", "second_ground",
      "rewards", "ground_at", "lines", "monster_layers", "last_battle", "shapes", "star_turns", "star_jumps", "fade_pictures", "nothing21")


class Command:
    """A line of commands.txt."""

    def __init__(self, code, name, ends, fields, text):
        self.code, self.name, self.ends, self.fields, self.text = code, name, ends, fields, text
        self.many = fields[0][1] if len(fields) == 1 and fields[0][1] in ("words1", "bytes1") else None     # a count and so many values

    def head(self):
        return bytes(self.code)


def _commands():
    out = []
    with open(os.path.join(HERE, "commands.txt"), encoding="utf-8") as f:
        for line in f:
            m = re.match(r"([0-9A-F]{2})(?:\.([0-9A-F]{2}))? (\w+)(\*?)((?: \w+:\w+)*) ; (.*)", line)
            if m:
                fields = [tuple(x.split(":")) for x in m[5].split()]
                assert all(t in TYPES or t in ("words1", "bytes1") for _n, t in fields), line
                out.append(Command([int(x, 16) for x in (m[1], m[2]) if x], m[3], bool(m[4]), fields, m[6]))
            else:
                assert line.startswith("#"), line
    return out


COMMANDS = _commands()
BY_CODE = {tuple(c.code): c for c in COMMANDS}
BY_NAME = {c.name: c for c in COMMANDS}
PARADE = 0xE3
assert len(BY_CODE) == len(BY_NAME) == len(COMMANDS) == 230 + 20


class Op:
    """One command with the numbers of its fields; those of the Pointers become labels in the text."""
    kind = "script"

    def __init__(self, command, values):
        self.command, self.values = command, values

    @property
    def size(self):
        c = self.command
        if c.many:
            return len(c.code) + 1 + len(self.values[0]) * (2 if c.many == "words1" else 1)
        return len(c.code) + sum(TYPES[t].size for _n, t in c.fields)

    def pointers(self):
        """[(offset in the command, kind of the place, place in values)]"""
        out, at = [], len(self.command.code)
        if not self.command.many:
            for i, (_n, t) in enumerate(self.command.fields):
                if TYPES[t].pointer:
                    out.append((at, TYPES[t].pointer, i))
                at += TYPES[t].size
        return out

    def data(self):
        c = self.command
        if c.many:
            size = 2 if c.many == "words1" else 1
            return bytes(c.code + [len(self.values[0])]) + b"".join(v.to_bytes(size, "little") for v in self.values[0])
        return bytes(c.code) + b"".join(v.to_bytes(TYPES[t].size, "little") for (_n, t), v in zip(c.fields, self.values))

    def field(self, name):
        return self.values[[n for n, _t in self.command.fields].index(name)]

    def show(self, names, label):
        c = self.command
        if c.many:
            return " ".join([c.name] + [(TYPES["s2"] if c.many == "words1" else TYPES["h"]).show(v, names) for v in self.values[0]])
        out = []
        for (n, t), v in zip(c.fields, self.values):
            text = label(v) if TYPES[t].pointer else TYPES[t].show(v, names)
            out.append(text if len(c.fields) == 1 or t == "source" else "%s=%s" % (n, text))
        return " ".join([c.name] + out)


def list_at(kind, data, at):
    """A list with its number in front."""
    n = data[at]
    if at + 1 + n > len(data):
        raise ObjError("%s: %d values are too many" % (kind, n))
    return List(kind, list(data[at + 1:at + 1 + n]))


def op_at(data, at):
    """The command at this place, or None where there is none."""
    if at >= len(data):
        return None
    code = (data[at],)
    if code[0] == PARADE:
        code += (data[at + 1] if at + 1 < len(data) else 0xFF,)
    c = BY_CODE.get(code)
    if c is None:
        return None
    pos, values = at + len(code), []
    if c.many:
        size, n = 2 if c.many == "words1" else 1, data[pos] if pos < len(data) else 0
        values.append([int.from_bytes(data[pos + 1 + i * size:pos + 1 + (i + 1) * size], "little") for i in range(n)])
    else:
        for _n, t in c.fields:
            values.append(int.from_bytes(data[pos:pos + TYPES[t].size], "little"))
            pos += TYPES[t].size
    op = Op(c, values)
    return op if at + op.size <= len(data) else None


def parse_op(words, names):
    c = BY_NAME.get(words[0])
    if c is None:
        raise ObjError("no command '%s'" % words[0])
    if c.many:
        t = TYPES["s2" if c.many == "words1" else "h"]
        if len(words) > 256:
            raise ObjError("%s: more than 255 values" % c.name)
        return Op(c, [[t.read(w, names) for w in words[1:]]])
    left, values = words[1:], []
    for n, t in c.fields:
        kind = TYPES[t]
        if len(c.fields) == 1 or t == "source":
            word = left.pop(0) if left else None
        else:
            word = next((w for w in left if w.startswith(n + "=")), None)
            if word:
                left.remove(word)
                word = word[len(n) + 1:]
        if not word:
            raise ObjError("%s: %s is missing" % (c.name, n))
        try:
            values.append(word if kind.pointer else kind.read(word, names))
        except ObjError as e:
            raise ObjError("%s, %s: %s" % (c.name, n, e)) from None
        if kind.pointer and not re.fullmatch(r"[A-Za-z_]\w*", word):
            raise ObjError("%s, %s: a label, not '%s'" % (c.name, n, word))
    if left:
        raise ObjError("%s: too much: '%s'; its fields: %s" % (c.name, left[0], ", ".join(n for n, _t in c.fields) or "none"))
    return Op(c, values)


# --- what is no command: lists of values, one of the words in LISTS in front ---

class List:
    """table: addresses of scripts, sets or tables; steps, goals, colours, rows, words, bytes: numbers; letters, name: their number in front."""

    def __init__(self, kind, values):
        self.kind, self.values = kind, values

    def __len__(self):
        return len(self.values)

    @property
    def size(self):
        return len(self.values) * SIZES[self.kind] + (self.kind in COUNTED)

    def data(self):
        size = SIZES[self.kind]
        return bytes([len(self.values)] * (self.kind in COUNTED)) + b"".join(v.to_bytes(size, "little") for v in self.values)

    def pointers(self):
        return [(2 * i, None, i) for i in range(len(self.values))] if self.kind == "table" else []

    def show(self, names, label):
        """Lines: so many values in each."""
        if self.kind == "name":
            return ['name "%s"' % "".join(NAME_LETTERS[v] if v < len(NAME_LETTERS) else "[%d]" % v for v in self.values)]
        text = [label(v) for v in self.values] if self.kind == "table" else [_show_item(self.kind, v) for v in self.values]
        if self.kind in COUNTED:
            return [" ".join([self.kind] + text)]
        many = {"table": 8, "bytes": 16, "goals": 1, "steps": 12}.get(self.kind, 8)
        return [" ".join([self.kind] + text[i:i + many]) for i in range(0, len(text), many)]


SIZES = {"table": 2, "words": 2, "bytes": 1, "steps": 2, "goals": 8, "colours": 2, "rows": 2, "letters": 1, "name": 1}
COUNTED = ("letters", "name")
NAME_LETTERS = "_ABCDEFGHIJKLMNOPQRSTUVWXYZ. "          # of the parade (FF:B5E3)
# the numbers of an item with more than one: [(size, form)]
ITEMS = {"steps": "s s", "rows": "u u", "goals": "s2 s2 s2 u u"}


def list_of(kind, data):
    size = SIZES[kind]
    return List(kind, [int.from_bytes(data[i:i + size], "little") for i in range(0, len(data), size)])


def _show_item(kind, v):
    if kind == "letters":
        return str(v)
    if kind not in ITEMS:
        return "$%0*X" % (2 * SIZES[kind], v)
    out = []
    for t in ITEMS[kind].split():
        size = TYPES[t].size
        out.append(TYPES[t].show(v & (1 << 8 * size) - 1, None))
        v >>= 8 * size
    return ",".join(out)


def _read_name(text):
    m = re.fullmatch(r'name\s+"([^"]*)"', text)
    if not m:
        raise ObjError('name "THE LETTERS"')
    out = []
    for number_, letter in re.findall(r"\[(\d+)\]|(.)", m[1]):
        if not number_ and letter not in NAME_LETTERS:
            raise ObjError("name: no letter '%s'; there are %s" % (letter, NAME_LETTERS))
        out.append(number(number_, 0, 255) if number_ else NAME_LETTERS.index(letter))
    if len(out) > 255:
        raise ObjError("name: more than 255 letters")
    return List("name", out)


def parse_list(text):
    words = text.split()
    kind, values = words[0], []
    if kind == "name":
        return _read_name(text)
    if len(words) < 2:
        raise ObjError("%s: no values" % kind)
    for w in words[1:]:
        if kind == "table":
            if not re.fullmatch(r"[A-Za-z_]\w*", w):
                raise ObjError("table: a label, not '%s'" % w)
            values.append(w)
        elif kind in ITEMS:
            types, parts = ITEMS[kind].split(), w.split(",")
            if len(parts) != len(types):
                raise ObjError("%s: %d numbers joined by commas, not '%s'" % (kind, len(types), w))
            v = at = 0
            for t, p in zip(types, parts):
                v |= TYPES[t].read(p, None) << at
                at += 8 * TYPES[t].size
            values.append(v)
        else:
            values.append(number(w, 0, (1 << 8 * SIZES[kind]) - 1))
    if kind in COUNTED and len(values) > 255:
        raise ObjError("%s: more than 255 values" % kind)
    return List(kind, values)
