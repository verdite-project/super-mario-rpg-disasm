"""The scripts of the monsters as text files (docs/formats/monster-scripts.md).

    python tools/formats/monster/cli.py extract  [--assets assets/monster]
    python tools/formats/monster/cli.py build    [--assets assets/monster] [--build-dir build/default]
    python tools/formats/monster/cli.py verify   [--build-dir build/default]   both, in a fresh directory, and the comparison with the ROM
    python tools/formats/monster/cli.py stats                                  counts what the ROM holds
    python tools/formats/monster/cli.py manifest                               write db/assets/monster.txt

`build` extracts a missing or empty tree first and never changes one that is there. All addresses are calculated.
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
import monstertree as M                 # noqa: E402
import monsterscript as S               # noqa: E402
from battletext import BattleError      # noqa: E402

HEAD = """# The scripts of the monsters, rebuilt by tools/formats/monster/cli.py from assets/monster/: docs/formats/monster-scripts.md.
# Written by `python tools/formats/monster/cli.py manifest`.
!build {python} tools/formats/monster/cli.py build --build-dir {build}

"""


def verify(rom, build_dir):
    top = os.path.join(build_dir, "verify", "monster")
    shutil.rmtree(top, ignore_errors=True)
    M.extract(rom, top)
    out, want = M.build(rom, top), M.original(rom)
    bad = [n for n in want if out.get(n) != want[n]]
    print("monster: %d scripts, %d bytes: %s" % (M.COUNT, len(want["scripts"]), "DIFFERENT: " + ", ".join(bad) if bad else "all as in the ROM"))
    return int(bool(bad))


def stats(rom):
    """How often each command and condition is used."""
    data, names = M.original(rom), M.B.names(rom)
    count, starts, size = {}, set(M.places(data)), 0
    for at in M.places(data):
        pos = at
        for _part in S.PARTS:
            commands, pos = S.part_at(data["scripts"], pos)
            for c in commands:
                word = " ".join(S.line(c, names).split()[:2 if c[0] == S.IF else 1])
                count[word] = count.get(word, 0) + 1
        size += pos - at
    print("%d scripts, %d different; %d of %d bytes" % (M.COUNT, len(starts), size, len(data["scripts"])))
    known = ["attack", "bytes"] + list(S.COMMANDS) + ["if " + c for c in S.CONDITIONS]
    for word in known:
        print("%6d  %s" % (count.get(word, 0), word))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("extract", "build", "verify", "stats", "manifest"))
    root = profile.current().root
    ap.add_argument("--assets", default=M.assets_dir())
    ap.add_argument("--build-dir", default=os.path.join(root, "build", "default"))
    a = ap.parse_args()
    rom = profile.current().read_rom()
    try:
        if a.command == "extract":
            M.extract(rom, a.assets)
        elif a.command == "build":
            if not os.path.isdir(a.assets) or not os.listdir(a.assets):
                M.extract(rom, a.assets)
            out = M.build(rom, a.assets)
            folder = os.path.join(a.build_dir, "assets", "monster")
            os.makedirs(folder, exist_ok=True)
            for name, data in out.items():
                with open(os.path.join(folder, name + ".bin"), "wb") as f:
                    f.write(data)
        elif a.command == "verify":
            return verify(rom, a.build_dir)
        elif a.command == "stats":
            stats(rom)
        else:
            with open(os.path.join(root, "db", "assets", "monster.txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write(HEAD + "".join("%02X:%04X  +$%X  {build}/assets/monster/%s.bin  label=%s\n" % (x >> 16, x & 0xFFFF, size, n, label)
                                       for n, (x, size, label) in M.RANGES.items()))
    except BattleError as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
