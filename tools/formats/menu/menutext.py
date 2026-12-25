"""Texts of the pages, names of places, windows and labels, lessons: bytes <-> lines of a file (docs/formats/menu.md)."""
import re

from menufile import Lines, MenuError, letters, signed, u16, unletters, word

# codes of the texts that come letter by letter; a text that stands on the page at once has letters alone
CODES = {0x02: "button_clear", 0x03: "button_clear2", 0x04: "clear", 0x05: "button"}
NONE = 0xFFFF
NAME_WIDTH = 128        # Place_DrawName: 16 columns of tiles are sent


# ------------------------------------------------------------------------------------------------ a list of strings and a table of their places

def pool_parts(offsets, pool, stop):
    """[(bytes with the end, [numbers], number of the text that it is the end of, or None)] in the order of the pool; what no number reaches has no numbers"""
    users, at, out = {}, 0, []
    for i, o in enumerate(offsets):
        if o != NONE:
            users.setdefault(o, []).append(i)
    while at < len(pool):
        end = pool.index(stop, at) + 1
        numbers = users.pop(at, [])
        out.append((pool[at:end], numbers, None))
        for o in sorted(o for o in users if at < o < end):
            if not numbers:
                raise MenuError("number %d begins inside a text without a number" % users[o][0])
            out.append((pool[o:end], users.pop(o), numbers[0]))
        at = end
    if users:
        raise MenuError("numbers outside of the texts: %s" % sorted(users))
    return out


def pool_bytes(f, parts, count, what):
    """The table and the pool of [(line, bytes, [numbers], number of the text that it is the end of, or None)]"""
    table, pool, full = [None] * count, bytearray(), {}
    for line, data, numbers, inside in parts:
        f.number = line
        if inside is not None:
            if inside not in full:
                f.fail("%s %X must stand in front of this one" % (what, inside))
            start, whole = full[inside]
            if not whole.endswith(data):
                f.fail("this is not the end of the text of %s %X; write [%s] to give it a text of its own" % (what, inside, " ".join("%X" % n for n in numbers)))
        for n in numbers:
            if n >= count:
                f.fail("%s %X does not exist, the last is %X" % (what, n, count - 1))
            if table[n] is not None:
                f.fail("%s %X is there twice" % (what, n))
            table[n] = len(pool) if inside is None else start + len(whole) - len(data)
            full[n] = (table[n], data)
        if inside is None:
            pool += data
    f.number = 0
    return table, bytes(pool)


def numbers_of(f, head, base, form):
    """([numbers], number of the text that this one is the end of, or None) of `unread`, `1 2` or `8 end of 0`"""
    if head == "unread":
        return [], None
    head, _, inside = head.partition(" end of ")
    return [f.num(t, 0, 127, form, base) for t in head.split()], f.num(inside, 0, 127, form, base) if inside else None


def head_of(numbers, inside, form):
    return "[%s%s]" % (" ".join(form % n for n in numbers) or "unread", "" if inside is None else " end of " + form % inside)


HEAD_TEXTS = """; The texts of the pages (docs/formats/menu.md). [number] or, when several numbers show the same text, [number number]; hexadecimal.
; A new line of the text is a new line here. Codes for the lessons: {button} waits for a button; {clear} goes on in an empty line;
; {button_clear} does both. A letter that has no sign here is {XX}, 20 to 9F. `none` at the end: numbers without a text."""


def texts_out(data):
    table = [u16(data["text_places"], i) for i in range(0, 256, 2)]
    out = [HEAD_TEXTS]
    for text, numbers, inside in pool_parts(table, data["texts"], 0):
        out += ["", head_of(numbers, inside, "%02X")] + "\n".join(letters(p, CODES) for p in text[:-1].split(b"\x01")).split("\n")
    out += ["", "[none]", " ".join("%02X" % i for i, o in enumerate(table) if o == NONE)]
    return out


