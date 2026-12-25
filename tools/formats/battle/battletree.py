"""assets/battle/ as a whole: out of the ROM and back into the ranges."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
import battletables as T                # noqa: E402
from battlefile import Names            # noqa: E402
from battletext import BattleError      # noqa: E402

# the files that give a kind its words, in the lines "monster 1 spikey"
WORDS_IN = {"monster": "monsters.txt", "attack": "attacks.txt", "thing": "things.txt", "spell": "spells.txt", "member": "members.txt"}


def offset(address):
    return address - 0xC00000


def assets_dir():
    top = os.environ.get(profile.current().var("ASSETS")) or os.path.join(profile.current().root, "assets")
    return os.path.join(top, "battle")


def original(rom):
    return {n: bytes(rom[offset(a):offset(a) + size]) for n, (a, size, _l) in T.RANGES.items()}


def names(rom, top=None):
    """The words for monsters, things and so on: those of the ROM's names, or those in the files below top."""
    out = T.names_of(original(rom), rom[offset(T.SONGS):offset(T.SONGS) + 8])
    for kind, name in WORDS_IN.items():
        path = os.path.join(top, name) if top else ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8-sig") as f:
                for m in re.finditer(r"^%s +(\d+) +([a-z][a-z0-9_]*)" % kind, f.read(), re.M):
                    if int(m[1]) < len(out.tables[kind]):
                        out.tables[kind][int(m[1])] = m[2]
    return Names(out.tables)


def extract(rom, top):
    data, words = original(rom), names(rom)
    os.makedirs(top, exist_ok=True)
    for name, (text, _build) in T.FILES.items():
        with open(os.path.join(top, name + ".new"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(text(data, words)) + "\n")
        os.replace(os.path.join(top, name + ".new"), os.path.join(top, name))   # the codec of the scripts may read at the same time


def build(rom, top, files=T.FILES):
    """{range: bytes}"""
    words, out = names(rom, top), {}
    for name in files:
        out.update(T.FILES[name][1](os.path.join(top, name), words))
    for name, data in out.items():
        address, _size, _label = T.RANGES[name]
        if (address & 0xFFFF) + len(data) > 0x10000:
            raise BattleError("%s: %d bytes do not fit into the bank" % (name, len(data)))
    return out


def fields(name, data):
    """[(offset, (start of the range, offset in it), form)] of the addresses in a table."""
    if name not in T.ADDRESSES:
        return []
    base = T.RANGES[T.ADDRESSES[name]][0]
    return [(i, (base, T.u16(data, i) - (base & 0xFFFF)), "ptr16") for i in range(0, len(data), 2)]
