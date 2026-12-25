"""Checks of the codec of the monsters' scripts beyond the round trip.

    python tools/formats/monster/selftest.py errors      edits that must be refused, some that must not, and every command and condition there and back

Every edit is made in a copy of the ROM's own tree, below a temporary directory; assets/ is not touched.
"""
import os
import random
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402
import monstertree as M                 # noqa: E402
import monsterscript as S               # noqa: E402
from battletext import BattleError      # noqa: E402

# (a script behind 'turn:', what the message must have)
BAD = [
    ("  jump somewhere", r"script:2: no command 'jump'"),
    ("  attack no_such_attack", r"no attack 'no_such_attack'"),
    ("  attack 224", r"224 is not in 0 to 223"),
    ("  random_attack 1, 2", r"3 values, not 2"),
    ("  random_attack 224, 1, 2", r"224 is not in 0 to 223"),
    ("  random_spell 1, 128, 2", r"128 is not in 0 to 127"),
    ("  random 0", r"0 is not in 1 to 255"),
    ("  target 48", r"48 is not in 0 to 47"),
    ("  target self, self", r"1 values, not 2"),
    ("  special 32, 0, 0", r"32 is not in 0 to 31"),
    ("  unset v3, 256", r"'256' is none of bit0 to bit7"),
    ("  hide none", r"'none' is none of self"),
    ("  if", r"no condition ''"),
    ("  if formation 512\n  else", r"512 is not in 0 to 511"),
    ("  if last_action run, attack\n  else", r"'run' is none of attack, special, thing"),
    ("  if hp_of self, 1, 1\n  else", r"2 values, not 3"),
    ("  else\n  if alone", r"script:3: no 'else' behind this 'if'"),
    ("  bytes 1, 2", r"a command \$01 has 1 bytes"),
    ("turn:\n  attack 1", r"'turn:' and 'reaction:' once each"),
    ("  say 255", r"a value 255 cannot stand in 'turn'"),
    ("  cast 1, 2", r"1 values, not 2"),
    ("  cast 128", r"128 is not in 0 to 127"),
    ("  target nobody", r"'nobody' is none of first_member"),
    ("  clear v32", r"32 is not in 0 to 31"),
    ("  hide place9", r"9 is not in 0 to 8"),
    ("  set v1, bit8", r"'bit8' is none of"),
    ("  forbid run", r"'run' is none of attack, special, thing"),
    ("  if alone\n    attack 1", r"script:2: no 'else' behind this 'if'"),
    ("  if raining\n  else", r"no condition 'raining'"),
    ("  if hp 70000\n  else", r"70000 is not in 0 to 65535"),
    ("  bytes $E3", r"a command \$E3 has 2 bytes"),
    ("  bytes $FF", r"the end of a part is written by itself"),
    ("  bytes $FC, 20, 0, 0", r"no 'else' behind this 'if'"),
    ("  if hp 255\n    attack 1\n  else", r"a value 255 cannot stand in 'turn'"),
    ("later:\n", r"'turn:' and 'reaction:' once each"),
]
GOOD = [
    ("  attack 5 ; a remark", "05"),
    ("  if from own, 3\n    if none_set v2, bit0+bit7\n    end_turn\n  else\n  end_turn", "FC0D0403FC120281FDFEFD"),
    ("  bytes $F5", "F5"),
    ("  bytes $E6, 2, 3", "E60203"),
    ("  random_attack 1, none, 2", "E001FB02"),
    ("  bring_back beaten_monster_2", "EA010029"),
    ("  attack 1\nreaction:\n  say 255\n  attack 2", "01FFE3FF02"),
]


def script(text, names):
    lines = [("script:%d" % (n + 1), x.split(";")[0]) for n, x in enumerate(("turn:\n" + text + ("" if "reaction:" in text else "\nreaction:")).split("\n"))]
    return S.read_script([x for x in lines if x[1].strip()], "script", names)


def errors():
    rom, wrong = profile.current().read_rom(), 0
    names = M.B.names(rom)
    for text, message in BAD:
        try:
            got = script(text, names).hex()
        except BattleError as e:
            got = str(e)
        if not re.search(message, got):
            wrong += 1
            print("WRONG %s: %s" % (text.strip(), got))
    for text, want in GOOD:
        got = script(text, names).hex().upper()
        if got != want + ("FF" if "reaction:" in text else "FFFF"):
            wrong += 1
            print("WRONG %s: %s" % (text.strip(), got))
    draw, there = random.Random(1), 0                         # every first byte with other bytes behind it
    for first in range(S.END):
        for _i in range(200):
            c = bytes([first] + [draw.choice((0, 1, 2, 5, 0x10, 0x27, 0xFB, draw.randrange(256))) for _n in range(S.length(first) - 1)])
            line = S.line(c, names)
            there += 1
            if S.read_line(line, "there and back", names)[0] != c:
                wrong += 1
                print("WRONG %s: %s" % (c.hex(), line))
    with tempfile.TemporaryDirectory() as top:
        tree = os.path.join(top, "monster")
        M.extract(rom, tree)
        want = M.original(rom)
        path = os.path.join(tree, next(f for f in os.listdir(tree) if f.startswith("100_")))
        with open(path, "a", encoding="utf-8") as f:
            f.write("  sequence 3\n" * 40)
        out = M.build(rom, tree)
        at, size = M.places(want), len(want["scripts"]) + 80
        end = {n: min([a for a in at if a > at[n]] or [len(want["scripts"])]) for n in range(M.COUNT)}
        new = M.places(out)
        moved = sum(a != b for a, b in zip(at, new))
        if len(out["scripts"]) != size or any(out["scripts"][new[n]:new[n] + end[n] - at[n]] != want["scripts"][at[n]:end[n]] for n in range(M.COUNT) if n != 100):
            wrong += 1
            print("WRONG: a longer script")
        os.remove(path)
        try:
            M.build(rom, tree)
            wrong += 1
            print("WRONG: a missing script")
        except BattleError as e:
            if "no script for monster 100" not in str(e):
                raise
    print("monster: %d edits refused, %d accepted, %d commands there and back, %d scripts moved by a longer one, %d wrong" % (len(BAD) + 1, len(GOOD) + 1, there, moved, wrong))
    return int(wrong > 0)


if __name__ == "__main__":
    if sys.argv[1:] != ["errors"]:
        raise SystemExit(__doc__)
    sys.exit(errors())
