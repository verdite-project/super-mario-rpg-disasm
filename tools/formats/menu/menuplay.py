"""The files of this codec against the running game (selftest.py screens, explanations, play).

`screens`: each page and scene of SCREENS runs in the emulator; at one frame the video memory is kept. Then the same screen is drawn here, from nothing but the files:
the pictures of the tiles, the maps, the colours, and the windows and labels of windows.txt with the words of texts.txt. Every word that the files say must stand
in the video memory at its place, and each map is drawn twice, once with the tiles, cells and colours of the files, once with those of the console, and the points compared.
The letters of the pages, and one explanation in small letters, are drawn as the game does it, with the edge. `explanations` does this for all of them.
What is not from these files is left out: names, numbers, sprites.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import menufile                          # noqa: F401  (it finds the others)
import menuletters as L
import menuscreens as S
import menutext as T
import menutree as M
from menufile import u16
from snesdis import profile
from snesdis.codec import png, tiles

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = profile.current().root
STATE = "build/states/base/party.mss"


# ---------------------------------------------------------------------------------- what stands where: (screen, action, frame, [items], buttons from frame 150 on)
# tiles name word [first byte, bytes] | map name word [added, rows, first row] | colours name first-byte first-colour colours | windows TABLE | labels TABLE | film map word bytes | mode7 map tiles
# letters word | explanation shop word: that of the first thing the shop sells
MENU = [("tiles", "menu_windows", 0x3000, 0, 0x1400), ("tiles", "menu_back", 0x4000), ("tiles", "menu_frame", 0x5E00), ("tiles", "menu_cursors", 0x6400), ("map", "menu_back", 0x0800),
        ("colours", "menu", 0, 0x80, 16), ("letters", "menu", 0x1000)]
FILES = [("tiles", "files", 0x3000), *MENU[1:], ("map", "files", 0), ("tiles", "files_sound", 0x6800), ("colours", "files", 0x20, 0x10, 64), ("colours", "files_back", 0, 0x50, 16),
         ("colours", "menu", 0xC0, 0x60, 32)]
STAR = [("tiles", "star_show", 0x1000, 0, 0xA00), ("tiles", "star_show_back", 0x2000, 0, 0x1400), ("tiles", "star_show_light", 0x3000, 0, 0x300), ("map", "star_show", 0),
        ("map", "star_show_back", 0x400), ("map", "star_show_light", 0xC00)]
OPENING = [("tiles", "opening_letters", 0x5000), ("tiles", "opening_land", 0x3000, 0, 0x2C00), ("map", "opening_land", 0x2800), ("map", "opening_sky", 0x1800),
           ("colours", "opening_craft", 2, 1, 31), ("colours", "opening", 0x40, 0x20, 80)]
PAGE = MENU + [("colours", "menu", 0x20, 0x10, 64), ("colours", "menu_back", 0, 0x50, 16)]
SHOP = MENU + [("colours", "menu", 0x20, 0x10, 64), ("colours", "shop_back", 0, 0x50, 16)]
BAG = ["60", "61", "41", "5B"]
SCREENS = [
    ("menu", {"menu": 1}, 300, PAGE + [("labels", "MenuLabels"), ("windows", "MenuWindows")]),
    ("shop", {"shop": "00"}, 300, SHOP + [("labels", "ShopCounterLabels"), ("windows", "ShopCounterWindows")]),
    ("frog_shop", {"shop": "03"}, 300, SHOP + [("labels", "FrogGoodsLabels"), ("windows", "FrogGoodsWindows")]),
    ("things", {"menu": 1}, 320, PAGE + [("windows", "ItemsWindows")], "A"),
    ("status", {"menu": 1}, 320, PAGE + [("labels", "StatusLabels")], "Down A"),
    ("status2", {"menu": 1}, 420, PAGE + [("labels", "StatusLabels")], "Down A - - - Down"),
    ("spells", {"menu": 1}, 420, PAGE + [("windows", "SpellsWindows"), ("labels", "SpellsLabels")], "Down Down A - - - - A - - Down"),
    ("equipment", {"menu": 1}, 320, PAGE + [("windows", "EquipWindow")], "Down Down Down A"),
    ("story_things", {"menu": 1}, 320, PAGE + [("windows", "KeyItemsWindows")], "Down Down Down Down A"),
    ("goods", {"bag": BAG, "shop": "00"}, 420, SHOP + [("windows", "GoodsWindows"), ("labels", "GoodsLabels"), ("explanation", 0, 0x5F00)], "A"),
    ("sell_things", {"bag": BAG, "shop": "00"}, 420, SHOP + [("windows", "SellItemsWindows"), ("labels", "SellItemsLabels")], "Down A"),
    ("sell_wear", {"bag": BAG, "shop": "00"}, 420, SHOP + [("windows", "SellWearWindows"), ("labels", "SellWearLabels")], "Down Down A"),
    ("saving", {"menu": 4}, 300, FILES),
    ("files", {"script": "4F00"}, 400, FILES),
    ("star_hill", {"script": "4E0808"}, 800, [("tiles", "star_hill", 0x4000), ("map", "star_hill", 0x800), ("colours", "star_hill", 0, 0x50, 16)]),
    ("world", {"flags": ["70650", "706D1", "70651"], "world": "08"}, 400, [("mode7", "world_area", "world"), ("map", "map_letters", 0x5400, 0, 28), ("tiles", "menu_windows", 0x4000, 0, 0x1500), ("tiles", "world_clouds", 0x6000, 0, 0x1800),
                                     ("tiles", "world_places", 0x7200), ("colours", "world", 0, 0, 112), ("colours", "world_places", 0, 0x80, 32), ("colours", "world_clouds", 0, 0xB0, 32), ("colours", "menu", 0xE0, 0x70, 16)]),
    ("flight", {"script": "4F10"}, 300, [("tiles", "menu_back", 0x1000), ("tiles", "world", 0x2000), ("tiles", "flight", 0x6200, 0, 0xD00), ("map", "flight_clouds", 0x7800, 0xC00),
                                         ("colours", "world", 0, 0, 112), ("colours", "flight", 0, 0xB0, 32), ("colours", "flight_clouds", 0, 0x70, 16)]),
    ("cart", {"script": "4F09"}, 400, [("tiles", "cart", 0x4000), ("map", "cart_back", 0x5800), ("tiles", "cart_things", 0x6400, 0, 0x700), ("colours", "cart", 0x40, 0x20, 96),
                                       ("colours", "cart_things", 0, 0x90, 32)]),
    ("star_show", {"script": "4E0D03"}, 100, STAR + [("colours", "star_show", 0, 0, 16), ("colours", "star_show", 0x40, 0x20, 96), ("colours", "star_glitter", 0xC0, 0x10, 16)]),
    ("last_picture", {"script": "4E0D06"}, 600, [("tiles", "last_picture", 0x2000), ("map", "last_front", 0), ("map", "last_back", 0x400, 0, 24), ("film", "last_waves", 0, 0x200), ("tiles", "last_objects", 0x6000, 0, 0x2C00),
                                                  ("colours", "last_picture", 0x20, 0x10, 112), ("colours", "last_objects", 0, 0x80, 64)]),
    ("fall", {"script": "4E0F00"}, 200, [("mode7", "fall", "fall"), ("colours", "fall", 0, 0, 112)]),
    ("picture", {"script": "FD660A02"}, 200, [("tiles", "intro_picture", 0x2000, 0, 0x9A0), ("map", "intro_picture", 0x960, 0, 3, 6), ("colours", "title", 0x82, 1, 3)]),
    ("rain", None, 445, [("tiles", "opening_letters", 0x5000), ("map", "opening_rain", 0x5C00, 0x1100)]),
    ("opening", {"script": "4F0E"}, 80, OPENING + [("tiles", "opening_objects_1", 0x6000, 0, 0x2C00)]),
    ("logos", None, 100, [("tiles", "logos", 0x1A0, 0x1D00, 0x480), ("map", "logos", 0x4B00, 0x1A)]),
    ("title", "Start", 1000, [("tiles", "title", 0), ("tiles", "title_end", 0x27F0), ("tiles", "title_objects", 0x6000, 0x1800, 0x3400), ("map", "title_front", 0x4800), ("map", "title_back", 0x5000),
                               ("map", "title_letters", 0x4B40, 0x27F, 9), ("map", "title_letters", 0x55C0, 0x27F, 2, 9),
                               ("colours", "title", 0x88, 0, 16), ("colours", "title", 0xC8, 0x20, 112), ("colours", "title", 0x1A8, 0x90, 32)]),
]


def grab(rom, out, want):
    """Play one screen and keep video memory, colours and work RAM of the frames"""
    from snesdis.emu import mesen
    from snesdis.emu.game import GAME
    os.makedirs(out, exist_ok=True)
    GAME.use_rom(rom, None)
    for name, action, last, _items, *buttons in SCREENS:
        if name != want:
            continue
        m = mesen.Mesen(os.path.join(out, "home_" + name))
        m.load(rom)
        job = isinstance(action, dict)
        keys, first = ("".join(buttons).split(), 150) if job else ([action] if action else [], 700)
        if job:
            m.load_state(os.path.join(ROOT, STATE))
            m.run(lambda m, f: m.set_input([]), 5)
            GAME.start(m, GAME.compile_action(action))

        def frame(m, f):
            if job:
                GAME.advance(m, m.ram())
            at, on = divmod(f - first, 14)
            m.set_input([keys[at]] if 0 <= at < len(keys) and on < 4 and keys[at] != "-" else [])
        m.run(frame, last)
        for kind, what in ((mesen.MEM_VRAM, "vram"), (mesen.MEM_CGRAM, "cgram"), (mesen.MEM_OAM, "oam")):
            with open(os.path.join(out, "%s.%s" % (name, what)), "wb") as f:
                f.write(bytes(m.mem(kind)))
        m.close()
    return 0


# ---------------------------------------------------------------------------------- the screens from the files

class Files:
    """The tree read back: parts (menuscreens.cut), texts and the lists of windows.txt"""

    def __init__(self, rom, tree):
        self.rom, self.cuts, self.lists = rom, M.parts(rom, tree), M.build(rom, tree)

    def text(self, number):
        at = u16(self.lists["text_places"], 2 * number)
        return self.lists["texts"][at:self.lists["texts"].index(0, at)]


SHOPS, TEXTS, SPELL_TEXTS = 0x3A44DF, 0x3A001A, 0x3A0018        # the goods of the shops; the words that lead to the lists of the explanations of things and of spells


def thing_text(rom, number):
    """The explanation of a thing, without its end"""
    at = 0x3A0000 + u16(rom, 0x3A0000 + u16(rom, TEXTS) + 2 * number)
    return rom[at:rom.index(0, at)]


def explanations():
    """Every explanation of a thing or a spell, written by the game in the list of a shop, against the small letters of letters.txt"""
    from snesdis.emu import mesen
    from snesdis.emu.game import GAME
    path, home = os.path.join(ROOT, "baserom.sfc"), os.path.join(ROOT, "build", "menu-explanations")
    os.makedirs(home, exist_ok=True)
    rom = profile.current().read_rom()
    lists, count, wrong = M.original(rom), 0, 0
    GAME.use_rom(path, None)
    m = mesen.Mesen(home)
    m.load(path)
    m.load_state(os.path.join(ROOT, STATE))
    m.run(lambda m, f: m.set_input([]), 5)
    GAME.start(m, GAME.compile_action({"bag": BAG, "shop": "00"}))

    def frame(m, f):
        GAME.advance(m, m.ram())
        m.set_input(["A"] if 150 <= f < 154 else [])

    def put(address, data):
        for i, v in enumerate(data):
            m.write(address + i, v)
    m.run(frame, 420)
    letters, size = 0x7EF000, 2 * 6 * 13 * 8                       # infoLetters; the tiles from word 5F00 on show it
    for what, pointer, number in (("thing", TEXTS, 256), ("spell", SPELL_TEXTS, 27)):
        for n in range(number):
            at = 0x3A0000 + u16(rom, 0x3A0000 + u16(rom, pointer) + 2 * n)
            text = rom[at:rom.index(0, at)]
            want = b"".join(v.to_bytes(2, "little") for v in L.explanation(lists, text))
            put(0x7E0950, [0])                                      # infoRuns
            put(letters, bytes(size))
            for i in range(size):
                m.write(2 * 0x5F00 + i, 0, mesen.MEM_VRAM)
            put(0x7E0957, [0, 0, 0])                                # infoPixel, infoRow
            put(0x7E0951, [0, at & 0xFF, at >> 8 & 0xFF, 0xFA])     # infoPause, infoPlace
            put(0x7E0950, [1])
            m.run(lambda m, f: None, len(text) + 8)
            count += 1
            if m.read(0x7E0950) or bytes(m.read_range(letters, size)) != want or bytes(m.mem(mesen.MEM_VRAM))[2 * 0x5F00:2 * 0x5F00 + size] != want:
                wrong += 1
                print("%s %02X: the game writes it in another way" % (what, n))
    m.close()
    print("menu: %d explanations compared with the running game, %d wrong" % (count, wrong))
    return int(wrong > 0)


def cells_of(files, kind, name, frame):
    """{word of video memory: value} of the windows or labels of a table, as Windows_Draw and Labels_Draw write them"""
    data, out = files.lists[name], {}

    def put(address, value):
        for top, word in ((0x5800, 0xC00), (0x5000, 0x800), (0x4000, 0)):
            if address >= top:
                out[word + (address - top) // 2] = value
                return
    if kind == "labels":
        for i in range(data[0]):
            place, row, text = u16(data, 1 + 4 * i), data[3 + 4 * i], data[4 + 4 * i]
            for x, c in enumerate(files.text(text)):
                for low in (0, 1):
                    put(place + 2 * x + 64 * low, (0x20 | row << 2) << 8 | 2 * (c - 0x20) + low)
        return out
    for i in range(data[0]):
        at, w, h = u16(data, 1 + 4 * i), data[3 + 4 * i], data[4 + 4 * i]
        for edge, step, length in ((0, 2, w), (4, 64, h), (8, -2, w), (12, -64, h)):
            for n in range(length - 1):
                put(at, 0x0D00 | frame[edge + (0 if n == 0 else 1 if n == 1 else 3 if n == length - 2 else 2)])
                at += step
    return out


def draw(vram, word, rows, tiles_at, bpp):
    """The map at the word as numbers of colours, 32 cells wide"""
    step, out = 4 * bpp, bytearray(256 * 8 * rows)
    kept = {}
    for i in range(32 * rows):
        v = u16(vram, 2 * (word + i))
        key = v & 0xDFFF
        if key not in kept:
            at = 2 * tiles_at + 2 * step * (v & 0x3FF)
            points = tiles.decode_tile(str(bpp), vram, at) if at + 2 * step <= len(vram) else bytes(64)
            kept[key] = [points[8 * (y ^ (7 if v >> 15 else 0)) + (x ^ (7 if v >> 14 & 1 else 0))] for y in range(8) for x in range(8)]
        base = (v >> 10 & 7) << bpp
        for y in range(8):
            for x in range(8):
                p = kept[key][8 * y + x]
                out[(i // 32 * 8 + y) * 256 + i % 32 * 8 + x] = base + p if p else 0
    return bytes(out)


# the maps that are drawn: screen -> (word of the map, rows, word of the tiles, bits for a point)
DRAWN = {"menu": (0x800, 28, 0x3000, 4), "shop": (0x800, 28, 0x3000, 4), "frog_shop": (0x800, 28, 0x3000, 4), "saving": (0, 28, 0x1000, 4), "files": (0, 28, 0x1000, 4), "star_hill": (0x800, 28, 0x3000, 4),
         "world": (0x5400, 28, 0x4000, 4), "flight": (0x7800, 32, 0x1000, 4), "cart": (0x5800, 32, 0x4000, 4), "star_show": (0x400, 28, 0x2000, 4), "last_picture": (0x400, 24, 0x2000, 4),
         "opening": (0x2800, 32, 0x3000, 4), "title": (0x5000, 32, 0, 4), "picture": (0x960, 3, 0x2000, 2)}


def expected(files, items, frame, have):
    """-> ({word: value} of the video memory, {number: value} of the colours, [(what, words)]) as the files say it"""
    vram, cgram, parts = {}, {}, []
    for kind, name, *more in items:
        new, where = {}, vram
        if kind == "tiles":
            word, first, size = (more + [0, None][len(more) - 1:])[:3]
            data = files.cuts["tiles", name]
            data = data[first:first + size] if size else data[first:]
            new = {word + i // 2: u16(data, i) for i in range(0, len(data), 2)}
        elif kind == "map":
            word, added, rows, first = (more + [0, None, 0][len(more) - 1:])[:4]
            data = files.cuts["maps", name][64 * first:64 * (first + rows) if rows else None]
            cells = [u16(data, i) for i in range(0, len(data), 2)]             # an empty cell stays empty; the number of the tile has ten bits
            new = {word + i: v and (v + added & 0x3FF | (v & 0xFC00) + (added & 0xFC00)) for i, v in enumerate(cells)}
        elif kind == "film":                            # a picture of a film: the one that is on
            word, size = more
            data = files.cuts["maps", name]
            films = [{word + i // 2: u16(data, at + i) for i in range(0, size, 2)} for at in range(0, len(data), size)]
            new = min(films, key=lambda one: sum(u16(have, 2 * a) != v for a, v in one.items()))
        elif kind == "colours":
            first, number, count = more
            data, where = files.cuts["colours", name], cgram
            new = {number + i: u16(data, first + 2 * i) for i in range(count)}
        elif kind == "letters":
            new = dict(enumerate(L.page_tiles(files.lists), more[0]))
        elif kind == "explanation":
            new = dict(enumerate(L.explanation(files.lists, thing_text(files.rom, files.rom[SHOPS + 16 * name + 1])), more[0]))
        elif kind in ("windows", "labels"):
            new = cells_of(files, kind, name, frame)
        where.update(new)
        parts.append(("%s %s" % (kind, name), where is vram, new))
    return vram, cgram, parts


def mode7(files, name, vram):
    """The words of a map for mode 7: the page gives each tile with its row of colours a number as it comes up. -> (cells, wrong cells)"""
    if name == "world":
        maps = ["world_area_%d" % i for i in range(7)]
        sheet = files.cuts["tiles", "world"]
        views = [[u16(files.cuts["maps", m], i) for i in range(0, 0x800, 2)] for m in maps]
    else:
        sheet, rows = files.cuts["tiles", "fall"], files.cuts["maps", "fall_rows"]
        views = [[u16(files.cuts["maps", "fall"], i) for i in range(0, 0x800, 2)]]
        views = [[v & 0x3FF | rows[v & 0x3FF] << 10 for v in views[0]]]
    best = None
    for view in views:
        wrong = 0
        for i, v in enumerate(view):
            number = vram[2 * (i // 32 * 128 + i % 32)]
            points = tiles.decode_tile("4", sheet, 32 * (v & 0x3FF))
            want = bytes((p | (v >> 10 & 7) << 4) if p else 0 for p in points)
            got = vram[128 * number + 1:128 * number + 128:2]
            got = bytes(p if p & 15 else 0 for p in got)
            wrong += got != want
        best = min(wrong, best) if best is not None else wrong
    return len(views[0]), best


def grab_all(rom, out):
    """All screens, four at a time; a process can have one emulator only"""
    with ThreadPoolExecutor(4) as pool:
        if any(pool.map(lambda s: subprocess.run([sys.executable, os.path.join(HERE, "selftest.py"), "grab", rom, out, s[0]], cwd=ROOT).returncode, SCREENS)):
            raise SystemExit("menu: a run failed")


def screens():
    rom = profile.current().read_rom()
    out = os.path.join(ROOT, "build", "menu-screens")
    shutil.rmtree(out, ignore_errors=True)
    tree = os.path.join(out, "tree")
    M.extract(rom, tree)
    grab_all(os.path.join(ROOT, "baserom.sfc"), out)
    return compare(rom, tree, out)


def compare(rom, tree, out):
    """The video memory of all screens in `out` against the files of the tree"""
    files, frame = Files(rom, tree), rom[0x36EFA:0x36F0A]
    bad = total = 0
    for name, _action, _frame, items, *_buttons in SCREENS:
        vram, cgram = (menufile.read(os.path.join(out, "%s.%s" % (name, k))) for k in ("vram", "cgram"))
        words, colours, parts = expected(files, [i for i in items if i[0] != "mode7"], frame, vram)
        say = []
        for what, in_vram, new in parts:
            full, have = (words, vram) if in_vram else (colours, cgram)
            mine = {a: v for a, v in new.items() if full[a] == v}           # a later item may lie over an earlier one
            wrong = [a for a, v in mine.items() if u16(have, 2 * a) != v]
            total += len(mine)
            bad += len(wrong)
            if wrong:
                say.append("%s: %d of %d words differ: %s" % (what, len(wrong), len(mine), " ".join("%04X" % a for a in sorted(wrong)[:200:len(wrong) // 12 + 1])))
        for i in items:
            if i[0] == "mode7":
                count, wrong = mode7(files, i[2], vram)
                total += count
                bad += wrong
                if wrong:
                    say.append("%s in mode 7: %d of %d places differ" % (i[1], wrong, count))
        points = ""
        if name in DRAWN:
            word, rows, tile_word, bpp = DRAWN[name]
            mine = bytearray(0x10000)
            for a, v in words.items():
                mine[2 * a:2 * a + 2] = v.to_bytes(2, "little")
            mine, theirs = draw(mine, word, rows, tile_word, bpp), draw(vram, word, rows, tile_word, bpp)
            unknown = sum(p not in colours and p > 0 for p in mine)         # a colour that the program mixes
            different = sum(p != q or p in colours and colours[p] != u16(cgram, 2 * q) for p, q in zip(mine, theirs))
            points = "; map at %04X drawn, %d of %d points differ%s" % (word, different, len(mine), " (%d have a colour that the program mixes)" % unknown if unknown else "")
            bad += different
            png.write(os.path.join(out, name + "-files.png"), 256, 8 * rows, bytes(mine), [S.rgb(colours.get(n, 0) if n else 0) for n in range(256)])
            png.write(os.path.join(out, name + "-game.png"), 256, 8 * rows, bytes(theirs), [S.rgb(u16(cgram, 2 * n) if n else 0) for n in range(256)])
        print("%-13s %6d words%s%s" % (name, len(words) + len(colours), points, "".join("\n    " + x for x in say)))
    print("menu: %d screens, %d words of the files compared with the running game, %d wrong" % (len(SCREENS), total, bad))
    return int(bad > 0)


# ---------------------------------------------------------------------------------- an edited game

# (file, pattern, new text): longer texts, moved labels, windows and cursors, a moved point of the world map with a longer name, a colour, a cell of a map
HAND, POINT = (72, 60), ((80, 92), (104, 110))
EDITS = [
    ("texts.txt", r"^(\[4C\]\n).*", r"\1Buy a thing"),
    ("windows.txt", r"^label page 3,32 ", "label page 5,32 "),
    ("windows.txt", r"^window frame 18,16  size 12x11", "window frame 17,17  size 13x10"),
    ("windows.txt", r"^(\[MemberRows\].*\n24) %d" % HAND[0], r"\1 %d" % HAND[1]),
    ("world.txt", r"^(\[point 8\].*\nat )%d,%d" % POINT[0], r"\g<1>%d,%d" % POINT[1]),
    ("names.txt", r"^\[8 end of 0\].*\n.*", "[8]\nThe way of the castle"),
    ("colours.txt", r"^(\[menu_back\].*\n(?:\S+ ){3})\S+", r"\1#F80000"),
    ("maps/star_hill.txt", r"^(;.*\n)[0-9A-F]{4}", r"\g<1>1235"),
    ("letters.txt", r"^(\[menu 65\].*\nwidth )(\d)\n\.{8}", r"\g<1>7\n######.."),
    ("letters.txt", r"^(\[small 65\].*\nwidth )(\d)\n\.{8}", r"\g<1>8\n######.."),
]


def sprites(path):
    """[(x, y, tile, attribute)] of the 128 sprites that are in the picture"""
    d = menufile.read(path)
    out = []
    for n in range(128):
        x, y, tile, attr = d[4 * n:4 * n + 4]
        if d[512 + n // 4] >> 2 * (n % 4) & 1 == 0 and y < 224:
            out.append((x, y, tile, attr))
    return out


def moved(out, old, screen, dx, dy):
    """Sprites that stand in the edited game at another place, by just so much, and those of them that do not"""
    a, b = sprites(os.path.join(old, screen + ".oam")), sprites(os.path.join(out, screen + ".oam"))
    gone = [s for s in a if s not in b]
    return sum((x + dx, y + dy, t, c) in b for x, y, t, c in gone), len(gone)


def play(build):
    """Build an edited game and look at the same screens: they must be as the edited files say, and other than those of the original"""
    from selftest import edited
    rom, top = profile.current().read_rom(), os.path.join(ROOT, build)
    shutil.rmtree(top, ignore_errors=True)
    tree, new, old = (os.path.join(top, n) for n in ("tree", "new", "old"))
    shutil.copytree(os.path.join(ROOT, "assets"), tree)
    shutil.rmtree(os.path.join(tree, "menu"))
    M.extract(rom, os.path.join(tree, "menu"))
    for name, pattern, text in EDITS:
        edited(os.path.join(tree, "menu"), name, pattern, text)
    r = subprocess.run([sys.executable, "tools/build.py", "--build-dir", build, "--mod", "--assets", tree], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    print("\n".join(x for x in r.stdout.splitlines() if x.startswith("MOD BUILD")))
    if r.returncode:
        raise SystemExit(r.stdout[-3000:])
    for rom_file, out in ((os.path.join(top, profile.current().name + ".sfc"), new), (os.path.join(ROOT, "baserom.sfc"), old)):
        os.makedirs(out)
        grab_all(rom_file, out)
    print("the edited game against the edited files:")
    wrong = compare(rom, os.path.join(tree, "menu"), new)
    print("the original against the edited files (the edits must be seen):")
    unseen = not compare(rom, os.path.join(tree, "menu"), old)
    for what, screen, dx, dy in (("the hand at the second member", "status2", 0, HAND[1] - HAND[0]), ("the point of the world map", "world", POINT[1][0] - POINT[0][0], POINT[1][1] - POINT[0][1])):
        hit, gone = moved(new, old, screen, dx, dy)
        print("%s: %d of %d sprites that left their place stand %+d,%+d from it" % (what, hit, gone, dx, dy))
        unseen |= not hit
    return int(bool(wrong or unseen))
