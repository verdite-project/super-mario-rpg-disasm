"""Monsters, things, spells, levels, formations, shops and texts of the battle as files (docs/formats/battle-data.md).

    python tools/formats/battle/cli.py extract  [--assets assets/battle]
    python tools/formats/battle/cli.py build    [--assets assets/battle] [--build-dir build/default]
    python tools/formats/battle/cli.py verify   [--build-dir build/default]   both, in a fresh directory, and the comparison with the ROM
    python tools/formats/battle/cli.py stats                                  counts what the ROM holds
    python tools/formats/battle/cli.py manifest                               write db/assets/battle.txt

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
import battletables as T                # noqa: E402
import battletree as B                  # noqa: E402
from battletext import BattleError      # noqa: E402

HEAD = """# The tables of the battle, rebuilt by tools/formats/battle/cli.py from assets/battle/: docs/formats/battle-data.md.
# Written by `python tools/formats/battle/cli.py manifest`.
!build {python} tools/formats/battle/cli.py build --build-dir {build}

"""


def verify(rom, build_dir):
    top = os.path.join(build_dir, "verify", "battle")
    shutil.rmtree(top, ignore_errors=True)
    B.extract(rom, top)
    out, want = B.build(rom, top), B.original(rom)
    bad = [n for n in want if out.get(n) != want[n]]
    print("battle: %d ranges, %d bytes in %d files: %s" % (len(want), sum(map(len, want.values())), len(T.FILES),
                                                         "DIFFERENT: " + ", ".join(bad) if bad else "all as in the ROM"))
    return int(bool(bad))


def stats(rom):
    d = B.original(rom)
    for name, (address, size, label) in T.RANGES.items():
        print("%02X:%04X-%04X  %5d bytes  %-22s %s" % (address >> 16, address & 0xFFFF, (address & 0xFFFF) + size - 1, size, label, name))
    for name in T.ADDRESSES:
        at = T.places(d, name)
        print("%s: %d addresses, %d different" % (name, len(at), len(set(at))))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("extract", "build", "verify", "stats", "manifest"))
    root = profile.current().root
    ap.add_argument("--assets", default=B.assets_dir())
    ap.add_argument("--build-dir", default=os.path.join(root, "build", "default"))
    a = ap.parse_args()
    rom = profile.current().read_rom()
    try:
        if a.command == "extract":
            B.extract(rom, a.assets)
        elif a.command == "build":
            if not os.path.isdir(a.assets) or not os.listdir(a.assets):
                B.extract(rom, a.assets)
            out = B.build(rom, a.assets)
            folder = os.path.join(a.build_dir, "assets", "battle")
            os.makedirs(folder, exist_ok=True)
            for name, data in out.items():
                with open(os.path.join(folder, name + ".bin"), "wb") as f:
                    f.write(data)
        elif a.command == "verify":
            return verify(rom, a.build_dir)
        elif a.command == "stats":
            stats(rom)
        else:
            with open(os.path.join(root, "db", "assets", "battle.txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write(HEAD + "".join("%02X:%04X  +$%X  {build}/assets/battle/%s.bin  label=%s\n" % (x >> 16, x & 0xFFFF, size, n, label)
                                       for n, (x, size, label) in T.RANGES.items()))
    except BattleError as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
