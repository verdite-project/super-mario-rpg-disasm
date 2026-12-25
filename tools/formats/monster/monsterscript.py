"""The language of the monsters' scripts, C2:A39F (docs/formats/monster-scripts.md): bytes <-> lines of text."""
import re

import battletext as X
from battlefile import items, number
from battletext import BattleError

END = 0xFF
# bytes of the commands from $E0 on: C2:B234
LENGTHS = (4, 4, 2, 2, 4, 2, 3, 4, 2, 3, 4, 3, 1, 2, 1, 2, 4, 2, 3, 3, 4, 1, 1, 1, 1, 1, 1, 1, 4, 1, 1, 1)
IF, ELSE = 0xFC, 0xFE
CHOICES = {0x10: "first_member", 0x11: "second_member", 0x12: "third_member", 0x1B: "self_or_any", 0x1C: "other_monsters", 0x1D: "another_monster",
           0x1E: "all_monsters", 0x1F: "any_monster", 0x20: "beaten_members", 0x21: "beaten_member", 0x22: "beaten_monsters", 0x23: "beaten_monster",
           0x24: "all_members", 0x25: "any_member", 0x26: "attacker", 0x27: "self"}
CHOICES.update({0x13 + i: "monster_%d" % (i + 1) for i in range(8)})
CHOICES.update({0x28 + i: "beaten_monster_%d" % (i + 1) for i in range(8)})
VARIABLES = {4: "own", 5: "random", 6: "turns"}
STATES = {0: "silent", 1: "asleep", 2: "poisoned", 3: "afraid", 4: "confused", 5: "mushroom", 6: "scarecrow", 7: "untouchable"}
ELEMENTS = {4: "ice", 5: "thunder", 6: "fire", 7: "jump"}
ACTIONS = {2: "attack", 3: "special", 4: "thing"}
COMMANDS_OF_MEMBERS = {0: "attack", 1: "special", 2: "thing"}


# --- one byte of a command, or two for a word ---

class Byte:
    size = 1

    def __init__(self, high=0xFF, low=0):
        self.high, self.low = high, low

    def show(self, v, names):
        return str(v)

    def read(self, text, where, names):
        return number(text, where, self.low, self.high)


class Word(Byte):
    size = 2

    def __init__(self, high=0xFFFF):
        super().__init__(high)


class Hex(Byte):
    def show(self, v, names):
        return "$%02X" % v


class Of(Byte):
    """The word for the number of an attack, a spell or a thing; none: the number that is no choice."""

    def __init__(self, kind, none=None, high=0xFF):
        super().__init__(high)
        self.kind, self.none = kind, none

    def show(self, v, names):
        return "none" if v == self.none else names.show(self.kind, v)

    def read(self, text, where, names):
        return self.none if text == "none" and self.none is not None else names.read(self.kind, text, where, self.high)


class OneOf(Byte):
    def __init__(self, words, prefix="", high=0xFF):
        super().__init__(high)
        self.words, self.prefix = words, prefix

    def show(self, v, names):
        return self.words.get(v, "%s%d" % (self.prefix, v))

    def read(self, text, where, names):
        for v, w in self.words.items():
            if w == text:
                return v
        plain = text[len(self.prefix):] if self.prefix and text.startswith(self.prefix) else text
        if not re.match(r"[$\d]", plain):
            raise BattleError("%s: '%s' is none of %s" % (where, text, ", ".join(self.words.values())))
        return number(plain, where, 0, self.high)


class Choice(OneOf):
    """Who: a member by its name, or a place."""

    def __init__(self):
        super().__init__(CHOICES, high=max(CHOICES))

    def show(self, v, names):
        return names.tables["member"][v] if v < len(names.tables["member"]) else super().show(v, names)

    def read(self, text, where, names):
        return names.back["member"][text] if text in names.back["member"] else super().read(text, where, names)


class Bits(Byte):
    """A set of bits: words joined by +."""

    def __init__(self, words):
        super().__init__()
        self.words = words

    def show(self, v, names):
        return "+".join(self.words.get(b, "bit%d" % b) for b in range(8) if v >> b & 1) or "none"

    def read(self, text, where, names):
        v = 0
        for w in [] if text == "none" else text.split("+"):
            w = w.strip()
            b = next((b for b, x in self.words.items() if x == w), None)
            if b is None and re.fullmatch(r"bit[0-7]", w):
                b = int(w[3])
            if b is None:
                raise BattleError("%s: '%s' is none of %s" % (where, w, ", ".join(self.words.values()) or "bit0 to bit7"))
            v |= 1 << b
        return v


