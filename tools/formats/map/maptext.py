"""Records as lines of text, and back.

    way to=$0C4 x=5 y=103 level=6 levels=3 arrive_x=8 ...

A line is a word and `name=value` parts; a part without a value is a bit that is set. Numbers are decimal, with $ in front hexadecimal. `#` starts
a comment. A record is read as one number, low byte first; a Field says which of its bits are which part, so nothing of a record can get lost:
bits that belong to no field are written as `other=$...`.
"""


class TextError(Exception):
    pass


def number(text, where=""):
    try:
        sign, t = (-1, text[1:]) if text.startswith("-") else (1, text)
        return sign * (int(t[1:], 16) if t.startswith("$") else int(t, 10))
    except ValueError:
        raise TextError("%s%s is no number" % (where, text))


def hexa(value, digits=2):
    return "$%0*X" % (digits, value)


class Field:
    """name, first bit, number of bits. form: d decimal, s with a sign, x hexadecimal, flag, or a list of words; low = one more bit below the others;
    plus = what is added to the stored number; none = the stored number that is left out; always = the part is written even when it is 0;
    digits = of a hexadecimal number; last = the greatest number, when not all that fit in the bits have a meaning"""

    def __init__(self, name, at, bits=1, form=None, low=None, plus=0, none=None, always=False, digits=None, last=None):
        self.name, self.at, self.bits, self.low, self.plus, self.none = name, at, bits, low, plus, none
        self.digits, self.last = digits or (bits + 3) // 4, last
        self.form = form or ("flag" if bits == 1 else "d")
        self.always = always
        self.mask = ((1 << bits) - 1) << at | (0 if low is None else 1 << low)

    def raw(self, v):
        n = v >> self.at & ((1 << self.bits) - 1)
        return n if self.low is None else n * 2 | v >> self.low & 1

    def text(self, v):
        n = self.raw(v)
        if self.form == "flag":
            return self.name if n else None
        if self.none is not None:
            if n == self.none:
                return None
        elif not n and not self.always:
            return None
        if isinstance(self.form, (list, tuple)):
            return "%s=%s" % (self.name, self.form[n])
        if self.form == "s":
            n -= (n >> self.bits - 1 & 1) << self.bits
        n += self.plus
        return "%s=%s" % (self.name, hexa(n, self.digits) if self.form == "x" else n)

    def value(self, text, where):
        """The bits of a part"""
        width = self.bits + (self.low is not None)
        if text is None:
            if self.form != "flag":
                raise TextError("%s: %s needs a value" % (where, self.name))
            n = 1
        elif self.form == "flag":
            raise TextError("%s: %s has no value; leave the word out to clear it" % (where, self.name))
        elif isinstance(self.form, (list, tuple)):
            if text not in self.form:
                raise TextError("%s: %s is one of %s" % (where, self.name, ", ".join(self.form)))
            n = self.form.index(text)
        else:
            n = number(text, "%s: %s: " % (where, self.name)) - self.plus
            low, high = (-(1 << width - 1), (1 << width - 1) - 1) if self.form == "s" else (0, (1 << width) - 1)
            if self.last is not None and n != self.none:
                high = self.last - self.plus
            if not low <= n <= high:
                show = (lambda v: hexa(v, self.digits)) if self.form == "x" else str
                raise TextError("%s: %s goes from %s to %s" % (where, self.name, show(low + self.plus), show(high + self.plus)))
            n &= (1 << width) - 1
        return self.place(n)

    def place(self, n):
        return n << self.at if self.low is None else n >> 1 << self.at | (n & 1) << self.low


class Named(Field):
    """A part whose numbers have words; a number is understood too. names: a function that gives {number: word}; more = where all words can be read"""

    def __init__(self, name, at, bits, names, more=None, none=None, last=None):
        super().__init__(name, at, bits, none=none, always=none is None, last=last)
        self.names, self.more = names, more

    def text(self, v):
        n = self.raw(v)
        return None if n == self.none else "%s=%s" % (self.name, self.names().get(n, n))

    def value(self, text, where):
        if text is None:
            raise TextError("%s: %s needs a value" % (where, self.name))
        if text[:1].isdigit() or text[:1] in "$-":
            return super().value(text, where)
        for n, word in self.names().items():
            if word == text:
                return self.place(n)
        last = text.rpartition("_")[2]
        near = [w for w in self.names().values() if w.rpartition("_")[2] == last] if self.more else []
        raise TextError("%s: %s has no word %s; %s" % (where, self.name, text, "with this number it is " + near[0] if near else
                                                       "it is a number or a word of " + self.more if self.more else "it is a number or one of " + ", ".join(self.names().values())))


