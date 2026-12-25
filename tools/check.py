"""Everything that has to stay true (what `make check` runs), with independent parts side by side.

    python tools/check.py [--build-dir build/x] [--jobs N]

Each part is a process of its own with its own log in <build-dir>/check/. The toolkit's unit tests are
split by test class; their number is compared with what the loader finds in the whole package. The build starts first,
then the parts that took longest the last time. No part is skipped: the exit status is 0 only when every one passed.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def parts(build):
    py = sys.executable
    yield "kit", [py, "tools/kit.py", "verify"]
    yield "trace", [py, "tools/dis/trace.py", "--check"]
    yield "lint", [py, "tools/lint.py"]
    yield "shiftcheck", [py, "tools/dis/shiftcheck.py", "selftest"]
    yield "sound", [py, "tools/formats/sound/cli.py", "verify", "--build-dir", build + "-sound"]
    yield "sound-edits", [py, "tools/formats/sound/selftest.py", "errors"]
    yield "script", [py, "tools/formats/script/cli.py", "verify", "--build-dir", build + "-script"]
    yield "script-edits", [py, "tools/formats/script/selftest.py", "errors"]
    yield "script-longer", [py, "tools/formats/script/selftest.py", "longer"]
    yield "script-docs", [py, "tools/formats/script/cli.py", "docs", "--check"]
    yield "sprites", [py, "tools/formats/sprites/cli.py", "verify", "--build-dir", build + "-sprites"]
    yield "sprites-manifest", [py, "tools/formats/sprites/cli.py", "manifest", "--check"]
    yield "sprites-edits", [py, "tools/formats/sprites/selftest.py", "errors"]
    yield "sprites-longer", [py, "tools/formats/sprites/selftest.py", "longer"]
    yield "objects", [py, "tools/formats/objects/list.py", "check"]
    yield "text", [py, "tools/formats/text/cli.py", "verify", "--build-dir", build + "-text"]
    yield "text-edits", [py, "tools/formats/text/selftest.py", "errors"]
    yield "text-longer", [py, "tools/formats/text/selftest.py", "longer"]
    for name in ("battle", "monster", "menu"):
        yield name, [py, "tools/formats/%s/cli.py" % name, "verify", "--build-dir", "%s-%s" % (build, name)]
        yield name + "-edits", [py, "tools/formats/%s/selftest.py" % name, "errors"]
    yield "battle_script", [py, "tools/formats/battle_script/cli.py", "verify", "--build-dir", build + "-battle_script"]
    yield "battle_script-edits", [py, "tools/formats/battle_script/selftest.py", "errors"]
    yield "battle_script-longer", [py, "tools/formats/battle_script/selftest.py", "longer"]
    yield "battle_script-docs", [py, "tools/formats/battle_script/cli.py", "docs", "--check"]
    yield "build", [py, "tools/build.py", "--build-dir", build, "--strict-assets"]
    yield "packing", [py, "tools/formats/packing.py", "verify", "--jobs", "2"]
    yield "packing_lzss", [py, "tools/formats/packing_lzss.py", "verify"]
    yield "packed", [py, "tools/formats/packed/cli.py", "verify", "--build-dir", build + "-packed"]
    yield "packed-mod", [py, "tools/formats/packed/packedtest.py", "mod", "--build-dir", build + "-packed-mod"]
    yield "map", [py, "tools/formats/map/cli.py", "verify", "--build-dir", build + "-map"]
    yield "map-errors", [py, "tools/formats/map/maptest.py", "errors", "--build-dir", build + "-map-errors"]
    yield "map-mod", [py, "tools/formats/map/maptest.py", "mod", "--build-dir", build + "-map-mod"]
    for name in test_classes():
        yield "unit-" + name.split(".tests.")[-1], [py, "-m", "unittest", name]


# These read or copy assets/, which the build writes in a fresh clone or after a codec changed: they wait for its end.
AFTER_BUILD = {"sound-edits", "packed-mod", "map-mod"}


def test_classes():
    """{test class: number of its tests} of the toolkit's package, as unittest itself finds them."""
    sys.path.insert(0, str(ROOT / "tools"))
    import snesdis
    package = Path(snesdis.__path__[0])
    found, todo = {}, [unittest.defaultTestLoader.discover(str(package / "tests"), top_level_dir=str(package.parent))]
    while todo:
        t = todo.pop()
        if isinstance(t, unittest.TestSuite):
            todo.extend(t)
        else:
            c = type(t)
            if c.__module__.startswith("unittest."):
                raise SystemExit("check: a test file cannot be loaded: %s" % t)
            name = c.__module__ + "." + c.__qualname__
            found[name] = found.get(name, 0) + 1
    if not found:
        raise SystemExit("check: no unit test found under %s" % package)
    return dict(sorted(found.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--build-dir", default="build/default")
    ap.add_argument("--jobs", type=int, default=int(os.environ.get("CHECK_JOBS") or max(2, min(12, (os.cpu_count() or 4) - 2))),
                    help="parts at the same time (default: CHECK_JOBS, or up to 12, two processors less than there are)")
    a = ap.parse_args()
    logs = ROOT / a.build_dir / "check"
    logs.mkdir(parents=True, exist_ok=True)

    built = threading.Event()

    def run(part):
        name, cmd = part
        if name in AFTER_BUILD:
            built.wait()
        start = time.time()
        with open(logs / (name + ".log"), "w", encoding="utf-8") as f:
            code = subprocess.run(cmd, cwd=ROOT / "tools" if name.startswith("unit-") else ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
        if name == "build":
            built.set()
        return name, code, time.time() - start

    times_file = ROOT / "build" / "check-times.json"
    try:
        times = json.loads(times_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        times = {}
    todo = sorted(parts(a.build_dir), key=lambda part: (part[0] != "build", -times.get(part[0], 1e9)))
    start, failed, ran = time.time(), [], 0
    with ThreadPoolExecutor(a.jobs) as pool:
        for name, code, took in pool.map(run, todo):
            times[name] = round(took, 1)
            lines = (logs / (name + ".log")).read_text(encoding="utf-8", errors="replace").strip().splitlines()
            print(f"{'ok  ' if code == 0 else 'FAIL'} {name:44} {took:5.1f}s  {lines[-1][:120] if lines else ''}")
            if name.startswith("unit-"):
                ran += sum(int(m[1]) for m in (re.match(r"Ran (\d+) test", l) for l in lines) if m)
            if code:
                failed.append(name)
                print("     " + "\n     ".join(lines[-15:]))
    want = sum(test_classes().values())
    print(f"unit tests run: {ran} of {want}")
    if ran != want:
        failed.append("number of unit tests")
    times_file.write_text(json.dumps(times, indent=1), encoding="utf-8")
    print(f"check: {'FAILED: ' + ', '.join(failed) if failed else 'all passed'} ({time.time() - start:.1f}s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
