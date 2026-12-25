"""Changed and longer scripts of the battle in the running game.

    python tools/formats/battle_script/playedit.py make DIR          DIR = a copy of assets/ with the changes below
    python tools/build.py --build-dir build/x --mod --assets DIR
    python tools/emu/mkstate.py --rom build/x/smrpg.sfc --states build/states/edited
    python tools/formats/battle_script/playedit.py play build/x/smrpg.sfc          plays a battle of the original and of the edited ROM; pictures in build/battleedit

The changes:

  * longer: the script of the first member for the weapon sets a word, puts the member 40 pixels up for a while and down again. All scripts behind it in bank F5 move;
  * longer: the script of the choice sets another word. The scripts behind it in bank C2 move;
  * other numbers: with a weapon the members stop at another distance and jump higher.
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (_ROOT, os.path.join(_ROOT, "tools"), os.path.join(_ROOT, "tools", "game"), HERE):
    if _p not in sys.path:
        sys.path.append(_p)


WORDS = ((0x7E0BA0, 0x1234), (0x7E0BA2, 0x4321))         # nothing in the game uses these cells
CHANGES = (
    ("members.txt", "\ns_0488:\n", """
s_0488:
    set v6=$1234
    store v6=work:$0BA0
    clear v6
    place from=stand+height x=0 y=0 height=-40
    wait_motion until=frames frames=40
    place from=stand+height x=0 y=0 height=0
"""),
    ("common.txt", "\n    choose_action\n", """
    set v6=$4321
    store v6=work:$0BA2
    clear v6
    choose_action
"""),
    ("member_actions.txt", "\n    goal_in_row 85\n", "\n    goal_in_row 50\n"),
    ("member_actions.txt", "aim way=jump value=1792 value2=96\n", "aim way=jump value=1792 value2=160\n"),
)
MEMBERS, NUMBER, OBJECT, X, HEIGHT = (0x7EFA80, 0x7EFB00, 0x7EFB80), 0x01, 0x3E, 0x32, 0x3A          # records of the members; fields of Fighter and BattleObject


def make(folder):
    source = os.path.join(_ROOT, "assets")
    if os.path.exists(folder):
        raise SystemExit("error: %s is there already" % folder)
    shutil.copytree(source, folder)
    for name, old, new in CHANGES:
        path = os.path.join(folder, "battle_script", name)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if old not in text:
            raise SystemExit("error: %s has no %r" % (name, old.strip()))
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace(old, new, 1))
    print("%s: %d changes" % (folder, len(CHANGES)))
    return 0


def play(path, a):
    from snesdis.emu import jobs, mesen
    from snesdis.emu.ram import get
    out = os.path.join(_ROOT, a.out)
    os.makedirs(out, exist_ok=True)
    m = mesen.Mesen(os.path.join(out, "home"))
    got = {}
    for name, rom, states in (("original", os.path.join(_ROOT, "baserom.sfc"), a.base), ("edited", path, a.states)):
        jobs.use_rom(rom)
        m.load(rom)
        seen = {"words": set(), "raised": 0, "most": 0, "x": set(), "shot": False}

        def look(m_, f, w):
            seen["words"] |= {i for i, (at, v) in enumerate(WORDS) if get(w, at, 2) == v}
            at = 0x400000 | max(get(w, r + OBJECT, 2) for r in MEMBERS if get(w, r + NUMBER) == 0)
            if not 0x402000 <= at < 0x403400:
                return
            up = get(w, at + HEIGHT, 2)
            up = up - 0x10000 if up & 0x8000 else up
            seen["most"] = max(seen["most"], abs(up))
            seen["x"].add(get(w, at + X, 2))
            seen["raised"] += abs(up) == 40
            if name == "edited" and seen["raised"] == 20 and not seen["shot"]:
                seen["shot"] = True
                picture(m_, os.path.join(out, "shown.png"))
        r = jobs.run_job(m, {"id": "x", "state": os.path.join(_ROOT, states, "party.mss"), "frames": a.frames, "seed": 1, "profile": "fight",
                             "action": {"party": [0, 4, 3], "level": {"all": 20}, "formation": a.formation, "ground": "02"}}, on_frame_extra=look)
        got[name] = seen
        print("%s: %s; words %s, first member raised by 40 for %d frames, at most %d, %d places from left to right" % (
            name, r.get("fired"), sorted(seen["words"]), seen["raised"], seen["most"], len(seen["x"])))
    m.close()
    o, e = got["original"], got["edited"]
    checks = (("both longer scripts ran, and in the original neither", e["words"] == {0, 1} and not o["words"]),
              ("the member is up for the time the script says", e["raised"] >= 39 > o["raised"]),
              ("the member jumps higher and to other places", e["most"] > o["most"] and e["x"] != o["x"]))
    for what, ok in checks:
        print("%s: %s" % ("ok" if ok else "WRONG", what))
    return int(not all(ok for _w, ok in checks))


def picture(m, path):
    m.load_script("shot", """
local done = false
emu.addEventCallback(function()
  if done then return end
  done = true
  local f = io.open("%s", "wb")
  f:write(emu.takeScreenshot())
  f:close()
end, emu.eventType.endFrame)""" % path.replace("\\", "/"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("make", "play"))
    ap.add_argument("path")
    ap.add_argument("--out", default="build/battleedit")
    ap.add_argument("--base", default="build/states/base", help="start states of the original")
    ap.add_argument("--states", default="build/states/edited", help="start states of the edited ROM")
    ap.add_argument("--formation", default="055")
    ap.add_argument("--frames", type=int, default=2400)
    a = ap.parse_args()
    return make(os.path.abspath(a.path)) if a.command == "make" else play(os.path.abspath(a.path), a)


if __name__ == "__main__":
    sys.exit(main())
