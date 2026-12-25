"""How a text of the field is stored (docs/formats/text.md): letters of one byte, codes below $20, and a list of words. Between the bytes and the letters a
person writes: the ROM always packs the words 0 to 9 and every run of spaces, so files hold plain letters and `pack` finds the codes again."""
import re

SPECIAL = {0x22: "“", 0x23: "”", 0x24: "♥", 0x25: "♪", 0x26: "‘", 0x27: "’", 0x2A: "·", 0x2B: "‥", 0x3A: "~", 0x3B: "「", 0x3C: "」", 0x3D: "『", 0x3E: "』", 0x40: "©",
           0x8E: ":", 0x8F: ";", 0x90: "<", 0x91: ">", 0x92: "…", 0x93: "#", 0x94: "+", 0x95: "×", 0x96: "%", 0x97: "↑", 0x98: "→", 0x99: "←", 0x9A: "*", 0x9B: "'", 0x9C: "&"}
CHAR = {c: chr(c) for c in (0x20, 0x21, 0x28, 0x29, 0x2C, 0x2D, 0x2E, 0x2F, 0x3F, *range(0x30, 0x3A), *range(0x41, 0x5B), *range(0x61, 0x7B))}
CHAR.update(SPECIAL)
CODE = {v: k for k, v in CHAR.items()}

# code -> name, how many bytes follow, what it does. A new line of the file follows the codes of BREAKS
CODES = {
    0x00: ("end", 0, "the text waits for the button and is at its end"),
    0x01: ("line", 0, "a new line; written as a new line of the file"),
    0x02: ("wait_line", 0, "waits for the button, then a new line"),
    0x03: ("wait_page", 0, "waits for the button, then a new page"),
    0x04: ("page", 0, "a new page at once"),
    0x05: ("wait", 0, "waits for the button, then goes on; with answers: the player chooses"),
    0x06: ("close", 0, "the end of the text at once"),
    0x07: ("answer", 0, "one more of the last lines is an answer to choose"),
    0x0C: ("pause", 0, "a pause of 10 frames"),
    0x0D: ("pause", 1, "a pause of so many frames"),
    0x18: ("name34", 0, "name of the member in the cell $34; right for the first member only, C0:6049"),
    0x19: ("name35", 0, "name of the member in the cell $35, the same"),
    0x1A: ("item", 0, "name of the thing in the byte 70A7"),
    0x1B: ("nothing", 0, "no effect"),
}
INSERTS = {0: ("result", "the word `result` of the event, up to three digits"), 1: ("number", "the word 7024, up to three digits"),
           2: ("time", "the word `result` in 60ths of a second as minutes, seconds and hundredths"), 3: ("given_name", "the name at 7F:F8B5")}
ENDS = (0x00, 0x06)
BREAKS = (0x02, 0x03, 0x04)
WORDS_BY_CODE = 10              # codes 0E to 17, which the packer uses; {word N} is the code 1C with a word from $10 on
LETTERS = range(0x20, 0xA0)
MAX_SPACES = 0x2C               # as many as a line has room for


class TextError(Exception):
    pass


def length(data, at):
    c = data[at]
    return 2 if c in (0x0B, 0x0D) or 0x1C <= c < 0x20 else 1


def end_of(data, at):
    """Behind the code that ends the text at `at`"""
    while data[at] not in ENDS:
        at += length(data, at)
    return at + 1


# ------------------------------------------------------------------------------------------------ letters <-> bytes

def pack(letters, words):
    """Letters without codes, as the ROM stores them"""
    out, i, n = bytearray(), 0, len(letters)
    while i < n:
        for number, word in words:
            if letters.startswith(word, i):
                out.append(0x0E + number)
                i += len(word)
                break
        else:
            run = 0
            while i + run < n and letters[i + run] == 0x20:
                run += 1
            if run < 2:
                out.append(letters[i])
                i += 1
                continue
            run = min(run, MAX_SPACES)
            out += bytes((6 + run,)) if run <= 4 else bytes((0x0B, run))
            i += run
    return bytes(out)


def usable(words):
    """Words the packer takes: those with a code of their own, the longest first"""
    return sorted(((n, w) for n, w in enumerate(words[:WORDS_BY_CODE]) if len(w) > 1), key=lambda x: (-len(x[1]), x[0]))


def items(data, at, end, words):
    """[(place, kind, value)]: letters as they are read, codes as (code, argument)"""
    out = []
    while at < end:
        c, p = data[at], at
        arg = data[at + 1] if length(data, at) == 2 else None
        at += length(data, at)
        if c >= 0x20:
            out.append((p, "letters", bytes((c,))))
        elif 0x08 <= c <= 0x0A:
            out.append((p, "letters", b" " * (c - 6)))
        elif c == 0x0B:
            out.append((p, "letters", b" " * arg))
        elif 0x0E <= c < 0x18:
            out.append((p, "letters", words[c - 0x0E]))
        else:
            out.append((p, "code", (c, arg)))
    return out


# ------------------------------------------------------------------------------------------------ bytes <-> file

def letter_name(c):
    return CHAR.get(c) or "{letter $%02X}" % c


