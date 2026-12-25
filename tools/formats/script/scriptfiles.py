"""The scripts of the field in the ROM and as a tree of files (docs/script.md).

    events/000.txt ... events/FC0.txt       64 events in each, in the order of the ROM
    actions/000.txt ... actions/3C0.txt     64 scripts of objects in each
    names.txt                               names for numbers: `<kind> <number> = <name>`
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (_ROOT, os.path.join(_ROOT, "tools"), os.path.join(_ROOT, "tools", "game"), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile     # noqa: E402
import romdata                  # noqa: E402
import scriptlang as S          # noqa: E402

# bank, language, first number, how many, end of the scripts in the ROM, how far longer ones can go
BANKS = ((0xDE, "event", 0x000, 0x600, 0xFF52, 0x10000), (0xDF, "event", 0x600, 0x600, 0xFFF8, 0x10000), (0xE0, "event", 0xC00, 0x400, 0xDFDE, 0xE000),
         (0xE1, "action", 0x000, 0x400, 0xBACC, 0xC000))
IN_FILE = 0x40
FOLDER = {"event": "events", "action": "actions"}
NAMES = "names.txt"
KINDS = tuple(S.KINDS) + ("flag", "var", "byte")
ITEM_NAMES, MEMBER_NAMES = (0xFA000A, 15, 1, 14), (0xFA0006, 10, 0, 10)         # word with the address of the names, bytes of each, first letter, letters (C0:5EFD)


class FileError(Exception):
    pass


def assets_dir():
    top = os.environ.get(profile.current().var("ASSETS")) or os.path.join(profile.current().root, "assets")
    return os.path.join(top, "script")


def offset(bank, at=0):
    return (bank & 0x3F) << 16 | at


def table(rom, bank, count):
    at = offset(bank)
    if romdata.word(rom, at) != 2 * count:
        raise FileError("the table of bank %02X has not %d words" % (bank, count))
    return [romdata.word(rom, at + 2 * i) for i in range(count)]


# ------------------------------------------------------------------------------------------------ ROM -> files

def names_from(rom):
    """Things and members by the names that the game shows, made fit for a word"""
    out, used = [], set()
    for kind, (word, size, skip, letters), count in (("obj", MEMBER_NAMES, 5), ("item", ITEM_NAMES, 256)):
        first = romdata.table(rom, word)
        for n in range(count):
            raw = rom[first + n * size + skip:first + n * size + skip + letters]
            text = "".join(chr(b) if chr(b).isalnum() and b < 0x7F else "_" if b in (0x20, 0x2D) else "" for b in raw)
            text = re.sub("_+", "_", text).strip("_").lower()
            if text and not text[0].isalpha():
                text = kind + "_" + text
            if text and (kind, text) in used:
                text += "_%02x" % n
            if text:
                used.add((kind, text))
                out.append((kind, n, text))
    return out


def callers(rom):
    """{event: [what of the maps asks for it]}"""
    out = {}
    for m in range(romdata.MAPS - 1):
        _music, event, floors = romdata.floors(rom, m)
        if event is not None:
            out.setdefault(event, []).append("map $%03X" % m)
        for f in floors:
            out.setdefault(f.event, []).append("floor of map $%03X" % m)
        for t in romdata.objects(rom, m):
            if t.kind != 1:
                out.setdefault(t.event, []).append("object of map $%03X" % m)
    return {k: list(dict.fromkeys(v)) for k, v in out.items()}


def bank_lines(rom, spec, names):
    """{file number: lines} of one bank"""
    bank, language, first, count, end, _most = spec
    data = rom[offset(bank):offset(bank) + end]
    begins = table(rom, bank, count)
    items = S.decode(data, 2 * count, end, language)
    places = S.starts(items)
    at_script = {}
    for i, a in enumerate(begins):
        if a not in places:
            raise FileError("%s %03X starts inside a command" % (language, first + i))
        at_script.setdefault(a, []).append(first + i)
    targets = set()
    for _at, i, _lang in S._walk(items):
        if isinstance(i, S.Op):
            targets |= set(i.targets())
    labels, texts, owner, k = {}, {}, None, 0
    letter = language[0]
    for a in sorted(places):
        if a in at_script:
            owner, k = at_script[a][0], 0
        if a in targets:
            if a in at_script:
                texts[a] = "%s%03X" % (letter, owner)
            else:
                k += 1
                texts[a] = "%s%03X_%d" % (letter, owner, k)
            labels[a] = [texts[a]]
    for _at, i, _lang in S._walk(items):
        if isinstance(i, S.Op):
            i.values = {n: (S.Label(texts[v.name]) if v.name in texts else v.name) if isinstance(v, S.Label) else v for n, v in i.values.items()}
    asked = callers(rom) if language == "event" else {}
    files, current = {}, None
    for at, i in items:
        if at in at_script:
            numbers = at_script[at]
            current = files.setdefault(numbers[0] // IN_FILE * IN_FILE, [])
            for n in numbers:
                note = asked.get(n)
                current += ([""] if n == numbers[0] else []) + ["%s $%03X%s" % (language, n, "      # " + ", ".join(note[:6]) + (" ..." if len(note) > 6 else "") if note else "")]
        current += S.show([(at, i)], names, labels)
    for a in sorted(labels):                        # behind the last command, or an event there
        current.append("%s:" % labels[a][0])
    return files


def extract(rom, top):
    os.makedirs(top, exist_ok=True)
    names = S.Names()
    lines = ["# <kind> <number> = <name>; kinds: %s" % ", ".join(KINDS), "# With another name here change it in the scripts, too. A number can always stand for a name.", ""]
    for kind, n, name in names_from(rom):
        if kind == "obj":
            del names.numbers["obj", S.OBJECTS[n]]
        names.add(kind, n, name)
        lines.append("%s %s = %s" % (kind, "$%02X" % n if kind == "item" else n, name))
    write(os.path.join(top, NAMES), lines)
    for spec in BANKS:
        folder = os.path.join(top, FOLDER[spec[1]])
        os.makedirs(folder, exist_ok=True)
        for n, text in bank_lines(rom, spec, names).items():
            write(os.path.join(folder, "%03X.txt" % n), text[1:] if text and not text[0] else text)


def write(path, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


# ------------------------------------------------------------------------------------------------ files -> ROM

def lines_of(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read().split("\n")
    except UnicodeDecodeError:
        raise FileError("%s: no UTF-8 text" % path) from None


def names_of(top):
    names, path = S.Names(), os.path.join(top, NAMES)
    if not os.path.isfile(path):
        return names
    for n, raw in enumerate(lines_of(path), 1):
        text = raw.split("#")[0].strip()
        if not text:
            continue
        m = re.match(r"(\w+)\s+(\S+)\s*=\s*(\S+)$", text)
        try:
            if not m or m[1] not in KINDS:
                raise S.ScriptError("not `<kind> <number> = <name>` with a kind of: %s" % ", ".join(KINDS))
            kind, most = m[1], S.KINDS.get(m[1], 0x100)
            p = S.Param("the number", kind, 0, 16, False)
            v = S.read_value(p, m[2], names, None) if kind in ("flag", "var", "byte") else S.number(m[2], None, "the number")
            if kind not in ("flag", "var", "byte") and not 0 <= v < most:
                raise S.ScriptError("the numbers of %s go from 0 to %d" % (kind, most - 1))
            names.add(kind, v, m[3])
        except S.ScriptError as e:
            raise FileError("%s:%d: %s" % (path, n, e)) from None
    return names


def refuse_strangers(top):
    """A script file that nobody reads would silently do nothing."""
    known = {FOLDER[language]: set() for language in FOLDER}
    for _bank, language, first, count, _end, _most in BANKS:
        known[FOLDER[language]] |= {"%03X.txt" % n for n in range(first, first + count, IN_FILE)}
    for folder, names in sorted(known.items()):
        path = os.path.join(top, folder)
        for name in sorted(os.listdir(path)) if os.path.isdir(path) else ():
            if name.endswith(".txt") and name not in names:
                raise FileError("%s: no file of this name is read" % os.path.join(path, name))


def build(top):
    """{bank: (bytes from the start of the bank, [(offset, offset it leads to)])}: the table of words, then the scripts"""
    refuse_strangers(top)
    names, out = names_of(top), {}
    for bank, language, first, count, _end, most in BANKS:
        folder, items = os.path.join(top, FOLDER[language]), []
        for n in range(first // IN_FILE * IN_FILE, first + count, IN_FILE):
            path = os.path.join(folder, "%03X.txt" % n)
            if not os.path.isfile(path):                # scripts with nothing of their own stand where the first of them does
                continue
            try:
                items += [((path, line), i) for line, i in S.parse(lines_of(path), language, names)]
            except S.ScriptError as e:
                raise FileError("%s:%d: %s" % (path, e.line, e)) from None
        out[bank] = _assemble(items, bank, language, first, count, most)
    return out


def whole_bank(rom, spec, data):
    """The scripts of a bank and behind them the room up to the end of its file, with the bytes of the ROM where it had room, too"""
    bank, _language, _first, _count, end, most = spec
    return data + b"\xFF" * (end - len(data)) + rom[offset(bank, max(end, len(data))):offset(bank) + most]


def _assemble(items, bank, language, first, count, most):
    begins, labels, places, at = {}, {}, [], 2 * count
    for (path, line), i in items:
        try:
            if isinstance(i, int):
                if i in begins:
                    raise S.ScriptError("%s $%03X is there already" % (language, i))
                if not first <= i < first + count:
                    raise S.ScriptError("%s $%03X belongs into another file: this bank has $%03X to $%03X" % (language, i, first, first + count - 1))
                begins[i] = at
            else:
                at = S.layout([(line, i)], at, labels)
        except S.ScriptError as e:
            raise FileError("%s:%d: %s" % (path, e.line or line, e)) from None
    missing = [n for n in range(first, first + count) if n not in begins]
    if missing:
        raise FileError("bank %02X: no %s $%03X%s" % (bank, language, missing[0], " and %d others" % (len(missing) - 1) if len(missing) > 1 else ""))
    if at > most:
        raise FileError("bank %02X: the scripts are %d bytes too long, there is room up to %04X" % (bank, at - most, most - 1))
    out = bytearray(b"".join(begins[n].to_bytes(2, "little") for n in range(first, first + count)))
    places += [(2 * k, begins[first + k]) for k in range(count)]
    for (path, line), i in items:
        if isinstance(i, int):
            continue
        try:
            out += S.assemble([(line, i)], len(out), labels, places)
        except S.ScriptError as e:
            raise FileError("%s:%d: %s" % (path, e.line or line, e)) from None
    return bytes(out), sorted(places)
