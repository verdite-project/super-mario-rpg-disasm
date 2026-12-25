"""The tables of the maps as text files, and back (docs/formats/map.md has the parts of each line).

decode(rom) -> {path below assets/map: [rows]};  encode(top) -> {name of a range: bytes}
"""
import collections
import functools
import importlib.util
import os
import re

import maplayout as L
import maptext as T
from maptext import Field as F
from maptext import Record, TextError

FOLLOWS = ("same", "double", "half", "quarter")
SOURCE, SOURCE2 = 0x38, 0x28             # the first Tiles blocks for tiles that move
SHAPES = ("tall", "square", "wide", "3")                # 32 x 128, 64 x 64, 128 x 32 metatiles

# ---- the record of a map, in six lines -----------------------------------------------------------------------------------


def _mask(*ranges):
    return sum(((1 << b - a) - 1) << a for a, b in ranges)


def _layer(word, shift, repeat, whole, follow, speed, stays, bits, *more):
    return Record(word, 18, [F("shift_x", shift, 7, "s"), F("shift_y", shift + 8, 7, "s"), F("repeats_x", repeat), F("repeats_y", repeat + 1), F("whole", whole),
                             F("follows_x", follow, 2, FOLLOWS), F("follows_y", follow + 2, 2, FOLLOWS), F("speed", speed, 3), F("direction", speed + 3, 3),
                             F("stays", stays), *more], bits)


MAP_LINES = [
    Record("map", 18, [F("graphics", 0, 9, always=True, last=L.SETS - 1), F("name", 9, 7, none=127)], _mask((0, 16))),
    Record("edges", 18, [F("left", 16, 7, always=True), F("top", 24, 7, always=True), F("right", 32, 7, always=True), F("bottom", 40, 7, always=True),
                         F("camera_inside", 23)], _mask((16, 48))),
    Record("layer1", 18, [F("repeats_x", 80), F("repeats_y", 81), F("whole", 82)], _mask((80, 83))),
    _layer("layer2", 48, 83, 85, 88, 96, 110, _mask((48, 64), (83, 86), (88, 92), (96, 104), (110, 111)), F("unread", 103)),
    _layer("layer3", 64, 86, 79, 92, 104, 111, _mask((64, 80), (86, 88), (92, 96), (104, 110), (111, 112))),
    Record("look", 18, [F("screens", 112, 4, always=True), F("waves", 116, 4), F("moving_tiles", 120, 8, last=126), F("moving_colours", 128, 8, last=126)], _mask((112, 144))),
]
GRAPHICS = [
    Record("graphics", 15, [F("tilemap1", 56, 8, plus=64, always=True), F("tilemap2", 64, 8, plus=64, always=True), F("tilemap3", 104, 6, always=True), F("shape", 110, 2, SHAPES, always=True),
                            F("cells", 72, 8, always=True), F("ground", 87, 1, ("0", "1"), always=True)], _mask((56, 80), (87, 88), (104, 112))),
    Record("metatiles", 15, [F("layer1", 40, 7, plus=32, always=True), F("layer2", 48, 7, plus=32, always=True), F("layer3", 96, 8, always=True), F("layer3_in_front", 55)],
           _mask((40, 56), (96, 104))),
    Record("tiles", 15, [F("a", 0, 8, plus=72, none=255), F("b", 8, 8, plus=72, none=255), F("c", 16, 8, plus=72, none=255), F("d", 24, 8, plus=72, none=255), F("e", 32, 8, plus=72, none=255),
                         F("layer3", 88, 8, none=255)], _mask((0, 40), (88, 96))),
    Record("other_parts", 15, [F("colours", 80, 7, always=True, last=L.PALETTES - 1), F("battles", 112, 8, always=True)], _mask((80, 87), (112, 120))),
]
# ---- the lists of a map ---------------------------------------------------------------------------------------------------
_PLACE = [F("x", 16, 7, always=True), F("y", 24, 7, always=True), F("level", 32, 5, low=31, always=True), F("levels", 37, 3, always=True), F("beside", 23)]
WAY = Record("way", 8, [F("to", 0, 9, "x", always=True)] + _PLACE +
             [F("arrive_x", 40, 7, always=True), F("arrive_y", 48, 7, always=True), F("arrive_level", 56, 5, low=55, always=True), F("facing", 61, 3, always=True),
              F("shows_name", 11), F("bit12", 12)], (1 << 64) - 1 - (1 << 15), 1 << 13)
WORLD = Record("way_to_world", 5, [F("point", 0, 12, always=True)] + _PLACE + [F("bit12", 12)], (1 << 40) - 1 - (1 << 15), 1 << 14)
FLOOR = Record("floor", 5, [F("event", 0, 12, "x", always=True)] + _PLACE + [F("bit12", 12)], (1 << 40) - 1 - (1 << 15))
CELLS = [F("cells", 0, 7, plus=1, always=True), F("goes", 7, 1, ("up", "down"), always=True)]
MASK = Record("mask", 4, [F("kind", 24, 8, always=True, last=L.MASK_KINDS - 1), F("x", 0, 7, always=True), F("y", 8, 7, always=True), F("level", 16, 5, low=15, always=True), F("tall", 7)])
CHANGE_AT = [F("x", 0, 7, always=True), F("y", 8, 7, always=True), F("kept", 7)]
OBJECTS = Record("objects", 1, [F("sprites", 0, 8, always=True, last=119)])
THING, CHEST, MONSTER, KIND3 = range(4)


