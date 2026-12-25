"""Checks of the codec of the sprites beyond the round trip.

    python tools/formats/sprites/selftest.py errors     edits that must be refused, with the words the message must have
    python tools/formats/sprites/selftest.py longer     larger pictures, poses, colours and effects: read again, everything else is as before

The files come from the ROM into a temporary directory; the asset tree is not touched.
"""
import argparse
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import effecttext as X          # noqa: E402
import posetext as T            # noqa: E402
import spritefiles as F         # noqa: E402
import spritepng                # noqa: E402
from snesdis import profile     # noqa: E402

# file, pattern, what stands there instead (the first place), what the message must say
WRONG = (
    ("sprites.txt", r"pictures +0", "pictures 338", "there are no pictures 338"),
    ("sprites.txt", r"poses +0", "poses 444", "there are no poses 444"),
    ("sprites.txt", r"sprite \$001:.*", "", "no line for number 1"),
    ("sprites.txt", r"sprite \$001:", "sprite $000:", "number 0 is there already"),
    ("sprites.txt", r"colours 0", "colours 8", "not `sprite <number>"),
    ("pictures.txt", r"tiles +\d+", "tiles 1", "is not empty, but the text wants only 1 tiles"),
    ("pictures.txt", r"tiles +\d+", "tiles 2000", "the text wants 2000 tiles, there are"),
    ("pictures.txt", r"tiles +\d+", "tiles 0", "is not empty, but the text wants only 0 tiles"),
    ("pictures.txt", r"pictures   1: .*\n", "", "no line for number 1"),
    ("pictures.txt", r"colours +\d+", "colours 769", "row 769 of the colours is not there"),
    ("colours.txt", r"row   1:", "row   2:", "not `row 1: <15 colours>`"),
    ("colours.txt", r"(row   1: )\w+", r"\1red", "is no colour"),
    ("colours.txt", r"(row   1: )\w+ ", r"\1", "not `row 1: <15 colours>`"),
    ("poses/012.txt", r"blocks 8", "blocks 12", "blocks is 8, 16, 24 or 32"),
    ("poses/012.txt", r"mould 0: grid 3x4", "mould 0: grid 4x4", "3 tiles, not 4"),
    ("poses/012.txt", r"$", "\nmould 21: parts\n    at 0 0: 1 2 3 4 flip-z\n", "is not flip-x, flip-y or flip-xy"),
    ("poses/012.txt", r"$", "\nmould 21: parts\n    copy 0 0: 1 from part 0 of mould 22\n", "which has not so many"),
    ("poses/012.txt", r"sequence 1:", "sequence 2:", "they go up by 1"),
    ("poses/012.txt", r"sequence 1: \S+", "sequence 1: 3", "is no step"),
    ("poses/012.txt", r"sequence 1: \S+", "sequence 1: 3*256", "256 is not between 1 and 255"),
    ("poses/012.txt", r"(mould 0: .*\n.*\d)", r"\1 1", "tiles, not"),
    ("poses/012.txt", r"(mould 0: .*\n.*)\d", r"\g<1>512", "is not between"),
    ("poses/012.txt", r"mould 0: .*", "mould 0: grid 5x3", "is not `grid"),
    ("poses/012.txt", r"$", "\nmould 21: parts\n    at 0 0: . . . .\n", "a part without a tile"),
    ("poses/012.txt", r"$", "\nmould 21: parts\n    at 200 0: 1 . . .\n", "200 is not between -128 and 127"),
    ("poses/012.txt", r"$", "\nmould 21: parts\n    copy 0 0: 3 from part 9 of mould 20\n", "copies 3 parts from part 9 of mould 20, which has not so many"),
    ("poses/012.txt", r"$", "\nwalk\n", "has no place here"),
    ("effects/00.txt", r"map 0:\n +\S+", "map 0:\n 64", "is no number from 0 to 63"),
    ("effects/00.txt", r"sequence 0: ", "sequence 0: 9*4 ", "sequence 0 shows map 9"),
    ("effects/00.txt", r"map 0:\n", "map 0:\n 1\n", "1 cells in the row"),
    ("figures.txt", r"sprite \$000", "sprite $400", "sprite goes from 0 to 1023"),
    ("figures.txt", r"width 3, ", "width 3, width 3, ", "is not one field of"),
    ("made-objects.txt", r"script \$38E", "script $400", "script goes from 0 to 1023"),
    ("picture-settings.txt", r"members 1", "members 4", "members goes from 0 to 3"),
    ("picture-settings.txt", r"$", "\nsetting 200: members 1\n", "not `setting 120:"),
    ("battle-effects.txt", r"colours \d", "colours 7", "row 7 of the colours is not there, the last one of the pictures 0 is 0"),
    ("battle-effects.txt", r"centre +0 +0", "centre 256 0", "a number above 255"),
    ("figures.txt", r"width \d+", "width 16", "width goes from 0 to 15"),
    ("figures.txt", r"width \d+, ", "", "`width` is missing"),
    ("figures.txt", r"figure +3:", "figure 4:", "not `figure 3:"),
    ("made-objects.txt", r"room", "size", "is not one field of"),
    ("battle-effects.txt", r"pictures +\d+", "pictures 64", "there are no pictures 64"),
)


