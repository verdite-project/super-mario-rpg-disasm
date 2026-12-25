"""The maps as files (docs/formats/map.md, docs/formats/graphics.md).

    python tools/formats/map/cli.py extract  [--assets assets/map]
    python tools/formats/map/cli.py build    [--assets assets/map] [--build-dir build/map]
    python tools/formats/map/cli.py refresh  [--assets assets/map]     after an edit: draw the pictures again, all copies of a shared block alike
    python tools/formats/map/cli.py verify   [--build-dir build/map]   write all files, read them, compare with the ROM
    python tools/formats/map/cli.py manifest                           write db/assets/map.txt
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (_ROOT, os.path.join(_ROOT, "tools"), os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import maplayout as L           # noqa: E402
import maptree                  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("extract", "build", "refresh", "verify", "manifest"))
    ap.add_argument("--assets", default=L.assets_dir())
    ap.add_argument("--build-dir", default=os.path.join(_ROOT, "build", "map"))
    a = ap.parse_args()
    try:
        if a.command == "extract":
            maptree.extract(a.assets)
        elif a.command == "build":
            if not os.path.isdir(a.assets) or not os.listdir(a.assets):
                maptree.extract(a.assets)
            maptree.build(a.assets, os.path.join(a.build_dir, "assets", "map"))
        elif a.command == "refresh":
            for note in maptree.refresh(a.assets):
                print("map: " + note)
        elif a.command == "verify":
            bad, count, size = maptree.verify(a.build_dir)
            print("maps: %d maps, %d graphics sets, %d tables, %d packed blocks of %d bytes: %s" % (
                L.MAPS, L.SETS, len(L.RANGES), count, size, "DIFFERENT: " + ", ".join(bad) if bad else "all as in the ROM"))
            return int(bool(bad))
        else:
            with open(L.MANIFEST, "w", encoding="utf-8", newline="\n") as f:
                f.write(L.manifest())
    except maptree.ERRORS as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
