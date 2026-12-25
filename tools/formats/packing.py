"""The packing of the game's blocks: unpack, pack as the original does, pack as short as possible (docs/formats/packing.md).

    python tools/formats/packing.py verify [--jobs N]       unpack and pack all blocks, compare with the ROM
    python tools/formats/packing.py tight [--jobs N]        the same with pack_tight: what each bank could gain
    python tools/formats/packing.py list                    all blocks with address, sizes, table, number and what they hold (packed_list.py)
    python tools/formats/packing.py unpack ADDRESS FILE     one block, for example `unpack CA:009C block.bin`
    python tools/formats/packing.py pack FILE FILE          the packed bytes of a file

A block is a byte $01, which nothing reads, and commands until $FF. Counterpart in the game: Packing_Unpack (C0:F7AC).
"""
import argparse
import os
import sys
from collections import deque
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

JOBS = min(4, os.cpu_count() or 1)
HEAD = 0x01
END = 0xFF
LITERAL = 240                   # bytes of one literal command at most: the commands $00-$EF
FAR, NEAR = 4096, 256           # how far back $FC and $FD reach
# bytes of a command with a fixed length, and the most it can write
COST = {0xF0: 2, 0xF1: 3, 0xF2: 3, 0xF3: 4, 0xF4: 5, 0xF8: 3, 0xF9: 3, 0xFA: 4, 0xFB: 5, 0xFC: 3, 0xFD: 3, 0xFE: 2}
MOST = {0xF0: 18, 0xF1: 259, 0xF2: 514, 0xF3: 514, 0xF4: 771, 0xF8: 259, 0xF9: 259, 0xFA: 260, 0xFB: 514}


class PackError(Exception):
    pass


def unpack(data, at=0):
    """The block at data[at:] -> (its contents, the length of the block)."""
    out, p = bytearray(), at + 1

    def copy(distance, length):
        y = len(out) - distance
        if y < 0:
            raise PackError("a copy from before the start, command at $%X" % (p - at))
        if length > distance:           # the game copies words, so a copy into itself would not repeat bytes
            raise PackError("a copy that reaches into itself, command at $%X" % (p - at))
        out.extend(out[y:y + length])
    try:
        while True:
            c = data[p]
            if c < LITERAL:
                out += data[p + 1:p + 2 + c]
                p += 2 + c
                continue
            if c == END:
                return bytes(out), p + 1 - at
            n = data[p + 1]
            if c == 0xF0:
                out += bytes([n >> 4]) * ((n & 15) + 3)
                p += 2
            elif c == 0xF1:
                out += data[p + 2:p + 3] * (n + 4)
                p += 3
            elif c == 0xF2:
                out += bytes([data[p + 2] & 15, data[p + 2] >> 4]) * (n + 2)
                p += 3
            elif c == 0xF3:
                out += data[p + 2:p + 4] * (n + 2)
                p += 4
            elif c == 0xF4:
                out += data[p + 2:p + 5] * (n + 2)
                p += 5
            elif c in (0xF5, 0xF6, 0xF7):
                w, count = c - 0xF4, n + 0xF9 - c       # so many bytes that repeat, and a new one behind them
                same = data[p + 2:p + 2 + w]
                for v in data[p + 2 + w:p + 2 + w + count]:
                    out += same
                    out.append(v)
                p += 2 + w + count
            elif c == 0xF8:
                out += bytes((data[p + 2] + i) & 0xFF for i in range(n + 4))
                p += 3
            elif c == 0xF9:
                out += bytes((data[p + 2] - i) & 0xFF for i in range(n + 4))
                p += 3
            elif c == 0xFA:
                out += bytes((data[p + 2] + data[p + 3] * i) & 0xFF for i in range(n + 5))
                p += 4
            elif c == 0xFB:
                v, step = data[p + 2] | data[p + 3] << 8, data[p + 4] - (data[p + 4] >> 7 << 8)
                for i in range(n + 3):
                    out += ((v + step * i) & 0xFFFF).to_bytes(2, "little")
                p += 5
            elif c == 0xFC:
                copy((n | (data[p + 2] & 15) << 8) + 1, (data[p + 2] >> 4) + 4)
                p += 3
            elif c == 0xFD:
                copy(n + 1, data[p + 2] + 20)
                p += 3
            else:
                copy(((n & 0xF0) >> 1) + 8, (n & 15) + 3)
                p += 2
    except IndexError:
        raise PackError("no end of the block") from None


