"""The scripts of the field as files (docs/script.md).

    python tools/formats/script/cli.py extract  [--assets assets/script]
    python tools/formats/script/cli.py build    [--assets assets/script] [--build-dir build/default]
    python tools/formats/script/cli.py verify   [--build-dir build/script]  both, in a fresh directory, and the comparison with the ROM
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import scriptfiles as F         # noqa: E402
from snesdis import profile     # noqa: E402


def verify(rom, build_dir):
    top = os.path.join(build_dir, "verify", "script")
    shutil.rmtree(top, ignore_errors=True)
    F.extract(rom, top)
    out = F.build(top)
    bad = ["%02X" % s[0] for s in F.BANKS if F.whole_bank(rom, s, out[s[0]][0]) != rom[F.offset(s[0]):F.offset(s[0]) + s[5]]]
    print("script: %d scripts, %d bytes: %s" % (sum(s[3] for s in F.BANKS), sum(len(d) for d, _p in out.values()), "DIFFERENT: bank " + ", ".join(bad) if bad else "all as in the ROM"))
    return int(bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("extract", "build", "verify"))
    ap.add_argument("what", nargs="*")
    ap.add_argument("--assets", default=F.assets_dir())
    ap.add_argument("--build-dir", default=os.path.join(profile.current().root, "build", "script"))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    rom = profile.current().read_rom()
    try:
        if a.command == "extract":
            F.extract(rom, a.assets)
        elif a.command == "build":
            if not os.path.isdir(a.assets) or not os.listdir(a.assets):
                F.extract(rom, a.assets)
            folder = os.path.join(a.build_dir, "assets", "script")
            os.makedirs(folder, exist_ok=True)
            out = F.build(a.assets)
            for spec in F.BANKS:
                with open(os.path.join(folder, "bank_%02x.bin" % spec[0]), "wb") as f:
                    f.write(F.whole_bank(rom, spec, out[spec[0]][0]))
        else:
            return verify(rom, a.build_dir)
    except F.FileError as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
