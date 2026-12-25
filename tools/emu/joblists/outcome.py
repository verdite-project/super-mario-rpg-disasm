"""outcome.py -- what the jobs of these lists did, from the results of jobcmp.py.

    python tools/emu/joblists/outcome.py OUT...                  numbers, and every job that did not do what it says
    python tools/emu/joblists/outcome.py OUT... --events [FILE]  every event of the event jobs: how many frames it took, or that it was cut off, on which map
    python tools/emu/joblists/outcome.py OUT... --maps [FILE]    every map job: when the player had control, which maps came
    python tools/emu/joblists/outcome.py OUT... --lengths        writes lengths.json here: the frames each battle and event job needs, for make.py

OUT is a folder of `jobcmp.py run`, or a folder with such folders in it.
"""
import argparse
import collections
import glob
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LENGTHS = os.path.join(HERE, "lengths.json")


def results(folders):
    out = {}
    for d in folders:
        for f in sorted(glob.glob(os.path.join(d, "**", "results_*.jsonl"), recursive=True)):
            with open(f, encoding="utf-8") as s:
                for line in s:
                    r = json.loads(line)
                    if "a" in r:
                        out[r["id"]] = r["a"]
                    else:
                        out.setdefault(r["id"], {"id": r["id"], "unmet": [r.get("error", "no result")]})
    return out


def show(lines, path):
    if path == "-":
        print("\n".join(lines))
    else:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", nargs="+")
    ap.add_argument("--events", nargs="?", const="-", metavar="FILE")
    ap.add_argument("--maps", nargs="?", const="-", metavar="FILE")
    ap.add_argument("--lengths", action="store_true")
    a = ap.parse_args()
    res = results(a.out)
    kinds = collections.defaultdict(lambda: [0, 0])
    for i, r in res.items():
        kinds[i.split("_")[0]][0] += 1
        kinds[i.split("_")[0]][1] += not r.get("unmet") and not r.get("crash")
    for k, (n, good) in sorted(kinds.items()):
        print("%-8s %4d of %4d jobs did what they say" % (k, good, n))
    for i, r in sorted(res.items()):
        if r.get("unmet") or r.get("crash"):
            print("  %s: %s%s" % (i, "; ".join(r.get("unmet", ())), "  ran wild at " + r["crash"] if r.get("crash") else ""))
    done = {}
    for i, r in res.items():
        for d in r.get("done", ()):
            e, n = d.split(":")
            done[e] = (int(n), i)
    if done:
        ended = [n for n, _ in done.values() if n >= 0]
        print("events: %d played, %d ended by themselves (%d within 5 frames), %d cut off" % (len(done), len(ended), sum(n <= 5 for n in ended), len(done) - len(ended)))
    if a.events:
        show(["%s %-8s %s" % (e, "cut" if n < 0 else n, i) for e, (n, i) in sorted(done.items())], a.events)
    if a.maps:
        show(["%s ready in %d frames, maps %s" % (i, r["ready_frames"], " ".join(r["maps"][1:9])) for i, r in sorted(res.items()) if i.startswith(("map_", "still_"))], a.maps)
    if a.lengths:
        old = {}
        if os.path.exists(LENGTHS):
            with open(LENGTHS, encoding="utf-8") as f:
                old = json.load(f)
        old.update({i: r["busy"] for i, r in res.items() if i.startswith(("group_", "event_")) and "busy" in r})
        with open(LENGTHS, "w", encoding="utf-8", newline="\n") as f:
            json.dump(dict(sorted(old.items())), f, indent=0)
            f.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
