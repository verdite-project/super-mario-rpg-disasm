"""Compare the unpacker of packing.py with the game's own, in the emulator, on both processors.

    python tools/formats/packing_emu.py play [--inputs inputs/power_on.inp] [--rom ROM] [--list]
        play a ROM; each time a processor has unpacked a block, look at the bytes it wrote
    python tools/formats/packing_emu.py all
        every block, once by the main processor into work RAM and once by the SA-1 into save RAM: a copy of the ROM in which both processors jump
        to a loop over all of them, put over the code of bank C4; the unpacker and the blocks are the original's
    python tools/formats/packing_emu.py maps [--list]
        load the 512 maps one after the other: a copy of the ROM in which the loader of a map, when it is done, begins again with the next number
"""
import argparse
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [_ROOT, os.path.join(_ROOT, "tools"), HERE]

from snesdis import profile             # noqa: E402
from snesdis.c816 import fa, to_off     # noqa: E402
import packed_list                      # noqa: E402
import packing                          # noqa: E402

ROOT = profile.current().root
BY_NUMBER, START, END = 0xC0F782, 0xC0F7AD, 0xC0FBCA    # the entry by number, the place both entries share, `plb : rts` behind the last command
RESET, SA1_RESET, LOOP = 0xC07F90, 0xC07FA0, 0xC40000
SAVE_RAM = 0x8000                                       # what is larger than this cannot be unpacked by the SA-1 without writing over itself
TARGET = {"main": 0x7F0000, "sa1": 0x400000}

# processor, block, number (or $FFFF) and first bank, destination, bytes written; then the bytes
LUA = """
local out = assert(io.open(OUT_PATH, "wb"))
local cpus = {{emu.cpuType.snes, emu.memType.snesWorkRam, emu.memType.snesMemory}, {emu.cpuType.sa1, emu.memType.sa1InternalRam, emu.memType.sa1Memory}}
for which, c in ipairs(cpus) do
  local cpu, cells, space = c[1], c[2], c[3]
  local function word(a) return emu.read(a, cells) | emu.read(a + 1, cells) << 8 end
  local block, dest, number
  emu.addMemoryCallback(function() number = word(0x20) | emu.read(0x22, cells) << 16 end, emu.callbackType.exec, BY_NUMBER, BY_NUMBER, cpu, space)
  emu.addMemoryCallback(function()
    block = word(0x20) | emu.read(0x22, cells) << 16
    dest = word(0x23) | emu.read(0x25, cells) << 16
  end, emu.callbackType.exec, START, START, cpu, space)
  emu.addMemoryCallback(function()
    if not block then return end
    local size = (word(0x23) - dest) & 0xFFFF
    local mem, base, mask = emu.memType.snesWorkRam, dest & 0x1FFFF, 0x1FFFF
    if dest >> 16 < 0x7E then mem, base, mask = emu.memType.snesSaveRam, dest & 0x3FFFFF, SAVE_RAM - 1 end
    local t = {}
    for i = 0, size - 1 do t[#t + 1] = string.char(emu.read((base + i) & mask, mem)) end
    out:write(string.pack("<I4I4I4I4I4", which, block, number or 0xFFFF, dest, size), table.concat(t))
    block, number = nil, nil
  end, emu.callbackType.exec, END, END, cpu, space)
end
emu.addEventCallback(function() out:close() end, emu.eventType.scriptEnded)
"""


