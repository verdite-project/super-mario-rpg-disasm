"""What the generic tools ask the codec of the maps (toolkit/snesdis/codec/registry.py, tools/formats/plugin.py)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import maplayout as L           # noqa: E402

whole = True
# The tables that start with words, the addresses of their lists: (how many, whether the last is the end of all)
WORDS = {"Ways": L.MAPS + 1, "Floors": L.MAPS, "Objects": L.MAPS, "Masks": L.MAPS, "TileChanges": L.MAPS, "CellChanges": L.MAPS, "MovingTiles": 127, "MovingColours": 127}


def _fields(name, data):
    base = L.bank_offset(name)
    return [(2 * i, (data[2 * i] | data[2 * i + 1] << 8) - base & 0xFFFF) for i in range(WORDS[name])]


def pointer_fields(rom):
    out = []
    for name in WORDS:
        address = L.RANGES[name][0]
        out += [(address + at, (address, to), "maps: %s" % name) for at, to in _fields(name, L.original(rom, name))]
    return out


def edited_fields(address, data, _tree):
    """The words lead into the range itself, also when it has grown"""
    for name in WORDS:
        if L.RANGES[name][0] == address:
            return [(at, (address, to)) for at, to in _fields(name, data)]
    return []


def packed_blocks(assets):
    """{name: bytes} of the packed blocks that are files of this codec (tools/formats/packed/packedtree.py)"""
    import mapblocks
    import maptree
    if not os.path.isdir(assets):               # only the names are asked for
        return dict.fromkeys(mapblocks.owned(L.rom()), b"")
    top = os.path.join(assets, "map")
    if not os.path.isdir(top):
        rom = L.rom()
        return mapblocks.originals(rom, mapblocks.owned(rom))
    blocks, notes = maptree.read_blocks(top)
    for note in notes:
        print("map: " + note)
    return blocks
