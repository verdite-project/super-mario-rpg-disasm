"""A song <-> its text.

    echo delay=4 feedback=60 volume=40
    instrument 16 volume=100            the instruments it needs besides 0-9, and their volumes
    kit c# instrument=20 note=c5 volume=127 pan=128
    track 0
      tempo=62 octave=5 c:48 ...        the events (soundevents.py)

In the ROM: the three bytes of the echo, a pair of bytes for each instrument, $FF; the length, and then what goes to $2000 in
the sound memory: five bytes for each note of the kit, $FF, eight addresses of tracks (0: none), the tracks.
"""
import re

import soundevents as events
from soundlayout import SoundError

BASE = 0x2000                       # in the sound memory
EFFECTS, SAMPLES = 0x3000, 0x4600   # what lies behind the song there: the effects, the directory of the samples
TRACKS = 8


def note_name(n):
    return "%s%d" % (events.NOTES[n % 12], n // 12)


def note_number(text, where):
    m = re.fullmatch(r"([a-g]#?)(\d+)", text)
    if not m or m[1] not in events.NOTES or 12 * int(m[2]) + events.NOTES.index(m[1]) > 255:
        raise SoundError("%s: `%s` is no note like c5" % (where, text))
    return 12 * int(m[2]) + events.NOTES.index(m[1])


def split(rom, at):
    """-> (echo, [(instrument, volume)], data for the sound memory, offset behind the song)."""
    echo, at, instruments = rom[at:at + 3], at + 3, []
    while rom[at] < 0x80:
        instruments.append((rom[at], rom[at + 1]))
        at += 2
    if rom[at] != 0xFF:
        raise SoundError("another end of the instruments than $FF")
    n = rom[at + 1] | rom[at + 2] << 8
    return echo, instruments, rom[at + 3:at + 3 + n], at + 3 + n


def decode(rom, at, title):
    """-> (text, offset behind the song)."""
    echo, instruments, data, end = split(rom, at)
    out = ["// " + title, "echo delay=%d feedback=%d volume=%d" % (echo[0], *(b - 256 if b > 127 else b for b in echo[1:]))]
    out += ["instrument %d volume=%d" % p for p in instruments]
    k = 0
    while data[k] < 0x80:
        out.append("kit %s instrument=%d note=%s volume=%d pan=%d" % (events.NOTES[data[k]], data[k + 1], note_name(data[k + 2]), data[k + 3], data[k + 4]))
        k += 5
    if data[k] != 0xFF:
        raise SoundError("another end of the kit than $FF")
    k += 1
    starts = [data[k + 2 * i] | data[k + 2 * i + 1] << 8 for i in range(TRACKS)]
    used, at = [(i, s - BASE) for i, s in enumerate(starts) if s], k + 2 * TRACKS
    for (i, a), b in zip(used, [s for _i, s in used[1:]] + [len(data)]):
        if a != at:
            raise SoundError("track %d does not begin where the one before it ends" % i)
        parts = [e for _o, e in events.split(data, a, b)]
        if [e[0] for e in parts].index(events.END) != len(parts) - 1:
            raise SoundError("track %d does not end with its first `end`" % i)
        out += ["track %d" % i] + events.lines(parts)
        at = b
    return "\n".join(out) + "\n", end


def fields(line, pattern, names, where):
    m = re.fullmatch(pattern + "".join(r"\s+%s=(\S+)" % n for n in names), line)
    if not m:
        raise SoundError("%s: want `%s`" % (where, " ".join([re.sub(r"\\s\+|\(.*\)", " ..", pattern)] + [n + "=.." for n in names])))
    return m.groups()


def encode(text, name):
    """-> bytes for the ROM."""
    echo, instruments, kit, tracks, current = None, [], [], {}, None
    for no, raw in enumerate(text.split("\n"), 1):
        line, where = raw.partition("//")[0].strip(), "%s:%d" % (name, no)
        first = line.split()[0] if line else ""
        if not line:
            continue
        if first == "echo":
            if echo is not None:
                raise SoundError("%s: a second line `echo`" % where)
            d, f, v = fields(line, "echo", ("delay", "feedback", "volume"), where)
            echo = bytes([events.number(d, 0, 255, where), events.number(f, -128, 127, where) & 0xFF, events.number(v, -128, 127, where) & 0xFF])
            if echo[0] & 0x10:
                raise SoundError("%s: delay: want bits 0-3 (time) and 5-7 (filter)" % where)
        elif first == "instrument" and current is None:
            n, v = fields(line, r"instrument\s+(\S+)", ("volume",), where)
            instruments.append((events.number(n, 0, 127, where), events.number(v, 0, 255, where)))
        elif first == "kit":
            n, i, p, v, pan = fields(line, r"kit\s+(\S+)", ("instrument", "note", "volume", "pan"), where)
            if n not in events.NOTES[:12]:
                raise SoundError("%s: `%s` is no note c to b" % (where, n))
            kit.append(bytes([events.NOTES.index(n), events.number(i, 0, 127, where), note_number(p, where), events.number(v, 0, 255, where),
                              events.number(pan, 0, 255, where)]))
        elif first == "track":
            n = events.number(line.split(None, 1)[1] if " " in line else "", 0, TRACKS - 1, where)
            if n in tracks:
                raise SoundError("%s: track %d is there twice" % (where, n))
            current = tracks[n] = []
        elif current is None:
            raise SoundError("%s: want echo, instrument, kit or track" % where)
        else:
            for w in line.split():
                if current and current[-1][0] == events.END:
                    raise SoundError("%s: `%s` stands behind the `end` of the track" % (where, w))
                e = events.code(w, where)
                if e[0] in (events.TRACK0, events.TRACK1):
                    raise SoundError("%s: `%s` leads into an effect: only for effects" % (where, w))
                current.append(e)
    if echo is None or not tracks:
        raise SoundError("%s: want a line `echo` and at least one track" % name)
    head = b"".join(kit) + b"\xFF"
    at, starts, body = BASE + len(head) + 2 * TRACKS, [0] * TRACKS, b""
    for n in sorted(tracks):
        where = "%s: track %d" % (name, n)
        if not tracks[n] or tracks[n][-1][0] != events.END:
            raise SoundError("%s: want `end` as its last word" % where)
        events.check(tracks[n], where)
        starts[n] = at + len(body)
        body += b"".join(tracks[n])
    data = head + b"".join(s.to_bytes(2, "little") for s in starts) + body
    if BASE + len(data) > SAMPLES:
        raise SoundError("%s: the song takes %d bytes, %d more than there are up to the samples in the sound memory" % (name, len(data), BASE + len(data) - SAMPLES))
    return echo + bytes(b for p in instruments for b in p) + b"\xFF" + len(data).to_bytes(2, "little") + data


def needs(rom_bytes):
    """-> (instruments its list names, set of those it plays, largest echo delay, bytes in the sound memory) of an encoded song."""
    echo, instruments, data, _end = split(rom_bytes, 0)
    used, delay, kit, kit_on, k = {4}, echo[0] & 15, {}, False, 0       # a track begins with instrument 4
    while data[k] < 0x80:
        kit[data[k]] = data[k + 1]
        k += 5
    for _o, e in events.split(data, k + 1 + 2 * TRACKS, len(data)):
        c = e[0]
        if c in (0xEE, 0xEF, events.END):
            kit_on = c == 0xEE
        elif c < events.FIRST and kit_on and c % 14 < 12:
            if c % 14 in kit:                                           # one that is not takes what the last song has left there
                used.add(kit[c % 14])
        elif c == 0xDE:
            used.add(e[1])
        elif c == 0xFC:
            delay = max(delay, e[1] & 15)
    return [i for i, _v in instruments], used, delay, len(data)
