"""The world map and the course of the mine cart: bytes <-> lines of a file (docs/formats/menu.md)."""
from menufile import Lines, MenuError, signed, u16, word

AREAS, WAYS, FLAGS = 10, ("right", "down", "left", "up"), 0x7045
KINDS = {1: "coin", 2: "mushroom"}
HEAD_WORLD = """; The world map (docs/formats/menu.md). `area`: its tile map (maps/world_area_N.txt; 8 is maps/world_unread.txt, which no area has), how far the picture is moved, and how many of the points below are its own, in order.
; A point: `at` on the picture; `shown` when this flag is set; either `event`, the script that a button starts, or `leads`, the point of another area to go to,
; by a flag; the ways: a point of the same area `if` a flag is set; `great`: where it is on the great map of the flight."""


def flag_out(v):
    return "f%04X.%d" % (FLAGS + (v >> 3), v & 7)


def flag_in(f, text):
    m = f.match(r"f([0-9A-F]{4})\.([0-7])", text, "a flag, f7045.0 to f7084.7")
    v = (int(m[1], 16) - FLAGS) * 8 + int(m[2])
    if not 0 <= v < 0x200:
        f.fail("the world map knows the flags f7045.0 to f7084.7, not %s" % text)
    return v


def world_out(data, names):
    areas, counts, points, great = (data[n] for n in ("world_areas", "world_counts", "world_points", "great_places"))
    out = [HEAD_WORLD, "", "[areas]"]
    for i in range(16):
        if i < AREAS:
            m, x, y = areas[3 * i:3 * i + 3]
            out.append("area %d  map %d  shift %d,%d  points %d" % (i, m, signed(x), signed(y), counts[i]))
        else:
            out.append("area %d  points %d" % (i, counts[i]))
    out.append("rest %s   ; behind the areas; an area 10 would begin with them" % areas[3 * AREAS:].hex(" ").upper())
    for i in range(len(points) // 16):
        p = points[16 * i:16 * i + 16]
        flag, what = u16(p, 2), u16(p, 4)
        if flag & 0xBE00 or (what & 0xFE00 if flag & 0x4000 else p[6:8] != b"\xff\xff" or what & 0xF000):
            raise MenuError("point %d is not as expected" % i)
        out += ["", "[point %d]   ; %s" % (i, names.get(i, "")), "at %d,%d" % (p[0], p[1]), "shown %s" % flag_out(flag & 0x1FF),
                "leads %d if %s else %d" % (p[6], flag_out(what), p[7]) if flag & 0x4000 else "event %03X" % what]
        for k, name in enumerate(WAYS):
            v = u16(p, 8 + 2 * k)
            if v != 0xFFFF:
                out.append("%s %d if %s" % (name, v >> 9, flag_out(v & 0x1FF)))
        out.append("great %d,%d" % tuple(great[2 * i:2 * i + 2]))
    return out


def world_in(path):
    f = Lines(path)
    areas, counts, points, great, seen, rest = [None] * AREAS, [None] * 16, bytearray(), bytearray(), set(), None
    ways = []
    for name, line, rows in f.sections():
        f.number = line
        if name == "areas":
            for f.number, text in rows:
                if text.startswith("rest"):
                    rest = bytes(f.num(t, 0, 255, "a byte", 16) for t in text.split()[1:])
                    continue
                m = f.match(r"area +(\d+)(?: +map +(\d+) +shift +(-?\d+),(-?\d+))? +points +(\d+)", text, "area NUMBER map NUMBER shift X,Y points NUMBER")
                n = f.num(m[1], 0, 15, "the area")
                if counts[n] is not None:
                    f.fail("area %d is there twice" % n)
                if (m[2] is None) == (n < AREAS):
                    f.fail("the areas 0 to %d have a map, the others have none" % (AREAS - 1))
                counts[n] = f.num(m[5], 0, 16, "the points")
                if n < AREAS:
                    if m[2] == "7":
                        f.fail("map 7 is the letters and the frame; the land of an area is 0 to 6, or 8, the one without use")
                    areas[n] = bytes((f.num(m[2], 0, 8, "the map"), f.num(m[3], -128, 127, "the shift") & 0xFF, f.num(m[4], -128, 127, "the shift") & 0xFF))
            continue
        m = f.match(r"point +(\d+)", name, "[areas] or [point NUMBER]")
        number = int(m[1])
        if number != len(points) // 16 or number > 63:
            f.fail("the points stand in order, 0 to 63 at most; here comes %d" % (len(points) // 16))
        got = {}
        for f.number, text in rows:
            key, _, value = text.partition(" ")
            if key in got:
                f.fail("%s is there twice" % key)
            got[key] = (f.number, value.strip())
        f.number = line
        extra = set(got) - {"at", "shown", "event", "leads", "great", *WAYS}
        if extra or not {"at", "shown", "great"} <= set(got) or ("event" in got) == ("leads" in got):
            f.fail("a point has: at, shown, event or leads, great, and perhaps right, down, left, up" + ("; not %s" % ", ".join(sorted(extra)) if extra else ""))

        def pair(key):
            f.number, text = got[key]
            m = f.match(r"(\d+),(\d+)", text, "%s X,Y" % key)
            return bytes((f.num(m[1], 0, 255, "x"), f.num(m[2], 0, 255, "y")))
        p = bytearray(pair("at"))
        great += pair("great")
        f.number, text = got["shown"]
        p += word(flag_in(f, text) | (0x4000 if "leads" in got else 0))
        if "event" in got:
            f.number, text = got["event"]
            p += word(f.num(text, 0, 0xFFF, "the event", 16)) + b"\xff\xff"
        else:
            f.number, text = got["leads"]
            m = f.match(r"(\d+) +if +(\S+) +else +(\d+)", text, "leads POINT if FLAG else POINT")
            p += word(flag_in(f, m[2])) + bytes((f.num(m[1], 0, 63, "the point"), f.num(m[3], 0, 63, "the point")))
            ways += [(f.number, int(m[1]), None), (f.number, int(m[3]), None)]
        for k in WAYS:
            if k in got:
                f.number, text = got[k]
                m = f.match(r"(\d+) +if +(\S+)", text, "%s POINT if FLAG" % k)
                p += word(f.num(m[1], 0, 63, "the point") << 9 | flag_in(f, m[2]))
                ways.append((f.number, int(m[1]), number))
            else:
                p += b"\xff\xff"
        points += p
    f.number = 0
    if None in areas or None in counts or rest is None or len(rest) != 2:
        f.fail("[areas] has a line for each area, 0 to 15, and `rest` with two bytes")
    total = len(points) // 16
    if sum(counts) != total:
        f.fail("the areas have %d points together, but there are %d" % (sum(counts), total))
    area = [a for a, n in enumerate(counts) for _i in range(n)]
    for f.number, to, start in ways:
        if to >= total:
            f.fail("there is no point %d" % to)
        if start is not None and area[to] != area[start]:
            f.fail("point %d is in area %d, not in area %d; a way stays in its area" % (to, area[to], area[start]))
    return {"world_areas": b"".join(areas) + rest, "world_counts": bytes(counts), "world_points": bytes(points), "great_places": bytes(great)}


HEAD_COURSE = """; The course of the mine cart (docs/formats/menu.md).
; [mushrooms 1] and [mushrooms 3]: column and row of the fields of cart_rails_1.txt and cart_rails_3.txt, eight; 0,0 is none.
; [things 2] and [things 4]: `end`: how long the part is; then what comes, by the place of the cart: a coin or a mushroom, how many, and their height.
; [screens ...]: the pictures of 16 x 16 fields (cart_screens.txt) that follow each other; `back` is the layer behind."""
PARTS = ("screens 2", "screens 2 back", "screens 4")


def course_out(d):
    at = [u16(d, i) for i in range(0, 12, 2)]
    if at[0] != 12 or at != sorted(at) or at[1] != 12 + 32:
        raise MenuError("the course begins in another way")
    out = [HEAD_COURSE]
    for k, part in enumerate((1, 3)):
        out += ["", "[mushrooms %d]" % part] + ["%d,%d" % (d[i], d[i + 1]) for i in range(12 + 16 * k, 28 + 16 * k, 2)]
    for k, part in ((1, 2), (2, 4)):
        i = at[k]
        out += ["", "[things %d]" % part, "end %04X" % u16(d, i)]
        i += 2
        while u16(d, i) != 0xFFFF:
            out.append("%04X %s %d height %d" % (u16(d, i), KINDS[d[i + 2]], d[i + 3], d[i + 4]))
            i += 5
        if i + 2 != at[k + 1]:
            raise MenuError("something stands behind the things of part %d" % part)
    for k, name in enumerate(PARTS):
        s = d[at[3 + k]:(at + [len(d)])[4 + k]]
        out += ["", "[%s]" % name] + [" ".join("%d" % v for v in s[i:i + 16]) for i in range(0, len(s), 16)]
    return out


def course_in(path):
    f = Lines(path)
    got = {name: (line, rows) for name, line, rows in f.once()}
    want = ["mushrooms 1", "mushrooms 3", "things 2", "things 4", *PARTS]
    if sorted(got) != sorted(want):
        f.fail("the file has the sections %s" % ", ".join("[%s]" % n for n in want))
    body = []
    for name in want:
        f.number, rows = got[name]
        out = bytearray()
        if name.startswith("mushrooms"):
            if len(rows) != 8:
                f.fail("[%s] has eight places" % name)
            for f.number, text in rows:
                m = f.match(r"(\d+),(\d+)", text, "COLUMN,ROW")
                out += bytes((f.num(m[1], 0, 63, "the column"), f.num(m[2], 0, 63, "the row")))
        elif name.startswith("things"):
            if not rows or not rows[0][1].startswith("end "):
                f.fail("[%s] begins with `end`" % name)
            f.number = rows[0][0]
            last = -1
            out += word(f.num(rows[0][1].split()[1], 0, 0xFFFE, "the end", 16))
            for f.number, text in rows[1:]:
                m = f.match(r"([0-9A-F]{4}) +(coin|mushroom) +(\d+) +height +(\d+)", text, "PLACE coin|mushroom HOW MANY height NUMBER")
                at = f.num(m[1], 0, 0xFFFE, "the place", 16)
                if at < last:
                    f.fail("the things stand in the order of their places")
                last = at
                out += word(at) + bytes((1 if m[2] == "coin" else 2, f.num(m[3], 1, 255, "how many"), f.num(m[4], 0, 255, "the height")))
            out += b"\xff\xff"
        else:
            for f.number, text in rows:
                out += bytes(f.num(t, 0, 15, "a picture") for t in text.split())
            if not 1 <= len(out) <= 256:
                f.fail("[%s] has %d pictures; 1 to 256 are possible" % (name, len(out)))
        body.append(bytes(out))
    parts = [body[0] + body[1], *body[2:]]
    at, table = 12, b""
    for p in parts:
        table += word(at)
        at += len(p)
    if at > 0x1000:
        f.fail("the course has %d bytes; there is room for 4096" % at)
    return table + b"".join(parts)
