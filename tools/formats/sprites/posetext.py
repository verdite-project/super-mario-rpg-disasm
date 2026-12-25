"""One set of poses (E5:9000-E7:FFFF, F6): its bytes, its parts, and its text (docs/formats/sprites.md)."""
import re

GRIDS = {(3, 3): 0, (3, 4): 1, (4, 3): 2, (4, 4): 3}
SIZES = {v: k for k, v in GRIDS.items()}
NONE = 0xFFFF
HEAD = 12


class PoseError(Exception):
    def __init__(self, text, line=None):
        super().__init__(text)
        self.line = line


class Grid:
    """A picture of 3 or 4 by 3 or 4 tiles, given row by row"""
    def __init__(self, size, tiles, shift=0, flip=0):
        self.size, self.tiles, self.shift, self.flip = size, tiles, shift, flip         # shift: bits 4 and 5, flip: bits 6 and 7 of the first byte


class Part:
    """A square of 2 by 2 tiles; None where the ROM has no byte, 0 for an empty tile that it names"""
    def __init__(self, x, y, tiles, flip=0):
        self.x, self.y, self.tiles, self.flip = x, y, tiles, flip


class Copy:
    """`count` parts of a mould once more, from `place` = (mould, number of its part), or a number of bytes from the start of the set"""
    def __init__(self, x, y, count, place, bits=0):
        self.x, self.y, self.count, self.place, self.bits = x, y, count, place, bits


class PoseSet:
    """sequences: lists of (mould, frames), None, or the number of the one in front that is the same place. moulds: Grid, [Part or Copy], None, or a number"""
    def __init__(self, blocks=8, second=2):
        self.blocks, self.second, self.sequences, self.moulds, self.notes = blocks, second, [], [], []


def word(data, at):
    return data[at] | data[at + 1] << 8


def signed(b):
    return b - 256 if b > 127 else b


# ------------------------------------------------------------------------------------------------ bytes -> set

def _read_mould(data, at, grid):
    """(Grid or list, end, {offset: number of the part})"""
    if grid:
        b = data[at]
        size = SIZES[b & 3]
        n, high, at = size[0] * size[1], 0, at + 1
        if b & 4:
            raise PoseError("a grid with bit 2")
        if b & 8:
            high, at = word(data, at), at + 2
        return Grid(size, [data[at + i] | (high >> i & 1) << 8 for i in range(n)], b >> 4 & 3, b >> 6), at + n + (n == 9), {}
    parts, places = [], {}
    while data[at]:
        b = data[at]
        places[at] = len(parts)
        y, x = signed(data[at + 1]), signed(data[at + 2])
        if b & 3 == 2:
            parts.append(Copy(x, y, b >> 4, word(data, at + 3), b >> 2 & 3))
            at += 5
            continue
        if b & 3 == 3:
            raise PoseError("a part of kind 3")
        at, tiles = at + 3, []
        for bit in (0x80, 0x40, 0x20, 0x10):
            if not b & bit:
                tiles.append(None)
            elif b & 1:
                tiles.append(word(data, at))
                at += 2
            else:
                tiles.append(data[at])
                at += 1
        parts.append(Part(x, y, tiles, b >> 2 & 3))
    return parts, at + 1, places


def read(data):
    """The set at the start of `data`, whose first word is its length"""
    out = PoseSet(word(data, 8), word(data, 10))
    n_seq, n_mould, moulds = data[6], data[7], word(data, 4)
    seen = {}
    for i in range(n_seq):
        at = word(data, word(data, 2) + 2 * i)
        if at == NONE:
            out.sequences.append(None)
        elif at in seen:
            out.sequences.append(seen[at])
        else:
            seen[at], steps = i, []
            while data[at]:
                steps.append((data[at + 1], data[at]))
                at += 2
            out.sequences.append(steps)
    seen, places = {}, {}
    for i in range(n_mould):
        at = word(data, moulds + 2 * i)
        if at == NONE:
            out.moulds.append(None)
        elif at in seen:
            out.moulds.append(seen[at])
        else:
            seen[at] = i
            mould, _end, parts = _read_mould(data, at & 0x7FFF, at >> 15)
            for k, v in parts.items():
                places.setdefault(k, (i, v))
            out.moulds.append(mould)
    for m in out.moulds:
        for p in m if isinstance(m, list) else ():
            if isinstance(p, Copy):
                p.place = places.get(p.place, p.place)
    return out


