"""The sound as files (docs/formats/sound.md).

    python tools/formats/sound/cli.py extract  [--assets assets/sound]
    python tools/formats/sound/cli.py build    [--assets assets/sound] [--build-dir build/sound]
    python tools/formats/sound/cli.py verify   [--build-dir build/sound]     both, in a fresh directory, and the comparison with the ROM
    python tools/formats/sound/cli.py stats                                  counts what the ROM holds
    python tools/formats/sound/cli.py uses                                   songs and effects, and what asks for them
    python tools/formats/sound/cli.py manifest                               write db/assets/sound.txt

The tree: program/*.s (the program of the sound CPU), effects_field.txt, effects_battle.txt, songs/NN.txt, samples/NNN.wav with
NNN.blocks. `build` extracts a missing or empty tree first and never changes one that is there. All tables and addresses are
calculated. What does not fit or cannot be encoded is an error.
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
import soundbuild as B                  # noqa: E402
import soundlayout as L                 # noqa: E402
import soundmanifest as M               # noqa: E402


def verify(rom, build_dir):
    top = os.path.join(build_dir, "verify", "sound")
    shutil.rmtree(top, ignore_errors=True)
    B.extract(rom, top)
    out, _room = B.build(rom, top)
    windows = L.windows(rom)
    bad = [n for n, a, b in windows if out[n] != rom[L.offset(a):L.offset(a) + b - a]]
    print("sound: %d ranges, %d bytes: %s" % (len(windows), sum(b - a for _n, a, b in windows), "DIFFERENT: " + ", ".join(bad) if bad else "all as in the ROM"))
    return int(bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("extract", "build", "verify", "stats", "uses", "manifest"))
    root = profile.current().root
    ap.add_argument("--assets", default=M.assets_dir())
    ap.add_argument("--build-dir", default=os.path.join(root, "build", "sound"))
    a = ap.parse_args()
    rom = profile.current().read_rom()
    try:
        if a.command == "extract":
            B.extract(rom, a.assets)
        elif a.command == "build":
            if not os.path.isdir(a.assets) or not os.listdir(a.assets):
                B.extract(rom, a.assets)
            folder = os.path.join(a.build_dir, "assets", "sound")
            os.makedirs(folder, exist_ok=True)
            for name, data in B.build(rom, a.assets)[0].items():
                with open(os.path.join(folder, name + ".bin"), "wb") as f:
                    f.write(data)
        elif a.command == "verify":
            return verify(rom, a.build_dir)
        elif a.command in ("stats", "uses"):
            import soundstats
            getattr(soundstats, a.command)(rom)
        else:
            M.write(rom)
    except L.SoundError as e:
        raise SystemExit("error: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