def texts_in(path):
    f = Lines(path)
    parts, none = [], []
    for head, line, body in f.sections(raw=True):
        f.number = line
        while body and not body[-1][1].strip():
            body.pop()
        if head == "none":
            none = [f.num(t, 0, 127, "the number of a text", 16) for _n, t in body for t in t.split()]
            continue
        rows = []
        for f.number, text in body:
            rows.append(unletters(f, text, CODES))
        f.number = line
        parts.append((line, b"\x01".join(rows) + b"\0", *numbers_of(f, head, 16, "the number of a text")))
    table, pool = pool_bytes(f, parts, 128, "text")
    for n in none:
        if table[n] is not None:
            f.fail("text %02X has a text and stands in [none], too" % n)
        table[n] = NONE
    missing = [n for n, o in enumerate(table) if o is None]
    if missing:
        f.fail("no text for %s; what has none belongs into [none]" % " ".join("%02X" % n for n in missing))
    if len(pool) > 0xFFFF:
        f.fail("the texts have %d bytes; a bank has 65536" % len(pool))
    return {"text_places": b"".join(map(word, table)), "texts": pool}


HEAD_NAMES = """; The names of the points of the world map (docs/formats/menu.md): [numbers of the points that show it], decimal, as in world.txt; `[8 end of 2]`: it shows only
; the end of that name. A space is 3 points wide; there is room for 128 points.
; [unread]: nothing shows this one."""


def names_out(data):
    table = [u16(data["place_name_places"], i) for i in range(0, 128, 2)]
    out = [HEAD_NAMES]
    for text, numbers, inside in pool_parts(table, data["place_names"], 6):
        out += ["", head_of(numbers, inside, "%d"), letters(text[:-1])]
    return out


def names_in(path, widths):
    """widths: a byte for each letter from 20 on (module text)"""
    f = Lines(path)
    parts = []
    for head, line, body in f.sections(raw=True):
        f.number = line
        body = [b for b in body if b[1]]
        if len(body) > 1:
            f.fail("a name has one line")
        f.number = body[0][0] if body else line
        name = unletters(f, body[0][1]) if body else b""
        wide = sum(3 if c == 0x20 else widths[c - 0x20] + 1 for c in name)
        if wide > NAME_WIDTH:
            f.fail("the name is %d points wide; there is room for %d" % (wide, NAME_WIDTH))
        parts.append((line, name + b"\x06", *numbers_of(f, head, 10, "the number of a point")))
    table, pool = pool_bytes(f, parts, 64, "point")
    if None in table:
        f.fail("no name for the points %s" % " ".join(str(n) for n, o in enumerate(table) if o is None))
    return {"place_name_places": b"".join(map(word, table)), "place_names": pool}


def texts_by_number(built):
    """[bytes without the end, or None] of what texts_in gives"""
    at = [u16(built["text_places"], i) for i in range(0, 256, 2)]
    return [None if o == NONE else built["texts"][o:built["texts"].index(0, o)] for o in at]


def label_text(f, n, column=0):
    """A label is drawn at once, letter by letter in one line (Text_DrawLabel): it needs a text without codes that ends before the edge of the map"""
    text = f.texts[n]
    if text is None:
        f.fail("text %02X is in [none] of texts.txt" % n)
    if any(c < 0x20 for c in text):
        f.fail("text %02X has several lines or a code; a label is one line of letters" % n)
    if column + len(text) > 32:
        f.fail("text %02X has %d letters; from column %d there is room for %d" % (n, len(text), column, 32 - column))


# ------------------------------------------------------------------------------------------------ windows, labels, cursors

MAPS = {"page": 0x4000, "back": 0x5000, "frame": 0x5800, "bag": 0x6000, "bag_frame": 0x6780, "members": 0x6E00, "members_frame": 0x7800, "box": 0}


