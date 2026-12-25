"""What the game orders from its sound code, and what the sound chip plays, from a run in the emulator without window or sound.

    python tools/formats/sound/portlog.py ROM INPUTS.inp [--frames N] [--notes [VOICE]] [--count] [--no-frames]
    python tools/formats/sound/portlog.py ROM INPUTS.inp --memory FRAME      compares the program in sound memory with the ROM

One line for each call of Sound_Command: frame, command, its three parameters, and the address behind the call. `--notes` adds a
line for each key-on: voice of the sound chip, slot of the sample, pitch register, volumes. `--count` prints sums only, and
which processor wrote to $2140-$2143 from which bank; `--no-frames` leaves the frames out.
"""
import argparse
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(os.path.dirname(HERE)), HERE):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile         # noqa: E402
import soundlayout as L             # noqa: E402

ROOT = profile.current().root
SET_BIT = 0x159F                    # the instruction of Track_Select (program/voice.s) that the program writes itself
COMMAND = 0xC40000                  # Sound_Command; soundCommand and its parameters lie at 7E:1D00

LUA = """
local out = assert(io.open("%s", "w"))
local frame, dsp, regs, writers = 0, 0, {}, {}
for i = 0, 127 do regs[i] = 0 end
local function ram(a) return emu.read(a, emu.memType.snesWorkRam) end
local function read(a) return emu.read(a, emu.memType.snesMemory) end
emu.addMemoryCallback(function()
  local p = emu.getState()["cpu.sp"]
  out:write(string.format("C %%d %%d %%d %%d %%d %%d\\n", frame, ram(0x1D00), ram(0x1D01), ram(0x1D02), ram(0x1D03),
    read(p + 1) | read(p + 2) << 8 | read(p + 3) << 16))
end, emu.callbackType.exec, %d, %d, emu.cpuType.snes)
if %d == 1 then for name, cpu in pairs({main = emu.cpuType.snes, sa1 = emu.cpuType.sa1}) do
  emu.addMemoryCallback(function(address)
    if (address & 0xFFFF) < 0x2140 or (address & 0xFFFF) > 0x2143 then return end
    local key = name == "main" and string.format("main %%02X", emu.getState()["cpu.k"]) or "sa1 --"
    writers[key] = (writers[key] or 0) + 1
  end, emu.callbackType.write, 0x002140, 0x3F2143, cpu)
end end
emu.addMemoryCallback(function(address, value)
  if address == 0xF2 then dsp = value & 0x7F return end
  if dsp > 127 then return end
  regs[dsp] = value
  if dsp ~= 0x4C or value == 0 then return end
  for v = 0, 7 do
    if value & (1 << v) ~= 0 then
      local r = v * 16
      out:write(string.format("K %%d %%d %%d %%d %%d %%d\\n", frame, v, regs[r + 4], regs[r + 2] | regs[r + 3] << 8, regs[r], regs[r + 1]))
    end
  end
end, emu.callbackType.write, 0xF2, 0xF3, emu.cpuType.spc, emu.memType.spcMemory)
emu.addEventCallback(function()
  frame = frame + 1
  if frame == %d then
    for k, n in pairs(writers) do out:write("W " .. k .. " " .. n .. "\\n") end
    out:write("F " .. frame .. "\\n")
  end
  if frame ~= %d then return end
  local t = {}
  for i = 0, 0xFFFF do t[#t + 1] = string.format("%%02X", emu.read(i, emu.memType.spcMemory)) end
  out:write("M " .. table.concat(t) .. "\\n")
end, emu.eventType.endFrame)
emu.addEventCallback(function() out:close() end, emu.eventType.scriptEnded)
"""


def record(rom, inputs, frames, log, home, memory=0, writers=False):
    """Plays the ROM and writes the log."""
    from snesdis.emu import inputs as inp
    from snesdis.emu import mesen
    src = inp.InputSource.from_file(inputs)
    frames = frames or src.total_frames()

    def pad():
        return inp.mask_to_names(src.next(None)[0] or 0)
    if os.path.isfile(log):
        os.remove(log)               # a script that does not start must not leave the log of the last run
    m = mesen.Mesen(home)
    m.load(os.path.abspath(rom))
    m.load_script("ports", LUA % (log.replace("\\", "/"), COMMAND, COMMAND, writers, frames - 5, memory))

    def on_frame(m_, _f):
        m_.set_input(pad())
        return False
    m.set_input(pad())
    m.run(on_frame, frames, timeout=600)
    m.close()


def commands():
    """{number: name} from the constants of the database, the one place that has them."""
    out = {}
    with open(os.path.join(ROOT, "db", "modules", "sound", "consts.txt"), encoding="utf-8") as f:
        for line in f:
            t = line.split()
            if len(t) >= 2 and t[0].startswith("SOUND_") and t[1].startswith("$"):
                out.setdefault(int(t[1][1:], 16), t[0])
    return out


def compare_memory(rom, dump):
    with open(rom, "rb") as f:
        f.seek(L.offset(L.PROGRAM))
        n = int.from_bytes(f.read(2), "little")
        data = f.read(n)
    other = [i for i, b in enumerate(data) if dump[L.PROGRAM_ORG + i] != b]
    wrong = [i for i in other if data[i] and L.PROGRAM_ORG + i != SET_BIT]
    print("sound memory $%04X-$%04X: %d of %d bytes as in the ROM, %d where the program has written into its own instructions, %d wrong"
          % (L.PROGRAM_ORG, L.PROGRAM_ORG + n - 1, n - len(other), n, len(other) - len(wrong), len(wrong)))
    return len(wrong)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom")
    ap.add_argument("inputs")
    ap.add_argument("--frames", type=int)
    ap.add_argument("--notes", nargs="?", const="all", metavar="VOICE")
    ap.add_argument("--count", action="store_true")
    ap.add_argument("--no-frames", action="store_true")
    ap.add_argument("--memory", type=int, default=0, metavar="FRAME")
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "emu", "portlog"))
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    log = os.path.join(out, "ports.txt")
    record(a.rom, a.inputs, max(a.frames or 0, a.memory + 1) if a.memory else a.frames, log, os.path.join(out, "home"), a.memory, a.count)
    names, count, dump = commands(), collections.Counter(), b""
    with open(log, encoding="utf-8") as f:
        for line in f:
            kind, *t = line.split()
            if kind == "M":
                dump = bytes.fromhex(t[0])
                continue
            if kind == "F":
                continue
            if kind == "W":
                count["writes to $2140-$2143 by the %s processor in bank %s" % (t[0], t[1])] += int(t[2])
                continue
            t = [int(x) for x in t]
            stamp = "" if a.no_frames else "%6d  " % t[0]
            if kind == "K":
                count["key-ons"] += 1
                if not a.count and a.notes in ("all", str(t[1])):
                    print("%s        voice %d  slot %d  pitch $%04X  volume $%02X $%02X" % (stamp, t[1], t[2], t[3], t[4], t[5]))
                continue
            what = names.get(t[1], "command $%02X" % t[1])
            count[what] += 1
            if not a.count:
                print("%s%s %d %d %d  from %02X:%04X" % (stamp, what, t[2], t[3], t[4], t[5] + 1 >> 16, t[5] + 1 & 0xFFFF))
    if a.count:
        for k, v in sorted(count.items()):
            print("%6d  %s" % (v, k))
    if a.memory:
        return int(not dump or bool(compare_memory(a.rom, dump)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
