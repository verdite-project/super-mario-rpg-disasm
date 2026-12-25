"""Files of sections with fields, and the fields of records (docs/formats/battle-data.md).

    ; a remark
    monster 1 spikey
      hp = 20
      speed = 8

A section begins at the left edge: what it is, its number, and the word that stands for it in other files. A field that has its usual value (0,
nothing) is not written. What cannot be put into the ROM is refused with the name of the file, the line and the field.
"""
import os
import re

from battletext import BattleError, Letters

WORD = re.compile(r"[a-z][a-z0-9_]*$")


class Section:
    def __init__(self, where, kind, number, symbol):
        self.where, self.kind, self.number, self.symbol, self.fields, self.used = where, kind, number, symbol, {}, set()

    def get(self, name):
        """(text, where) of a field, or (None, where the section is)."""
        self.used.add(name)
        return self.fields.get(name, (None, "%s, %s" % (self.where, name)))

    def done(self):
        left = sorted(set(self.fields) - self.used)
        if left:
            raise BattleError("%s: %s has no field %s" % (self.fields[left[0]][1], self.kind, left[0]))


def remark(line):
    """The line without what stands behind a ; outside of a text."""
    quoted = False
    for i, c in enumerate(line):
        if c == '"':
            quoted = not quoted
        elif c == ";" and not quoted:
            return line[:i]
    return line


