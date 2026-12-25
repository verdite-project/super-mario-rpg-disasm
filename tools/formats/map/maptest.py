"""Edited maps: do the mistakes get a message, and does a build with edits lead the game to the right bytes?

    python tools/formats/map/maptest.py errors [--build-dir build/map-errors]     mistakes in the files, each of which has to be refused
    python tools/formats/map/maptest.py mod    [--build-dir build/map-mod]        longer lists and blocks, built with --mod and read back from the new ROM
"""
import argparse
import os
import random
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (ROOT, os.path.join(ROOT, "tools"), os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import mapblocks as B           # noqa: E402
import maplayout as L           # noqa: E402
import mappng as G              # noqa: E402
import maprecords as R          # noqa: E402
import maptree as M             # noqa: E402
import packed_list              # noqa: E402
import packing                  # noqa: E402
from snesdis import profile     # noqa: E402


def text(top, name):
    with open(os.path.join(top, *name.split("/")), encoding="utf-8") as f:
        return f.read()


def put(top, name, new):
    with open(os.path.join(top, *name.split("/")), "w", encoding="utf-8", newline="\n") as f:
        f.write(new)


def shared_sets(top, what):
    """(two sets that show the same block)"""
    data = b"".join(R.read_graphics(top))
    first = {}
    for n in range(L.SETS):
        s = B.Set(data[15 * n:15 * n + 15])
        name = s.cells if what == "cells" else s.tilemaps[0]
        if name in first:
            return first[name], n
        first[name] = n


def edit_layer(top, n, file, layer, place, value):
    """Set one number in the CSV of a layer; with a list of places the function `value` for each"""
    name = "sets/%03d/%s.tmx" % (n, file)
    old = text(top, name)
    at = old.index('name="%s" width' % layer)
    begin = old.index('<data encoding="csv">\n', at) + 22
    end = old.index("</data>", begin)
    cells = old[begin:end].replace("\n", "").split(",")
    for p in place if isinstance(place, list) else [place]:
        cells[p] = str(value(int(cells[p])) if callable(value) else value)
    put(top, name, old[:begin] + ",".join(cells) + "\n" + old[end:])


def errors(where):
    top = os.path.join(where, "map")
    shutil.rmtree(where, ignore_errors=True)
    M.extract(top, only_files=True)
    clean = top + "-clean"
    shutil.copytree(top, clean)
    a, b = shared_sets(top, "tilemap")
    c, d = shared_sets(top, "cells")

    def swap(name, old, new, count=1):
        def do():
            t = text(top, name)
            if not re.search(old, t, re.M):
                raise SystemExit("maptest: %s has nothing like %s" % (name, old))
            put(top, name, re.sub(old, new, t, count=count, flags=re.M))
        return do, name

    def tile():
        path = os.path.join(top, "tiles", "Tiles072.png")
        width, rows = G.read(path)
        rows = [bytes([17]) + bytes([33]) + rows[0][2:]] + rows[1:]
        G.write(path, width, rows, [(i, i, i) for i in range(128)])

    def two_layers():
        edit_layer(top, a, "layers", "layer1", 5, lambda v: v % 500 + 1)
        edit_layer(top, b, "layers", "layer1", 5, lambda v: (v + 7) % 500 + 1)

    def two_cells():
        edit_layer(top, c, "ground", "ground", 40, 2)
        edit_layer(top, d, "ground", "ground", 40, 3)
    some = "maps/%03X.txt" % next(m for m in range(L.MAPS) if "\nway to" in text(top, "maps/%03X.txt" % m))

    def map_with(pattern):
        return next(name for name in ("maps/%03X.txt" % m for m in range(L.MAPS)) if re.search(pattern, text(top, name), re.M))
    thing, chest, monster = map_with(r"^group kind=thing .*start=\S+ .*meets=(?!.* stop=)"), map_with("^group kind=chest"), map_with("^group kind=monster")
    tables, blocks = "tables", "blocks"
    cases = [
        ("one tile map drawn in two ways", blocks, "one block", (two_layers, "sets/%03d/layers.tmx" % b), "sets/%03d/layers.tmx" % a),
        ("one ground drawn in two ways", blocks, "one block", (two_cells, "sets/%03d/ground.tmx" % c), "sets/%03d/ground.tmx" % d),
        ("a tile that is mirrored", blocks, "mirrored", (lambda: edit_layer(top, 3, "layers", "layer1", 9, lambda v: v | 0x80000000), "sets/003/layers.tmx")),
        ("a tile of another layer", blocks, "another tileset", (lambda: edit_layer(top, 3, "layers", "layer1", 9, 600), "sets/003/layers.tmx")),
        ("a hole in the ground", blocks, "is empty", (lambda: edit_layer(top, 3, "ground", "ground", 9, 0), "sets/003/ground.tmx")),
        ("a tile with two rows of colours", blocks, "mixes rows", (tile, "tiles/Tiles072.png")),
        ("a set with another tile map, not drawn again", blocks, "refresh", swap("graphics.txt", r"tilemap1=\d+", "tilemap1=243")),
        ("a block that has no file", blocks, "no file", swap("graphics.txt", r"cells=\d+", "cells=4")),
        ("a metatile with a wrong tile", blocks, "no tile", swap("metatiles/MapMetatiles032.txt", r"^metatile 3 \S+", "metatile 3 77.9")),
        ("a part that does not exist", tables, "knows no part", swap(some, r"^way to=", "way too=")),
        ("a number that is too large", tables, "goes from", swap(some, r"^(way .*) x=\d+", r"\1 x=130")),
        ("a part that is missing", tables, "is missing", swap(some, r"^(way .*) facing=\d+", r"\1")),
        ("a line that does not exist", tables, "not known", swap(some, r"^way to", "door to")),
        ("a floor without a start", tables, "start", swap("maps/%03X.txt" % next(m for m in range(L.MAPS) if "\nfloor" in text(top, "maps/%03X.txt" % m)), r"^start .*$", "")),
        ("a list for the last map", tables, "last map", swap("maps/1FF.txt", r"\Z", "mask kind=1 x=1 y=1 level=1\n")),
        ("a change of the picture that is too small", tables, "numbers", swap("maps/%03X.txt" % next(m for m in range(L.MAPS) if "\ntiles" in text(top, "maps/%03X.txt" % m)),
                                                                                r"^(tiles .*) width=\d+", r"\1 width=30")),
        ("a kept change behind one that is not", tables, "in front of", swap("maps/1FE.txt", r"\Z", "".join("cells x=3 y=5%s width=1 height=1\n  ground 1\n" % k for k in ("", " kept")))),
        ("a word in front of the parts", tables, "not understood", swap(thing, r"^group ", "group 5 ")),
        ("a group without its kind", tables, "needs one kind=", swap(thing, r"^group kind=thing", "group")),
        ("a kind that does not exist", tables, "no word person", swap(thing, r"^group kind=thing", "group kind=person")),
        ("a figure with the word of another one", tables, "with this number it is", swap(thing, r"^(group .*)figure=\w+?_(\d+) ", r"\1figure=nobody_\2 ")),
        ("a figure that the table does not have", tables, "goes from 0 to 511", swap(thing, r"^(group .*)figure=\S+", r"\1figure=512")),
        ("a script that does not exist", tables, "list.py scripts", swap(thing, r"^(group .*)script=\S+", r"\1script=walks")),
        ("a start that does not exist", tables, "one of press", swap(thing, r"^(group .*)start=\S+", r"\1start=jump")),
        ("a start that the game does not know", tables, "goes from 0 to 12", swap(thing, r"^(group .*)start=\S+", r"\1start=13")),
        ("a word twice", tables, "stands there twice", swap(thing, r"^(group .*)meets=\S+", r"\1meets=hero,hero")),
        ("a number for words", tables, "words with commas", swap(thing, r"^(group .*)meets=\S+", r"\1meets=8")),
        ("a stop that does not exist", tables, "one of waits", swap(thing, r"^(group kind=thing .*)", r"\1 stop=never")),
        ("bits that have a word, as `other`", tables, "belong to no part", swap(thing, r"^(group kind=thing .*)", r"\1 other=$F")),
        ("seventeen objects in a group", tables, "1 to 16 objects", swap(thing, r"^(  object .*\n)", r"\1" * 17)),
        ("a battle for a thing", tables, "knows no part battle", swap(thing, r"^(  object .*)", r"\1 battle+=1")),
        ("a chest without its content", tables, "holds is missing", swap(chest, r"^(  object .*) holds=\d+", r"\1")),
        ("a chest with `script+`", tables, "knows no part script+", swap(chest, r"^(  object .*)", r"\1 script+=1")),
        ("a monster without its battle", tables, "battle is missing", swap(monster, r"^(group kind=monster .*) battle=\d+", r"\1")),
        ("a monster with the event of a thing", tables, "goes from $010 to $017", swap(monster, r"^(group kind=monster .*) event=\S+", r"\1 event=$050")),
        ("a graphics set that does not exist", tables, "goes from 0 to 155", swap(some, r"^map graphics=\d+", "map graphics=156")),
        ("a list of colours that does not exist", tables, "goes from 0 to 126", swap(some, r"^(look .*)$", r"\1 moving_tiles=127")),
        ("a map whose right edge is left of the left one", tables, "less than left", swap(some, r"^edges left=\d+ top=(\d+) right=\d+", r"edges left=9 top=\1 right=8")),
        ("twenty-nine objects on a map", tables, "room for 28", swap(thing, r"^group ", "".join("group kind=thing figure=0 script=0\n" + "  object x=1 y=1 level=0\n" * n for n in (16, 13)) + "group ")),
        ("a mask too many", tables, "room for 24", swap(some, r"\Z", "mask kind=1 x=1 y=1 level=1\n" * 25)),
        ("more pictures of masks than the game keeps", tables, "room for 16", swap("maps/1FE.txt", r"\Z", "".join("mask kind=%d x=1 y=1 level=1\n" % k for k in range(20)))),
        ("more cells with ways than the game keeps", tables, "room for 128", swap(some, r"^(way .*?)( cells=\d+ goes=\w+)?$", r"\1 cells=128 goes=up\n\1 cells=2 goes=up")),
        ("a list of moving colours without lines", tables, "is empty", swap(some, r"^look .*$", "look screens=0 moving_colours=90")),
        ("seven tiles that move at once", tables, "at most 6 lines", swap("moving_tiles.txt", r"^(  tiles .*\n)", r"\1" * 7)),
        ("a kind of ground that is missing", tables, "is missing", swap("ground0.txt", r"^ground 7 .*$", "")),
        ("a colour that does not exist", tables, "no colour", swap("colours.txt", r"^  row 1 \S+", "  row 1 32/0/0")),
    ]
    bad = 0
    for name, what, message, (do, file), *more in cases:
        do()
        try:
            M.read_tables(top) if what == tables else M.read_blocks(top)
            said = None
        except M.ERRORS as e:
            said = str(e)
        good = said is not None and message in said
        bad += not good
        if not good:
            print("BAD  %s: %s" % (name, said or "nothing was said"))
        for f in (file, *more):
            shutil.copyfile(os.path.join(clean, *f.split("/")), os.path.join(top, *f.split("/")))
    if M.read_tables(top) != M.read_tables(clean):
        raise SystemExit("maptest: the files were not put back")
    edit_layer(top, a, "layers", "layer1", 5, lambda v: v % 500 + 1)            # one copy alone: it counts, and the note names it
    blocks, notes = M.read_blocks(top)
    if len(notes) != 1 or "edited in" not in notes[0]:
        bad += 1
        print("BAD  an edited copy of a shared block: %s" % notes)
    print("maptest errors: %d mistakes, %d of them not refused as they should be" % (len(cases), bad))
    return int(bool(bad))


# ---- a build with edits -------------------------------------------------------------------------------------------------------------------------
def change(top):
    """Edits in all kinds of files. The lists get longer than the room behind them in their place, the blocks pack worse"""
    dice, last = random.Random(5), None
    figures = [w for n, w in sorted(R.object_words("figure").items()) if n < 200]
    for m in range(L.MAPS - 1):
        name = "maps/%03X.txt" % m
        t = text(top, name)
        rows = t.splitlines()
        new = []
        for row in rows:
            if row.startswith("way ") and m % 6 == 1:                   # ways that start two rows higher, and lead where that of another map led
                head, there = row[:row.index(" arrive_x")].split(" ", 2), re.search(r" arrive_x=\d+ arrive_y=\d+ arrive_level=\d+ facing=\d+", row)[0]
                if last:
                    y = int(re.search(r"\by=(\d+)", head[2])[1])
                    row = "%s %s %s" % (head[0], last[0], re.sub(r"\by=\d+", "y=%d" % max(0, y - 2), head[2])) + last[1] + row[row.index(there) + len(there):]
                last = head[1], there
            new.append(row)
            if m % 16 == 0 and row.startswith(("way ", "mask ", "floor ")):
                new.append(row)
            if m % 16 == 3 and row.startswith("group kind=thing"):          # words of all kinds
                new[-1] = re.sub(r"figure=\S+", "figure=" + dice.choice(figures), re.sub(r" (start|stop)=\S+", "", row)) + " start=any stop=slides"
        if m % 40 == 1:
            new += ["tiles x=3 y=4 width=9 height=2", "  layer1 " + " / ".join(" ".join(str(dice.randrange(512)) for _ in range(9)) for _ in range(2)),
                    "cells x=3 y=5 width=5 height=1", "  ground " + " ".join(str(dice.randrange(1024)) for _ in range(5))]
        if new != rows:
            put(top, name, "\n".join(new) + "\n")
    t = text(top, "moving_tiles.txt")
    lists = [x + x.split("\n", 1)[1] if 1 <= x.count("  tiles ") <= 3 and i < 9 else x for i, x in enumerate(re.split(r"^(?=list )", t, flags=re.M))]     # twice as long
    put(top, "moving_tiles.txt", "".join(lists))
    t = text(top, "moving_colours.txt")
    put(top, "moving_colours.txt", t + "list 40\n  turn speed=3 row=2 first=1 last=6\n")
    for n in (3, 17):
        edit_layer(top, n, "layers", "layer1", [dice.randrange(4096) for _ in range(300)], lambda v: dice.randrange(1, 513))
    # ground: some cells get the kind of another cell of their map, so heights and walls change; three tiles get other pixels
    for n in (6, 30, 101):
        name = "sets/%03d/ground.tmx" % n
        numbers = re.findall(r"\d+", re.search(r'<data encoding="csv">(.*?)</data>', text(top, name), re.S)[1])
        where = [33 * dice.randrange(1, len(numbers) // 33 - 2) + dice.randrange(1, 32) for _ in range(900)]
        edit_layer(top, n, "ground", "ground", where, lambda v: int(dice.choice(numbers)) or 1)
    path = os.path.join(top, "tiles", "Tiles094.png")
    width, rows = G.read(path)
    rows = [bytes((v & 0xF0) + 16 - (v & 15) if v & 15 else v for v in row[:24]) + row[24:] if y < 8 else row for y, row in enumerate(rows)]
    G.write(path, width, rows, [(i, i, i) for i in range(128)])


def tables_of(rom):
    """The tables of a ROM, found through the words the game reads"""
    out = {}
    for name, at in (("Ways", 0x34), ("Masks", 0x36), ("TileChanges", 0x38), ("CellChanges", 0x3A), ("MovingTiles", 0x3C), ("MovingColours", 0x3E)):
        out[name] = 0x1D0000 + (rom[0x1D0000 + at] | rom[0x1D0001 + at] << 8)
    out["Records"], out["GraphicsSets"] = (0x1D0000 + (rom[0x1D0000 + at] | rom[0x1D0001 + at] << 8) for at in (0x30, 0x32))
    return out


def lists(rom, start, bank, count, read):
    """The rows of text of each list of a table, by its words"""
    data = rom[bank:bank + 0x10000]
    at = [data[start + 2 * i] | data[start + 2 * i + 1] << 8 for i in range(count + 1)]
    return [read(data, at[i], at[i + 1]) for i in range(count)]


def mod(build):
    game = profile.current()
    tree = build + "-assets"
    for d in (build, tree):
        shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(os.path.dirname(L.assets_dir()), tree)
    top = os.path.join(tree, "map")
    change(top)
    want, (blocks, _notes) = M.read_tables(top), M.read_blocks(top)
    r = subprocess.run([sys.executable, "tools/build.py", "--build-dir", build, "--mod", "--map", "--assets", tree], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("maptest: the build failed\n" + (r.stdout + r.stderr)[-3000:])
    print("\n".join(x for x in r.stdout.splitlines() if "Map_" in x and "bytes" in x or "warning" in x.lower()))
    with open(os.path.join(build, game.name + ".sfc"), "rb") as f:
        new = f.read()
    with open(os.path.join(build, game.name + ".labels"), encoding="utf-8") as f:
        labels = {t[2]: int(t[1], 16) for t in map(str.split, f) if len(t) == 3 and t[0] == "al"}
    old, wrong, moved, longer = game.read_rom(), [], 0, 0
    found = tables_of(new)
    for name, (address, length) in L.RANGES.items():
        at = found.setdefault(name, labels.get(".Map_" + name, address) & 0x3FFFFF)         # the file has only the labels that other files use
        moved += at != address & 0x3FFFFF
        longer += len(want[name]) > length
        if name not in R_TABLES and new[at:at + len(want[name])] != want[name]:
            wrong.append(name)
    for name, (count, read) in R_TABLES.items():
        base = L.bank_offset(name)
        there = lists(new, found[name] & 0xFFFF, found[name] & 0x3F0000, count, read)
        image = bytes(base) + want[name]
        if there != lists(image, base, 0, count, read):
            wrong.append(name)
    changed = 0
    for was, now in zip(packed_list.blocks(old), packed_list.blocks(new)):
        name = was.name[len("Packed_"):]
        if name in blocks:
            data = packing.unpack(new, now.off)[0]
            changed += data != packing.unpack(old, was.off)[0]
            if data != blocks[name]:
                wrong.append(name)
    print("maptest mod: %d of %d tables longer, %d at another address, %d blocks changed; wrong: %s" % (longer, len(L.RANGES), moved, changed, ", ".join(wrong) or "none"))
    return int(bool(wrong) or not longer or not moved or not changed)


def _raw(data, a, end):
    return data[a:end]


# Lists that are read through their words; the last map has no end for some
R_TABLES = {"Ways": (L.MAPS, _raw), "Floors": (L.MAPS - 1, _raw), "Objects": (L.MAPS - 1, _raw), "Masks": (L.MAPS - 1, _raw), "TileChanges": (L.MAPS - 1, _raw),
            "CellChanges": (L.MAPS - 1, _raw), "MovingTiles": (126, _raw), "MovingColours": (126, _raw)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("errors", "mod"))
    ap.add_argument("--build-dir")
    a = ap.parse_args()
    return {"errors": errors, "mod": mod}[a.command](os.path.join(ROOT, a.build_dir or "build/map-" + a.command))


if __name__ == "__main__":
    sys.exit(main())
