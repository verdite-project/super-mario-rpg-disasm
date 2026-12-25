"""Tests of the codec of the battle scripts.

    python tools/formats/battle_script/selftest.py errors    mistakes in the files are refused, with file and line
    python tools/formats/battle_script/selftest.py longer    longer and shorter scripts: every address leads to the same command as before
"""
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import objtree as T             # noqa: E402
import objlang as L             # noqa: E402
import hooks                    # noqa: E402

# (file, what is looked for (a pattern, first place), what comes in its place, a word of the message)
WRONG = (
    ("monsters", r"    clear_goals\n", "    clear_goal\n", "no command"),
    ("monsters", r"    clear_goals\n", "clear_goals\n", "blanks in front"),
    ("monsters", r"    clear_goals\n", "    clear_goals 3\n", "too much"),
    ("monsters", r"wait_motion until=frames frames=8", "wait_motion until=frames", "frames is missing"),
    ("monsters", r"wait_motion until=frames frames=8", "wait_motion until=frames frames=70000", "is not in"),
    ("monsters", r"wait_motion until=frames frames=8", "wait_motion until=frame frames=8", "no word"),
    ("monsters", r"wait_motion until=frames frames=8", "wait_motion until=x+x frames=8", "is there already"),
    ("monsters", r"wait_motion until=frames frames=8", "wait_motion until=x frames=8 speed=1", "too much"),
    ("monsters", r"aim way=flat", "aim way=flat+jump", "cannot stand together"),
    ("monsters", r"call_by_first table_05FE", "call_by_first s_0606", "stands no `table`"),
    ("monsters", r"call_by_first table_05FE", "call_by_first table_9999", "no label"),
    ("monsters", r"call_by_first table_05FE", "call_by_first $05FE", "a label"),
    ("monsters", r"jump s_05D5", "jump table_05FE", "stands no command"),
    ("monsters", r"\ns_05D5:", "\ns_05DA:", "is there already"),
    ("monsters", r"\ns_05D5:", "\n5_05D5:", "a label ends with a colon"),
    ("monsters", r"set_byte v0=own_fighter:\$002C", "set_byte v0=own_fighter:hitpoints", "no word"),
    ("monsters", r"set_byte v0=own_fighter:\$002C", "set_byte v0=my_fighter:$2C", "no place"),
    ("monsters", r"set_byte v0=own_fighter:\$002C", "set_byte v16=own_fighter:$2C", "v0 to v15"),
    ("monsters", r"set_byte v0=own_fighter:\$002C", "set_byte own_fighter:$2C", "variable=number"),
    ("sets", r"    table set_0402", "    table set_0402 7", "a label"),
    ("sets", r"    table set_0402", "    table set_0402 set_0000", "no label"),
    ("members", r"goals -32,16,0,64,2", "goals -32,16,0,64", "5 numbers"),
    ("members", r"count=4", "count=9", "stand"),
    ("member_actions", r"create_by_variables table=sets_816B", "create_by_variables table=s_8916", "stands no `table`"),
    ("events", r"create_common flags=moves set=\d+", "create_common flags=moves set=99", "there are the sets"),
    ("events", r"member_turn", "", None),
    ("event_objects", r"entry=\d+", "entry=200", "is not in"),
    ("common", r"create_common flags=moves set=9 entry=1 ", "create_common flags=moves set=9 entry=90 ", "has the scripts"),
    ("common", r"stay\n", "stay\n" + "    wait_motion until=frames frames=1\n" * 700, "too long"),
    ("words", r"letters 18 15 26", "letters 18 15 300", "is not in"),
    ("parade_words", r'name "NOBUO', 'name "nobuo', "no letter"),
    ("parade_words", r'name "NOBUO', "name NOBUO", "THE LETTERS"),
    ("parade", r"create_parade flags=moves set=26", "create_parade flags=moves set=49", "there are the sets"),
    ("sets", r"    table set_0402[^\n]*\n", "", "the game needs 512"),
    ("sets", r"    table set_0402", "    table s_05D5", "leads to no `table`"),
    ("members", r"\nset_0402:\n    table \w+", "\nset_0402:\n    table set_0402", "is no command"),
    ("monsters", r"\Z", "s_new:\n    table s_05D5\n    clear_goals\n    table s_05D5\n", "goes on behind clear_goals"),
    ("monsters", r"wait_motion until=frames frames=8", "wait_motion until=frames frames=8 frames=9", "too much"),
    ("monsters", r"wait_motion until=frames frames=8", "wait_motion frames=8", "until is missing"),
    ("monsters", r"\ns_05D5:", "\ns_05D5: stay", "a label ends with a colon"),
    ("members", r"count=4", "count=0", "has to have a value"),
    ("members", r"goals -32,16,0,64,2", "goals -32,,0,64,2", "no number"),
    ("members", r"goals -32,16,0,64,2", "goals -40000,16,0,64,2", "is not in"),
    ("common_sets", r"\n    table [^\n]*", "", "the game needs 56"),
    ("words", r"letters 18 15 26", "letters", "no values"),
    ("parade_words", r'name "NOBUO', 'stay\n    name "NOBUO', "here has to stand `name`"),
    ("names", r"$", "effect 300 = boom\n", "is not in"),
    ("names", r"$", "sound 3 = boom\n", "with a kind of"),
    ("names", r"$", "effect 3 = boom\neffect 4 = boom\n", "are named"),
)


def change(top, file, old, new):
    path = os.path.join(top, file + ".txt")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    changed, n = re.subn(old, lambda _m: new, text, count=1) if old != "$" else (text + new, 1)
    if not n:
        return None
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(changed)
    return text