# ------------------------------------------------------------------------------------------------ set -> bytes

def _wide(p):
    return max(t or 0 for t in p.tiles) > 0xFF


def _mould_size(m):
    if isinstance(m, Grid):
        n = len(m.tiles)
        return 1 + 2 * (max(m.tiles) > 0xFF) + n + (n == 9)
    return 1 + sum(5 if isinstance(p, Copy) else 3 + sum(t is not None for t in p.tiles) * (1 + _wide(p)) for p in m)


def write(s):
    if len(s.sequences) > 255 or len(s.moulds) > 255:
        raise PoseError("more than 255 sequences or moulds")
    at = HEAD + 2 * len(s.sequences) + 2
    words, body = [], bytearray()
    for i, steps in enumerate(s.sequences):
        if steps is None:
            words.append(NONE)
        elif isinstance(steps, int):
            words.append(words[steps])
        else:
            words.append(at + len(body))
            for mould, frames in steps:
                body += bytes((frames, mould))
            body.append(0)
    moulds = at + len(body)
    at = moulds + 2 * len(s.moulds) + 2
    begins, parts = [], {}
    for i, m in enumerate(s.moulds):
        if m is None:
            begins.append(NONE)
        elif isinstance(m, int):
            begins.append(begins[m])
        else:
            begins.append(at | 0x8000 * isinstance(m, Grid))
            if isinstance(m, list):
                k = at
                for n, p in enumerate(m):
                    parts[i, n] = k
                    k += _mould_size([p]) - 1
            at += _mould_size(m)
    if at > 0x8000:
        raise PoseError("the set is %d bytes long, 32,768 is the most" % at)
    out = bytearray()
    for v in (at, HEAD, moulds):
        out += v.to_bytes(2, "little")
    out += bytes((len(s.sequences), len(s.moulds))) + s.blocks.to_bytes(2, "little") + s.second.to_bytes(2, "little")
    for v in words + [0]:
        out += v.to_bytes(2, "little")
    out += body
    for v in begins + [0]:
        out += v.to_bytes(2, "little")
    for i, m in enumerate(s.moulds):
        if isinstance(m, Grid):
            high = sum((t >> 8) << k for k, t in enumerate(m.tiles))
            out.append(GRIDS[m.size] | 8 * bool(high) | m.shift << 4 | m.flip << 6)
            out += (high.to_bytes(2, "little") if high else b"") + bytes(t & 0xFF for t in m.tiles) + b"\0" * (len(m.tiles) == 9)
        elif isinstance(m, list):
            for p in m:
                if isinstance(p, Copy):
                    place = p.place
                    if isinstance(place, tuple):
                        if place not in parts:
                            raise PoseError("mould %d copies part %d of mould %d, which is not there" % (i, place[1], place[0]))
                        place = parts[place]
                    out += bytes((2 | p.bits << 2 | p.count << 4, p.y & 0xFF, p.x & 0xFF)) + place.to_bytes(2, "little")
                else:
                    wide = _wide(p)
                    out += bytes((wide | p.flip << 2 | sum((t is not None) << 7 - k for k, t in enumerate(p.tiles)), p.y & 0xFF, p.x & 0xFF))
                    for t in p.tiles:
                        if t is not None:
                            out += t.to_bytes(1 + wide, "little")
            out.append(0)
    assert len(out) == at
    return bytes(out)


# ------------------------------------------------------------------------------------------------ what a mould shows

