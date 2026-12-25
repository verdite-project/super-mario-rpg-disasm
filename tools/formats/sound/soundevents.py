"""The events of songs and effects as text.

A line of a track holds events, one word each:

    c:48  d#:24  r:12  ^:6      a note, a rest or a tie, and its length in ticks
    c:48!                       a length that could stand in the note itself, but has a byte of its own in the ROM
    >  <                        an octave up or down
    word  word=1  word=1,2,3    a command (COMMANDS); signed where the program takes it so; loop=0 is 256 rounds
    // ...                      a remark

What the commands do: docs/formats/sound.md. A track goes on until `end`.
"""
from soundlayout import SoundError

FIRST = 0xC4
NOTES = ("c", "c#", "d", "d#", "e", "f", "f#", "g", "g#", "a", "a#", "b", "r", "^")
LENGTHS = (192, 144, 96, 72, 48, 36, 32, 24, 16, 12, 8, 6, 3)               # sound memory $17F5; one more takes the byte that follows
OWN_BYTE = len(LENGTHS)
END, TRACK0, TRACK1 = 0xD0, 0xCD, 0xCE

# number: (word, bytes behind it: u unsigned, s signed)
COMMANDS = {
    0xC4: (">", ""), 0xC5: ("<", ""), 0xC6: ("octave", "u"), 0xC7: ("slur", ""), 0xC8: ("noise", "u"), 0xC9: ("noise_on", ""), 0xCA: ("noise_off", ""),
    0xCB: ("modulation_on", ""), 0xCC: ("modulation_off", ""), 0xCD: ("go_track0", "u"), 0xCE: ("go_track1", "u"), 0xCF: ("tuning", "s"), 0xD0: ("end", ""),
    0xD1: ("tempo", "u"), 0xD2: ("cue", "u"), 0xD3: ("cue_add", "s"), 0xD4: ("loop", "u"), 0xD5: ("loop_end", ""), 0xD6: ("loop_leave", ""),
    0xD7: ("loop_point", ""), 0xD8: ("envelope_reset", ""), 0xD9: ("attack", "u"), 0xDA: ("decay", "u"), 0xDB: ("sustain_level", "u"),
    0xDC: ("sustain_rate", "u"), 0xDD: ("gate", "u"), 0xDE: ("instrument", "u"), 0xDF: ("noise_add", "s"), 0xE0: ("release", "u"), 0xE1: ("up_e1", "u"),
    0xE2: ("volume", "u"), 0xE3: ("volume_add", "s"), 0xE4: ("volume_fade", "uu"), 0xE5: ("slide", "us"), 0xE6: ("slide_endless", ""), 0xE7: ("pan", "u"),
    0xE8: ("pan_fade", "uu"), 0xE9: ("auto_pan", "uu"), 0xEA: ("up_ea", ""), 0xEB: ("up_eb", ""), 0xEC: ("transpose", "s"), 0xED: ("transpose_add", "s"),
    0xEE: ("kit_on", ""), 0xEF: ("kit_off", ""), 0xF0: ("vibrato", "us"), 0xF1: ("vibrato_delay", "usu"), 0xF2: ("tempo_add", "s"), 0xF3: ("vibrato_off", ""),
    0xF4: ("tremolo", "uu"), 0xF5: ("tremolo_delay", "uuu"), 0xF6: ("auto_slide", "u"), 0xF7: ("tremolo_off", ""), 0xF8: ("legato_on", ""),
    0xF9: ("legato_off", ""), 0xFA: ("echo_on", ""), 0xFB: ("echo_off", ""), 0xFC: ("echo", "uss"), 0xFD: ("up_fd", ""), 0xFE: ("loop_until", ""), 0xFF: ("up_ff", ""),
}
WORDS = {word: (number, form) for number, (word, form) in COMMANDS.items()}
LEVELS = 3                  # loops inside each other
BAR = 192                   # ticks in a line of the text