def errors(rom, top):
    bad = tried = 0
    for file, old, new, word in WRONG:
        if word is None:
            continue
        before, tried = change(top, file, old, new), tried + 1
        if before is None:
            print("WRONG: %s has no '%s'" % (file, old))
            bad += 1
            continue
        try:
            T.build(rom, top)
            print("WRONG: accepted in %s: %s" % (file, new[:70].strip()))
            bad += 1
        except L.ObjError as e:
            if word not in str(e) or not re.search(r"\w+(\.txt)?(:\d+)?: ", str(e)):
                print("WRONG: %s: %s: '%s'" % (file, new[:50].strip(), e))
                bad += 1
        with open(os.path.join(top, file + ".txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(before)
    bad += cells()
    print("%d mistakes refused of %d" % (tried - bad, tried) if bad else "all %d mistakes are refused with their place; the words for cells are those of the database" % tried)
    return int(bool(bad))


def cells():
    """The names in cells.txt are those of ram.txt and of the structs."""
    base = os.path.join(T.profile.current().root, "db", "modules")
    ram, fields = {}, {}
    for module in sorted(os.listdir(base)):
        for file, out in (("ram.txt", ram), ("structs.txt", fields)):
            path = os.path.join(base, module, file)
            if not os.path.isfile(path):
                continue
            struct = None
            with open(path, encoding="utf-8") as f:
                for line in f:
                    part = line.split("#")[0].split()
                    if file == "ram.txt" and part and re.match(r"[0-9A-F]{2}:", part[0]):
                        out.setdefault(int(part[0].replace(":", ""), 16), set()).add(part[2])
                    elif part and part[0] == "struct":
                        struct = part[1]
                    elif part and part[0].startswith("$"):
                        out.setdefault((struct, int(part[0][1:], 16)), set()).add(part[2])
    bad = 0
    with open(os.path.join(HERE, "cells.txt"), encoding="utf-8") as f:
        for line in f:
            part = line.split("#")[0].split()
            if not part:
                continue
            kind, at, name = part[0], int(part[1][1:], 16), part[2]
            known = fields.get(({"object": "BattleObject", "sprite": "BattleSprite", "fighter": "Fighter"}[kind], at), ()) if kind in ("object", "sprite", "fighter") \
                else ram.get({"work": 0x7E0000, "bank0": 0, "shared": 0x400000}[kind] + at, ())
            if name not in known and not (kind == "object" and at == 0x60 and "variables" in known):
                print("WRONG: cells.txt: %s $%02X is %s in the database, not %s" % (kind, at, " or ".join(sorted(known)) or "without a name", name))
                bad += 1
    return bad


def longer(rom, top):
    """Puts commands in front of others in every file and takes some away; then compares the built scripts with the original ones, command by command."""
    before = T.build(rom, top)
    places = {}
    for name, r in T.RANGES.items():
        if r.counted:
            continue
        for file, _first, _what in r.files:
            path = os.path.join(top, file + ".txt")
            with open(path, encoding="utf-8") as f:
                lines = f.read().split("\n")
            marks = [i for i, x in enumerate(lines) if x == "    next_frame"]
            room = 0x10000 - (r.end & 0xFFFF or 0x10000)
            some = marks[::7][:max(0, min(12, room // 40))]
            for i in reversed(some):
                lines.insert(i, "    clear_goals                 ; one more")
            places[name] = places.get(name, 0) + len(some)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines))
    after, bad = T.build(rom, top), 0
    for name, b in after.items():
        old = before[name]
        extra = {at for where, at, item in b.items if "one more" in _line(top, where)}
        kept = [(at, item) for _w, at, item in b.items if at not in extra]
        new_of = {o[1]: at for o, (at, _i) in zip(old.items, kept)}
        new_of[old.size] = b.size
        if len(kept) != len(old.items) or b.size != old.size + len(extra):
            print("WRONG: %s: %d lines, %d expected" % (name, len(kept), len(old.items)))
            bad += 1
            continue
        starts = {at: o for o, at in new_of.items()}
        for (_w, at, item), (_w2, at2, item2) in zip(old.items, [(None, *x) for x in kept]):
            if item.size != item2.size:
                bad += 1
        # an address may lead to the new command that stands in front of the old one
        leads = {new_of[at_ - _off(old, at_)] + _off(old, at_): goal for at_, goal in old.fields}
        for at, goal in b.fields:
            while goal in extra:
                goal += 1
            if starts.get(goal) != leads.get(at):
                bad += 1
        told = hooks.edited_fields(old.range.first, b.data, os.path.dirname(top))
        if len(told) != len(b.fields):
            print("WRONG: %s: the build is told %d addresses of %d" % (name, len(told), len(b.fields)))
            bad += 1
    print("%s; %d commands more in %d ranges" % ("%d addresses WRONG" % bad if bad else "every address leads where it did", sum(places.values()), len([n for n in places.values() if n])))
    return int(bool(bad))


_FILES = {}


def _line(top, where):
    file, n = where.split(":")
    if (top, file) not in _FILES:
        with open(os.path.join(top, file), encoding="utf-8") as f:
            _FILES[top, file] = f.read().split("\n")
    return _FILES[top, file][int(n) - 1]


_ITEM = {}


def _off(built, at):
    """How far inside its item the place is."""
    if id(built) not in _ITEM:
        _ITEM[id(built)] = {i: a for _w, a, item in built.items for i in range(a, a + item.size)}
    return at - _ITEM[id(built)][at]


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("errors", "longer"):
        raise SystemExit(__doc__)
    rom = T.profile.current().read_rom()
    folder = tempfile.mkdtemp(prefix="battle_script")
    try:
        top = os.path.join(folder, T.CODEC)
        T.extract(rom, top)
        return {"errors": errors, "longer": longer}[sys.argv[1]](rom, top)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
