"""The packed blocks as files, and the blocks from the files (docs/formats/packing.md).

    assets/packed/NAME.bin      the unpacked bytes of a block; NAME is the run of tables and the number in it, Tiles017 (packed_list.py list)

A block that another codec has among its own files has none here (hook packed_blocks). A block that did not change keeps the bytes it has in
the ROM. A changed one is packed as the packer of the original does it. The room behind the blocks of a bank comes first; when it is not
enough, blocks of the same bank are packed as short as possible, the changed ones first.

Six blocks of bank F8, Parade000 to Parade005, have another format (packing_lzss.py) and no table: constants name them, and each is a range.

Two kinds of tables:
  - at the start of a bank: words that are addresses. Each block is a range of its own, and db/modules/packing/trace.txt names the words, so the
    linker finds the blocks wherever they come to lie in the bank.
  - somewhere in a bank, with words that count from the table: one range holds the table, a second one all its blocks, and this file writes
    the words.
    The loaders of two of them set bit 15 of a word, so the table stays at 8000 (`fixed` in db/modules.txt) and the second range goes to
    the end of the bank.
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import packed_list as L         # noqa: E402
import packing as P             # noqa: E402
import packing_lzss as Z        # noqa: E402
from snesdis import profile     # noqa: E402
from snesdis.c816 import fa, to_off      # noqa: E402

MANIFEST = os.path.join(profile.current().root, "db", "assets", "packed.txt")
TRACE = os.path.join(profile.current().root, "db", "modules", "packing", "trace.txt")
# Where the room behind the blocks of a table ends, if that is not the end of the bank: other data follows
ROOM_END = {0xD40000: 0x6000, 0xDA0000: 0x8000, 0xDC0000: 0x8000, 0xF70000: 0xA000, 0xFD0000: 0xC000, 0xFE0000: 0xEF00, 0xFF0248: 0xA000}
WHOLE = (0xDA8000, 0xF88000)    # the range of these holds the zeros behind the last block as well
LONGEST = 0xFFFF


class TreeError(Exception):
    pass


def assets_dir():
    top = os.environ.get(profile.current().var("ASSETS")) or os.path.join(profile.current().root, "assets")
    return os.path.join(top, "packed")


def key(block):
    """The name of a block for files and for the hook packed_blocks: Tiles017."""
    return block.name[len("Packed_"):]


def own_blocks(rom):
    """[Block] without those that another codec rebuilds itself: a line of its manifest in db/assets/ names their place."""
    taken = set()
    for path in glob.glob(os.path.join(os.path.dirname(MANIFEST), "*.txt")):
        if os.path.basename(path) != os.path.basename(MANIFEST):
            with open(path, encoding="utf-8") as f:
                taken.update(int(m[1] + m[2], 16) for m in re.finditer(r"^([0-9A-F]{2}):([0-9A-F]{4})\b", f.read(), re.M))
    return [b for b in L.blocks(rom) + Z.blocks(rom) if b.address not in taken]


def is_lzss(block):
    return isinstance(block, Z.Block)


def content(rom, block):
    """The unpacked bytes of a block"""
    return (Z if is_lzss(block) else P).unpack(rom, block.off)[0]


def given(top):
    """{name: bytes} of the blocks that other codecs have as files of their own (hook packed_blocks)."""
    import plugin               # it loads this file while it starts
    out = {}
    for codec in plugin.CODEC_NAMES:
        blocks = plugin.hook(codec, "packed_blocks")
        if blocks:
            for name, data in blocks(os.path.dirname(os.path.abspath(top))).items():
                if name in out:
                    raise TreeError("%s: two codecs have this block" % name)
                out[name] = data
    return out


def _write(path, data):
    with open(path, "wb") as f:
        f.write(data)


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as e:
        raise TreeError("%s: %s" % (path, e.strerror))


def extract(top):
    rom = profile.current().read_rom()
    os.makedirs(top, exist_ok=True)
    others = given(os.path.join(top, "none", "none"))       # only the names: the other codecs may be writing their files just now
    for b in own_blocks(rom):
        if key(b) not in others:
            _write(os.path.join(top, key(b) + ".bin"), content(rom, b))


def _pack_some(job):
    return [(n, P.pack_tight(d) if tight else P.pack(d)) for n, d, tight in job]


def pack_all(jobs):
    """{name: block} of [(name, bytes, as short as possible)]"""
    return dict(_pack_some(jobs) if len(jobs) < 4 else P.deal(_pack_some, jobs))


def read_tree(top, rom):
    """{name: bytes} of the blocks whose bytes are not those of the ROM."""
    lst, others, new = own_blocks(rom), given(top), {}
    names = {key(b) for b in lst}
    for f in sorted(os.listdir(top)):
        if f.endswith(".bin") and f[:-4] not in names:
            raise TreeError("%s: there is no packed block with this name" % os.path.join(top, f))
    for name in others:
        if name not in names:
            raise TreeError("%s: the hook packed_blocks names a block that does not exist" % name)
    for b in lst:
        path, was = os.path.join(top, key(b) + ".bin"), content(rom, b)
        if key(b) in others:
            if os.path.exists(path) and _read(path) != was:
                raise TreeError("%s: this block comes from the files of another codec; remove it" % path)
            data = others[key(b)]
        else:
            data = _read(path)
        if data != was:
            if not 1 <= len(data) <= LONGEST:
                raise TreeError("%s: a block has 1 to %d bytes, not %d" % (path, LONGEST, len(data)))
            new[key(b)] = data
    return new


def fit(table, mine, packed, new, rom):
    """Pack blocks of this table shorter until they end where they may. -> number of unchanged ones that were packed again"""
    end = ROOM_END.get(table.address, 0x10000)
    size = (table.address & 0xFFFF) + 2 * len(mine) + sum(len(packed[key(b)]) for b in mine) - end
    order = [b for b in mine if key(b) in new] + [b for b in mine if key(b) not in new]
    again = 0
    while order and size > 0:
        some, order = order[:4 * P.JOBS], order[4 * P.JOBS:]
        shorter = pack_all([(key(b), new.get(key(b)) or P.unpack(rom, b.off)[0], True) for b in some])
        for b in some:
            gain = len(packed[key(b)]) - len(shorter[key(b)])
            if size > 0 and gain > 0:
                packed[key(b)] = shorter[key(b)]
                size -= gain
                again += key(b) not in new
    if size > 0:
        raise TreeError("the blocks of the table at %s are %d bytes too long for the room, which ends behind %02X:%04X, all packed as short as possible" % (
            fa(table.address), size, table.address >> 16, end - 1))
    return again


def build(top, out):
    """Write a file for each range of the manifest. -> notes"""
    rom = profile.current().read_rom()
    lst, new, notes = own_blocks(rom), read_tree(top, rom), []
    packed = {key(b): rom[b.off:b.end] for b in lst}
    second = {key(b): b for b in Z.blocks(rom)}
    try:
        packed.update(pack_all([(n, d, False) for n, d in new.items() if n not in second]))
    except P.PackError as e:
        raise TreeError(str(e))
    for b in lst:
        more = len(new[key(b)]) - len(content(rom, b)) if key(b) in new else 0
        if more > 0:
            notes.append("%s unpacks to %d bytes, %d more than before: nothing tests whether the game has room for them in its memory" % (key(b), len(new[key(b)]), more))
    for name, b in second.items():
        if name in new:
            packed[name] = Z.pack(new[name])
            notes.append("%s: %s now %d bytes (%+d)" % (fa(b.address), name, len(packed[name]), len(packed[name]) - b.size))
        if name in packed:
            _emit(out, name, packed[name])
    for table in L.TABLES:
        mine = [b for b in L.blocks(rom) if b.table is table]
        for b in mine:
            packed.setdefault(key(b), rom[b.off:b.end])     # a block of another codec
        if any(key(b) in new for b in mine):
            again = fit(table, mine, packed, new, rom)
            notes.append("%s: %s%s" % (fa(table.address), ", ".join("%s now %d bytes (%+d)" % (key(b), len(packed[key(b)]), len(packed[key(b)]) - b.size)
                                                                    for b in mine if key(b) in new),
                                       "; packed shorter to make room: %d others" % again if again else ""))
        if table.relative:
            words, body = [], b""
            for b in mine:
                words.append(2 * len(mine) + len(body))
                body += packed[key(b)]
            _emit(out, table.run + "Table", b"".join(w.to_bytes(2, "little") for w in words))
            _emit(out, table.run + "Blocks", body.ljust(0x8000 - 2 * len(mine), b"\0") if table.address in WHOLE else body)
        else:
            for b in mine:
                _emit(out, key(b), packed[key(b)])
    return notes


def _emit(out, name, data):
    os.makedirs(out, exist_ok=True)
    _write(os.path.join(out, name + ".bin"), data)


def ranges():
    """[(address, length, name of the built file, label)]"""
    rom = profile.current().read_rom()
    out = [(b.address, b.size, key(b), b.name) for b in own_blocks(rom) if is_lzss(b) or not b.table.relative]
    for table in L.TABLES:
        if table.relative:
            mine = [b for b in L.blocks(rom) if b.table is table]
            behind = 2 * len(mine)
            length = 0x8000 if table.address in WHOLE else max(b.end for b in mine) - to_off(table.address)
            out += [(table.address, behind, table.run + "Table", "Packed_%sTable" % table.run),
                    (table.address + behind, length - behind, table.run + "Blocks", "Packed_%sBlocks" % table.run)]
    out.sort(key=lambda r: to_off(r[0]))
    return out


def manifest():
    lines = ["# db/assets/packed.txt -- the packed blocks, rebuilt by tools/formats/packed/cli.py from assets/packed/.",
             "# Written by `python tools/formats/packed/cli.py manifest`. What the blocks are and who loads them: docs/formats/packing.md.",
             "!build {python} tools/formats/packed/cli.py build --build-dir {build}", ""]
    for address, length, name, label in ranges():
        lines.append("%s  +$%X  {build}/assets/packed/%s.bin  label=%s" % (fa(address), length, name, label))
    return "\n".join(lines) + "\n"


def fields():
    """The lines of db/modules/packing/trace.txt for the tables."""
    rom, lines = profile.current().read_rom(), []
    for table in L.TABLES:
        mine = [b for b in L.blocks(rom) if b.table is table]
        bank, at = table.address >> 16, fa(table.address)
        if table.relative:
            if table.address not in WHOLE:
                lines.append("unit %s-%02X:%04X" % (at, bank, max(b.end for b in mine) & 0xFFFF))
        else:
            first = mine[0]
            lines += ["ptrfield %s ptr16 bank=%02X stride=2 count=%d" % (at, bank, len(mine)),
                      "unit %s-%02X:%04X" % (at, bank, (first.address & 0xFFFF) + first.size),
                      "align %s-%02X:%04X $10000" % (at, bank, 2 * len(mine))]
    return "\n".join(lines) + "\n"
