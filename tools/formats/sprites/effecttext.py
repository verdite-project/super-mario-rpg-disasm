"""One of the moving pictures behind the fighters of a battle (F3:0000-F4:C944): its bytes, its parts, and its text (docs/formats/sprites.md)."""
import re

HEAD = 0x12
END = 0xFFFF
RUN, EMPTY = 0xFE, 0xFF


class EffectError(Exception):
    def __init__(self, text, line=None):
        super().__init__(text)
        self.line = line


class Effect:
    """tiles: raw bytes. colours: words. places: number of the tile (0 to 255) for each tile of the maps' own set. sequences: [(map, frames)]. maps: [bytes of a cell]"""
    def __init__(self):
        self.depth, self.second, self.size, self.tiles, self.colours, self.places, self.sequences, self.maps, self.open = 4, (0, 0), (16, 16), b"", [], [], [], [], set()


def word(data, at):
    return data[at] | data[at + 1] << 8


def read(data):
    e = Effect()
    e.depth, e.second, e.size = 2 if data[0x0E] & 1 else 4, (data[0x0A], data[0x0B]), (data[0x0C], data[0x0D])
    if word(data, 2) != HEAD or word(data, 0x0E) > 1:
        raise EffectError("a head of another form")
    e.tiles = data[HEAD:word(data, 4)]
    at = word(data, 0x10)
    e.colours = [word(data, i) for i in range(word(data, 4), at, 2)]
    while word(data, at) != END:
        e.places.append(word(data, at))
        at += 2
    at = word(data, 6)
    while word(data, at):
        k, steps = word(data, at), []
        while data[k]:
            steps.append((data[k + 1], data[k]))
            k += 2
        e.sequences.append(steps)
        at += 2
    at, cells, k = word(data, 8), e.size[0] * e.size[1], 0
    while word(data, at):
        k, out = word(data, at), bytearray()
        while len(out) < cells:
            if data[k] != RUN:
                out.append(data[k])
                k += 1
                continue
            left = cells - len(out)
            count = data[k + 2] if k + 2 < len(data) else 1
            count = left if count == 0 and left == 256 else count
            if count == left or 1 < count < left:
                out += bytes((data[k + 1],)) * count
                k += 3
            else:                                   # the last run of the map has no number: the first byte of the next map stands there
                out += bytes((data[k + 1],)) * left
                k += 2
                e.open.add(len(e.maps))
        e.maps.append(bytes(out))
        at += 2
    return e


def _pack(cells, is_open):
    out, i = bytearray(), 0
    while i < len(cells):
        n = 1
        while i + n < len(cells) and cells[i + n] == cells[i] and (n < 255 or i + n + 1 == len(cells)):         # 256 is 0, good only at the end of a map
            n += 1
        out += bytes((cells[i],)) if n == 1 else bytes((RUN, cells[i])) + (b"" if is_open and i + n == len(cells) else bytes((n & 0xFF,)))
        i += n
    return bytes(out)


def write(e):
    colours = HEAD + len(e.tiles)
    places = colours + 2 * len(e.colours)
    sequences = places + 2 * len(e.places) + 2
    body, words = bytearray(), []
    at = sequences + 2 * len(e.sequences) + 2
    for steps in e.sequences:
        words.append(at + len(body))
        for show, frames in steps:
            body += bytes((frames, show))
        body.append(0)
    maps = at + len(body)
    packed = [_pack(m, i in e.open) for i, m in enumerate(e.maps)]
    begins, at = [], maps + 2 * len(packed) + 2
    for p in packed:
        begins.append(at)
        at += len(p)
    if at > 0xFFFF:
        raise EffectError("%d bytes are more than a bank" % at)
    out = b"".join(v.to_bytes(2, "little") for v in (at, HEAD, colours, sequences, maps)) + bytes(e.second) + bytes(e.size) + (e.depth == 2).to_bytes(2, "little") + places.to_bytes(2, "little")
    out += e.tiles
    for v in e.colours + e.places + [END] + words + [0]:
        out += v.to_bytes(2, "little")
    out += bytes(body)
    for v in begins + [0]:
        out += v.to_bytes(2, "little")
    return out + b"".join(packed)


# ------------------------------------------------------------------------------------------------ text

