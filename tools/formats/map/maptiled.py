"""The two files of a graphics set for the editor Tiled: layers.tmx and ground.tmx (docs/formats/map.md)."""
import base64
import gzip
import os
import xml.etree.ElementTree as ET
import zlib
from xml.sax.saxutils import quoteattr

import mapblocks as B
import maplayout as L

FIRSTS = {"layer1": 1, "layer2": 513, "layer3": 1025}
COUNTS = {"layer1": 512, "layer2": 512, "layer3": 256}
FLIPS = 0xF0000000


class TiledError(Exception):
    pass


def _properties(pairs, indent):
    return ["%s<properties>" % indent] + ['%s <property name=%s value=%s/>' % (indent, quoteattr(n), quoteattr(v)) for n, v in pairs] + ["%s</properties>" % indent]


def _csv(rows):
    return ['  <data encoding="csv">'] + [",\n".join(",".join(map(str, r)) for r in rows)] + ["  </data>"]


def _map(kind, width, height, tile, extra=""):
    return ['<?xml version="1.0" encoding="UTF-8"?>',
            '<map version="1.10" tiledversion="1.10.2" orientation="%s" renderorder="right-down" width="%d" height="%d" tilewidth="%d" tileheight="%d" infinite="0"%s>'
            % (kind, width, height, *tile, extra)]


def _users(users, block, own):
    others = [n for n in users.get(block, ()) if n != own]
    return "sets " + " ".join("%03d" % n for n in others) if others else "no other set"


def layers_file(number, s, values, maps, users):
    """The rows of layers.tmx. values: three lists of numbers; maps: the maps of this set; users: {block: [sets]}"""
    rows = _map("orthogonal", s.width, s.height, (16, 16))
    rows += _properties([("graphics set", "%d" % number), ("maps", " ".join("%03X" % m for m in maps) or "none")], " ")
    for name, first in FIRSTS.items():
        rows += [' <tileset firstgid="%d" name="%s" tilewidth="16" tileheight="16" tilecount="%d" columns="16">' % (first, name, COUNTS[name]),
                 '  <image source="%s.png" width="256" height="%d"/>' % (name, COUNTS[name]), " </tileset>"]
    order = ("layer3", "layer2", "layer1") if not s.data[6] >> 7 else ("layer2", "layer1", "layer3")
    for i, name in enumerate(order, 1):
        k = int(name[-1]) - 1
        rows.append(' <layer id="%d" name="%s" width="%d" height="%d"%s>' % (i, name, s.width, s.height, ' visible="0"' if k == 2 else ""))
        rows += _properties([("block", s.tilemaps[k]), ("shared with", _users(users, s.tilemaps[k], number))], "  ")
        first = FIRSTS[name]
        rows += _csv([[v + first for v in values[k][y * s.width:(y + 1) * s.width]] for y in range(s.height)]) + [" </layer>"]
    return rows + ["</map>"]


def ground_file(number, s, cells, users):
    width, height = s.width // 2 + 1, 2 * s.height + 1
    rows = _map("staggered", width, height, (32, 16), ' staggeraxis="y" staggerindex="odd"')
    rows += _properties([("graphics set", "%d" % number)], " ")
    rows.append(' <tileset firstgid="1" source="../../ground%d.tsx"/>' % s.ground)
    rows += [' <imagelayer id="1" name="picture" offsetx="16" offsety="8" locked="1">',
             '  <image source="picture.png" width="%d" height="%d"/>' % (16 * s.width, 16 * s.height), " </imagelayer>"]
    grid = [[0] * width for _ in range(height)]
    for (x, y), v in zip(B.cell_places(s), cells):
        grid[y][x] = v + 1
    rows.append(' <layer id="2" name="ground" width="%d" height="%d">' % (width, height))
    rows += _properties([("block", s.cells), ("shared with", _users(users, s.cells, number))], "  ")
    return rows + _csv(grid) + [" </layer>", "</map>"]


def ground_tileset(g, width, high, height, texts):
    rows = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<tileset version="1.10" tiledversion="1.10.2" name="ground%d" tilewidth="32" tileheight="%d" tilecount="%d" columns="%d">' % (g, high, L.GROUND, width // 32),
            ' <image source="ground%d.png" width="%d" height="%d"/>' % (g, width, height)]
    for i, text in enumerate(texts):
        rows += [' <tile id="%d">' % i, "  <properties>", '   <property name="means" value=%s/>' % quoteattr(text), "  </properties>", " </tile>"]
    return rows + ["</tileset>"]


# ---- reading ------------------------------------------------------------------------------------------------------------------------------
def _parse(path):
    try:
        return ET.parse(path).getroot()
    except OSError as e:
        raise TiledError("%s: %s" % (path, e.strerror))
    except ET.ParseError as e:
        raise TiledError("%s: %s" % (path, e))


