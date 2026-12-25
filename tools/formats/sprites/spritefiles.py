"""The sprites in the ROM and as a tree of files (docs/formats/sprites.md).

    sprites.txt             which pictures, colours and poses each sprite has
    pictures.txt            the sets of pictures: how many tiles, where their colours begin
    pictures/000.png ...    their tiles, 16 in a row
    colours.txt             rows of 15 colours
    poses/000.txt ...       how the tiles make a person, and in which order: sequences and moulds
    figures.txt             how the persons and things of the maps look, 512
    made-objects.txt        what the maps make while they run, 80 kinds
    picture-settings.txt    how a map shares the video memory out among them
    battle-effects.txt      the moving pictures behind the fighters
    effects/00.png, .txt    their tiles; colours, maps, sequence
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (_ROOT, os.path.join(_ROOT, "tools"), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile     # noqa: E402
import effecttext as X          # noqa: E402
import figuretext as G          # noqa: E402
import posetext as T            # noqa: E402
import spritepng                # noqa: E402

SPRITES, SETS, POSES, EFFECTS = 1024, 338, 444, 64
MOST_SETS, MOST_POSES, MOST_EFFECTS = 512, 1024, 256         # what the numbers of a sprite can name, and the tables have room for
BATTLE_EFFECTS = 128
# name: (address, bytes in the ROM); a range that can grow has the room behind it up to the third number.
# The last byte of a bank of poses is no room: it must stay 0. The battle reads it as a pose for a sprite that has none yet (BattleSprite_SetPicture)
RANGES = {"Sprites": (0xE50000, 0x1000, 0x1000), "BattleEffects": (0xE51000, 0x200, 0x200), "SpritePictures": (0xE51800, 0x800, 0x800), "SpritePoses": (0xE52000, 0xC00, 0xC00),
          "EffectPictures": (0xE52C00, 0x400, 0x400), "SpriteColours": (0xE53000, 0x5A1E, 0x6000), "PosesE5": (0xE59000, 0x6CED, 0x6FFF), "PosesE6": (0xE60000, 0xFD10, 0xFFFF),
          "PosesE7": (0xE70000, 0xFD97, 0xFFFF), "PosesF6": (0xF60000, 0xF170, 0xFFFF), "EffectsF3": (0xF30000, 0xFF89, 0x10000), "EffectsF4": (0xF40000, 0xC944, 0xD000)}
RANGES.update(("Pictures%02X" % b, (b << 16, 0x10000, 0x10000)) for b in range(0xE8, 0xF3))
RANGES.update({"ObjectKinds": (0xDDB000, 0x190, 0x190), "Figures": (0xDDB800, 0xE00, 0xE00), "PictureSettings": (0xDDDE00, 0x1E0, 0x200)})
PICTURE_BANKS = tuple("Pictures%02X" % b for b in range(0xE8, 0xF3))
POSE_BANKS, EFFECT_BANKS = ("PosesE5", "PosesE6", "PosesE7", "PosesF6"), ("EffectsF3", "EffectsF4")
ROW = 30                # bytes of a row of colours
GREY = [(0, 0, 0)] + [(v, v, v) for v in range(17, 256, 17)]


class FileError(Exception):
    pass


def assets_dir():
    top = os.environ.get(profile.current().var("ASSETS")) or os.path.join(profile.current().root, "assets")
    return os.path.join(top, "sprites")


def offset(address):
    return address & 0x3FFFFF


def original(rom, name):
    address, size, _most = RANGES[name]
    return rom[offset(address):offset(address) + size]


def word(data, at):
    return data[at] | data[at + 1] << 8


def long(data, at):
    return word(data, at) | data[at + 2] << 16


# ------------------------------------------------------------------------------------------------ the ROM

class Sprite:
    def __init__(self, pictures, row, poses, bits):
        self.pictures, self.row, self.poses, self.bits = pictures, row, poses, bits


def sprites(data):
    out = []
    for n in range(len(data) // 4):
        a, b = word(data, 4 * n), word(data, 4 * n + 2)
        if b >= MOST_POSES:
            raise FileError("sprite $%03X: a number of poses that is too large" % n)
        out.append(Sprite(a & 0x1FF, a >> 9 & 7, b, a >> 12))
    return out


def picture_address(w):
    """A word of the table of the pictures: the bank from E8 on in the lower four bits"""
    return 0xE80000 + ((w & 0x0F) << 16) + (w & 0xFFF0)


def sets(rom):
    """[(address of the tiles, how many, first row of the colours)]"""
    table = original(rom, "SpritePictures")
    begins = [picture_address(word(table, 4 * n)) for n in range(SETS)]
    out = []
    for n, a in enumerate(begins):
        end = begins[n + 1] if n + 1 < SETS and begins[n + 1] >> 16 == a >> 16 else (a | 0xFFFF) + 1
        size = end - a
        if end & 0xFFFF == 0:                   # the last one of its bank: up to the last tile that is not empty
            size = -(-len(rom[offset(a):offset(a) + size].rstrip(b"\0")) // 32) * 32
        out.append((a, size // 32, (word(table, 4 * n + 2) - 0x3000) // ROW))
    return out


def pose_sets(rom):
    table = original(rom, "SpritePoses")
    out = []
    for n in range(POSES):
        a = offset(long(table, 3 * n))
        out.append(rom[a:a + word(rom, a)])
    return out


def effects(rom):
    table = original(rom, "EffectPictures")
    out = []
    for n in range(EFFECTS):
        a = offset(long(table, 3 * n))
        out.append(rom[a:a + word(rom, a)])
    return out


def colour_rows(data):
    return [[word(data, r + 2 * i) for i in range(15)] for r in range(0, len(data) - ROW + 1, ROW)]


# ------------------------------------------------------------------------------------------------ tiles <-> PNG

_SPREAD = [int.from_bytes(bytes(v >> 7 - x & 1 for x in range(8)), "big") for v in range(256)]


def tile_rows(raw, depth=4):
    """The rows of one tile, 8 bytes each"""
    out = []
    for y in range(8):
        v = 0
        for p in range(depth):
            v |= _SPREAD[raw[16 * (p >> 1) + 2 * y + (p & 1)]] << p
        out.append(v.to_bytes(8, "big"))
    return out


def sheet(raw, depth=4):
    size, rows = 8 * depth, []
    tiles = [tile_rows(raw[i:i + size], depth) for i in range(0, len(raw), size)]
    for i in range(0, len(tiles), 16):
        line = tiles[i:i + 16]
        for y in range(8):
            rows.append(b"".join(t[y] for t in line) + bytes(8 * (16 - len(line))))
    return rows


def tiles_from(path, count, depth=4):
    """The first `count` tiles of a PNG that is 128 pixels wide"""
    try:
        width, rows = spritepng.read(path)
    except spritepng.PngError as e:
        raise FileError(str(e)) from None
    if width != 128 or len(rows) % 8:
        raise FileError("%s: %d by %d pixels: it has to be 128 wide, and its height a multiple of 8" % (path, width, len(rows)))
    if len(rows) * 2 < count:
        raise FileError("%s: the text wants %d tiles, there are %d" % (path, count, len(rows) * 2))
    out, most = bytearray(), 1 << depth
    for t in range(len(rows) * 2):
        x, y = t % 16 * 8, t // 16 * 8
        part = [rows[y + k][x:x + 8] for k in range(8)]
        if t >= count:
            if any(any(p) for p in part):
                raise FileError("%s: tile %d is not empty, but the text wants only %d tiles: give the number there" % (path, t, count))
            continue
        if max(map(max, part)) >= most:
            raise FileError("%s: tile %d has a colour above %d" % (path, t, most - 1))
        planes = [[sum((v >> p & 1) << 7 - i for i, v in enumerate(line)) for line in part] for p in range(depth)]
        for p in range(0, depth, 2):
            for k in range(8):
                out += bytes((planes[p][k], planes[p + 1][k]))
    return bytes(out)


def palette(row):
    return [(255, 0, 255)] + [tuple(int(X.rgb(c)[i:i + 2], 16) for i in (0, 2, 4)) for c in row]


# ------------------------------------------------------------------------------------------------ ROM -> files

def names(rom=None):
    """{(kind, number): name} of names.txt here: our own words for the sprites. With a ROM a sprite whose record is the same as that of a named one has its name, too."""
    out, path = {}, os.path.join(HERE, "names.txt")
    if os.path.isfile(path):
        for text in lines_of(path):
            m = re.match(r"(\w+)\s+\$?([0-9A-Fa-f]+)\s*=\s*(\S+)", text)
            if m:
                out[m[1], int(m[2], 16)] = m[3]
    if rom:
        records = [bytes(rom[offset(0xE50000 + 4 * n):offset(0xE50000 + 4 * n) + 4]) for n in range(1024)]
        same = {records[n]: name for (_kind, n), name in reversed(list(out.items()))}
        out.update({("sprite", n): same[q] for n, q in enumerate(records) if q in same and ("sprite", n) not in out})
    return out


def extract(rom, top):
    for d in ("pictures", "poses", "effects"):
        os.makedirs(os.path.join(top, d), exist_ok=True)
    known, all_sprites, all_sets = names(rom), sprites(original(rom, "Sprites")), sets(rom)
    rows = colour_rows(original(rom, "SpriteColours"))
    of_set, of_poses = {}, {}
    for n, s in enumerate(all_sprites):
        of_set.setdefault(s.pictures, []).append(n)
        of_poses.setdefault(s.poses, []).append(n)
    lines = ["# sprite <number>: pictures <set> colours <row of the set, 0 to 7> poses <set>", ""]
    for n, s in enumerate(all_sprites):
        name = known.get(("sprite", n))
        lines.append("sprite $%03X: pictures %3d colours %d poses %3d%s%s" % (n, s.pictures, s.row, s.poses, " bits %d" % s.bits if s.bits else "", "   # " + name if name else ""))
    write(os.path.join(top, "sprites.txt"), lines)
    lines = ["# pictures <set>: tiles <how many of the PNG> colours <first row in colours.txt>", ""]
    for n, (a, count, first) in enumerate(all_sets):
        lines.append("pictures %3d: tiles %4d colours %3d" % (n, count, first))
        if count:
            used = of_set.get(n)
            row = first + (all_sprites[used[0]].row if used else 0)
            spritepng.write(os.path.join(top, "pictures", "%03d.png" % n), 128, sheet(rom[offset(a):offset(a) + 32 * count]), palette(rows[row]) if row < len(rows) else GREY, (0,))
    write(os.path.join(top, "pictures.txt"), lines)
    first_of = {}
    for n, (_a, _count, first) in enumerate(all_sets):
        first_of.setdefault(first, []).append(n)
    lines = ["# row <number>: colours 1 to 15, red green blue as hexadecimal numbers; the lower three bits of each do not count", ""]
    for n, row in enumerate(rows):
        lines.append("row %3d: %s%s" % (n, " ".join(X.rgb(c) for c in row), "   # pictures " + " ".join(map(str, first_of[n])) if n in first_of else ""))
    write(os.path.join(top, "colours.txt"), lines)
    for n, data in enumerate(pose_sets(rom)):
        s, used = T.read(data), of_poses.get(n, [])
        lines = ["# poses %d: %s" % (n, "no sprite has them" if not used else "sprites " + " ".join("$%03X" % k for k in used[:12]) + (" ..." if len(used) > 12 else ""))]
        write(os.path.join(top, "poses", "%03d.txt" % n), lines + T.show(s))
    for name, (file, _word, _fields, size) in G.FILES.items():
        data, notes = original(rom, name), {}
        if name == "Figures":
            for n in range(len(data) // size):
                k = word(data, n * size) & 0x3FF
                if ("sprite", k) in known:
                    notes[n] = known["sprite", k]
        write(os.path.join(top, file), G.show(data, name, notes))
    table = original(rom, "BattleEffects")
    lines = ["# effect <number>: pictures <file> colours <row> centre <x> <y>", ""]
    for n in range(BATTLE_EFFECTS):
        lines.append("effect $%02X: pictures %2d colours %d centre %3d %3d" % (n, table[4 * n + 1], table[4 * n], table[4 * n + 2], table[4 * n + 3]))
    write(os.path.join(top, "battle-effects.txt"), lines)
    for n, data in enumerate(effects(rom)):
        e = X.read(data)
        write(os.path.join(top, "effects", "%02d.txt" % n), X.show(e))
        shades = [tuple(int(X.rgb(c)[i:i + 2], 16) for i in (0, 2, 4)) for c in e.colours[:16 if e.depth == 4 else 4]]
        spritepng.write(os.path.join(top, "effects", "%02d.png" % n), 128, sheet(e.tiles, e.depth), shades + GREY[len(shades):], (0,))


def write(path, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


# ------------------------------------------------------------------------------------------------ files -> ROM

def lines_of(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().split("\n")
    except OSError as e:
        raise FileError("%s: %s" % (path, e.strerror)) from None
    except UnicodeDecodeError:
        raise FileError("%s: no UTF-8 text" % path) from None


def records(top, name, pattern, usage, most, whole=None):
    """{number: [numbers]} of a text with one record a line"""
    path, out = os.path.join(top, name), {}
    for n, raw in enumerate(lines_of(path), 1):
        text = raw.split("#")[0].strip()
        if not text:
            continue
        m = re.match(pattern + "$", text)
        if not m:
            raise FileError("%s:%d: not `%s`" % (path, n, usage))
        v = [int(t[1:], 16) if t and t.startswith("$") else int(t or 0) for t in m.groups()]
        if v[0] in out or v[0] >= most:
            raise FileError("%s:%d: number %d %s" % (path, n, v[0], "is there already" if v[0] in out else "is too large: %d is the most" % (most - 1)))
        out[v[0]] = v[1:] + [n]
    count = whole or len(out)
    missing = [k for k in range(count) if k not in out]
    if missing:
        raise FileError("%s: no line for number %d%s" % (path, missing[0], " and %d others" % (len(missing) - 1) if len(missing) > 1 else ""))
    return [out[k] for k in range(count)]


NUMBER = r"(\$[0-9A-Fa-f]+|\d+)"


def place(blocks, banks, what, align=1):
    """[(bank name, offset)] for the blocks one behind the other; when that does not fit, each goes where there is room"""
    rooms = [RANGES[b][2] for b in banks]
    out, k, at = [], 0, 0
    for b in blocks:
        while k < len(banks) and at + max(len(b), 1) > rooms[k]:
            k, at = k + 1, 0
        if k == len(banks):
            break
        out.append((banks[k], at))
        at += -(-len(b) // align) * align
    else:
        return out
    out, at = [None] * len(blocks), [0] * len(banks)
    for i in sorted(range(len(blocks)), key=lambda j: -len(blocks[j])):
        k = next((j for j in range(len(banks)) if at[j] + max(len(blocks[i]), 1) <= rooms[j]), None)
        if k is None:
            need, room = sum(-(-len(b) // align) * align for b in blocks), sum(rooms)
            raise FileError("the %s are full: %d bytes for a room of %d in %s%s" % (what, need, room, ", ".join("%02X:%04X-%04X" % (RANGES[b][0] >> 16, RANGES[b][0] & 0xFFFF, (RANGES[b][0] & 0xFFFF) + RANGES[b][2] - 1) for b in banks),
                                                                                        "" if need > room else "; number %d (%d bytes) finds no place in one piece" % (i, len(blocks[i]))))
        out[i] = (banks[k], at[k])
        at[k] += -(-len(blocks[i]) // align) * align
    return out


def _fill(blocks, places, banks, whole):
    out = {}
    for b in banks:
        data = bytearray()
        for block, (bank, at) in sorted(zip(blocks, places), key=lambda q: q[1][1]):
            if bank == b:
                data += bytes(at - len(data)) + block
        out[b] = bytes(data) + bytes(RANGES[b][2] - len(data) if whole else 0)
    return out


def files(top, folder, count, ending):
    path = os.path.join(top, folder)
    have = sorted(int(m[1]) for m in (re.match(r"(\d+)\.%s$" % ending, f) for f in os.listdir(path)) if m) if os.path.isdir(path) else []
    if have != list(range(max(len(have), count))):
        gap = next(k for k in range(max(len(have), count)) if k not in have)
        raise FileError("%s: no file for number %d" % (path, gap))
    return len(have)


def build(top, rom=None):
    """{name of a range: bytes}, and the notes for the reader about poses that are not those of the ROM"""
    out, sets_ = {}, records(top, "pictures.txt", r"pictures\s+%s:\s*tiles\s+%s\s+colours\s+%s" % ((NUMBER,) * 3), "pictures <set>: tiles <count> colours <row>", MOST_SETS)
    n_colours = _build_colours(top, out)
    for n, (count, first, line) in enumerate(sets_):
        if first >= n_colours or count > 2048:
            raise FileError("%s:%d: %s" % (os.path.join(top, "pictures.txt"), line, "2048 tiles are the most" if count > 2048 else "row %d of the colours is not there, the last one is %d" % (first, n_colours - 1)))
    uses = _build_sprites(top, out, len(sets_), files(top, "poses", 1, "txt"))
    for name, (file, _word, _fields, size) in G.FILES.items():
        path = os.path.join(top, file)
        try:
            out[name] = G.parse(lines_of(path), name, path)
        except G.FieldError as e:
            raise FileError(str(e)) from None
        if len(out[name]) > RANGES[name][2] or name != "PictureSettings" and len(out[name]) != RANGES[name][1]:
            raise FileError("%s: %d records, %d is what the game has room for" % (path, len(out[name]) // size, RANGES[name][2] // size))
    _build_effects(top, out)
    notes = _build_poses(top, out, pose_sets(rom) if rom else [], uses, sets_)
    _build_pictures(top, out, sets_)
    return out, notes


def _build_colours(top, out):
    rows = _colours(top)
    if len(rows) * ROW > RANGES["SpriteColours"][2]:
        raise FileError("the colours are full: %d rows, there is room for %d" % (len(rows), RANGES["SpriteColours"][2] // ROW))
    out["SpriteColours"] = b"".join(c.to_bytes(2, "little") for r in rows for c in r)
    return len(rows)


def _build_sprites(top, out, n_sets, n_poses):
    """{set of poses: {(sprite, set of pictures)}}"""
    path, data, uses = os.path.join(top, "sprites.txt"), bytearray(), {}
    for k, (a, row, b, bits, line) in enumerate(records(top, "sprites.txt", r"sprite\s+%s:\s*pictures\s+%s\s+colours\s+([0-7])\s+poses\s+%s(?:\s+bits\s+(\d+))?" % ((NUMBER,) * 3),
                                                        "sprite <number>: pictures <set> colours <0 to 7> poses <set>", SPRITES, SPRITES)):
        if a >= n_sets or b >= n_poses or bits > 15:
            raise FileError("%s:%d: sprite $%03X: %s" % (path, line, k, "there are no pictures %d" % a if a >= n_sets else "there are no poses %d" % b if b >= n_poses else "bits go up to 15"))
        uses.setdefault(b, {}).setdefault(a, k)
        data += (a | row << 9 | bits << 12).to_bytes(2, "little") + b.to_bytes(2, "little")
    out["Sprites"] = bytes(data)
    return uses


def _build_effects(top, out):
    count, blocks = files(top, "effects", 1, "txt"), []
    if count > MOST_EFFECTS:
        raise FileError("%d effects, %d are the most" % (count, MOST_EFFECTS))
    path, data, rows = os.path.join(top, "battle-effects.txt"), bytearray(), {}
    for k, v in enumerate(records(top, "battle-effects.txt", r"effect\s+%s:\s*pictures\s+%s\s+colours\s+%s\s+centre\s+%s\s+%s" % ((NUMBER,) * 5),
                                  "effect <number>: pictures <file> colours <row> centre <x> <y>", BATTLE_EFFECTS, BATTLE_EFFECTS)):
        if v[0] >= count or max(v[1:4]) > 255:
            raise FileError("%s:%d: effect $%02X: %s" % (path, v[4], k, "there are no pictures %d" % v[0] if v[0] >= count else "a number above 255"))
        rows.setdefault(v[0], []).append((v[1], k, v[4]))
        data += bytes((v[1], v[0], v[2], v[3]))
    out["BattleEffects"] = bytes(data)
    for n in range(count):
        path = os.path.join(top, "effects", "%02d.txt" % n)
        try:
            e, tiles = X.parse(lines_of(path))
            e.tiles = tiles_from(path[:-3] + "png", tiles, e.depth)
            blocks.append(X.write(e))
        except X.EffectError as x:
            raise FileError("%s:%s %s" % (path, "%d:" % x.line if x.line else "", x)) from None
        have = len(e.colours) >> e.depth
        for row, k, line in rows.get(n, []):
            if row >= have:
                raise FileError("%s:%d: effect $%02X: row %d of the colours is not there, the last one of the pictures %d is %d" % (os.path.join(top, "battle-effects.txt"), line, k, row, n, have - 1))
    where = place(blocks, EFFECT_BANKS, "effects")
    out.update(_fill(blocks, where, EFFECT_BANKS, False))
    out["EffectPictures"] = _table(where, "EffectPictures")


def _build_poses(top, out, old, uses, sets_):
    count, blocks, notes = files(top, "poses", 1, "txt"), [], []
    if count > MOST_POSES:
        raise FileError("%d sets of poses, %d are the most" % (count, MOST_POSES))
    for n in range(count):
        path = os.path.join(top, "poses", "%03d.txt" % n)
        try:
            s = T.parse(lines_of(path))
            blocks.append(T.write(s))
        except T.PoseError as e:
            raise FileError("%s:%s %s" % (path, "%d:" % e.line if e.line else "", e)) from None
        if n >= len(old) or blocks[n] != old[n]:
            notes += ["%s:%d: %s" % (path, line, text) for line, text in s.notes]
        last = T.last_tile(s)
        notes += ["%s: tile %d, but the pictures %d of sprite $%03X have only %d" % (path, last, a, k, sets_[a][0]) for a, k in uses.get(n, {}).items() if last > sets_[a][0]]
    where = place(blocks, POSE_BANKS, "poses")
    out.update(_fill(blocks, where, POSE_BANKS, False))
    out["SpritePoses"] = _table(where, "SpritePoses")
    return notes


def _build_pictures(top, out, sets_):
    paths = [os.path.join(top, "pictures", "%03d.png" % n) for n in range(len(sets_))]
    blocks = [tiles_from(path, count) if count or os.path.exists(path) else b"" for path, (count, _first, _line) in zip(paths, sets_)]
    where, table = place(blocks, PICTURE_BANKS, "pictures"), bytearray()
    out.update(_fill(blocks, where, PICTURE_BANKS, True))
    for (bank, at), (_count, first, _line) in zip(where, sets_):
        table += (at | (RANGES[bank][0] >> 16) - 0xE8).to_bytes(2, "little") + ((RANGES["SpriteColours"][0] & 0xFFFF) + ROW * first).to_bytes(2, "little")
    out["SpritePictures"] = bytes(table) + bytes(0x800 - len(table))


def _table(where, name):
    out = b"".join((RANGES[bank][0] + at).to_bytes(3, "little") for bank, at in where)
    return out + bytes(RANGES[name][1] - len(out))


def _colours(top):
    path, out = os.path.join(top, "colours.txt"), []
    for n, raw in enumerate(lines_of(path), 1):
        text = raw.split("#")[0].strip()
        if not text:
            continue
        m = re.match(r"row\s+(\d+):\s*(.*)$", text)
        if not m or int(m[1]) != len(out) or len(m[2].split()) != 15:
            raise FileError("%s:%d: not `row %d: <15 colours>`" % (path, n, len(out)))
        try:
            out.append([X.colour(t) for t in m[2].split()])
        except X.EffectError as e:
            raise FileError("%s:%d: %s" % (path, n, e)) from None
    return out


def manifest():
    lines = ["# db/assets/sprites.txt -- pictures, colours and poses of the sprites, built by tools/formats/sprites/cli.py from assets/sprites/ (docs/formats/sprites.md).",
             "# Written by `python tools/formats/sprites/cli.py manifest`. A picture has its bank and its address in one word (E5:1800), which no ptrfield line can say:",
             "# the codec lays the pictures out, and the files of E8 to F2 are `fixed`. All other addresses follow the link (hooks.py).",
             "!build {python} tools/formats/sprites/cli.py build --build-dir {build}", ""]
    for name, (address, size, _most) in sorted(RANGES.items(), key=lambda q: q[1][0]):
        lines.append("%02X:%04X  +$%X  {build}/assets/sprites/%s.bin  label=%s" % (address >> 16, address & 0xFFFF, size, name, LABELS.get(name, "Sprite" + name if not name.startswith("Eff") else name)))
    return lines


LABELS = {n: n for n in ("Sprites", "BattleEffects", "SpritePictures", "SpritePoses", "EffectPictures", "SpriteColours", "ObjectKinds", "Figures", "PictureSettings")}
