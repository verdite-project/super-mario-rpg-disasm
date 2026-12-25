"""PNG files with a palette, one byte a pixel: written plain, read in every form that keeps the palette."""
import os
import struct
import zlib


class PngError(Exception):
    pass


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def write(path, width, rows, palette, clear=()):
    """rows: bytes of one row each. palette: [(r, g, b) or (r, g, b, alpha)]. clear: indexes that are transparent"""
    alpha = bytes(0 if i in clear else (c[3] if len(c) > 3 else 255) for i, c in enumerate(palette))
    data = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, len(rows), 8, 3, 0, 0, 0)) + _chunk(b"PLTE", b"".join(bytes(c[:3]) for c in palette))
    if alpha.strip(b"\xff"):
        data += _chunk(b"tRNS", alpha.rstrip(b"\xff"))
    data += _chunk(b"IDAT", zlib.compress(b"\0" + b"\0".join(rows), 3)) + _chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _unfilter(kind, line, before, step):
    out = bytearray(line)
    for i in range(len(out)):
        a, b, c = out[i - step] if i >= step else 0, before[i], before[i - step] if i >= step else 0
        if kind == 1:
            p = a
        elif kind == 2:
            p = b
        elif kind == 3:
            p = a + b >> 1
        else:
            e = a + b - c
            p = min(((abs(e - a), 0, a), (abs(e - b), 1, b), (abs(e - c), 2, c)))[2]
        out[i] = out[i] + p & 0xFF
    return bytes(out)


def read(path):
    """(width, [rows of indexes])"""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise PngError("%s: %s" % (path, e.strerror))
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise PngError("%s: this is no PNG file" % path)
    at, body, head = 8, b"", None
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", data[at + 8:at + 8 + size])
        elif kind == b"IDAT":
            body += data[at + 8:at + 8 + size]
        at += 12 + size
    if not head or head[3] != 3 or head[6]:
        raise PngError("%s: save it with a palette (indexed colours) and not interlaced: the numbers of the colours are what counts" % path)
    width, height, bits = head[:3]
    pitch = (width * bits + 7) // 8
    try:
        raw = zlib.decompress(body)
    except zlib.error as e:
        raise PngError("%s: %s" % (path, e))
    if len(raw) != (pitch + 1) * height:
        raise PngError("%s: the file is damaged" % path)
    rows, before = [], bytes(pitch)
    for y in range(height):
        line, kind = raw[y * (pitch + 1) + 1:(y + 1) * (pitch + 1)], raw[y * (pitch + 1)]
        before = _unfilter(kind, line, before, 1) if kind else line
        if bits == 8:
            rows.append(before)
        else:
            each = 8 // bits
            rows.append(bytes(before[x // each] >> 8 - bits - x % each * bits & (1 << bits) - 1 for x in range(width)))
    return width, rows
