"""Checks of the sound codec beyond the round trip.

    python tools/formats/sound/selftest.py errors            edits that must be refused, and some that must not
    python tools/formats/sound/selftest.py edit DIR          copies the asset tree to DIR and makes the edits below
    python tools/formats/sound/selftest.py play [--build-dir build/sound-edit]      builds that tree with --mod and plays it

The edits: song 10 gets 32 notes in front of its track 0, so that everything behind it in the ROM moves; the first note of
song 29 is another one; instrument 82, which song 29 uses, is tuned two semitones higher; instrument 85, also of song 29, gets
the half of its values; effect 1, with which a screen of the menus opens, gets another note. `play` lets both games run the
input script power_on: song 10 plays at the title, song 29 in the menu of the saved games. All of this has to be heard in the
registers of the sound chip and found in its memory, and all other notes have to be as before. The asset tree itself is never
changed.
"""
import argparse
import contextlib
import io
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402
import portlog                          # noqa: E402
import soundbuild as B                  # noqa: E402
import soundlayout as L                 # noqa: E402
import soundmanifest as M               # noqa: E402
import soundsamples as samples          # noqa: E402
from soundlayout import SoundError      # noqa: E402

ROOT = profile.current().root
SONG, MENU_SONG = 10, 29
TUNED, HALVED = 82, 85
STEPS = ("c", "e", "g", "b", "a", "f", "d", "g#")
PITCHES = (0, 4, 7, 11, 9, 5, 2, 8)             # semitones over the first
NEW_NOTES = 32
FRAMES, LOOK = 2900, 1480                       # song 29 is in sound memory at the second
SEMITONE = 2 ** (1 / 12)
WITHIN = 0.004                                  # of a pitch: the program calculates with whole numbers


def path(tree, name):
    return os.path.join(tree, *name.split("/"))