@functools.lru_cache(None)
def object_words(what):
    """{number: word} for the parts of the objects. Kinds, starts and the like are those of tools/formats/objects/names.txt. Figures and scripts have a word
    from the ROM of the game with the number behind it: toad_102, walks_05b; an edit of figures or scripts does not change these words"""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "objects", "list.py")
    spec = importlib.util.spec_from_file_location("object_list", path)
    objects = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(objects)
    if what == "figure":
        return {n: "%s_%d" % (w, n) for n, (_sprite, w) in enumerate(objects.figures(L.rom()))}
    if what == "script":
        return {n: w for n, (_at, w) in enumerate(objects.scripts(L.rom()))}
    return objects.words()[what]


def _named(name, at, bits, more=None, none=None, last=None):
    return T.Named(name, at, bits, lambda: object_words(name), more, none, last)


_LIST = "`python tools/formats/objects/list.py %s`"
_GROUP = [_named("kind", 4, 2), _named("figure", 26, 10, more=_LIST % "figures", last=511), _named("script", 36, 10, more=_LIST % "scripts"), F("speed", 8, 3), _named("start", 60, 4, none=0, last=12),
          *(F(w, 8 + i) for i, w in sorted(object_words("bit").items())), T.Several("meets", 16, 8, lambda: object_words("meets")), _named("stop", 24, 2, none=0)]
GROUPS = {k: Record("group", 8, _GROUP + tail, (1 << 64) - 16, 3 << 46) for k, tail in {
    THING: [F("event", 48, 12, "x")], CHEST: [F("event", 48, 12, "x")], MONSTER: [F("battle", 48, 9, always=True), F("event", 57, 3, "x", plus=0x10, digits=3, always=True)],
    KIND3: [F("event", 48, 12, "x")]}.items()}
_OBJECT = [F("x", 8, 7, always=True), F("y", 16, 7, always=True), F("level", 24, 5, low=23, always=True), F("facing", 29, 3), F("there", 15)]
MEMBERS = {k: Record("object", 4, _OBJECT + own) for k, own in {
    THING: [F("figure+", 0, 3), F("script+", 3, 2), F("event+", 5, 3)], CHEST: [F("holds", 0, 8, always=True)], MONSTER: [F("script+", 0, 4), F("battle+", 4, 4)],
    KIND3: [F("own", 0, 8, "x")]}.items()}
# ---- tables that maps share -------------------------------------------------------------------------------------------------
SCREENS = Record("screens", 3, [F("main", 0, 8, "x", always=True), F("sub", 8, 8, "x", always=True), F("math", 16, 8, "x", always=True)])
MOVING_TILES = Record("tiles", 5, [F("from", 0, 8, always=True), F("to", 8, 10, always=True), F("frames", 18, 5, always=True), F("count", 24, 7, plus=1, always=True),
                                   F("pictures", 32, 6, plus=1, always=True), F("to_and_fro", 23), F("backwards", 31), F("once", 38), F("layer3", 39)])
_COLOURS = [F("speed", 0, 5, always=True), F("row", 8, 4, always=True)]
_SPAN = [F("first", 16, 4, always=True), F("last", 20, 4, always=True)]
MOVING_COLOURS = {
    0: Record("turn", 3, _COLOURS + _SPAN + [F("down", 7)]),
    1: Record("part", 4, _COLOURS + _SPAN + [F("rows", 24, 8, always=True), F("pictures", 12, 3), F("once", 7), F("to_and_fro", 15)], (1 << 32) - 1 - (3 << 5)),
    2: Record("change", 3, _COLOURS + [F("rows", 16, 8, always=True), F("pictures", 12, 3), F("once", 7), F("to_and_fro", 15)], (1 << 24) - 1 - (3 << 5)),
    3: Record("fade", 3, _COLOURS + [F("rows", 16, 8, always=True), F("pictures", 12, 3), F("once", 7), F("to_and_fro", 15)], (1 << 24) - 1 - (3 << 5))}
KIND_OF = {r.word: k for k, r in MOVING_COLOURS.items()}


def _priority(name, high, low, low_is_not=False):
    """Two bits of a ground record that make a number from 0 to 3, and are not beside each other"""
    f = F(name, high, 1, "d", low=low, none=0)
    if low_is_not:
        text, place = f.raw, f.place
        f.raw = lambda v: text(v) ^ 1
        f.place = lambda n: place(n ^ 1)
    return f


def ground_record(moves):
    side = F("direction", 12, 3) if moves else F("not_with", 12, 4, "x")
    return Record("ground", 6, [
        F("height", 0, 4, always=True), F("gap", 8, 4), F("thick", 16, 4), F("half", 6), F("shape", 31, 1, ("lower", "upper")), F("quarters", 24, 4, "x", none=15),
        F("slope", 23), F("rises", 20, 3), F("lower_half", 37), F("upper_half", 35), F("moves", 4, 2), side, F("wall", 7), F("climb", 36), F("water", 39),
        F("depth", 32, 4), _priority("priority", 28, 30), _priority("upper_priority", 29, 42, True), F("counter", 44), F("only_party", 43), F("struck", 47),
        F("struck_kind", 45, 2), F("battle", 40, 2)])


# upper_half is bit 3 of the depth: a cell with water has a slope of the upper part only with a depth of 8 or more, so the two are one part there
GROUND = {m: ground_record(m) for m in (False, True)}
for _r in GROUND.values():
    _r.fields[:] = [f for f in _r.fields if f.name != "upper_half"]
    del _r.by["upper_half"]


