"""The scripts of the objects of a battle as text files (docs/formats/battle-scripts.md).

    python tools/formats/battle_script/cli.py extract  [--assets assets/battle_script]
    python tools/formats/battle_script/cli.py build    [--assets assets/battle_script] [--build-dir build/default]
    python tools/formats/battle_script/cli.py verify   [--build-dir build/default]   both, in a fresh directory, and the comparison with the ROM
    python tools/formats/battle_script/cli.py stats                       what there is; how often each command is used
    python tools/formats/battle_script/cli.py uses layer_fx show_picture  where these commands stand
    python tools/formats/battle_script/cli.py docs [--check]              writes the table of the commands; with --check: is it what the tool says?
    python tools/formats/battle_script/cli.py room                        how much longer the scripts can get
    python tools/formats/battle_script/cli.py manifest                    writes db/assets/battle_script.txt

`build` extracts a missing or empty tree first and never changes one that is there. All addresses are calculated.
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import objtree as T             # noqa: E402
import objpages as P            # noqa: E402
from snesdis import profile     # noqa: E402

HEAD = """# The scripts of the objects of a battle, rebuilt by tools/formats/battle_script/cli.py from assets/battle_script/: docs/formats/battle-scripts.md.
# Written by `python tools/formats/battle_script/cli.py manifest`.
!build {python} tools/formats/battle_script/cli.py build --build-dir {build}

"""


def verify(rom, build_dir):
    top = os.path.join(build_dir, "verify", T.CODEC)
    shutil.rmtree(top, ignore_errors=True)
    T.extract(rom, top)
    built, want = T.build(rom, top), T.original(rom)
    bad = [n for n in want if built[n].data != want[n]]
    if sorted((T.RANGES[n].first + at, T.RANGES[n].first + goal) for n, b in built.items() for at, goal in b.fields) != T.fields(rom):
        bad.append("addresses")
    count = sum(isinstance(i, T.L.Op) for b in built.values() for _w, _a, i in b.items)
    print("battle_script: %d commands, %d bytes: %s" % (count, sum(map(len, want.values())), "DIFFERENT: " + ", ".join(bad) if bad else "all as in the ROM"))
    return int(bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("extract", "build", "verify", "stats", "uses", "docs", "room", "manifest"))
    ap.add_argument("what", nargs="*")
    root = profile.current().root
    ap.add_argument("--assets", default=T.assets_dir())
    ap.add_argument("--build-dir", default=os.path.join(root, "build", "default"))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    rom = profile.current().read_rom()
    try:
        if a.command == "extract":
            T.extract(rom, a.assets)
        elif a.command == "build":
            if not os.path.isdir(a.assets) or not os.listdir(a.assets):
                T.extract(rom, a.assets)
            built = T.build(rom, a.assets)
            folder = os.path.join(a.build_dir, "assets", T.CODEC)
            os.makedirs(folder, exist_ok=True)
            for name, b in built.items():
                with open(os.path.join(folder, name + ".bin"), "wb") as f:
                    f.write(b.data)
        elif a.command == "verify":
            return verify(rom, a.build_dir)
        elif a.command == "docs":
            return P.docs(root, a.check)
        elif a.command == "manifest":
            with open(os.path.join(root, "db", "assets", T.CODEC + ".txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write(HEAD + "".join("%02X:%04X  +$%X  {build}/assets/%s/%s.bin  label=%s\n" % (r.first >> 16, r.first & 0xFFFF, r.end - r.first, T.CODEC, n, r.label)
                                       for n, r in sorted(T.RANGES.items(), key=lambda x: x[1].first)))
        else:
            {"stats": P.stats, "uses": P.uses, "room": P.room}[a.command](rom, a.what)
    except (T.ObjError, T.BattleError) as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
