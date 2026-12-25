"""Checks of the codec of the battle's tables beyond the round trip.

    python tools/formats/battle/selftest.py errors      edits that must be refused, and some that must not
    python tools/formats/battle/selftest.py play DIR    builds an edited game in the directory below the repository, plays a battle with it and with the ROM (two minutes, two
                                                        emulators) and looks for the edits: HP of a monster, power of a spell, a longer script, a longer text

Every edit is made in a copy of the ROM's own tree, below a temporary directory; assets/ is not touched.
"""
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (os.path.dirname(os.path.dirname(HERE)), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402
import battletables as T                # noqa: E402
import battletree as B                  # noqa: E402
from battletext import BATTLE, BattleError     # noqa: E402

# (file, pattern, new text, what the message must have)
BAD = [
    ("monsters.txt", r"^  hp = \d+$", "  hp = 70000", r"monsters\.txt:\d+, hp: 70000 is not in 0 to 65535"),
    ("monsters.txt", r"^  hp = \d+$", "  hp = many", r"hp: not a number"),
    ("monsters.txt", r"^  speed = \d+$", "  sped = 4", r"monster has no field sped"),
    ("monsters.txt", r"^  speed = \d+$", "  speed = 4\n  speed = 5", r"speed stands there twice"),
    ("monsters.txt", r"^  height = \d+$", "  height = 17", r"height: a multiple of 16"),
    ("monsters.txt", r"^  nullElements = .*$", "  nullElements = water", r"not one of ice, thunder, fire, jump: 'water'"),
    ("monsters.txt", r"^  capture = .*$", "  capture = 60", r"capture: not one of 0, 10, 50, 100: '60'"),
    ("monsters.txt", r"^  capture = .*$", "  capture = 1", r"not one of 0, 10, 50, 100"),
    ("monsters.txt", r"^  evade = \d+$", "  evade = 101", r"101 is not in 0 to 100"),
    ("monsters.txt", r"^monster 5 \w+$", "monster 5 none", r"'none' stands for nothing"),
    ("monsters.txt", r"^monster 5 \w+$", "monster 5 terrapin", r"monster 0 and 5 have the same word terrapin"),
    ("monsters.txt", r"^  nullElements = .*$", "  nullElements = ice,", r"not one of ice, thunder, fire, jump: ''"),
    ("monsters.txt", r'^  name = ".*"$', '  name = "A[$100]"', r"no word \[\$100\]"),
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
    ("attacks.txt", r"^  states = .*$", "  states = asleep, dead", r"not one of silent, .*: 'dead'"),
    ("packs.txt", r"^  formations = .*$", "  formations = 1, 2", r"three numbers"),
    ("packs.txt", r"^  formations = .*$", "  formations = 1, 2, 512", r"512 is not in 0 to 511"),
    ("formations.txt", r"^  place1 = .*$", "  place1 = no_such_monster, 1, 2", r"no monster 'no_such_monster'"),
    ("formations.txt", r"^  place1 = (.*)$", r"  place1 = \1, asleep", r"and perhaps 'hidden'"),
    ("formations.txt", r"^  place1 = .*$", "  place1 = terrapin, 256, 2", r"256 is not in 0 to 255"),
    ("formations.txt", r"^  place1 = .*$", "  place1 = terrapin, 25, 2\n  free1 = terrapin, 3, 3", r"free1: the place is taken"),
    ("formations.txt", r"^  escape = .*$", "  escape = 2", r"not one of 80, 50, 20, no: '2'"),
    ("formations.txt", r"^  song = .*$", "  song = song_01", r"a formation can have song_\d\d, "),
    ("things.txt", r"^  window = .*$", "  window = 9, 8, 14, 22", r"none smaller than the one before"),
    ("things.txt", r"^  attack = .*$", "  attack = 128", r"attack: 128 is not in -128 to 127"),
    ("things.txt", r"^  wearers = .*$", "  wearers = nobody", r"not one of"),
    ("things.txt", r"^  special = .*$", "  special = magic", r"not one of none, capture"),
    ("things.txt", r"^thing 41 (\w+)$", r"thing 41 \1\n  window = 1, 2, 3, 4", r"thing has no field window"),
    ("things.txt", r'^  description = ".*"$', '  description = "one[next]"', r"no word \[next\]"),
    ("spells.txt", r"^spell 27 (\w+)$", r'spell 27 \1\n  description = "x"', r"spell has no field description"),
    ("spells.txt", r"^  chance = \d+$", "  chance = 200", r"200 is not in 0 to 100"),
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


# ---------------------------------------------------------------------------------- in the emulator
MONSTER, FORMATION, HP, SPELL, POWER, TEXT_NUMBER = 18, 28, 9999, 67, 130, 7
NEW_TEXT = '" This text is longer[key][next] than the one of the game was,[key][next] and it has three parts.[key]"'
TURN = """turn:
  say %d
  attack attack_012
  cast %d
  end_turn
  random_attack attack_001, attack_001, attack_001
  end_turn
  if none_set own, bit7
    set own, bit7
    target all_members
    attack attack_012
    end_turn
  else
  cast %d
  end_turn
""" % (TEXT_NUMBER, SPELL, SPELL)
# what the script above does, by turns: in the first round the first three; `else` behind the third leaves the script, so all later rounds have the last one in its place
TURNS = [[("attack", 12), ("monster's spell", SPELL)], [("attack", 1)], [("attack", 12)], [("monster's spell", SPELL)]]


def edits(tree):
    """The edits of `play` in a tree (a folder with battle and monster)"""
    battle, scripts = os.path.join(tree, "battle"), os.path.join(tree, "monster")
    edited(battle, "monsters.txt", r"(?<=^monster %d )(\w+\n(?:  .*\n)*?  hp = )\d+$" % MONSTER, r"\g<1>%d" % HP)
    edited(battle, "spells.txt", r"(?<=^spell %d )(\w+\n(?:  .*\n)*?  power = )\d+$" % SPELL, r"\g<1>%d" % POWER)
    edited(battle, "speech.txt", r"^%d = .*$" % TEXT_NUMBER, "%d = %s" % (TEXT_NUMBER, NEW_TEXT))
    name = next(n for n in os.listdir(scripts) if n.startswith("%03d_" % MONSTER))
    edited(scripts, name, r"^turn:\n(.*\n)*?(?=reaction:)", TURN + "\n")


def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("%s failed:\n%s" % (" ".join(args), r.stdout[-3000:]))
    return r.stdout


def play(build):
    """An edited game is built in the directory and plays one battle beside the original; what the edits say must be seen in it."""
    sys.path.insert(0, os.path.join(ROOT, "tools", "game"))
    import battlecheck as C
    import battlemodel as M
    rom = profile.current().read_rom()
    tree = os.path.join(ROOT, build, "tree")
    shutil.rmtree(tree, ignore_errors=True)
    shutil.copytree(os.path.join(ROOT, "assets"), tree)
    for name in ("battle", "monster"):
        shutil.rmtree(os.path.join(tree, name), ignore_errors=True)
        run("tools/formats/%s/cli.py" % name, "--assets", os.path.join(tree, name), "extract")
    edits(tree)
    log = run("tools/build.py", "--build-dir", build, "--mod", "--assets", tree)
    print("\n".join(x for x in log.splitlines() if x.startswith("MOD BUILD")))
    text = BATTLE.read(NEW_TEXT, "text") + b"\0"
    with open(os.path.join(ROOT, build, "%s.sfc" % profile.current().name), "rb") as f:
        place = 0xC00000 + f.read().index(text)
    jobs = os.path.join(ROOT, build, "jobs.jsonl")
    with open(jobs, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"id": "edited", "state": "build/states/base/party.mss", "frames": 14000, "seed": 3, "profile": "fight",
                            "action": {"party": [0, 1, 2], "level": {"all": 8}, "formation": "%03X" % FORMATION}}) + "\n")
    logs = {}
    procs = []
    for kind, game in (("a", "baserom.sfc"), ("b", build + "/%s.sfc" % profile.current().name)):
        logs[kind] = os.path.join(ROOT, build, "emu-" + kind)
        shutil.rmtree(logs[kind], ignore_errors=True)
        procs.append(subprocess.Popen([sys.executable, "tools/game/battlecheck.py", "run", "--jobs", jobs, "--rom", game, "--out", logs[kind], "--shots", "60", "--watch", "%X:%X" % (place, len(text))], cwd=ROOT,
                                      stdout=subprocess.DEVNULL))
    if any([p.wait() for p in procs]):
        raise SystemExit("selftest: a battle was not played")
    logs = {k: os.path.join(v, "edited", "log.txt") for k, v in logs.items()}
    good = []

    def said(ok, text):
        good.append(ok)
        print("%-5s %s" % ("ok" if ok else "WRONG", text))

    old_hp, new_hp = [next(f.maxHp for f in (M.Fighter(M.State(e[3]), 0xFC00) for e in C.events(logs[k])) if f.number & 0xFF == MONSTER) for k in "ab"]
    said(new_hp == HP != old_hp, "monster %d has %d HP in its record, not %d" % (MONSTER, new_hp, old_hp))

    new, original = M.Rules(rom, tree), M.Rules(rom)
    done, casts, wrong_new, wrong_old = [], 0, 0, 0
    able = True                                             # until the monster is silent or has no FP for the spell: then its spells hit nobody
    for event in C.events(logs["b"]):
        if event[0] == "turn" and able:
            me = M.Fighter(M.State(event[3]), 0xFC00)
            able = not me.states & M.STATE_SILENT and me.fp >= 4
        what, differences = C.compare(new, event)
        wrong_new += bool(differences)
        if able and what in ("monster's attack", "monster's spell"):
            done.append(("attack" if what == "monster's attack" else what, M.State(event[3]).cell("actionNumber") & 0xFF))
        if what == "monster's spell":
            casts += 1
            wrong_old += bool(C.compare(original, event)[1])
    said(casts > 1 and not wrong_new and wrong_old, "spell %d: its %d hits are those of the model with the edited tables; %d of them are not those of the tables of the ROM" % (SPELL, casts, wrong_old))
    want = [a for turn in TURNS[:3] for a in turn]
    while len(want) < len(done):
        want += [a for i in (0, 1, 3) for a in TURNS[i]]
    said(len(done) > 6 and done == want[:len(done)], "the longer script: %d actions of the monster in the order of its lines" % len(done))

    seen = [at for at, _again in itertools.groupby(at for _frame, at in C.reads(logs["b"]))]
    once = list(range(len(text)))
    first = next((i for i in range(len(seen)) if seen[i:i + len(once)] == once), None)
    said(rom.find(text) < 0 and first is not None, "text %d: the game reads its %d bytes one after the other, up to the 0 at its end" % (TEXT_NUMBER, len(text)))
    print("pictures: %s" % build + "/emu-b/edited")
    print("PROVED" if all(good) else "NOT PROVED")
    return int(not all(good))


if __name__ == "__main__":
    if sys.argv[1:] == ["errors"]:
        sys.exit(errors())
    if len(sys.argv) == 3 and sys.argv[1] == "play":
        sys.exit(play(sys.argv[2]))
    raise SystemExit(__doc__)