# ---- bytes to text --------------------------------------------------------------------------------------------------------------
def word(data, at):
    return data[at] | data[at + 1] << 8


def starts(data, name, count):
    """Offsets in the range of the lists of a table that starts with words; the last one is the end"""
    base = L.bank_offset(name)
    out = [word(data, 2 * i) - base & 0xFFFF for i in range(count)]
    return out + ([len(data)] if out[0] == 2 * count else [])


def _cells(data, at):
    return Record("", 1, CELLS).read(data, at)[1:]


def read_ways(data, a, end):
    rows = []
    while a < end:
        record = WORLD if data[a + 1] & 0x40 else WAY
        rows.append(record.read(data, a))
        a += record.size
        if data[a - record.size + 1] & 0x80:
            rows[-1] += " " + _cells(data, a)
            a += 1
    _at_end(a, end)
    return rows


def _at_end(a, end):
    if a != end:
        raise TextError("a list does not end where the next one starts")


def read_floors(data, a, end):
    if a == end:
        return []
    rows, a = ["start song=%d" % data[a]], a + 1
    if a < end:
        rows[0] += " event=" + T.hexa(word(data, a), 3)
        a += 2
    while a < end:
        rows.append(FLOOR.read(data, a))
        a += 5
        if data[a - 4] & 0x80:
            rows[-1] += " " + _cells(data, a)
            a += 1
    _at_end(a, end)
    return rows


def _group(data, a, count, bits):
    """count numbers of a change: in front of every 8 (or 4) low bytes a byte with 1 (or 2) higher bits for each"""
    out, each = [], 8 // bits
    for i in range(count):
        if i % each == 0:
            high, a = data[a], a + 1
        out.append(data[a] | (high >> bits * (i % each) & (1 << bits) - 1) << 8)
        a += 1
    return out, a


def _put_group(numbers, bits):
    out, each = bytearray(), 8 // bits
    for i in range(0, len(numbers), each):
        some = numbers[i:i + each]
        out.append(sum((n >> 8) << bits * k for k, n in enumerate(some)))
        out += bytes(n & 0xFF for n in some)
    return bytes(out)


def _grid(numbers, width):
    return " / ".join(" ".join("%d" % n for n in numbers[i:i + width]) for i in range(0, len(numbers), width))


def _at(data, a):
    return Record("", 2, CHANGE_AT, (1 << 15) - 1).read(data, a)[1:]


Change = collections.namedtuple("Change", "x y kept width height layers")       # layers: {(0 to 2 or "cells", second version): numbers}


def tile_change(data, a):
    """(the change of the picture at `a`, the place behind it)"""
    b = data[a + 2]
    if data[a + 1] & 0x80:
        w, h, two, head = 1, 1, b & 1, 3
    else:
        w, h, two, head = (b & 31) + 1, (data[a + 3] & 63) + 1, data[a + 3] >> 7, 4
    at, layers = a, {}
    a += head
    for version in range(1 + two):
        for k in range(3):
            if b >> 5 + k & 1:
                layers[k, version], a = _group(data, a, w * h, 1)
    return Change(data[at] & 127, data[at + 1] & 127, bool(data[at] & 128), w, h, layers), a


def cell_change(data, a):
    """(the change of the ground at `a`, the place behind it)"""
    w, h, head = (1, 1, 2) if data[a + 1] & 0x80 else ((data[a + 2] & 15) + 1, (data[a + 2] >> 4) + 1, 3)
    numbers, end = _group(data, a + head, w * h, 2)
    return Change(data[a] & 127, data[a + 1] & 127, bool(data[a] & 128), w, h, {("cells", 0): numbers}), end


def read_tile_changes(data, a, end):
    rows = []
    while a < end:
        c, behind = tile_change(data, a)
        rows.append("tiles %s width=%d height=%d" % (_at(data, a), c.width, c.height))
        rows += ["  layer%d%s %s" % (k + 1, "_set" * version, _grid(numbers, c.width)) for (k, version), numbers in c.layers.items()]
        a = behind
    _at_end(a, end)
    return rows


def read_cell_changes(data, a, end):
    rows = []
    while a < end:
        c, behind = cell_change(data, a)
        rows += ["cells %s width=%d height=%d" % (_at(data, a), c.width, c.height), "  ground " + _grid(c.layers["cells", 0], c.width)]
        a = behind
    _at_end(a, end)
    return rows


def _own_words(data, a, kind, first):
    """A comment with the figure and the script of an object that adds something to those of its group at `a`"""
    v = int.from_bytes(data[a:a + 8], "little")
    more = {THING: (first & 7, first >> 3 & 3), MONSTER: (0, first & 15)}.get(kind, (0, 0))
    out = [object_words(what).get(n + (v >> at & 0x3FF), "none") for what, at, n in (("figure", 26, more[0]), ("script", 36, more[1])) if n]
    return "   # " + ", ".join(out) if out else ""


def read_objects(data, a, end):
    if a == end:
        return []
    rows, a = [OBJECTS.read(data, a)], a + 1
    while a < end:
        kind, count = data[a] >> 4 & 3, (data[a] & 15) + 1
        rows.append(GROUPS[kind].read(data, a))
        rows += ["  " + MEMBERS[kind].read(data, a + 8 + 4 * i) + _own_words(data, a, kind, data[a + 8 + 4 * i]) for i in range(count)]
        a += 8 + 4 * count
    _at_end(a, end)
    return rows


