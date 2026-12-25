"""The sprites as files (docs/formats/sprites.md).

    python tools/formats/sprites/cli.py extract  [--assets assets/sprites]
    python tools/formats/sprites/cli.py build    [--assets assets/sprites] [--build-dir build/default]
    python tools/formats/sprites/cli.py verify   [--build-dir build/sprites]     both, in a fresh directory, and the comparison with the ROM
    python tools/formats/sprites/cli.py manifest [--check]                       writes db/assets/sprites.txt; with --check: is it what the tool says?
    python tools/formats/sprites/cli.py stats                                    how many of everything, what no sprite uses, and the room that is left
    python tools/formats/sprites/cli.py show 0 $1B [--build-dir build/sprites]   pictures of all moulds of these sprites, for looking at
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import spritefiles as F         # noqa: E402
from snesdis import profile     # noqa: E402

MANIFEST = "db/assets/sprites.txt"


def verify(rom, build_dir):
    top = os.path.join(build_dir, "verify", "sprites")
    shutil.rmtree(top, ignore_errors=True)
    F.extract(rom, top)
    out, _notes = F.build(top)
    bad = [n for n in F.RANGES if out[n] != F.original(rom, n)]
    print("sprites: %d ranges, %d bytes: %s" % (len(F.RANGES), sum(map(len, out.values())), "DIFFERENT: " + ", ".join(bad) if bad else "all as in the ROM"))
    return int(bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("extract", "build", "verify", "manifest", "stats", "show"))
    ap.add_argument("what", nargs="*")
    ap.add_argument("--assets", default=F.assets_dir())
    ap.add_argument("--build-dir", default=os.path.join(profile.current().root, "build", "sprites"))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    rom = profile.current().read_rom()
    try:
        if a.command == "extract":
            F.extract(rom, a.assets)
        elif a.command == "build":
            if not os.path.isdir(a.assets) or not os.listdir(a.assets):
                F.extract(rom, a.assets)
            folder = os.path.join(a.build_dir, "assets", "sprites")
            os.makedirs(folder, exist_ok=True)
            out, notes = F.build(a.assets, rom)
            for name, data in out.items():
                with open(os.path.join(folder, name + ".bin"), "wb") as f:
                    f.write(data)
            for n in notes:
                print("note: " + n)
        elif a.command == "verify":
            return verify(rom, a.build_dir)
        elif a.command == "manifest":
            path, text = os.path.join(profile.current().root, MANIFEST), "\n".join(F.manifest()) + "\n"
            if a.check:
                with open(path, encoding="utf-8") as f:
                    same = f.read() == text
                print("%s: %s" % (MANIFEST, "as the tool writes it" if same else "OLD: python tools/formats/sprites/cli.py manifest"))
                return int(not same)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        else:
            import spriteviews as V
            V.stats(rom) if a.command == "stats" else V.show(rom, a.what, a.build_dir)
    except F.FileError as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
