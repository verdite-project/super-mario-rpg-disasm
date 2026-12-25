"""The texts of the field in the ROM and as a tree of files (docs/formats/text.md).

    000.txt 200.txt ... E00.txt     512 numbers in each: a block of the ROM
    words.txt                       the list of words that texts are packed with
    letters.txt                     width and picture of each letter
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (_ROOT, os.path.join(_ROOT, "tools"), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile     # noqa: E402
import textcodes as T           # noqa: E402

OFFSETS = 0xF7E000              # a word for each of the 4,096 texts, from the start of its block (C0:57FD)
BLOCK = 0x200
# bank, blocks, end of the last text in the ROM, how far longer ones can go. A bank starts with a word for each block
BANKS = ((0xE2, 4, 0xFCDD, 0x10000), (0xE3, 2, 0xF2D5, 0x10000), (0xE4, 2, 0x8FE8, 0x9000))
WORDS, STRINGS, WORDS_END, WORD_COUNT = 0xE49000, 0xE49100, 0xE49280, 128
WIDTHS, PICTURES, LETTER_BYTES = 0xE49280, 0xF7C000, 48
PIXELS = ".#+o"
# file of the build -> address, bytes
PARTS = {"texts_e2.bin": (0xE20000, 0x10000), "texts_e3.bin": (0xE30000, 0x10000), "texts_e4.bin": (0xE40000, 0x9000), "words.bin": (WORDS, 0x280),
         "widths.bin": (WIDTHS, len(T.LETTERS)), "letters.bin": (PICTURES, len(T.LETTERS) * LETTER_BYTES), "offsets.bin": (OFFSETS, 0x2000)}


class FileError(Exception):
    pass


def assets_dir():
    top = os.environ.get(profile.current().var("ASSETS")) or os.path.join(profile.current().root, "assets")
    return os.path.join(top, "text")


def off(address):
    return address & 0x3FFFFF


def word(rom, at):
    return rom[at] | rom[at + 1] << 8


def put_word(data, at, v):
    data[at:at + 2] = bytes((v & 0xFF, v >> 8))


def blocks(rom):
    """[(first number, bank, start, end)] in the ROM"""
    out = []
    for bank, count, end, _room in BANKS:
        base = off(bank << 16)
        if word(rom, base) != 2 * count:
            raise FileError("bank %02X does not begin with %d words" % (bank, count))
        at = [word(rom, base + 2 * i) for i in range(count)] + [end]
        out += [(BLOCK * (len(out) + i), bank, base + at[i], base + at[i + 1]) for i in range(count)]
    return out


def words(rom):
    """The list of words; empty: the number leads behind the last word"""
    out, last = [], word(rom, off(WORDS) + 2 * (WORD_COUNT - 1))
    for i in range(WORD_COUNT):
        at = word(rom, off(WORDS) + 2 * i)
        out.append(bytes(rom[off(STRINGS) + at:rom.index(b"\0", off(STRINGS) + at)]) if at < last else b"")
    return out


# ------------------------------------------------------------------------------------------------ ROM -> files

HEAD = """=# The texts $%03X to $%03X; docs/formats/text.md. A line with = in front begins the text of these numbers, =# is a remark.
=# Codes stand in {}: %s. Every text ends with {end} or {close}. `none`: these numbers have no text.
"""


def show_block(rom, first, start, end, vocabulary):
    at = {}
    for i in range(BLOCK):
        at.setdefault(start + word(rom, off(OFFSETS) + 2 * (first + i)), []).append(first + i)
    if max(at) > end:
        raise FileError("a text of the block $%03X begins behind its end" % first)
    none = at.pop(end, None)
    out, p = [HEAD % (first, first + BLOCK - 1, " ".join("{%s}" % n for n in [c[0] for k, c in T.CODES.items() if k not in (1, 0x0C, 0x0D, 0x1B)] + [i[0] for i in T.INSERTS.values()] + ["pause", "pause N", "space", "word N"]))], start
    while p < end:
        # up to the first start that lies behind an end of a text
        stop = p
        while True:
            stop = T.end_of(rom, stop)
            if stop in at or stop >= end:
                break
        if p not in at or stop > end:
            raise FileError("no text begins at %06X" % (p | 0xC00000))
        body = T.show(rom, p, stop, vocabulary, at)
        raw, starts = T.read(list(enumerate(body.split("\n"))), vocabulary)
        if raw != rom[p:stop] or starts != {q - p: at[q] for q in at if p < q < stop}:
            raise FileError("the text at %06X is packed in another way than this codec does it" % (p | 0xC00000))
        out.append("\n=== %s\n%s\n" % (T.numbers(at[p]), body))
        p = stop
    if none:
        out.append("\n=== %s none\n" % T.numbers(none))
    return "".join(out)


def show_words(vocabulary):
    out = ["=# The words texts are packed with. 0 to 9 take one byte in a text and are used wherever they stand; 16 to 127 stand as {word N}, two bytes. No code reaches 10 to 15.\n"
           "=# A word may not be longer than all of them fit into %d bytes, one more for each.\n" % (WORDS_END - STRINGS)]
    out += ['%d "%s"\n' % (i, "".join(T.letter_name(c) for c in w)) for i, w in enumerate(vocabulary) if w]
    free = [i for i, w in enumerate(vocabulary) if not w]
    return "".join(out + ["%d-%d none\n" % (free[0], free[-1])] if free == list(range(free[0], WORD_COUNT)) else out + ["%d none\n" % i for i in free])


def picture_name(c):
    return "(space)" if c == 0x20 else T.CHAR.get(c, "-")


def show_letters(rom):
    out = ["=# Width in pixels and picture of each letter, 16 by 12: . nothing, # the letter, + and o the two other colours. The game adds a dark edge and one free pixel.\n"]
    for n, c in enumerate(T.LETTERS):
        at = off(PICTURES) + n * LETTER_BYTES
        out.append("\n=== $%02X %s width %d\n" % (c, picture_name(c), rom[off(WIDTHS) + n]))
        for y in range(12):
            row = [(rom[at + 24 * col + 2 * y] >> 7 - x & 1) | (rom[at + 24 * col + 2 * y + 1] >> 7 - x & 1) << 1 for col in range(2) for x in range(8)]
            out.append("".join(PIXELS[v] for v in row) + "\n")
    return "".join(out)


def extract(rom, top):
    vocabulary = words(rom)
    files = {"%03X.txt" % first: show_block(rom, first, start, end, vocabulary) for first, _bank, start, end in blocks(rom)}
    files["words.txt"], files["letters.txt"] = show_words(vocabulary), show_letters(rom)
    os.makedirs(top, exist_ok=True)
    for name, text in files.items():
        with open(os.path.join(top, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


# ------------------------------------------------------------------------------------------------ files -> ROM

def load(top, name):
    try:
        with open(os.path.join(top, name), encoding="utf-8-sig") as f:
            return f.read().split("\n")
    except OSError:
        raise FileError("%s: the file is missing" % name)
    except UnicodeDecodeError:
        raise FileError("%s: the file is not UTF-8" % name)


def sections(name, lines):
    """[(line, header, [(line, text)])] without remarks and without empty lines at the end of a text"""
    out = []
    for row, line in enumerate(lines, 1):
        line = line.rstrip("\r")
        if line.startswith("=#"):
            continue
        if line.startswith("="):
            out.append((row, line.strip("= \t"), []))
        elif out:
            out[-1][2].append((row, line))
        elif line.strip():
            raise FileError("%s:%d: text in front of the first line with =" % (name, row))
    for _r, _h, body in out:
        while body and not body[-1][1].strip():
            body.pop()
    return out


def refuse_strangers(top):
    """A text file that nobody reads would silently do nothing."""
    known = {"%03X.txt" % (BLOCK * i) for i in range(sum(b[1] for b in BANKS))} | {"words.txt", "letters.txt"}
    for name in sorted(os.listdir(top)) if os.path.isdir(top) else ():
        if name.endswith(".txt") and name not in known:
            raise FileError("%s: no file of this name is read" % name)


def read_block(top, first, vocabulary):
    """-> data, {number: offset}"""
    name = "%03X.txt" % first
    data, at, none = bytearray(), {}, []

    def give(row, ns, place):
        for n in ns:
            if not first <= n < first + BLOCK:
                raise FileError("%s:%d: text $%03X does not belong into this file" % (name, row, n))
            if n in at or n in none:
                raise FileError("%s:%d: text $%03X is there twice" % (name, row, n))
            if place is None:
                none.append(n)
            else:
                at[n] = place
    for row, header, body in sections(name, load(top, name)):
        try:
            empty = header.endswith("none")
            ns = T.read_numbers(header[:-4] if empty else header)
            if empty:
                if body:
                    raise T.TextError("`none` has no text")
                give(row, ns, None)
                continue
            if not body:
                raise T.TextError("the text is empty; it needs {end} or {close} at least")
            raw, starts = T.read(body, vocabulary)
        except T.TextError as e:
            raise FileError("%s:%s" % (name, str(e)[5:] if str(e).startswith("line ") else "%d: %s" % (row, e)))
        give(row, ns, len(data))
        for place, inner in starts.items():
            give(row, inner, len(data) + place)
        data += raw
    for n in none:
        at[n] = len(data)
    missing = [n for n in range(first, first + BLOCK) if n not in at]
    if missing:
        raise FileError("%s: no text for %s" % (name, T.numbers(missing)))
    return bytes(data), at


def read_words(top):
    out = {}
    for row, line in enumerate(load(top, "words.txt"), 1):
        if line.startswith("=#") or not line.strip():
            continue
        m = re.match(r"(\d+)(?:-(\d+))? none\s*$", line)
        if m and int(m[1]) <= int(m[2] or m[1]) < WORD_COUNT and not any(i in out for i in range(int(m[1]), int(m[2] or m[1]) + 1)):
            out.update(dict.fromkeys(range(int(m[1]), int(m[2] or m[1]) + 1), b""))
            continue
        m = re.match(r'(\d+) "(.+)"\s*$', line)
        if not m or int(m[1]) >= WORD_COUNT or int(m[1]) in out:
            raise FileError('words.txt:%d: a number from 0 to %d, each once, and the word in "" or `none`' % (row, WORD_COUNT - 1))
        try:
            w = b"".join(T.read_token(p[1:-1])[1] if p[0] == "{" else bytes(T.letter(c) for c in p) for p in re.split(r"(\{letter [^{}]*\})", m[2]) if p)
        except T.TextError as e:
            raise FileError("words.txt:%d: %s" % (row, e))
        out[int(m[1])] = w
    if len(out) != WORD_COUNT:
        raise FileError("words.txt: %d words are missing" % (WORD_COUNT - len(out)))
    return [out[i] for i in range(WORD_COUNT)]


def build_words(rom, vocabulary):
    data = bytearray(rom[off(WORDS):off(WORDS_END)])
    at, seen, base = 0, {}, STRINGS - WORDS
    for i, w in enumerate(vocabulary):
        if w and w not in seen:
            if base + at + len(w) + 1 > len(data):
                raise FileError("words.txt: the words need more than the %d bytes there are" % (WORDS_END - STRINGS))
            seen[w] = at
            data[base + at:base + at + len(w) + 1] = w + b"\0"
            at += len(w) + 1
        put_word(data, 2 * i, seen[w] if w else 0xFFFF)
    for i, w in enumerate(vocabulary):
        if not w:
            put_word(data, 2 * i, at)
    return bytes(data)


def read_letters(top):
    widths, pictures = {}, {}
    for row, header, body in sections("letters.txt", load(top, "letters.txt")):
        m = re.match(r"\$([0-9A-F]{2}) (.*) width (\d+)$", header)
        c = int(m[1], 16) if m else -1
        if c not in T.LETTERS or c in widths:
            raise FileError("letters.txt:%d: `=== $NN letter width N`, each of $20 to $9F once" % row)
        if m[2].strip() != picture_name(c):
            raise FileError("letters.txt:%d: $%02X is the letter %s; its picture can change, its number cannot" % (row, c, picture_name(c)))
        if int(m[3]) > 15:
            raise FileError("letters.txt:%d: a letter is at most 15 pixels wide" % row)
        rows = [t for _r, t in body]
        if len(rows) != 12 or any(len(t) != 16 or t.strip(PIXELS) for t in rows):
            raise FileError("letters.txt:%d: the picture has 12 lines of 16 signs out of %s" % (row, PIXELS))
        widths[c] = int(m[3])
        pictures[c] = b"".join(bytes(sum((PIXELS.index(t[8 * col + x]) >> plane & 1) << 7 - x for x in range(8)) for plane in range(2)) for col in range(2) for t in rows)
    if len(widths) != len(T.LETTERS):
        raise FileError("letters.txt: %d letters are missing" % (len(T.LETTERS) - len(widths)))
    return bytes(widths[c] for c in T.LETTERS), b"".join(pictures[c] for c in T.LETTERS)


def build(rom, top):
    """{file of PARTS: bytes}"""
    refuse_strangers(top)
    vocabulary = read_words(top)
    out, table, number = {"words.bin": build_words(rom, vocabulary)}, bytearray(2 * 8 * BLOCK), 0
    for bank, count, end, room in BANKS:
        data = bytearray(2 * count)
        for i in range(count):
            put_word(data, 2 * i, len(data))
            body, at = read_block(top, number, vocabulary)
            data += body
            for n, place in at.items():
                if place > 0xFFFF:
                    raise FileError("%03X.txt: more than 64 KB" % number)
                put_word(table, 2 * n, place)
            number += BLOCK
        if len(data) > room:
            raise FileError("bank %02X: the texts $%03X to $%03X are %d bytes too long (%d more than in the ROM fit)"
                            % (bank, number - count * BLOCK, number - 1, len(data) - room, room - end))
        base = off(bank << 16)
        data += b"\0" * (end - len(data)) + rom[base + max(end, len(data)):base + room]
        out["texts_%02x.bin" % bank] = bytes(data)
    out["offsets.bin"] = bytes(table)
    out["widths.bin"], out["letters.bin"] = read_letters(top)
    for name, (_a, size) in PARTS.items():
        if len(out[name]) != size:
            raise FileError("%s has %d bytes instead of %d" % (name, len(out[name]), size))
    return out
