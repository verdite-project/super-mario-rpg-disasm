"""Samples <-> WAV.

A sample is edited as a WAV file (16-bit, mono): the values the sound chip decodes, without its interpolation. What the WAV
cannot hold stands beside it in NNN.blocks:

    envelope 15 7 7 0       attack, decay, sustain level, sustain rate of the sound chip
    gain 1                  the envelope byte has its bit 7 clear: the chip would not use the envelope
    tuning -640             added to every note, 256 is a semitone
    loop 23                 block of 16 values at which the sample goes on (no line: it ends)
    loop_offset 1000        a sample that ends, but whose table names another offset than its end; nothing reads it
    flags 103 3             bits "end" (1) and "loop" (2) of a block, when they are others than these rules give
    12.0 11.2 ...           for each block its shift and filter

A sample with a loop has the loop bit in all blocks, one without in none; the last block has the end bit.

Where several nibbles decode to the same values and the ROM does not have the one the encoder would take, the 16 nibbles follow
behind a colon. Encoding uses the shift and filter of the text as long as they give exactly the values of the WAV, and otherwise
tries all of them and takes the nearest. An unedited sample gives the bytes of the ROM; there is no way around the encoder.
"""
import os
import struct
import sys
import wave

from soundlayout import SoundError

BLOCK = 9
VALUES = 16
RATE = 32000                # of the WAV: the sound chip plays a sample so at the pitch $1000
FLAG_END, FLAG_LOOP = 1, 2


def _signed(n):
    return n - 16 if n > 7 else n


def _predict(filt, p1, p2):
    """p1, p2: the last two values, halved (15 bits)."""
    if filt == 0:
        return 0
    if filt == 1:
        return p1 + (-p1 >> 4)
    if filt == 2:
        return p1 * 2 + (-(p1 * 3) >> 5) - p2 + (p2 >> 4)
    return p1 * 2 + (-(p1 * 13) >> 6) - p2 + (p2 * 3 >> 4)


def _value(n, shift, pred):
    s = (n << shift) >> 1 if shift <= 12 else (-2048 if n < 0 else 0)
    s = max(-32768, min(32767, s + pred)) * 2 & 0xFFFF
    return s - 65536 if s & 0x8000 else s


ORDER = sorted(range(-8, 8), key=lambda n: (abs(n), n < 0))          # among equals: the smallest


def _exact(want, shift, filt, p1, p2, hint=None):
    """The nibbles that decode to exactly these values, or None."""
    out, mask = [], (1 << shift) - 1
    for k, v in enumerate(want):
        pred = _predict(filt, p1 >> 1, p2 >> 1)
        if hint is not None:
            n = hint[k] if _value(hint[k], shift, pred) == v else None
        else:
            # without clipping there is only one nibble, and it can be calculated
            far = ((v >> 1) - pred) * 2
            n = far >> shift
            if not (0 < shift <= 12 and -16000 < pred < 16000 and not far & mask and -8 <= n <= 7):
                n = next((n for n in ORDER if _value(n, shift, pred) == v), None)
        if n is None:
            return None
        out.append(n)
        p2, p1 = p1, v
    return out


def _nearest(want, p1, p2, first):
    """(shift, filter, nibbles, last two values) with the smallest error."""
    best = None
    for filt in (0,) if first else (0, 1, 2, 3):      # nothing comes before the first block
        for shift in range(13):
            a1, a2, err, nibs = p1, p2, 0, []
            for v in want:
                pred = _predict(filt, a1 >> 1, a2 >> 1)
                guess = ((v >> 1) - pred) * 2 >> shift
                n = min((max(-8, min(7, g)) for g in (guess, guess + 1)), key=lambda g: abs(_value(g, shift, pred) - v))
                got = _value(n, shift, pred)
                err += (got - v) ** 2
                nibs.append(n)
                a2, a1 = a1, got
                if best is not None and err >= best[0]:
                    break
            else:
                best = (err, shift, filt, nibs, a1, a2)
    return best[1:]


