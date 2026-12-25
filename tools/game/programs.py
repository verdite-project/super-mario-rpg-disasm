"""The programs that the game copies from the ROM into RAM and runs there (`overlay` lines of db/seeds.txt, toolkit/snesdis/build/overlays.py).

None is packed: a packing here is only the length that the copying code moves. The main processor waits for the SA-1 in
these loops, so that it does not fetch its code from the ROM meanwhile.
"""


class Copy:
    fill = 0xFF

    def __init__(self, length):
        self.length = length

    def unpack(self, data, off):
        return data[off:off + self.length], self.length

    def pack(self, data):
        return bytes(data)


PACKINGS = {
    "copy7": Copy(7),
    "copy9": Copy(9),
    "copy10": Copy(10),
    "copy150": Copy(150),
}