def edit(top, name, pattern, new):
    path = os.path.join(top, name)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    out, n = re.subn(pattern, new, text, count=1) if pattern != "$" else (text + new, 1)
    if n != 1 or out == text:
        raise SystemExit("selftest: %s has nothing like %s" % (name, pattern))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(out)
    return text


def refused(top, want, what):
    try:
        F.build(top)
        said = "nothing"
    except F.FileError as e:
        said = str(e)
    if want in said:
        return 0
    print("%s: the message is `%s`, not `%s`" % (what, said, want))
    return 1


def errors(rom, top):
    bad = 0
    for name, pattern, new, want in WRONG:
        before = edit(top, name, pattern, new)
        bad += refused(top, want, "%s %s" % (name, new.strip()))
        with open(os.path.join(top, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(before)
    path = os.path.join(top, "pictures", "000.png")
    width, rows = spritepng.read(path)
    grey = [(v, v, v) for v in range(17)]
    spritepng.write(path, 120, [r[:120] for r in rows], grey)
    bad += refused(top, "it has to be 128 wide", "a narrow picture")
    spritepng.write(path, 128, [bytes((16,)) + r[1:] for r in rows], grey)
    bad += refused(top, "has a colour above 15", "a 17th colour")
    spritepng.write(path, 128, rows, grey)
    # full banks: the message has to name the ranges
    count = len(F.sets(rom))
    more = os.path.join(top, "pictures", "%03d.png" % count)
    spritepng.write(more, 128, [bytes((1,)) * 128] * 80, grey)
    before = edit(top, "pictures.txt", "$", "pictures %d: tiles 160 colours 0\n" % count)
    bad += refused(top, "the pictures are full", "a set of 5,120 bytes more")
    os.remove(more)
    with open(os.path.join(top, "pictures.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(before)
    shutil.copy(os.path.join(top, "poses", "012.txt"), os.path.join(top, "poses", "444.txt"))
    edit(top, "poses/444.txt", "$", "".join("mould %d: parts\n" % (len(T.read(F.pose_sets(rom)[12]).moulds) + i) + "    at 0 0: 300 300 300 300\n" * 40 for i in range(20)))
    bad += refused(top, "the poses are full", "a set of 8,800 bytes more")
    os.remove(os.path.join(top, "poses", "444.txt"))
    out, _notes = F.build(top)
    bad += sum(out[n] != F.original(rom, n) for n in F.RANGES)
    print("sprites: %d wrong edits: %s" % (len(WRONG) + 4, "%d NOT refused as they should be" % bad if bad else "each refused with its message; without them the files are those of the ROM again"))
    return int(bad > 0)


class Banks:
    """Ranges that a build has given, read like a ROM"""
    def __init__(self, rom, out):
        self.data = bytearray(rom)
        for name, data in out.items():
            a = F.offset(F.RANGES[name][0])
            self.data[a:a + F.RANGES[name][2]] = data + bytes(F.RANGES[name][2] - len(data))
        self.data = bytes(self.data)


def longer(rom, top):
    """A block of 32 tiles more, poses that do not fit into their bank any more, 40 rows of colours, a longer effect and a sprite made of all of it"""
    sets, poses, effects = F.sets(rom), F.pose_sets(rom), F.effects(rom)
    count = sets[5][1]
    path = os.path.join(top, "pictures", "005.png")
    _w, rows = spritepng.read(path)
    rows = rows + [bytes(128)] * 32
    for t in range(count, count + 32):
        for y in range(8):
            line = bytearray(rows[t // 16 * 8 + y])
            line[t % 16 * 8:t % 16 * 8 + 8] = bytes((t % 15 + 1,)) * 8
            rows[t // 16 * 8 + y] = bytes(line)
    spritepng.write(path, 128, rows, [(v, v, v) for v in range(17)])
    edit(top, "pictures.txt", r"pictures +5: tiles +%d" % count, "pictures 5: tiles %d" % (count + 32))
    old = T.read(poses[3])
    n = len(old.moulds)
    edit(top, "poses/003.txt", "$", "mould %d: parts\n" % n + "    at -8 -16: 1 2 3 4 flip-x\n" * 100 + "mould %d: parts\n    copy 4 5: 15 from part 2 of mould %d\n" % (n + 1, n))
    edit(top, "colours.txt", "$", "".join("row %d: %s\n" % (769 + i, " ".join(["F80840"] * 15)) for i in range(40)))
    edit(top, "sprites.txt", r"sprite \$3FF:.*", "sprite $3FF: pictures 5 colours 0 poses 3")
    e = X.read(effects[2])
    edit(top, "effects/02.txt", "$", "\nmap %d:\n" % len(e.maps) + (" ".join("%d" % (i % 60) for i in range(e.size[0])) + "\n") * e.size[1])
    out, _notes = F.build(top)
    new = Banks(rom, out).data
    bad = []
    now, sprites = F.sets(new), F.sprites(F.original(new, "Sprites"))
    tiles = lambda r, s: r[F.offset(s[0]):F.offset(s[0]) + 32 * s[1]]
    for i, (a, b) in enumerate(zip(sets, now)):
        same = tiles(rom, a) == tiles(new, (b[0], a[1], 0)) and a[2] == b[2]
        if not same or i == 5 and tiles(new, (b[0] + 32 * count, 32, 0)) == bytes(1024):
            bad.append("pictures %d" % i)
    for i, (a, b) in enumerate(zip(poses, F.pose_sets(new))):
        if i != 3 and a != b:
            bad.append("poses %d" % i)
    back = T.read(F.pose_sets(new)[3])
    if len(back.moulds) != n + 2 or len(T.squares(back, n + 1)) != 15 or T.squares(back, n + 1)[0][:3] != (-4, -11, [1, 2, 3, 4]):
        bad.append("the new moulds")
    if F.colour_rows(out["SpriteColours"])[:769] != F.colour_rows(F.original(rom, "SpriteColours")) or len(out["SpriteColours"]) != 809 * F.ROW:
        bad.append("colours")
    for i, (a, b) in enumerate(zip(effects, F.effects(new))):
        if i != 2 and a != b or i == 2 and X.read(b).maps[:-1] != e.maps:
            bad.append("effect %d" % i)
    if (sprites[0x3FF].pictures, sprites[0x3FF].poses) != (5, 3):
        bad.append("the changed sprite")
    moved = sum(a[0] != b[0] for a, b in zip(sets, now))
    print("sprites: longer files, %d sets of pictures at another place: %s" % (moved, "WRONG: " + ", ".join(bad[:8]) if bad else "read again, all others are as before"))
    return int(bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("errors", "longer"))
    a = ap.parse_args()
    rom = profile.current().read_rom()
    with tempfile.TemporaryDirectory() as top:
        F.extract(rom, top)
        return {"errors": errors, "longer": longer}[a.command](rom, top)


if __name__ == "__main__":
    sys.exit(main())
