"""The texts of the field as files (docs/formats/text.md).

    python tools/formats/text/cli.py extract  [--assets assets/text]
    python tools/formats/text/cli.py build    [--assets assets/text] [--build-dir build/default]
    python tools/formats/text/cli.py verify   [--build-dir build/text]     both, in a fresh directory, and the comparison with the ROM
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import textfiles as F           # noqa: E402
from snesdis import profile     # noqa: E402


def verify(rom, build_dir):
    top = os.path.join(build_dir, "verify", "text")
    shutil.rmtree(top, ignore_errors=True)
    F.extract(rom, top)
    out = F.build(rom, top)
    bad = [name for name, (a, size) in F.PARTS.items() if out[name] != rom[F.off(a):F.off(a) + size]]
    print("text: %d numbers in %d blocks, %d bytes: %s" % (8 * F.BLOCK, 8, sum(end for _b, _c, end, _r in F.BANKS), "DIFFERENT: " + ", ".join(bad) if bad else "all as in the ROM"))
    return int(bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("extract", "build", "verify"))
    ap.add_argument("what", nargs="*")
    ap.add_argument("--assets", default=F.assets_dir())
    ap.add_argument("--build-dir", default=os.path.join(profile.current().root, "build", "text"))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    rom = profile.current().read_rom()
    try:
        if a.command == "extract":
            F.extract(rom, a.assets)
        elif a.command == "build":
            if not os.path.isdir(a.assets) or not os.listdir(a.assets):
                F.extract(rom, a.assets)
            folder = os.path.join(a.build_dir, "assets", "text")
            os.makedirs(folder, exist_ok=True)
            for name, data in F.build(rom, a.assets).items():
                with open(os.path.join(folder, name), "wb") as f:
                    f.write(data)
        else:
            return verify(rom, a.build_dir)
    except F.FileError as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
