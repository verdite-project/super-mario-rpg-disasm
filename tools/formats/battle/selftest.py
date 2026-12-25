"""Checks of the codec of the battle's tables beyond the round trip.

    python tools/formats/battle/selftest.py errors      edits that must be refused, and some that must not

Every edit is made in a copy of the ROM's own tree, below a temporary directory; assets/ is not touched.
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402
import battletables as T                # noqa: E402
import battletree as B                  # noqa: E402
from battletext import BattleError      # noqa: E402

# (file, pattern, new text, what the message must have)
BAD = [
    ("monsters.txt", r"^  hp = \d+$", "  hp = 70000", r"monsters\.txt:\d+, hp: 70000 is not in 0 to 65535"),
    ("monsters.txt", r"^  hp = \d+$", "  hp = many", r"hp: not a number"),
    ("monsters.txt", r"^  speed = \d+$", "  sped = 4", r"monster has no field sped"),
    ("monsters.txt", r"^  speed = \d+$", "  speed = 4\n  speed = 5", r"speed stands there twice"),
    ("monsters.txt", r"^  height = \d+$", "  height = 17", r"height: a multiple of 16"),
    ("monsters.txt", r"^  nullElements = .*$", "  nullElements = water", r"not one of ice, thunder, fire, jump: 'water'"),
    ("monsters.txt", r"^  capture = .*$", "  capture = 60", r"capture: 60 is not in 0 to 3"),
    ("monsters.txt", r"^  bonusChance = .*$", "  bonusChance = 11", r"bonusChance is 0 to 10"),
    ("monsters.txt", r"^  becomes = .*$", "  becomes = no_such_thing", r"no thing 'no_such_thing'"),
    ("monsters.txt", r'^  name = ".*"$', '  name = "FOURTEENLETTER"', r"name: 14 letters, there is room for 13"),
    ("monsters.txt", r'^  name = ".*"$', '  name = "A|B"', r"no letter '\|' here"),
    ("monsters.txt", r'^  thought = ".*"$', '  thought = "Hi[nothing]"', r"no word \[nothing\]"),
    ("monsters.txt", r'^  thought = ".*"$', '  thought = "Hi[$00]"', r"a 0 ends the text"),
    ("monsters.txt", r'^  thought = ".*"$', '  thought = Hi', r"a text stands between two"),
    ("monsters.txt", r"^monster 5 \w+$", "monster 4 again", r"'monster 4 again' stands there twice"),
    ("monsters.txt", r"^monster 5 \w+$", "monster 256 more", r"there are the numbers 0 to 255 of 'monster', not 256"),
    ("monsters.txt", r"^monster 5 \w+$", "beast 5", r"a section here is order or monster"),
    ("monsters.txt", r"^monster 5 \w+(\n.+)+", "", r"monster 5 is missing"),
    ("monsters.txt", r"^monster 5 (\w+)$", r"monster 5 mushroom_x\nx", r"a section here is"),
    ("monsters.txt", r"^  records = 0, 1,", "  records = 0, 0,", r"every number from 0 to 255 once"),
    ("attacks.txt", r"^  strength = \d$", "  strength = 8", r"strength: 8 is not in 0 to 7"),
    ("attacks.txt", r"^attack 200 (\w+)$", r"attack 200 \1\n  chance = 5", r"attack has no field chance"),
    ("packs.txt", r"^  formations = .*$", "  formations = 1, 2", r"three numbers"),
    ("packs.txt", r"^  formations = .*$", "  formations = 1, 2, 512", r"512 is not in 0 to 511"),
    ("formations.txt", r"^  place1 = .*$", "  place1 = no_such_monster, 1, 2", r"no monster 'no_such_monster'"),
    ("formations.txt", r"^  place1 = (.*)$", r"  place1 = \1, asleep", r"and perhaps 'hidden'"),
    ("formations.txt", r"^  song = .*$", "  song = song_01", r"a formation can have song_\d\d, "),
    ("things.txt", r"^  window = .*$", "  window = 9, 8, 14, 22", r"none smaller than the one before"),
    ("things.txt", r"^  attack = .*$", "  attack = 128", r"attack: 128 is not in -128 to 127"),
    ("things.txt", r"^  wearers = .*$", "  wearers = nobody", r"not one of"),
    ("things.txt", r"^  special = .*$", "  special = magic", r"not one of none, capture"),
    ("spells.txt", r"^  element = .*$", "  element = fire, fire", r"fire twice"),
    ("members.txt", r"^  things = .*$", "  things = " + ", ".join(["none"] * 31), r"30 places"),
    ("levels.txt", r"^  growth_mario = .*$", "  growth_mario = 5, 16, 2, 2, 2", r"16 is not in 0 to 15"),
    ("levels.txt", r"^level 2$", "level 1", r"there are the numbers 2 to 30 of 'level', not 1"),
    ("levels.txt", r"^  experience = 48$", "  experience = 3", r"less than for the level before"),
    ("shops.txt", r"^  things = .*$", "  things = " + ", ".join(["none"] * 16), r"15 things at most"),
    ("shops.txt", r"^  discount = .*$", "  discount = 16", r"16 is not in 0 to 15"),
    ("backdrops.txt", r"^  backdrops = .*$", "  backdrops = 1, 2, 3, 64", r"64 is not in 0 to 63"),
    ("speech.txt", r"^7 = .*$", "", r"speech\.txt: 7 is missing"),
    ("speech.txt", r"^7 = .*$", "7 = 7", r"7 has no text of its own"),
    ("speech.txt", r"^7 = .*$", '7 = "[pause 16]"', r"no word \[pause 16\]"),
]
# (file, pattern, new text, the range that changes and nothing else but the addresses of its table)
GOOD = [
    ("monsters.txt", r"^  hp = \d+$", "  hp = $FFFF", {"monster_records"}),
    ("monsters.txt", r"^  hp = \d+$", "  hp = 7 ; fewer", {"monster_records"}),
    ("monsters.txt", r'^  thought = ".*"$', '  thought = "Longer than before; much longer[next]than it was[pause 5][key]"', {"thought_texts", "thought_addresses"}),
    ("monsters.txt", r"^monster 116 \w+$", "monster 116 renamed", set()),
    ("speech.txt", r"^7 = .*$", '7 = "A text of another length"', {"speech_texts", "speech_addresses"}),
    ("things.txt", r"^  price = \d+$", "  price = 1", {"thing_prices"}),
    ("spells.txt", r"^  power = \d+$", "  power = 1", {"spell_records"}),
    ("shops.txt", r"^  things = .*$", "  things = $60, 97", {"shop_records"}),
]


def edited(tree, name, pattern, new):
    """The old text of the file, after the first match of the pattern is replaced."""
    with open(os.path.join(tree, name), encoding="utf-8") as f:
        old = f.read()
    text, n = re.subn(pattern, new, old, count=1, flags=re.M)
    if not n:
        raise SystemExit("%s has no %s" % (name, pattern))
    with open(os.path.join(tree, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return old


def restore(tree, name, old):
    with open(os.path.join(tree, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(old)


def errors():
    rom, wrong = profile.current().read_rom(), 0
    want = B.original(rom)
    with tempfile.TemporaryDirectory() as tree:
        B.extract(rom, tree)
        for name, pattern, new, message in BAD:
            old = edited(tree, name, pattern, new)
            try:
                B.build(rom, tree, [name])
                got = "no error"
            except BattleError as e:
                got = str(e)
            restore(tree, name, old)
            if not re.search(message, got):
                wrong += 1
                print("WRONG %s, %s: %s" % (name, new.split("\n")[-1].strip(), got))
        for name, pattern, new, ranges in GOOD:
            old = edited(tree, name, pattern, new)
            out = B.build(rom, tree)
            restore(tree, name, old)
            changed = {n for n in want if out[n] != want[n]}
            if changed != ranges:
                wrong += 1
                print("WRONG %s, %s: changed %s" % (name, new.strip(), sorted(changed)))
    print("battle: %d edits refused, %d accepted, %d wrong" % (len(BAD), len(GOOD), wrong))
    return int(wrong > 0)


if __name__ == "__main__":
    if sys.argv[1:] != ["errors"]:
        raise SystemExit(__doc__)
    sys.exit(errors())