def token(c, arg):
    if c in CODES or c == 0x0D:
        return "{%s}" % CODES[c][0] if arg is None else "{%s %d}" % (CODES[c][0], arg)
    if c == 0x1C:
        return "{%s}" % INSERTS[arg][0] if arg in INSERTS else "{word %d}" % arg if arg >= 0x10 else "{insert %d}" % arg
    return "{letter $%03X}" % ((c - 0x1C) << 8 | arg)


def show(data, at, end, words, starts=None):
    """The text as lines of a file. `starts`: {place: numbers that begin inside}"""
    out = []

    def close_line():
        if out and out[-1] == " ":
            out[-1] = "{space}"
    for p, kind, value in items(data, at, end, words):
        if starts and p in starts and p != at:
            out.append("{text %s}" % numbers(starts[p]))
        if kind == "letters":
            out += [letter_name(c) for c in value]
        elif value[0] == 0x01:
            close_line()
            out.append("\n")
        else:
            out.append(token(*value))
            if value[0] in BREAKS:
                out.append("\n")
    close_line()
    return "".join(out)


def numbers(ns):
    ns, out, i = sorted(ns), [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append("$%03X" % ns[i] if i == j else "$%03X-$%03X" % (ns[i], ns[j]))
        i = j + 1
    return " ".join(out)


def value(text, what, low, high):
    try:
        v = int(text[1:], 16) if text.startswith("$") else int(text, 10)
    except ValueError:
        raise TextError("`%s` is no number" % text)
    if not low <= v <= high:
        raise TextError("%s: %d to %d are possible, not %s" % (what, low, high, text))
    return v


def read_numbers(text):
    out = []
    for part in text.split():
        a, dash, b = part.partition("-")
        first = value(a, "number of a text", 0, 0xFFF)
        last = value(b, "number of a text", 0, 0xFFF) if dash else first
        if last < first:
            raise TextError("`%s`: the second number is lower than the first" % part)
        out += range(first, last + 1)
    if not out:
        raise TextError("a number of a text is missing")
    return out


NAMES = {name: (c, args) for c, (name, args, _w) in CODES.items() if c not in (0x01, 0x0C, 0x0D)}
INSERT_NAMES = {name: n for n, (name, _w) in INSERTS.items()}


def read_token(text, words=()):
    """What stands in {}: ("letters", bytes) or ("code", bytes, code) or ("start", numbers)"""
    name, _s, arg = text.strip().partition(" ")
    arg = arg.strip()
    if name == "text":
        return "start", read_numbers(arg)
    if name == "pause":
        return "code", bytes((0x0D, value(arg, "pause", 1, 255))) if arg else b"\x0C", 0x0C
    if name == "letter":
        v = value(arg, "letter", 0x20, 0x3FF)
        if v not in LETTERS:
            raise TextError("letter $%02X: there are pictures and widths for $20 to $9F only" % v)
        return "letters", bytes((v,))
    if name == "word":
        v = value(arg, "word", 0x10, 0x7F)
        if not words[v:v + 1] or not words[v]:
            raise TextError("{word %d}: words.txt has no such word" % v)
        return "code", bytes((0x1C, v)), 0x1C
    if name == "insert":
        return "code", bytes((0x1C, value(arg, "insert", 4, 9))), 0x1C
    if arg:
        raise TextError("{%s} takes no value" % name if name in NAMES or name in INSERT_NAMES or name == "space" else "{%s}: there is no such code" % name)
    if name == "space":
        return "letters", b" "
    if name in NAMES:
        return "code", bytes((NAMES[name][0],)), NAMES[name][0]
    if name in INSERT_NAMES:
        return "code", bytes((0x1C, INSERT_NAMES[name])), 0x1C
    raise TextError("{%s}: there is no such code" % name)


def letter(ch):
    if ch in CODE:
        return CODE[ch]
    raise TextError("no letter `%s` in this character set%s" % (ch, {'"': ": write “ or ”", "\t": ": a tab"}.get(ch, "")))


def read(lines, words):
    """lines: [(number of the line, text)] of one text -> bytes, {place inside: numbers}"""
    out, run, starts, last, broken, at_end = bytearray(), bytearray(), {}, None, True, False
    packer = usable(words)

    def flush():
        nonlocal at_end
        if run:
            out.extend(pack(bytes(run), packer))
            run.clear()
    for k, (row, line) in enumerate(lines):
        try:
            if k and not broken:
                flush()
                out.append(0x01)
                at_end = False
            broken = False
            for part in re.split(r"(\{[^{}]*\})", line):
                if not part:
                    continue
                if part[0] == "{" and part[-1] == "}":
                    got = read_token(part[1:-1], words)
                    if got[0] == "letters":
                        run.extend(got[1])
                        broken = at_end = False
                    elif got[0] == "start":
                        flush()
                        starts.setdefault(len(out), []).extend(got[1])
                    else:
                        flush()
                        out.extend(got[1])
                        at_end, broken = got[2] in ENDS, got[2] in BREAKS
                else:
                    if "{" in part or "}" in part:
                        raise TextError("a brace without its partner")
                    run.extend(letter(ch) for ch in part)
                    broken = at_end = False
        except TextError as e:
            raise TextError("line %d: %s" % (row, e))
        last = row
    flush()
    if not at_end:
        raise TextError("line %s: the text has no {end} or {close} at its end" % last)
    if any(p >= len(out) for p in starts):
        raise TextError("line %s: {text ...} stands behind the end of the text" % last)
    return bytes(out), starts