def _rows_of(data, name, count, read):
    at = starts(data, name, count)
    if len(at) == count:                # this table has no word behind the last list, and the last map cannot use it
        at.append(at[-1])
    return [read(data, at[i], at[i + 1]) for i in range(count)]


def read_masks(data, a, end):
    if (end - a) % 4:
        raise TextError("masks: a part of a record")
    return [MASK.read(data, i) for i in range(a, end, 4)]


HEADS = (("Ways", "ways out", read_ways), ("Floors", "the start, and floors that start an event", read_floors), ("Objects", "objects", read_objects),
         ("Masks", "masks in front of the figures", read_masks), ("TileChanges", "changes of the picture", read_tile_changes),
         ("CellChanges", "changes of the ground", read_cell_changes))


def map_path(n):
    return "maps/%03X.txt" % n


def colour(v):
    return "%d/%d/%d%s" % (v & 31, v >> 5 & 31, v >> 10 & 31, "+" if v >> 15 else "")


def colour_word(text, where):
    m = re.fullmatch(r"(\d+)/(\d+)/(\d+)(\+?)", text)
    if not m or max(int(m[i]) for i in (1, 2, 3)) > 31:
        raise TextError("%s: %s is no colour; red/green/blue, each 0 to 31" % (where, text))
    return int(m[1]) | int(m[2]) << 5 | int(m[3]) << 10 | bool(m[4]) << 15


def _colours(data, at, count):
    return " ".join(colour(word(data, at + 2 * i)) for i in range(count))


NOTE = "# docs/formats/map.md explains the parts."


def decode(rom):
    """{path: rows} of all text files"""
    t = {name: L.original(rom, name) for name in L.RANGES}
    out = {}
    lists = [(head, _rows_of(t[name], name, L.MAPS, read)) for name, head, read in HEADS]
    for n in range(L.MAPS):
        rows = ["# Map $%03X. %s" % (n, NOTE[2:])]
        v = int.from_bytes(t["Records"][18 * n:18 * n + 18], "little")
        rows += [r.text(v) for r in MAP_LINES]
        for head, texts in lists:
            if texts[n]:
                rows += ["", "# " + head] + texts[n]
        out[map_path(n)] = rows
    rows = ["# The graphics sets. The numbers are those of the packed blocks MapTilemap, MapCells, MapMetatiles and Tiles. " + NOTE[2:]]
    for n in range(L.SETS):
        v = int.from_bytes(t["GraphicsSets"][15 * n:15 * n + 15], "little")
        rows += ["set %d" % n] + ["  " + r.text(v) for r in GRAPHICS]
    out["graphics.txt"] = rows
    out["screens.txt"] = ["# Which layers are shown, and how they are mixed: values for the registers TM, TS, CGADSUB."] + [
        SCREENS.read(t["Screens"], 3 * i, "%d" % i) for i in range(16)]
    out["moving_tiles.txt"] = ["# Tiles that move. A map names a list. " + NOTE[2:]] + _moving_tiles(t["MovingTiles"])
    out["moving_colours.txt"] = ["# Colours that move. A map names a list. " + NOTE[2:]] + _moving_colours(t["MovingColours"])
    out["colour_rows.txt"] = ["# Rows of 15 colours, for colours that move. red/green/blue, each 0 to 31."] + [
        "row %d %s" % (i, _colours(t["ColourRows"], 30 * i, 15)) for i in range(L.ROW_COUNT)]
    rows = ["# The colours of the maps: 0 is behind all layers, then rows 1 to 7 of 15 colours. Row 0 is the same for all maps.",
            "row0 " + _colours(t["ColourRow0"], 0, 15)]
    for n in range(L.PALETTES):
        at = 0xD4 * n
        rows.append("colours %d %s" % (n, _colours(t["Colours"], at, 1)))
        rows += ["  row %d %s" % (i + 1, _colours(t["Colours"], at + 2 + 30 * i, 15)) for i in range(7)]
    out["colours.txt"] = rows
    out["masks.txt"] = ["# Kinds of masks: their four pictures in masks.png, two above and two below; - none, h and v mirrored."] + [
        "kind %d %s" % (n, _kind(t["MaskKinds"][5 * n:5 * n + 5])) for n in range(L.MASK_KINDS)]
    for g in (0, 1):
        data = t["Ground%d" % g]
        out["ground%d.txt" % g] = ["# Kinds of ground, for the sets with ground=%d. %s" % (g, NOTE[2:])] + [ground_text(data[6 * i:6 * i + 6], i) for i in range(L.GROUND)]
    rows = ["# A cell of the ground is 32 x 16 pixels. quarters: for each of them the quarter (bits 0-1); bit 7 outside of the cell, bits 5-6 in which neighbour.",
            "# slope: the height of each pixel, for the four ways a slope can rise."]
    rows += ["quarters %d %s" % (y, " ".join(T.hexa(b) for b in t["CellQuarters"][32 * y:32 * y + 32])) for y in range(16)]
    for k in range(4):
        rows += ["slope%d %d %s" % (k, y, " ".join("%d" % b for b in t["Slopes"][512 * k + 32 * y:512 * k + 32 * y + 32])) for y in range(16)]
    out["cell.txt"] = rows
    return out


def ground_text(six, number=None):
    v = int.from_bytes(six, "little")
    return GROUND[bool(v >> 4 & 3)].text(v, "" if number is None else "%d" % number)