ATTACK, SPELL, THING = Of("attack", high=0xDF), Of("spell", high=0x7F), Of("thing")
ANY_ATTACK, ANY_SPELL, ANY_THING = Of("attack", 0xFB, 0xDF), Of("spell", 0xFB, 0x7F), Of("thing", 0xFB)
CHOICE, VARIABLE, PLACE = Choice(), OneOf(VARIABLES, "v", 31), OneOf({0: "self"}, "place", 8)
B, W, BITS = Byte(), Word(), Bits({})
# name: (first byte, what is behind it: a number that has to stand there, or a field, what it does)
COMMANDS = {
    "random_attack": (0xE0, (ANY_ATTACK,) * 3, "one of three attacks, on the target or else a random member; none: no action"),
    "random_thing": (0xE1, (ANY_THING,) * 3, "one of three things"),
    "target": (0xE2, (CHOICE,), "whom the next attack hits"),
    "say": (0xE3, (B,), "shows a text of speech.txt"),
    "action6": (0xE4, (B, W), "nobody uses it"),
    "event": (0xE5, (B,), "runs an event of the battle"),
    "add_one": (0xE6, (0, VARIABLE), "variable + 1"),
    "take_one": (0xE6, (1, VARIABLE), "variable - 1"),
    "set": (0xE7, (0, VARIABLE, BITS), "sets bits of a variable"),
    "unset": (0xE7, (1, VARIABLE, BITS), "takes them away"),
    "clear": (0xE8, (VARIABLE,), "variable = 0"),
    "leave": (0xE9, (B, B), "nobody uses it"),
    "remove": (0xEA, (0, 0, CHOICE), "out of the battle, as beaten"),
    "bring_back": (0xEA, (1, 0, CHOICE), "in it again"),
    "bring_back_as_before": (0xEA, (1, 1, CHOICE), "with the HP from before the last hit"),
    "protect": (0xEB, (0, CHOICE), "nothing hurts it"),
    "unprotect": (0xEB, (1, CHOICE), "the end of this"),
    "end_battle": (0xEC, (), ""),
    "random": (0xED, (Byte(low=1),), "a number from 0 up to one less than this into the variable random"),
    "stuck": (0xEE, (), "the game hangs"),
    "cast": (0xEF, (SPELL,), "a spell; its record says on whom"),
    "random_spell": (0xF0, (ANY_SPELL,) * 3, "one of three spells"),
    "sequence": (0xF1, (B,), "a movement of its own"),
    "hide": (0xF2, (0, PLACE), "the monster of a place (place1 to place8, self) is out of the battle, but not beaten"),
    "show": (0xF2, (1, PLACE), "in it again"),
    "allow": (0xF3, (0, Bits(COMMANDS_OF_MEMBERS)), "commands for the members again"),
    "forbid": (0xF3, (1, Bits(COMMANDS_OF_MEMBERS)), "commands that the members do not have now"),
    "special": (0xF4, (Byte(31), B, B), "special job 0 (the bag; 0 takes it, 1 gives it back) or 1 (HP)"),
    "end_turn": (0xFD, (), "goes on here in the next turn"),
    "else": (ELSE, (), "ends what stands under an 'if'; who comes from there leaves the part, a false 'if' goes on behind it"),
}
CONDITIONS = {
    "object_cell": (0, (B, B), "nobody uses it"),
    "last_action": (1, (OneOf(ACTIONS), OneOf(ACTIONS)), "what hit it last: one of these two"),
    "last_spell": (2, (SPELL, SPELL), "one of these two"),
    "last_thing": (3, (THING, THING), "one of these two"),
    "last_element": (4, (Bits(ELEMENTS), 0), "one of these"),
    "was_hit": (5, (0, 0), "the last hit took or gave HP"),
    "hp_of": (6, (CHOICE, B), "not more HP than 16 times the number"),
    "hp": (7, (W,), "it has no more HP than this"),
    "has_state": (8, (CHOICE, Bits(STATES)), "one of these states"),
    "has_not_state": (9, (CHOICE, Bits(STATES)), "none of them"),
    "turns": (0x0A, (B, 0), "it has had this many turns"),
    "round": (0x0B, (B, 0), "the battle has lasted this many rounds"),
    "below": (0x0C, (VARIABLE, B), "variable < number"),
    "from": (0x0D, (VARIABLE, B), "variable >= number"),
    "level_below": (0x0E, (CHOICE, B), "does not work"),
    "level_from": (0x0F, (CHOICE, B), "does not work"),
    "stands": (0x10, (0, CHOICE), "one of them is not beaten"),
    "beaten": (0x10, (1, CHOICE), "one of them is beaten"),
    "any_set": (0x11, (VARIABLE, BITS), "one of these bits of a variable is set"),
    "none_set": (0x12, (VARIABLE, BITS), "none of them is"),
    "formation": (0x13, (Word(511),), "the battle has this formation"),
    "alone": (0x14, (0, 0), "no other monster stands"),
}


