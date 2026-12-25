"""letters.txt: width and picture of the two sets of letters that the pages use beside the big one of the texts (module text)."""
import menufile as F
from snesdis import profile             # noqa: F401  (it finds the toolkit)

PIXELS = ".#+o"
FIRST, COUNT = 0x20, 128
# set -> range of the widths, range of the pictures, lines of a letter, what
SETS = {
    "menu": ("menu_widths", "menu_letters", 12, "the letters of the pages; what is drawn stands in the middle of 8 dots"),
    "small": ("small_widths", "small_letters", 8, "the letters of the explanations below the lists; the next letter begins `width` dots further"),
}
HEAD = ["; Width in dots and picture of the letters, 8 dots wide: . nothing, # the letter, + and o the two other colours. The game adds a dark edge.",
        "; `[SET NUMBER]`; the number is that of the letter in the texts, hexadecimal."]


def letters_out(data):
    out = list(HEAD)
    for name, (widths, pictures, lines, what) in SETS.items():
        out += ["", "; %s: %s" % (name, what)]
        for n in range(COUNT):
            c, at = FIRST + n, n * 2 * lines
            out += ["", "[%s %02X]%s" % (name, c, "  ; " + F.LETTER[c] if c in F.LETTER and c != 0x20 else ""), "width %d" % data[widths][n]]
            rows = [data[pictures][at + 2 * y:at + 2 * y + 2] for y in range(lines)]
            out += ["".join(PIXELS[(a >> 7 - x & 1) | (b >> 7 - x & 1) << 1] for x in range(8)) for a, b in rows]
    return out


def letters_in(path):
    """{range: bytes}"""
    f, seen = F.Lines(path), {}
    for name, at, body in f.sections():
        f.number = at
        m = f.match(r"(%s) ([0-9A-F]{2})" % "|".join(SETS), name, "[menu 41] or [small 41]")
        c, lines = f.num(m[2], FIRST, FIRST + COUNT - 1, "the letter", 16), SETS[m[1]][2]
        if (m[1], c) in seen:
            f.fail("the letter %02X of %s is there twice" % (c, m[1]))
        if len(body) != lines + 1:
            f.fail("a letter of %s has its width and %d lines, not %d" % (m[1], lines, len(body) - 1))
        f.number = body[0][0]
        width, picture = f.num(f.match(r"width (\d+)", body[0][1], "width 8")[1], 0, 8, "the width"), bytearray()
        for f.number, text in body[1:]:
            if len(text) != 8 or text.strip(PIXELS):
                f.fail("a line has 8 signs out of %s" % PIXELS)
            points = [PIXELS.index(s) for s in text]
            picture += bytes(sum((v >> plane & 1) << 7 - x for x, v in enumerate(points)) for plane in (0, 1))
        seen[m[1], c] = (width, bytes(picture))
    out = {}
    for name, (widths, pictures, _lines, _what) in SETS.items():
        missing = [c for c in range(FIRST, FIRST + COUNT) if (name, c) not in seen]
        if missing:
            f.fail("no letter %s of %s" % (" ".join("%02X" % c for c in missing), name))
        got = [seen[name, c] for c in range(FIRST, FIRST + COUNT)]
        out[widths], out[pictures] = bytes(w for w, _p in got), b"".join(p for _w, p in got)
    return out
