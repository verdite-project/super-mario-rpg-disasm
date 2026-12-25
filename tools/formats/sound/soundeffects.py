"""A set of 256 effects with its priorities <-> its text.

    priorities 0: 3 3 5 ...             0 to 15, sixteen in a line, for the effects from this number on
    0.0:                                here begins track 0 of effect 0; an effect without a mark does not exist
    0.1: 7.0:                           a track that two effects share; a mark may stand inside a track
      instrument=3 c:12 ... end         the events (soundevents.py)
    left_over C4 05 ...                 bytes that no track reaches; they can go

A track may also end with go_track0=n or go_track1=n: it goes on with that of effect n. In the sound memory the set lies from
$3000 on: two addresses for each effect, then the tracks.
"""
import re

import soundevents as events
from soundlayout import EFFECT_SET_SIZE, SoundError

BASE = 0x3000
EFFECTS = 256
BODY = 4 * EFFECTS
LAST = (events.END, events.TRACK0, events.TRACK1)       # after these no event follows


def addresses(data):
    """{offset: [(effect, track)]}."""
    out = {}
    for i in range(2 * EFFECTS):
        a = data[2 * i] | data[2 * i + 1] << 8
        if a:
            if not BASE + BODY <= a < BASE + len(data):
                raise SoundError("effect %d: its track lies at $%04X" % (i // 2, a))
            out.setdefault(a - BASE, []).append((i // 2, i & 1))
    return out


def walk(data):
    """-> (starts, {offset: event} of all that the tracks reach)."""
    starts, seen = addresses(data), {}
    for a in starts:
        while a not in seen:
            if a >= len(data):
                raise SoundError("a track runs over the end of the set")
            e = data[a:a + events.size(data, a)]
            seen[a] = e
            if e[0] in LAST:
                break
            a += len(e)
    at = 0
    for a in sorted(seen):
        if a < at:
            raise SoundError("two tracks read the bytes at $%X in different ways" % a)
        at = a + len(seen[a])
    return starts, seen


def _check_ends(body, marks, name):
    """Refuses tracks that go round without a note: the sound CPU would not come out of them."""
    for (n, k), at in marks.items():
        silent, seen, looped = {at}, {at}, None         # starts of tracks since the last note; all; notes behind loop_point
        while True:
            e = body[at:at + events.size(body, at)]
            at += len(e)
            if e[0] < events.FIRST:
                silent, looped = set(), None if looped is None else looped + 1
            elif e[0] == 0xD7:
                looped = 0
            elif e[0] == events.END:
                if looped == 0:
                    raise SoundError("%s: track %d.%d: no note, rest or tie between `loop_point` and `end`" % (name, n, k))
                break
            elif e[0] in LAST:
                at = marks[e[1], e[0] - events.TRACK0]
                if at in silent:
                    raise SoundError("%s: track %d.%d goes round through `%s` without a note, rest or tie" % (name, n, k, events.word(e)[0]))
                if at in seen:
                    break
                silent.add(at)
                seen.add(at)


def decode(data, priorities, title):
    starts, seen = walk(data)
    out = ["// " + title]
    levels = [priorities[i // 2] >> 4 * (i & 1) & 15 for i in range(EFFECTS)]
    out += ["priorities %d: %s" % (i, " ".join(map(str, levels[i:i + 16]))) for i in range(0, EFFECTS, 16)]
    at, row = BODY, []
    while at < len(data):
        if at in starts or at not in seen:
            out += events.lines(row)
            row = []
        if at in starts:
            out.append(" ".join("%d.%d:" % p for p in starts[at]))
        if at in seen:
            row.append(seen[at])
            at += len(seen[at])
            continue
        end = next((a for a in range(at, len(data)) if a in seen), len(data))
        out += ["left_over " + data[a:min(a + 32, end)].hex(" ").upper() for a in range(at, end, 32)]
        at = end
    return "\n".join(out + events.lines(row)) + "\n"


def encode(text, name):
    """-> (set, priorities)."""
    levels, marks, body, track, where, before = {}, {}, bytearray(), [], name, None

    def closed():
        if track and track[-1][0] not in LAST:
            raise SoundError("%s: want `end`, go_track0 or go_track1 before this" % where)
        events.check(track, before or where, song=False)
        track.clear()

    for no, raw in enumerate(text.split("\n"), 1):
        line, where = raw.partition("//")[0].strip(), "%s:%d" % (name, no)
        if line.startswith("priorities "):
            m = re.fullmatch(r"priorities\s+(\d+):((?:\s+\d+)+)", line)
            if not m:
                raise SoundError("%s: want `priorities 0: 3 3 5 ..`" % where)
            for i, v in enumerate(m[2].split(), int(m[1])):
                if i in levels or i >= EFFECTS:
                    raise SoundError("%s: priority of effect %d: there twice, or no such effect" % (where, i))
                levels[i] = events.number(v, 0, 15, where)
            continue
        if line.startswith("left_over"):
            closed()
            try:
                body += bytes.fromhex(line[9:])
            except ValueError:
                raise SoundError("%s: want `left_over` and bytes like 0A FF" % where) from None
            continue
        for w in line.split():
            m = re.fullmatch(r"(\d+)\.([01]):", w)
            if m:
                key = (events.number(m[1], 0, EFFECTS - 1, where), int(m[2]))
                if key in marks:
                    raise SoundError("%s: the mark %s is there twice" % (where, w))
                if track and track[-1][0] in LAST:
                    closed()
                marks[key] = len(body)
                continue
            if not track or track[-1][0] in LAST:
                if len(body) not in marks.values():
                    raise SoundError("%s: `%s`: nothing leads here, want a mark like 5.0: before it" % (where, w))
                closed()
                before = where
            track.append(events.code(w, where))
            body += track[-1]
    where = name
    closed()
    if sorted(levels) != list(range(EFFECTS)):
        raise SoundError("%s: want the priorities of all %d effects" % (name, EFFECTS))
    if BODY + len(body) > EFFECT_SET_SIZE:
        raise SoundError("%s: the set takes %d bytes, %d more than are sent to the sound memory; without the lines `left_over` it is shorter"
                         % (name, BODY + len(body), BODY + len(body) - EFFECT_SET_SIZE))
    head = bytearray(BODY)
    for (n, k), a in marks.items():
        if a >= len(body):
            raise SoundError("%s: no event behind the mark %d.%d:" % (name, n, k))
        head[4 * n + 2 * k:4 * n + 2 * k + 2] = (BASE + BODY + a).to_bytes(2, "little")
    for e in walk(bytes(head + body))[1].values():
        if e[0] in LAST[1:] and (e[1], e[0] - events.TRACK0) not in marks:
            raise SoundError("%s: %s: there is no track %d.%d" % (name, events.word(e)[0], e[1], e[0] - events.TRACK0))
    _check_ends(bytes(body), marks, name)
    nibbles = bytes(levels[i] | levels[i + 1] << 4 for i in range(0, EFFECTS, 2))
    return bytes(head + body), nibbles