def _kind(five):
    return " ".join(("-" if not five[k] else "%d" % (five[k] - 1)) + "h" * (five[4] >> 6 - 2 * k & 1) + "v" * (five[4] >> 7 - 2 * k & 1) for k in range(4))


def _moving_tiles(data):
    count = 127
    at = starts(data, "MovingTiles", count) + [len(data)]
    rows = []
    for i in range(count):
        a, end = at[i], at[i + 1]
        if a < end:
            low, high = data[a] & 15, data[a] >> 4
            rows.append("list %d%s%s" % (i + 1, "" if low == 15 else " source=Tiles%03d" % (low + SOURCE), "" if high == 15 else " source2=Tiles%03d" % (high + SOURCE2)))
            rows += ["  " + MOVING_TILES.read(data, b) for b in range(a + 1, end, 5)]
            _at_end((end - a - 1) % 5, 0)
    return rows


def _moving_colours(data):
    count = 127
    at = starts(data, "MovingColours", count) + [len(data)]
    rows = []
    for i in range(count):
        a, end = at[i], at[i + 1]
        if a < end:
            rows.append("list %d" % (i + 1))
        while a < end:
            record = MOVING_COLOURS[data[a] >> 5 & 3]
            rows.append("  " + record.read(data, a))
            a += record.size
        _at_end(a, end)
    return rows


# ---- text to bytes --------------------------------------------------------------------------------------------------------------
def _path(top, name):
    return os.path.join(top, *name.split("/"))


def _split_cells(parts):
    own = [p for p in parts if p[0] in ("cells", "goes")]
    return [p for p in parts if p[0] not in ("cells", "goes")], own


def _place(record, line):
    parts, own = _split_cells(line.parts)
    v = record.value(parts, line.where)
    if own:
        v |= 1 << 15
    return v.to_bytes(record.size, "little") + (Record("cells", 1, CELLS).bytes(own, line.where) if own else b"")


def _single(values, line, name, default=None):
    if name not in values:
        if default is None:
            raise TextError("%s: %s is missing" % (line.where, name))
        return default
    return T.number(values.pop(name) or "", "%s: %s: " % (line.where, name))


def _change_head(line):
    own = {n: v for n, v in line.parts if n in ("width", "height")}
    at = Record(line.word, 2, CHANGE_AT, (1 << 15) - 1).value([p for p in line.parts if p[0] not in own], line.where)
    return at, _single(own, line, "width"), _single(own, line, "height")


def _numbers(line, w, h, top):
    rows = [[T.number(x, line.where + ": ") for x in r.split()] for r in " ".join(line.plain).split("/")]
    if line.parts or len(rows) != h or any(len(r) != w for r in rows):
        raise TextError("%s: %d rows of %d numbers belong there" % (line.where, h, w))
    out = [n for r in rows for n in r]
    if not 0 <= min(out) <= max(out) <= top:
        raise TextError("%s: the numbers go from 0 to %d" % (line.where, top))
    return out


def put_tile_change(line, below):
    at, w, h = _change_head(line)
    if not (1 <= w <= 32 and 1 <= h <= 64):
        raise TextError("%s: at most 32 wide and 64 high" % line.where)
    versions = [[], []]
    layers = [0, 0]
    for b in below:
        m = re.fullmatch(r"layer([123])(_set)?", b.word)
        if not m:
            raise TextError("%s: %s does not belong to a change" % (b.where, b.word))
        k, second = int(m[1]), bool(m[2])
        if layers[second] >> k - 1:
            raise TextError("%s: the layers stand in the order 1, 2, 3, first without _set" % b.where)
        layers[second] |= 1 << k - 1
        versions[second].append(_put_group([n if k < 3 else n & 0xFF for n in _numbers(b, w, h, 511 if k < 3 else 255)], 1))
    two = bool(versions[1])
    if not layers[0] or two and layers[0] != layers[1]:
        raise TextError("%s: a change needs a layer, and a second picture (_set) the same layers as the first" % line.where)
    if w == h == 1:
        head = at | 1 << 15 | (layers[0] << 5 | two) << 16
        size = 3
    else:
        head, size = at | (w - 1 | layers[0] << 5) << 16 | (h - 1 | two << 7) << 24, 4
    return head.to_bytes(size, "little") + b"".join(versions[0] + versions[1])


def put_cell_change(line, below):
    at, w, h = _change_head(line)
    if len(below) != 1 or not (1 <= w <= 16 and 1 <= h <= 16):
        raise TextError("%s: a change of the ground has one line `ground`, and is at most 16 x 16 cells" % line.where)
    head = (at | 1 << 15).to_bytes(2, "little") if w == h == 1 else (at | (w - 1 | h - 1 << 4) << 16).to_bytes(3, "little")
    return head + _put_group(_numbers(below[0], w, h, L.GROUND - 1), 2)


def put_objects(line, below):
    out, group = bytearray(OBJECTS.bytes(line.parts, line.where)), None
    counts = {}
    for b in below:
        if b.word == "group":
            kinds = [_GROUP[0].value(v, b.where) >> 4 for n, v in b.parts if n == "kind"]
            if len(kinds) != 1:
                raise TextError("%s: a group needs one kind=, such as %s" % (b.where, ", ".join(object_words("kind").values())))
            group, kind = len(out), kinds[0]
            out += GROUPS[kind].bytes(b.parts, b.where)
            counts[group] = (0, b.where)
        elif group is None:
            raise TextError("%s: an object needs a line `group` in front" % b.where)
        else:
            out += MEMBERS[kind].bytes(b.parts, b.where)
            counts[group] = (counts[group][0] + 1, b.where)
    for at, (count, where) in counts.items():
        if not 1 <= count <= 16:
            raise TextError("%s: a group has 1 to 16 objects, not %d" % (where, count))
        out[at] |= count - 1
    return bytes(out)


