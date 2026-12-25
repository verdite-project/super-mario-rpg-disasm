"""The rules of the battle in Python (docs/battle-rules.md), to be compared with the game: tools/game/battlecheck.py.

A State holds the RAM of a battle as it was when the engine called an entry of the rules. The functions below change it as the document says; the
random numbers come from the recording, and the model checks that it asks for the same number of them, in the same ranges. The names of fields, bits and
RAM cells are those of the database (db/modules/rules). Nothing here is copied from the running of the game: all else comes from the ROM's tables.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "formats", "battle")):
    if _p not in sys.path:
        sys.path.append(_p)

from snesdis import profile             # noqa: E402  (first: it finds the toolkit)
import battletree as B                  # noqa: E402
import battletables as T                # noqa: E402

DB = os.path.join(profile.current().root, "db", "modules", "rules")
MEMBERS, MONSTERS = (0xFA80, 0xFB00, 0xFB80), tuple(range(0xFC00, 0x10000, 0x80))
RANGES = ((0x7E0700, 0xB0), (0x7EE000, 0x20), (0x7EE7E0, 0x1E), (0x7EFA00, 0x600), (0x7FF800, 0xCD), (0x003030, 0x20), (0x403E00, 0x100))


class Unexpected(Exception):
    pass


def lines(name):
    with open(os.path.join(DB, name), encoding="utf-8") as f:
        return [x.split("#")[0].split("note=")[0].split() for x in f]


def structs():
    """{struct: {field: (offset, size)}}; a field of a view of its own replaces nothing: the monsters' fields have other names"""
    out, now = {}, None
    for t in lines("structs.txt"):
        if t[:1] == ["struct"]:
            now = out[t[1]] = {}
        elif len(t) >= 3 and t[0].startswith("$"):
            now[t[2]] = int(t[0][1:], 16), int(t[1])
    return out


CONSTANTS = {t[0]: int(t[1][1:], 16) if t[1].startswith("$") else int(t[1]) for t in lines("consts.txt") if len(t) == 3}
STRUCTS = structs()
CELLS = {t[2]: (int(t[0].replace(":", ""), 16), int(t[1].lstrip("$"), 16 if t[1].startswith("$") else 10)) for t in lines("ram.txt") if len(t) >= 3 and ":" in t[0]}
FIGHTER = STRUCTS["Fighter"]
globals().update({k: v for k, v in CONSTANTS.items()})
NO_COMMANDS = CONSTANTS["TURN_NO_ATTACK"] | CONSTANTS["TURN_NO_SPECIAL"] | CONSTANTS["TURN_NO_THING"]
BOOSTS = CONSTANTS["BOOST_ATTACK"] | CONSTANTS["BOOST_MAGIC_ATTACK"] | CONSTANTS["BOOST_DEFENCE"] | CONSTANTS["BOOST_MAGIC_DEFENCE"]
GONE = CONSTANTS["FIGHTER_BEATEN"] | CONSTANTS["FIGHTER_OUT"]


class State:
    def __init__(self, dump, draws=()):
        self.data = bytearray(dump)
        self.draws = list(draws)
        self.used = 0

    def at(self, address):
        i = 0
        for a, n in RANGES:
            if a <= address < a + n:
                return i + address - a
            i += n
        raise KeyError("%06X" % address)

    def get(self, address, size=1):
        i = self.at(address)
        return int.from_bytes(self.data[i:i + size], "little")

    def put(self, address, value, size=1):
        i = self.at(address)
        self.data[i:i + size] = (value & (1 << 8 * size) - 1).to_bytes(size, "little")

    def cell(self, name):
        a, n = CELLS[name]
        return self.get(a, min(n, 2))

    def store(self, name, value):
        a, n = CELLS[name]
        self.put(a, value, min(n, 2))

    def draw(self, count):
        """A random number from 0 to count - 1: the one that the game drew."""
        if self.used >= len(self.draws):
            raise Unexpected("a random number of %d that the game did not draw" % count)
        want, value = self.draws[self.used]
        if want != count:
            raise Unexpected("the game drew one of %d, not of %d" % (want, count))
        self.used += 1
        return value

    def chance(self, low, high=99):
        return self.draw(high + 1) < low