def loop_program(addresses, target, at, done):
    """Unpack one block after the other through Packing_Unpack; then set the byte `done` and wait. The code stands at C4:at."""
    code = bytearray(b"\xC2\x30\xA9\xF0\x07\x1B\xA9\x00\x00\x5B\x64\x50")       # rep #$30 ; stack at $07F0, direct page at 0 ; stz $50
    top = len(code)
    code += b"\xA6\x50\xE2\x20"                                         # ldx $50 ; sep #$20
    table = []
    for n in range(3):
        code += b"\xBF"                                                 # lda table+n,x ; sta $20+n
        table.append((len(code), n))
        code += b"\0\0\0\x85" + bytes([0x20 + n])
    code += b"\xA2" + (target & 0xFFFF).to_bytes(2, "little") + b"\x86\x23\xA9" + bytes([target >> 16]) + b"\x85\x25"    # ldx #target ; stx $23 ; lda #bank ; sta $25
    code += b"\xA9\x02\x85\x40\x22\x00\x00\xC0\xC2\x30"                 # lda #2 ; sta $40 ; jsl C0:0000 ; rep #$30
    code += b"\xA5\x50\x18\x69\x03\x00\x85\x50\xC9" + (3 * len(addresses)).to_bytes(2, "little") + b"\xB0\x03\x4C"       # next ; bcs +3 ; jmp top
    code += (at + top).to_bytes(2, "little")
    code += b"\xE2\x20\xA9\x01\x8D" + done.to_bytes(2, "little") + b"\x80\xFE"      # sep #$20 ; lda #1 ; sta done ; bra *
    for where, n in table:
        code[where:where + 3] = (LOOP + at + len(code) + n).to_bytes(3, "little")
    return bytes(code) + b"".join(a.to_bytes(3, "little") for a in addresses)


def loop_rom(rom, blocks):
    """The main processor starts the SA-1 and lets it write into save RAM; then both run their loop. $3700 and $3701 of the shared RAM say when they are done."""
    out = bytearray(rom)
    head = bytearray(b"\x78\x18\xFB\xE2\x20\xA9\x80\x8D\x26\x22\xA9\x00\x8D\x24\x22\x9C\x28\x22\xA9\xFF\x8D\x29\x22")  # sei ; clc ; xce ; $2226, $2224, $2228, $2229
    head += b"\xA9\xA0\x8D\x03\x22\xA9\xFF\x8D\x04\x22\x9C\x00\x37\x9C\x01\x37\x9C\x00\x22"      # reset vector of the SA-1 at 00:FFA0, start it
    sa1 = b"\x78\x18\xFB\xE2\x20\xA9\x80\x8D\x27\x22\xA9\xFF\x8D\x2A\x22\x9C\x25\x22"             # $2227, $222A, $2225
    main = head + loop_program([b.address for b in blocks], TARGET["main"], len(head), 0x3700)
    second = (len(main) + 0xFF) & ~0xFF
    small = [b.address for b in blocks if len(packing.unpack(rom, b.off)[0]) <= SAVE_RAM]
    sa1 = sa1 + loop_program(small, TARGET["sa1"], second + len(sa1), 0x3701)
    out[to_off(LOOP):to_off(LOOP) + len(main)] = main
    out[to_off(LOOP) + second:to_off(LOOP) + second + len(sa1)] = sa1
    out[to_off(RESET):to_off(RESET) + 4] = b"\x5C" + LOOP.to_bytes(3, "little")
    out[to_off(SA1_RESET):to_off(SA1_RESET) + 4] = b"\x5C" + (LOOP + second).to_bytes(3, "little")
    return bytes(out), {"main": {b.address for b in blocks}, "sa1": set(small)}


MAP_LOAD, MAP_LOADED, UNREAD, MAPS = 0xC002FE, 0xC00343, 0xC0FC00, 512       # where a map is loaded from, the `brl` behind it, bytes that nothing reads
STUCK = 900         # frames without a new map


def maps_rom(rom, first, count):
    """I-RAM $3030 is the number of the map, $3702 counts. Behind the last map $3700 and $3701 are set and the main processor waits."""
    code = b"\xC2\x20\xAD\x02\x37\xC9" + count.to_bytes(2, "little") + b"\xF0\x0F\xEE\x02\x37\x18\x69" + first.to_bytes(2, "little")  # rep #$20 ; lda ; cmp #count ; beq ; inc
    code += b"\x8D\x30\x30\xE2\x20\x4C" + (MAP_LOAD & 0xFFFF).to_bytes(2, "little")
    code += b"\xE2\x20\xA9\x01\x8D\x00\x37\x8D\x01\x37\x80\xFE"
    out = bytearray(rom)
    out[to_off(UNREAD):to_off(UNREAD) + len(code)] = code
    out[to_off(MAP_LOADED):to_off(MAP_LOADED) + 3] = b"\x4C" + (UNREAD & 0xFFFF).to_bytes(2, "little")
    return bytes(out)


