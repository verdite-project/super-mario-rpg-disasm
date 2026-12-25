"""Pictures of the maps: tilesets for Tiled, the picture behind the ground, the kinds of ground."""
import struct

import mapblocks as B
import maplayout as L

TALL = 16                       # height of a cell in pixels; half a unit of height is 8
_ROWS = [bytes([0] + [16 * p + v for v in range(1, 16)]) + bytes(240) for p in range(8)]
_ROWS3 = [bytes([0] + [4 * p + v for v in range(1, 4)]) + bytes(252) for p in range(8)]


def palette(colours, row0, number):
    """128 (r, g, b) of a set, as in the first half of CGRAM"""
    data = colours[0xD4 * number:0xD4 * number + 0xD4]
    words = [data[0:2]] + [row0[2 * i:2 * i + 2] for i in range(15)]
    for r in range(7):
        words += [b"\0\0"] + [data[2 + 30 * r + 2 * i:4 + 30 * r + 2 * i] for i in range(15)]
    out = []
    for w in words:
        v = w[0] | w[1] << 8
        out.append(tuple((v >> s & 31) << 3 | (v >> s & 31) >> 2 for s in (0, 5, 10)))
    return out


def _flip(px, w):
    if w & 0x4000:
        px = b"".join(px[y:y + 8][::-1] for y in range(0, 64, 8))
    if w & 0x8000:
        px = b"".join(px[y:y + 8] for y in range(56, -1, -8))
    return px


def metatile_pictures(quads, video, layer3):
    """[16 rows of 16 bytes] for each metatile"""
    done, out = {}, []
    for q in quads:
        four = []
        for w in q:
            px = done.get(w)
            if px is None:
                if layer3:
                    n = w & 0x3FF
                    px = B.pixels(video[16 * n:16 * n + 16]).translate(_ROWS3[w >> 10 & 7])
                else:
                    v = w + 0x100 & 0xFFFF
                    n = v & 0x3FF
                    px = B.pixels(video[32 * n:32 * n + 32]).translate(_ROWS[v >> 10 & 7])
                px = done[w] = _flip(px, w)
            four.append(px)
        a, b, c, d = four
        out.append([a[y:y + 8] + b[y:y + 8] for y in range(0, 64, 8)] + [c[y:y + 8] + d[y:y + 8] for y in range(0, 64, 8)])
    return out


def sheet(pictures, count, across=16):
    """The rows of a picture with all metatiles"""
    empty = [bytes(16)] * 16
    pictures = pictures[:count] + [empty] * (count - len(pictures))
    return [b"".join(p[y] for p in pictures[r:r + across]) for r in range(0, count, across) for y in range(16)]


_FULL = bytes([0xFF]) + bytes(255)


def whole_picture(s, maps, pictures):
    """Layer 1 over layer 2, all metatiles of the map"""
    one, two = maps
    done, rows = {}, []
    for y in range(s.height):
        line = []
        for x in range(s.width):
            k = (one[y * s.width + x], two[y * s.width + x])
            p = done.get(k)
            if p is None:
                p = []
                for a, b in zip(pictures[0][k[0]], pictures[1][k[1]]):
                    p.append((int.from_bytes(a, "little") | int.from_bytes(b, "little") & int.from_bytes(a.translate(_FULL), "little")).to_bytes(16, "little"))
                done[k] = p
            line.append(p)
        rows += [b"".join(p[i] for p in line) for i in range(16)]
    return rows


# ---- the kinds of ground: each a block of its height, 8 pixels for half a unit ----------------------------------------------------------------
GROUND_COLOURS = [(0, 0, 0), (0, 0, 0, 120), (255, 255, 255), (120, 200, 120, 130), (255, 220, 90, 130), (240, 130, 40, 150), (70, 130, 255, 130), (200, 40, 60, 150),
                  (190, 90, 230, 150), (120, 255, 255, 150), (255, 120, 200, 150), (40, 40, 40, 110)]
CLEAR, BLACK, WHITE, LOWER, UPPER, SLOPE, WATER, WALL, MOVES, CLIMB, STRUCK, SHADE = range(12)


def _digit(n):
    """5 rows of 3 bits"""
    return {0: (7, 5, 5, 5, 7), 1: (2, 6, 2, 2, 7), 2: (7, 1, 7, 4, 7), 3: (7, 1, 3, 1, 7), 4: (5, 5, 7, 1, 1), 5: (7, 4, 7, 1, 7), 6: (7, 4, 7, 5, 7), 7: (7, 1, 2, 2, 2),
            8: (7, 5, 7, 5, 7), 9: (7, 5, 7, 1, 7)}[n]


