"""The second packing: six blocks of the parade in bank F8, unpacked by Packing_UnpackParade (docs/formats/packing.md).

    python tools/formats/packing_lzss.py list
    python tools/formats/packing_lzss.py verify     unpack and pack the six blocks, compare with the ROM
    python tools/formats/packing_lzss.py search     is there another block of this kind in the ROM?
    python tools/formats/packing_lzss.py emu        the game's own unpacker on the six blocks, compared with this file

A block: unpacked length and packed length without these eight bytes, both 32 bits with the high byte first; then a byte of flags, bit 0 first,
for the next eight items. 1: one byte as it is. 0: two bytes, the distance back (bits 0-7, then bits 4-7 of the second byte as bits 8-11) and
the length less 3 (bits 0-3 of the second byte). The unpacker stops when it has read the packed length; it does not read the other one.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import packing as P                             # noqa: E402
from snesdis import profile                     # noqa: E402
from snesdis.c816 import fa, to_off             # noqa: E402

FAR, LONG, SHORT = 4095, 18, 3
UNPACK, CALL_AT = 0xFFA57A, 0xFF9D00            # Packing_UnpackParade; bytes that nothing reads, for a `jsr : rtl`
# address, contents, the instruction that names it
PLACES = ((0xF80000, "tiles", 0xFFA98F), (0xF84800, "other", 0xFFAAB9), (0xF85800, "tiles", 0xFFAA3C), (0xF86000, "tile map", 0xFFAAD0),
          (0xF87400, "other", 0xFFAAA2), (0xF87A00, "other", 0xFFAA8B))


class Block:
    def __init__(self, number, address, kind, user, size):
        self.name, self.address, self.kind, self.user, self.size = "Packed_Parade%03d" % number, address, kind, user, size
        self.off, self.end = to_off(address), to_off(address) + size


def unpack(data, at=0):
    """-> (bytes, length of the packed block)"""
    size, packed = int.from_bytes(data[at:at + 4], "big"), int.from_bytes(data[at + 4:at + 8], "big")
    p, end, out = at + 8, at + 8 + packed, bytearray()
    if end > len(data) or size > 0x10000:
        raise P.PackError("no block")
    while p < end:
        flags = data[p]
        p += 1
        for bit in range(8):
            if p >= end:
                break
            if flags >> bit & 1:
                out.append(data[p])
                p += 1
                continue
            if p + 1 >= end:
                raise P.PackError("the block ends inside a copy")
            back, n = data[p] | (data[p + 1] & 0xF0) << 4, (data[p + 1] & 15) + SHORT
            p += 2
            if not 1 <= back <= len(out):
                raise P.PackError("a copy from before the start")
            for _ in range(n):
                out.append(out[-back])
    if len(out) != size:
        raise P.PackError("%d bytes, the head says %d" % (len(out), size))
    return bytes(out), packed + 8


def _longest(data, at):
    """The longest copy for this place, the nearest one of several: (length, distance)"""
    best, back = SHORT - 1, 0
    limit = min(LONG, len(data) - at)
    while best < limit:
        start = max(0, at - FAR)
        s = data.rfind(data[at:at + best + 1], start, at + best)        # may reach into itself
        if s < 0:
            break
        best, back = best + 1, at - s
    return (best, back) if back else (0, 0)


def pack(data):
    """As the packer of the original does it: the longest copy, but a byte as it is when the next place has a longer one."""
    items, at = [], 0
    here = _longest(data, 0)
    while at < len(data):
        after = _longest(data, at + 1) if at + 1 < len(data) else (0, 0)
        if here[0] and after[0] <= here[0]:
            items.append(bytes((here[1] & 0xFF, here[1] >> 8 << 4 | here[0] - SHORT)))
            at += here[0]
            here = _longest(data, at) if at < len(data) else (0, 0)
        else:
            items.append(data[at:at + 1])
            at, here = at + 1, after
    out = bytearray()
    for k in range(0, len(items), 8):
        out.append(sum((len(i) == 1) << n for n, i in enumerate(items[k:k + 8])))
        out += b"".join(items[k:k + 8])
    return len(data).to_bytes(4, "big") + len(out).to_bytes(4, "big") + bytes(out)


def blocks(rom, places=None):
    return [Block(n, a, kind, user, unpack(rom, to_off(a))[1]) for n, (a, kind, user) in enumerate(places or PLACES)]


def search(rom):
    out = []
    for at in range(len(rom) - 16):
        if rom[at] == 0 and rom[at + 1] <= 1 and rom[at + 4] == 0 and rom[at + 5] <= 1:
            size, packed = int.from_bytes(rom[at:at + 4], "big"), int.from_bytes(rom[at + 4:at + 8], "big")
            if size >= 32 and packed >= 8 and packed <= size * 9 // 8 + 2:
                try:
                    unpack(rom, at)
                except P.PackError:
                    continue
                out.append(0xC00000 + at)
    return out


def _emu_one(b):
    from snesdis.emu import mesen
    import packing_emu as E
    rom = profile.current().read_rom()
    out = bytearray(rom)
    if any(out[to_off(CALL_AT):to_off(CALL_AT) + 4]):
        raise SystemExit("packing_lzss: something stands at %s now" % fa(CALL_AT))
    out[to_off(CALL_AT):to_off(CALL_AT) + 4] = b"\x20" + (UNPACK & 0xFFFF).to_bytes(2, "little") + b"\x6B"     # jsr : rtl
    code = b"\x78\x18\xFB\xC2\x30\xA9\xF0\x07\x1B\xA9\x00\x00\x5B"                                      # sei ; native ; 16 bits ; stack ; D = 0
    code += b"\xA9" + (b.address & 0xFFFF).to_bytes(2, "little") + b"\x85\xA0\xA9" + (b.address >> 16).to_bytes(2, "little") + b"\x85\xA2"
    code += b"\xA9\x00\x00\x85\xA3\xA9\x7F\x00\x85\xA5\x22" + CALL_AT.to_bytes(3, "little") + b"\xA9\xAD\xDE\x8D\x02\x01\x80\xFE"
    out[to_off(E.LOOP):to_off(E.LOOP) + len(code)] = code
    out[to_off(E.RESET):to_off(E.RESET) + 4] = b"\x5C" + E.LOOP.to_bytes(3, "little")
    home = os.path.join(E.ROOT, "build", "emu", "lzss", b.name)
    os.makedirs(home, exist_ok=True)
    path = os.path.join(home, "lzss.sfc")
    with open(path, "wb") as f:
        f.write(out)
    m = mesen.Mesen(home)
    m.load(path)
    frames = m.run(lambda m, n: bytes(m.read_range(0x7E0102, 2)) == b"\xAD\xDE", 600, timeout=60)
    want = unpack(rom, b.off)[0]
    size = int.from_bytes(bytes(m.read_range(0x7E00A6, 2)), "little")
    good = size == len(want) and bytes(m.read_range(0x7F0000, len(want))) == want
    m.close()
    return good, "%s %s: %d bytes, %d frames" % ("ok  " if good else "BAD ", b.name, size, frames)


def emu(rom):
    """The main processor unpacks each block to 7F:0000, one in each run; the word at $0102 says that it is done. -> number of wrong ones"""
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(P.JOBS, max_tasks_per_child=1) as pool:
        got = list(pool.map(_emu_one, blocks(rom)))
    print("\n".join(line for _good, line in got))
    print("packing_lzss emu: %d of %d blocks are in RAM as this file unpacks them" % (sum(good for good, _line in got), len(got)))
    return sum(not good for good, _line in got)


def main(argv=None):
    mode = (argv if argv is not None else sys.argv[1:])[:1]
    rom = profile.current().read_rom()
    if mode == ["list"]:
        for b in blocks(rom):
            print("%-18s %s %5d %5d  %-8s  %s" % (b.name, fa(b.address), b.size, len(unpack(rom, b.off)[0]), b.kind, fa(b.user)))
    elif mode == ["verify"]:
        lst = blocks(rom)
        good = [b for b in lst if pack(unpack(rom, b.off)[0]) == rom[b.off:b.end]]
        print("packing_lzss: %d of %d blocks packed to the bytes of the ROM; %d bytes packed, %d unpacked" % (
            len(good), len(lst), sum(b.size for b in lst), sum(len(unpack(rom, b.off)[0]) for b in lst)))
        return int(len(good) != len(lst))
    elif mode == ["search"]:
        found = search(rom)
        print("packing_lzss search: %d places read as a block of this kind: %s" % (len(found), ", ".join(map(fa, found))))
        return int(found != sorted(a for a, _k, _u in PLACES))
    elif mode == ["emu"]:
        return int(bool(emu(rom)))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
