"""Checks of the codec of the pages and scenes beyond the round trip.

    python tools/formats/menu/selftest.py errors      edits that must be refused, and some that must not
    python tools/formats/menu/selftest.py screens     draws screens from the files and compares them with the video memory of the running game (a minute, four emulators)
    python tools/formats/menu/selftest.py explanations   every explanation of a thing or spell in small letters, against the running game (a minute)
    python tools/formats/menu/selftest.py play DIR    builds an edited game in the directory below the repository and looks for the edits in the running game (two minutes)

Every edit is made in a copy of the ROM's own tree, below a temporary directory or DIR; assets/ is not touched.
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (os.path.dirname(os.path.dirname(HERE)), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
from snesdis.codec import png           # noqa: E402
import menuscreens as S                 # noqa: E402
import menutree as M                    # noqa: E402
from menufile import MenuError          # noqa: E402

# (file, pattern, new text, what the message must have)
BAD = [
    ("texts.txt", r"^\[05\]$", "[04]", r"text 4 is there twice"),
    ("texts.txt", r"^\[05\]$", "[85]", r"the number of a text is 85, but only 0 to 7F"),
    ("texts.txt", r"^\[05\]\n.*\n", "", r"no text for 05"),
    ("texts.txt", r"^(\[05\]\n).*", r"\1Tab\there", r"have no '\\t'"),
    ("texts.txt", r"^(\[05\]\n).*", r"\1{nothing}", r"no code \{nothing\}"),
    ("texts.txt", r"^\[none\]\n", "[none]\n05 ", r"text 05 has a text and stands in \[none\]"),
    ("texts.txt", r"^(\[05\]\n).*", r"\1Ma{00}p", r"no code \{00\}"),
    ("texts.txt", r"^(\[40\]\n).*", r"\1Ma{06}p", r"no code \{06\}"),
    ("texts.txt", r"^(\[05\]\n).*", r"\1Map{button}", r"only a text that a lesson shows"),
    ("texts.txt", r"^\[05\]$", "[]", r"no '\['"),
    ("names.txt", r"^\[3\]$", "[2]", r"point 2 is there twice"),
    ("names.txt", r"^(\[3\]\n).*", r"\1A{06}B", r"no code \{06\}"),
    ("names.txt", r"^(\[3\]\n).*", r"\1" + "W" * 40, r"there is room for 128"),
    ("names.txt", r"^(\[3\]\n).*", r"\1A\nB", r"a name has one line"),
    ("names.txt", r"^\[8 end of 0\]\n.*", "[8 end of 0]\nElsewhere", r"not the end of the text of point 0"),
    ("names.txt", r"^\[8 end of 0\]", "[8 end of 63]", r"must stand in front"),
    ("names.txt", r"^\[3\]\n.*\n", "", r"no name for the points 3"),
    ("world.txt", r"^at \d+,\d+$", "at 256,1", r"x is 256"),
    ("world.txt", r"^shown \S+$", "shown f7044.7", r"flags f7045\.0 to f7084\.7"),
    ("world.txt", r"^shown \S+$", "shown 12", r"a flag"),
    ("world.txt", r"^left 1 if", "left 9 if", r"point 9 is in area 1, not in area 0"),
    ("world.txt", r"^left 1 if", "left 60 if", r"there is no point 60"),
    ("world.txt", r"^great .*\n", "", r"a point has: at, shown"),
    ("world.txt", r"^great .*\n", "great 1,1\ncolour 3\n", r"not colour"),
    ("world.txt", r"^(area 0 .*) points \d+", r"\1 points 8", r"57 points together, but there are 56"),
    ("world.txt", r"^\[point 1\]", "[point 2]", r"here comes 1"),
    ("world.txt", r"^area 1 ", "area 0 ", r"area 0 is there twice"),
    ("world.txt", r"^area 1  map 1", "area 1  map 7", r"map 7 is the letters"),
    ("world.txt", r"^event \w+", "event 1000", r"only 0 to FFF"),
    ("lessons.txt", r"^    close_window$", "    close_door", r"no command 'close_door'"),
    ("lessons.txt", r"^    press up$", "    press upwards", r"no button 'upwards'"),
    ("lessons.txt", r"^    press up$", "    press", r"press has 1 values, not 0"),
    ("lessons.txt", r"^    end$", "", r"must end with `end`"),
    ("lessons.txt", r"^lesson 1 \w+", "lesson 1 nowhere", r"no label nowhere"),
    ("lessons.txt", r"\Z", "\n[scripts]\nlesson_0:\n    end\n", r"\[scripts\] is there twice"),
    ("lessons.txt", r"^    text \w+", "    text 7F", r"text 7F is in \[none\]"),
    ("lessons.txt", r"^    pause \d+$", "    pause 256", r"a number is 256"),
    ("lessons.txt", r"^    pause \d+$", "    line 9", r"the line of the menu is 9"),
    ("windows.txt", r"^window frame 18,16  size 12x11", "window frame 18,16  size 40x11", r"the width is 40"),
    ("windows.txt", r"^window frame 18,16", "window frame 33,16", r"the column is 33"),
    ("windows.txt", r"^window frame 18,16", "window wall 18,16", r"no map 'wall'"),
    ("windows.txt", r"^window frame 18,16", "window back 18,40", r"row 40 is not in the map back"),
    ("windows.txt", r"^window frame 18,16", "window frame 28,16", r"over the right edge"),
    ("windows.txt", r"^window frame 18,16", "window frame 18,30", r"row 40 is not in the map frame"),
    ("windows.txt", r"^\[MenuWindows\]", "[MenuLabels]", r"MenuLabels is there twice"),
    ("windows.txt", r"^label page 19,22  text 37", "label page 19,22  text 80", r"the text is 80"),
    ("windows.txt", r"^label page 19,22  text 37", "label page 19,22  text 7F", r"text 7F is in \[none\]"),
    ("windows.txt", r"^label page 19,22  text 37", "label page 31,22  text 37", r"there is room for 1"),
    ("windows.txt", r"^(\[MemberRows\].*\n)24 ", r"\g<1>", r"MemberRows has 3 bytes, but the code reads 4"),
    ("windows.txt", r"^\[MemberRows\]", "[MemberLines]", r"no table 'MemberLines'"),
    ("colours.txt", r"#[0-9A-F]{6}", "#12345", r"is not like: #RRGGBB"),
    ("colours.txt", r"#[0-9A-F]{6}", "", r"255 colours, not 256"),
    ("colours.txt", r"^\[world\]", "[menu]", r"no colours 'menu', or twice"),
    ("colours.txt", r"^\[labels\](.*\n)+", "", r"missing: labels"),
    ("course.txt", r"^end [0-9A-F]{4}$", "end 1B00\n2000 coin 1 height 9", r"in the order of their places"),
    ("course.txt", r"^[0-9A-F]{4} coin", "0140 stone", r"PLACE coin\|mushroom"),
    ("course.txt", r"^0,0$|^\d+,\d+$", "64,1", r"the column is 64"),
    ("course.txt", r"^(\[screens 4\]\n)\d+", r"\g<1>16", r"a picture is 16"),
    ("letters.txt", r"^\[menu 41\]", "[menu 40]", r"letter 40 of menu is there twice"),
    ("letters.txt", r"^\[small 41\]", "[tiny 41]", r"is not like: \[menu 41\]"),
    ("letters.txt", r"^width 8$", "width 9", r"the width is 9"),
    ("letters.txt", r"^\.{8}\n", "", r"has its width and 12 lines, not 11"),
    ("letters.txt", r"^\.{8}$", ".......x", r"8 signs out of"),
    ("maps/files.txt", r"^\S{6} ", "", r"a row has 32 cells, not 31"),
    ("maps/files.txt", r"^[0-9A-F]{4}[-hvb][-!] ", "4000-- ", r"is no cell"),
    ("maps/files.txt", r"^[0-9A-F]{4}[-hvb].*\n", "", r"31 rows; 32 are needed"),
    ("objects/last.txt", r"^show 0 4$", "show 31 4", r"there is no pose 31"),
    ("objects/last.txt", r"^show 0 4$", "show 0 0", r"the frames is 0"),
    ("objects/last.txt", r"^show 0 4$", "\n".join(["show 0 4"] * 32), r"a motion has 1 to 31 steps"),
    ("objects/last.txt", r"^pose 1$", "pose 2", r"here comes pose 1"),
    ("objects/last.txt", r"size 8$", "size 32", r"is not like: X,Y tile"),
]
# (file, pattern, new text, the ranges and blocks that change)
GOOD = [
    ("texts.txt", r"^(\[05\]\n).*", r"\1A longer text for the map", {"texts", "text_places"}),
    ("texts.txt", r"^\[none\]\n(\w\w) ", r"[\1]\nA new one\n\n[none]\n", {"texts", "text_places"}),
    ("names.txt", r"^\[8 end of 0\]\n.*", "[8]\nA name of its own", {"place_names", "place_name_places"}),
    ("world.txt", r"^at \d+,\d+$", "at 100,100", {"world_points"}),
    ("lessons.txt", r"^    press up$", "    press up\n    pause 9", {"lesson_scripts", "lesson_places"}),
    ("windows.txt", r"^(label page 19,22  text 37.*)", r"\1\nlabel page 2,2  text 05  colour 1", {"MenuLabels"}),
    ("windows.txt", r"^window frame 18,16 ", "window frame 17,16 ", {"MenuWindows"}),
    ("colours.txt", r"^(\[menu\].*\n)#\w+", r"\1#FF0000", {"MenuScreen006"}),
    ("course.txt", r"^0140 coin (\d+)", r"0100 mushroom 1 height 9\n0140 coin \1", {"MineCart014"}),
    ("maps/files.txt", r"^[0-9A-F]{4}[-hvb][-!] ", "1235b! ", {"MenuScreen026"}),
    ("letters.txt", r"^(\[menu 41\].*\n)width 8\n\.", r"\1width 7\n#", {"menu_widths", "menu_letters"}),
    ("letters.txt", r"^(\[small 41\].*\nwidth 8\n)\.", r"\1o", {"small_letters"}),
    ("objects/last.txt", r"^show 0 4$", "show 0 4\nshow 1 5", {"Picture000"}),
]


def edited(tree, name, pattern, new):
    """The old text of the file, after the first match of the pattern is replaced."""
    path = os.path.join(tree, name)
    with open(path, encoding="utf-8") as f:
        old = f.read()
    text, n = re.subn(pattern, new, old, count=1, flags=re.M)
    if not n:
        raise SystemExit("%s has no %s" % (name, pattern))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return old


def restore(tree, name, old):
    with open(os.path.join(tree, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(old)


def everything(rom, tree):
    return {**M.build(rom, tree), **M.build_blocks(rom, tree)}


def attempt(rom, tree):
    try:
        everything(rom, tree)
        return "no error"
    except MenuError as e:
        return str(e)


def pictures(rom, tree):
    """Edits of a sheet: (what, change of (width, height, pixels, palette), message or the changed blocks)"""
    def two_rows(w, h, p, c):
        at = 8 * 16 * 8 + 8
        p[at], p[at + 1] = 0x11, 0x21
        return w, h, p, c

    def point(w, h, p, c):
        p[0] = p[0] & 0xF0 | (p[0] + 1) & 15
        return w, h, p, c
    cases = (("two rows", two_rows, r"several rows of the palette: 1, 2"), ("smaller", lambda w, h, p, c: (w, h - 8, p[:-8 * w], c), r"points, not 128 x"),
             ("palette", lambda w, h, p, c: (w, h, bytearray(v & 15 for v in p), c[:16]), r"must keep its 256 colours"), ("a point", point, {"MenuScreen025"}))
    path, wrong = S.path_of(tree, "tiles", "files"), 0
    with open(path, "rb") as f:
        old = f.read()
    want = M.packed(rom)
    for what, change, result in cases:
        w, h, p, c, _t = png.read(path)
        w, h, p, c = change(w, h, bytearray(p), c)
        png.write(path, w, h, bytes(p), c)
        if isinstance(result, set):
            out = M.build_blocks(rom, tree)
            ok = {n for n in want if out[n] != want[n]} == result
        else:
            ok = re.search(result, attempt(rom, tree))
        if not ok:
            wrong += 1
            print("WRONG tiles/files.png, %s" % what)
        with open(path, "wb") as f:
            f.write(old)
    return len(cases) - 1, 1, wrong


def errors():
    rom = profile.current().read_rom()
    want = {**M.original(rom), **M.packed(rom)}
    with tempfile.TemporaryDirectory() as tree:
        M.extract(rom, tree)
        refused, taken, wrong = pictures(rom, tree)
        for name, pattern, new, message in BAD:
            old = edited(tree, name, pattern, new)
            got = attempt(rom, tree)
            restore(tree, name, old)
            if not re.search(message, got) or os.path.basename(name) not in got:
                wrong += 1
                print("WRONG %s, %s: %s" % (name, new.split("\n")[-1].strip(), got))
        for name, pattern, new, ranges in GOOD:
            old = edited(tree, name, pattern, new)
            out = everything(rom, tree)
            restore(tree, name, old)
            changed = {n for n in want if out[n] != want[n]}
            if changed != ranges:
                wrong += 1
                print("WRONG %s, %s: changed %s" % (name, new.strip(), sorted(changed)))
    print("menu: %d edits refused, %d accepted, %d wrong" % (len(BAD) + refused, len(GOOD) + taken, wrong))
    return int(wrong > 0)


def main():
    if sys.argv[1:] == ["errors"]:
        return errors()
    import menuplay
    if sys.argv[1:] == ["screens"]:
        return menuplay.screens()
    if sys.argv[1:] == ["explanations"]:
        return menuplay.explanations()
    if len(sys.argv) == 3 and sys.argv[1] == "play":
        return menuplay.play(sys.argv[2])
    if sys.argv[1:2] == ["grab"]:           # the runs of `screens`
        return menuplay.grab(*sys.argv[2:5])
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
