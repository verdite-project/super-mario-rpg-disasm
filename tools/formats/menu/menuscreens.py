"""Tiles, tile maps, colours and the pictures of objects of the pages and scenes: bytes <-> files (docs/formats/menu.md)."""
import os
import re

from menufile import Lines, MenuError, signed, u16, word
from snesdis.codec import png, tiles

GREY = [(v * 17, v * 17, v * 17) for v in range(16)]
FLIPS = "-hvb"

# ------------------------------------------------------------------------------------------------ what is in which block

# colours: name -> (block or range, offset, bytes, what)
COLOURS = {
    "menu": ("MenuScreen006", 0, 512, "the pages: 7 rows for the maps, then rows for the sprites"),
    "world": ("MenuScreen019", 0, 256, "the world map"), "world_clouds": ("MenuScreen020", 0, 64, "sprites of the world map: sky and clouds"),
    "world_places": ("MenuScreen021", 0, 64, "sprites of the world map: the marks of the points"),
    "files_back": ("MenuScreen022", 0, 32, "the pattern behind the pages: files and saving"), "shop_back": ("MenuScreen023", 0, 32, "the same: shops"),
    "menu_back": ("MenuScreen024", 0, 32, "the same: menu"), "files": ("MenuScreen027", 0, 512, "files"), "star_hill": ("MenuScreen031", 0, 32, "the page with the star pieces"),
    "flight_clouds": ("MenuScreen035", 0, 32, "clouds of the flight"), "flight": ("MenuScreen037", 0, 64, "sprites of the flight; the first row is that of the sprites of the kernel"),
    "star_show": ("StarScreen006", 0, 256, "the great star"), "star_glitter": ("StarScreen007", 0, 256, "its glitter, a row for each step"),
    "fall": ("StarScreen011", 0, 256, "the falling figures"),
    "opening_craft": ("TitleScreen002", 0, 64, "the opening: the letters of the maps with four colours"), "opening": ("TitleScreen007", 0, 512, "the opening, first picture"),
    "opening_storm": ("TitleScreen008", 0, 512, "the opening, second picture"), "opening_help": ("TitleScreen012", 0, 96, "the opening: the picture that turns"),
    "opening_objects": ("TitleScreen016", 0, 160, "sprites of the opening"),
    "cart": ("MineCart002", 0, 256, "the mine cart, parts 1 and 3"), "cart_things": ("MineCart008", 0, 64, "its sprites"), "cart_side": ("MineCart012", 0, 256, "parts 2 and 4"),
    "last_objects": ("Picture002", 0, 256, "sprites of the last picture"), "last_picture": ("Picture007", 0, 256, "the last picture"),
    "arcade": ("Picture009", 0, 192, "sprites of the game machine"), "arcade_1": ("Picture014", 0, 128, "its first picture"), "arcade_2": ("Picture015", 0, 128, "its second picture"),
    "title": ("title_colours", 0, 584, "logos, picture and title"), "battle_numbers": ("battle_colours", 0, 64, "the letters and numbers of the battle"),
    "labels": ("label_colours", 0, 32, "four for the letters of great map, files and mine cart (those of the other pages are the first row of all maps); then three for each of the first four pictures of the arrow for the button"),
}