def size(data, at):
    """Length of the event at `at`."""
    c = data[at]
    return 1 + len(COMMANDS[c][1]) if c >= FIRST else 1 + (c // 14 == OWN_BYTE)


def split(data, at, end):
    """[(offset, bytes)] of the events from `at` to `end`, which must be the end of one."""
    out = []
    while at < end:
        n = size(data, at)
        if at + n > end:
            raise SoundError("an event at $%X goes over the end of its track" % at)
        out.append((at, data[at:at + n]))
        at += n
    return out


def word(event):
    """-> (text, ticks)."""
    c = event[0]
    if c >= FIRST:
        name, form = COMMANDS[c]
        args = [b - 256 if f == "s" and b > 127 else b for b, f in zip(event[1:], form)]
        return name + ("=" + ",".join(map(str, args)) if args else ""), 0
    length, note = divmod(c, 14)
    if length != OWN_BYTE:
        return "%s:%d" % (NOTES[note], LENGTHS[length]), LENGTHS[length]
    ticks = event[1] or 256
    return "%s:%d%s" % (NOTES[note], ticks, "!" if ticks in LENGTHS else ""), ticks


def lines(events):
    """[bytes of an event] -> lines of text."""
    out, row, ticks = [], [], 0
    for e in events:
        text, n = word(e)
        if row and (ticks >= BAR or e[0] in (0xD4, 0xD7) or sum(len(w) + 1 for w in row) + len(text) > 110):
            out.append("  " + " ".join(row))
            row, ticks = [], 0
        row.append(text)
        ticks += n
        if e[0] in (0xD5, 0xFE):
            out.append("  " + " ".join(row))
            row, ticks = [], 0
    return out + (["  " + " ".join(row)] if row else [])


def number(text, low, high, where):
    try:
        n = int(text)
    except ValueError:
        raise SoundError("%s: `%s` is no number" % (where, text)) from None
    if not low <= n <= high:
        raise SoundError("%s: %d is not in %d to %d" % (where, n, low, high))
    return n


def code(text, where):
    """One word -> its bytes."""
    name, sep, rest = text.partition(":")
    if sep:
        if name not in NOTES:
            raise SoundError("%s: `%s`: there is no note `%s`" % (where, text, name))
        own = rest.endswith("!")
        ticks, note = number(rest[:-1] if own else rest, 1, 256, where), NOTES.index(name)
        if ticks in LENGTHS and not own:
            return bytes([14 * LENGTHS.index(ticks) + note])
        return bytes([14 * OWN_BYTE + note, ticks & 0xFF])
    name, sep, rest = text.partition("=")
    if name not in WORDS:
        raise SoundError("%s: there is no command `%s`" % (where, name))
    c, form = WORDS[name]
    args = rest.split(",") if sep else []
    if len(args) != len(form):
        raise SoundError("%s: `%s` takes %d values" % (where, name, len(form)))
    return bytes([c] + [number(a, *((-128, 127) if f == "s" else (0, 255)), where) & 0xFF for a, f in zip(args, form)])


def check(events, where, song=True):
    """Refuses what would not play: loops that do not fit, values the program does not test."""
    loops, notes, total = [], 0, 0              # loops: rounds, and the notes in front of each open one
    for e in events:
        c = e[0]
        if c < FIRST:
            notes += 1
            total += 1
        elif c == 0xD4:
            loops.append((e[1], total))
            if len(loops) > LEVELS:
                raise SoundError("%s: more than %d loops inside each other" % (where, LEVELS))
        elif c in (0xD5, 0xFE, 0xD6):
            if not loops:
                raise SoundError("%s: `%s` without a `loop`" % (where, COMMANDS[c][0]))
            rounds, before = loops[-1]
            if c == 0xD6 and rounds == 1:
                raise SoundError("%s: `loop_leave` in a loop of 1 round: where the loop ends is only known after a round" % where)
            if c == 0xFE and before == total:
                raise SoundError("%s: no note, rest or tie in a loop with `loop_until`: the sound CPU would not come out of it" % where)
            if c != 0xD6:
                loops.pop()
        elif c == 0xFC and e[1] > 15:
            raise SoundError("%s: echo=%d: the delay goes from 0 to 15" % (where, e[1]))
        elif c == 0xD7:
            notes = 0
        elif c == 0xDE and e[1] > 127:
            raise SoundError("%s: instrument=%d: want 0 to 127" % (where, e[1]))
    if song and loops:
        raise SoundError("%s: a `loop` without its end" % where)
    if any(e[0] == 0xD7 for e in events) and not notes and events[-1][0] == END:
        raise SoundError("%s: no note, rest or tie behind `loop_point`: the sound CPU would not come out of this loop" % where)
