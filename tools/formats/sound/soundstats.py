"""Counts of what the ROM holds (`cli.py stats`) and who asks for it (`cli.py uses`), for docs/formats/sound.md."""
import collections
import os
import re

import soundbuild as B
import soundeffects as effects
import soundevents as events
import soundlayout as L
import soundsong as song
from snesdis import profile

# ---------------------------------------------------------------------------------- stats
def _places(rom):
    return {n: L.offset(a) for pool in L.objects(rom) for n, a in pool}


def _span(numbers):
    """1, 2, 3, 7 -> 1-3, 7"""
    out = []
    for n in sorted(set(numbers)):
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(str(a) if a == b else "%d-%d" % (a, b) for a, b in out) or "none"


def _table(count):
    words = ["%s %d" % (w, n) for w, n in sorted(count.items(), key=lambda p: (-p[1], p[0]))]
    for i in range(0, len(words), 8):
        print("    " + ", ".join(words[i:i + 8]))


def _count(listed, count):
    for e in listed:
        c = e[0]
        count[events.COMMANDS[c][0] if c >= events.FIRST else ("note", "note", "rest", "tie")[max(0, c % 14 - 10)]] += 1


def stats(rom):
    at = _places(rom)
    print("program of the sound CPU: %d bytes for $%04X" % (L.long(rom, L.offset(L.PROGRAM)) & 0xFFFF, L.PROGRAM_ORG))
    count, tracks, sizes, repeats, listed, delays, kits = collections.Counter(), 0, {}, [], {}, collections.Counter(), []
    for i in range(1, L.SONGS):
        echo, instruments, data, end = song.split(rom, at["song_%02d" % i])
        sizes[i] = (len(data), end - at["song_%02d" % i])
        listed[i] = [n for n, _v in instruments]
        delays[echo[0]] += 1
        k = 0
        while data[k] < 0x80:
            k += 5
        if k:
            kits.append(i)
        tracks += sum(any(data[k + 1 + 2 * t:k + 3 + 2 * t]) for t in range(song.TRACKS))
        found = [e for _o, e in events.split(data, k + 1 + 2 * song.TRACKS, len(data))]
        _count(found, count)
        if any(e[0] == 0xD7 for e in found):
            repeats.append(i)
    big = max(sizes, key=lambda n: sizes[n])
    print("songs: %d with %d tracks, %d bytes in the ROM; the longest is song %d with %d bytes for the sound memory" % (
        len(sizes), tracks, sum(s[1] for s in sizes.values()), big, sizes[big][0]))
    print("  without a loop point, so that they end: " + _span(set(sizes) - set(repeats)))
    print("  with a kit: " + _span(kits))
    print("  first byte of the echo: " + ", ".join("%d: %d songs" % p for p in sorted(delays.items())))
    print("  most instruments of its own: song %d with %d" % max(((i, len(v)) for i, v in listed.items()), key=lambda p: p[1]))
    print("  events:")
    _table(count)
    for name, levels in zip(L.EFFECT_SETS, L.PRIORITIES):
        data = rom[at[name]:at[name] + L.EFFECT_SET_SIZE]
        starts, seen = effects.walk(data)
        count = collections.Counter()
        _count(seen.values(), count)
        there = {n for marks in starts.values() for n, _t in marks}
        used = effects.BODY + sum(len(e) for e in seen.values())
        print("%s: %d effects; there is none with the number %s" % (name, len(there), _span(set(range(256)) - there)))
        print("  %d bytes of tracks and addresses, %d that nothing reaches" % (used, len(data) - used))
        both = collections.Counter(n for marks in starts.values() for n, _t in marks)
        print("  with one track %d, with two %d; goes on with another effect: %d" % (sum(n == 1 for n in both.values()), sum(n == 2 for n in both.values()),
                                                                                  sum(e[0] in effects.LAST[1:] for e in seen.values())))
        p = rom[at[levels]:at[levels] + L.PRIORITY_SIZE]
        print("  priorities: " + ", ".join("%d: %d" % x for x in sorted(collections.Counter(p[n // 2] >> 4 * (n & 1) & 15 for n in there).items())))
        print("  events:")
        _table(count)
    records = {i: at["sample_%03d" % i] for i in range(L.SAMPLES) if "sample_%03d" % i in at}
    size = {i: L.sample_size(rom, o) - 2 for i, o in records.items()}
    loops = [i for i, o in records.items() if rom[o + 2 + size[i] - 9] & 2]
    print("samples: %d, %d bytes; there is none with the number %s" % (len(size), sum(size.values()), _span(set(range(L.SAMPLES)) - set(size))))
    print("  %d with a loop, %d without; the longest is %d with %d bytes" % (len(loops), len(size) - len(loops), max(size, key=size.get), max(size.values())))
    print("  that no song names and that are not common: " + _span(set(size) - set(L.COMMON) - {n for v in listed.values() for n in v}))
    ends = {i: B.memory_end(v, size) for i, v in listed.items()}
    last = max(ends, key=ends.get)
    print("  the common ones end at $%04X in the sound memory, those of song %d, which needs most, at $%04X" % (B.memory_end((), size), last, ends[last]))


# ---------------------------------------------------------------------------------- uses
FIELD, MENU = b"\x85\x80", b"\x85\x70"              # sta fieldParam1, sta menuParam1
ENTRIES = (                                         # name, (what, form of the number, address)
    ("song", FIELD, 0xC0F352), ("song", FIELD, 0xC0F36B), ("song", FIELD, 0xC0F36F), ("song", FIELD, 0xC0F39C), ("song", MENU, 0xC37B0A),
    ("song", None, 0xC29EA5), ("effect", FIELD, 0xC0F441), ("effect", FIELD, 0xC0F445), ("effect", FIELD, 0xC0F452), ("effect", MENU, 0xC37ABE),
    ("effect", MENU, 0xC37AE3), ("effect", b"", 0xC29F90))
FURTHER = (("song", 0xC24C96, "in A at C2:4CAB"), ("song", 0xC24C9B, "in A at C2:4CAB"), ("song", 0xC29AC9, "with SOUND_PUSH_SONG"),
           ("song", 0xC0F3F5, "FieldSound_LoadSong8"), ("effect", 0xC23812, "in A at C2:381A"), ("effect", 0xC23817, "in A at C2:381A"),
           ("effect", 0xC017B6, "SA-1, by a request"), ("effect", 0xC01A52, "SA-1, by a request"), ("effect", 0xC017BA, "SA-1, by a request"))      # `lda #` further ahead of the call
LOCATIONS, LOCATION_COUNT = 0x20E000, 512           # word for each location; the first byte of its record is its song
BATTLE_SONGS, BATTLE_COUNT = 0x029F51, 8


def _names():
    with open(os.path.join(profile.current().root, "db", "modules", "sound", "labels.txt"), encoding="utf-8") as f:
        return {int(m[1] + m[2], 16): m[3] for m in re.finditer(r"^(\w\w):(\w{4}) routine (\w+)", f.read(), re.M)}


def _code():
    """[(offset, end)] of all instructions the database knows."""
    out, db = [], os.path.join(profile.current().root, "db", "modules")
    for module in sorted(os.listdir(db)):
        name = os.path.join(db, module, "code.txt")
        if os.path.isfile(name):
            with open(name, encoding="utf-8") as f:
                out += [(L.offset(int(m[1] + m[2], 16)), L.offset(int(m[3] + m[4], 16) - 1) + 1)
                        for m in re.finditer(r"^code (\w\w):(\w{4})-(\w\w):(\w{4})", f.read(), re.M)]
    return out


def calls(rom, addr):
    """Offsets of the jsr and jsl to this address in the code the database knows."""
    out = []
    for pattern, base in ((b"\x22" + addr.to_bytes(3, "little"), None), (b"\x20" + (addr & 0xFFFF).to_bytes(2, "little"), addr >> 16)):
        out += [m.start() for a, b in _code() for m in re.finditer(re.escape(pattern), rom[a:b]) for m in [_At(a + m.start())]
                if base is None or m.start() >> 16 == base & 0x3F]
    return sorted(set(out))


class _At:
    def __init__(self, at):
        self.at = at

    def start(self):
        return self.at


def number(rom, at, form):
    """The constant that the code in front of a call puts where the routine wants its number, or None."""
    back = rom[at - 20:at]
    if form is None or form == b"":
        m = re.search(rb"\xA9(.)(.)\Z", back, re.S)
        return None if not m else m[1][0] if form is None and not m[2][0] else m[2][0] if form == b"" else None
    found = list(re.finditer(rb"\xA9(.)" + re.escape(form), back, re.S))
    return found[-1][1][0] if found and form not in back[found[-1].end():] else None


def uses(rom):
    names, found = _names(), {"song": collections.defaultdict(set), "effect": collections.defaultdict(set)}
    print("calls with a constant number; others take it from a script, a table or a cell")
    for what, form, addr in ENTRIES:
        places = calls(rom, addr)
        by, other = collections.defaultdict(list), []
        for at in places:
            n = number(rom, at, form)
            text = "%02X:%04X" % (0xC0 | at >> 16, at & 0xFFFF)
            if n is None:
                other.append(text)
            else:
                by[n].append(text)
                found[what][n].add("%02X" % (0xC0 | at >> 16))
        print("%s: %d calls" % (names[addr], len(places)))
        for n in sorted(by):
            print("  %s %3d ($%02X)  %s" % (what, n, n, " ".join(by[n])))
        if other:
            print("  others       " + " ".join(other))
    places = {}
    for m in re.finditer(rb"\xA9(.)\x00\x20\x28\x10", rom[0x010000:0x020000], re.S):
        places.setdefault(m[1][0], []).append("C1:%04X" % (m.start() + 3))
    print("C1:1028 (effect in A): %d calls with `lda #` in front, also in code the database does not know yet" % sum(map(len, places.values())))
    for n in sorted(places):
        print("  effect %3d ($%02X)  %s" % (n, n, " ".join(places[n])))
    print("constants further ahead of the call:")
    for what, addr, text in FURTHER:
        at = L.offset(addr)
        n = rom[at + 1]
        if rom[at] != 0xA9:
            raise L.SoundError("%06X: no `lda #`" % addr)
        if addr in (0xC29AC9, 0xC23812, 0xC23817):          # 16 bits: the number is the high byte
            n = rom[at + 2]
        found[what][n].add("%02X" % (addr >> 16))
        print("  %s %3d ($%02X)  %02X:%04X, %s" % (what, n, n, addr >> 16, addr & 0xFFFF, text))
    songs = collections.defaultdict(list)
    for i in range(LOCATION_COUNT):
        songs[rom[(LOCATIONS & 0xFF0000) + int.from_bytes(rom[LOCATIONS + 2 * i:LOCATIONS + 2 * i + 2], "little")]].append(i)
    print("songs of the locations (first byte of the records of E0:E000):")
    for n in sorted(songs):
        print("  song %2d  %3d locations: %s" % (n, len(songs[n]), _span(songs[n])))
    battle = list(rom[BATTLE_SONGS:BATTLE_SONGS + BATTLE_COUNT])
    print("songs of the battles (BattleSound_Songs): " + ", ".join(map(str, battle)))
    known = set(songs) | set(battle) | set(found["song"])
    print("songs that none of these names, so that only a script can ask for them: " + _span(set(range(1, L.SONGS)) - known))