def move_hooks(labels, rom):
    """The three places of the unpacker in a build in which the code moved: two from its file of labels, the end from the jump table."""
    global BY_NUMBER, START, END
    with open(labels, encoding="utf-8") as f:
        at = {t[2]: int(t[1], 16) for t in map(str.split, f) if len(t) == 3 and t[0] == "al"}
    BY_NUMBER, START = at[".Packing_UnpackNumber"], at[".Packing_Unpack"] + 1
    jump = to_off(START + 0x1B)                                         # jmp (Packing_Commands,x)
    if rom[jump] != 0x7C:
        raise SystemExit("packing_emu: no jump at %s" % fa(START + 0x1B))
    table = to_off((START & 0xFF0000) | int.from_bytes(rom[jump + 1:jump + 3], "little"))
    END = (START & 0xFF0000) | int.from_bytes(rom[table + 30:table + 32], "little")


def run(rom, home, inputs, frames, until=False):
    """The blocks that were unpacked, the frames, and with `until` how many maps were loaded when the run ended."""
    from snesdis.emu import inputs as inp, mesen
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(home)
    path = os.path.join(home, "blocks.bin").replace("\\", "/")
    m = mesen.Mesen(home)
    m.load(rom)
    head = "OUT_PATH = %r\nBY_NUMBER, START, END, SAVE_RAM = %d, %d, %d, %d\n" % (path, BY_NUMBER, START, END, SAVE_RAM)
    sid = m.load_script("unpacked", head + LUA)
    at = [0, 0]                             # how many maps were begun, and the frame of the last one
    if inputs:
        source = inp.InputSource.from_file(inputs)
        frames = frames or source.total_frames()
        ctx = type("Ctx", (), {})()
        ctx.m, ctx.frame, ctx.rom = m, 0, rom

        def on_frame(m, frame):
            ctx.frame = frame
            m.set_input(inp.mask_to_names(source.next(ctx)[0] or 0))
            if not until:
                return False
            shared = m.view(27)
            count = shared[0x702] | shared[0x703] << 8
            if count == at[0] + 1:                  # a map that does not load may leave anything in RAM
                at[:] = count, frame
            return count == at[0] and bool(shared[0x700] and shared[0x701]) or (at[0] and frame > at[1] + STUCK)
        on_frame(m, 0)
    else:
        def on_frame(m, frame):
            shared = m.view(27)
            return bool(shared[0x700] and shared[0x701])
    n = m.run(on_frame, frames, timeout=900)
    shared = m.view(27)
    loaded = at[0] if until and not (shared[0x700] == shared[0x701] == 1) else None
    log = m.script_log(sid)
    m.remove_script(sid)
    m.close()
    faults = [line for line in log.splitlines() if line.strip() and not line.startswith(("Loading script", "Registered", "Script loaded"))]
    if faults:
        print("\n".join(faults[:20]))
    with open(path, "rb") as f:
        return f.read(), n, loaded


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("play", "all", "maps"))
    ap.add_argument("--inputs", default="inputs/power_on.inp")
    ap.add_argument("--rom", help="play: another ROM, for example a changed one")
    ap.add_argument("--labels", help="play: the file of labels of that ROM, when its data moved (NAME.labels in the build directory)")
    ap.add_argument("--frames", type=int, default=0)
    ap.add_argument("--out", default="build/emu/packing")
    ap.add_argument("--list", action="store_true", help="print each block the game unpacked, in order")
    args = ap.parse_args(argv)
    home = os.path.join(ROOT, args.out, args.mode)
    rom = profile.current().read_rom()
    if args.mode == "all":
        changed, wanted = loop_rom(rom, packed_list.blocks(rom))
        os.makedirs(home + "-rom", exist_ok=True)
        path = os.path.join(home + "-rom", "loop.sfc")
        with open(path, "wb") as f:
            f.write(changed)
        data, frames, _n = run(path, home, None, args.frames or 60000)
    elif args.mode == "maps":
        os.makedirs(home + "-rom", exist_ok=True)
        wanted, each, data, frames, stuck = None, MAPS // packing.JOBS, b"", 0, []
        with ProcessPoolExecutor(packing.JOBS, max_tasks_per_child=1) as pool:
            def start(first, end):
                path = os.path.join(home + "-rom", "maps%03d.sfc" % first)
                with open(path, "wb") as f:
                    f.write(maps_rom(rom, first, end - first))
                return first, end, pool.submit(run, path, home + "%03d" % first, os.path.join(ROOT, args.inputs), 60000, True)
            todo = [start(k * each, (k + 1) * each if k < packing.JOBS - 1 else MAPS) for k in range(packing.JOBS)]
            while todo:
                first, end, part = todo.pop(0)
                got, n, loaded = part.result()
                data, frames = data + got, frames + n
                if loaded is not None:              # the map with the number first + loaded - 1 was begun and not finished
                    stuck.append(first + loaded - 1)
                    if first + loaded < end:
                        todo.append(start(first + loaded, end))
        print("maps %s: the loader did not come to its end" % (", ".join(map(str, sorted(stuck))) or "-"))
    else:
        path, wanted = args.rom or profile.current().rom_path, None
        with open(path, "rb") as f:
            rom = f.read()
        if args.labels:
            packed_list.move_tables(args.labels)
            move_hooks(args.labels, rom)
        data, frames, _n = run(path, home, os.path.join(ROOT, args.inputs), args.frames)
    known, contents = {b.address: b for b in packed_list.blocks(rom)}, {}
    seen, bad, calls, p = {"main": set(), "sa1": set()}, 0, {"main": 0, "sa1": 0}, 0
    while p < len(data):
        which, address, number, dest, size = (int.from_bytes(data[p + k:p + k + 4], "little") for k in range(0, 20, 4))
        got = data[p + 20:p + 20 + size]
        p += 20 + size
        cpu = "main" if which == 1 else "sa1"
        calls[cpu] += 1
        seen[cpu].add(address)
        block = known.get(address)
        if block and address not in contents:
            contents[address] = packing.unpack(rom, to_off(address))[0]
        good = block is not None and got == contents[address]
        if number != 0xFFFF:                    # the number must lead to this block in the Python code as well
            good = good and packed_list.numbered(number >> 16, number & 0xFFFF, rom).address == address
        bad += not good
        if args.list or not good:
            print("%s %-4s %s %s to %02X:%04X, %d bytes%s" % ("ok  " if good else "BAD ", cpu, fa(address), block.name if block else "-", dest >> 16, dest & 0xFFFF, size,
                                                              "" if number == 0xFFFF else ", number $%X from bank $%02X" % (number & 0xFFFF, number >> 16)))
    print("packing_emu %s: %d frames; main processor %d calls, %d blocks; SA-1 %d calls, %d blocks; %d of %d blocks in all; %d call(s) that left other bytes in RAM than "
          "packing.py gives" % (args.mode, frames, calls["main"], len(seen["main"]), calls["sa1"], len(seen["sa1"]), len(seen["main"] | seen["sa1"]), len(known), bad))
    if args.mode == "maps":
        listed = packed_list.map_blocks(rom)
        here = {a for a in seen["sa1"]}
        print("the records of the maps name %d blocks: %d of them were unpacked, %d not; %d others were" % (len(listed), len(listed & here), len(listed - here), len(here - listed)))
        for a in sorted((listed ^ here)):
            print("   %s %s %s" % (known[a].name, fa(a), "named, not unpacked" if a in listed else "unpacked, not named"))
        bad += len(here - listed)
    return 0 if sum(calls.values()) and not bad and (wanted is None or seen == wanted) else 1


if __name__ == "__main__":
    sys.exit(main())
