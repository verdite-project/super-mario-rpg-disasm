"""assets/menu/ as a whole: out of the ROM and back into the ranges and the packed blocks."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
import packing as P                     # noqa: E402
import packed_list as L                 # noqa: E402
import menuletters as F                # noqa: E402
import menuscreens as S                 # noqa: E402
import menutext as T                    # noqa: E402
import menuworld as W                   # noqa: E402
from menufile import MenuError, u16     # noqa: E402

# name -> address, bytes, label
RANGES = {
    "text_places": (0xFEEF00, 0x100, "PageText_Places"), "texts": (0xFEF000, 0x603, "PageTexts"),
    "great_places": (0xFEF700, 0x70, "GreatMap_Places"), "world_areas": (0xFEF800, 0x20, "WorldAreas"), "world_counts": (0xFEF820, 0x10, "WorldArea_PointCounts"),
    "world_points": (0xFEF830, 0x380, "WorldPoints"), "place_name_places": (0xFEFD00, 0x80, "PlaceName_Places"), "place_names": (0xFEFD80, 0x1A1, "PlaceNames"),
    "lesson_places": (0xC3DE78, 10, "Lessons"), "lesson_scripts": (0xC3DE82, 0x3D5, "LessonScripts"),
    "battle_digits": (0xC3F400, 0x3C0, "BattleDigitTiles"), "battle_numbers": (0xC3F800, 0x400, "BattleNumberTiles"), "battle_colours": (0xC3FC00, 0x40, "BattleNumberColours"),
    "title_colours": (0xFF0000, 0x248, "TitleColours"), "parade_letters": (0xFFF800, 0x600, "ParadeLetters"),
    "menu_widths": (0xE49300, 0x80, "MenuLetterWidths"), "small_widths": (0xE49380, 0x80, "SmallLetterWidths"), "menu_letters": (0xE49400, 0xC00, "MenuLetterTiles"),
    "small_letters": (0xF7D800, 0x800, "SmallLetterTiles"), "label_colours": (0xFDFF20, 0x20, "LabelColours2"),
}
# tables of bank C3 in windows.txt: label -> address, bytes, kind, what
LISTS = {
    "MenuLabels": (0x16E5, 13, "labels", "menu: beside the members"), "MenuWindows": (0x16F2, 5, "windows", "menu: the one below the lines"),
    "MenuLines": (0x170D, 9, "texts", "menu: the lines at the start; further ones come when there is something to see. FF is none"),
    "MenuHeights": (0x176F, 5, "numbers", "menu: height of the window with 5, 6 ... lines"),
    "EquipWindow": (0x1A49, 5, "windows", "equipment"), "BagWindow": (0x1A4E, 5, "windows", "equipment: the list"),
    "EquipRows": (0x1DE3, 9, "numbers", "equipment: y of the hand, three for each member"), "EquipValueLabels": (0x23AA, 17, "labels", "equipment: the four values, in a box"),
    "ItemsWindows": (0x2967, 9, "windows", "things"), "MemberRows": (0x2D59, 4, "numbers", "things: y of the hand at the members"),
    "StatusValues": (0x3181, 40, "values", "status: place and number of the label `own`: the value of the member, `now`: with equipment"),
    "StatusLabels": (0x3279, 25, "labels", "status"), "SpellsWindows": (0x334D, 13, "windows", "spells"), "SpellsLabels": (0x335A, 9, "labels", "spells"),
    "SpellsNoneLabels": (0x3363, 13, "labels", "spells: a member without any"),
    "ShopCounterLabels": (0x381B, 25, "labels", "shop: first page"), "ShopCounterWindows": (0x3834, 13, "windows", "shop: first page"),
    "GoodsLabels": (0x397B, 21, "labels", "shop: goods"), "GoodsWindows": (0x3990, 13, "windows", "shop: goods"),
    "FrogGoodsLabels": (0x399D, 21, "labels", "shop for frog coins"), "FrogGoodsWindows": (0x39B2, 13, "windows", "shop for frog coins"),
    "WearerPlaces": (0x3BA7, 15, "places", "shop: the names of the members who can wear it"),
    "SellItemsLabels": (0x3E2A, 21, "labels", "shop: selling things to use"), "SellWearLabels": (0x3E3F, 21, "labels", "shop: selling things to wear"),
    "SellItemsWindows": (0x3E54, 5, "windows", "shop: selling things to use"), "SellWearWindows": (0x3E59, 9, "windows", "shop: selling things to wear"),
    "NameWindows": (0x40EF, 9, "windows", "name of a file"), "NameLabels": (0x40F8, 13, "labels", "name of a file"), "NameLetters": (0x4165, 74, "letters", "name of a file: the letters"),
    "PadWindows": (0x45ED, 5, "windows", "the buttons"), "PadLabels": (0x45F2, 17, "labels", "the buttons"),
    "Files_DefaultName": (0x4875, 8, "letters", "files: a name for the word at C0:7FAC"), "FilesLabels": (0x49A8, 17, "labels", "files"), "FilesTitles": (0x4AD6, 2, "texts", "files: loading, saving"),
    "AskOverLabels": (0x4FCD, 17, "labels", "files: writing over one"), "ChooseItemWindows": (0x5106, 5, "windows", "full bag"), "ThrowAwayLabels": (0x524C, 13, "labels", "full bag"),
    "KeyItemsWindows": (0x5425, 9, "windows", "things of the story"), "StarPiecePlaces": (0x5A1A, 14, "points", "the star pieces: x,y"), "StarRing": (0x5D80, 14, "points", "the star pieces in a ring: x,y"),
    "StarShowPlaces": (0xCBE9, 14, "points", "the great star: the middle of the light for each piece, x,y"),
    "OrderLabels": (0x622C, 9, "labels", "order of the members"),
    "ArcadeLabels": (0xD5AB, 9, "labels", "game machine: while it runs"), "ArcadeEndLabels": (0xD5B4, 13, "labels", "game machine: at the end"),
}
LETTER_WIDTHS = 0xE49280     # TextLetterWidths, of the module text
TABLE = {n: (k, w) for n, (_a, _s, k, w) in LISTS.items()}
ALL = {**RANGES, **{n: (0xC30000 + a, s, n) for n, (a, s, _k, _w) in LISTS.items()}}
TEXT_FILES = ("texts.txt", "names.txt", "world.txt", "lessons.txt", "windows.txt", "colours.txt", "course.txt", "letters.txt")


def assets_dir():
    top = os.environ.get(profile.current().var("ASSETS")) or os.path.join(profile.current().root, "assets")
    return os.path.join(top, "menu")


def original(rom):
    return {n: bytes(rom[a - 0xC00000:a - 0xC00000 + size]) for n, (a, size, _l) in ALL.items()}


def key(block):
    return block.name.replace("Packed_", "", 1)


_BLOCKS = {}


def packed(rom):
    """{name: unpacked bytes} of the blocks that have files here"""
    if not _BLOCKS:
        want = set(S.parts()) - set(S.RANGES_HERE)
        _BLOCKS.update({key(b): P.unpack(rom, b.off)[0] for b in L.blocks(rom) if key(b) in want})
        if set(_BLOCKS) != want:
            raise MenuError("blocks that do not exist: %s" % ", ".join(sorted(want - set(_BLOCKS))))
    return _BLOCKS


def _write(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(path + ".new", path)


def extract(rom, top):
    data, blocks = original(rom), packed(rom)
    cuts = S.cut({**blocks, **{n: data[n] for n in S.RANGES_HERE}})
    colours = {n: d for (kind, n), d in cuts.items() if kind == "colours"}
    names = {}
    for text, numbers, _inside in T.pool_parts([u16(data["place_name_places"], i) for i in range(0, 128, 2)], data["place_names"], 6):
        names.update({n: T.letters(text[:-1]) for n in numbers})
    for name, lines in (("texts.txt", T.texts_out(data)), ("names.txt", T.names_out(data)), ("world.txt", W.world_out(data, names)), ("lessons.txt", T.lessons_out(data)),
                        ("windows.txt", T.lists_out(data, TABLE)), ("colours.txt", S.colours_out(cuts)), ("course.txt", W.course_out(blocks[S.COURSE])), ("letters.txt", F.letters_out(data))):
        _write(os.path.join(top, name), lines)
    write_parts(top, cuts, colours)


def replace_block(rom, top, block, data):
    """New files for one block; its colours and its course stay"""
    data_, cuts = original(rom), parts(rom, top)
    blocks = {b: joined(cuts, b) for b in S.parts()}
    blocks[block] = data
    new = S.cut({**{n: data_[n] for n in S.RANGES_HERE}, **blocks})
    write_parts(top, new, {n: d for (kind, n), d in new.items() if kind == "colours"}, {name for _o, _s, _k, name in S.parts()[block]})


def write_parts(top, cuts, colours, only=None):
    """The files of the tiles, maps and objects, or of some of them"""
    for (kind, name), d in cuts.items():
        if only and name not in only:
            continue
        path = S.path_of(top, kind, name)
        if kind == "tiles":
            os.makedirs(os.path.dirname(path), exist_ok=True)
            S.sheet_write(path + ".new", name, cuts, colours)
            os.replace(path + ".new", path)
        elif kind == "maps":
            _write(path, S.map_out(name, d))
        elif kind == "objects":
            _write(path, S.objects_out(d))


def parts(rom, top):
    """{(kind, name): bytes} of the files for tiles, maps, colours, objects and the course"""
    data = original(rom)
    was = S.cut({**packed(rom), **{n: data[n] for n in S.RANGES_HERE}})
    colours, out = S.colours_in(os.path.join(top, "colours.txt")), {}
    for (kind, name), d in was.items():
        path = S.path_of(top, kind, name)
        if kind == "colours":
            out[kind, name] = colours[name]
        elif kind == "tiles":
            out[kind, name] = S.sheet_read(path, name, len(d))
        elif kind == "maps":
            out[kind, name] = S.map_in(path, name, len(d))
        elif kind == "objects":
            out[kind, name] = S.objects_in(path)
        else:
            out[kind, name] = W.course_in(os.path.join(top, "course.txt"))
    for kind, folder in (("tiles", ".png"), ("maps", ".txt"), ("objects", ".txt")):
        for f in os.listdir(os.path.join(top, kind)):
            if f.endswith(folder) and (kind, f[:-4]) not in was:
                raise MenuError("%s: nothing has this name" % os.path.join(top, kind, f))
    return out


def joined(cuts, block):
    return b"".join(cuts[kind, name] for _o, _s, kind, name in S.parts()[block])


def build_blocks(rom, top):
    """{block: unpacked bytes}, for the hook packed_blocks"""
    cuts = parts(rom, top)
    return {b: joined(cuts, b) for b in S.parts() if b not in S.RANGES_HERE}


def build(rom, top):
    """{range: bytes}"""
    was, out = original(rom), {}
    out.update(T.texts_in(os.path.join(top, "texts.txt")))
    texts = T.texts_by_number(out)
    out.update(T.names_in(os.path.join(top, "names.txt"), rom[LETTER_WIDTHS - 0xC00000:][:0x80]))
    out.update(W.world_in(os.path.join(top, "world.txt")))
    if len(out["world_points"]) // 16 > 56:
        named = [u16(out["place_name_places"], 2 * n) for n in range(56, len(out["world_points"]) // 16)]
        if len(set(named)) != len(named):
            raise MenuError("%s: a new point needs a name of its own in names.txt" % os.path.join(top, "world.txt"))
    out.update(T.lessons_in(os.path.join(top, "lessons.txt"), RANGES["lesson_scripts"][0] & 0xFFFF, texts))
    shown = T.lesson_texts(out["lesson_scripts"])
    for n, text in enumerate(texts):
        if n not in shown and text and any(c in T.CODES for c in text):
            raise MenuError("%s: text %02X has a code like {button}, but only a text that a lesson shows can have one" % (os.path.join(top, "texts.txt"), n))
    out.update(T.lists_in(os.path.join(top, "windows.txt"), TABLE, {n: len(was[n]) for n in TABLE}, texts))
    out.update(F.letters_in(os.path.join(top, "letters.txt")))
    colours = S.colours_in(os.path.join(top, "colours.txt"))
    for block in S.RANGES_HERE:
        (_o, _s, kind, name), = S.parts()[block]
        out[block] = colours[name] if kind == "colours" else S.sheet_read(S.path_of(top, kind, name), name, len(was[block]))
    return out


def fields(name, data):
    """[(offset, (start of the range, offset in it), form)] of the addresses in a table"""
    if name != "lesson_places":
        return []
    base = RANGES["lesson_scripts"][0]
    return [(i, (base, u16(data, i) - (base & 0xFFFF)), "ptr16") for i in range(0, len(data), 2)]
