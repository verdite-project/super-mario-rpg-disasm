"""proof.py -- choose the jobs of proof.txt: together they run every byte of code that all the lists run, in as few frames as were found.

    python tools/emu/joblists/proof.py record --states build/states [--workers 4]        25 minutes with 6 workers
    python tools/emu/joblists/proof.py choose [--seconds 60]

`record` plays every job of the lists but `story` on the original, with the plug-in, without a picture, and keeps in build/proof/ which bytes of the ROM ran as code. A job that is there
and has not changed is not played again. `choose` takes the jobs that alone run some byte, then the one with the most new bytes for a frame, again and again, and leaves out
what the others do together; it repeats that with other weights and keeps the shortest set. It writes proof.txt beside this file, in the form of a sample:

    python tools/emu/movedcheck.py build/x --list tools/emu/joblists/proof.txt --layout pad=pad=16,data=16 --layout even=shuffle=1,keep=2

The log of the code does not say with which widths of the registers a byte ran, nor on which processor: another width of the same instruction is not looked for.
FAULTS are jobs in which the original itself runs data as code (battles 158, 154, 0 and others with a choice that a script takes away: docs/battle.md) or plays code as a song (`event_C04`, `song8_back`
without a song before it): no proof can be made with them, and what only they run is not asked for.
"""
import argparse
import glob
import hashlib
import heapq
import json
import multiprocessing as mp
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
OUT = os.path.join(ROOT, "build", "proof")
FAULTS = {"groups_a group_154", "groups_e group_158", "events_e event_C04", "events_f event_088", "events_f event_096"}
SIZE = 0x400000


def all_jobs():
    """{"LIST ID": job}"""
    out = {}
    for path in sorted(glob.glob(os.path.join(HERE, "*.jsonl"))):
        name = os.path.basename(path)[:-6]
        if name != "story":
            with open(path, encoding="utf-8") as f:
                out.update(("%s %s" % (name, j["id"]), j) for j in map(json.loads, filter(str.strip, f)))
    return out


def file_of(key, job):
    return os.path.join(OUT, "%s.%s.npz" % (key.replace(" ", "."), hashlib.sha1(json.dumps(job, sort_keys=True).encode()).hexdigest()[:10]))


def play(queue, done, states, number):
    from snesdis.emu import jobs, mesen
    rom = os.path.join(ROOT, "baserom.sfc")
    m = mesen.Mesen(os.path.join(OUT, "home%d" % number))
    while True:
        item = queue.get()
        if item is None:
            break
        key, job = item
        try:
            jobs.use_rom(rom)
            m.set_port2(job.get("port2", "none"))
            m.load(rom)
            if job.get("state"):
                m.reset_cdl()
            for port in (0, 1):
                m.set_input([], port=port)
            jobs.run_job(m, dict(job, state=os.path.join(states, "base", os.path.basename(job["state"]))) if job.get("state") else job, timeout=3600)
            ran = np.frombuffer(m.cdl(), dtype=np.uint8)[:SIZE] & 1
            path = file_of(key, job)
            np.savez_compressed(path + ".tmp.npz", at=np.flatnonzero(ran).astype(np.uint32))
            os.replace(path + ".tmp.npz", path)
            done.put((key, None))
        except Exception as e:          # the emulator goes on with the next job
            done.put((key, repr(e)))
    m.close()


def record(a):
    from snesdis import cli             # noqa: F401
    os.makedirs(OUT, exist_ok=True)
    todo = [(k, j) for k, j in all_jobs().items() if not os.path.exists(file_of(k, j))]
    todo.sort(key=lambda t: -t[1]["frames"])
    print("%d job(s) to play, %d frames" % (len(todo), sum(j["frames"] for _k, j in todo)), flush=True)
    queue, done = mp.Queue(), mp.Queue()
    ps = [mp.Process(target=play, args=(queue, done, os.path.abspath(a.states), n)) for n in range(a.workers)]
    for t in todo:
        queue.put(t)
    for p in ps:
        queue.put(None)
        p.start()
    bad = 0
    for _ in todo:
        key, error = done.get()
        if error:
            bad += 1
            print("%s: %s" % (key, error), flush=True)
    for p in ps:
        p.join()
    return int(bool(bad))


