"""What the generic tools ask the codec of the sprites (toolkit/snesdis/codec/registry.py, tools/formats/plugin.py)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import spritefiles as F         # noqa: E402

whole = True


def edited_fields(address, data, _tree):
    """The tables give the places in the ranges behind them, also when these have grown; the words in a set count from its start"""
    colours, table = F.RANGES["SpriteColours"][0], {F.RANGES["SpritePoses"][0]: F.POSE_BANKS, F.RANGES["EffectPictures"][0]: F.EFFECT_BANKS}.get(address)
    if address == F.RANGES["SpritePictures"][0]:
        return [(at + 2, (colours, F.word(data, at + 2) - (colours & 0xFFFF))) for at in range(0, len(data), 4) if F.word(data, at + 2)]
    if table:
        banks = {F.RANGES[b][0] >> 16: F.RANGES[b][0] for b in table}
        return [(at, (banks[data[at + 2]], F.long(data, at) - banks[data[at + 2]]), "ptr24") for at in range(0, len(data) - 2, 3) if data[at + 2]]
    return []