def read_lines(path):
    """[(where, line)] of a file without remarks and empty lines."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().split("\n")
    except FileNotFoundError:
        raise BattleError("%s is missing" % path) from None
    except UnicodeDecodeError as e:
        raise BattleError("%s: byte %d is no UTF-8" % (path, e.start)) from None
    name = os.path.basename(path)
    return [("%s:%d" % (name, n), s) for n, s in ((n, remark(x).rstrip()) for n, x in enumerate(lines, 1)) if s.strip()]


def parse(path, kinds, first={}):
    """{kind: {number: Section}}. kinds: {kind: how many numbers there are, or None for a section without one}; first: {kind: its first number}."""
    out, now = {k: {} for k in kinds}, None
    for where, line in read_lines(path):
        if line[0] not in " \t":
            m = re.fullmatch(r"(\w+)(?:\s+(\d+))?(?:\s+(\w+))?", line)
            if not m or m[1] not in kinds:
                raise BattleError("%s: a section here is %s, not '%s'" % (where, " or ".join(kinds), line))
            kind, number, symbol = m[1], m[2], m[3]
            many = kinds[kind]
            if (many is None) != (number is None):
                raise BattleError("%s: '%s' %s" % (where, kind, "has no number" if many is None else "needs a number"))
            number = int(number or 0)
            if many is not None and not first.get(kind, 0) <= number < many:
                raise BattleError("%s: there are the numbers %d to %d of '%s', not %d" % (where, first.get(kind, 0), many - 1, kind, number))
            if number in out[kind]:
                raise BattleError("%s: '%s' stands there twice" % (where, line))
            if symbol == "none":
                raise BattleError("%s: 'none' stands for nothing in all files; this needs another word" % where)
            if symbol and not WORD.match(symbol):
                raise BattleError("%s: '%s' is no word of small letters, digits and _" % (where, symbol))
            now = out[kind][number] = Section(where, kind, number, symbol)
            continue
        name, sign, value = line.strip().partition("=")
        name, value = name.strip(), value.strip()
        if now is None or not sign or not name:
            raise BattleError("%s: 'field = value' in a section, not '%s'" % (where, line.strip()))
        if name in now.fields:
            raise BattleError("%s: %s stands there twice" % (where, name))
        now.fields[name] = value, "%s, %s" % (where, name)
    for kind, many in kinds.items():
        left = [n for n in range(first.get(kind, 0), 1 if many is None else many) if n not in out[kind]]
        if left:
            raise BattleError("%s: %s %s is missing" % (os.path.basename(path), kind, "" if many is None else ", ".join(map(str, left[:9]))))
    return out


def number(text, where, low=0, high=0xFFFF):
    m = re.fullmatch(r"(-?)(?:(\d+)|\$([0-9A-Fa-f]+))", text.strip())
    if not m:
        raise BattleError("%s: not a number: '%s'" % (where, text))
    v = (int(m[2]) if m[2] else int(m[3], 16)) * (-1 if m[1] else 1)
    if not low <= v <= high:
        raise BattleError("%s: %s is not in %d to %d" % (where, text, low, high))
    return v


def items(text):
    return [x.strip() for x in text.split(",")] if text.strip() else []


class Names:
    """The words for things, spells and so on, both ways: Names(rom's or the files'). tables: {kind: [word]}."""

    def __init__(self, tables):
        self.tables = tables
        self.back = {}
        for kind, words in tables.items():
            self.back[kind] = {}
            for n, w in enumerate(words):
                if w in self.back[kind]:
                    raise BattleError("%s %d and %d have the same word %s" % (kind, self.back[kind][w], n, w))
                self.back[kind][w] = n

    def show(self, kind, n):
        words = self.tables[kind]
        return words[n] if n < len(words) else "$%02X" % n

    def read(self, kind, text, where, high=0xFF):
        if text in self.back[kind]:
            return self.back[kind][text]
        if re.match(r"[-$\d]", text):
            return number(text, where, 0, high)
        raise BattleError("%s: no %s '%s'; the words are in the sections of %ss.txt" % (where, kind, text, kind))


class Field:
    """A number of `bits` bits from bit `shift` of the byte or word at `at` on. size: bytes that are read. times: the file has the number times this. last: the greatest number that makes
    sense, when the bits have room for more."""

    def __init__(self, name, at, text, size=1, shift=0, bits=None, signed=False, usual=0, times=1, last=None):
        self.name, self.at, self.text, self.size, self.shift, self.signed, self.usual, self.times = name, at, text, size, shift, signed, usual, times
        self.bits, self.last = 8 * size if bits is None else bits, last

    def mask(self):
        return ((1 << self.bits) - 1) << self.shift

    def get(self, data, base):
        v = (int.from_bytes(data[base + self.at:base + self.at + self.size], "little") & self.mask()) >> self.shift
        return v - (1 << self.bits) if self.signed and v >> self.bits - 1 else v

    def put(self, out, v):
        old = int.from_bytes(out[self.at:self.at + self.size], "little")
        out[self.at:self.at + self.size] = (old & ~self.mask() | (v & (1 << self.bits) - 1) << self.shift).to_bytes(self.size, "little")

    def show(self, v, names):
        return str(v * self.times)

    def read(self, text, where, names):
        low, high = (-(1 << self.bits - 1), (1 << self.bits - 1) - 1) if self.signed else (0, (1 << self.bits) - 1 if self.last is None else self.last)
        v = number(text, where, low * self.times, high * self.times)
        if v % self.times:
            raise BattleError("%s: a multiple of %d, not %d" % (where, self.times, v))
        return v // self.times


class Flags(Field):
    """words: {bit: word}; a bit without a word is written as bitN."""

    def __init__(self, name, at, text, words, size=1, shift=0, bits=None, usual=0):
        super().__init__(name, at, text, size, shift, bits, usual=usual)
        self.words = words

    def show(self, v, names):
        return ", ".join(self.words.get(b, "bit%d" % b) for b in range(self.bits) if v >> b & 1) or "none"

    def read(self, text, where, names):
        v = 0
        for w in [] if text == "none" else items(text):
            b = next((b for b, x in self.words.items() if x == w), None)
            if b is None and re.fullmatch(r"bit\d+", w) and int(w[3:]) < self.bits:
                b = int(w[3:])
            if b is None:
                raise BattleError("%s: not one of %s: '%s'" % (where, ", ".join(self.words.values()), w))
            if v >> b & 1:
                raise BattleError("%s: %s twice" % (where, w))
            v |= 1 << b
        return v


class Choice(Field):
    """words: {value: word}; another value is a number. Where a word is a number itself (10 per cent), only the words count."""

    def __init__(self, name, at, text, words, size=1, shift=0, bits=None, usual=0):
        super().__init__(name, at, text, size, shift, bits, usual=usual)
        self.words = words

    def show(self, v, names):
        return self.words.get(v, str(v))

    def read(self, text, where, names):
        for v, w in self.words.items():
            if w == text:
                return v
        if re.match(r"[-$\d]", text) and not any(w.isdigit() for w in self.words.values()):
            return super().read(text, where, names)
        raise BattleError("%s: not one of %s: '%s'" % (where, ", ".join(self.words.values()), text))


class Ref(Field):
    """The number of a thing, a spell and so on; none: the number that means nothing."""

    def __init__(self, name, at, text, kind, none=0xFF, **more):
        super().__init__(name, at, text, usual=none or 0, **more)
        self.kind, self.none = kind, none

    def show(self, v, names):
        return "none" if v == self.none and self.none is not None else names.show(self.kind, v)

    def read(self, text, where, names):
        if text == "none" and self.none is not None:
            return self.none
        return names.read(self.kind, text, where, (1 << self.bits) - 1)


class Record:
    """The fields of a record. Bits that no field has get one of their own, so that nothing is lost."""

    def __init__(self, size, fields):
        self.size, self.fields = size, list(fields)
        free = bytearray(b"\xFF" * size)
        for f in fields:
            for i, b in enumerate(f.mask().to_bytes(f.size, "little")):
                if b & ~free[f.at + i]:
                    raise AssertionError("%s: bits that another field has" % f.name)
                free[f.at + i] &= ~b
        self.fields += [Flags("unread%02X" % at, at, "bits that nothing reads", {}) for at, b in enumerate(free) if b]
        self.free = {at: b for at, b in enumerate(free) if b}

    def show(self, data, base, names):
        """[(field, text)] of what is not as usual."""
        out = []
        for f in self.fields:
            v = f.get(data, base)
            if f.name.startswith("unread"):
                v &= self.free[f.at]
            if v != f.usual:
                out.append((f.name, f.show(v, names)))
        return out

    def read(self, section, names):
        out = bytearray(self.size)
        for f in self.fields:
            text, where = section.get(f.name)
            v = f.usual if text is None else f.read(text, where, names)
            if f.name.startswith("unread"):
                if v & ~self.free[f.at]:
                    raise BattleError("%s: other fields have these bits" % where)
                out[f.at] |= v
            else:
                f.put(out, v)
        return bytes(out)

    def legend(self):
        return [(f.name, f.text) for f in self.fields if not f.name.startswith("unread")]


def legend(head, fields):
    """The remarks at the top of a file."""
    width = max([len(n) for n, _t in fields] or [0])
    return ["; " + x if x else ";" for x in head.strip().split("\n")] + [";"] * bool(fields) + ["; %-*s  %s" % (width, n, t) for n, t in fields]


def section(kind, n, symbol, fields):
    """Lines; fields: [(name, text)]."""
    return ["", " ".join(filter(None, (kind, None if n is None else str(n), symbol)))] + ["  %s = %s" % x for x in fields]


def padded(letters: Letters, text, where, size, fill=0x20):
    data = letters.read(text, where)
    if len(data) > size:
        raise BattleError("%s: %d letters, there is room for %d" % (where, len(data), size))
    return data + bytes([fill]) * (size - len(data))


def shown(letters: Letters, data, fill=0x20):
    return letters.show(data.rstrip(bytes([fill])))
