"""Proof for the leftovers of older builds in the ROM (`filler` lines of the database).

    python tools/game/leftovers.py

At the end of some banks, and behind the last table of one, stands what an older build of the same bank had there: the same
code a few hundred bytes further down than its place today. For each range this prints which share of its bytes stands, in
runs of six bytes or more, somewhere else in the ROM, and at which distance most of them do. Addresses inside the code differ
between the two builds, so the share cannot be whole. A small share, or none: no leftover, but data that nothing reads.
"""
import collections
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "toolkit"))
from snesdis import cli  # noqa: E402
from snesdis.c816 import to_off  # noqa: E402
from snesdis.db import DB  # noqa: E402

RUN = 6


def twins(rom, start, end):
    """-> (number of bytes of rom[start:end] in runs that also stand elsewhere, {distance: number of runs})"""
    found, distances = bytearray(end - start), collections.Counter()
    for at in range(start, end - RUN + 1):
        run = rom[at:at + RUN]
        if len(set(run)) < 3:
            continue
        other = rom.find(run)
        while other >= 0:
            if not start <= other < end:
                found[at - start:at - start + RUN] = b"\1" * RUN
                distances[other - at] += 1
            other = rom.find(run, other + 1)
    return sum(found), distances


def main():
    with open(os.path.join(cli.game(), "baserom.sfc"), "rb") as f:
        rom = f.read()
    for first, behind, _file, _line in DB(load_code=False).fillers:
        start, end = to_off(first), to_off(behind - 1) + 1
        while end > start and rom[end - 1] == rom[end - 2]:      # the empty rest of the bank
            end -= 1
        if end - start <= RUN:
            continue
        same, distances = twins(rom, start, end)
        if not distances:
            print("%06X-%06X %4d bytes: nothing of it stands elsewhere" % (first, first + end - start, end - start))
            continue
        (distance, runs), = distances.most_common(1)
        print("%06X-%06X %4d bytes: %d%% stand elsewhere too, %d runs at %+d" % (first, first + end - start, end - start, 100 * same // (end - start), runs, distance))


if __name__ == "__main__":
    main()