def change(name, pattern, new, count=1):
    """An edit of a text file: the first match of the pattern is replaced."""
    def edit(tree):
        with open(path(tree, name), encoding="utf-8") as f:
            s, n = re.subn(pattern, lambda m: m.expand(new), f.read(), count=count, flags=re.M)
        if not n:
            raise AssertionError("%s: nothing matches %s" % (name, pattern))
        with open(path(tree, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(s)
    return edit


def first(words, song=SONG):
    """An edit that puts events in front of track 0."""
    return change("songs/%02d.txt" % song, r"^track 0\n", "track 0\n  " + words + "\n")


def scaled(n, factor):
    def edit(tree):
        name = path(tree, "samples/%03d.wav" % n)
        with wave.open(name, "rb") as w:
            count = w.getnframes()
            values = struct.unpack("<%dh" % count, w.readframes(count))
        sound(n, [int(v * factor) for v in values])(tree)
    return edit


def sound(n, values):
    def edit(tree):
        with wave.open(path(tree, "samples/%03d.wav" % n), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(samples.RATE)
            w.writeframes(struct.pack("<%dh" % len(values), *values))
    return edit


def both(*edits):
    def edit(tree):
        for e in edits:
            e(tree)
    return edit


def tuned(n, by):
    def edit(tree):
        with open(path(tree, "samples/%03d.blocks" % n), encoding="utf-8") as f:
            old = int(re.search(r"^tuning (-?\d+)", f.read(), re.M)[1])
        change("samples/%03d.blocks" % n, r"^tuning -?\d+", "tuning %d" % (old + by))(tree)
    return edit


PHRASE = "tempo=81 instrument=30 pan=128 octave=5 volume=125 " + " ".join("%s:6" % STEPS[i % 8] for i in range(NEW_NOTES))
EDITS = both(first(PHRASE), change("songs/29.txt", r"(\A[\s\S]*?loop_point [^:]*) c:16", r"\1 f:16"), tuned(TUNED, 512), scaled(HALVED, 0.5),
             change("effects_field.txt", r"^(1\.0:\n.*) c:6", r"\1 g:6"))


def edited(out):
    if os.path.exists(out):
        raise SystemExit("selftest: %s is there already" % out)
    if not os.path.isdir(M.assets_dir()):
        B.extract(profile.current().read_rom(), M.assets_dir())
    shutil.copytree(os.path.dirname(M.assets_dir()), out)
    EDITS(os.path.join(out, "sound"))


# ---------------------------------------------------------------------------------- in the emulator
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("%s failed:\n%s" % (" ".join(args), r.stdout[-3000:]))
    return r.stdout


def listen(rom, out):
    """-> ([(song, [(frame, voice, slot, pitch)])], sound memory)."""
    run("tools/formats/sound/portlog.py", rom, "inputs/power_on.inp", "--frames", str(FRAMES), "--memory", str(LOOK), "--out", out)
    found, memory = [], b""
    order = next(str(n) for n, name in portlog.commands().items() if name == "SOUND_PLAY_SONG")
    with open(os.path.join(ROOT, out, "ports.txt"), encoding="utf-8") as f:
        for line in f:
            kind, *t = line.split()
            if kind == "M":
                memory = bytes.fromhex(t[0])
            elif kind == "C" and t[1] == order:
                found.append((int(t[2]), []))
            elif kind == "K" and found:
                found[-1][1].append(tuple(int(x) for x in t[:4]))
    return found, memory


def semitones(a, b):
    return 12 * math.log2(b / a)


def play(build):
    tree = os.path.join(ROOT, build, "tree")
    shutil.rmtree(tree, ignore_errors=True)
    edited(tree)
    log = run("tools/build.py", "--build-dir", build, "--mod", "--assets", tree)
    print("\n".join(x for x in log.splitlines() if x.startswith("MOD BUILD")))
    (old, memory), (new, new_memory) = listen("baserom.sfc", build + "/emu-a"), listen(build + "/%s.sfc" % profile.current().name, build + "/emu-b")
    good = []

    def said(ok, text):
        good.append(ok)
        print("%-5s %s" % ("ok" if ok else "WRONG", text))
    said([s for s, _n in old] == [s for s, _n in new] == [SONG, MENU_SONG, SONG], "both games play the songs %s" % ", ".join(str(s) for s, _n in new))

    def voice(part, v):
        return [n for n in part[1] if n[1] == v]
    for k in (0, 2):
        a, b = voice(old[k], 0), voice(new[k], 0)
        heard = 0
        while heard < min(NEW_NOTES, len(b)) and abs(semitones(b[0][3], b[heard][3]) - PITCHES[heard % 8]) < 12 * math.log2(1 + WITHIN):
            heard += 1
        rest = [n[2:] for n in b[NEW_NOTES:]]
        same = sum(x == y for x, y in zip([n[2:] for n in a], rest))
        said(heard == NEW_NOTES and same == min(len(a), len(rest)) and same > 0 and [n[3] for n in a[:8]] != [n[3] for n in b[:8]],
             "song %d, voice 0: %d of %d new notes in their pitch, then %d of %d as before" % (SONG, heard, NEW_NOTES, same, min(len(a), len(rest))))
        count = same = 0
        for v in range(1, 6):               # effects take 6 and 7
            x, y = [[n[2:] for n in voice(p, v)] for p in (old[k], new[k])]
            count += min(len(x), len(y))
            same += sum(i == j for i, j in zip(x, y))
        said(count > 20 and count == same, "song %d, voices 1-5: %d of %d notes as before" % (SONG, same, count))

    a, b = old[1], new[1]
    x, y = voice(a, 0), voice(b, 0)
    said(abs(semitones(x[0][3], y[0][3]) - 5) < 0.07 and abs(semitones(x[1][3], y[1][3])) < 0.001,
         "song %d, voice 0: first note $%04X, now $%04X: %+.2f semitones; the second $%04X and $%04X" % (MENU_SONG, x[0][3], y[0][3], semitones(x[0][3], y[0][3]), x[1][3], y[1][3]))
    # instrument 82 is one slot of the song: all its notes are two semitones higher, those of the others are as before
    moved, kept, strange = {}, {}, 0
    for v in range(8):
        x, y = voice(a, v), voice(b, v)
        for i, (m, n) in enumerate(zip(x, y)):
            step = semitones(m[3], n[3])
            if m[2] != n[2] or (v == 0 and i == 0) or m[2] < 10:
                continue
            if abs(step - 2) < 0.07:
                moved[m[2]] = moved.get(m[2], 0) + 1
            elif step == 0:
                kept[m[2]] = kept.get(m[2], 0) + 1
            else:
                strange += 1
    said(len(moved) == 1 and not set(moved) & set(kept) and len(kept) > 3 and not strange,
         "song %d: %s of instrument %d two semitones higher; %d notes of %d others as before, %d strange"
         % (MENU_SONG, " and ".join("%d notes" % n for n in moved.values()) or "no note", TUNED, sum(kept.values()), len(kept), strange))
    cursor = [[n for n in p[1] if n[2] == 5] for p in (a, b)]
    steps = [semitones(m[3], n[3]) for m, n in zip(*cursor)]
    said(len(steps) > 2 and all(abs(s - 7) < 0.07 or s == 0 for s in steps) and any(s for s in steps),
         "effect 1: %s semitones" % ", ".join("%+.2f" % s for s in steps))
    was, now = [samples.read_files(os.path.join(t, "samples", "%03d" % HALVED))[0] for t in (M.assets_dir(), os.path.join(tree, "sound"))]
    said(was in memory and was not in new_memory and now in new_memory, "instrument %d: its %d new bytes are in the sound memory, the old ones are not" % (HALVED, len(now)))
    print("PROVED" if all(good) else "NOT PROVED")
    return int(not all(good))


# ---------------------------------------------------------------------------------- refused edits
def errors():
    tree = M.assets_dir()
    rom = profile.current().read_rom()
    if not os.path.isdir(tree):
        B.extract(rom, tree)
    drop = change("effects_field.txt", r"^left_over.*\n", "", 0)
    ten, prog = "songs/%02d.txt" % SONG, "program/driver.s"
    sine = [int(9000 * math.sin(i / 9)) for i in range(16 * 5000)]
    noise = "".join(" %s:%d" % (STEPS[i * 7 % 8], 7 + i % 90) for i in range(500))
    cases = [
        ("the edits of `play`", EDITS, None),
        ("a comment", change(ten, r"^track 0", "// text\ntrack 0 // more"), None),
        ("a comment in the program", change(prog, r"\A", "; text\n"), None),
        ("a longer effect in place of bytes nobody reads", both(drop, change("effects_field.txt", r"^(1\.0:\n)", r"\1  c:6 d:6 e:6\n")), None),
        ("a shorter sample", sound(HALVED, sine[:1600]), None),
        ("a longer sample when another one is shorter", both(sound(HALVED, sine[:3200]), sound(20, sine[:160]), change("samples/020.blocks", r"^loop \d+", "loop 9")), None),
        ("a longer sample alone", sound(HALVED, sine[:3200]), "more than their place in the ROM"),
        ("a song that lies over effects", both(first(noise * 4), lambda t: shutil.copy(path(t, "songs/%02d.txt" % MENU_SONG), path(t, "songs/72.txt"))), None),
        ("unknown command", first("tempoo=4"), "there is no command"),
        ("value too large", first("volume=337"), "is not in 0 to 255"),
        ("too many values", first("tempo=3,4"), "takes 1 values"),
        ("unknown note", first("h:12"), "there is no note"),
        ("length of 0", first("c:0"), "is not in 1 to 256"),
        ("events behind the end", first("end c:12"), "behind the `end`"),
        ("no end", change(ten, r"\n  end\ntrack 1", "\ntrack 1"), "want `end`"),
        ("loop without end", first("loop=2 c:12"), "without its end"),
        ("end without loop", first("loop_end"), "without a `loop`"),
        ("four loops", first("loop=2 " * 4 + "c:12 " + "loop_end " * 4), "more than 3 loops"),
        ("loop of 1 round that is left", first("loop=1 c:12 loop_leave d:12 loop_end"), "loop of 1 round"),
        ("loop_until without a note", first("loop=2 loop_until"), "in a loop with `loop_until`"),
        ("echo delay too large", first("echo=36,20,20"), "from 0 to 15"),
        ("echo with a filter", change(ten, r"^echo delay=\d+", "echo delay=37"), "is not in 0 to 15"),
        ("instrument with a wrong volume", change(ten, r"^(instrument 30 volume=)", r"\1 "), r"want `instrument \.\. volume=\.\.`"),
        ("effects that lead to each other", change("effects_field.txt", r"^1\.0:\n.*\n2\.0:\n.*\n", "1.0:\n  go_track0=2\n2.0:\n  go_track0=1\n"), "goes round"),
        ("loop without a note", change(ten, r"\n  end\ntrack 1", "\n  loop_point end\ntrack 1"), "no note, rest or tie"),
        ("command for effects", first("go_track0=3"), "only for effects"),
        ("track twice", change(ten, r"^track 1$", "track 0"), "there twice"),
        ("unknown instrument", change(ten, r"^instrument 30", "instrument 127"), "no instrument 127"),
        ("instrument without a line", first("instrument=99"), "has no line"),
        ("samples that run into the echo buffer", change(ten, r"^echo delay=\d+", "echo delay=15"), "echo buffer"),
        ("too many instruments", change(ten, r"^(instrument 30 .*)", r"\1" + "".join("\ninstrument %d volume=1" % i for i in range(36, 60))),
         "more than 32"),
        ("a song longer than the sound memory", first(noise * 11), "up to the samples"),
        ("songs longer than the room in the ROM", both(*[first(noise * 3, i) for i in range(1, 9)]), "more than their place in the ROM"),
        ("loop behind the end", change("samples/020.blocks", r"^loop \d+", "loop 7000"), "the sample has"),
        ("no tuning", change("samples/020.blocks", r"^tuning.*\n", ""), "want a line `tuning`"),
        ("priority missing", change("effects_field.txt", r"^priorities 16:.*\n", ""), "want the priorities"),
        ("priority too large", change("effects_field.txt", r"^priorities 16: \d+", "priorities 16: 16"), "is not in 0 to 15"),
        ("events that nothing leads to", change("effects_battle.txt", r"^0\.0:.*\n", ""), "nothing leads here"),
        ("mark twice", change("effects_battle.txt", r"^0\.0:", "0.0: 0.0:"), "there twice"),
        ("jump to no track", change("effects_field.txt", r"go_track0=\d+", "go_track0=255"), "there is no track 255.0"),
        ("effects longer than the room", change("effects_battle.txt", r"^(0\.0:\n)", r"\1  " + "c:7 " * 40 + "\n"), "more than are sent"),
        ("program longer than the room", change("program/main.s", r"^(Driver_Start:\n)", r"\1        nop\n" * 1), "behind the start of its variables"),
        ("mistake in the program", change("program/main.s", r"^        clrp", "        clrx"), "sound CPU"),
        ("file that nobody reads", lambda t: shutil.copy(path(t, "songs/01.txt"), path(t, "songs/74.txt")), "no such number"),
        ("file missing", lambda t: os.remove(path(t, "samples/020.wav")), "is missing"),
    ]
    bad = 0
    for name, edit, want in cases:
        with tempfile.TemporaryDirectory() as tmp:
            copy = os.path.join(tmp, "sound")
            shutil.copytree(tree, copy)
            edit(copy)
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    B.build(rom, copy)
                got = None
            except SoundError as e:
                got = str(e).replace(copy, "")
        ok = got is None if want is None else got is not None and re.search(want, got) is not None
        bad += not ok
        print("%-6s %-46s %s" % ("ok" if ok else "WRONG", name, got or "built"))
    print("sound codec self-test: %d case(s), %d failure(s)" % (len(cases), bad))
    return int(bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("errors", "edit", "play"))
    ap.add_argument("dir", nargs="?")
    ap.add_argument("--build-dir", default="build/sound-edit")
    a = ap.parse_args()
    if a.command == "errors":
        return errors()
    if a.command == "play":
        return play(a.build_dir)
    if not a.dir:
        ap.error("edit needs a directory")
    edited(a.dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