def _write(canvas, width, x, y, text):
    x -= 2 * len(text)
    for ch in text:
        for r, bits in enumerate(_digit(int(ch))):
            for c in range(3):
                if bits >> 2 - c & 1:
                    canvas[(y + r) * width + x + c] = WHITE
        x += 4


def _diamond(quarters):
    """[(x, y, quarter or None for the edge)] of a cell"""
    out = []
    for y in range(16):
        inside = [x for x in range(32) if not quarters[32 * y + x] & 0x80]
        for x in inside:
            out.append((x, y, None if x in inside[:2] or x in inside[-2:] else quarters[32 * y + x] & 3))
    return out


def ground_facts(v):
    """Heights and looks of a record: (lower top, upper bottom and top or None, colour of each, quarters of each), heights in units of 8 pixels"""
    lower, gap, thick = (v & 15) * 2, (v >> 8 & 15) * 2, (v >> 16 & 15) * 2
    shape_upper, half = v >> 31 & 1, v >> 6 & 1
    conveyor, slope, mask = v >> 4 & 3, v >> 23 & 1, v >> 24 & 15
    look = MOVES if conveyor else SLOPE if slope else None
    low, high = LOWER, WALL if v >> 7 & 1 else STRUCK if v >> 47 & 1 else UPPER
    if v >> 36 & 1:
        low = CLIMB
    if look and shape_upper:
        high = look
    elif look:
        low = look
    upper = None
    if thick or v >> 7 & 1:
        upper = (lower + gap, lower + gap + max(thick + (half if shape_upper else 0), 1 if not thick else 0))
    return lower + (half and not shape_upper), upper, low, high, 15 if shape_upper else mask, mask if shape_upper else 15


def ground_picture(data, quarters, across=32):
    """(width, height of a tile, rows) of the picture with all kinds of ground"""
    records = [int.from_bytes(data[6 * i:6 * i + 6], "little") for i in range(L.GROUND)]
    facts = [ground_facts(v) for v in records]
    top = max(max(f[0], f[1][1] if f[1] else 0) for f in facts)
    high = TALL + 8 * top
    places = _diamond(quarters)
    rows = []
    for r in range(0, L.GROUND, across):
        tiles = []
        for i in range(r, r + across):
            v, (low, upper, look, look2, mask, mask2) = records[i], facts[i]
            canvas = bytearray(32 * high)
            base = high - TALL

            def part(bottom, height, colour, which):
                for x, y, q in places:                      # the sides, then the top
                    if q is None and (x in (0, 1, 30, 31) or y in (15,)):
                        for z in range(8 * bottom, 8 * height):
                            canvas[(base + y - z) * 32 + x] = BLACK if x in (0, 31) else SHADE
                for x, y, q in places:
                    canvas[(base + y - 8 * height) * 32 + x] = BLACK if q is None else colour if which >> q & 1 else CLEAR
            part(0, low, look, mask)
            if v >> 39 & 1:
                surface = (v & 15) * 2 + (v >> 32 & 15) * 2
                for x, y, q in places:
                    if (x + y) % 2 == 0:
                        canvas[(base + y - 8 * min(surface, top)) * 32 + x] = WATER
            _write(canvas, 32, 16, base + 5 - 8 * low, "%d" % low)
            if upper:
                part(upper[0], upper[1], look2, mask2)
                _write(canvas, 32, 16, base + 5 - 8 * upper[1], "%d" % upper[1])
            tiles.append(bytes(canvas))
        rows += [b"".join(t[32 * y:32 * y + 32] for t in tiles) for y in range(high)]
    return 32 * across, high, rows


# ---- pictures of the masks: 16 x 16 pixels, 1 bit each, four tiles --------------------------------------------------------------------------------
def mask_rows(data, across=16):
    rows = []
    for r in range(0, len(data) // 32, across):
        for y in range(16):
            row = bytearray()
            for i in range(r, r + across):
                at = 32 * i + (y & 8) * 2 + (y & 7)
                for b in (data[at], data[at + 8]):
                    row += bytes(b >> 7 - x & 1 for x in range(8))
            rows.append(bytes(row))
    return rows


def mask_bytes(width, rows, where, across=16, count=256):
    if width != 16 * across or len(rows) != count // across * 16 or max(max(r) for r in rows) > 1:
        raise B.BlockError("%s: the picture is %d x %d pixels with the colours 0 and 1" % (where, 16 * across, count // across * 16))
    out = bytearray(32 * count)
    for i in range(count):
        for y in range(16):
            row = rows[i // across * 16 + y][i % across * 16:i % across * 16 + 16]
            for k in (0, 1):
                out[32 * i + (y & 8) * 2 + 8 * k + (y & 7)] = sum(v << 7 - x for x, v in enumerate(row[8 * k:8 * k + 8]))
    return bytes(out)


def words(data):
    return struct.unpack("<%dH" % (len(data) // 2), data)
