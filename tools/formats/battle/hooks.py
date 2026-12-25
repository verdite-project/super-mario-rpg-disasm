"""What the generic tools ask the codec of the battle's tables (toolkit/snesdis/codec/registry.py)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import battletree as B              # noqa: E402
import battletables as T            # noqa: E402

whole = True


def pointer_fields(rom):
    data = B.original(rom)
    return [(T.RANGES[n][0] + at, base + offset, "battle: " + n, form) for n in T.ADDRESSES for at, (base, offset), form in B.fields(n, data[n])]


def edited_fields(address, data, _tree):
    name = next((n for n, r in T.RANGES.items() if r[0] == address), None)
    return [] if name is None else B.fields(name, data)
