"""When the parts of one frame of the field run, on both processors, in lines of the picture (docs/engine.md).

    python tools/game/frametime.py [--maps 010,098,155] [--frames 200] [--rom ROM]

Plays maps from the state `party` (python tools/emu/mkstate.py --states build/states/base) and notes the line at which each part begins. A frame begins at line 225, where the picture has been drawn
and the main processor may send; a frame of the television has 262 lines. Prints the median and the largest number of lines behind that begin.
"""
import argparse
import collections
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import objectcheck as O                 # noqa: E402

FIRST, LINES = 225, 262
# processor, address, what begins there
PARTS = (("main", 0x7FF7A5, "waits for the end of the picture"), ("main", 0xC06C60, "Oam_Send: sprites"), ("main", 0xC08703, "Actor_SendPictures"), ("main", 0xC06A56, "Pad_Read"),
         ("main", 0xC005CD, "Field_RunFrame"), ("sa1", 0xC0826F, "command $10: what the hero touches"), ("main", 0xC02495, "moving tiles"), ("main", 0xC02625, "moving colours"),
         ("main", 0xC03C47, "Event_RunPlaces: scripts of the events"), ("main", 0x7FF760, "waits for the SA-1"), ("sa1", 0xC082A0, "command $11"), ("sa1", 0xC00D68, "Actor_MoveAll"),
         ("sa1", 0xC01017, "Actor_FindWays: scripts of the objects, ways, ground"), ("main", 0xC05CC2, "Text_RunFrame"), ("main", 0xC03408, "C0:3408: a colour over the picture (command tint)"),
         ("main", 0x7FF766, "waits for sa1Halfway, reads cells"), ("sa1", 0xC94000, "scrolling (C9:4000)"), ("sa1", 0xC01306, "Actor_AnimateAll"), ("main", 0xC963E6, "C9:63E6: edges of the layers"),
         ("main", 0xC952B9, "C9:52B9: changes of the map"), ("main", 0xC95815, "C9:5815: blocks that are struck"), ("main", 0xC03947, "C0:3947: light and dark"),
         ("sa1", 0xC0B436, "Actor_DrawMasks"), ("sa1", 0xC013B3, "Actor_LoadAndDrawAll: pictures and sprites"), ("sa1", 0xC088A4, "Actor_DrawShadows"), ("sa1", 0xC06DA1, "Oam_MakeList"),
         ("sa1", 0xC08169, "the SA-1 waits again"), ("main", 0xC0F421, "FieldSound_RunTask"))

LUA = """
local out = assert(io.open("%s", "w"))
local map, most, iram, clock = %d, %d, emu.memType.sa1InternalRam, 0
local function note(number, kind)
  return function()
    if clock > 60 and clock <= 60 + most then
      local s = emu.getState()
      out:write(string.format("%%d %%d %%d %%d\\n", clock, number, s["ppu.frameCount"], s["ppu.scanline"]))
    end
  end
end
%s
emu.addEventCallback(function()
  local lit = emu.read(0x180, iram) == 1 and (emu.read(0x30, iram) | (emu.read(0x31, iram) & 1) << 8) == map
  clock = lit and clock + 1 or 0
  if clock == 60 + most then out:flush() end
end, emu.eventType.endFrame)
"""


def hooks():
    text = []
    for n, (cpu, address, _what) in enumerate(PARTS):
        where = "emu.cpuType.sa1, emu.memType.sa1Memory" if cpu == "sa1" else "emu.cpuType.snes, emu.memType.snesMemory"
        text.append("emu.addMemoryCallback(note(%d), emu.callbackType.exec, %d, %d, %s)" % (n, address, address, where))
    return "\n".join(text)


def play(m, job, path, frames):
    from snesdis.emu import jobs
    script = m.load_script("time", LUA % (path.replace("\\", "/"), int(job["action"]["warp"], 16), frames, hooks()))
    got = jobs.run_job(m, job, timeout=200)
    said = [t for t in m.script_log(script).split("\n") if "rror" in t]
    if said or got.get("fired") is None:
        raise SystemExit("%s: %s" % (job["id"], said or "the action did not start"))


def table(path):
    """Rows of frames: every pass of the main loop begins with the wait for the end of the picture"""
    begin, passes, now = None, [], None
    with open(path, encoding="ascii") as f:
        rows = [tuple(map(int, t.split())) for t in f]
    base = PARTS[0][1]
    for _clock, n, frame, line in rows:
        at = (frame - (line >= FIRST)) * LINES + line           # the emulator counts the frames at line 225
        if PARTS[n][1] == base:
            begin = at
            now = {}
            passes.append((begin, now))
        if now is not None and n not in now:
            now[n] = at
    out = collections.defaultdict(list)
    for (start, got), (after, _next) in zip(passes, passes[1:]):
        first = start - start % LINES + FIRST
        for n, at in got.items():
            out[n].append(at - first)
        out["frames"].append(round((after - start) / LINES))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--maps", default="010")
    ap.add_argument("--frames", type=int, default=200)
    ap.add_argument("--rom", default=os.path.join(O.ROOT, "baserom.sfc"))
    ap.add_argument("--states", default="build/states/base")
    a = ap.parse_args()
    from snesdis.emu import jobs, mesen
    folder = os.path.join(O.ROOT, "build", "frametime")
    os.makedirs(folder, exist_ok=True)
    maps = a.maps.split(",")
    if len(maps) > 1:                                       # one emulator for each process
        import subprocess
        return max(subprocess.run([sys.executable, __file__, "--maps", m, "--frames", str(a.frames), "--rom", a.rom, "--states", a.states], check=False).returncode for m in maps)
    job = O.job_list(maps[0], [0, 1, 2], False, a.states)[0]
    job["frames"] = 260 + a.frames
    path = os.path.join(folder, maps[0] + ".txt")
    jobs.use_rom(a.rom)
    m = mesen.Mesen(os.path.join(folder, "home"))
    try:
        m.load(a.rom)
        play(m, job, path, a.frames)
    finally:
        m.close()
    out = table(path)
    print("map %s: %d passes of the main loop; frames for one: %s" % (maps[0], len(out["frames"]), ", ".join("%d: %d" % q for q in sorted(collections.Counter(out["frames"]).items()))))
    rows = sorted((statistics.median(v), n) for n, v in out.items() if n != "frames")
    for middle, n in rows:
        print("  %4d  (up to %4d)  %-4s  %s" % (middle, max(out[n]), *(PARTS[n][0], PARTS[n][2])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