def show(e):
    out = ["depth %d" % e.depth, "size %d %d" % e.size] + ["second %d %d" % e.second] * any(e.second) + ["tiles %d" % (len(e.tiles) // (8 * e.depth)), "",
           "# colours, 16 in a row, red green blue as hexadecimal numbers; the lower three bits of each do not count"]
    for i in range(0, len(e.colours), 16):
        out.append("colours " + " ".join(rgb(c) for c in e.colours[i:i + 16]))
    out += ["", "# the tiles in the order in which the cells take them: cell n is the square of 2 by 2 whose upper left corner is n in rows of 8"]
    for i in range(0, len(e.places), 16):
        out.append("tiles-of " + " ".join("%3s" % ("." if t == EMPTY else t) for t in e.places[i:i + 16]))
    out.append("")
    for i, steps in enumerate(e.sequences):
        out.append("sequence %d: %s" % (i, " ".join("%d*%d" % s for s in steps) or "no steps"))
    w, h = e.size
    for i, m in enumerate(e.maps):
        out += ["", "map %d:%s" % (i, " open" if i in e.open else "")]
        out += ["    " + "".join("%5s" % ("." if c == EMPTY else "%d%s" % (c & 0x3F, ("", "x", "y", "xy")[c >> 6])) for c in m[y * w:y * w + w]) for y in range(h)]
    return out


def rgb(c):
    return "%02X%02X%02X" % tuple((c >> s & 31) << 3 | (c >> s & 31) >> 2 for s in (0, 5, 10))


def colour(text, line=None):
    if not re.match(r"[0-9A-Fa-f]{6}$", text):
        raise EffectError("`%s` is no colour: six hexadecimal digits" % text, line)
    return sum((int(text[i:i + 2], 16) >> 3) << 5 * k for k, i in enumerate((0, 2, 4)))


def _int(text, low, high, what, line):
    if not re.match(r"\d+$", text) or not low <= int(text) <= high:
        raise EffectError("%s: `%s` is no number from %d to %d" % (what, text, low, high), line)
    return int(text)


def parse(lines):
    """[text] -> (Effect without its tiles, how many tiles)"""
    e, count, cells = Effect(), None, None
    for n, raw in enumerate(lines, 1):
        words = raw.split("#")[0].split()
        if not words:
            continue
        w, h = e.size
        if cells is not None and len(cells) < w * h:
            if len(words) != w:
                raise EffectError("%d cells in the row, not %d" % (len(words), w), n)
            for t in words:
                q = re.match(r"(\d+)(x?y?)$", t)
                v = EMPTY if t == "." else _int(q[1], 0, 63, "cell", n) | ("", "x", "y", "xy").index(q[2]) << 6 if q else None
                if v is None or v == RUN or v == EMPTY and t != ".":
                    raise EffectError("`%s` is no cell: 0 to 63 with x, y or xy behind it (not 62xy, 63xy), or a dot" % t, n)
                cells.append(v)
            if len(cells) == w * h:
                e.maps.append(bytes(cells))
            continue
        key, rest = words[0], words[1:]
        if key == "depth" and rest in (["2"], ["4"]):
            e.depth = int(rest[0])
        elif key in ("size", "second") and len(rest) == 2:
            setattr(e, key, tuple(_int(t, key == "size", 32 if key == "size" else 255, key, n) for t in rest))
        elif key == "tiles" and len(rest) == 1:
            count = _int(rest[0], 0, 2048, key, n)
        elif key == "colours":
            e.colours += [colour(t, n) for t in rest]
        elif key == "tiles-of":
            e.places += [EMPTY if t == "." else _int(t, 0, 255, key, n) for t in rest]
        elif key == "sequence" and rest and rest[0] == "%d:" % len(e.sequences):
            steps = []
            for t in rest[1:] if rest[1:] != ["no", "steps"] else ():
                q = re.match(r"(\d+)\*(\d+)$", t)
                if not q:
                    raise EffectError("`%s` is no step: <map>*<frames>" % t, n)
                steps.append((_int(q[1], 0, 31, "map", n), _int(q[2], 1, 255, "frames", n)))
            e.sequences.append(steps)
        elif key == "map" and rest and rest[0] == "%d:" % len(e.maps) and rest[1:] in ([], ["open"]):
            cells = bytearray()
            if rest[1:]:
                e.open.add(len(e.maps))
        else:
            raise EffectError("`%s` has no place here (sequences and maps go up by 1 from 0)" % raw.strip(), n)
    if count is None or cells is not None and len(cells) < e.size[0] * e.size[1]:
        raise EffectError("no line `tiles`" if count is None else "the last map is not complete", len(lines))
    for i, steps in enumerate(e.sequences):
        for m, _frames in steps:
            if m >= len(e.maps):
                raise EffectError("sequence %d shows map %d, there are %d" % (i, m, len(e.maps)))
    return e, count
