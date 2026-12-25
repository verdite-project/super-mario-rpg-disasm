"""A game with changed blocks: do all tables still lead to the right bytes?

    python tools/formats/packed/packedtest.py mod [--build-dir build/packed-mod]
        change blocks in eight banks, build with --mod and read every block of the new ROM through its table
    python tools/formats/packed/packedtest.py run [--build-dir build/packed-mod]
        the same, then play the new ROM in the emulator: what the game unpacks must be the bytes of the changed files
    python tools/formats/packed/packedtest.py moved [--build-dir build/packed-mod]
        the original blocks in another order (--shift shuffle) in all banks that hold nothing else, and in five that do, then the same run

Five blocks get 1,500 bytes of noise in place of their own, so that they pack much worse than before; the bank of one of them has no room for that, and
others there have to be packed shorter. One block gets 64 bytes more than it had, two get a changed byte. A block that has files of another codec is
changed in those, by the codec's hook write_block(tree, name, data), which writes the files of a block from other bytes and returns True.
"""
import argparse
import os
import random
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (ROOT, os.path.join(ROOT, "tools"), os.path.dirname(HERE), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

import packed_list as L         # noqa: E402
import packedtree as T          # noqa: E402
import packing as P             # noqa: E402
import packing_lzss as Z        # noqa: E402
import plugin                   # noqa: E402
from snesdis import profile     # noqa: E402

NOISE = ("Tiles145", "Tiles204", "TitleScreen014", "StarScreen001", "Parade001")     # Tiles145: bank CE has 114 bytes of room
LONGER = ("BattleTilemap010",)
BYTE = ("MenuScreen000", "IntroScreen000")
BANKS = "CA CB CC CD CE CF D0 D1 D2 D3 D4 D5 D6 D7 D8 D9 DA DB DC F7 FB FC FD FE".split()
INPUTS = ("inputs/power_on.inp", "inputs/demo.inp")


def change(tree, others):
    for name in NOISE + LONGER + BYTE:
        path = os.path.join(tree, "packed", name + ".bin")
        if name in others:
            data = bytearray(others[name])
        else:
            with open(path, "rb") as f:
                data = bytearray(f.read())
        at = len(data) // 2
        if name in NOISE:
            data[at:at + 1500] = random.Random(at).randbytes(1500)
        elif name in LONGER:
            data += random.Random(at).randbytes(64)
        else:
            data[at] ^= 0x55
        if name not in others:
            with open(path, "wb") as f:
                f.write(data)
        elif not any(plugin.hook(codec, "write_block", lambda *_a: False)(tree, name, bytes(data)) for codec in plugin.CODEC_NAMES):
            raise SystemExit("packedtest: %s has files of another codec now, and no codec has a hook write_block for it; write one, or take another block here" % name)


def parade_places(build):
    """The places of the six blocks of the second format, as the labels of the build have them: no table leads to them."""
    with open(os.path.join(build, profile.current().name + ".labels"), encoding="utf-8") as f:
        at = {t[2]: int(t[1], 16) for t in map(str.split, f) if len(t) == 3 and t[0] == "al"}
    return [(at[".Packed_Parade%03d" % n], kind, user) for n, (_a, kind, user) in enumerate(Z.PLACES)]


def mod(build):
    game = profile.current()
    old, tree = game.read_rom(), build + "-assets"
    for d in (build, tree):
        shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(os.path.dirname(T.assets_dir()), tree)
    change(tree, T.given(os.path.join(tree, "packed")))
    new_files = T.read_tree(os.path.join(tree, "packed"), old)
    if set(new_files) != set(NOISE + LONGER + BYTE):
        raise SystemExit("packedtest: the change did not reach the blocks")
    r = subprocess.run([sys.executable, "tools/build.py", "--build-dir", build, "--mod", "--map", "--assets", tree], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("packedtest: the build failed\n" + (r.stdout + r.stderr)[-2000:])
    print("\n".join(line for line in r.stdout.splitlines() if "Packed_" in line and "bytes (" in line))
    with open(os.path.join(build, game.name + ".sfc"), "rb") as f:
        new = f.read()
    wrong, moved, before, after = [], 0, L.blocks(old), L.blocks(new)
    count = len(after)
    if [b.name for b in before] != [b.name for b in after]:
        wrong.append("the tables have other lengths")
    for a, b in zip(before, after):
        moved += a.address != b.address
        name = T.key(a)
        if P.unpack(new, b.off)[0] != new_files.get(name, P.unpack(old, a.off)[0]):
            wrong.append("%s at %06X unpacks to other bytes" % (name, b.address))
    before, after = Z.blocks(old), Z.blocks(new, parade_places(build))
    for a, b in zip(before, after):
        if Z.unpack(new, b.off)[0] != new_files.get(T.key(a), Z.unpack(old, a.off)[0]):
            wrong.append("%s at %06X unpacks to other bytes" % (T.key(a), b.address))
    print("\n".join(wrong[:20]))
    print("packedtest mod: %d blocks changed, %d of %d in tables at another address, %d wrong" % (len(new_files), moved, count, len(wrong)))
    return int(bool(wrong) or not moved or len(new) != len(old))


def run(build):
    if mod(build):
        return 1
    rom, seen, bad = os.path.join(build, profile.current().name + ".sfc"), set(), 0
    runs = [subprocess.Popen([sys.executable, "tools/formats/packing_emu.py", "play", "--rom", rom, "--inputs", inputs, "--list", "--out", build + "-run%d" % k],
                             cwd=ROOT, stdout=subprocess.PIPE, text=True) for k, inputs in enumerate(INPUTS)]
    for r in runs:
        text = r.communicate()[0]
        bad += r.returncode != 0
        seen |= {n for n in NOISE + LONGER + BYTE if "ok " in text and any(" Packed_%s " % n in line for line in text.splitlines() if line.startswith("ok "))}
        print(text.splitlines()[-1] if text else "no output")
    print("packedtest run: %d of the %d changed blocks were unpacked by the game (%s), %d run(s) with other bytes" % (
        len(seen), len(NOISE + LONGER + BYTE), ", ".join(sorted(seen)), bad))
    return int(bool(bad) or len(seen) < 4)


def moved(build):
    areas = "+".join("BANK_" + b for b in BANKS)
    for command in ([sys.executable, "tools/build.py", "--build-dir", build, "--map", "--shift", "shuffle=1,areas=" + areas],
                    [sys.executable, "tools/formats/packing_emu.py", "play", "--rom", os.path.join(build, profile.current().name + ".sfc"),
                     "--labels", os.path.join(build, profile.current().name + ".labels"), "--inputs", INPUTS[1], "--out", build + "-run"]):
        r = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        print("\n".join(line for line in r.stdout.splitlines() if line.startswith(("SHIFTED", "packing_emu", "BAD"))))
        if r.returncode:
            print(r.stderr[-1000:])
            return 1
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("mod", "run", "moved"))
    ap.add_argument("--build-dir", default="build/packed-mod")
    a = ap.parse_args()
    return {"mod": mod, "run": run, "moved": moved}[a.command](os.path.join(ROOT, a.build_dir))


if __name__ == "__main__":
    sys.exit(main())