def place_out(address):
    name = max((n for n in MAPS if MAPS[n] <= address), key=MAPS.get)
    at = address - MAPS[name]
    if at & 1:
        raise MenuError("%04X is no place in a map" % address)
    return "%s %d,%d" % (name, at % 64 // 2, at // 64)


def place_in(f, name, at):
    if name not in MAPS:
        f.fail("no map %r; there are %s" % (name, ", ".join(MAPS)))
    m = f.match(r"(\d+),(\d+)", at, "column,row")
    ends = sorted(MAPS.values()) + [0x8000]
    address = MAPS[name] + 2 * f.num(m[1], 0, 31, "the column") + 64 * f.num(m[2], 0, 63, "the row")
    if name != "box" and address >= ends[ends.index(MAPS[name]) + 1]:
        f.fail("row %s is not in the map %s" % (m[2], name))
    return address


def windows_out(d):
    if len(d) != 1 + 4 * d[0]:
        raise MenuError("a list of windows with another length")
    return ["window %s  size %dx%d" % (place_out(u16(d, i)), d[i + 2], d[i + 3]) for i in range(1, len(d), 4)]


def windows_in(f, rows):
    out = bytearray((len(rows),))
    for f.number, text in rows:
        m = f.match(r"window +(\w+) +(\S+) +size +(\d+)x(\d+)", text, "window MAP COLUMN,ROW size WIDTHxHEIGHT")
        at, w, h = place_in(f, m[1], m[2]), f.num(m[3], 2, 32, "the width"), f.num(m[4], 2, 64, "the height")
        if m[1] != "box":
            column, row = (at - MAPS[m[1]]) % 64 // 2, (at - MAPS[m[1]]) // 64
            if column + w > 32:
                f.fail("the window reaches over the right edge: column %d and width %d; a map has 32 columns" % (column, w))
            place_in(f, m[1], "0,%d" % (row + h - 1))
        out += word(at) + bytes((w, h))
    return bytes(out)


def labels_out(d, texts):
    if len(d) != 1 + 4 * d[0]:
        raise MenuError("a list of labels with another length")
    return ["label %s  text %02X%s   ; %s" % (place_out(u16(d, i)), d[i + 3], "  colour %d" % d[i + 2] if d[i + 2] else "", texts.get(d[i + 3], "")) for i in range(1, len(d), 4)]


def labels_in(f, rows):
    out = bytearray((len(rows),))
    for f.number, text in rows:
        m = f.match(r"label +(\w+) +(\S+) +text +([0-9A-Fa-f]+)(?: +colour +(\d+))?", text, "label MAP COLUMN,ROW text NUMBER [colour NUMBER]")
        at, n = place_in(f, m[1], m[2]), f.num(m[3], 0, 127, "the text", 16)
        label_text(f, n, 0 if m[1] == "box" else at % 64 // 2)
        out += word(at) + bytes((f.num(m[4] or "0", 0, 7, "the colour"), n))
    return bytes(out)


def values_out(d, _texts):
    return ["value %s  %s %02X" % (place_out(u16(d, i)), {0: "own", 1: "now"}[d[i + 2]], d[i + 3]) for i in range(0, len(d), 4)]


def values_in(f, rows):
    out = bytearray()
    for f.number, text in rows:
        m = f.match(r"value +(\w+) +(\S+) +(own|now) +([0-9A-F]{2})", text, "value MAP COLUMN,ROW own|now PLACE IN THE RECORD")
        out += word(place_in(f, m[1], m[2])) + bytes((m[3] == "now", int(m[4], 16)))
    return bytes(out)


def numbers_out(d, _texts):
    return ["%s" % " ".join("%d" % v for v in d[i:i + 16]) for i in range(0, len(d), 16)]


def numbers_in(f, rows):
    out = bytearray()
    for f.number, text in rows:
        out += bytes(f.num(t, 0, 255) for t in text.split())
    return bytes(out)


def hexes_out(d, _texts):
    return [" ".join("%02X" % v for v in d[i:i + 16]) for i in range(0, len(d), 16)]


def hexes_in(f, rows):
    out = bytearray()
    for f.number, text in rows:
        for t in text.split():
            out.append(255 if t == "FF" else f.num(t, 0, 127, "a text", 16))
            if t != "FF":
                label_text(f, out[-1])
    return bytes(out)


def alphabet_out(d, _texts):
    return ["|%s|" % letters(d[i:i + 10]) for i in range(0, len(d), 10)]


def alphabet_in(f, rows):
    out = bytearray()
    for f.number, text in rows:
        m = f.match(r"\|(.*)\|", text, "|letters|")
        out += unletters(f, m[1])
    return bytes(out)


def places_out(d, _texts):
    return ["at %s  number %d" % (place_out(u16(d, i)), d[i + 2]) for i in range(0, len(d), 3)]


def places_in(f, rows):
    out = bytearray()
    for f.number, text in rows:
        m = f.match(r"at +(\w+) +(\S+) +number +(\d+)", text, "at MAP COLUMN,ROW number NUMBER")
        out += word(place_in(f, m[1], m[2])) + bytes((f.num(m[3], 0, 255),))
    return bytes(out)


def points_out(d, _texts):
    return ["%d,%d" % (d[i], d[i + 1]) for i in range(0, len(d), 2)]


def points_in(f, rows):
    out = bytearray()
    for f.number, text in rows:
        m = f.match(r"(\d+),(\d+)", text, "X,Y")
        out += bytes((f.num(m[1], 0, 255, "x"), f.num(m[2], 0, 255, "y")))
    return bytes(out)


KINDS = {"windows": (lambda d, _t: windows_out(d), windows_in), "labels": (labels_out, labels_in), "values": (values_out, values_in), "numbers": (numbers_out, numbers_in),
         "texts": (hexes_out, hexes_in), "letters": (alphabet_out, alphabet_in),
         "places": (places_out, places_in), "points": (points_out, points_in)}
FIXED = ("values", "numbers", "texts", "letters", "places", "points")       # the code knows how many there are

HEAD_WINDOWS = """; Windows, labels and places of the cursor on the pages (docs/formats/menu.md); each section is a table of bank C3 with this name.
; A place is a map, a column and a row, in letters. `page` is the map with the letters, `frame` that with the windows; `bag`, `members` and their frames are
; larger than the picture and move; `box` counts from a place that the code gives. Texts are the numbers of texts.txt. Other numbers are points."""


def shown_texts(data):
    out = {}
    for text, numbers, _inside in pool_parts([u16(data["text_places"], i) for i in range(0, 256, 2)], data["texts"], 0):
        out.update({n: letters(text[:-1], CODES).replace("{01}", " / ") for n in numbers})
    return out


def lists_out(data, table):
    texts, out = shown_texts(data), [HEAD_WINDOWS]
    for name, (kind, what) in table.items():
        out += ["", "[%s]   ; %s" % (name, what)] + KINDS[kind][0](data[name], texts)
    return out


def lists_in(path, table, sizes, texts):
    """texts: texts_by_number"""
    f, out = Lines(path), {}
    f.texts = texts
    for name, line, rows in f.sections():
        f.number = line
        if name not in table:
            f.fail("no table %r" % name)
        if name in out:
            f.fail("%s is there twice" % name)
        kind = table[name][0]
        if not rows:
            f.fail("%s is empty" % name)
        out[name] = KINDS[kind][1](f, rows)
        if kind in FIXED and len(out[name]) != sizes[name]:
            f.fail("%s has %d bytes, but the code reads %d" % (name, len(out[name]), sizes[name]))
    missing = [n for n in table if n not in out]
    if missing:
        f.fail("missing: %s" % ", ".join(missing))
    return out


# ------------------------------------------------------------------------------------------------ the lessons

BUTTONS = {0x8000: "b", 0x4000: "y", 0x2000: "select", 0x1000: "start", 0x0800: "up", 0x0400: "down", 0x0200: "left", 0x0100: "right", 0x0080: "a", 0x0040: "x", 0x0020: "l", 0x0010: "r"}
# number -> name, parameters: u a number, s a signed one, h a byte in hexadecimal, t a text, l a line of the menu, k buttons (a word)
LESSON = [("open_window", "u"), ("close_window", ""), ("await_and_press", "k"), ("await", "k"), ("press", "k"), ("pause", "u"), ("text", "t"), ("hide_figure", ""),
          ("show_figure", "uuuuh"), ("move_figure", "uss"), ("set_flags", "h"), ("clear_flags", "h"), ("await_text", ""), ("await_text_and_button", ""), ("end", ""), ("line", "l")]
LESSON_NUMBER = {n: i for i, (n, _p) in enumerate(LESSON)}
HEAD_LESSON = """; The lessons of the menu (docs/formats/menu.md): scripts that press the buttons and explain. `lesson` says where each of the five begins.
; A label is a name with a colon. Commands: %s.""" % ", ".join(n for n, _p in LESSON)


def buttons_out(v):
    names = [n for bit, n in BUTTONS.items() if v & bit]
    if v & 0xF:
        raise MenuError("%04X are no buttons" % v)
    return "+".join(names) or "none"


def lessons_out(data):
    starts, d, texts = [u16(data["lesson_places"], i) for i in range(0, 10, 2)], data["lesson_scripts"], shown_texts(data)
    base, out, at = starts[0], [HEAD_LESSON, "", "[lessons]"], 0
    names = {}
    for i, s in enumerate(starts):
        names.setdefault(s - base, "lesson_%d" % i)
    out += ["lesson %d %s" % (i, names[s - base]) for i, s in enumerate(starts)] + ["", "[scripts]"]
    while at < len(d):
        if at in names:
            out.append("%s:" % names.pop(at))
        name, form = LESSON[d[at]]
        at += 1
        words, note = [name], ""
        for c in form:
            if c == "k":
                words.append(buttons_out(u16(d, at)))
                at += 1
            elif c == "t":
                words.append("%02X" % d[at])
                note = "   ; " + texts.get(d[at], "").replace("\n", " / ")
            else:
                words.append({"u": "%d", "l": "%d", "s": "%d", "h": "%02X"}[c] % (signed(d[at]) if c == "s" else d[at]))
            at += 1
        out.append("    " + " ".join(words) + note)
    if names or at != len(d):
        raise MenuError("a lesson does not begin at a command")
    return out


def lesson_texts(scripts):
    """The numbers of the texts that the lessons show"""
    at, out, size = 0, set(), {"k": 2}
    while at < len(scripts):
        form = LESSON[scripts[at]][1]
        if form == "t":
            out.add(scripts[at + 1])
        at += 1 + sum(size.get(c, 1) for c in form)
    return out


def lessons_in(path, base, texts):
    f, starts, labels, out = Lines(path), {}, {}, bytearray()
    seen = {name: rows for name, _line, rows in f.once()}
    if set(seen) != {"lessons", "scripts"}:
        f.fail("the file has the sections [lessons] and [scripts]")
    last = None
    for f.number, text in seen["scripts"]:
        if re.fullmatch(r"\w+:", text):
            if text[:-1] in labels:
                f.fail("the label %s is there twice" % text[:-1])
            labels[text[:-1]] = len(out)
            continue
        name, *words = text.split()
        if name not in LESSON_NUMBER:
            f.fail("no command %r" % name)
        form = LESSON[LESSON_NUMBER[name]][1]
        if len(words) != len(form):
            f.fail("%s has %d values, not %d" % (name, len(form), len(words)))
        out.append(LESSON_NUMBER[name])
        last = name
        for c, w in zip(form, words):
            if c == "k":
                v = 0
                for n in () if w == "none" else w.split("+"):
                    bit = next((b for b, name2 in BUTTONS.items() if name2 == n), None)
                    if bit is None:
                        f.fail("no button %r" % n)
                    v |= bit
                out += word(v)
            elif c == "s":
                out.append(f.num(w, -128, 127) & 0xFF)
            elif c == "t":
                out.append(f.num(w, 0, 127, "the text", 16))
                if texts[out[-1]] is None:
                    f.fail("text %02X is in [none] of texts.txt" % out[-1])
            elif c == "l":
                out.append(f.num(w, 0, 8, "the line of the menu"))
            else:
                out.append(f.num(w, 0, 255, "a number", 16 if c == "h" else 10))
    if last != "end":
        f.fail("the scripts must end with `end`")
    for f.number, text in seen["lessons"]:
        m = f.match(r"lesson +(\d+) +(\w+)", text, "lesson NUMBER LABEL")
        n = f.num(m[1], 0, 4, "the lesson")
        if m[2] not in labels:
            f.fail("no label %s" % m[2])
        if n in starts:
            f.fail("lesson %d is there twice" % n)
        starts[n] = labels[m[2]]
    if len(starts) != 5:
        f.fail("there are five lessons, 0 to 4")
    if base + len(out) > 0x10000:
        f.fail("%d bytes do not fit into the bank" % len(out))
    return {"lesson_places": b"".join(word(base + starts[i]) for i in range(5)), "lesson_scripts": bytes(out)}
