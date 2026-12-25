"""Super Mario RPG for the emulator tools (docs/emulator-runs.md; game.toml [plugins] emulator).

**How an action is started** -- by the game's own interpreter of the event scripts (C0:3E93), at the first frame end where the player has control (`ready`). A short
script is written into work RAM that the game does not use (7E:1000) and the first of the seven script places (40:2F58) is set to it, as C0:B8E6 does it for an event with
a number. So members, things, shops, battles and the way to another map come about as in the game. Command FE ends the script.

Parts of an action; they are done in this order, each when the player has control again. All numbers in quotes are hexadecimal:

    {"poke": {"7FF8AF": "E703"}}     bytes in work RAM, I-RAM (003000-0037FF) or BW-RAM (400000-407FFF)
    {"party": [0, 1, 2, 3, 4]}       who is there (0 is the hero and always first), by command 36
    {"level": {"0": 20}}             a member's level (1-30): what the growing of the game gives, with the spells learnt, without the bonus (romdata.grown); "all" for the five
    {"spells": "all"}                every spell a member can learn; else {"0": "3F000000"}, the four bytes of the record
    {"wear": {"0": ["05", "41"]}}    command 54: a thing goes into the place for its kind (weapon, armor, accessory), the old one into the bag
    {"bag": ["60", "61"]}            command 50, each once; what does not fit is left out of the action: 30 things to wear, 29 to use, 15 of the story
    {"coins": 999}  {"frogs": 99}    the cells 7F:F8AF, 7F:F8B3
    {"flower": 99}                   the points for spells, now and at most (7F:F8B1, 7F:F8B2)
    {"flags": ["70442", "-70430"]}   a bit of the flags of the story: the cell 7040-709F (40:3040 and on) and the number of the bit
    {"script": "..."}                any commands (hexadecimal, without the end)
    {"warp": "010", "at": [10, 95]}  command 68 to a map, at a square; "z": height (0), "face": direction (7), "half": 1; "map event": false: without the event of the map.
                                     When nothing makes the picture light afterwards, command 70 does it
    {"battle": "1A", "ground": "02"} command 4A: a pack of formations (000-1FF) on a battlefield (00-3F)
    {"formation": "0FF", "ground": "02"}    any formation (000-1FF): a pack that has it, with the choice among its three set in 7E:004A; when no pack
                                     has it, pack 0, and in the first round the change to another formation that a script of a monster can order (C1:A0B9)
    {"shop": "01"}                   command 4C
    {"menu": 1}                      command 4F: a page of bank C3 (C3:00BD): 1 the menu of the X button, 4 saving
    {"world": "05"}                  command 4B: a point of the world map
    {"event": "0E17"}                the event with this number (000-FFF)

**Input profiles**: `walk`, `fight`, `keys` (the functions profile_...). They read the RAM and press buttons, nothing else.

**Requirements** beside the generic ones:

    {"map": "010"}                   the map is there with the picture on
    {"control": true}                the player had control after the action ("010": on this map)
    {"moved": 3}                     the hero walked that many squares, on one map
    {"formation": "0FF"}             the battle against this formation is on, with the monsters of the table in their places
    {"fight": true}                  any battle is on
    {"command": 3}                   members got the choice of a command so many times
    {"hurt": 1}                      the monsters lost that much life, together
    {"struck": 1}                    the members did
    {"won": true}                    all monsters were beaten and the player has control again
    {"member": 2}                    the member is there
    {"level": [2, 20]}               the record of the member has this level
    {"has": "60"}                    the thing is in one of the three bags
    {"flag": "70442"}                the flag is set ("-70442": it is clear)
    {"page": 3}                      a page of bank C3 is on (3 shop, 1 menu, 2 world map, 4 saving)
    {"event": "0E17"}                this event was run
    {"runs": true}                   the game did not start anew
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romdata

from snesdis.emu import mesen
from snesdis.emu.game import EmuGame, Requirement

MEM_BWRAM, MEM_IRAM = mesen.MEM_SRAM, 27                # memory types of the emulator's core
W, IRAM, BWRAM = 0x7E0000, 0x3000, 0x400000

# ---- work RAM
VECTOR = 0x09                                           # where the interrupt goes: it tells which part of the game runs
FIELD, MENU, BATTLE = 0xC00283, 0xC300DF, 0xC20656      # C0:010A, C3:0050, C2:8C88
PAGE = 0x58                                             # of bank C3
ROOM = 0x1000                                           # no instruction names 7E:0BA0-1CFF except the clearing at the start (C0:00C8), and it stayed zero in all runs
RECORDS, RECORD, HEROES = 0x1F800, 0x14, 5              # 7F:F800, what a save holds
COINS, FLOWER, FLOWERS, FROGS = 0x1F8AF, 0x1F8B1, 0x1F8B2, 0x1F8B3
WORN, THINGS, KEYS = (0x1F864, 30), (0x1F882, 30), (0x1F8A0, 15)
FIGHTERS, FOES, FIGHTER = (0xFA80, 0xFB00, 0xFB80), tuple(range(0xFC00, 0x10000, 0x80)), 0x80   # C2:0127, C2:012D
CHOICE, NEXT_FORMATION = 0x4A, 0x0B82                   # which of the three of a pack (C2:90E7); not 0: the battle goes on with the formation in 7E:FA0E (C2:8EA8)
TARGET = 0x0730                                         # the fighters aimed at (addresses of records, 0 ends them)
STATE, FORMATION = 0x0700, 0xFA0E                       # bit 0 over, 1 all monsters beaten, 12 a member chooses a command
# ---- I-RAM, seen by both processors
MAP, PARTY, MEMBERS = 0x3030, 0x3032, 0x3033
LEAVE, SCRIPTS_ON, SCRIPT_NOW, EVENT, WAY_OUT, MENU_ON, LIGHT = 0x3115, 0x316C, 0x316D, 0x316E, 0x3174, 0x3178, 0x3180
PAD_HAS, PAD_MAY = 0x3112, 0x3113
# ---- BW-RAM; the game looks at 40:2000-3FFF through 00:6000-7FFF
HERO, PLACE0, PLACE_SIZE, FLAGS = 0x402000, 0x402F58, 0x18, 0x403040
# ---- ROM
PACKS, GROUPS = 0xF9000A, 0xF9C000                      # the word with the address of the packs (4 bytes each); 26 bytes for the monsters of a formation
SCRIPT_BANKS = 0xDE0000                                 # and the next two

PARTS = ("poke", "party", "level", "spells", "wear", "bag", "coins", "frogs", "flower", "flags", "script",
         "warp", "at", "z", "face", "half", "map event", "battle", "formation", "ground", "shop", "menu", "world", "event")
SPELLS = {0: "3F000000", 1: "C00F0000", 2: "00F00000", 3: "00001F00", 4: "0000E007"}      # the numbers of FA:0020, six for the first three members and so on
FULL = {"party": [0, 4, 3, 2, 1], "level": {"all": 20}, "spells": "all", "coins": 999, "frogs": 99, "flower": 99}


class Memory(bytes):
    """The work RAM at a frame end, with what the two processors share: iram (2 KB, 00:3000) and bwram (32 KB, 40:0000)"""
    iram = bytes(0x800)
    bwram = bytes(0x8000)


def _both(wram):
    """The harness shows a game its work RAM only; here most of the state is in the memory of the second processor. The same bytes, and the two others with them."""
    def shown(m):
        w = Memory(wram(m))
        w.iram, w.bwram = bytes(m.view(MEM_IRAM)), bytes(m.view(MEM_BWRAM))
        return w
    shown.both = True
    return shown


if not hasattr(mesen.Mesen.wram, "both"):
    mesen.Mesen.wram = _both(mesen.Mesen.wram)


def get(w, a, n=1):
    """The number at an address as the script or the processor sees it"""
    if a >= W:
        return int.from_bytes(w[a - W:a - W + n], "little")
    if a >= BWRAM:
        return int.from_bytes(w.bwram[a - BWRAM:a - BWRAM + n], "little")
    if 0x3000 <= a < 0x3800:
        return int.from_bytes(w.iram[a - IRAM:a - IRAM + n], "little")
    raise ValueError("no RAM at %06X" % a)


def put(m, a, data):
    kind, a = (mesen.MEM_SNES, a) if a >= W else (MEM_BWRAM, a - BWRAM) if a >= BWRAM else (MEM_IRAM, a - IRAM)
    for i, v in enumerate(data):
        m.write(a + i, v, kind)


def le(v, n=2):
    return int(v).to_bytes(n, "little")


def bit(text):
    """'70442' -> (address, mask, set)"""
    a, n = int(text.lstrip("-")[:-1], 16), int(text[-1])
    if not 0x7040 <= a < 0x70A0 or n > 7:
        raise ValueError("no flag %r" % text)
    return FLAGS + a - 0x7040, 1 << n, not text.startswith("-")


def number(text, end):
    n = int(text, 16)
    if not 0 <= n < end:
        raise ValueError("%s is not below %X" % (text, end))
    return n


def plan(action):
    """The action as a list of stages: ("ram", [(address, bytes)]), ("script", bytes), ("party", numbers), ("level", number, level), ("spells",), ("formation", n)"""
    if not action or set(action) - set(PARTS):
        raise ValueError("unknown action %r" % (action,))
    out = []
    if "poke" in action:
        out.append(("ram", [(int(a, 16), bytes.fromhex(h)) for a, h in action["poke"].items()]))
    if "party" in action:
        p = [int(n) for n in action["party"]]
        if p[:1] != [0] or len(set(p)) != len(p) or not set(p) <= set(range(HEROES)):
            raise ValueError("no party %r" % (p,))
        out.append(("party", tuple(p)))
    levels = action.get("level", {})
    for n, v in (dict.fromkeys(range(HEROES), levels["all"]) if "all" in levels else levels).items():
        if not 0 <= int(n) < HEROES or not 1 <= int(v) <= 30:
            raise ValueError("no level %r" % (v,))
        out.append(("level", int(n), int(v)))
    spells = action.get("spells", {})
    cells = [(W + RECORDS + RECORD * int(n) + 0x10, bytes.fromhex(h)) for n, h in (SPELLS if spells == "all" else spells).items()]
    cells += [(W + a, le(action[k], n)) for k, a, n in (("coins", COINS, 2), ("frogs", FROGS, 2)) if k in action]
    if "flower" in action:
        cells.append((W + FLOWER, bytes((int(action["flower"]),) * 2)))
    if cells:
        out.append(("ram", cells))
    s = b"".join(b"\x50" + le(int(t, 16), 1) for t in action.get("bag", ()))
    for n, things in action.get("wear", {}).items():
        s += b"".join(b"\x54" + bytes((int(n), int(t, 16))) for t in things)
    if "flags" in action:
        out.append(("flags", [bit(f) for f in action["flags"]]))
    s += bytes.fromhex(action.get("script", ""))
    if s:
        out.append(("script", s))
    if "warp" in action:
        x, y = action["at"]
        n = number(action["warp"], 0x200) | (0x8000 if action.get("map event", True) else 0)
        if not 0 <= x < 0x80 or not 0 <= y < 0x80:
            raise ValueError("no square %r" % (action["at"],))
        out.append(("script", b"\x68" + le(n) + bytes((x, y | int(action.get("half", 0)) << 7, int(action.get("z", 0)) | int(action.get("face", 7)) << 5))))
        out.append(("light",))
    ground = number(action.get("ground", "02"), 0x40)
    if "battle" in action:
        out.append(("script", b"\x4A" + le(number(action["battle"], 0x200)) + bytes((ground,))))
    if "formation" in action:
        out.append(("formation", number(action["formation"], 0x200)))
        out.append(("ground", ground))
    if "shop" in action:
        out.append(("script", b"\x4C" + le(int(action["shop"], 16), 1)))
    if "menu" in action:
        out.append(("script", b"\x4F" + le(action["menu"], 1)))
    if "world" in action:
        out.append(("script", b"\x4B" + le(int(action["world"], 16)) + b"\x00"))
    if "event" in action:
        out.append(("event", number(action["event"], 0x1000)))
    return out


# ---- what the RAM says
def part(w):
    return int.from_bytes(w[VECTOR:VECTOR + 3], "little")


def members(w):
    return list(w.iram[MEMBERS - IRAM:MEMBERS - IRAM + min(5, w.iram[PARTY - IRAM])])


def hero(w):
    """x, y (16 to a pixel) and height"""
    return tuple(get(w, HERO + i, 2) for i in (0, 2, 4))


def fighting(w):
    return part(w) == BATTLE


def alive(w, places):
    """Addresses of the fighters that are there and not beaten"""
    return [a for a in places if not w[a] & 0xC0] if fighting(w) else []


def chooses(w):
    """A member has the choice of a command (C2:701 bit 4)"""
    return fighting(w) and bool(w[STATE + 1] & 0x10)


def life(w, a):
    return int.from_bytes(w[a + 0x11:a + 0x13], "little")


def bags(w):
    return [v for a, n in (WORN, THINGS, KEYS) for v in w[a:a + n] if v != 0xFF]


def still(w):
    """No event script of the first four places runs, nobody leaves the map, no menu opens"""
    return part(w) == FIELD and not w.iram[SCRIPTS_ON - IRAM] & 0x0F and not any(w.iram[a - IRAM] for a in (LEAVE, SCRIPT_NOW, WAY_OUT, MENU_ON))


# ---- input
def press(names, n=4, gap=12):
    from snesdis.emu.inputs import _press, parse_buttons
    return _press(parse_buttons(names), n, gap)


def walk_to(m, x, y, near=0x40, frames=400, buttons=""):
    """Straight on to a place (16 to a pixel), along the eight directions of the pad; ends there, at a wall, or when the player has no control"""
    from snesdis.emu.inputs import parse_buttons
    last, stuck = None, 0
    for _ in range(frames):
        w = m.wram()
        if not GAME.ready(w):
            return
        hx, hy, _ = here = hero(w)
        dx, dy = x - hx, y - hy
        names = []
        if abs(dx) >= near and abs(dx) * 4 > abs(dy):
            names.append("Right" if dx > 0 else "Left")
        if abs(dy) >= near and abs(dy) * 4 > abs(dx):
            names.append("Down" if dy > 0 else "Up")
        stuck = stuck + 1 if here == last else 0
        if not names or stuck > 25:
            return
        last = here
        yield parse_buttons("+".join(names + ([buttons] if buttons else [])))


def profile_walk(rng, ctx, opt):
    """opt["to"]: places [x, y] (hexadecimal in quotes, 16 to a pixel) one after the other; ["hold", buttons, frames]; ["press", buttons, pause]. What is said on the way is
    gone through with A, battles are fought. Then nothing."""
    from snesdis.emu.inputs import _hold, parse_buttons
    m = ctx.m
    for goal in opt["to"]:
        while not GAME.ready(m.wram()):
            yield from (fight(rng, m, {}) if fighting(m.wram()) else press("A"))
        if goal[0] == "press":
            for b in goal[1].split():
                yield from press(b, 4, int(goal[2]))
        elif goal[0] == "hold":
            yield from _hold(parse_buttons(goal[1]), int(goal[2]))
        else:
            yield from walk_to(m, int(goal[0], 16), int(goal[1], 16))
    while True:
        yield 0


def fight(rng, m, opt):
    """One step of a battle: a command when a member has the choice, else a press of A by chance (blows and blocks that are timed)"""
    from snesdis.emu.inputs import _hold
    if not chooses(m.wram()):
        yield from _hold(0, rng.randrange(1, 30))
        yield from press("A", 3, 5)
        return
    k = rng.random()
    if opt.get("aim"):
        yield from press("A", 4, 24)
        for b in ("Right", "Right", "Up", "Up", "Left", "Left", "Down", "Down"):
            w = m.wram()
            at = int.from_bytes(w[TARGET:TARGET + 2], "little")
            if at not in FOES or w[at + 1] == int(opt["aim"], 16):
                break
            yield from press(b, 4, 12)
        yield from press("A", 4, 8)
    elif opt.get("attack") or k < 0.55:
        yield from _twice("A")
    elif k < 0.8:
        yield from press("Y", 4, 24)
        for _ in range(rng.randrange(0, 4)):
            yield from press(rng.choice(("Down", "Up")), 4, 10)
        yield from _twice("Y" if rng.random() < 0.5 else "A")
    elif k < 0.92:
        yield from press("X", 4, 24)
        for _ in range(rng.randrange(0, 4)):
            yield from press(rng.choice(("Down", "Up")), 4, 10)
        yield from _twice("X" if rng.random() < 0.5 else "A")
    else:
        yield from _twice("B")
    yield from _hold(0, rng.randrange(20, 60))
    yield from press("A", 3, 5)


def _twice(b):
    yield from press(b, 4, 24)
    yield from press(b, 4, 8)


def profile_fight(rng, ctx, opt):
    """Fights to the end; opt["attack"]: only with blows; opt["aim"]: only at the monster with this number. Behind the battle A."""
    while True:
        if fighting(ctx.m.wram()):
            yield from fight(rng, ctx.m, opt)
        else:
            yield from press("A", 3, 9)


def profile_keys(rng, ctx, opt):
    """opt["keys"]: buttons in turn; opt["gap"]: frames behind each (16); then all buttons by chance, or with opt["stop"] nothing"""
    keys = opt.get("keys", "").split()
    while True:
        if not keys and opt.get("stop"):
            yield 0
            continue
        b = keys.pop(0) if keys else rng.choice(("A", "A", "B", "Down", "Down", "Up", "Right", "Left", "X", "Y"))
        yield from press(b, 4, int(opt.get("gap", 16)))


# ---- requirements
class InMap(Requirement):
    def prepare(self, value, rom, image):
        return {"value": number(value, 0x200)}

    def frame(self, it, w):
        return part(w) == FIELD and get(w, MAP, 2) == it["value"] and get(w, LIGHT) == 1


class Control(Requirement):
    def prepare(self, value, rom, image):
        return {"value": None if value is True else number(value, 0x200)}

    def frame(self, it, w):
        return GAME.ready(w) and it["value"] in (None, get(w, MAP, 2))


class Moved(Requirement):
    def prepare(self, value, rom, image):
        return {"value": int(value), "on": None, "from": 0, "last": None, "way": 0}

    def frame(self, it, w):
        if not GAME.ready(w):
            it["last"] = None
            return False
        x, y, _ = hero(w)
        if it["on"] != get(w, MAP, 2) or it["last"] is None:
            it["on"], it["last"], it["way"] = get(w, MAP, 2), (x, y), 0 if it["on"] != get(w, MAP, 2) else it["way"]
        it["way"] += max(abs(x - it["last"][0]) // 2, abs(y - it["last"][1]))
        it["last"] = x, y
        return it["way"] >= it["value"] * 0x100


class Formation(Requirement):
    """The monsters the table gives for the formation, each seen in the record of its place (C2:9325), hidden ($C0) or not. Two formations (12D, 130) change monsters in the first frames."""
    def prepare(self, value, rom, image):
        n = number(value, 0x200)
        o = image(GROUPS) + 26 * n
        return {"value": n, "left": list(zip(FOES, (rom[o + 2 + 3 * i] for i in range(8) if rom[o] & 0x80 >> i)))}

    def frame(self, it, w):
        if not fighting(w) or get(w, W + FORMATION, 2) != it["value"]:
            return False
        it["left"] = [(a, n) for a, n in it["left"] if w[a + 1] != n or w[a] & 0xC0 == 0x80]
        return not it["left"] and bool(w[STATE + 1] & 0x80)


class Fight(Requirement):
    def frame(self, it, w):
        return chooses(w)


class Command(Requirement):
    def prepare(self, value, rom, image):
        return {"value": int(value), "n": 0, "was": False}

    def frame(self, it, w):
        now = chooses(w)
        it["n"] += now and not it["was"]
        it["was"] = now
        return it["n"] >= it["value"]


class Hurt(Requirement):
    places = FOES

    def prepare(self, value, rom, image):
        return {"value": int(value), "were": {}, "lost": 0}

    def frame(self, it, w):
        if not fighting(w) or not w[STATE + 1] & 0x80:
            it["were"] = {}
            return False
        now = {a: life(w, a) for a in self.places if w[a] & 0xC0 != 0x80}
        it["lost"] += sum(max(0, it["were"][a] - v) for a, v in now.items() if a in it["were"])
        it["were"] = now
        return it["lost"] >= it["value"]


class Struck(Hurt):
    places = FIGHTERS


class Won(Requirement):
    def prepare(self, value, rom, image):
        return {"value": value, "beaten": False}

    def frame(self, it, w):
        if fighting(w):
            it["beaten"] = it["beaten"] or bool(w[STATE] & 2)
        return it["beaten"] and GAME.ready(w)


class Member(Requirement):
    def frame(self, it, w):
        return it["value"] in members(w)


class Level(Requirement):
    def frame(self, it, w):
        n, v = it["value"]
        return w[RECORDS + RECORD * n] == v


class Has(Requirement):
    def prepare(self, value, rom, image):
        return {"value": number(value, 0x100)}

    def frame(self, it, w):
        return it["value"] in bags(w)


class FlagSet(Requirement):
    def prepare(self, value, rom, image):
        return {"value": bit(value)}

    def frame(self, it, w):
        a, mask, on = it["value"]
        return bool(get(w, a) & mask) == on


class Page(Requirement):
    def frame(self, it, w):
        return part(w) == MENU and w[PAGE] == it["value"]


class Event(Requirement):
    def prepare(self, value, rom, image):
        return {"value": number(value, 0x1000)}

    def frame(self, it, w):
        return GAME.last_event == it["value"]


class Runs(Requirement):
    """A start of the program clears the memory both processors share (C0:00E6) and shows no part of the game"""
    def prepare(self, value, rom, image):
        return {"value": value, "bad": False}

    def frame(self, it, w):
        it["bad"] = it["bad"] or part(w) == 0
        return False

    def finish(self, it, cdl):
        return not it["bad"]


class MarioRpg(EmuGame):
    profiles = {"walk": profile_walk, "fight": profile_fight, "keys": profile_keys}
    reactive = ("walk", "fight", "keys")
    boot = (("inputs/start.inp", ("control",)),)
    confirm = ("",)
    recipes = (("party", "control", ("do:" + json.dumps(FULL, sort_keys=True), "frames:30")),)
    requirements = {"map": InMap(), "control": Control(), "moved": Moved(), "formation": Formation(), "fight": Fight(), "command": Command(), "hurt": Hurt(), "struck": Struck(),
                    "won": Won(), "member": Member(), "level": Level(), "has": Has(), "flag": FlagSet(), "page": Page(), "event": Event(), "runs": Runs()}
    rom, last_event = b"", None

    def __init__(self):
        self.clear()

    def clear(self):
        self.m, self.stages, self.since, self.dark, self.formation = None, [], 0, 0, None

    def use_rom(self, rom_path, shift_map):
        with open(rom_path, "rb") as f:
            self.rom = f.read()
        self.image = shift_map.image if shift_map else lambda a: a & 0x3FFFFF

    def room(self, w):
        return int.from_bytes(w.iram[0x30:0x32], "little") if isinstance(w, Memory) else 0

    def ready(self, w):
        """No event runs, the picture is lit, and the hero stands or walks as the pad says."""
        return still(w) and get(w, LIGHT) == 1

    def compile_action(self, action):
        return plan(action)

    def start(self, m, stages):
        self.clear()
        self.m, self.stages = m, list(stages)
        self.next_stage(m)

    def next_stage(self, m):
        self.since = 0
        while self.stages:
            s = self.stages.pop(0)
            w = m.wram()
            if s[0] == "ram":
                for a, b in s[1]:
                    put(m, a, b)
            elif s[0] == "flags":
                cells = {}
                for a, mask, on in s[1]:
                    v = cells.get(a, get(w, a))
                    cells[a] = v | mask if on else v & ~mask
                for a, v in cells.items():
                    put(m, a, bytes((v,)))
            elif s[0] == "level":
                self.grow(m, w, s[1], s[2])
            elif s[0] == "formation":
                self.formation = (s[1],) + self.pack(s[1])
            elif s[0] == "ground":
                self.run_script(m, b"\x4A" + le(self.formation[1]) + bytes((s[1],)))
                return
            elif s[0] == "light":
                pass
            elif s[0] == "party":
                there = members(w)
                script = b"".join(bytes((0x36, n)) for n in there if n not in s[1]) + b"".join(bytes((0x36, 0x80 | n)) for n in s[1] if n not in there)
                if script:
                    self.run_script(m, script)
                    return
            elif s[0] == "event":
                self.run_event(m, s[1])
                return
            else:
                self.run_script(m, s[1])
                return

    def pack(self, n):
        """(pack, which of its three) for a formation; the ones with a low number first, (0, 0) when there is none (C2:90CA)"""
        o = romdata.table(self.rom, PACKS, self.image)
        for k in range(3):
            for p in range(0x200):
                b = self.rom[o + 4 * p:o + 4 * p + 4]
                if b[k] | (b[3] >> k & 1) << 8 == n:
                    return p, k
        return 0, 0

    def grow(self, m, w, n, level):
        a = RECORDS + RECORD * n
        put(m, W + a, romdata.grown(self.rom, n, w[a:a + RECORD], level, at=self.image))

    def run_script(self, m, script):
        put(m, W + ROOM, script + b"\xFE")
        self.set_place(m, W + ROOM, 0xFFFF)

    def run_event(self, m, n):
        """The three banks with events begin with a table; its first word is its length, and so says how many there are (C0:B94C)"""
        number, bank = n, SCRIPT_BANKS
        while True:
            o = self.image(bank)
            size = int.from_bytes(self.rom[o:o + 2], "little")
            if 2 * n < size:
                break
            n, bank = n - size // 2, bank + 0x10000
        self.set_place(m, bank | int.from_bytes(self.rom[o + 2 * n:o + 2 * n + 2], "little"), number)

    def set_place(self, m, at, number):
        """The first of the seven places for scripts, set as C0:B8E6 does it"""
        put(m, PLACE0, bytes((0, 0, at >> 16, 0)) + le(at & 0xFFFF) + bytes(PLACE_SIZE - 6))
        put(m, EVENT, le(number))
        put(m, SCRIPTS_ON, bytes((m.wram().iram[SCRIPTS_ON - IRAM] | 1,)))

    def advance(self, m, w):
        """Every frame after start(): the next part of the action when the player has control again."""
        self.since += 1
        if self.formation is not None:
            n, _, choice = self.formation
            if not chooses(w):
                if choice and not fighting(w):
                    put(m, W + CHOICE, bytes((choice,)))
            elif get(w, W + FORMATION, 2) != n:
                put(m, W + FORMATION, le(n))
                put(m, W + NEXT_FORMATION, b"\x01")
            else:
                self.formation = None
        self.dark = self.dark + 1 if still(w) and get(w, LIGHT) == 0 and self.since > 2 else 0
        if self.dark == 60:
            self.run_script(m, b"\x70")
        elif self.stages and self.since > 2 and self.ready(w):
            self.next_stage(m)

    def job_frame(self, m, st, job, w, rel):
        if job.get("action") and self.m is m:
            self.advance(m, w)

    def step_action(self, kind, arg):
        """mkstate.py steps: do:ACTION, an action as in a job (JSON)."""
        return json.loads(arg) if kind == "do" else None

    def settled(self, w):
        self.advance(self.m, w)
        return not self.stages and self.ready(w)

    def new_run(self, job):
        self.clear()
        self.last_event = None
        return {"maps": [], "last": None, "ready": 0, "formations": [], "events": [], "pages": []}

    def watch(self, st, w, f):
        p = part(w)
        n = get(w, MAP, 2)
        if p == FIELD and n != st["last"]:
            st["last"] = n
            st["maps"].append("%d:%03X" % (f, n))
        st["ready"] += self.ready(w)
        if p == FIELD and w.iram[SCRIPTS_ON - IRAM] & 1:
            e = self.last_event = get(w, EVENT, 2)
            if e < 0x1000 and e not in st["events"]:
                st["events"].append(e)
        if chooses(w) and get(w, W + FORMATION, 2) not in st["formations"]:
            st["formations"].append(get(w, W + FORMATION, 2))
        if p == MENU and w[PAGE] not in st["pages"]:
            st["pages"].append(w[PAGE])

    def result(self, st, w):
        return {"maps": st["maps"][:64], "end_map": "%03X" % get(w, MAP, 2), "ready_frames": st["ready"], "ready_end": self.ready(w),
                "formations": ["%03X" % n for n in st["formations"][:16]], "events": ["%03X" % n for n in st["events"][:64]], "pages": st["pages"]}


GAME = MarioRpg()
