"""Where the tables of the maps lie, and which of them is which file for the linker (docs/formats/map.md)."""
import os

from snesdis import profile
from snesdis.c816 import fa, to_off

MAPS, SETS, PALETTES, GROUND = 512, 156, 94, 1024
ROW_COUNT, MASK_KINDS, MASK_PICTURES = 256, 256, 256
# name: (address, length). Each is a range of its own in db/assets/map.txt
RANGES = {
    "MaskKinds": (0xDCEA00, 0x500),
    "CellQuarters": (0xDCF600, 0x200),
    "Slopes": (0xDCF800, 0x800),
    "Screens": (0xDD0000, 0x30),
    "Records": (0xDD0040, 18 * MAPS),
    "GraphicsSets": (0xDD2440, 15 * SETS),
    "Ways": (0xDD2D64, 0x1BA1),
    "Masks": (0xDD4905, 0x15B8),
    "TileChanges": (0xDD5EBD, 0x2EF3),
    "CellChanges": (0xDD8DB0, 0xCFF),
    "MovingTiles": (0xDD9AAF, 0x242),
    "MovingColours": (0xDD9CF1, 0x1C5),
    "MaskPictures": (0xDDE000, 0x2000),
    "Floors": (0xE0E000, 0x1DC5),
    "Objects": (0xD48000, 0x7017),
    "Colours": (0xE4A000, 0xD4 * PALETTES),
    "ColourRows": (0xF7A000, 30 * ROW_COUNT),
    "Ground0": (0xFDC000, 6 * GROUND),
    "Ground1": (0xFDD800, 6 * GROUND),
    "ColourRow0": (0xFDFF02, 30),
}
MANIFEST = os.path.join(profile.current().root, "db", "assets", "map.txt")


def rom():
    return profile.current().read_rom()


def original(data, name):
    address, length = RANGES[name]
    return data[to_off(address):to_off(address) + length]


def bank_offset(name):
    return RANGES[name][0] & 0xFFFF


def assets_dir():
    top = os.environ.get(profile.current().var("ASSETS")) or os.path.join(profile.current().root, "assets")
    return os.path.join(top, "map")


def manifest():
    rows = ["# db/assets/map.txt -- the tables of the maps, built by tools/formats/map/cli.py from assets/map/.",
            "# Written by `python tools/formats/map/cli.py manifest`. The packed blocks of the maps go through db/assets/packed.txt.",
            "!build {python} tools/formats/map/cli.py build --build-dir {build}", ""]
    for name, (address, length) in sorted(RANGES.items(), key=lambda r: to_off(r[1][0])):
        rows.append("%s  +$%X  {build}/assets/map/%s.bin  label=Map_%s" % (fa(address), length, name, name))
    return "\n".join(rows) + "\n"