BELOW = {"tiles": ("layer1", "layer2", "layer3", "layer1_set", "layer2_set", "layer3_set"), "cells": ("ground",), "objects": ("group", "object")}


def read_map(path):
    """The record and the lists of one map file: ({name of a table: bytes})"""
    out = {name: b"" for name, _h, _r in HEADS}
    record, missing = 0, {r.word: r for r in MAP_LINES}
    todo = T.lines(path)
    i = 0
    while i < len(todo):
        line, i = todo[i], i + 1
        if line.plain:
            raise TextError("%s: %s is not understood" % (line.where, line.plain[0]))
        below = []
        while line.word in BELOW and i < len(todo) and todo[i].word in BELOW[line.word]:
            below.append(todo[i])
            i += 1
        w = line.word
        for b in below:
            if b.plain and w == "objects":
                raise TextError("%s: %s is not understood" % (b.where, b.plain[0]))
        if w in missing:
            record |= missing.pop(w).value(line.parts, line.where)
            if w == "edges" and (record >> 16 & 127 > record >> 32 & 127 or record >> 24 & 127 > record >> 40 & 127):
                raise TextError("%s: right is not less than left, and bottom not less than top" % line.where)
        elif w == "way":
            out["Ways"] += _place(WAY, line)
        elif w == "way_to_world":
            out["Ways"] += _place(WORLD, line)
        elif w == "start":
            if out["Floors"]:
                raise TextError("%s: `start` stands once, in front of the floors" % line.where)
            values = dict(line.parts)
            song, event = _single(values, line, "song"), _single(values, line, "event", -1)
            if values or not 0 <= song < 256 or event > 0xFFF:
                raise TextError("%s: `start` has song=0 to 255 and event=$000 to $FFF" % line.where)
            out["Floors"] = bytes([song]) + (event.to_bytes(2, "little") if event >= 0 else b"")
        elif w == "floor":
            if len(out["Floors"]) < 3:
                raise TextError("%s: a map with floors needs `start song=... event=...` in front of them" % line.where)
            out["Floors"] += _place(FLOOR, line)
        elif w == "mask":
            out["Masks"] += MASK.bytes(line.parts, line.where)
        elif w == "tiles":
            out["TileChanges"] += put_tile_change(line, below)
        elif w == "cells":
            out["CellChanges"] += put_cell_change(line, below)
        elif w == "objects":
            if out["Objects"]:
                raise TextError("%s: `objects` stands once" % line.where)
            out["Objects"] = put_objects(line, below)
        else:
            raise TextError("%s: %s is not known here, or stands there twice" % (line.where, w))
    if missing:
        raise TextError("%s: the line %s is missing" % (path, ", ".join(missing)))
    out["Records"] = record.to_bytes(18, "little")
    return out


def _count_kept(top, name, lists, room):
    """The changes whose state the game keeps have a number each, through all maps, and count from the start of the list of their map."""
    total = 0
    for n, data in enumerate(lists):
        rows = (read_tile_changes if name == "TileChanges" else read_cell_changes)(data, 0, len(data))
        kept = [" kept" in r for r in rows if not r.startswith("  ")]
        if kept != sorted(kept, reverse=True):
            raise TextError("%s: the changes with `kept` stand in front of the others of their kind" % _path(top, map_path(n)))
        total += sum(kept)
    if total > room:
        raise TextError("%s: %d changes with `kept`; the game has room for the state of %d" % (_path(top, "maps"), total, room))


# What the game has memory for when it loads a map: (what, how many)
ROOM_OBJECTS, ROOM_MASKS, ROOM_CELLS, ROOM_PICTURES = 28, 24, 128, 16         # 40:22A0 to 40:2D20, 00:3210, 7F:F400, 00:3200
ROOM_TILES, ROOM_COLOURS = 6, 8                                               # 7E:0100, 7E:0158
ROOM_ALL_OBJECTS, ROOM_ALL_CHESTS = 8 * 428, 8 * 32                           # a bit each, 40:2D20 and 40:3D80


def _cells_of(data, size):
    """How many cells the ways (size 8) or the floors (size 5) of a map cover"""
    a, count = 0 if size == 8 else 3, 0
    while a < len(data):
        record = 5 if size == 5 or data[a + 1] & 0x40 else 8
        long = data[a + 1] >> 7
        count += (data[a + record] & 0x7F) + 1 if long else 1
        a += record + long
    return count


def _objects_of(data):
    """(objects, chests) of a map"""
    a, count = 1, [0, 0]
    while a < len(data):
        n = (data[a] & 15) + 1
        count[0] += n
        count[1] += n if data[a] >> 4 & 3 == CHEST else 0
        a += 8 + 4 * n
    return count


