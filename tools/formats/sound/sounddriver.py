"""The program of the sound CPU: ROM -> source -> ROM.

In the ROM a word with the length stands before it. The source is made from the ROM and driver.map when the assets are
extracted, and is then an asset like the others.
"""
import os
import shutil

import soundlayout as L
from snesdis.spc700 import asm, gensrc
from soundlayout import SoundError

HERE = os.path.dirname(os.path.abspath(__file__))
AUTOMATIC = ("sub_", "loc_", "data_")


def extract(rom, outdir):
    at = L.offset(L.PROGRAM)
    n = int.from_bytes(rom[at:at + 2], "little")
    if L.PROGRAM + 2 + n != L.PROGRAM_END:
        raise SoundError("the program of the sound CPU has another length than expected")
    if os.path.isdir(outdir):
        shutil.rmtree(outdir)
    os.makedirs(outdir)
    shutil.copy(os.path.join(HERE, "spc700.inc"), outdir)
    labels, locs = gensrc.write(rom[at + 2:at + 2 + n], gensrc.Map(os.path.join(HERE, "driver.map")), outdir)
    auto = [n for n in list(labels.values()) + list(locs.values()) if n.lstrip("@").startswith(AUTOMATIC)]
    if auto:
        raise SoundError("driver.map lacks names for %s" % ", ".join(auto))


def build(srcdir):
    """-> length and program."""
    try:
        image, org, syms, _lst = asm.assemble(os.path.join(srcdir, "driver.s"))
    except asm.AsmError as e:
        raise SoundError("sound CPU: %s" % e) from None
    if org != L.PROGRAM_ORG or syms.get("Driver_Start") != org:
        raise SoundError("sound CPU: the program has to begin at $%04X with Driver_Start: the main CPU starts it there" % L.PROGRAM_ORG)
    if org + len(image) > L.PROGRAM_LIMIT:
        raise SoundError("sound CPU: the program ends at $%04X, %d bytes behind the start of its variables" % (org + len(image), org + len(image) - L.PROGRAM_LIMIT))
    room = L.PROGRAM_END - L.PROGRAM
    return (len(image).to_bytes(2, "little") + image).ljust(room, b"\x00")