def squares(s, number, depth=0):
    """[(x, y, four tiles, flip bits)] of a mould of parts, the front one first; the places are those of the upper left corner from the foot of the object"""
    m = s.moulds[number]
    m = s.moulds[m] if isinstance(m, int) else m
    out = []
    for p in m or ():
        if isinstance(p, Part):
            out.append((p.x, p.y, p.tiles, p.flip))
        elif isinstance(p.place, tuple):
            mould, first = p.place
            for q in s.moulds[mould][first:first + p.count]:
                if isinstance(q, Copy):
                    raise PoseError("mould %d copies a copy" % number)
                out.append((q.x + p.x, q.y + p.y, q.tiles, q.flip))
    return out


def last_tile(s):
    """The largest number of a tile that a mould names"""
    return max([t or 0 for m in s.moulds for t in (m.tiles if isinstance(m, Grid) else [t for p in m if isinstance(p, Part) for t in p.tiles] if isinstance(m, list) else ())] or [0])


# ------------------------------------------------------------------------------------------------ set <-> text

FLIP = ("", " flip-x", " flip-y", " flip-xy")
SHIFT = ("", " down", " up", " down up")            # one pixel lower or higher


def show(s):
    out = ["blocks %d" % s.blocks] + ["second %d" % s.second] * (s.second != 2) + [""]
    for i, steps in enumerate(s.sequences):
        out.append("sequence %d: %s" % (i, "none" if steps is None else "as %d" % steps if isinstance(steps, int) else " ".join("%d*%d" % q for q in steps) or "no steps"))
    for i, m in enumerate(s.moulds):
        out.append("")
        if m is None:
            out.append("mould %d: none" % i)
        elif isinstance(m, int):
            out.append("mould %d: as %d" % (i, m))
        elif isinstance(m, Grid):
            w, h = m.size
            out.append("mould %d: grid %dx%d%s%s" % (i, w, h, SHIFT[m.shift], FLIP[m.flip]))
            out += ["   " + "".join("%5s" % (t or ".") for t in m.tiles[y * w:y * w + w]) for y in range(h)]
        else:
            out.append("mould %d: parts" % i)
            for p in m:
                if isinstance(p, Copy):
                    place = "part %d of mould %d" % (p.place[1], p.place[0]) if isinstance(p.place, tuple) else "byte $%04X" % p.place
                    out.append("    copy %4d %4d :  %d from %s%s" % (p.x, p.y, p.count, place, " bits %d" % p.bits if p.bits else ""))
                else:
                    out.append("    at   %4d %4d :%s%s" % (p.x, p.y, "".join("%5s" % ("." if t is None else t) for t in p.tiles), " " + FLIP[p.flip] if p.flip else ""))
    return out


def _int(text, low, high, what, line):
    try:
        v = int(text[1:], 16) if text.startswith("$") else int(text)
    except ValueError:
        raise PoseError("%s: `%s` is no number" % (what, text), line) from None
    if not low <= v <= high:
        raise PoseError("%s: %d is not between %d and %d" % (what, v, low, high), line)
    return v


def _tiles(words, n, line):
    if len(words) != n:
        raise PoseError("%d tiles, not %d: a number each, or a dot for none" % (len(words), n), line)
    return [None if w == "." else _int(w, 0, 511, "tile", line) for w in words]


def _flip(text, line):
    if text not in FLIP and " " + text not in FLIP:
        raise PoseError("`%s` is not flip-x, flip-y or flip-xy" % text.strip(), line)
    return FLIP.index(" " + text.strip() if text.strip() else "")