def _data(path, layer, count):
    data = layer.find("data")
    if data is None or data.find("chunk") is not None:
        raise TiledError("%s: layer %s: switch off `infinite` in the properties of the map" % (path, layer.get("name")))
    text = data.text or ""
    try:
        if data.get("encoding") == "csv":
            out = list(map(int, text.split(",")))
        elif data.get("encoding") == "base64" and data.get("compression") in (None, "", "zlib", "gzip"):
            raw = base64.b64decode(text)
            raw = zlib.decompress(raw) if data.get("compression") == "zlib" else gzip.decompress(raw) if data.get("compression") == "gzip" else raw
            out = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
        else:
            raise TiledError("%s: set the format of the layers to CSV in the properties of the map" % path)
    except (ValueError, zlib.error, OSError) as e:
        raise TiledError("%s: layer %s: %s" % (path, layer.get("name"), e))
    if len(out) != count:
        raise TiledError("%s: layer %s: %d tiles, not %d" % (path, layer.get("name"), len(out), count))
    return out


def _layer(path, root, name, block, size, strict):
    """(name of the block, width, the numbers of the tiles)"""
    found = [x for x in root.iter("layer") if x.get("name") == name]
    if len(found) != 1:
        raise TiledError("%s: one tile layer with the name %s belongs there, not %d" % (path, name, len(found)))
    layer = found[0]
    now = [p.get("value") for p in layer.iter("property") if p.get("name") == "block"]
    if len(now) != 1:
        raise TiledError("%s: layer %s has lost its property `block`" % (path, name))
    width, height = int(layer.get("width")), int(layer.get("height"))
    if strict and now[0] != block:
        raise TiledError("%s: layer %s shows %s, but graphics.txt says %s: run `cli.py refresh` to see that one" % (path, name, now[0], block))
    if (width, height) != size and (strict or width * height != size[0] * size[1]):
        raise TiledError("%s: layer %s is %dx%d; a map of this set is %dx%d" % (path, name, width, height, *size))
    return now[0], width, _data(path, layer, width * height)


def _firsts(path, root):
    """[(first number, name of the tileset)], highest first"""
    out = []
    for t in root.iter("tileset"):
        name = t.get("name") or os.path.splitext(os.path.basename(t.get("source") or ""))[0]
        out.append((int(t.get("firstgid")), name))
    return sorted(out, reverse=True)


def _local(path, layer, gids, firsts, wanted, count, row, empty):
    """The numbers in the tileset `wanted`; empty: what a place without a tile becomes, None = it is left as None"""
    first = [f for f, n in firsts if n == wanted]
    if len(first) != 1:
        raise TiledError("%s: the tileset %s is not in the map" % (path, wanted))
    low, others = first[0], [f for f, n in firsts if f > first[0]]
    high = min([low + count] + others)
    out = [g - low for g in gids]
    if min(gids) >= low and max(gids) < high:
        return out
    for i, g in enumerate(gids):
        if g == 0:
            out[i] = empty
        elif not low <= g < high:
            what = "is mirrored or turned, which the game cannot do" if g & FLIPS else "comes from another tileset than " + wanted
            raise TiledError("%s: layer %s: the tile at column %d, row %d %s" % (path, layer, i % row, i // row, what))
    return out


def read_layers(path, s, strict=True):
    """[(name of the block, its numbers)] of the three layers. A place without a tile is metatile 0"""
    root = _parse(path)
    firsts, out = _firsts(path, root), []
    for k, name in enumerate(FIRSTS):
        block, width, tiles = _layer(path, root, name, s.tilemaps[k], (s.width, s.height), strict)
        out.append((block, _local(path, name, tiles, firsts, name, COUNTS[name], width, 0)))
    return out


def read_ground(path, s, strict=True):
    """(name of the block, the numbers of the ground records in its order)"""
    root = _parse(path)
    size = (s.width // 2 + 1, 2 * s.height + 1)
    block, width, tiles = _layer(path, root, "ground", s.cells, size, strict)
    grid = _local(path, "ground", tiles, _firsts(path, root), "ground%d" % s.ground, L.GROUND, width, None)
    for y in range(1, len(grid) // width, 2):
        if grid[y * width + width - 1] is not None:
            raise TiledError("%s: the last column has no cell in row %d: leave it empty" % (path, y))
    places = [(x, y) for y in range(len(grid) // width) for x in range(width - (y & 1))]
    out = [grid[y * width + x] for x, y in places]
    while out and out[-1] is None:
        out.pop()
    if None in out or not out:
        x, y = places[out.index(None)] if out else (0, 0)
        raise TiledError("%s: the cell at column %d, row %d is empty; only the last ones may be" % (path, x, y))
    return block, out
