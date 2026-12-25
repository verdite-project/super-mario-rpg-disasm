"""Checks of the script codec beyond the round trip.

    python tools/formats/script/selftest.py errors           edits that must be refused, with the words the message must have
    python tools/formats/script/selftest.py longer           commands put in front of many scripts: read again, every other command is as before and every jump leads to the same one

The scripts are read from the ROM; the asset tree is not touched.
"""
import argparse
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import scriptfiles as F         # noqa: E402
import scriptlang as S          # noqa: E402
from snesdis import profile     # noqa: E402

EVENT, ACTION = "events/000.txt", "actions/000.txt"
# file, lines that are put behind its first line, what the message must say
WRONG = (
    (EVENT, "    fly_away", "no command fly_away"),
    (EVENT, "    wait", "wait has 1 values (frames), here are 0"),
    (EVENT, "    wait 1, 2", "here are 2"),
    (EVENT, "    wait 1,", "a value is missing"),
    (EVENT, "    wait 256", "256 is not from 0 to 255"),
    (EVENT, "    wait soon", "is no number and no name"),
    (EVENT, "    wait 1, soon=2", "wait has no value soon"),
    (EVENT, "    goto nowhere", "no label nowhere in this bank"),
    (EVENT, "    flag_set f70A0.0", "there is no f70A0.0"),
    (EVENT, "    flag_set f7040.8", "is no flag"),
    (EVENT, "    byte_set w7000, 1", "is no byte"),
    (EVENT, "    set w7001, 1", "there is no w7001"),
    (EVENT, "    go_map $200, 0, 0, 0, 0", "$200 is not from 0 to 511"),
    (EVENT, "    go_map $010, 0, 0, 0, 0, title, title", "title stands twice"),
    (EVENT, "    call_event $1000", "$1000 is not from 0 to 4095"),
    (EVENT, "    byte_add b70A0, 128", "128 is not from -128 to 127"),
    (EVENT, "    walk_up 1", "it is one for objects"),
    (EVENT, "    show", "show needs an object"),
    (EVENT, "        wait 1", "indented as part of commands for an object"),
    (EVENT, "\twait 1", "a tab"),
    (EVENT, "again_:\nagain_:", "the label again_ is there already"),
    (EVENT, "    act thing28:\n        show", "is no number and no name"),
    (EVENT, "    act $30:\n        show", "an event can only move the objects 0 to 47"),
    (EVENT, "    act thing0, soon:\n        show", "an object and perhaps `wait`"),
    (EVENT, "    act thing0:\n        light", "it is one for events"),
    (EVENT, "    act thing0:\n" + "        walk_up 1\n" * 64, "the commands for the object have 128 bytes, act can have 127"),
    (EVENT, "    act thing0, wait:\n" + "        walk_up 1\n" * 56, "act with wait can have 111"),
    (EVENT, "event $001\n    end", "event $001 is there already"),
    (EVENT, "event $600\n    end", "event $600 belongs into another file"),
    (EVENT, "action $001\n    end", "this file is for events"),
    (EVENT, "    wait 1\n" * 200, "bytes too long, there is room up to FFFF"),
    (ACTION, "    light", "it is one for events"),
    (ACTION, "    act thing0:\n        show", "no commands for an object can stand here"),
    (ACTION, "    wait 1\n" * 700, "bytes too long, there is room up to BFFF"),
    ("names.txt", "tree 1 = oak", "with a kind of"),
    ("names.txt", "song 256 = last", "the numbers of song go from 0 to 255"),
    ("names.txt", "song 1 = a b", "not `<kind> <number> = <name>`"),
    ("names.txt", "song 1 = 1st", "1st is no name"),
    ("names.txt", "song 1 = one\nsong 1 = first", "is there already"),
)
RIGHT = (
    (EVENT, "    wait $10      # a remark"),
    (EVENT, "    flag_set f709F.7\n    act self, wait:\n      again7:\n        walk_up 1\n        if_random2 again7"),
    (EVENT, "    act thing27:\n" + "        walk_up 1\n" * 63 + "        show"),
    ("names.txt", "song 7 = my_song\nmap $010 = my_map\nflag f7040.0 = my_flag\nvar w7018 = my_word"),
)


def read(top, name):
    with open(os.path.join(top, name), encoding="utf-8") as f:
        return f.read()