def size(fields):
    return sum(1 if isinstance(f, int) else f.size for f in fields)


assert all(1 + size(f) == LENGTHS[c - 0xE0] for c, f, _t in COMMANDS.values()) and all(size(f) == 2 for _c, f, _t in CONDITIONS.values())


def unpack(fields, data, names):
    """The words for the bytes, or None when they do not have this form."""
    out, i = [], 0
    for f in fields:
        if isinstance(f, int):
            if data[i] != f:
                return None
            i += 1
            continue
        v = int.from_bytes(data[i:i + f.size], "little")
        if not f.low <= v <= f.high and v != getattr(f, "none", None):
            return None
        out.append(f.show(v, names))
        i += f.size
    return ", ".join(out)


def pack(fields, text, where, names):
    given, want = items(text), [f for f in fields if not isinstance(f, int)]
    if len(given) != len(want):
        raise BattleError("%s: %d values, not %d" % (where, len(want), len(given)))
    out = b""
    for f in fields:
        out += bytes([f]) if isinstance(f, int) else f.read(given.pop(0), where, names).to_bytes(f.size, "little")
    return out


def length(command):
    return 1 if command < 0xE0 else LENGTHS[command - 0xE0]


def line(data, names):
    """The line for a command with its bytes."""
    if data[0] < 0xE0:
        return "attack " + ATTACK.show(data[0], names)
    table, code, rest, word = (CONDITIONS, data[1], data[2:], "if ") if data[0] == IF else (COMMANDS, data[0], data[1:], "")
    for name, (c, fields, _t) in table.items():
        if c == code:
            values = unpack(fields, rest, names)
            if values is not None:
                return word + (name + " " + values).rstrip()
    return "bytes " + ", ".join("$%02X" % b for b in data)


def part_at(data, at):
    """([bytes of a command], place behind the $FF)"""
    out = []
    while data[at] != END:
        n = length(data[at])
        out.append(data[at:at + n])
        at += n
    return out, at + 1


def show_part(commands, names, note=lambda command: ""):
    out, depth = [], 0
    for c in commands:
        if c[0] == ELSE:
            depth = 0
        text = "  " + "  " * depth + line(c, names)
        remark = note(c)
        out.append(text + ("    ; " + remark if remark else ""))
        if c[0] == IF:
            depth = 1
    return out


def read_line(text, where, names):
    """(bytes, True for an 'if')"""
    word, _, rest = text.partition(" ")
    rest = rest.strip()
    if word == "attack":
        return bytes([ATTACK.read(rest, where, names)]), False
    if word == "bytes":
        data = bytes(number(x, where, 0, 255) for x in items(rest))
        if not data or data[0] == END or len(data) != length(data[0]):
            raise BattleError("%s: a command $%02X has %d bytes" % (where, data[0], length(data[0])) if data and data[0] != END else
                              "%s: the end of a part is written by itself" % where)
        return data, data[0] == IF
    if word == "if":
        name, _, rest = rest.partition(" ")
        if name not in CONDITIONS:
            raise BattleError("%s: no condition '%s'; there are %s" % (where, name, ", ".join(CONDITIONS)))
        code, fields, _t = CONDITIONS[name]
        return bytes((IF, code)) + pack(fields, rest, where, names), True
    if word not in COMMANDS:
        raise BattleError("%s: no command '%s'; there are attack, if, %s" % (where, word, ", ".join(COMMANDS)))
    code, fields, _t = COMMANDS[word]
    return bytes([code]) + pack(fields, rest, where, names), False


PARTS = ("turn", "reaction")


def read_script(lines, name, names):
    """The bytes of a script from [(where, line)]."""
    out, now = {}, None
    for where, text in lines:
        text = text.strip()
        if text.endswith(":"):
            now = text[:-1]
            if now not in PARTS or now in out:
                raise BattleError("%s: a script has 'turn:' and 'reaction:' once each, not '%s'" % (where, text))
            out[now] = []
        elif now is None:
            raise BattleError("%s: a script begins with 'turn:', not '%s'" % (where, text))
        else:
            out[now].append((where, *read_line(text, where, names)))
    if list(out) != list(PARTS):
        raise BattleError("%s: 'turn:' and then 'reaction:' are needed" % name)
    data = b""
    for part in PARTS:
        open_if = None
        for where, code, is_if in out[part]:
            if part == "turn" and END in code:
                raise BattleError("%s: a value 255 cannot stand in 'turn': the game takes the first byte $FF for the end of this part" % where)
            open_if = where if is_if else None if code[0] == ELSE else open_if
            data += code
        if open_if:
            raise BattleError("%s: no 'else' behind this 'if': a false one would run on behind the end of the script" % open_if)
        data += bytes([END])
    return data
