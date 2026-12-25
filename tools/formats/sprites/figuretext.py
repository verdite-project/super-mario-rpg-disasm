"""How the persons and things of the maps look (bank DD, B000-DFFF), one record a line as `<field> <value>` (docs/actors.md)."""
import re


class FieldError(Exception):
    pass


# name: first bit, how many bits, with a sign, a number that stands for nothing (left out of the line)
FIGURE = (("sprite", 0, 10, False, None), ("directions", 10, 3, False, 0), ("room", 13, 3, False, 0), ("rows-gap", 16, 3, False, 0), ("rows", 19, 2, False, 0), ("cover", 21, 3, False, 4),
          ("lift", 24, 5, True, 0), ("shadow-size", 29, 2, False, 0), ("own-pictures", 31, 1, False, 0), ("width", 32, 4, False, None), ("depth", 36, 4, False, None),
          ("height", 40, 5, False, None), ("shadow", 45, 1, False, 0), ("with", 46, 2, False, 0), ("bits", 48, 4, False, 0), ("with-object", 52, 4, False, 0))
MADE = (("sprite", 0, 6, False, None), ("rows", 6, 2, False, 0), ("room", 8, 3, False, 0), ("front", 11, 2, False, 0), ("cover", 13, 3, False, 0), ("lift", 16, 3, False, 0),
        ("stands", 19, 1, False, 0), ("meets", 20, 1, False, 0), ("shadow", 21, 1, False, 0), ("bits", 22, 2, False, 0), ("script", 24, 10, False, None), ("bits2", 34, 2, False, 0),
        ("with-object", 36, 4, False, 0))
SETTING = (("made-room", 0, 4, False, None), ("made", 4, 1, False, 0), ("members", 5, 2, False, None), ("no-water", 7, 1, False, 0)) + tuple(
    (("set%d" % n if part == "" else "set%d-%s" % (n, part)), 8 * n + at, size, False, None if part == "" else 0) for n in (1, 2, 3) for part, at, size in (("", 0, 3), ("bit3", 3, 1), ("in-turn", 4, 3), ("fixed", 7, 1)))
# name of the range: file, word in front of the number, fields, bytes of a record, digits of the number, what stands for a record that is empty
FILES = {"Figures": ("figures.txt", "figure", FIGURE, 7), "ObjectKinds": ("made-objects.txt", "made", MADE, 5), "PictureSettings": ("picture-settings.txt", "setting", SETTING, 4)}
HEXADECIMAL = {"sprite", "script"}
BASE = {("ObjectKinds", "sprite"): 0xC0}            # what the reader adds


def show(data, name, notes):
    _file, word, fields, size = FILES[name]
    out = ["# %s <number>: <field> <value>, ...; a field that is not there has the usual value (docs/actors.md)" % word, ""]
    for n in range(len(data) // size):
        raw = data[n * size:n * size + size]
        if raw == b"\xFF" * size:
            out.append("%s %3d: empty" % (word, n))
            continue
        v, parts = int.from_bytes(raw, "little"), []
        for f, at, bits, signed, usual in fields:
            x = v >> at & (1 << bits) - 1
            x -= signed and x >> bits - 1 << bits
            x += BASE.get((name, f), 0)
            if x != usual:
                parts.append("%s %s" % (f, "$%03X" % x if f in HEXADECIMAL else x))
        out.append("%s %3d: %s%s" % (word, n, ", ".join(parts), "   # " + notes[n] if n in notes else ""))
    return out


def parse(lines, name, path):
    _file, word, fields, size = FILES[name]
    out, known = bytearray(), {f[0]: f for f in fields}
    for n, raw in enumerate(lines, 1):
        text = raw.split("#")[0].strip()
        if not text:
            continue
        m = re.match(r"%s\s+(\d+)\s*:\s*(.*)$" % word, text)
        if not m or int(m[1]) != len(out) // size:
            raise FieldError("%s:%d: not `%s %d: <field> <value>, ...`" % (path, n, word, len(out) // size))
        if m[2] == "empty":
            out += b"\xFF" * size
            continue
        values = {}
        for part in filter(None, (p.strip() for p in m[2].split(","))):
            q = re.match(r"(\S+)\s+(-?\d+|\$[0-9A-Fa-f]+)$", part)
            if not q or q[1] not in known or q[1] in values:
                raise FieldError("%s:%d: `%s` is not one field of %s with a number" % (path, n, part, ", ".join(known)))
            values[q[1]] = int(q[2][1:], 16) if q[2].startswith("$") else int(q[2])
        v = 0
        for f, at, bits, signed, usual in fields:
            x = values.get(f, usual)
            if x is None:
                raise FieldError("%s:%d: `%s` is missing" % (path, n, f))
            base = BASE.get((name, f), 0)
            low, high = (-(1 << bits - 1), (1 << bits - 1) - 1) if signed else (0, (1 << bits) - 1)
            if not low <= x - base <= high:
                raise FieldError("%s:%d: %s goes from %d to %d" % (path, n, f, low + base, high + base))
            v |= (x - base & (1 << bits) - 1) << at
        out += v.to_bytes(size, "little")
    return bytes(out)
