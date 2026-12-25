"""db/assets/sound.txt: which ranges of the ROM the codec of the sound builds."""
import os

import soundlayout as L
from snesdis import profile
from snesdis.c816 import fa

LABELS = {"program": "Sound_Program", "effect_sets": "SoundEffects_Sets", "priority_sets": "SoundEffects_Priorities", "sample_table": "Sample_Table",
          "sample_loops": "Sample_LoopOffsets", "sample_envelopes": "Sample_Envelopes", "sample_tunings": "Sample_Tunings", "song_table": "Song_Table",
          "effects_field": "SoundEffects_Field", "effects_battle": "SoundEffects_Battle", "priorities_field": "SoundPriorities_Field",
          "priorities_battle": "SoundPriorities_Battle"}


def assets_dir():
    top = os.environ.get(profile.current().var("ASSETS")) or os.path.join(profile.current().root, "assets")
    return os.path.join(top, "sound")


def label(name):
    if name in LABELS:
        return LABELS[name]
    kind, no = name.split("_")
    if kind == "spare":
        return "Sound_Spare" + no.upper()
    return kind.capitalize() + "_" + no.rstrip("abc") + {"b": "Rest", "c": "Rest2"}.get(no[-1], "")


def write(rom):
    lines = ["# The sound, rebuilt by tools/formats/sound/cli.py from assets/sound/. What the ranges are: docs/formats/sound.md.",
             "# Written by `python tools/formats/sound/cli.py manifest`.",
             "!build {python} tools/formats/sound/cli.py build --build-dir {build}", ""]
    for name, a, b in sorted(L.windows(rom), key=lambda w: w[1]):
        lines.append("%s  +$%X  {build}/assets/sound/%s.bin  label=%s" % (fa(a), b - a, name, label(name)))
    path = os.path.join(profile.current().root, "db", "assets", "sound.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
