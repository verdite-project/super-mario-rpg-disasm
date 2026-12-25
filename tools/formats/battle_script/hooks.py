"""What the generic tools ask the codec of the battle scripts (toolkit/snesdis/codec/registry.py)."""
import functools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import objtree as T             # noqa: E402

whole = True


def pointer_fields(rom):
    return [(at, goal, "battle_script: an address in a script", "ptr16") for at, goal in T.fields(bytes(rom))]


@functools.lru_cache(maxsize=2)
def _built(tree, _stamp):
    return T.build(T.profile.current().read_rom(), tree)


def edited_fields(address, data, tree):
    name = next((n for n, r in T.RANGES.items() if r.first == address), None)
    if name is None:
        return []
    top = os.path.join(tree, T.CODEC)
    top = top if os.path.isdir(top) else tree
    stamp = tuple(sorted((f, os.stat(os.path.join(top, f)).st_mtime_ns) for f in os.listdir(top)))
    b = _built(top, stamp)[name]
    if b.data != bytes(data):
        raise T.BattleError("%s: the files in %s are not those of the build" % (name, top))
    return [(at, (address, goal), "ptr16") for at, goal in b.fields]