def decode(data):
    """BRR -> (values, [bits "end" and "loop"], [(shift, filter, nibbles or None)])."""
    pcm, bits, heads, p1, p2 = [], [], [], 0, 0
    for i in range(0, len(data), BLOCK):
        h = data[i]
        bits.append(h & 3)
        shift, filt = h >> 4, h >> 2 & 3
        nibs = [_signed(b >> s & 15) for b in data[i + 1:i + BLOCK] for s in (4, 0)]
        vals, a1, a2 = [], p1, p2
        for n in nibs:
            v = _value(n, shift, _predict(filt, a1 >> 1, a2 >> 1))
            vals.append(v)
            a2, a1 = a1, v
        heads.append((shift, filt, None if _exact(vals, shift, filt, p1, p2) == nibs else nibs))
        pcm += vals
        p1, p2 = a1, a2
    return pcm, bits, heads


def encode(pcm, bits, heads):
    """-> (BRR, number of blocks that are not exactly the values asked for)."""
    out, p1, p2, changed = bytearray(), 0, 0, 0
    for b, flag in enumerate(bits):
        want = pcm[VALUES * b:VALUES * b + VALUES]
        got = None
        if b < len(heads):
            shift, filt, hint = heads[b]
            got = (hint and _exact(want, shift, filt, p1, p2, hint)) or _exact(want, shift, filt, p1, p2)
        if got:
            p1, p2 = want[-1], want[-2]
        else:
            shift, filt, got, p1, p2 = _nearest(want, p1, p2, b == 0)
            changed += 1
        out.append(shift << 4 | filt << 2 | flag)
        out += bytes((got[k] & 15) << 4 | got[k + 1] & 15 for k in range(0, VALUES, 2))
    return bytes(out), changed


# ---------------------------------------------------------------------------------- files
def flags(count, loop):
    """Bits "end" and "loop" of each block, by the rules."""
    out = [0 if loop is None else FLAG_LOOP] * count
    out[-1] |= FLAG_END
    return out