def one_set(ran, frames, only, size, power, base, factor):
    """-> the jobs of one try"""
    have, chosen = np.zeros(size, bool), []
    for i in only:
        have[ran[i]] = True
        chosen.append(i)
    heap = [(-1e9, i) for i in range(len(ran)) if i not in only]
    heapq.heapify(heap)
    while not have.all():
        _, i = heapq.heappop(heap)
        gain = int((~have[ran[i]]).sum())
        if not gain:
            continue
        score = -(gain ** power) / (frames[i] + base) * factor[i]
        if heap and score > heap[0][0]:         # a gain only gets smaller, so what is on top with its gain of now is the best
            heapq.heappush(heap, (score, i))
            continue
        chosen.append(i)
        have[ran[i]] = True
    count = np.zeros(size, int)
    for i in chosen:
        count[ran[i]] += 1
    for i in sorted(chosen, key=lambda i: -frames[i]):
        if (count[ran[i]] > 1).all():
            count[ran[i]] -= 1
            chosen.remove(i)
    return chosen


def choose(a):
    jobs = all_jobs()
    lacking = [k for k, j in jobs.items() if not os.path.exists(file_of(k, j))]
    if lacking:
        raise SystemExit("%d job(s) not recorded yet, among them %s: proof.py record" % (len(lacking), lacking[0]))
    keys, ran, lost, some = [], [], np.zeros(SIZE, bool), np.zeros(SIZE, bool)
    for k, j in jobs.items():
        with np.load(file_of(k, j)) as z:
            if k in FAULTS:
                lost[z["at"]] = True
            else:
                keys.append(k)
                ran.append(z["at"])
                some[z["at"]] = True
    at = np.flatnonzero(some)
    index = np.zeros(SIZE, int)
    index[at] = np.arange(len(at))
    ran = [index[r] for r in ran]
    frames = np.array([jobs[k]["frames"] for k in keys])
    count = np.zeros(len(at), int)
    for r in ran:
        count[r] += 1
    only = {i for i, r in enumerate(ran) if (count[r] == 1).any()}
    print("%d jobs run %d bytes of code; %d jobs, %d frames, are the only ones for some byte; %d byte(s) are run by the jobs with a fault alone"
          % (len(keys), len(at), len(only), frames[list(only)].sum(), (lost & ~some).sum()))
    rng, best, end, first = np.random.default_rng(1), None, time.time() + a.seconds, True
    while first or time.time() < end:
        got = one_set(ran, frames, only, len(at), rng.choice([0.5, 0.75, 1.0]), rng.choice([0, 50, 100]), np.exp(rng.normal(0, 0 if first else 0.2, len(keys))))
        first = False
        if best is None or frames[got].sum() < frames[best].sum():
            best = got
    alone = [int((count[r] == 1).sum()) for r in ran]
    lines = ["%s.jsonl %s  # %s" % (*keys[i].split(" "), "%d bytes of code that no other job runs" % alone[i] if alone[i] else "in place of several") for i in sorted(best, key=lambda i: keys[i])]
    with open(os.path.join(HERE, "proof.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# The jobs that together run every byte of code that all the lists run, chosen by proof.py: %d jobs, %d frames per ROM, %d bytes.\n" % (len(best), frames[best].sum(), len(at)))
        f.write("\n".join(lines) + "\n")
    print("proof.txt: %d jobs, %d frames" % (len(best), frames[best].sum()))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("record")
    p.add_argument("--states", required=True, help="folder with base/, the start states of the original (mkstate.py --states)")
    p.add_argument("--workers", type=int, default=4)
    sub.add_parser("choose").add_argument("--seconds", type=int, default=60)
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    return record(a) if a.cmd == "record" else choose(a)


if __name__ == "__main__":
    sys.exit(main())