class Sheet:
    """Tiles as a picture. `cgram`: (colours, first byte, first colour, bytes); `maps`: (map, first number of the sheet there, row that is added);
    `boxes`: (row, first column, first line, last column, last line) of the tiles that sprites show in another row than `row`; `group`: tiles beside and below each other"""

    def __init__(self, block, bpp, cgram=(), maps=(), row=0, offset=0, size=None, rows=None, what="", cols=16, boxes=(), group=(1, 1)):
        self.block, self.bpp, self.cgram, self.maps, self.row, self.offset, self.size, self.rows, self.what, self.cols = block, bpp, cgram, maps, row, offset, size, rows, what, cols
        self.boxes, self.group = boxes, group

    def cell(self, tile):
        """Column and line of a tile"""
        w, h = self.group
        n, i = divmod(tile, w * h)
        line, column = divmod(n, self.cols // w)
        return column * w + i % w, line * h + i // w

    def lines(self, count):
        w, h = self.group
        return -(-count // (self.cols * h)) * h


MENU = [("menu", 0x20, 0x10, 0xE0), ("menu", 0, 0x80, 0x40), ("menu", 0x100, 0xA0, 0x20), ("menu_back", 0, 0x50, 0x20), ("flight", 0, 0xC0, 0x20)]
FILES = [("files", 0x20, 0x10, 0x80), ("files", 0x1C0, 0xB0, 0x40), ("files_back", 0, 0x50, 0x20)]
WORLD = [("world", 0, 0, 0xE0), ("menu", 0xE0, 0x70, 0x20), ("world_places", 0, 0x80, 0x40), ("world_clouds", 0, 0xB0, 0x40)]
FLIGHT = [("world", 0, 0, 0xE0), ("flight_clouds", 0, 0x70, 0x20), ("world_places", 0, 0x80, 0x40), ("flight", 0, 0xB0, 0x40)]
SHOW = [("star_show", 0, 0, 0x100)]
OPENING = [("opening", 0, 0, 0x200), ("opening_craft", 0, 0, 0x40), ("opening_objects", 0, 0x80, 0xA0), ("opening_help", 0, 0x50, 0x60)]
OPENING1 = [("opening", 0, 0, 0x200), ("opening_craft", 0, 0, 0x40)]
CART, SIDE = [("cart", 0x40, 0x20, 0xC0), ("cart_things", 0, 0x90, 0x40), ("flight", 0, 0xC0, 0x20)], [("cart_side", 0, 0, 0x100)]
LAST = [("last_picture", 0, 0, 0x100), ("last_objects", 0, 0x80, 0x100)]
ARCADE1, ARCADE2 = ([("arcade_%d" % n, 0, 0x40, 0x80), ("arcade", 0, 0x80, 0xC0)] for n in (1, 2))
LOGOS = [("title", 0, 0, 0x20), ("title", 0x20, 0x10, 0x20), ("title", 0x60, 0x30, 0x20)]
TITLE = [("title", 0x88, 0, 0x120), ("title", 0x1A8, 0x90, 0x40), ("title", 0x1A8, 0xC0, 0x80)]

SHEETS = {
    "menu_windows": Sheet("MenuScreen000", 4, WORLD, [("map_letters", 0, 0)], 7, what="the head of the world map and the frame for the names"),
    "menu_back": Sheet("MenuScreen001", 4, MENU, [("menu_back", 0x100, 0)], 5, what="the pattern behind the pages; the clouds of the flight"),
    "menu_frame": Sheet("MenuScreen002", 2, (), what="the frame of the windows"),
    "menu_cursors": Sheet("MenuScreen003", 4, MENU, (), 8, what="hand and arrows"),
    "world": Sheet("MenuScreen007", 4, FLIGHT, [("world_area_%d" % i, 0, 0) for i in range(7)] + [("flight_fields", 0, 0)], what="land of the world map and of the flight"),
    "world_clouds": Sheet("MenuScreen008", 4, WORLD, (), 11, boxes=((12, 0, 0, 3, 7), (12, 4, 8, 15, 15)), what="the clouds around the world map, sprites"),
    "world_places": Sheet("MenuScreen009", 4, WORLD, (), 9, what="marks of the points, sprites"),
    "files": Sheet("MenuScreen025", 4, FILES, [("files", 0x200, 0)], 1, what="the page of the files"),
    "files_sound": Sheet("MenuScreen028", 4, FILES, (), 11, what="the switch for the sound, sprites"),
    "star_hill": Sheet("MenuScreen029", 4, [("star_hill", 0, 0x50, 0x20)], [("star_hill", 0x100, 0)], 5, what="the picture behind the star pieces"),
    "flight": Sheet("MenuScreen036", 4, FLIGHT, (), 11, what="who flies, sprites"),
    "star_show": Sheet("StarScreen000", 4, SHOW, [("star_show", 0, 0)], what="the pieces around the great star"),
    "star_show_back": Sheet("StarScreen001", 4, SHOW, [("star_show_back", 0, 0)], what="the great star"),
    "star_show_light": Sheet("StarScreen002", 2, (), [("star_show_light", 0, 0)], what="the light"),
    "fall": Sheet("StarScreen008", 4, [("fall", 0, 0, 0x100)], (), rows="fall_rows", what="the falling figures"),
    "opening_letters": Sheet("TitleScreen001", 2, OPENING1, [("opening_rain", 0, 0)], what="maps with four colours of the opening"),
    "opening_land": Sheet("TitleScreen004", 4, OPENING1, [("opening_land", 0, 0), ("opening_sky", 0, 0)], what="the land of the opening"),
    "opening_help": Sheet("TitleScreen009", 4, OPENING, (), rows="opening_help_rows", what="the pictures that turn and grow"),
    "opening_objects_1": Sheet("TitleScreen014", 4, OPENING1, (), 8, boxes=((12, 4, 0, 11, 1), (12, 4, 4, 10, 4), (9, 4, 15, 15, 20), (15, 8, 22, 15, 25), (14, 0, 26, 15, 28), (15, 0, 29, 15, 31)), what="objects of the first half, sprites"),
    "opening_objects_2": Sheet("TitleScreen015", 4, OPENING, (), 9, boxes=((10, 0, 7, 15, 12), (11, 12, 13, 15, 16), (12, 0, 16, 6, 21)), what="objects of the second half, sprites"),
    "cart": Sheet("MineCart000", 4, CART, [("cart_back", 0, 0)], rows="cart_rows", what="rails, stones and the wall behind them, parts 1 and 3"),
    "cart_things": Sheet("MineCart007", 4, CART, (), 9, what="coins, mushrooms and sparks, sprites"),
    "cart_side": Sheet("MineCart010", 4, SIDE, [("cart_side_fields", 0, 0), ("cart_side_back", 0, 0)], what="parts 2 and 4"),
    "last_objects": Sheet("Picture001", 4, LAST, (), 8, boxes=((12, 0, 0, 13, 0), (13, 0, 1, 13, 1), (14, 0, 2, 13, 2), (9, 0, 13, 13, 13), (10, 0, 14, 13, 14), (11, 0, 15, 13, 15), (9, 0, 16, 15, 17), (10, 0, 18, 3, 21), (11, 4, 18, 15, 19), (10, 4, 20, 15, 21)), what="objects of the last picture, sprites"),
    "last_picture": Sheet("Picture003", 4, LAST, [("last_front", 0, 0), ("last_back", 0, 0), ("last_waves", 0, 0)], what="the last picture"),
    "arcade_objects": Sheet("Picture008", 4, ARCADE1, (), 8, what="objects of the game machine, sprites"),
    "arcade_1": Sheet("Picture010", 4, ARCADE1, [("arcade_1", 0, 0)], 4, what="the game machine, first picture"),
    "arcade_2": Sheet("Picture011", 4, ARCADE2, [("arcade_2", 0, 0)], 4, what="the game machine, second picture"),
    "logos": Sheet("IntroScreen000", 4, LOGOS, (), 0, 0, 0x2180, what="nine steps from one logo to the other, 8 x 3 tiles each, two beside each other; the line on the rights"),
    "intro_picture": Sheet("IntroScreen001", 2, [("title", 0x80, 0, 8)], (), 0, 0x480, 0x1340, what="the picture for the command `picture`"),
    "title_objects": Sheet("IntroScreen002", 4, TITLE, (), 8, 0x2000, 0x4C00, boxes=((13, 14, 24, 15, 25), (9, 0, 32, 9, 35), (10, 0, 34, 3, 35), (10, 4, 40, 15, 51), (13, 0, 40, 3, 43), (14, 0, 44, 3, 51), (14, 7, 44, 9, 49), (14, 8, 50, 11, 51)), what="sword, stars and sparks, sprites"),
    "title": Sheet("IntroScreen002", 4, TITLE, [("title_front", 0, 0), ("title_back", 0, 0), ("title_letters", 0, 0)], 0, 0x6C00, 0x4FE0, what="castle, sky and letters"),
    "title_end": Sheet("IntroScreen002", 4, TITLE, [("title_front", 0x27F, 0), ("title_back", 0x27F, 0), ("title_letters", 0x27F, 0)], 0, 0xBEA0, 0x1BC0, what="the tiles behind them in video memory"),
    "battle_digits": Sheet("battle_digits", 2, [("battle_numbers", 0, 0, 0x40)], (), 0, cols=20, group=(2, 3), what="the large digits of the battle, 16 x 24"),
    "battle_numbers": Sheet("battle_numbers", 4, [("battle_numbers", 0, 0, 0x40)], (), 0, what="numbers of the battle"),
    "parade_letters": Sheet("parade_letters", 2, (), (), 0, what="letters of the parade"),
}


class Map:
    """Words of a tile map, or bytes. `width` in cells."""

    def __init__(self, block, width=32, offset=0, size=None, form="cells", film=0, what=""):
        self.block, self.width, self.offset, self.size, self.form, self.film, self.what = block, width, offset, size, form, film, what


MAPS = {
    "menu_back": Map("MenuScreen004", what="the pattern behind the pages"), "star_flight": Map("MenuScreen005", what="the line with the star pieces"),
    **{"world_area_%d" % i: Map("MenuScreen%03d" % (10 + i), what="world map, map %d" % i) for i in range(7)},
    "map_letters": Map("MenuScreen017", what="world map: head and frame"), "world_unread": Map("MenuScreen018", what="nothing reads this one"),
    "files": Map("MenuScreen026", what="the page of the files"), "star_hill": Map("MenuScreen030", what="behind the star pieces"),
    "flight_fields": Map("MenuScreen032", what="the flight: field N is the 2 x 2 cells at column 2 x (N % 16), row 2 x (N / 16)"),
    "flight_land": Map("MenuScreen033", 64, form="numbers", what="the flight: numbers of fields; the right half is never read"),
    "flight_clouds": Map("MenuScreen034", what="the flight: clouds; the page adds 3 to the rows"),
    "star_show": Map("StarScreen003", what="the pieces"), "star_show_back": Map("StarScreen004", what="the star, two screens"), "star_show_light": Map("StarScreen005", what="the light"),
    "fall": Map("StarScreen009", what="the falling figures"),
    "fall_rows": Map("StarScreen010", 16, form="digits", what="the row of colours of each tile"),
    "opening_storm": Map("TitleScreen000", film=0x800, what="the storm of the opening, 19 maps"), "opening_rain": Map("TitleScreen003", what="the map of four colours at the start"),
    "opening_land": Map("TitleScreen005", what="the land"), "opening_sky": Map("TitleScreen006", what="the sky"),
    "opening_help_1": Map("TitleScreen010", what="the first of the pictures that turn"), "opening_help_2": Map("TitleScreen011", what="the second"),
    "opening_help_rows": Map("TitleScreen013", 16, form="digits", what="the row of colours of each tile"),
    "cart_fields": Map("MineCart001", form="bytes", what="field N is the 2 x 2 tiles at column 2 x (N % 16), row 2 x (N / 16)"),
    "cart_rows": Map("MineCart003", 16, form="digits", what="the row of colours of each tile"),
    "cart_rails_1": Map("MineCart004", 64, form="bytes", what="part 1: fields"), "cart_rails_3": Map("MineCart005", 64, form="bytes", what="part 3: fields"),
    "cart_back": Map("MineCart006", what="the wall behind the rails"), "cart_screens": Map("MineCart009", 16, form="bytes", film=0x100, what="16 pictures of fields for parts 2 and 4"),
    "cart_side_fields": Map("MineCart011", what="field N is the 2 x 2 cells at column 2 x (N % 16), row 2 x (N / 16)"), "cart_side_back": Map("MineCart013", what="behind part 4, two screens"),
    "last_front": Map("Picture004", what="the last picture, front"), "last_back": Map("Picture005", what="the last picture, behind"),
    "last_waves": Map("Picture006", film=0x200, what="the waves: 12 times the first eight rows"),
    "arcade_1": Map("Picture012", what="the game machine"), "arcade_2": Map("Picture013", what="the game machine"),
    "logos": Map("IntroScreen000", offset=0x2180, size=0x80, what="the line on the rights"),
    "intro_picture": Map("IntroScreen001", offset=0, size=0x480, what="the picture for the command `picture`"),
    "title_front": Map("IntroScreen002", offset=0, size=0x1000, what="two screens"), "title_back": Map("IntroScreen002", offset=0x1000, size=0x1000, what="two screens"),
    "title_letters": Map("IntroScreen002", offset=0xBBE0, size=0x2C0, what="the rows with the letters"),
}
OBJECTS = {"opening": "TitleScreen017", "last": "Picture000"}
COURSE = "MineCart014"
RANGES_HERE = ("title_colours", "battle_colours", "battle_digits", "battle_numbers", "parade_letters", "label_colours")


def parts():
    """{block: [(offset, size or None, kind, name)]} of everything in this file"""
    out = {}
    for name, (block, offset, size, _w) in COLOURS.items():
        out.setdefault(block, []).append((offset, size, "colours", name))
    for name, s in SHEETS.items():
        out.setdefault(s.block, []).append((s.offset, s.size, "tiles", name))
    for name, m in MAPS.items():
        out.setdefault(m.block, []).append((m.offset, m.size, "maps", name))
    for name, block in OBJECTS.items():
        out.setdefault(block, []).append((0, None, "objects", name))
    out.setdefault(COURSE, []).append((0, None, "course", "course"))
    return {b: sorted(p, key=lambda x: x[0]) for b, p in out.items()}


def cut(blocks):
    """{(kind, name): bytes} of the parts; every byte of a block belongs to one"""
    out = {}
    for block, lst in parts().items():
        data, at = blocks[block], 0
        for offset, size, kind, name in lst:
            end = len(data) if size is None else offset + size
            if offset != at:
                raise MenuError("%s: %X to %X belongs to no part" % (block, at, offset))
            out[kind, name] = data[offset:end]
            at = end
        if at != len(data):
            raise MenuError("%s: %X to %X belongs to no part" % (block, at, len(data)))
    return out


# ------------------------------------------------------------------------------------------------ colours

HEAD_COLOURS = """; The colours of pages and scenes (docs/formats/menu.md), rows of 16: #red green blue, of which the console keeps five bits each."""


def rgb(v):
    r, g, b = (v >> s & 31 for s in (0, 5, 10))
    return tuple(c << 3 | c >> 2 for c in (r, g, b))


def colours_out(cuts):
    out = [HEAD_COLOURS]
    for name, (_block, _o, _s, what) in COLOURS.items():
        d = cuts["colours", name]
        out += ["", "[%s]   ; %s" % (name, what)]
        cells = ["#%02X%02X%02X" % rgb(u16(d, i)) + ("*" if d[i + 1] & 0x80 else "") for i in range(0, len(d), 2)]
        out += [" ".join(cells[i:i + 16]) for i in range(0, len(cells), 16)]
    return out


def colours_in(path):
    f, out = Lines(path), {}
    for name, line, rows in f.sections():
        f.number = line
        if name not in COLOURS or name in out:
            f.fail("no colours %r, or twice" % name)
        d = bytearray()
        for f.number, text in rows:
            for t in text.split():
                m = f.match(r"#([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})(\*?)", t, "#RRGGBB")
                r, g, b = (int(m[i], 16) >> 3 for i in (1, 2, 3))
                d += word(r | g << 5 | b << 10 | (0x8000 if m[4] else 0))
        if len(d) != COLOURS[name][2]:
            f.fail("[%s] has %d colours, not %d" % (name, len(d) // 2, COLOURS[name][2] // 2))
        out[name] = bytes(d)
    missing = [n for n in COLOURS if n not in out]
    if missing:
        f.fail("missing: %s" % ", ".join(missing))
    return out


# ------------------------------------------------------------------------------------------------ tiles

def palette(sheet, colours):
    """256 colours: number = row x 16 + colour. A sheet with four colours has 64 rows of four."""
    out = [(0, 0, 0)] * 256
    if not sheet.cgram:
        out = [((i % 4) * 85,) * 3 for i in range(256)]
    for name, first, at, size in sheet.cgram:
        d = colours[name]
        for i in range(0, min(size, len(d) - first), 2):
            if at + i // 2 < 256 and first + i >= 0:
                out[at + i // 2] = rgb(u16(d, first + i))
    return out


def tile_rows(sheet, count, cuts):
    """The row of colours that each tile is shown with: that of the block of rows or of the first cell with it in a map"""
    out = [None] * count
    if sheet.rows:
        d = cuts["maps", sheet.rows]
        out[:len(d)] = [v & 15 for v in d[:count]]
    for name, first, add in sheet.maps:
        d = cuts["maps", name]
        for i in range(0, len(d) - 1, 2):
            v = u16(d, i)
            n = (v & 0x3FF) - first
            if 0 <= n < count and out[n] is None and v:
                out[n] = (v >> 10 & 7) + add
    for row, x0, y0, x1, y1 in sheet.boxes:
        for t in range(count):
            x, y = sheet.cell(t)
            if x0 <= x <= x1 and y0 <= y <= y1:
                out[t] = row
    return [sheet.row if r is None else r for r in out]


def sheet_write(path, name, cuts, colours):
    s, data = SHEETS[name], cuts["tiles", name]
    fmt, step, depth = str(s.bpp), 8 * s.bpp, 1 << s.bpp
    count = len(data) // step
    if len(data) % step:
        raise MenuError("%s: no whole number of tiles" % name)
    w, h, rows = 8 * s.cols, 8 * s.lines(count), tile_rows(s, count, cuts)
    pixels = bytearray(w * h)
    for t in range(count):
        x, y = s.cell(t)
        points = tiles.decode_tile(fmt, data, t * step)
        for i in range(8):
            at = (8 * y + i) * w + 8 * x
            pixels[at:at + 8] = bytes(v + rows[t] * depth for v in points[8 * i:8 * i + 8])
    png.write(path, w, h, bytes(pixels), palette(s, colours), {"tiles": str(count)})


def sheet_read(path, name, size):
    s = SHEETS[name]
    step, depth, out = 8 * s.bpp, 1 << s.bpp, bytearray()
    count = size // step
    try:
        w, h, pixels, pal, _text = png.read(path)
    except (OSError, ValueError) as e:
        raise MenuError("%s: %s" % (path, e))
    if (w, h) != (8 * s.cols, 8 * s.lines(count)):
        raise MenuError("%s: the picture has %d x %d points, not %d x %d" % (path, w, h, 8 * s.cols, 8 * s.lines(count)))
    if len(pal) != 256:
        raise MenuError("%s: the palette must keep its 256 colours; it has %d" % (path, len(pal)))
    for t in range(count):
        x, y = s.cell(t)
        points = b"".join(pixels[(8 * y + i) * w + 8 * x:(8 * y + i) * w + 8 * x + 8] for i in range(8))
        rows = {v // depth for v in points if v % depth}
        if len(rows) > 1:
            raise MenuError("%s: the tile at column %d, line %d has colours of several rows of the palette: %s" % (path, x, y, ", ".join(map(str, sorted(rows)))))
        out += tiles.encode_tile(str(s.bpp), [v % depth for v in points])
    return bytes(out)


# ------------------------------------------------------------------------------------------------ maps

def map_out(name, data):
    m = MAPS[name]
    out = ["; %s (docs/formats/menu.md)" % m.what]
    if m.form == "cells":
        out.append("; A cell: number of the tile, row of colours, - h v b (turned: left and right, top and bottom, both), ! in front of the sprites")
        cells = ["%03X%d%s%s" % (v & 0x3FF, v >> 10 & 7, FLIPS[v >> 14], "!" if v & 0x2000 else "-") for v in (u16(data, i) for i in range(0, len(data), 2))]
    elif m.form == "numbers":
        cells = ["%03X" % u16(data, i) for i in range(0, len(data), 2)]
    elif m.form == "digits":
        cells = ["%X" % v for v in data]
    else:
        cells = ["%02X" % v for v in data]
    step = m.film * m.width and m.film // (len(data) // len(cells)) // m.width
    for i in range(0, len(cells), m.width):
        if step and i // m.width % step == 0:
            out += ["", "; %d" % (i // m.width // step)]
        out.append(" ".join(cells[i:i + m.width]))
    return out


def map_in(path, name, size):
    m, f, out, rows = MAPS[name], Lines(path), bytearray(), 0
    for f.number, line in enumerate(f.lines, 1):
        words = line.split(";")[0].split()
        if not words:
            continue
        if len(words) != m.width:
            f.fail("a row has %d cells, not %d" % (m.width, len(words)))
        rows += 1
        for t in words:
            if m.form == "cells":
                c = re.fullmatch(r"([0-3][0-9A-F]{2})([0-7])([-hvb])([-!])", t)
                if not c:
                    f.fail("%r is no cell; one is like 0A35h-" % t)
                out += word(int(c[1], 16) | int(c[2]) << 10 | (c[4] == "!") << 13 | FLIPS.index(c[3]) << 14)
            elif m.form == "numbers":
                out += word(f.num(t, 0, 0x3FF, "a cell", 16))
            else:
                out.append(f.num(t, 0, 15 if m.form == "digits" else 255, "a cell", 16))
    if len(out) != size:
        f.number = 0
        f.fail("the map has %d rows; %d are needed" % (rows, size // m.width // (2 if m.form in ("cells", "numbers") else 1)))
    return bytes(out)


# ------------------------------------------------------------------------------------------------ objects of a scene

HEAD_OBJECTS = """; The objects of a scene (docs/formats/menu.md). [motion N]: `show POSE FRAMES`, repeated from the start, but not when the object has bit 6 of its flags;
; `pose N` and its sprites: x and y from the place of the object, number of the tile, row that is added, - h v b (turned), size 8 or 16."""


def objects_out(data):
    count = u16(data, 0) // 2
    at = [u16(data, 2 * i) for i in range(count)] + [len(data)]
    out = [HEAD_OBJECTS]
    for n in range(count):
        b = data[at[n]:at[n + 1]]
        out += ["", "[motion %d]" % n]
        steps = [b[i:i + 2] for i in range(0, 64, 2)]
        used = next(i for i, s in enumerate(steps) if not s[0])
        if any(any(s) for s in steps[used:]):
            raise MenuError("motion %d: something stands behind its end" % n)
        out += ["show %d %d" % (s[1], s[0]) for s in steps[:used]]
        places = [u16(b, 64 + 2 * i) for i in range(32)]
        end = 128
        for p, o in enumerate(places):
            if o != end:
                raise MenuError("motion %d: pose %d does not follow the one before" % (n, p))
            end = o + 1 + 4 * b[o]
        if end != len(b):
            raise MenuError("motion %d: bytes behind the last pose" % n)
        last = max([p for p, o in enumerate(places) if b[o]] + [s[1] for s in steps[:used]])
        for p in range(last + 1):
            o = places[p]
            out.append("pose %d" % p)
            for i in range(o + 1, o + 1 + 4 * b[o], 4):
                y, x, t, a = b[i:i + 4]
                if a & 0x20:
                    raise MenuError("a sprite with bit 5")
                out.append("  %d,%d tile %03X row %d %s size %d" % (signed(x), signed(y), t | (a & 1) << 8, a >> 1 & 7, FLIPS[a >> 6], 16 if a & 0x10 else 8))
    return out


def objects_in(path):
    f, blocks = Lines(path), []
    for name, line, rows in f.sections():
        f.number = line
        if name != "motion %d" % len(blocks):
            f.fail("here comes [motion %d]" % len(blocks))
        steps, poses, shown = bytearray(), [], []
        for f.number, text in rows:
            if text.startswith("show"):
                m = f.match(r"show +(\d+) +(\d+)", text, "show POSE FRAMES")
                steps += bytes((f.num(m[2], 1, 255, "the frames"), f.num(m[1], 0, 31, "the pose")))
                shown.append((f.number, int(m[1])))
            elif text.startswith("pose"):
                if text != "pose %d" % len(poses) or len(poses) > 31:
                    f.fail("the poses stand in order, 0 to 31; here comes pose %d" % len(poses))
                poses.append(bytearray())
            else:
                m = f.match(r"(-?\d+),(-?\d+) +tile +([01][0-9A-F]{2}) +row +(\d) +([-hvb]) +size +(8|16)", text, "X,Y tile NUMBER row NUMBER - size 8")
                if not poses:
                    f.fail("a sprite stands below its pose")
                t = int(m[3], 16)
                poses[-1] += bytes((f.num(m[2], -128, 127, "y") & 0xFF, f.num(m[1], -128, 127, "x") & 0xFF, t & 0xFF,
                                    t >> 8 | f.num(m[4], 0, 7, "the row") << 1 | (m[6] == "16") << 4 | FLIPS.index(m[5]) << 6))
                if len(poses[-1]) > 4 * 128:
                    f.fail("a pose has 128 sprites at most")
        if not 2 <= len(steps) <= 62:
            f.number = line
            f.fail("a motion has 1 to 31 steps")
        for f.number, p in shown:
            if p >= len(poses):
                f.fail("there is no pose %d" % p)
        table, body = b"", b""
        for p in poses + [b""] * (32 - len(poses)):
            table += word(128 + len(body))
            body += bytes((len(p) // 4,)) + p
        blocks.append(bytes(steps).ljust(64, b"\0") + table + body)
    at, head = 2 * len(blocks), b""
    for b in blocks:
        head += word(at)
        at += len(b)
    if not blocks:
        f.fail("there is no [motion 0]")
    if at > 0x3B00:
        f.fail("the motions have %d bytes; there is room for %d" % (at, 0x3B00))
    return head + b"".join(blocks)


def path_of(top, kind, name):
    return os.path.join(top, kind, name + (".png" if kind == "tiles" else ".txt"))
