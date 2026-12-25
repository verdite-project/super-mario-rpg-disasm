"""A game with changed blocks: do all tables still lead to the right bytes?

    python tools/formats/packed/packedtest.py mod [--build-dir build/packed-mod]
        change blocks in seven banks, build with --mod and read every block of the new ROM through its table
    python tools/formats/packed/packedtest.py run [--build-dir build/packed-mod]
        the same, then play the new ROM in the emulator: what the game unpacks must be the bytes of the changed files

Four blocks get 1,500 bytes of noise in place of their own, so that they pack much worse than before; the bank of one of them has no room for that, and
others there have to be packed shorter. One block gets 64 bytes more than it had, two get a changed byte.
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
from snesdis import profile     # noqa: E402

NOISE = ("Tiles137", "Tiles204", "TitleScreen014", "StarScreen001")     # Tiles137: bank CE has 114 bytes of room
LONGER = ("MineCart001",)
BYTE = ("MenuScreen000", "IntroScreen000")
INPUTS = ("inputs/power_on.inp", "inputs/demo.inp")


def change(tree, others):
    for name in NOISE + LONGER + BYTE:
        if name in others:
            raise SystemExit("packedtest: %s has files of another codec now; take another block here" % name)
        path = os.path.join(tree, "packed", name + ".bin")
        with open(path, "rb") as f:
            data = bytearray(f.read())
        at = len(data) // 2
        if name in NOISE:
            data[at:at + 1500] = random.Random(at).randbytes(1500)
        elif name in LONGER:
            data += random.Random(at).randbytes(64)
        else:
            data[at] ^= 0x55
        with open(path, "wb") as f:
            f.write(data)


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
    if [b.name for b in before] != [b.name for b in after]:
        wrong.append("the tables have other lengths")
    for a, b in zip(before, after):
        moved += a.address != b.address
        name = T.key(a)
        if P.unpack(new, b.off)[0] != new_files.get(name, P.unpack(old, a.off)[0]):
            wrong.append("%s at %06X unpacks to other bytes" % (name, b.address))
    print("\n".join(wrong[:20]))
    print("packedtest mod: %d blocks changed, %d of %d at another address, %d wrong" % (len(new_files), moved, len(after), len(wrong)))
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("mod", "run"))
    ap.add_argument("--build-dir", default="build/packed-mod")
    a = ap.parse_args()
    return {"mod": mod, "run": run}[a.command](os.path.join(ROOT, a.build_dir))


if __name__ == "__main__":
    sys.exit(main())
