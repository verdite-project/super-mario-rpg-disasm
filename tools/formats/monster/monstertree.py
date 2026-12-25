"""assets/monster/ as a whole: a file for each script and order.txt."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), os.path.join(os.path.dirname(HERE), "battle"), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
import battletables as T                # noqa: E402
import battletext as X                  # noqa: E402
import battletree as B                  # noqa: E402
import monsterscript as S               # noqa: E402
from battlefile import items, number, read_lines            # noqa: E402
from battletext import BattleError      # noqa: E402

COUNT = 256
ADDRESSES, SCRIPTS, END = 0xF930AA, 0xF932AA, 0xF959F4
RANGES = {"addresses": (ADDRESSES, SCRIPTS - ADDRESSES, "MonsterScript_Addresses"), "scripts": (SCRIPTS, END - SCRIPTS, "MonsterScript_Scripts")}
HEAD = """; What monster %d does: 'turn' when it is its turn, 'reaction' when something hit it.
; docs/formats/monster-scripts.md describes the commands."""


def assets_dir():
    return os.path.join(os.path.dirname(B.assets_dir()), "monster")


def original(rom):
    return {n: bytes(rom[B.offset(a):B.offset(a) + size]) for n, (a, size, _l) in RANGES.items()}


def places(data):
    return [T.u16(data["addresses"], 2 * n) - (SCRIPTS & 0xFFFF) for n in range(COUNT)]


def speech(rom):
    d = B.original(rom)
    return [T.text_at(d["speech_texts"], a) for a in T.places(d, "speech_addresses")]


def extract(rom, top):
    data, names, texts = original(rom), B.names(rom), speech(rom)
    at = places(data)
    os.makedirs(top, exist_ok=True)

    def note(c):
        return X.BATTLE.show(texts[c[1]][:24]) if c[0] == 0xE3 else ""
    for n in range(COUNT):
        lines, pos = [HEAD % n], at[n]
        for part in S.PARTS:
            commands, pos = S.part_at(data["scripts"], pos)
            lines += ["", part + ":"] + S.show_part(commands, names, note)
        with open(os.path.join(top, "%03d_%s.txt" % (n, names.tables["monster"][n])), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
    order = sorted(range(COUNT), key=lambda n: at[n])
    with open(os.path.join(top, "order.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("; The scripts in the order in which they stand in the ROM.\n" + "".join(", ".join(map(str, order[i:i + 16])) + "\n" for i in range(0, COUNT, 16)))


def build(rom, top):
    """{range: bytes}"""
    battle = B.assets_dir() if os.path.normpath(top) == os.path.normpath(assets_dir()) else os.path.join(os.path.dirname(top), "battle")
    names, files = B.names(rom, battle), {}
    for f in sorted(os.listdir(top)):
        m = re.fullmatch(r"(\d{3})\w*\.txt", f)
        if m:
            n = int(m[1])
            if n >= COUNT:
                raise BattleError("%s: there are the monsters 0 to %d" % (f, COUNT - 1))
            if n in files:
                raise BattleError("%s and %s: two scripts for monster %d" % (files[n], f, n))
            files[n] = f
    left = [n for n in range(COUNT) if n not in files]
    if left:
        raise BattleError("%s: no script for monster %s" % (top, ", ".join(map(str, left[:9]))))
    order = [number(x, where, 0, COUNT - 1) for where, line in read_lines(os.path.join(top, "order.txt")) for x in items(line)]
    if sorted(order) != list(range(COUNT)):
        raise BattleError("order.txt: every number from 0 to %d once" % (COUNT - 1))
    out, at = b"", [0] * COUNT
    for n in order:
        at[n] = len(out)
        out += S.read_script(read_lines(os.path.join(top, files[n])), files[n], names)
    if (SCRIPTS & 0xFFFF) + len(out) > 0x10000:
        raise BattleError("the scripts have %d bytes: they do not fit into the bank" % len(out))
    return {"addresses": T.words((SCRIPTS & 0xFFFF) + a for a in at), "scripts": out}


def fields(data):
    return [(i, (SCRIPTS, T.u16(data, i) - (SCRIPTS & 0xFFFF)), "ptr16") for i in range(0, len(data), 2)]