class _Runs:
    """How far each kind of run reaches from each place."""

    def __init__(self, d):
        n = self.n = len(d)
        pad = d + bytes(8)

        def periodic(p):                        # bytes from i on that repeat with the period p
            r = [0] * (n + p + 1)
            for i in range(n - 1, -1, -1):
                r[i] = r[i + 1] + 1 if i + p < n and pad[i] == pad[i + p] else min(p, n - i)
            return r
        self.one, self.two, self.three = periodic(1), periodic(2), periodic(3)
        step = self.step = [0] * (n + 2)        # bytes with the same step between them
        for i in range(n - 2, -1, -1):
            step[i] = step[i + 1] + 1 if i + 2 < n and (pad[i + 1] - pad[i] - pad[i + 2] + pad[i + 1]) & 0xFF == 0 else 2
        words = self.words = [0] * (n + 4)      # words with the same step
        w = [pad[i] | pad[i + 1] << 8 for i in range(n + 4)]
        for i in range(n - 4, -1, -1):
            words[i] = words[i + 2] + 1 if i + 6 <= n and (w[i + 2] - w[i] - w[i + 4] + w[i + 2]) & 0xFFFF == 0 else 2
        self.w = w

        def groups(k):                          # groups of k bytes that differ in the last one only
            r = [0] * (n + k + 1)
            for i in range(n - k, -1, -1):
                r[i] = r[i + k] + 1 if i + 2 * k <= n and d[i:i + k - 1] == d[i + k:i + 2 * k - 1] else 1
            return r
        self.groups = {k: groups(k) for k in (2, 3, 4)}


def _lengths(d, r, i):
    """{command: bytes} of the runs that can stand at i, each as long as possible."""
    n, a, out = r.n - i, d[i], {}
    if n < 3:
        return out
    if a < 16 and r.one[i] >= 3:
        out[0xF0] = min(r.one[i], 18)
    if r.one[i] >= 4:
        out[0xF1] = min(r.one[i], 259)
    if n < 4:
        return out
    m = r.two[i] & ~1
    if m >= 4:
        out[0xF3] = min(m, 514)
        if a < 16 and d[i + 1] < 16:
            out[0xF2] = min(m, 514)
    m = r.three[i] // 3 * 3
    if m >= 6:
        out[0xF4] = min(m, 771)
    m, s = r.step[i], (d[i + 1] - a) & 0xFF
    if m >= 4 and s == 1:
        out[0xF8] = min(m, 259)
    if m >= 4 and s == 0xFF:
        out[0xF9] = min(m, 259)
    if m >= 5:
        out[0xFA] = min(m, 260)
    if r.words[i] >= 3 and ((r.w[i + 2] - r.w[i] + 0x80) & 0xFFFF) < 0x100:
        out[0xFB] = min(r.words[i], 257) * 2
    return out


