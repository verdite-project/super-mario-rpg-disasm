"""The packed blocks as files (docs/formats/packing.md).

    python tools/formats/packed/cli.py extract  [--assets assets/packed]
    python tools/formats/packed/cli.py build    [--assets assets/packed] [--build-dir build/packed]
    python tools/formats/packed/cli.py verify   [--build-dir build/packed]     both, in a fresh directory, and the comparison with the ROM
    python tools/formats/packed/cli.py manifest                                write db/assets/packed.txt
    python tools/formats/packed/cli.py fields                                  print the lines of db/modules/packing/trace.txt for the tables
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (_ROOT, os.path.join(_ROOT, "tools"), os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import packedtree as T          # noqa: E402
import packing as P             # noqa: E402
from snesdis import profile     # noqa: E402
from snesdis.c816 import to_off     # noqa: E402


def verify(build_dir):
    top, out = os.path.join(build_dir, "verify"), os.path.join(build_dir, "verify-bin")
    for d in (top, out):
        shutil.rmtree(d, ignore_errors=True)
    T.extract(top)
    notes = T.build(top, out)
    rom, bad, size = profile.current().read_rom(), [], 0
    for address, length, name, _label in T.ranges():
        with open(os.path.join(out, name + ".bin"), "rb") as f:
            data = f.read()
        size += length
        if data != rom[to_off(address):to_off(address) + length]:
            bad.append(name)
    print("packed: %d ranges, %d bytes of the ROM: %s" % (len(T.ranges()), size,
                                                          "all as in the ROM" if not bad and not notes else "DIFFERENT: " + ", ".join(bad + notes)))
    return int(bool(bad or notes))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("extract", "build", "verify", "manifest", "fields"))
    ap.add_argument("--assets", default=T.assets_dir())
    ap.add_argument("--build-dir", default=os.path.join(profile.current().root, "build", "packed"))
    a = ap.parse_args()
    try:
        if a.command == "extract":
            T.extract(a.assets)
        elif a.command == "build":
            if not os.path.isdir(a.assets) or not os.listdir(a.assets):
                T.extract(a.assets)
            for note in T.build(a.assets, os.path.join(a.build_dir, "assets", "packed")):
                print("packed: " + note)
        elif a.command == "verify":
            return verify(a.build_dir)
        elif a.command == "fields":
            print(T.fields(), end="")
        else:
            with open(T.MANIFEST, "w", encoding="utf-8", newline="\n") as f:
                f.write(T.manifest())
    except (T.TreeError, P.PackError) as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
