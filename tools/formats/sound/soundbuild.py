"""The tree of asset files <-> the ranges of db/assets/sound.txt."""
import os
import re
import sys

import sounddriver as driver
import soundeffects as effects
import soundlayout as L
import soundsamples as samples
import soundsong as song
from soundlayout import SoundError

DIRECTORY, MEMORY = 0x4600, 0x4800          # sound memory: samples begin here
ECHO_STEP, SOUND_END = 0x800, 0x10000       # the echo buffer lies at the end
SLOTS = 32
EFFECT_TITLES = ("the effects of the field", "the effects of the battles")


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _read(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        raise SoundError("%s is missing or is no text" % path) from None


def _word(rom, table, i):
    at = L.offset(table) + 2 * i
    return rom[at] | rom[at + 1] << 8


# ---------------------------------------------------------------------------------- ROM -> files
def extract(rom, top):
    driver.extract(rom, os.path.join(top, "program"))
    places = {name: addr for pool in L.objects(rom) for name, addr in pool}
    for name, levels, title in zip(L.EFFECT_SETS, L.PRIORITIES, EFFECT_TITLES):
        a, b = L.offset(places[name]), L.offset(places[levels])
        _write(os.path.join(top, name + ".txt"), effects.decode(rom[a:a + L.EFFECT_SET_SIZE], rom[b:b + L.PRIORITY_SIZE], title))
    for i in range(1, L.SONGS):
        try:
            text, _end = song.decode(rom, L.offset(places["song_%02d" % i]), "song %d" % i)
        except (SoundError, IndexError, ValueError) as e:
            raise SoundError("song %d: %s" % (i, e)) from None
        _write(os.path.join(top, "songs", "%02d.txt" % i), text)
    for i in range(L.SAMPLES):
        addr = places.get("sample_%03d" % i)
        words = [_word(rom, t, i) for t in (L.SAMPLE_LOOPS, L.SAMPLE_ENVELOPES, L.SAMPLE_TUNINGS)]
        if addr is None:
            if any(words):
                raise SoundError("sample %d has no address, but settings" % i)
            continue
        a = L.offset(addr)
        try:
            samples.write_files(os.path.join(top, "samples", "%03d" % i), rom[a + 2:a + L.sample_size(rom, addr)], *words)
        except SoundError as e:
            raise SoundError("sample %d: %s" % (i, e)) from None


# ---------------------------------------------------------------------------------- files -> ROM
def _numbers(folder, pattern, known):
    """Refuses files that would silently do nothing."""
    if not os.path.isdir(folder):
        raise SoundError("%s is missing" % folder)
    for f in sorted(os.listdir(folder)):
        m = re.fullmatch(pattern, f)
        if not m or int(m[1]) not in known:
            raise SoundError("%s: the game has no such number" % os.path.join(folder, f))


def read_songs(top):
    folder = os.path.join(top, "songs")
    _numbers(folder, r"(\d\d)\.txt", range(1, L.SONGS))
    return {i: song.encode(_read(os.path.join(folder, "%02d.txt" % i)), "songs/%02d.txt" % i) for i in range(1, L.SONGS)}


def read_samples(top, known):
    """{number: (blocks, loop, envelope, tuning)}."""
    folder, out = os.path.join(top, "samples"), {}
    _numbers(folder, r"(\d\d\d)\.(?:wav|blocks)", known)
    for i in known:
        *record, changed = samples.read_files(os.path.join(folder, "%03d" % i))
        if changed:
            print("sound: sample %03d: %d of %d blocks are the nearest the format can do" % (i, changed, len(record[0]) // samples.BLOCK), file=sys.stderr)
        out[i] = record
    return out


def memory_end(names, sizes):
    """Sound memory behind the common samples and these."""
    return MEMORY + sum(sizes[i] for i in set(L.COMMON) | set(names))


def check_songs(songs, records, rom, places):
    sizes = {i: len(r[0]) for i, r in records.items()}
    for i, data in songs.items():
        where = "songs/%02d.txt" % i
        listed, used, delay, size = song.needs(data)
        missing = sorted(set(listed) - set(sizes))
        if missing:
            raise SoundError("%s: there is no instrument %d" % (where, missing[0]))
        lost = sorted(used - set(listed) - set(L.COMMON))
        if lost:
            raise SoundError("%s: it plays instrument %d, but has no line `instrument %d volume=..`" % (where, lost[0], lost[0]))
        if len(set(listed) | set(L.COMMON)) > SLOTS:
            raise SoundError("%s: more than %d instruments with the common ones" % (where, SLOTS))
        end, echo = memory_end(listed, sizes), SOUND_END - ECHO_STEP * delay if delay else 0xFF00
        if end > echo:
            raise SoundError("%s: its samples end at $%X in the sound memory, %d bytes behind the start of the echo buffer ($%X)" % (where, end, end - echo, echo))
        if song.BASE + size > song.EFFECTS >= song.BASE + len(song.split(rom, L.offset(places["song_%02d" % i]))[2]):
            print("sound: %s takes %d bytes in the sound memory: it lies over the first %d of the effects, which cannot be played with it"
                  % (where, size, song.BASE + size - song.EFFECTS), file=sys.stderr)


def lay_out(pool, end, sizes):
    """{name: address}. Each object stays at its place or goes behind the one before it; when they do not fit, all are laid
    without gaps."""
    for tight in (False, True):
        at, out = pool[0][1], {}
        for name, addr in pool[:-1]:
            at = at if tight else max(at, addr)
            out[name] = at
            at += sizes[name]
        if at <= end:
            return out, at
    raise SoundError("%s to %s take %d bytes more than their place in the ROM (%d)" % (pool[0][0], pool[-2][0], at - end, end - pool[0][1]))


def objects(top, rom):
    """-> ({name: bytes} of everything in the pools, {number: (blocks, loop, envelope, tuning)})."""
    out = {}
    for name, levels in zip(L.EFFECT_SETS, L.PRIORITIES):
        out[name], out[levels] = effects.encode(_read(os.path.join(top, name + ".txt")), name + ".txt")
    songs = read_songs(top)
    places = {n: a for pool in L.objects(rom) for n, a in pool}
    known = [int(n[7:]) for n in places if n.startswith("sample_")]
    records = read_samples(top, sorted(known))
    check_songs(songs, records, rom, places)
    out.update({"song_%02d" % i: d for i, d in songs.items()})
    out.update({"sample_%03d" % i: len(r[0]).to_bytes(2, "little") + r[0] for i, r in records.items()})
    return out, records


def build(rom, top):
    """-> {name of a built file: bytes}."""
    data, records = objects(top, rom)
    images, places, room = {}, {}, []
    for pool, (start, end) in zip(L.objects(rom), L.POOLS):
        found, at = lay_out(pool, end, {n: len(d) for n, d in data.items()})
        places.update(found)
        room.append(end - at)
        image = bytearray(end - start)
        for name, addr in found.items():
            image[addr - start:addr - start + len(data[name])] = data[name]
        images[start] = image
    out = {"program": driver.build(os.path.join(top, "program"))}

    def table(address, names):
        """The addresses of these objects; where there is none, the entry of the ROM."""
        at = L.offset(address)
        return b"".join(places[n].to_bytes(3, "little") if n in places else rom[at + 3 * i:at + 3 * i + 3] for i, n in enumerate(names))
    out["effect_sets"] = table(L.SETS, ("",) + L.EFFECT_SETS)
    out["priority_sets"] = table(L.PRIORITY_SETS, ("",) + L.PRIORITIES)
    out["song_table"] = table(L.SONG_TABLE, ["song_%02d" % i for i in range(L.SONGS)])
    out["sample_table"] = table(L.SAMPLE_TABLE, ["sample_%03d" % i for i in range(L.SAMPLES)])
    for k, name in enumerate(("sample_loops", "sample_envelopes", "sample_tunings"), 1):
        out[name] = b"".join((records[i][k] if i in records else 0).to_bytes(2, "little") for i in range(L.SAMPLES))
    for windows, (start, _end) in zip(L.pool_windows(rom), L.POOLS):
        out.update({name: bytes(images[start][a - start:b - start]) for name, a, b in windows})
    return out, room