def _emit(d, i, c, n, distance):
    """The bytes of a command that writes d[i:i + n]."""
    if c == 0xF0:
        return bytes([c, d[i] << 4 | n - 3])
    if c in (0xF1, 0xF8, 0xF9):
        return bytes([c, n - 4, d[i]])
    if c == 0xF2:
        return bytes([c, n // 2 - 2, d[i] | d[i + 1] << 4])
    if c == 0xF3:
        return bytes([c, n // 2 - 2, d[i], d[i + 1]])
    if c == 0xF4:
        return bytes([c, n // 3 - 2]) + d[i:i + 3]
    if c in (0xF5, 0xF6, 0xF7):
        w = c - 0xF3
        return bytes([c, n // w - 0xF9 + c]) + d[i:i + w - 1] + d[i + w - 1:i + n:w]
    if c == 0xFA:
        return bytes([c, n - 5, d[i], (d[i + 1] - d[i]) & 0xFF])
    if c == 0xFB:
        return bytes([c, n // 2 - 3, d[i], d[i + 1], (d[i + 2] - d[i]) & 0xFF])
    if c == 0xFC:
        return bytes([c, (distance - 1) & 0xFF, n - 4 << 4 | distance - 1 >> 8])
    if c == 0xFD:
        return bytes([c, distance - 1, n - 20])
    return bytes([c, distance - 8 << 1 | n - 3])


def _copy(d, i):
    """The copy the original takes at i: (command, length, distance), or None. It looks at every second place from 4,096 bytes back on, then at
    those between them, and takes another one only when it saves more. A copy never reaches into itself."""
    n, start = len(d), max(i - FAR, 0)
    best, gain = None, 0
    for first in (start, start + 1):
        y = first
        while True:
            need = max(gain + 3, 4)             # shorter ones save nothing or no more; $FE with 3 bytes is looked for below
            if need > n - i or need > NEAR:
                break
            y = d.find(d[i:i + need], max(y, i - NEAR) if gain >= 16 else y, i)
            if y < 0:
                break
            if (y - first) & 1:
                y += 1
                continue
            distance = i - y
            most = min(n - i, NEAR, distance)
            m = need
            while m < most and d[y + m] == d[i + m]:
                m += 1
            if distance <= NEAR and m >= 20:
                c, g = 0xFD, m - 3
            elif distance <= 128 and distance % 8 == 0 and m <= 18:
                c, g = 0xFE, m - 2
            else:
                c, m = 0xFC, min(m, 19)
                g = m - 3
            if g > gain:
                gain, best = g, (c, m, distance)
            y += 2
    if gain <= 1 and n - i >= 3:                # three bytes from 8, 16 ... 128 back save one byte
        three, order = d[i:i + 3], None if best is None else ((i - best[2] - start) & 1, i - best[2])
        for distance in range(8, min(128, i) + 1, 8):
            y = i - distance
            if d[y:y + 3] == three and (order is None or ((y - start) & 1, y) < order):
                best, order = (0xFE, 3, distance), ((y - start) & 1, y)
    return best


def _groups(d, r, i):
    """$F5-$F7 as the original takes them: the first of them that is long enough, broken off where the changing bytes begin to be even."""
    for k in (2, 3, 4):
        n = 0
        while n < r.groups[k][i] and n < 261 - k:
            j = i + n * k
            if k == 2 and n and j + 3 < r.n and (2 * d[j + 1] - d[j - 1] - d[j + 3]) & 0xFF == 0:
                break
            if k == 3 and j + 5 < r.n and d[j + 2] == d[j + 5]:
                break
            n += 1
        if n >= 6 - k:
            return 0xF3 + k, n * k
    return None


ORDER = (0xF8, 0xF9, 0xFA, 0xF1, 0xF2, 0xF0, 0xF4, 0xF3, 0xFB)
LATE = 1024                     # with fewer bytes left the original does not try $F4-$F7


def _choose(d, r, i, pending):
    """What the original packer does at i: (command, length, distance), or None for a literal byte. pending: a literal is open."""
    runs, late = _lengths(d, r, i), r.n - i < LATE
    if late:
        runs.pop(0xF4, None)
    elif r.one[i] >= 3:                         # a run of one value: $F4 only for the long ones, and then always
        m = r.one[i]
        if m < 514:
            runs.pop(0xF4, None)
        else:
            runs = {0xF4: 513 if m == 514 else min((m - 2) // 3 * 3, 771)}
    best, gain = None, -1
    for c in ORDER:
        if c in runs and runs[c] - COST[c] > gain:
            best, gain = (c, runs[c], 0), runs[c] - COST[c]
    cost = COST[best[0]] if best else 0
    if gain < pending:
        best = None
        if not late:
            g = _groups(d, r, i)
            if g:
                best, cost = (*g, 0), len(_emit(d, i, *g, 0))
    c = _copy(d, i)
    if c and (not best or (COST[c[0]] << 12) // c[1] < (cost << 12) // best[1]):
        best = c
    return best


def pack(data):
    """The block as the packer of the original makes it. It does the same for all blocks of the ROM."""
    d = bytes(data)
    if not d:
        raise PackError("a block has at least one byte")
    r, out, i, start = _Runs(d), bytearray([HEAD]), 0, 0
    while i < len(d):
        c = _choose(d, r, i, int(i > start))
        if c is None:
            i += 1
            if i - start == LITERAL:
                out += bytes([LITERAL - 1]) + d[start:i]
                start = i
            continue
        if i > start:
            out += bytes([i - start - 1]) + d[start:i]
        out += _emit(d, i, *c)
        i = start = i + c[1]
    if i > start:
        out += bytes([i - start - 1]) + d[start:i]
    out.append(END)
    return bytes(out)


def _longest(d, i, reach, most, step=1):
    """The longest copy at i from at most `reach` bytes back: (length, distance)."""
    n, best, where, y = len(d), 0, 0, max(i - reach, 0)
    if step > 1:
        for distance in range(step, min(reach, i) + 1, step):
            m, top, y = 0, min(most, n - i, distance), i - distance
            while m < top and d[y + m] == d[i + m]:
                m += 1
            if m > best:
                best, where = m, distance
        return best, where
    while best < most and i + best < n:
        y = d.find(d[i:i + max(best + 1, 4)], y, i)
        if y < 0 or i + max(best + 1, 4) > n:
            break
        m, top = max(best + 1, 4), min(most, n - i, i - y)
        while m < top and d[y + m] == d[i + m]:
            m += 1
        best, where = m, i - y
        y += 1
    return best, where


def pack_tight(data):
    """A shorter block than the original's packer makes: the cheapest chain of commands, found from the end. Of a run or a copy the 16 greatest
    lengths are tried, not all."""
    d = bytes(data)
    if not d:
        raise PackError("a block has at least one byte")
    n, r = len(d), _Runs(d)
    cost, step = [0] * (n + 1), [None] * n
    window = deque([(n, n)])                    # (cost + place, place) for the literals, the smallest in front
    for i in range(n - 1, -1, -1):
        while window[0][1] > i + LITERAL:
            window.popleft()
        best, how = window[0][0] - i + 1, (0, window[0][1] - i, 0)
        options = [(c, m, 0, 2 if c in (0xF2, 0xF3, 0xFB) else 3 if c == 0xF4 else 1, 6 if c in (0xF4, 0xFB) else 5 if c == 0xFA else 3 if c == 0xF0 else 4)
                   for c, m in _lengths(d, r, i).items()]
        m, back = _longest(d, i, NEAR, NEAR)
        if m >= 20:
            options.append((0xFD, m, back, 1, 20))
        if m >= 19:
            options.append((0xFC, 19, back, 1, 4))
        else:
            m, back = _longest(d, i, FAR, 19)
            if m >= 4:
                options.append((0xFC, m, back, 1, 4))
        m, back = _longest(d, i, 128, 18, 8)
        if m >= 3:
            options.append((0xFE, m, back, 1, 3))
        for c, m, back, by, least in options:
            price = COST[c]
            for k in range(m, max(least, m - 16 * by) - 1, -by):
                if price + cost[i + k] < best:
                    best, how = price + cost[i + k], (c, k, back)
        for k in (2, 3, 4):
            for g in range(6 - k, min(r.groups[k][i], 261 - k) + 1):
                if k + 1 + g + cost[i + g * k] < best:
                    best, how = k + 1 + g + cost[i + g * k], (0xF3 + k, g * k, 0)
        cost[i], step[i] = best, how
        while window and window[-1][0] >= best + i:
            window.pop()
        window.append((best + i, i))
    out, i = bytearray([HEAD]), 0
    while i < n:
        c, k, back = step[i]
        out += _emit(d, i, c, k, back) if c else bytes([k - 1]) + d[i:i + k]
        i += k
    out.append(END)
    return bytes(out)


def deal(work, items, jobs=JOBS):
    """work(list) for `jobs` parts of the items side by side -> the results as one list, in any order."""
    with ProcessPoolExecutor(jobs) as pool:
        return [x for part in pool.map(work, [p for p in (items[k::jobs * 4] for k in range(jobs * 4)) if p]) for x in part]


def _check(blocks):
    from snesdis import profile
    rom, out = profile.current().read_rom(), []
    for b in blocks:
        data, size = unpack(rom, b.off)
        out.append((b, size == b.size and pack(data) == rom[b.off:b.off + size], len(data)))
    return out


def _tight(blocks):
    from snesdis import profile
    rom, out = profile.current().read_rom(), []
    for b in blocks:
        data = unpack(rom, b.off)[0]
        t = pack_tight(data)
        out.append((b, unpack(t) == (data, len(t)), len(t)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("verify", "tight", "list", "unpack", "pack"))
    ap.add_argument("args", nargs="*")
    ap.add_argument("--jobs", type=int, default=JOBS)
    a = ap.parse_args(argv)
    import packed_list as L
    from snesdis import profile
    from snesdis.c816 import fa, parse_addr, to_off
    rom = profile.current().read_rom()
    if a.command == "unpack":
        with open(a.args[1], "wb") as f:
            f.write(unpack(rom, to_off(parse_addr(a.args[0])))[0])
        return 0
    if a.command == "pack":
        with open(a.args[0], "rb") as f, open(a.args[1], "wb") as g:
            g.write(pack(f.read()))
        return 0
    blocks = L.blocks(rom)
    if a.command == "list":
        return L.main(["list"])
    if a.command == "verify":
        done = deal(_check, blocks, a.jobs)
        bad = sorted((b.off, fa(b.address)) for b, good, _n in done if not good)
        print("packing: %d of %d blocks packed to the bytes of the ROM; %d bytes packed, %d unpacked%s" % (
            len(done) - len(bad), len(blocks), sum(b.size for b in blocks), sum(n for _b, _g, n in done),
            "; DIFFERENT: " + ", ".join(x for _o, x in bad[:20]) if bad else ""))
        return int(bool(bad))
    done = deal(_tight, blocks, a.jobs)
    for table in L.TABLES:
        mine = [(b, n) for b, _good, n in done if b.table.address == table.address]
        print("%s  %2d blocks, %6d bytes, %5d fewer when packed tight" % (fa(table.address), len(mine), sum(b.size for b, _n in mine), sum(b.size - n for b, n in mine)))
    bad = [fa(b.address) for b, good, _n in done if not good]
    print("packing tight: %d blocks, %d bytes instead of %d, %d unpack to other bytes" % (len(done), sum(n for _b, _g, n in done), sum(b.size for b in blocks), len(bad)))
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
