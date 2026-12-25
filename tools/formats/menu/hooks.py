"""What the generic tools ask the codec of the pages and scenes (toolkit/snesdis/codec/registry.py), and the packed blocks that it has as files."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import menutree as M                # noqa: E402

whole = True


def pointer_fields(rom):
    data = M.original(rom)
    return [(a + at, base + offset, "menu: " + n, form) for n, (a, _s, _l) in M.ALL.items() for at, (base, offset), form in M.fields(n, data[n])]


def edited_fields(address, data, _tree):
    name = next((n for n, r in M.ALL.items() if r[0] == address), None)
    return [] if name is None else M.fields(name, data)


def write_block(top, name, data):
    """Write the files of a packed block from other bytes of the same length (packedtest.py). -> False: it is no block of this codec"""
    if name not in M.S.parts() or name in M.S.RANGES_HERE:
        return False
    M.replace_block(M.profile.current().read_rom(), os.path.join(top, "menu"), name, data)
    return True


def packed_blocks(top):
    """{name: unpacked bytes}; only the names count when there are no files yet"""
    rom, here = M.profile.current().read_rom(), os.path.join(top, "menu")
    return M.build_blocks(rom, here) if os.path.isfile(os.path.join(here, "course.txt")) and os.path.isdir(os.path.join(here, "objects")) else dict(M.packed(rom))