class Several(Field):
    """Bits that have a word each, with commas between them: meets=ground,hero"""

    def __init__(self, name, at, bits, names):
        super().__init__(name, at, bits)
        self.names = names

    def text(self, v):
        n = self.raw(v)
        return "%s=%s" % (self.name, ",".join(self.names()[i] for i in range(self.bits) if n >> i & 1)) if n else None

    def value(self, text, where):
        by, n = {w: i for i, w in self.names().items()}, 0
        for word in (text or "").split(","):
            if word not in by:
                raise TextError("%s: %s has words with commas between them, of these: %s" % (where, self.name, ", ".join(by)))
            if n >> by[word] & 1:
                raise TextError("%s: %s: %s stands there twice" % (where, self.name, word))
            n |= 1 << by[word]
        return self.place(n)


class Record:
    """A line for a record of `size` bytes, or for some bits of one (bits= as a mask)."""

    def __init__(self, word, size, fields, bits=None, fixed=0):
        self.word, self.size, self.fields, self.fixed = word, size, fields, fixed
        self.by = {f.name: f for f in fields}
        self.bits = (1 << 8 * size) - 1 if bits is None else bits
        self.known = 0
        for f in fields:
            self.known |= f.mask

    def text(self, value, first=""):
        value = (value ^ self.fixed) if value & self.fixed == self.fixed else value
        parts = [f.text(value) for f in self.fields]
        rest = value & self.bits & ~self.known
        if rest:
            parts.append("other=" + hexa(rest))
        return " ".join([self.word] + ([first] if first else []) + [p for p in parts if p])

    def value(self, parts, where):
        out, seen = self.fixed, set()
        for name, text in parts:
            if name in seen:
                raise TextError("%s: %s stands there twice" % (where, name))
            seen.add(name)
            if name == "other":
                rest = number(text or "", where + ": other: ")
                if rest & ~self.bits or rest & self.known:
                    raise TextError("%s: other has only bits that belong to no part of the line: %s" % (where, hexa(self.bits & ~self.known) if self.bits & ~self.known else "there are none"))
                out |= rest
            elif name in self.by:
                out |= self.by[name].value(text, where)
            else:
                raise TextError("%s: %s knows no part %s; it has %s" % (where, self.word, name, ", ".join(self.by)))
        for f in self.fields:
            if f.name not in seen and f.none is not None:
                out |= f.place(f.none)
            elif f.name not in seen and f.always:
                raise TextError("%s: %s is missing" % (where, f.name))
        return out

    def bytes(self, parts, where):
        return self.value(parts, where).to_bytes(self.size, "little")

    def read(self, data, at, first=""):
        return self.text(int.from_bytes(data[at:at + self.size], "little"), first)


class Line:
    """where, word, plain = the words in front that are numbers or lists, parts = [(name, value or None)]"""

    def __init__(self, where, words):
        self.where, self.word = where, words[0]
        self.plain, self.parts = [], []
        for w in words[1:]:
            name, eq, value = w.partition("=")
            if eq:
                self.parts.append((name, value))
            elif self.parts or not (w[0].isdigit() or w[0] in "$-/#"):
                self.parts.append((w, None))
            else:
                self.plain.append(w)

    def numbers(self):
        return [number(w, self.where + ": ") for w in self.plain]

    def alone(self, count=None):
        """The plain numbers, when nothing else may stand there"""
        if self.parts:
            raise TextError("%s: %s is not understood" % (self.where, self.parts[0][0]))
        n = self.numbers()
        if count is not None and len(n) != count:
            raise TextError("%s: %d numbers, but %d belong there" % (self.where, len(n), count))
        return n


def lines(path):
    """[Line] of a file"""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise TextError("%s: %s" % (path, e.strerror))
    out = []
    for i, row in enumerate(text.splitlines(), 1):
        words = row.split("#", 1)[0].split()
        if words:
            out.append(Line("%s:%d" % (path, i), words))
    return out


def write(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(rows) + "\n")
