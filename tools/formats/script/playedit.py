"""A changed script and changed texts in the running game.

    python tools/formats/script/playedit.py make DIR          DIR = a copy of assets/ with the changes below
    python tools/build.py --build-dir build/x --mod --assets DIR
    python tools/formats/script/playedit.py play ROM --out build/scriptedit      plays it and looks into its memory; the picture is shown.png

The changes: event $FFF, which was one of many without commands of its own, sets a word, moves the hero and says text $BFA, a number without a text before; the first text
of the bank E2 and the event $600 at the start of the bank DF are longer, so that all behind them lie elsewhere. Then the game plays event $FFF, and one event that is not
changed, whose text has to be the same as in the original.
"""
import argparse
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (_ROOT, os.path.join(_ROOT, "tools"), os.path.join(_ROOT, "tools", "game"), HERE, os.path.join(os.path.dirname(HERE), "text")):
    if _p not in sys.path:
        sys.path.append(_p)

import scriptlang as S          # noqa: E402
import scriptpages as P         # noqa: E402
import textcodes as T           # noqa: E402
import textfiles as TF          # noqa: E402
from snesdis import profile     # noqa: E402

NEW, NEW_TEXT, LINES = 0xFFF, 0xBFA, ("A NEW TEXT", "in a new place")
WORD, VALUE = 0x7030, 0x1234
LETTERS = 0x7F7C00              # the three lines of the window as the game keeps them


def edit(path, change):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(change(text))


def make(top):
    source = os.path.join(profile.current().root, "assets")
    if os.path.exists(top):
        raise SystemExit("error: %s is there already" % top)
    shutil.copytree(source, top)
    folder = os.path.join(top, "script", "events")
    for name in sorted(os.listdir(folder)):         # the number goes out of the row it stands in
        edit(os.path.join(folder, name), lambda t: re.sub(r"(?m)^event \$%03X\b.*\n" % NEW, "", t))
    last = os.path.join(folder, "FC0.txt")
    if not os.path.exists(last):
        open(last, "w").close()
    edit(last, lambda t: t + "\nevent $%03X\n    set w%04X, $%04X\n    say_at $%04X, 2, frame, tall\n    return\n" % (NEW, WORD, VALUE, NEW_TEXT))
    edit(os.path.join(folder, "600.txt"), lambda t: re.sub(r"(?m)^(event \$600\b.*\n(?:event .*\n|\w+:\n)*)", r"\1    wait 1\n", t, count=1))
    edit(os.path.join(top, "text", "A00.txt"), lambda t: re.sub(r"(?m)^=== \$BFA-\$BFF none$", "=== $BFA\n%s{end}\n\n=== $BFB-$BFF none" % "\n".join(LINES), t))
    edit(os.path.join(top, "text", "000.txt"), lambda t: re.sub(r"(?m)^(=== .*\n)", r"\1More of it: ", t, count=1))


def spoken(rom):
    """(event, text): an event of the original that begins with a text of letters, words and new lines only"""
    seen = {}
    for _bank, _at, owner, i, _lang in P.all_commands(rom):
        if owner not in seen and not (isinstance(i, S.Op) and i.command.name in ("say", "say_at")):
            seen[owner] = None
        elif owner not in seen:
            seen[owner] = i.values["text"]
    first = {n: s for n, _b, s, _e in TF.blocks(rom)}
    for event, text in seen.items():
        if text is None or not 0x200 <= text < 0x800:
            continue
        at = first[text & ~0x1FF] + TF.word(rom, TF.off(TF.OFFSETS) + 2 * text)
        raw = rom[at:T.end_of(rom, at)]
        if 12 < len(raw) and all(c >= 0x20 or c == 1 or 0x0E <= c < 0x18 for c in raw[:-1]):
            return event, text
    raise SystemExit("error: no such event")


def play(path, a):
    from snesdis.emu import jobs, mesen
    from snesdis.emu.ram import get
    original = profile.current().read_rom()
    event, _text = spoken(original)
    out = os.path.join(_ROOT, a.out)
    os.makedirs(out, exist_ok=True)
    got = {}
    m = mesen.Mesen(os.path.join(out, "home"))
    for name, rom, states, numbers in (("original", os.path.join(_ROOT, "baserom.sfc"), a.base, (event,)), ("edited", path, a.states, (event, NEW))):
        jobs.use_rom(rom)
        m.load(rom)
        for number in numbers:
            shot = {}

            def look(m_, f, w):
                lines = [get(w, LETTERS + 0x80 * i, 0x80).to_bytes(0x80, "little").split(b"\0")[0] for i in range(3)]
                if len(b"".join(lines)) >= len(b"".join(shot.get("lines", [b""]))):
                    shot["lines"], shot["word"] = lines, get(w, 0x403000 + WORD - 0x7000, 2)
                if name == "edited" and number == NEW and f == 200:
                    picture(m_, os.path.join(out, "shown.png"))
            r = jobs.run_job(m, {"id": "x", "state": os.path.join(_ROOT, states, "party.mss"), "frames": 240, "action": {"event": "%03X" % number}}, on_frame_extra=look)
            got[name, number] = shot
            print("%s, event $%03X: fired in frame %s, %d letters in the window, w%04X = $%04X" % (name, number, r["fired"], sum(map(len, shot["lines"])), WORD, shot["word"]))
    m.close()
    want = [bytes(T.letter(c) for c in x) for x in LINES] + [b""]
    checks = (("the new event ran to its word", got["edited", NEW]["word"] == VALUE), ("the new text is in the window", got["edited", NEW]["lines"] == want),
              ("the text of event $%03X is that of the original" % event, got["edited", event]["lines"] == got["original", event]["lines"] and any(got["original", event]["lines"])))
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
    ap.add_argument("--out", default="build/scriptedit")
    ap.add_argument("--base", default="build/states/base", help="start states of the original")
    ap.add_argument("--states", default="build/states/edited", help="start states of the edited ROM: mkstate.py --rom ROM --states DIR")
    a = ap.parse_args()
    return make(a.path) if a.command == "make" else play(os.path.abspath(a.path), a)


if __name__ == "__main__":
    sys.exit(main())
