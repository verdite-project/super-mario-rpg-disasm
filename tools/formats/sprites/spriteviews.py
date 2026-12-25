"""Moulds put together as pictures, as the field draws them (C0:AAF3), and what there is of everything."""
import collections
import os

import posetext as T
import spritefiles as F
import spritepng


class Sheet:
    """What the ROM or the files give for all sprites"""
    def __init__(self, rom):
        self.sprites, self.sets = F.sprites(F.original(rom, "Sprites")), F.sets(rom)
        self.poses = [T.read(d) for d in F.pose_sets(rom)]
        self.colours, self.rom, self.cache = F.colour_rows(F.original(rom, "SpriteColours")), rom, {}

    def tile(self, pictures, number):
        """8 rows of 8 numbers of colours; tiles count from 1, 0 is empty"""
        if not number:
            return [bytes(8)] * 8
        key = pictures, number
        if key not in self.cache:
            a = F.offset(self.sets[pictures][0]) + 32 * (number - 1)
            self.cache[key] = F.tile_rows(self.rom[a:a + 32])
        return self.cache[key]

    def mould(self, sprite, number, keep=None):
        """{(x, y): number of the colour} from the foot of the object; only of the squares of 16 by 16 pixels for which keep(x, y) is true"""
        s = self.sprites[sprite]
        poses, out = self.poses[s.poses], {}
        if number >= len(poses.moulds):
            return out
        m = poses.moulds[number]
        m = poses.moulds[m] if isinstance(m, int) else m
        if isinstance(m, T.Grid):
            w, h = m.size
            left, top = -4 * w, 4 - 8 * h + (0, 1, -1, 1)[m.shift]
            squares = {(x, y) for x in (4 * w - 16, -4 * w) for y in (top + 8 * h - 16, top + 8 * h - 32) if not keep or keep(x, y)}
            for i, t in enumerate(m.tiles):
                tx, ty = left + 8 * (w - 1 - i % w if m.flip & 1 else i % w), top + 8 * (i // w)
                if any(x <= tx < x + 16 and y <= ty < y + 16 for x, y in squares):
                    self._put(out, s.pictures, t, tx, ty, m.flip)
        elif m is not None:
            for x, y, tiles, flip in T.squares(poses, number):
                for i, t in enumerate(tiles if not keep or keep(x, y) else ()):
                    self._put(out, s.pictures, t, x + 8 * (i & 1 ^ flip & 1), y + 8 * (i >> 1 ^ flip >> 1), flip)
        return out

    def _put(self, out, pictures, tile, x, y, flip):
        for j, row in enumerate(self.tile(pictures, tile or 0)):
            for i, c in enumerate(row):
                if c:
                    out.setdefault((x + (7 - i if flip & 1 else i), y + (7 - j if flip & 2 else j)), c)


def show(rom, numbers, build_dir):
    """A PNG for each sprite: all moulds in rows of 8, the cross of the grey lines is the foot"""
    s = Sheet(rom)
    for text in numbers:
        n = int(text[1:], 16) if text.startswith("$") else int(text)
        sprite, moulds = s.sprites[n], s.poses[s.sprites[n].poses].moulds
        pictures = [s.mould(n, k) for k in range(len(moulds))]
        path = os.path.join(build_dir, "show", "%03X.png" % n)
        spritepng.write(path, *contact(pictures, 8), [(90, 110, 130)] + F.palette(s.colours[s.sets[sprite.pictures][2] + sprite.row])[1:] + [(70, 90, 110)])
        print("%s: %d moulds" % (path, len(moulds)))


def contact(pictures, across, line=16):
    """(width, rows) with one cell for each picture, all of the same size"""
    points = [p for q in pictures for p in q] or [(0, 0)]
    x0, x1 = min(p[0] for p in points) - 1, max(p[0] for p in points) + 2
    y0, y1 = min(p[1] for p in points) - 1, max(p[1] for p in points) + 2
    w, h = x1 - x0, y1 - y0
    rows = [bytearray(w * across) for _ in range(h * (-(-len(pictures) // across) or 1))]
    for i, q in enumerate(pictures):
        cx, cy = i % across * w, i // across * h
        for x in range(w):
            rows[cy][cx + x] = line
        for y in range(h):
            rows[cy + y][cx] = line
        for (x, y), c in q.items():
            rows[cy + y - y0][cx + x - x0] = c
    return w * across, [bytes(r) for r in rows]


def stats(rom):
    s = Sheet(rom)
    sets, poses = collections.Counter(q.pictures for q in s.sprites), collections.Counter(q.poses for q in s.sprites)
    same = collections.Counter((q.pictures, q.row, q.poses) for q in s.sprites)
    print("sprites: %d records, %d of them different" % (len(s.sprites), len(same)))
    print("pictures: %d sets, %d tiles; no sprite uses %s" % (len(s.sets), sum(q[1] for q in s.sets), _list(k for k in range(len(s.sets)) if k not in sets)))
    print("poses: %d sets, %d sequences, %d moulds; no sprite uses %s" % (len(s.poses), sum(len(p.sequences) for p in s.poses), sum(len(p.moulds) for p in s.poses), _list(k for k in range(len(s.poses)) if k not in poses)))
    far = [(k, i) for k, p in enumerate(s.poses) for i, q in enumerate(p.sequences) if isinstance(q, list) and any(m >= len(p.moulds) for m, _f in q)]
    print("sequences with a mould that is not there: %d, in poses %s" % (len(far), _list(sorted({k for k, _i in far}))))
    named = collections.defaultdict(set)
    for q in {(q.pictures, q.poses) for q in s.sprites}:
        for i, m in enumerate(s.poses[q[1]].moulds):
            for t in m.tiles if isinstance(m, T.Grid) else [t for p in m if isinstance(p, T.Part) for t in p.tiles] if isinstance(m, list) else ():
                named[q[0]].add(t or 0)
    never = {k: q[1] - len(named[k] - {0}) for k, q in enumerate(s.sets)}
    print("tiles that no mould of a sprite with these pictures names: %d, in %d sets" % (sum(v for v in never.values() if v > 0), sum(v > 0 for v in never.values())))
    beyond = sum(any(t > s.sets[k][1] for t in v) for k, v in named.items())
    print("sets whose moulds name a tile behind their last one: %d" % beyond)
    print("colours: %d rows; no set of pictures begins at or runs over %d of them" % (len(s.colours), len(s.colours) - len({s.sets[q.pictures][2] + q.row for q in s.sprites if q.pictures < len(s.sets)})))
    for what, names in (("pictures", F.PICTURE_BANKS), ("poses", F.POSE_BANKS), ("effects", F.EFFECT_BANKS), ("colours", ("SpriteColours",))):
        room = [F.RANGES[n][2] - len(F.original(rom, n).rstrip(b"\0")) for n in names]
        print("room for %s: %d bytes, the largest piece %d" % (what, sum(room), max(room)))


def _list(numbers):
    return " ".join(map(str, numbers)) or "none"