def write(top, name, text):
    with open(os.path.join(top, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def attempt(top, name, lines):
    """What the build says to these lines: the message, or None"""
    old = read(top, name)
    head, _, rest = old.partition("\n")
    write(top, name, "%s\n%s\n%s" % (head, lines, rest))
    try:
        F.build(top)
    except F.FileError as e:
        return str(e)
    finally:
        write(top, name, old)
    return None


def errors(rom):
    bad = 0
    with tempfile.TemporaryDirectory() as top:
        F.extract(rom, top)
        for name, lines, want in WRONG:
            said = attempt(top, name, lines)
            if said is None or want not in said or not re.search(r"\.txt:\d+: |^bank ", said):
                bad += 1
                print("FAILED %s: %r\n  should say %r\n  says %r" % (name, lines[:60], want, said))
        for name, lines in RIGHT:
            said = attempt(top, name, lines)
            if said:
                bad += 1
                print("FAILED %s: %r is refused: %s" % (name, lines[:60], said))
        stranger = "events/00A.txt"
        write(top, stranger, "event $00A\n    end\n")
        try:
            F.build(top)
            bad += 1
            print("FAILED: a file that nobody reads is not refused")
        except F.FileError as e:
            if "no file of this name is read" not in str(e):
                bad += 1
                print("FAILED: a file that nobody reads: %s" % e)
        os.remove(os.path.join(top, stranger))
        os.remove(os.path.join(top, EVENT))
        try:
            F.build(top)
            bad += 1
            print("FAILED: a missing file is not refused")
        except F.FileError as e:
            if "no event $000 and" not in str(e):
                bad += 1
                print("FAILED: a missing file: %s" % e)
    print("script: %d wrong edits refused, %d right ones taken, %d faults" % (len(WRONG) + 2, len(RIGHT), bad))
    return int(bool(bad))


MARK = "copy w71FE, w71FE"          # changes nothing, and no script of the game has it


def flat(data, language, count):
    """[(command, places in this list that its jumps lead to)] of a bank, and the places where the scripts start"""
    items = S.decode(data, 2 * count, len(data), language)
    where, out = {}, []
    for at, i, _lang in S._walk(items):
        where.setdefault(at, len(out))
        if isinstance(i, S.Op):
            jumps = i.targets()
            i.values = {n: S.Label("to") if isinstance(v, S.Label) else v for n, v in i.values.items()}
            out.append((S.show_op(i, S.Names()), jumps))
        else:
            out.append(("%s %s %d" % (i.kind, i.who, i.wait), []))
    where[len(data)] = len(out)
    return [(t, [where.get(j, "$%04X" % j) for j in jumps]) for t, jumps in out], [where[int.from_bytes(data[2 * n:2 * n + 2], "little")] for n in range(count)]


def without_marks(commands, begins):
    keep, k = [], 0
    for text, _jumps in commands:
        keep.append(k)
        k += text != MARK
    keep.append(k)
    return [(t, [keep[j] if isinstance(j, int) else j for j in jumps]) for t, jumps in commands if t != MARK], [keep[b] for b in begins]


def longer(rom):
    bad = total = 0
    with tempfile.TemporaryDirectory() as top:
        F.extract(rom, top)
        for _bank, language, first, count, end, most in F.BANKS:
            marks = min((most - end) // 3, count)
            chosen = {first + k * count // marks for k in range(marks)}
            for n in range(first, first + count, F.IN_FILE):
                name = "%s/%03X.txt" % (F.FOLDER[language], n)
                if os.path.isfile(os.path.join(top, name)):
                    write(top, name, re.sub(r"^%s \$(\w+).*$" % language, lambda m: m[0] + ("\n    " + MARK if int(m[1], 16) in chosen else ""), read(top, name), flags=re.M))
            total += marks
        new = F.build(top)
    for bank, language, _first, count, end, most in F.BANKS:
        was, now = rom[F.offset(bank):F.offset(bank) + end], new[bank][0]
        a, b = flat(was, language, count), flat(now, language, count)
        marks = sum(t == MARK for t, _j in b[0])
        if any(t == MARK for t, _j in a[0]) or not marks or len(now) != len(was) + 3 * marks or without_marks(*b) != a:
            bad += 1
            print("FAILED: bank %02X is not as before" % bank)
    print("script: %d scripts made longer; all other commands, jumps and starts %s" % (total, "DIFFER" if bad else "are as before"))
    return int(bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("errors", "longer"))
    a = ap.parse_args()
    return (errors if a.what == "errors" else longer)(profile.current().read_rom())


if __name__ == "__main__":
    sys.exit(main())