def write_files(path, data, loop, envelope, tuning):
    """path without extension; data: the blocks; the other three: words of the tables."""
    if not data or len(data) % BLOCK:
        raise SoundError("its length is no number of blocks")
    pcm, bits, heads = decode(data)
    lines = ["envelope %d %d %d %d" % (envelope >> 8 & 15, envelope >> 12 & 7, envelope >> 5 & 7, envelope & 31)]
    if not envelope & 0x8000:
        lines.append("gain 1")
    lines.append("tuning %d" % (tuning - 65536 if tuning > 32767 else tuning))
    block = None
    if bits[-1] & FLAG_LOOP:
        if loop % BLOCK or loop >= len(data):
            raise SoundError("its loop point is no block of it")
        block = loop // BLOCK
        lines.append("loop %d" % block)
    elif loop != len(data):
        lines.append("loop_offset %d" % loop)
    lines += ["flags %d %d" % (k, f) for k, (f, r) in enumerate(zip(bits, flags(len(bits), block))) if f != r]
    words = ["%d.%d%s" % (s, f, "" if n is None else ":" + "".join("%X" % (v & 15) for v in n)) for s, f, n in heads]
    lines += [" ".join(words[i:i + 16]) for i in range(0, len(words), 16)]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path + ".wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack("<%dh" % len(pcm), *pcm))
    with open(path + ".blocks", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


NUMBERS = {"envelope": ((0, 15), (0, 7), (0, 7), (0, 31)), "gain": ((1, 1),), "tuning": ((-32768, 32767),), "loop": ((0, 7280),),
           "loop_offset": ((0, 65535),), "flags": ((0, 7280), (0, 3))}


def _read_text(name, text):
    """-> ({word: values}, {block: flags}, heads)."""
    values, odd, heads = {}, {}, []
    for no, line in enumerate(text.split("\n"), 1):
        words = line.partition("//")[0].split()
        if not words:
            continue
        try:
            if words[0] in NUMBERS:
                limits, got = NUMBERS[words[0]], [int(x) for x in words[1:]]
                if len(got) != len(limits) or any(not a <= x <= b for x, (a, b) in zip(got, limits)) or words[0] in values:
                    raise ValueError
                if words[0] == "flags":
                    odd[got[0]] = got[1]
                else:
                    values[words[0]] = got
            else:
                for v in words:
                    head, _, nibs = v.partition(":")
                    shift, filt = (int(x) for x in head.split("."))
                    if not (0 <= shift < 16 and 0 <= filt < 4 and len(nibs) in (0, VALUES)):
                        raise ValueError
                    heads.append((shift, filt, [_signed(int(c, 16)) for c in nibs] or None))
        except ValueError:
            raise SoundError("%s:%d: want %s with numbers in their limits, or shift.filter[:16 nibbles]" % (name, no, ", ".join(NUMBERS))) from None
    for n in ("envelope", "tuning"):
        if n not in values:
            raise SoundError("%s: want a line `%s`" % (name, n))
    if "loop" in values and "loop_offset" in values:
        raise SoundError("%s: `loop` and `loop_offset` exclude each other" % name)
    return values, odd, heads


def read_files(path):
    """-> (blocks, loop, envelope, tuning, blocks that are only the nearest)."""
    try:
        with open(path + ".blocks", encoding="utf-8-sig") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        raise SoundError("%s.blocks is missing or is no text" % path) from None
    values, odd, heads = _read_text(path + ".blocks", text)
    try:
        with wave.open(path + ".wav", "rb") as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2:
                raise SoundError("%s.wav: want 16-bit mono" % path)
            if w.getframerate() != RATE:
                print("sound: %s.wav: %d values a second and not %d: it sounds %s than in a player; `tuning` can change that"
                      % (os.path.basename(path), w.getframerate(), RATE, "lower" if w.getframerate() > RATE else "higher"), file=sys.stderr)
            raw = w.readframes(w.getnframes())
    except FileNotFoundError:
        raise SoundError("%s.wav is missing" % path) from None
    except OSError as e:
        raise SoundError("%s.wav cannot be read: %s" % (path, e.strerror)) from None
    except (wave.Error, EOFError) as e:
        raise SoundError("%s.wav is no WAV file with 16-bit PCM%s" % (path, ": %s" % e if str(e) else "")) from None
    pcm = list(struct.unpack("<%dh" % (len(raw) // 2), raw[:len(raw) // 2 * 2]))
    pcm += [0] * (-len(pcm) % VALUES)
    count = len(pcm) // VALUES
    if not count:
        raise SoundError("%s.wav is empty" % path)
    if BLOCK * count > 0xFFFF:
        raise SoundError("%s.wav is too long: %d blocks, and a sample can have %d" % (path, count, 0xFFFF // BLOCK))
    loop = values["loop"][0] if "loop" in values else None
    if loop is not None and loop >= count:
        raise SoundError("%s.blocks: loop %d: the sample has %d blocks" % (path, loop, count))
    bits = flags(count, loop)
    if len(heads) == count:             # of a sample that got another length these say nothing
        for k, f in odd.items():
            if k >= count:
                raise SoundError("%s.blocks: flags %d: the sample has %d blocks" % (path, k, count))
            bits[k] = f
    data, changed = encode(pcm, bits, heads)
    a, d, level, slow = values["envelope"]
    envelope = (0 if "gain" in values else 0x8000) | d << 12 | a << 8 | level << 5 | slow
    point = loop * BLOCK if loop is not None else values["loop_offset"][0] if "loop_offset" in values and len(heads) == count else len(data)
    return data, point, envelope, values["tuning"][0] & 0xFFFF, changed
