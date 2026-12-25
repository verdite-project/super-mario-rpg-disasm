"""Tests of the codec of the texts with edited files.

    python tools/formats/text/selftest.py errors    wrong edits are refused with file and line, right ones are taken
    python tools/formats/text/selftest.py longer    every text gets longer where its bank has room; all other texts stay what they were
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import textfiles as F           # noqa: E402
import textcodes as T           # noqa: E402
from snesdis import profile     # noqa: E402


def text_of(rom, number, out=None):
    """The bytes of a text, from the ROM or from what `build` gave"""
    bank, count, _e, _r = next(b for i, b in enumerate(F.BANKS) if number // F.BLOCK < sum(x[1] for x in F.BANKS[:i + 1]))
    first = sum(b[1] for b in F.BANKS if b[0] < bank)
    data = out["texts_%02x.bin" % bank] if out else rom[F.off(bank << 16):F.off(bank << 16) + 0x10000]
    table = out["offsets.bin"] if out else rom[F.off(F.OFFSETS):F.off(F.OFFSETS) + 0x2000]
    at = F.word(data, 2 * (number // F.BLOCK - first)) + F.word(table, 2 * number)
    return data[at:T.end_of(data, at)]


def errors(rom):
    with tempfile.TemporaryDirectory() as top:
        F.extract(rom, top)

        # (file, what is replaced, by what, part of the message or None: is taken)
        with open(os.path.join(top, "E00.txt"), encoding="utf-8") as f:
            whole = f.read()
        first = whole[whole.index("=== "):whole.index("\n===", whole.index("=== ") + 4)]
        title = first.split("\n", 1)[0]
        own = title.split()[1].split("-")[0]
        cases = [
            ("E00.txt", first, title + "\nA\tB{end}", "a tab"), ("E00.txt", first, title + "\nA \"B\"{end}", "write “"), ("E00.txt", first, title + "\nÄ{end}", "no letter"),
            ("E00.txt", first, title + "\nA", "no {end}"), ("E00.txt", first, title + "\nA{end}\nB", "no {end}"), ("E00.txt", first, title, "the text is empty"),
            ("E00.txt", first, title + "\n{stop}{end}", "no such code"), ("E00.txt", first, title + "\n{item 3}{end}", "takes no value"),
            ("E00.txt", first, title + "\n{pause 0}{end}", "1 to 255"), ("E00.txt", first, title + "\n{pause 256}{end}", "1 to 255"), ("E00.txt", first, title + "\n{pause x}{end}", "is no number"),
            ("E00.txt", first, title + "\n{insert 10}{end}", "4 to 9"), ("E00.txt", first, title + "\n{word 9}{end}", "16 to 127"), ("E00.txt", first, title + "\n{word 100}{end}", "no such word"),
            ("E00.txt", first, title + "\n{letter $A0}{end}", "$20 to $9F"), ("E00.txt", first, title + "\nA {end", "a brace"), ("E00.txt", first, title + "\nA } B{end}", "a brace"),
            ("E00.txt", first, title + "\nA{end}{text $E01}", "behind the end"), ("E00.txt", first, "=== $1000\nA{end}", "0 to 4095"),
            ("E00.txt", first, "=== $DFF\nA{end}", "does not belong"), ("E00.txt", first, "===\nA{end}", "missing"), ("E00.txt", first, "=== $E05-$E02\nA{end}", "lower"),
            ("E00.txt", first, "", "no text for"), ("E00.txt", first, first + "\n\n" + first, "twice"), ("E00.txt", first, title + " none\nA{end}", "`none` has no text"),
            ("E00.txt", first, title + "\n" + "A" * 200 + "{end}", "bytes too long"), ("E00.txt", "=# The", "hello\n=# The", "in front of the first"),
            ("words.txt", '0 "', '0 ""\n1 "', "a number from 0"), ("words.txt", '0 "', '200 "', "a number from 0"), ("words.txt", '0 "', '=# "', "missing"),
            ("words.txt", '0 "', '0 "' + "x" * 400, "need more"), ("words.txt", '0 "', '0 "ß', "no letter"),
            ("letters.txt", "width 4", "width 16", "at most 15"), ("letters.txt", "=== $20", "=== $1F", "each of"), ("letters.txt", "................\n", "...\n", "12 lines"),
            ("letters.txt", "=== $41 A", "=== $41 B", "$41 is the letter A"),
            ("letters.txt", "................\n", "................\n................\n", "12 lines"), ("letters.txt", "................", "...........x....", "12 lines"),
            ("E00.txt", first, title + "\nA “B”  C{space}\n{letter $41}{pause 3}{wait}{result}{word 16}{end}", None), ("E00.txt", first, title + "\nA{text %s}B{end}" % own, "twice"),
            ("words.txt", '16 "', '16 "a', None), ("letters.txt", "width 4", "width 5", None), ("E00.txt", first, title + " none", None),
        ]
        refused = taken = 0
        faults = []
        stranger = os.path.join(top, "E01.txt")
        with open(stranger, "w", encoding="utf-8") as f:
            f.write(whole)
        try:
            F.build(rom, top)
            faults.append("a file that nobody reads was taken")
        except F.FileError as e:
            refused += 1
            if "E01.txt: no file of this name is read" not in str(e):
                faults.append("a file that nobody reads: %s" % e)
        os.remove(stranger)
        for k, (name, old, new, want) in enumerate(cases):
            path = os.path.join(top, name)
            with open(path, encoding="utf-8") as f:
                kept = f.read()
            assert old in kept, (name, k)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(kept.replace(old, new, 1))
            try:
                F.build(rom, top)
                message = None
            except F.FileError as e:
                message = str(e)
            if (message is None) != (want is None) or want and want not in message or message and name not in message and "bank" not in message:
                faults.append("%s, case %d: %s" % (name, k, message or "was taken"))
            refused, taken = refused + (message is not None), taken + (message is None)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(kept)
    print("text: %d wrong edits refused, %d right ones taken, %d faults" % (refused, taken, len(faults)))
    print("\n".join(faults), end="\n" if faults else "")
    return int(bool(faults))


def longer(rom):
    """A letter more in as many texts as fit, spread over all blocks"""
    with tempfile.TemporaryDirectory() as top:
        F.extract(rom, top)
        room = {b[0]: b[3] - b[2] for b in F.BANKS}
        changed, bad = {}, []
        for first, bank, _s, _e in F.blocks(rom):
            path = os.path.join(top, "%03X.txt" % first)
            with open(path, encoding="utf-8") as f:
                head, *parts = f.read().split("\n=== ")
            share = room[bank] // next(b[1] for b in F.BANKS if b[0] == bank)
            step = max(1, len(parts) // max(1, share // 2))
            for i in range(0, len(parts), step):
                title, _n, body = parts[i].partition("\n")
                if share < 2 or title.endswith("none") or "{text " in body:
                    continue
                parts[i] = title + "\nQ{wait}" + body
                share -= 2
                changed.update(dict.fromkeys(T.read_numbers(title)))
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n=== ".join([head] + parts))
        out = F.build(rom, top)
        none = {n for first, _b, start, end in F.blocks(rom) for n in range(first, first + F.BLOCK) if start + F.word(rom, F.off(F.OFFSETS) + 2 * n) == end}
        for n in range(8 * F.BLOCK):
            if n not in none and text_of(rom, n, out) != (b"Q\x05" if n in changed else b"") + text_of(rom, n):
                bad.append(n)
    print("text: %d texts made longer, %d of %d differ from what they should be" % (len(changed), len(bad), 8 * F.BLOCK - len(none)))
    return int(bool(bad) or not changed)


if __name__ == "__main__":
    sys.exit({"errors": errors, "longer": longer}[sys.argv[1]](profile.current().read_rom()))