def parse(lines):
    """[text] -> PoseSet; the numbers of the sequences and moulds go up from 0"""
    s, open_grid, moulds, where = PoseSet(), None, None, {}
    for n, raw in enumerate(lines, 1):
        text = raw.split("#")[0].strip()
        if not text:
            continue
        if open_grid and len(open_grid.tiles) < open_grid.size[0] * open_grid.size[1]:
            open_grid.tiles += [t or 0 for t in _tiles(text.split(), open_grid.size[0], n)]
            continue
        m = re.match(r"(blocks|second)\s+(\S+)$", text)
        if m:
            if m[1] == "blocks" and m[2] not in ("8", "16", "24", "32"):
                raise PoseError("blocks is 8, 16, 24 or 32, not %s" % m[2], n)
            setattr(s, m[1], _int(m[2], 0, 0xFFFF, m[1], n))
            continue
        m = re.match(r"(sequence|mould)\s+(\S+)\s*:\s*(.*)$", text)
        if m:
            rows, moulds, open_grid = s.sequences if m[1] == "sequence" else s.moulds, None, None
            if _int(m[2], 0, 255, m[1], n) != len(rows):
                raise PoseError("%s %s stands where %d has its place: they go up by 1" % (m[1], m[2], len(rows)), n)
            what = m[3].strip()
            like = re.match(r"as\s+(\S+)$", what)
            if what == "none":
                rows.append(None)
            elif like:
                k = _int(like[1], 0, len(rows) - 1, "as", n)
                rows.append(rows[k] if isinstance(rows[k], int) else k)
            elif m[1] == "sequence":
                steps = []
                for w in [] if what == "no steps" else what.split():
                    q = re.match(r"(\d+)\*(\d+)$", w)
                    if not q:
                        raise PoseError("`%s` is no step: <mould>*<frames>" % w, n)
                    steps.append((_int(q[1], 0, 255, "mould", n), _int(q[2], 1, 255, "frames", n)))
                rows.append(steps)
            elif what == "parts":
                moulds = []
                rows.append(moulds)
            else:
                q = re.match(r"grid\s+([34])x([34])(\s+down)?(\s+up)?(?:\s+(flip-\w+))?$", what)
                if not q:
                    raise PoseError("`%s` is not `grid <3 or 4>x<3 or 4>` with down, up, flip-x behind it, `parts`, `none` or `as <number>`" % what, n)
                open_grid = Grid((int(q[1]), int(q[2])), [], bool(q[3]) + 2 * bool(q[4]), _flip(q[5] or "", n))
                rows.append(open_grid)
            where[m[1], len(rows) - 1] = n
            continue
        m = re.match(r"(at|copy)\s+(\S+)\s+(\S+)\s*:\s*(.*)$", text)
        if not m or moulds is None:
            raise PoseError("`%s` has no place here" % text, n)
        x, y = _int(m[2], -128, 127, "x", n), _int(m[3], -128, 127, "y", n)
        if m[1] == "at":
            q = re.match(r"(.*?)\s*(flip-\w+)?$", m[4])
            tiles = _tiles(q[1].split(), 4, n)
            if tiles == [None] * 4:
                raise PoseError("a part without a tile", n)
            moulds.append(Part(x, y, tiles, _flip(q[2] or "", n)))
        else:
            q = re.match(r"(\d+)\s+from\s+(?:part\s+(\d+)\s+of\s+mould\s+(\d+)|byte\s+(\S+))(?:\s+bits\s+([123]))?$", m[4])
            if not q:
                raise PoseError("not `<count> from part <number> of mould <number>`", n)
            place = _int(q[4], 0, 0x7FFF, "byte", n) if q[4] else (int(q[3]), int(q[2]))
            moulds.append(Copy(x, y, _int(q[1], 1, 15, "count", n), place, int(q[5] or 0)))
    if open_grid and len(open_grid.tiles) < open_grid.size[0] * open_grid.size[1]:
        raise PoseError("the last grid is not complete", len(lines))
    _check(s, where)
    return s


def _check(s, where):
    for i, steps in enumerate(s.sequences):
        for mould, _frames in steps if isinstance(steps, list) else ():
            if mould >= len(s.moulds):
                s.notes.append((where["sequence", i], "sequence %d shows mould %d, the last one is %d" % (i, mould, len(s.moulds) - 1)))
    for i, m in enumerate(s.moulds):
        for p in m if isinstance(m, list) else ():
            if isinstance(p, Copy) and isinstance(p.place, tuple):
                k, first = p.place
                there = s.moulds[k] if k < len(s.moulds) else None
                if not isinstance(there, list) or first + p.count > len(there) or any(isinstance(q, Copy) for q in there[first:first + p.count]):
                    raise PoseError("mould %d copies %d parts from part %d of mould %d, which has not so many" % (i, p.count, first, k), where["mould", i])
