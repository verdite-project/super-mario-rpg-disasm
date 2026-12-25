"""Texts, windows, world map, colours, tiles and tile maps of the pages and scenes as files (docs/formats/menu.md).

    python tools/formats/menu/cli.py extract  [--assets assets/menu]
    python tools/formats/menu/cli.py build    [--assets assets/menu] [--build-dir build/default]
    python tools/formats/menu/cli.py verify   [--build-dir build/default]     both, in a fresh directory, and the comparison with the ROM
    python tools/formats/menu/cli.py stats                                    counts what the ROM holds; which file belongs to which packed block
    python tools/formats/menu/cli.py manifest                                 write db/assets/menu.txt

`build` extracts a missing or empty tree first and never changes one that is there. The packed blocks among the files go through the codec `packed`, which
packs them and finds room.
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
import menuscreens as S                 # noqa: E402
import menutree as M                    # noqa: E402
from menufile import MenuError          # noqa: E402

HEAD = """# Texts, tables, colours and pictures of the pages and scenes, rebuilt by tools/formats/menu/cli.py from assets/menu/: docs/formats/menu.md.
# Written by `python tools/formats/menu/cli.py manifest`. Its packed blocks stand in packed.txt.
!build {python} tools/formats/menu/cli.py build --build-dir {build}

"""


def verify(rom, build_dir):
    top = os.path.join(build_dir, "verify", "menu")
    shutil.rmtree(top, ignore_errors=True)
    M.extract(rom, top)
    out, want = M.build(rom, top), M.original(rom)
    out.update(M.build_blocks(rom, top))
    ranges = len(want)
    want.update(M.packed(rom))
    bad = [n for n in want if out.get(n) != want[n]]
    print("menu: %d ranges and %d packed blocks, %d bytes in %d files: %s" % (
        ranges, len(want) - ranges, sum(map(len, want.values())), sum(len(f) for _d, _s, f in os.walk(top)), "DIFFERENT: " + ", ".join(bad) if bad else "all as in the ROM"))
    return int(bool(bad))


def stats(rom):
    blocks = M.packed(rom)
    for name, (address, size, label) in M.ALL.items():
        print("%02X:%04X-%04X  %5d bytes  %-22s %s" % (address >> 16, address & 0xFFFF, (address & 0xFFFF) + size - 1, size, label, name if name in M.RANGES else "windows.txt"))
    for block, lst in sorted(S.parts().items()):
        for offset, size, kind, name in lst if block in blocks else ():
            table = {"colours": S.COLOURS, "tiles": S.SHEETS, "maps": S.MAPS}.get(kind)
            what = "" if table is None else table[name][3] if kind == "colours" else table[name].what
            print("%-15s %5d bytes from %04X  %-32s %s" % (block, size or len(blocks[block]) - offset, offset, "colours.txt [%s]" % name if kind == "colours" else
                                                          "course.txt" if kind == "course" else "%s/%s" % (kind, os.path.basename(S.path_of("", kind, name))), what))
    print("%d ranges, %d packed blocks: %d bytes" % (len(M.ALL), len(blocks), sum(r[1] for r in M.ALL.values()) + sum(map(len, blocks.values()))))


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
            folder = os.path.join(a.build_dir, "assets", "menu")
            os.makedirs(folder, exist_ok=True)
            for name, data in out.items():
                with open(os.path.join(folder, name + ".bin"), "wb") as f:
                    f.write(data)
        elif a.command == "verify":
            return verify(rom, a.build_dir)
        elif a.command == "stats":
            stats(rom)
        else:
            with open(os.path.join(root, "db", "assets", "menu.txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write(HEAD + "".join("%02X:%04X  +$%X  {build}/assets/menu/%s.bin  label=%s\n" % (x >> 16, x & 0xFFFF, size, n, label)
                                       for n, (x, size, label) in sorted(M.ALL.items(), key=lambda r: r[1][0])))
    except MenuError as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