class Fighter:
    """The record of a member or a monster; its fields are attributes."""

    def __init__(self, state, address):
        object.__setattr__(self, "state", state)
        object.__setattr__(self, "address", address)

    def __getattr__(self, name):
        at, size = FIGHTER[name]
        return self.state.get(0x7E0000 + self.address + at, size)

    def __setattr__(self, name, value):
        at, size = FIGHTER[name]
        self.state.put(0x7E0000 + self.address + at, value, size)

    @property
    def member(self):
        return self.address in MEMBERS

    def show(self, quiet=False):
        self.turnFlags = self.turnFlags & ~TURN_QUIET | TURN_SHOW | (TURN_QUIET if quiet else 0)


class Rules:
    def __init__(self, rom, assets=None):
        self.tables = B.build(rom, os.path.join(assets, "battle")) if assets else B.original(rom)
        self.reward_at = T.places(self.tables, "reward_addresses")

    def record(self, table, struct, n):
        size = max(a + s for a, s in STRUCTS[struct].values())
        d = self.tables[table]
        if table == "reward_records":
            d = d[self.reward_at[n]:]
            n = 0
        return {k: int.from_bytes(d[size * n + a:size * n + a + s], "little") for k, (a, s) in STRUCTS[struct].items()}

    # ---- an action -------------------------------------------------------------------------------------------------------
    def do_action(self, s, action):
        """action: attack, spell or thing: the routine that the game ran. battleAction is not asked, as the scripts of the monsters set it later."""
        targets, a = [], CELLS["battleTargets"][0]
        while s.get(a, 2):
            targets.append(Fighter(s, s.get(a, 2)))
            a += 2
        attacker = Fighter(s, s.cell("actingFighter"))
        n = s.cell("actionNumber") & 0xFF
        if action == "attack":
            hit = self.weapon(attacker) if attacker.member else self.attack(n)
        else:
            hit = self.spell(n) if action == "spell" else self.thing(s, n)
        hit["attacker"] = attacker
        special = hit["special"]
        if special == 0xFF:
            self.hit_targets(s, hit, targets)
        elif action == "spell":
            self.spell_special(s, hit, targets, special)
        else:
            self.thing_special(s, hit, targets, special)

    @staticmethod
    def weapon(a):
        return {"physical": True, "chance": 99, "power": 0, "element": a.attackElement, "states": 0, "boosts": 0, "weapon": True, "special": 0xFF}

    def attack(self, n):
        r = self.record("attack_records", "AttackRecord", n)
        f = r["flags"]
        return {"physical": not f & 0x10, "chance": r["chance"], "power": f & 7, "strength": f & 7, "element": 0, "states": r["states"], "boosts": r["boosts"],
                "defeats": bool(f & 8), "quiet": bool(f & 0x20), "no damage": bool(f & 0x40), "inflicts": bool(r["states"] or r["boosts"]), "special": 0xFF}

    def spell(self, n):
        r = self.record("spell_records", "SpellRecord", n)
        f, k = r["flags"], r["kind"]
        return {"physical": bool(f & 1), "no defence": bool(f & 2), "roll defeats": bool(f & 0x20), "defeats": bool(k & 8), "heals": bool(k & 1), "inflicts": bool(k & 2),
                "cures": bool(k & 4), "share": bool(k & 0x10), "quiet": bool(r["flags2"] & 4), "chance": r["chance"], "power": r["power"], "element": r["element"],
                "states": r["states"] & 0xEF, "boosts": r["boosts"] & BOOSTS, "special": r["special"]}

    def thing(self, s, place):
        a = CELLS["bagThings"][0] + place
        n = s.get(a)
        r = self.record("thing_records", "ThingRecord", n)
        if not r["flags"] & THING_KEPT:
            s.put(a, 0xFF)
        s.store("actionNumber", n)
        return {"physical": False, "no defence": True, "fixed": True, "quiet": bool(r["flags2"] & 4), "chance": 100, "power": r["power"], "element": r["element"],
                "inflicts": bool(r["kind"] & 2), "cures": bool(r["kind"] & 4), "states": r["states"] & 0xEF, "boosts": r["boosts"] & BOOSTS, "special": r["special"], "record": r}

    def hit_targets(self, s, hit, targets):
        for t in targets:
            t.turnFlags &= ~(TURN_QUIET | TURN_SHOW)
            t.amount = 0
            if hit.get("quiet"):
                t.turnFlags |= TURN_QUIET
            hits = self.roll(s, hit, t)
            if not hits:
                if not (hit.get("defeats") and "strength" not in hit):
                    continue
                t.turnFlags &= ~TURN_QUIET
            t.turnFlags |= TURN_SHOW
            if not hit.get("heals") and (t.states & STATE_UNTOUCHABLE or t.protection & PROTECT_ALL):
                continue
            damage = self.damage(s, hit, t, hits)
            if hit.get("cures"):
                self.cure(hit, t)
            elif hit.get("inflicts"):
                self.inflict(hit, t)
            self.change_hp(s, hit, t, damage)
            if t.hp == 0 and (t.member or not t.traits & 1):
                self.defeat(s, t)
                if hit.get("weapon"):
                    self.bonus(s, hit["attacker"], t)

    @staticmethod
    def roll(s, hit, t):
        if hit["chance"] == 100:
            return True
        if (hit.get("roll defeats") or hit.get("defeats") and "strength" in hit) and t.protection & PROTECT_DEFEAT:
            return False
        if not t.member and s.chance(t.evade if hit["physical"] else t.magicEvade):
            return False
        return s.chance(hit["chance"])

    @staticmethod
    def damage(s, hit, t, hits):
        a, physical = hit["attacker"], hit["physical"]
        if hit.get("no damage"):
            return 0
        if hit.get("defeats") and hits:
            return MOST_DAMAGE
        if hit.get("share") and not hit.get("defeats"):
            return min(MOST_DAMAGE, (t.maxHp if hit.get("heals") else t.hp) * hit["power"] // 16)
        if physical:
            d = a.attackNow
        elif hit["power"] == 0:
            d = 0
        else:
            d = hit["power"] + (0 if hit.get("fixed") else a.magicAttackNow)
        if not hit.get("no defence"):
            if hit.get("weapon"):
                v = a.spread
                d = max(0, d - v) + s.draw(2 * v + 1)
            if d:
                d = max(1, d - signed(t.defenceNow if physical else t.magicDefenceNow))
        if "strength" in hit:
            d = (d * 3 // 2 if hit["strength"] == 1 else d << max(0, hit["strength"] - 1)) & 0xFFFF
        if not hit.get("heals"):
            if (a.states & (STATE_AFRAID | STATE_MUSHROOM) or t.states & STATE_MUSHROOM or t.protection & PROTECT_DEFENDS or
                    t.protection & (BOOST_DEFENCE if physical else BOOST_MAGIC_DEFENCE)):
                d = max(1, d // 2) if d else 0
            if t.states & STATE_AFRAID or a.protection & (BOOST_ATTACK if physical else BOOST_MAGIC_ATTACK):
                d += d // 2
            if physical and t.states & STATE_ASLEEP:
                t.states = t.stateTurns = 0
                t.turnFlags &= ~NO_COMMANDS
        e = hit["element"]
        if e:
            if not t.member:
                s.put(0x7E0000 + t.address + FIGHTER["lastElement"][0], e)
            if t.nullElements & e == e:
                if not (a.member and e & 0x80 and a.accessory == 0x4C):
                    d = 0
            elif t.member and t.halvedElements & e == e:
                d = max(1, d // 2) if d else 0
            elif not t.member and t.weakElements & e == e:
                d *= 2
        return min(MOST_DAMAGE, d)

    @staticmethod
    def forbid(t):
        if t.states & STATE_UNTOUCHABLE:
            return
        if t.states & STATE_SCARECROW:
            t.turnFlags |= TURN_NO_ATTACK | TURN_NO_THING
        elif t.states & STATE_MUSHROOM:
            t.protection &= ~PROTECT_DEFENDS
            t.turnFlags |= NO_COMMANDS
        elif t.states & (STATE_AFRAID | STATE_POISONED):
            return
        elif t.states & STATE_ASLEEP:
            t.turnFlags |= NO_COMMANDS
        elif t.states & STATE_SILENT:
            t.turnFlags |= TURN_NO_SPECIAL

    def inflict(self, hit, t):
        new = hit["states"] & ~t.immuneStates
        if new and new >= t.states:
            t.states = new
            t.protection &= ~PROTECT_DEFENDS
            t.stateTurns = 4
            t.turnFlags &= ~NO_COMMANDS
            self.forbid(t)
        t.protection |= hit["boosts"] & BOOSTS

    @staticmethod
    def cure(hit, t):
        if hit["states"]:
            t.states &= ~hit["states"]
            t.stateTurns = 0
            t.turnFlags &= ~NO_COMMANDS
        t.protection &= ~(hit["boosts"] & BOOSTS)

    @staticmethod
    def change_hp(s, hit, t, damage):
        if hit.get("heals"):
            t.hpBefore = 0
            t.hp = min(t.maxHp, t.hp + damage)
            t.amount = damage | 0x8000
        else:
            t.hpBefore = t.hp
            t.hp = max(0, t.hp - damage)
            t.amount = damage
        if not t.member:
            t.lastAttacker = hit["attacker"].address
            t.lastAction = s.cell("battleAction")
            t.lastActionNumber = s.cell("actionNumber")

    @staticmethod
    def check_side(s, fighters, bit):
        s.store("beatenSides", s.cell("beatenSides") & ~bit)
        if all(Fighter(s, a).status & GONE for a in fighters):
            s.store("battleFlags", s.cell("battleFlags") | BATTLE_SIDE_BEATEN)
            s.store("beatenSides", s.cell("beatenSides") | bit)

    def defeat(self, s, t):
        t.status |= FIGHTER_BEATEN
        t.statesBefore, t.protectionBefore, t.stateTurnsBefore, t.turnFlagsBefore = t.states, t.protection, t.stateTurns, t.turnFlags
        t.states = t.timedBlock = 0
        t.protection = PROTECT_JUST_BEATEN
        if not t.member:
            t.hpBefore = t.hp
        t.hp = 0
        self.check_side(s, MEMBERS if t.member else MONSTERS, BEATEN_MEMBERS if t.member else BEATEN_MONSTERS)

    @staticmethod
    def bring_back(t):
        t.status &= ~GONE
        t.turnFlags = 0
        if t.member:
            t.protection = t.lastingBoosts
        else:
            t.scriptPos = t.reactionPos = 0
            t.protection = t.chances & 3
        t.hp = t.maxHp

    def bonus(self, s, a, t):
        if s.cell("battleFlags") & (BATTLE_SIDE_BEATEN | BATTLE_DEMO):
            return
        a.turnFlags &= ~(TURN_ANOTHER | TURN_QUIET | TURN_SHOW)
        b = self.tables["monster_bonuses"][t.number]
        if not b >> 4 or not s.chance(10 * (b >> 4), 100):
            a.turnFlags &= ~TURN_BONUS
            return
        a.turnFlags |= TURN_BONUS
        t.bonusWon = b & 15
        if b & 15 == 1:
            a.protection |= BOOST_ATTACK | BOOST_MAGIC_ATTACK
        elif b & 15 == 2:
            a.protection |= BOOST_DEFENCE | BOOST_MAGIC_DEFENCE
        elif b & 15 == 3:
            a.hp = a.maxHp
            a.amount = a.maxHp | 0x8000
        elif b & 15 == 4:
            a.turnFlags |= TURN_ANOTHER
        elif b & 15 == 5:
            s.store("battleBonusFlag", 1)

    def spell_special(self, s, hit, targets, n):
        t = targets[0] if targets else None
        if n == 0:
            t.show()
            t.amount = t.hp
        elif n == 2:
            t.status |= FIGHTER_OUT
            t.show(quiet=True)
            t.amount = 0
            self.check_side(s, MONSTERS, BEATEN_MONSTERS)
        elif n == 3:
            self.bring_back(t)
            t.show()
            t.hp = t.maxHp // 2
            t.amount = t.hp | 0x8000
        elif n == 4:
            a = hit["attacker"]
            a.plainMagicAttack = plain = a.magicAttackNow
            a.magicAttackNow = plain + s.get(CELLS["scriptVariables"][0] + 16)
            self.hit_targets(s, hit, targets)
            a.magicAttackNow = plain

    def add_to_bag(self, s, thing):
        a = CELLS["bagThings"][0]
        for i in range(30):
            if s.get(a + i) == 0xFF:
                s.put(a + i, thing)
                return True
        return False

    def capture(self, s, t):
        if not s.chance((0, 10, 50, 100)[t.chances >> 2 & 3], 100):
            return False
        self.defeat(s, t)
        t.status = t.status & ~FIGHTER_BEATEN | FIGHTER_OUT
        return True

    def thing_special(self, s, hit, targets, n):
        t = targets[0] if targets else None
        if n == 0:
            thing = self.record("reward_records", "RewardRecord", t.number)["capture"] if self.capture(s, t) else 0x76
            self.add_to_bag(s, thing)
            s.store("battleThing", thing)
        elif n == 1:
            self.bring_back(t)
            t.show()
            t.amount = t.hp | 0x8000
        elif n == 2:
            t.show()
            s.store("partyFp", min(s.cell("partyMostFp"), s.cell("partyFp") + hit["power"]))
            t.amount = hit["power"] | 0x8000
        elif n == 3:
            for f in ("speed", "attack", "defence", "magicAttack", "magicDefence"):
                setattr(t, f, getattr(t, f) + hit["record"][f])
        elif n == 4:
            for t in targets:
                t.show()
                if hit["cures"]:
                    self.cure(hit, t)
                elif hit["inflicts"]:
                    self.inflict(hit, t)
                t.hp = min(t.maxHp, t.hp + hit["power"])
                t.amount = hit["power"] | 0x8000
        elif n == 5:
            for t in (Fighter(s, a) for a in MEMBERS):
                if not t.status & GONE:
                    t.hp = t.maxHp
                    t.amount = t.hp | 0x8000
                    t.show()
            s.store("partyFp", s.cell("partyMostFp"))
        elif n == 6:
            s.store("partyMostFp", min(99, s.cell("partyMostFp") + hit["power"]))
            s.store("partyFp", s.cell("partyMostFp"))
        elif n == 7:
            for t in targets:
                self.capture(s, t)

    # ---- the start of a turn ---------------------------------------------------------------------------------------------
    @staticmethod
    def start_turn(s, x):
        t = Fighter(s, x)
        if t.status & FIGHTER_OUT:
            return
        t.protection &= ~PROTECT_DEFENDS
        forbidden = s.cell("forbiddenCommands") & 0xFF
        keep = TURN_ANOTHER | TURN_BONUS | TURN_QUIET | TURN_SHOW
        if not t.states:
            t.turnFlags = t.turnFlags & keep | forbidden
            return
        if t.stateTurns == 0 or t.stateTurns > 128:
            t.states = t.stateTurns = 0
            t.turnFlags = forbidden
            return
        t.stateTurns -= 1
        if t.states & (STATE_POISONED | STATE_AFRAID | STATE_UNTOUCHABLE):
            t.turnFlags = t.turnFlags & keep | forbidden
        elif t.states & STATE_SCARECROW:
            t.turnFlags = t.turnFlags & ~TURN_NO_SPECIAL | forbidden
        elif t.states & STATE_SILENT and not t.states & (STATE_ASLEEP | STATE_MUSHROOM):
            t.turnFlags = t.turnFlags & ~(TURN_NO_ATTACK | TURN_NO_THING) | forbidden
            return
        if not t.states & (STATE_POISONED | STATE_MUSHROOM) or (t.states & STATE_SCARECROW and not t.states & (STATE_POISONED | STATE_AFRAID | STATE_UNTOUCHABLE)):
            return
        tenth = max(1, t.hp // 10)
        if t.states & STATE_MUSHROOM:
            t.hp = min(t.maxHp, t.hp + tenth)
            t.amount = tenth | 0x8000
        else:
            t.hp = max(1, t.hp - tenth)
            t.amount = tenth
        t.turnFlags |= TURN_SHOW

    # ---- the presses -----------------------------------------------------------------------------------------------------
    @staticmethod
    def presses(s, start, end):
        """Frames with a new press of A, B, X or Y in the ring, from one place to another (two bytes for a frame), both included."""
        return sum(1 for i in range(start, end + 1, 2) if s.get(0x403E00 + (i & 0xFF), 2) & 0xC0C0)

    def judge(self, s, limits):
        """0 no press or a wrong one, 1 good, 2 better"""
        if s.cell("pressAlwaysGood") & 1:
            return 2
        a, b, c, d = limits
        if self.presses(s, a, d) != 1:
            return 0
        return 2 if self.presses(s, b, c) == 1 else 1

    def judge_weapon(self, s):
        a = Fighter(s, s.cell("actingFighter"))
        now = s.cell("padRingPosition")
        s.store("padRingPosition", 0)
        end = 2 * a.windowEnd
        got = self.judge(s, (2 * a.windowStart, 2 * a.goodStart, 2 * a.goodEnd, end if end < now else now))
        if not got:
            return
        t = Fighter(s, s.get(CELLS["battleTargets"][0], 2))
        more = t.amount if got == 2 else t.amount // 2
        t.amount += more
        if t.protection & PROTECT_JUST_BEATEN or not t.hp:
            return
        t.hp = max(0, t.hp - more)
        if not t.hp and not t.traits & 1:
            self.defeat(s, t)
            self.bonus(s, a, t)

    def judge_defence(self, s):
        t = Fighter(s, s.get(CELLS["battleTargets"][0], 2))
        if not t.member or Fighter(s, s.cell("actingFighter")).member or not t.turnFlags & TURN_SHOW:
            return
        now = s.cell("padRingPosition") - 0x80 & 0xFF
        s.store("padRingPosition", now)
        if self.judge(s, [now + i for i in (0x02, 0x50, 0x78, 0x7C)]) < 2:
            return
        s.store("padRingPosition", now)
        got = self.judge(s, [now + i for i in (0x50, 0x60, 0x68, 0x78)])
        if not got:
            return
        t.timedBlock |= 4
        beaten, back = t.protection & PROTECT_JUST_BEATEN, t.amount
        if got == 1:
            back = t.amount // 2
        if not beaten:
            t.hp += back
            t.amount = t.amount - back if got == 1 else 0
            return
        if got == 2:
            t.hp, t.amount = t.hpBefore, 0
        elif t.amount == MOST_DAMAGE:
            t.hp, t.amount = 1, MOST_DAMAGE
        else:
            t.hp = max(0, t.hpBefore - back)
            t.amount = back
        if t.hp or got == 2:
            t.status &= ~GONE
            t.states, t.protection = t.statesBefore, t.protectionBefore
            t.stateTurns, t.turnFlags = t.stateTurnsBefore, t.turnFlagsBefore
            s.store("battleFlags", s.cell("battleFlags") & ~BATTLE_SIDE_BEATEN)
            s.store("beatenSides", s.cell("beatenSides") & ~BEATEN_MEMBERS)

    # ---- what a battle brings --------------------------------------------------------------------------------------------
    def collect(self, s):
        experience = coins = 0
        thing = NO_THING
        for m in (Fighter(s, a) for a in MONSTERS):
            if m.status & GONE != GONE:
                continue
            r = self.record("reward_records", "RewardRecord", m.number)
            experience += r["experience"]
            coins += r["coins"]
            if thing != NO_THING:
                continue
            rare, common = r["rareThing"], r["commonThing"]
            if rare != 0xFF and (rare == common or s.chance(5, 100)):
                thing = rare
            elif common != 0xFF and s.chance(25, 100):
                thing = common
        members = min(3, s.get(0x003032))
        s.store("battleExperience", -(-experience // members))
        s.store("battleCoins", coins)
        if thing != NO_THING and not self.add_to_bag(s, thing):
            thing = NO_THING
        s.store("battleThing", thing)


def signed(v):
    return v - 0x10000 if v & 0x8000 else v
