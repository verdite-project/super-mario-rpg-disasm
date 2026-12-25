"""What the generic tools ask the codec of the monsters' scripts (toolkit/snesdis/codec/registry.py)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import monstertree as M             # noqa: E402

whole = True


def pointer_fields(rom):
    return [(M.ADDRESSES + at, base + offset, "monster: addresses", form) for at, (base, offset), form in M.fields(M.original(rom)["addresses"])]


def edited_fields(address, data, _tree):
    return M.fields(data) if address == M.ADDRESSES else []