def _check_room(top, maps, out):
    def refuse(n, *what):
        raise TextError("%s: %d %s; the game has room for %d" % ((_path(top, map_path(n)),) + what))
    everything = [0, 0]
    for n, m in enumerate(maps):
        objects, cells = _objects_of(m["Objects"]), _cells_of(m["Ways"], 8) + _cells_of(m["Floors"], 5)
        everything = [a + b for a, b in zip(everything, objects)]
        kinds = {m["Masks"][i] for i in range(3, len(m["Masks"]), 4)}
        pictures = {p for k in kinds for p in out["MaskKinds"][5 * k:5 * k + 4] if p}
        for count, what, room in ((objects[0], "objects", ROOM_OBJECTS), (len(m["Masks"]) // 4, "masks", ROOM_MASKS), (cells, "cells with a way out or a floor", ROOM_CELLS),
                                  (len(pictures), "different pictures in the masks", ROOM_PICTURES)):
            if count > room:
                refuse(n, count, what, room)
        for at, name, size in ((15, "MovingTiles", 1), (16, "MovingColours", 0)):
            k = m["Records"][at]
            if k and starts(out[name], name, 127)[k] - starts(out[name], name, 127)[k - 1] <= size:
                raise TextError("%s: list %d of %s is empty or does not exist, and the game would run past its end" % (
                    _path(top, map_path(n)), k, "moving_tiles.txt" if size else "moving_colours.txt"))
    for count, what, room in zip(everything, ("objects in all maps", "chests in all maps"), (ROOM_ALL_OBJECTS, ROOM_ALL_CHESTS)):
        if count > room:
            raise TextError("%s: %d %s; the game keeps a bit for each and has room for %d" % (_path(top, "maps"), count, what, room))


TABLE_WORDS = {"Ways": "ways", "Floors": "starts and floors", "Objects": "objects", "Masks": "masks", "TileChanges": "`tiles` changes", "CellChanges": "`cells` changes",
               "MovingTiles": "moving_tiles.txt", "MovingColours": "moving_colours.txt"}


def _table(name, parts, end_word):
    """Words with the places of the parts, and the parts. The words are those of the place where the table lies in the original; the build
    moves a table that no longer fits there. So they may go past the end of the bank here, and are counted modulo 64 KB."""
    at = L.bank_offset(name) + 2 * (len(parts) + end_word)
    head = bytearray()
    for p in parts:
        head += (at & 0xFFFF).to_bytes(2, "little")
        at += len(p)
        if at - L.bank_offset(name) > 0xFFFF:
            raise TextError("%s: the lists of all maps have more than the 65535 bytes that one bank holds" % TABLE_WORDS.get(name, name))
    if end_word:
        head += (at & 0xFFFF).to_bytes(2, "little")
    return bytes(head) + b"".join(parts)


def _numbered(path, word_, count):
    """[Line] of a file whose lines are `word n ...`, n from 0 on, each once"""
    found = {}
    for line in T.lines(path):
        n = T.number(line.plain[0], line.where + ": ") if line.plain else -1
        if line.word != word_ or n in found or not 0 <= n < count:
            raise TextError("%s: `%s` with a number from 0 to %d, each once, belongs there" % (line.where, word_, count - 1))
        line.plain = line.plain[1:]
        found[n] = line
    if len(found) != count:
        raise TextError("%s: %s %d is missing" % (path, word_, min(set(range(count)) - set(found))))
    return [found[n] for n in range(count)]


def _words(line, count):
    if line.parts or len(line.plain) != count:
        raise TextError("%s: %d colours belong there" % (line.where, count))
    return b"".join(colour_word(c, line.where).to_bytes(2, "little") for c in line.plain)


def read_graphics(top):
    """[15 bytes] of the sets"""
    found, now, seen = {}, None, set()
    path = _path(top, "graphics.txt")
    by = {r.word: r for r in GRAPHICS}
    for line in T.lines(path):
        if line.word == "set":
            n = line.alone(1)[0]
            if n in found or not 0 <= n < L.SETS:
                raise TextError("%s: sets have the numbers 0 to %d, each once" % (line.where, L.SETS - 1))
            now, seen = n, set()
            found[n] = 0
        elif now is None or line.word not in by or line.word in seen or line.plain:
            raise TextError("%s: %s does not belong there" % (line.where, line.word))
        else:
            seen.add(line.word)
            found[now] |= by[line.word].value(line.parts, line.where)
            if len(seen) == len(by):
                now = None
    if len(found) != L.SETS or now is not None:
        raise TextError("%s: %d sets with %d lines each belong there" % (path, L.SETS, len(by)))
    return [found[n].to_bytes(15, "little") for n in range(L.SETS)]


def _read_lists(path, kinds, count, head, room):
    lists, now, lines_of = {}, None, {}
    for line in T.lines(path):
        if line.word == "list":
            n = T.number(line.plain[0], line.where + ": ") if len(line.plain) == 1 else 0
            if not 1 <= n <= count or n in lists:
                raise TextError("%s: `list` with a number from 1 to %d, each once" % (line.where, count))
            now = n
            lists[n] = head(line)
        elif now is None or line.word not in kinds or line.plain:
            raise TextError("%s: %s does not belong there" % (line.where, line.word))
        else:
            r = kinds[line.word]
            lines_of[now] = lines_of.get(now, 0) + 1
            if lines_of[now] > room:
                raise TextError("%s: a list has at most %d lines; the game has room for no more" % (line.where, room))
            lists[now] += (r.value(line.parts, line.where) | KIND_OF.get(line.word, 0) << 5).to_bytes(r.size, "little")
    return [lists.get(n, b"") for n in range(1, count + 1)]


def _source(line):
    out, seen = 0xFF, []
    for name, text in line.parts:
        first = {"source": SOURCE, "source2": SOURCE2}.get(name)
        m = re.fullmatch(r"Tiles(\d+)", text or "")
        if first is None or name in seen or not m or not 0 <= int(m[1]) - first < 15:
            raise TextError("%s: `list` has source=Tiles%03d to Tiles%03d and source2=Tiles%03d to Tiles%03d" % (line.where, SOURCE, SOURCE + 14, SOURCE2, SOURCE2 + 14))
        seen.append(name)
        out &= int(m[1]) - first | 0xF0 if name == "source" else (int(m[1]) - first) << 4 | 15
    return bytes([out])


def _no_head(line):
    if line.parts:
        raise TextError("%s: %s is not understood" % (line.where, line.parts[0][0]))
    return b""


def _read_colours(path):
    out, row0, now, rows = {}, None, None, 0
    for line in T.lines(path):
        if line.word == "row0":
            row0 = _words(line, 15)
        elif line.word == "colours" and rows in (0, 7):
            now, rows = T.number(line.plain[0], line.where + ": ") if line.plain else -1, 0
            line.plain = line.plain[1:]
            if now in out or not 0 <= now < L.PALETTES:
                raise TextError("%s: colours have the numbers 0 to %d, each once" % (line.where, L.PALETTES - 1))
            out[now] = _words(line, 1)
        elif line.word == "row" and now is not None and line.plain[:1] == ["%d" % (rows + 1)] and rows < 7:
            line.plain = line.plain[1:]
            out[now] += _words(line, 15)
            rows += 1
        else:
            raise TextError("%s: `colours` with a number and one colour, then the rows 1 to 7 belong there" % line.where)
    if row0 is None or len(out) != L.PALETTES or rows != 7:
        raise TextError("%s: row0 or some colours are missing" % path)
    return b"".join(out[n] for n in range(L.PALETTES)), row0


def _read_kinds(path):
    out = bytearray()
    for line in _numbered(path, "kind", L.MASK_KINDS):
        words = line.plain + [n for n, _v in line.parts]
        five = [0] * 5
        ok = len(words) == 4
        for k, w in enumerate(words[:4]):
            m = re.fullmatch(r"(-|\d+)(h?)(v?)", w)
            ok = ok and bool(m) and (m[1] == "-" or int(m[1]) < 255)
            if ok:
                five[k] = 0 if m[1] == "-" else int(m[1]) + 1
                five[4] |= (len(m[2]) | len(m[3]) << 1) << 6 - 2 * k
        if not ok:
            raise TextError("%s: four pictures from 0 to 254 belong there, or - for none, each with h and v behind it" % line.where)
        out += bytes(five)
    return bytes(out)


def read_ground(top, g):
    out = bytearray()
    for line in _numbered(_path(top, "ground%d.txt" % g), "ground", L.GROUND):
        if line.plain:
            raise TextError("%s: %s is not understood" % (line.where, line.plain[0]))
        out += GROUND[any(n == "moves" and v != "0" for n, v in line.parts)].bytes(line.parts, line.where)
    return bytes(out)


def _read_cell(path):
    out = {}
    for line in T.lines(path):
        n = line.alone()
        if len(n) != 33 or not 0 <= n[0] < 16 or (line.word, n[0]) in out or not 0 <= min(n) <= max(n) < 256:
            raise TextError("%s: the row, 0 to 15, and 32 numbers belong there" % line.where)
        out[line.word, n[0]] = bytes(n[1:])
    names = ["quarters"] + ["slope%d" % k for k in range(4)]
    if set(out) != {(n, y) for n in names for y in range(16)}:
        raise TextError("%s: it has 16 rows each of %s" % (path, ", ".join(names)))
    grid = [b"".join(out[n, y] for y in range(16)) for n in names]
    return grid[0], b"".join(grid[1:])


def encode(top):
    """{name of a range: bytes}, without the pictures of the masks"""
    out = {}
    maps = [read_map(_path(top, map_path(n))) for n in range(L.MAPS)]
    out["Records"] = b"".join(m["Records"] for m in maps)
    for name, _head, _read in HEADS:
        if maps[-1][name] and name != "Ways":
            raise TextError("%s: the game cannot load lists of the last map: its table has no end for them" % _path(top, map_path(L.MAPS - 1)))
        out[name] = _table(name, [m[name] for m in maps], name == "Ways")
    for name, room in (("TileChanges", 128), ("CellChanges", 128)):
        _count_kept(top, name, [m[name] for m in maps], room)
    out["GraphicsSets"] = b"".join(read_graphics(top))
    out["Screens"] = b"".join(SCREENS.bytes(x.parts, x.where) for x in _numbered(_path(top, "screens.txt"), "screens", 16))
    out["MovingTiles"] = _table("MovingTiles", _read_lists(_path(top, "moving_tiles.txt"), {"tiles": MOVING_TILES}, 126, _source, ROOM_TILES) + [b""], False)
    out["MovingColours"] = _table("MovingColours", _read_lists(_path(top, "moving_colours.txt"), {r.word: r for r in MOVING_COLOURS.values()}, 126, _no_head, ROOM_COLOURS) + [b""], False)
    out["ColourRows"] = b"".join(_words(x, 15) for x in _numbered(_path(top, "colour_rows.txt"), "row", L.ROW_COUNT))
    out["Colours"], out["ColourRow0"] = _read_colours(_path(top, "colours.txt"))
    out["MaskKinds"] = _read_kinds(_path(top, "masks.txt"))
    _check_room(top, maps, out)
    out["Ground0"], out["Ground1"] = read_ground(top, 0), read_ground(top, 1)
    out["CellQuarters"], out["Slopes"] = _read_cell(_path(top, "cell.txt"))
    return out
