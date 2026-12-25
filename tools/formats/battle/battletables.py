"""What the tables of the battle hold (docs/formats/battle-data.md): the ranges, the fields, and the files made of them."""
import os
import re

import battletext as X
from battlefile import (BattleError, Choice, Field, Flags, Names, Record, Ref, items, legend, number, padded, parse, read_lines, section, shown)

# name: (address, bytes, label)
RANGES = {
    "monster_addresses": (0xF90026, 0x200, "Monster_Addresses"),
    "monster_records": (0xF90226, 0x1000, "Monster_Records"),
    "attack_records": (0xF91226, 0x204, "Attack_Records"),
    "reward_addresses": (0xF9142A, 0x200, "Reward_Addresses"),
    "reward_records": (0xF9162A, 0x600, "Reward_Records"),
    "pack_records": (0xF9222A, 0x800, "Pack_Records"),
    "formation_records": (0xF92AAA, 0x600, "Formation_Records"),
    "attack_names": (0xF959F4, 0xB60, "Attack_Names"),
    "speech_addresses": (0xF96554, 0x200, "Speech_Addresses"),
    "speech_texts": (0xF96754, 0x2B7D, "Speech_Texts"),
    "monster_names": (0xF992D1, 0xD00, "Monster_Names"),
    "thought_addresses": (0xF99FD1, 0x200, "Thought_Addresses"),
    "thought_texts": (0xF9A1D1, 0x1473, "Thought_Texts"),
    "backdrop_records": (0xF9B644, 0x200, "Backdrop_Records"),
    "backdrop_events": (0xF9B844, 0x100, "Backdrop_Events"),
    "monster_sizes": (0xF9B944, 0x100, "Monster_Sizes"),
    "map_backdrops": (0xF9BA44, 0x100, "Map_Backdrops"),
    "monster_bonuses": (0xF9BB44, 0x100, "Monster_Bonuses"),
    "field_experience": (0xF9BC44, 0x14, "Field_Experience"),
    "formation_places": (0xF9C000, 0x3400, "Formation_Places"),
    "new_game": (0xFA002C, 0xB5, "NewGame_State"),
    "thing_records": (0xFA014D, 0x1200, "Thing_Records"),
    "member_names": (0xFA134D, 0x32, "Member_Names"),
    "spell_names": (0xFA137F, 0x780, "Spell_Names"),
    "level_experience": (0xFA1AFF, 0x3A, "Level_Experience"),
    "level_growth": (0xFA1B39, 0x1B3, "Level_Growth"),
    "level_bonuses": (0xFA1CEC, 0x1B3, "Level_Bonuses"),
    "spell_records": (0xFA20F1, 0x600, "Spell_Records"),
    "notice_addresses": (0xFA26F1, 0x5C, "Notice_Addresses"),
    "notice_texts": (0xFA274D, 0x2B3, "Notice_Texts"),
    "spell_text_addresses": (0xFA2B80, 0x36, "SpellText_Addresses"),
    "spell_texts": (0xFA2BB6, 0x36A, "SpellText_Texts"),
    "thing_text_addresses": (0xFA2F20, 0x200, "ThingText_Addresses"),
    "thing_texts": (0xFA3120, 0xFD2, "ThingText_Texts"),
    "thing_prices": (0xFA40F2, 0x200, "Thing_Prices"),
    "level_spells": (0xFA42F5, 0x91, "Level_Spells"),
    "weapon_timing": (0xFA438A, 0xA0, "Weapon_Timing"),
    "demo_state": (0xFA442A, 0xB5, "Demo_State"),
    "shop_records": (0xFA44DF, 0x210, "Shop_Records"),
    "thing_names": (0xFA46EF, 0xF00, "Thing_Names"),
}
# tables of addresses: name -> the range they lead into
ADDRESSES = {
    "monster_addresses": "monster_records", "reward_addresses": "reward_records", "speech_addresses": "speech_texts", "thought_addresses": "thought_texts",
    "notice_addresses": "notice_texts", "spell_text_addresses": "spell_texts", "thing_text_addresses": "thing_texts",
}
SONGS = 0xC29F51            # BattleSound_Songs: the songs that a formation can ask for

STATES = {0: "silent", 1: "asleep", 2: "poisoned", 3: "afraid", 4: "confused", 5: "mushroom", 6: "scarecrow", 7: "untouchable"}
ELEMENTS = {0: "ice", 1: "thunder", 2: "fire", 3: "jump"}           # bits 4-7
BOOSTS = {3: "magicAttack", 4: "attack", 5: "magicDefence", 6: "defence"}
MEMBERS, MONSTERS, THINGS, SPELLS, ATTACK_COUNT, ATTACK_NAME_COUNT = 5, 256, 256, 128, 129, 224
TIMED, DESCRIBED_SPELLS, LEVELS = 40, 27, range(2, 31)


class Wearers(Flags):
    """Bits for the members, with their words."""

    def show(self, v, names):
        self.words = dict(enumerate(names.tables["member"]))
        return super().show(v, names)

    def read(self, text, where, names):
        self.words = dict(enumerate(names.tables["member"]))
        return super().read(text, where, names)


class SpellBits(Flags):
    def show(self, v, names):
        self.words = dict(enumerate(names.tables["spell"][:32]))
        return super().show(v, names)

    def read(self, text, where, names):
        self.words = dict(enumerate(names.tables["spell"][:32]))
        return super().read(text, where, names)


MONSTER = Record(16, [
    Field("hp", 0, "HP", 2),
    Field("speed", 2, "who is faster comes first"),
    Field("attack", 3, "for physical attacks"),
    Field("defence", 4, "against them"),
    Field("magicAttack", 5, "for spells and magic attacks"),
    Field("magicDefence", 6, "against them"),
    Field("fp", 7, "FP"),
    Field("evade", 8, "per cent of the physical hits that miss it", last=100),
    Field("magicEvade", 9, "the same for magic", last=100),
    Flags("traits", 0x0A, "stays: 0 HP do not defeat it; otherPicture: another way in the script of its object at F5:21E2",
          {0: "stays", 1: "otherPicture"}, bits=2),
    Flags("protection", 0x0B, "from the start: everything, defeatAtOnce", {0: "everything", 1: "defeatAtOnce"}, bits=2),
    Choice("capture", 0x0B, "per cent (of 101) with which it becomes a thing: 0, 10, 50, 100", {0: "0", 1: "10", 2: "50", 3: "100"}, shift=2, bits=2),
    Field("blowSound", 0x0B, "which of 16 sounds its blow has (F5:2F31)", shift=4, bits=4),
    Flags("nullElements", 0x0C, "elements that do nothing to it: ice, thunder, fire, jump", ELEMENTS, shift=4, bits=4),
    Flags("weakElements", 0x0D, "elements that do twice as much", ELEMENTS, shift=4, bits=4),
    Flags("immuneStates", 0x0E, "states it does not get: " + ", ".join(STATES.values()), STATES),
    Field("entrance", 0x0F, "which of 16 ways it comes into the battle (F5:05CB)", bits=4),
    Field("height", 0x0F, "points above the floor: 0, 16, 32, 48", shift=4, bits=2, times=16),
    Field("idle", 0x0F, "which of 4 ways it moves while it waits (F5:05EB)", shift=6, bits=2),
])
SIZE = Record(1, [
    Field("halfHeight", 0, "half of the height of its picture, in points", bits=4, times=8),
    Field("halfWidth", 0, "half of the width", shift=4, bits=4, times=8),
])
BONUS = Record(1, [
    Choice("bonus", 0, "for the member whose weapon beats it: attack and defence (both boosts), hp, turn, game",
           {0: "none", 1: "attack", 2: "defence", 3: "hp", 4: "turn", 5: "game"}, bits=4),
    Field("bonusChance", 0, "for this, in 10 of 101; 0 to 10", shift=4, bits=4),
])
REWARD = Record(6, [
    Field("experience", 0, "experience for all together", 2),
    Field("coins", 2, "coins"),
    Ref("becomes", 3, "the thing that it becomes when a thing does this", "thing"),
    Ref("rareThing", 4, "left behind with 5 of 101", "thing"),
    Ref("commonThing", 5, "else with 25 of 101; always when both are the same", "thing"),
])
ATTACK = Record(4, [
    Field("strength", 0, "0-7: damage times 1, 1.5, 2, 4, 8, 16, 32, 64; added to the magic attack", bits=3),
    Flags("flags", 0, "defeats: at once; magic; quiet: no number is shown; noDamage", {0: "defeats", 1: "magic", 2: "quiet", 3: "noDamage"}, shift=3, bits=4),
    Field("chance", 1, "per cent that hit", last=100),
    Flags("states", 2, "states for the target: " + ", ".join(STATES.values()), STATES),
    Flags("boosts", 3, "boosts for the target: " + ", ".join(BOOSTS.values()), {k - 3: v for k, v in BOOSTS.items()}, shift=3, bits=4),
])
TARGETS = {1: "choose", 2: "foes", 3: "everybody", 4: "side", 5: "beaten", 6: "sideFixed", 7: "others"}
TARGET_TEXT = ("whom: choose: the cursor can go to the next one; foes, not friends; everybody; side: all of it; beaten: those that are beaten too; sideFixed: the cursor stays on its side; "
               "others: not oneself; for a monster: one at random")
THING = Record(18, [
    Choice("kind", 0, "weapon, armour, accessory, other", {0: "weapon", 1: "armour", 2: "accessory", 3: "other"}, bits=2, usual=3),
    Flags("use", 0, "inBattle, inMenu; kept: it is not used up; savesFromDefeat: who wears it is not defeated at once",
          {1: "inBattle", 2: "inMenu", 3: "kept", 5: "savesFromDefeat"}, shift=2, bits=6),
    Flags("does", 1, "immune: the states are those it keeps off; boosts: gives them; cures: takes the states away; party: for the whole party, in the menu; "
          "fp, hp: what it fills up, for the menu", {0: "immune", 1: "boosts", 2: "cures", 5: "party", 6: "fp", 7: "hp"}),
    Wearers("wearers", 2, "who can wear it", {}, bits=5),
    Flags("targets", 3, TARGET_TEXT, TARGETS),
    Flags("element", 4, "of the attack", ELEMENTS, shift=4, bits=4),
    Flags("nullElements", 5, "elements that do nothing to the one who wears it", ELEMENTS, shift=4, bits=4),
    Flags("halvedElements", 6, "elements that do half", ELEMENTS, shift=4, bits=4),
    Flags("states", 7, "states, see does", STATES),
    Flags("boosts", 8, "boosts: " + ", ".join(BOOSTS.values()), {k - 3: v for k, v in BOOSTS.items()}, shift=3, bits=4),
    Field("speed", 9, "added to the value of the member, -128 to 127", signed=True),
    Field("attack", 0x0A, "the same", signed=True),
    Field("defence", 0x0B, "the same", signed=True),
    Field("magicAttack", 0x0C, "the same", signed=True),
    Field("magicDefence", 0x0D, "the same", signed=True),
    Field("spread", 0x0E, "of a weapon: the attack is up to this much lower or higher"),
    Field("power", 0x0F, "damage or healing"),
    Choice("special", 0x10, "routine of its own: capture, revive, addFp, addValues, heal, restoreAll, addMostFp, captureAll",
           {0xFF: "none", 0: "capture", 1: "revive", 2: "addFp", 3: "addValues", 4: "heal", 5: "restoreAll", 6: "addMostFp", 7: "captureAll"}, usual=0xFF),
    Flags("flags", 0x11, "quiet: no number is shown", {0: "quiet"}, shift=2, bits=1),
])
SPELL = Record(12, [
    Flags("flags", 0, "physical; noDefence: the defence does not count; defeats: at once", {0: "physical", 1: "noDefence", 5: "defeats"}, bits=6),
    Flags("does", 1, "heals; inflicts and cures: the states; defeats: 9,999; share: power is sixteenths of the HP",
          {0: "heals", 1: "inflicts", 2: "cures", 3: "defeats", 4: "share"}, bits=5),
    Field("fp", 2, "FP that it takes"),
    Flags("targets", 3, TARGET_TEXT, TARGETS),
    Flags("element", 4, "of the spell", ELEMENTS, shift=4, bits=4),
    Field("power", 5, "added to the magic attack"),
    Field("chance", 6, "per cent that hit", last=100),
    Flags("states", 7, "states, see does", STATES),
    Flags("boosts", 8, "boosts: " + ", ".join(BOOSTS.values()), {k - 3: v for k, v in BOOSTS.items()}, shift=3, bits=4),
    Choice("special", 0x0A, "routine of its own: showHp, nothing, dismiss, revive, addVariable",
           {0xFF: "none", 0: "showHp", 1: "nothing", 2: "dismiss", 3: "revive", 4: "addVariable"}, usual=0xFF),
    Flags("flags2", 0x0B, "quiet: no number is shown", {0: "quiet"}, shift=2, bits=1),
])


class Song(Field):
    def show(self, v, names):
        return "song_%02d" % names.tables["song"][v]

    def read(self, text, where, names):
        words = ["song_%02d" % s for s in names.tables["song"]]
        if text not in words:
            raise BattleError("%s: a formation can have %s, not '%s'" % (where, ", ".join(words), text))
        return words.index(text)


FORMATION = Record(3, [
    Field("cursor", 0, "place 0-7 of the monster at which the cursor begins", shift=3, bits=3),
    Ref("event", 1, "event of the battle that runs at the start", "event"),
    Choice("escape", 2, "per cent with which the party gets away: 80, 50, 20, no", {0: "80", 1: "50", 2: "20", 3: "no"}, bits=2),
    Song("song", 2, "song of the battle", shift=2, bits=3),
    Flags("music", 2, "noVictory: no song of victory; keep: the song of the field goes on", {1: "noVictory", 2: "keep"}, shift=5, bits=3),
])
BACKDROP = Record(8, [Ref("picture%d" % (i + 1), i, "set of pictures" if i else "sets of pictures (C1:227D), up to five", "number") for i in range(5)] + [
    Field("arrangement", 6, "its map (C1:2202)"), Field("colours", 7, "its colours (C1:2214)")])
MEMBER = Record(20, [
    Field("level", 0, "level"), Field("hp", 1, "HP", 2), Field("mostHp", 3, "most HP", 2), Field("speed", 5, "speed"), Field("attack", 6, "attack"),
    Field("defence", 7, "defence"), Field("magicAttack", 8, "magic attack"), Field("magicDefence", 9, "magic defence"),
    Field("experience", 0x0A, "experience", 2), Ref("weapon", 0x0C, "what it wears", "thing"), Ref("armour", 0x0D, "the same", "thing"),
    Ref("accessory", 0x0E, "the same", "thing"), SpellBits("spells", 0x10, "spells it knows, of the first 32", {}, 4),
])
BAGS = [("equipment", 100, 30), ("things", 130, 30), ("specials", 160, 15)]
PURSE = Record(181, [Field("coins", 175, "coins", 2), Field("fp", 177, "FP"), Field("mostFp", 178, "most FP"), Field("frogCoins", 179, "frog coins", 2)])
PURSE.fields = PURSE.fields[:4]
SHOP = Record(1, [
    Flags("flags", 0, "once: each thing is sold once", {0: "once"}, bits=4),
    Field("discount", 0, "sixteenths off the price", shift=4, bits=4),
])


def u16(data, at):
    return data[at] | data[at + 1] << 8


def words(values):
    return b"".join(v.to_bytes(2, "little") for v in values)


def places(data, name):
    """Offsets in the range that a table of addresses leads into."""
    base = RANGES[ADDRESSES[name]][0] & 0xFFFF
    return [u16(data[name], i) - base for i in range(0, len(data[name]), 2)]


def addresses(name, offsets):
    base = RANGES[ADDRESSES[name]][0] & 0xFFFF
    return words(base + o for o in offsets)


def text_at(data, at):
    return data[at:data.index(0, at)]


def pool(texts, where):
    """(bytes, [offset]) of texts one behind the other, each with a 0 behind it."""
    out, at = bytearray(), []
    for t, w in zip(texts, where):
        if 0 in t:
            raise BattleError("%s: a 0 ends the text" % w)
        at.append(len(out))
        out += t + b"\0"
    if len(out) > 0xC000:
        raise BattleError("%s: too many texts" % where[-1])
    return bytes(out), at


def text_field(sec, letters, name="text"):
    text, where = sec.get(name)
    if text is None:
        return b"", where
    return letters.read(text, where), where


def order_lines(name, offsets, size):
    """The order of the records in the ROM, when it is not that of the numbers."""
    order = sorted(range(len(offsets)), key=lambda i: offsets[i])
    if [offsets[i] for i in order] != [size * i for i in range(len(order))]:
        raise BattleError("%s: the records are not one behind the other" % name)
    return [(name, ", ".join(map(str, order)))] if order != list(range(len(order))) else []


def in_order(sec, name, records):
    """(bytes, [offset of each record])"""
    text, where = sec.get(name) if sec else (None, name)
    order = [number(x, where) for x in items(text)] if text else list(range(len(records)))
    if sorted(order) != list(range(len(records))):
        raise BattleError("%s: every number from 0 to %d once" % (where, len(records) - 1))
    at, out = [0] * len(records), b""
    for n in order:
        at[n] = len(out)
        out += records[n]
    return out, at


def fields_of(sec, records, names):
    return [r.read(sec, names) for r in records]


# --- the files: name, the ranges they give, text(data, names) -> lines, build(path, names) -> {range: bytes} ---

def monsters_text(d, names):
    reward, thought = places(d, "reward_addresses"), places(d, "thought_addresses")
    record = places(d, "monster_addresses")
    out = legend("The monsters.", [("name", "up to 13 letters")] + [x for r in (MONSTER, SIZE, BONUS, REWARD) for x in r.legend()] +
                 [("thought", "what the spell that reads its mind shows")])
    out += section("order", None, None, order_lines("records", record, 16) + order_lines("rewards", reward, 6))
    for n in range(MONSTERS):
        out += section("monster", n, names.tables["monster"][n],
                       [("name", shown(X.NAMES, d["monster_names"][13 * n:13 * n + 13]))] + MONSTER.show(d["monster_records"], record[n], names) +
                       SIZE.show(d["monster_sizes"], n, names) + BONUS.show(d["monster_bonuses"], n, names) + REWARD.show(d["reward_records"], reward[n], names) +
                       [("thought", X.BATTLE.show(text_at(d["thought_texts"], thought[n])))])
    return out


def monsters_build(path, names):
    got = parse(path, {"order": None, "monster": MONSTERS})
    rows = [got["monster"][n] for n in range(MONSTERS)]
    monster, size, bonus, reward, name, thought = [], b"", b"", [], b"", []
    for s in rows:
        a, b, c, r = fields_of(s, (MONSTER, SIZE, BONUS, REWARD), names)
        monster.append(a)
        size += b
        bonus += c
        reward.append(r)
        if c[0] >> 4 > 10:
            raise BattleError("%s: bonusChance is 0 to 10" % s.where)
        if c[0] & 15 > 5:
            raise BattleError("%s: there are 5 kinds of bonus" % s.where)
        text, where = s.get("name")
        name += padded(X.NAMES, text or '""', where, 13)
        thought.append(text_field(s, X.BATTLE, "thought"))
        s.done()
    order = got["order"][0]
    records, at = in_order(order, "records", monster)
    rewards, reward_at = in_order(order, "rewards", reward)
    order.done()
    texts, text_places = pool([t for t, _w in thought], [w for _t, w in thought])
    return {"monster_records": records, "monster_addresses": addresses("monster_addresses", at), "monster_sizes": size, "monster_bonuses": bonus,
            "reward_records": rewards, "reward_addresses": addresses("reward_addresses", reward_at), "monster_names": name,
            "thought_texts": texts, "thought_addresses": addresses("thought_addresses", text_places)}


def attacks_text(d, names):
    out = legend("The attacks of the monsters. Those from %d on have a name but no record." % ATTACK_COUNT, [("name", "up to 13 letters")] + ATTACK.legend())
    for n in range(ATTACK_NAME_COUNT):
        out += section("attack", n, names.tables["attack"][n], [("name", shown(X.ATTACK_NAMES, d["attack_names"][13 * n:13 * n + 13]))] +
                       (ATTACK.show(d["attack_records"], 4 * n, names) if n < ATTACK_COUNT else []))
    return out


def attacks_build(path, names):
    got = parse(path, {"attack": ATTACK_NAME_COUNT})["attack"]
    name, records = b"", b""
    for n in range(ATTACK_NAME_COUNT):
        text, where = got[n].get("name")
        name += padded(X.ATTACK_NAMES, text or '""', where, 13)
        if n < ATTACK_COUNT:
            records += ATTACK.read(got[n], names)
        got[n].done()
    return {"attack_names": name, "attack_records": records}


def packs_text(d, names):
    out = legend("The packs: three formations each; the map says which pack a touch brings, and one of the three comes (7E:004A).", [("formations", "three numbers of formations")])
    data = d["pack_records"]
    for n in range(512):
        r = data[4 * n:4 * n + 4]
        if r[3] >> 3:
            raise BattleError("pack %d: bits that are not known" % n)
        out += section("pack", n, None, [("formations", ", ".join(str(r[i] | (r[3] >> i & 1) << 8) for i in range(3)))] if any(r) else [])
    return out


def packs_build(path, names):
    got, out = parse(path, {"pack": 512})["pack"], b""
    for n in range(512):
        text, where = got[n].get("formations")
        three = [number(x, where, 0, 511) for x in items(text or "0, 0, 0")]
        if len(three) != 3:
            raise BattleError("%s: three numbers" % where)
        out += bytes(x & 0xFF for x in three) + bytes([sum((x >> 8) << i for i, x in enumerate(three))])
        got[n].done()
    return {"pack_records": out}


def empty_place(i):
    """What the ROM has for a place that no monster takes: monster 0 at a place of its own."""
    return bytes((0, 0x0F + 0x20 * i, 0xF7))


def formations_text(d, names):
    out = legend("The formations: which monsters stand where.", FORMATION.legend() + [
        ("place1-place8", "monster, x, y; 'hidden' behind it: it is not there at the start. x and y are points on the screen"),
        ("free1-free8", "the same three for a place that nobody takes, when they are not the usual ones; nothing reads them"),
        ("blank", "yes: all bytes are 0")])
    for n in range(512):
        r = d["formation_places"][26 * n:26 * n + 26]
        fields = FORMATION.show(d["formation_records"], 3 * n, names)
        if not any(r):
            out += section("formation", n, None, fields + [("blank", "yes")])
            continue
        for i in range(8):
            three, there, hidden = r[2 + 3 * i:5 + 3 * i], r[0] & 0x80 >> i, r[1] & 0x80 >> i
            if there or hidden or three != empty_place(i):
                fields.append(("%s%d" % ("place" if there else "free", i + 1), "%s, %d, %d%s" % (names.show("monster", three[0]), three[1], three[2], ", hidden" if hidden else "")))
        out += section("formation", n, None, fields)
    return out


def formations_build(path, names):
    got, records, out = parse(path, {"formation": 512})["formation"], b"", b""
    for n in range(512):
        s = got[n]
        records += FORMATION.read(s, names)
        blank, where = s.get("blank")
        if blank not in (None, "yes"):
            raise BattleError("%s: yes or nothing" % where)
        if blank:
            s.done()
            out += bytes(26)
            continue
        there = hidden = 0
        body = b""
        for i in range(8):
            text, where = s.get("place%d" % (i + 1))
            free, free_where = s.get("free%d" % (i + 1))
            if text and free:
                raise BattleError("%s: the place is taken" % free_where)
            v, where = items(text or free or ""), where if text else free_where
            if not v:
                body += empty_place(i)
                continue
            if not (len(v) == 3 or len(v) == 4 and v[3] == "hidden"):
                raise BattleError("%s: monster, x, y and perhaps 'hidden'" % where)
            body += bytes((names.read("monster", v[0], where), number(v[1], where, 0, 255), number(v[2], where, 0, 255)))
            there |= 0x80 >> i if text else 0
            hidden |= 0x80 >> i if len(v) == 4 else 0
        s.done()
        out += bytes((there, hidden)) + body
    return {"formation_records": records, "formation_places": out}


def things_text(d, names):
    out = legend("The things: weapons, armour, accessories and all others.", [("name", "up to 15 letters, the first is its picture")] + THING.legend() + [
        ("price", "in a shop; half of it for the one who sells"), ("window", "for things 0 to 39: frames from the start of the attack; a press counts from the first to the fourth, and fully from the second to the third"),
        ("description", "in the menu; [line] is a new line")])
    at = places(d, "thing_text_addresses")
    for n in range(THINGS):
        fields = [("name", shown(X.NAMES, d["thing_names"][15 * n:15 * n + 15]))] + THING.show(d["thing_records"], 18 * n, names)
        if u16(d["thing_prices"], 2 * n):
            fields.append(("price", str(u16(d["thing_prices"], 2 * n))))
        if n < TIMED:
            fields.append(("window", ", ".join(map(str, d["weapon_timing"][4 * n:4 * n + 4]))))
        text = text_at(d["thing_texts"], at[n])
        out += section("thing", n, names.tables["thing"][n], fields + ([("description", X.MENU.show(text))] if text else []))
    return out


def window(text, where):
    v = [number(x, where, 0, 255) for x in items(text or "")]
    if len(v) != 4 or sorted(v) != v:
        raise BattleError("%s: four numbers, none smaller than the one before" % where)
    return bytes(v)


def things_build(path, names):
    got = parse(path, {"thing": THINGS})["thing"]
    name, records, prices, timing, texts = b"", b"", [], b"", []
    for n in range(THINGS):
        s = got[n]
        records += THING.read(s, names)
        text, where = s.get("name")
        name += padded(X.NAMES, text or '""', where, 15)
        text, where = s.get("price")
        prices.append(number(text or "0", where))
        if n < TIMED:
            timing += window(*s.get("window"))
        texts.append(text_field(s, X.MENU, "description"))
        s.done()
    body, at = pool([t for t, _w in texts], [w for _t, w in texts])
    return {"thing_names": name, "thing_records": records, "thing_prices": words(prices), "weapon_timing": timing, "thing_texts": body,
            "thing_text_addresses": addresses("thing_text_addresses", at)}


def spells_text(d, names):
    out = legend("The spells: 0 to 26 of the party, from 64 on of the monsters.", [("name", "up to 15 letters, the first is its picture")] + SPELL.legend() + [
        ("description", "in the menu, for spells 0 to 26; [line] is a new line")])
    at = places(d, "spell_text_addresses")
    for n in range(SPELLS):
        fields = [("name", shown(X.NAMES, d["spell_names"][15 * n:15 * n + 15]))] + SPELL.show(d["spell_records"], 12 * n, names)
        if n < DESCRIBED_SPELLS:
            fields.append(("description", X.MENU.show(text_at(d["spell_texts"], at[n]))))
        out += section("spell", n, names.tables["spell"][n], fields)
    return out


def spells_build(path, names):
    got = parse(path, {"spell": SPELLS})["spell"]
    name, records, texts = b"", b"", []
    for n in range(SPELLS):
        s = got[n]
        records += SPELL.read(s, names)
        text, where = s.get("name")
        name += padded(X.NAMES, text or '""', where, 15)
        if n < DESCRIBED_SPELLS:
            texts.append(text_field(s, X.MENU, "description"))
        s.done()
    body, at = pool([t for t, _w in texts], [w for _t, w in texts])
    return {"spell_names": name, "spell_records": records, "spell_texts": body, "spell_text_addresses": addresses("spell_text_addresses", at)}


STATES_FILE = (("newgame", "new_game"), ("demo", "demo_state"))


def bag_text(data, names):
    out = []
    for name, at, count in BAGS:
        row = data[at:at + count]
        last = max([i + 1 for i, v in enumerate(row) if v != 0xFF] or [0])
        if last:
            out.append((name, ", ".join("none" if v == 0xFF else names.show("thing", v) for v in row[:last])))
    return out


def members_text(d, names):
    out = legend("The members, and with what a game (newgame) and a demonstration (demo) begins.", [("name", "up to 10 letters")] + MEMBER.legend() + [
        ("equipment, things", "in the bag, up to 30"), ("specials", "special things, up to 15")] + PURSE.legend())
    for n in range(MEMBERS):
        out += section("member", n, names.tables["member"][n], [("name", shown(X.MENU, d["member_names"][10 * n:10 * n + 10]))])
    for kind, table in STATES_FILE:
        for n in range(MEMBERS):
            out += section(kind, n, names.tables["member"][n], MEMBER.show(d[table], 20 * n, names))
        out += section(kind + "bag", None, None, bag_text(d[table], names) + PURSE.show(d[table], 0, names))
    return out


def members_build(path, names):
    got = parse(path, {"member": MEMBERS, "newgame": MEMBERS, "newgamebag": None, "demo": MEMBERS, "demobag": None})
    out = {"member_names": b""}
    for n in range(MEMBERS):
        s = got["member"][n]
        text, where = s.get("name")
        out["member_names"] += padded(X.MENU, text or '""', where, 10)
        s.done()
    for kind, table in STATES_FILE:
        body = b""
        for n in range(MEMBERS):
            body += MEMBER.read(got[kind][n], names)
            got[kind][n].done()
        s = got[kind + "bag"][0]
        for name, _at, count in BAGS:
            text, where = s.get(name)
            row = [0xFF if x == "none" else names.read("thing", x, where) for x in items(text or "")]
            if len(row) > count:
                raise BattleError("%s: %d places" % (where, count))
            body += bytes(row) + b"\xFF" * (count - len(row))
        out[table] = body + PURSE.read(s, names)[175:]
        s.done()
    return out


GROWTH = ("growth", "bonus", "spell")


def levels_text(d, names):
    out = legend("The levels 2 to 30, and the experience that events of the field can give (fieldexperience).", [
        ("experience", "that a member needs for this level"), ("growth_...", "of a member: most HP, attack, defence, magic attack, magic defence"),
        ("bonus_...", "the same five, for the choice of the player: HP, or attack and defence, or both of magic"), ("spell_...", "spell that the member learns"),
        ("amounts", "of the field, by their number")])
    who = names.tables["member"]
    for i, level in enumerate(LEVELS):
        fields = [("experience", str(u16(d["level_experience"], 2 * i)))]
        for kind, table in zip(GROWTH, ("level_growth", "level_bonuses")):
            for m in range(MEMBERS):
                hp, a, b = d[table][15 * i + 3 * m:15 * i + 3 * m + 3]
                fields.append(("%s_%s" % (kind, who[m]), "%d, %d, %d, %d, %d" % (hp, a >> 4, a & 15, b >> 4, b & 15)))
        fields += [("spell_" + who[m], names.show("spell", v)) for m, v in enumerate(d["level_spells"][5 * i:5 * i + 5]) if v != 0xFF]
        out += section("level", level, None, fields)
    data = d["field_experience"]
    return out + section("fieldexperience", None, None, [("amounts", ", ".join(str(u16(data, i)) for i in range(0, len(data), 2)))])


def levels_build(path, names):
    got = parse(path, {"level": 31, "fieldexperience": None}, {"level": 2})
    who, exp, growth, spells = names.tables["member"], [], {"growth": b"", "bonus": b""}, b""
    for level in LEVELS:
        s = got["level"][level]
        text, where = s.get("experience")
        exp.append(number(text or "", where, 0, 9999))
        if exp[1:] and exp[-1] < exp[-2]:
            raise BattleError("%s: less than for the level before" % where)
        for kind in ("growth", "bonus"):
            for m in range(MEMBERS):
                text, where = s.get("%s_%s" % (kind, who[m]))
                v = [number(x, where, 0, 255 if not i else 15) for i, x in enumerate(items(text or ""))]
                if len(v) != 5:
                    raise BattleError("%s: five numbers" % where)
                growth[kind] += bytes((v[0], v[1] << 4 | v[2], v[3] << 4 | v[4]))
        for m in range(MEMBERS):
            text, where = s.get("spell_" + who[m])
            v = 0xFF if text in (None, "none") else names.read("spell", text, where)
            if v != 0xFF and v > 31:
                raise BattleError("%s: a member can know the spells 0 to 31" % where)
            spells += bytes([v])
        s.done()
    s = got["fieldexperience"][0]
    text, where = s.get("amounts")
    amounts = [number(x, where, 0, 9999) for x in items(text or "")]
    if len(amounts) != RANGES["field_experience"][1] // 2:
        raise BattleError("%s: %d numbers" % (where, RANGES["field_experience"][1] // 2))
    s.done()
    return {"level_experience": words(exp), "level_growth": growth["growth"], "level_bonuses": growth["bonus"], "level_spells": spells, "field_experience": words(amounts)}


def shops_text(d, names):
    out = legend("The shops.", SHOP.legend() + [("things", "up to 15")])
    data = d["shop_records"]
    for n in range(len(data) // 16):
        row = data[16 * n + 1:16 * n + 16]
        last = max([i + 1 for i, v in enumerate(row) if v != 0xFF] or [0])
        out += section("shop", n, None, SHOP.show(data, 16 * n, names) + ([("things", ", ".join("none" if v == 0xFF else names.show("thing", v) for v in row[:last]))] if last else []))
    return out


def shops_build(path, names):
    count = RANGES["shop_records"][1] // 16
    got, out = parse(path, {"shop": count})["shop"], b""
    for n in range(count):
        s = got[n]
        text, where = s.get("things")
        row = [0xFF if x == "none" else names.read("thing", x, where) for x in items(text or "")]
        if len(row) > 15:
            raise BattleError("%s: 15 things at most" % where)
        out += SHOP.read(s, names) + bytes(row) + b"\xFF" * (15 - len(row))
        s.done()
    return {"shop_records": out}


def backdrops_text(d, names):
    out = legend("The backdrops of the battles, and which one a map has.", BACKDROP.legend() + [
        ("event", "event of the battle that runs with it"), ("backdrops", "of a map: for its four kinds of ground")])
    for n in range(256):
        event = d["backdrop_events"][n]
        fields = BACKDROP.show(d["backdrop_records"], 8 * n, names) if n < 64 else []
        if n < 64 or event != 0xFF:
            out += section("backdrop", n, None, fields + ([] if event == 0xFF else [("event", str(event))]))
    for n in range(64):
        out += section("area", n, None, [("backdrops", ", ".join(map(str, d["map_backdrops"][4 * n:4 * n + 4])))])
    return out


def backdrops_build(path, names):
    got = parse(path, {"backdrop": 64, "area": 64})
    records, events, areas = b"", b"", b""
    for n in range(64):
        s = got["backdrop"][n]
        records += BACKDROP.read(s, names)
        text, where = s.get("event")
        events += bytes([0xFF if text in (None, "none") else number(text, where, 0, 254)])
        s.done()
        s = got["area"][n]
        text, where = s.get("backdrops")
        four = [number(x, where, 0, 63) for x in items(text or "")]
        if len(four) != 4:
            raise BattleError("%s: four numbers" % where)
        areas += bytes(four)
        s.done()
    return {"backdrop_records": records, "backdrop_events": events + b"\xFF" * 192, "map_backdrops": areas}


class Texts:
    """A file of numbered texts: 'number = "text"', 'number = other number' for one that is the same, '- = "text"' for one that nobody asks for;
    'skip 1' behind a text: its address is that of the second byte."""

    def __init__(self, table, letters, head):
        self.table, self.letters, self.head = table, letters, head

    def text(self, d, names):
        data, at = d[ADDRESSES[self.table]], places(d, self.table)
        out, same, pos, found = legend(self.head, []) + [""], [], 0, 0
        while pos < len(data):
            t = text_at(data, pos)
            who = [n for n, a in enumerate(at) if pos <= a <= pos + len(t)]
            found += len(who)
            skip = {at[n] - pos for n in who}
            if len(skip) > 1:
                raise BattleError("%s: two addresses in one text" % self.table)
            skip = max(skip, default=0)
            out.append("%s = %s%s" % (who[0] if who else "-", self.letters.show(t), " skip %d" % skip if skip else ""))
            same += [(n, who[0]) for n in who[1:]]
            pos += len(t) + 1
        if found != len(at):
            raise BattleError("%s: an address outside of the texts" % self.table)
        return out + ["%d = %d" % x for x in sorted(same)]

    def build(self, path, names):
        count, found, texts, wheres, same = RANGES[self.table][1] // 2, {}, [], [], {}
        for where, line in read_lines(path):
            left, sign, right = (x.strip() for x in line.partition("="))
            if not sign:
                raise BattleError("%s: 'number = \"text\"', not '%s'" % (where, line))
            n = None if left == "-" else number(left, where, 0, count - 1)
            if n is not None and (n in found or n in same):
                raise BattleError("%s: %d stands there twice" % (where, n))
            if n is not None and not right.startswith('"'):
                same[n] = number(right, where, 0, count - 1), where
                continue
            m = re.fullmatch(r'(.*") +skip +(\d+)', right)
            text = self.letters.read(m[1] if m else right, where)
            skip = int(m[2]) if m else 0
            if skip > len(text):
                raise BattleError("%s: the text has %d bytes" % (where, len(text)))
            if n is not None:
                found[n] = len(texts), skip
            texts.append(text)
            wheres.append(where)
        for n, (other, where) in same.items():
            if other not in found:
                raise BattleError("%s: %d has no text of its own" % (where, other))
        left = [n for n in range(count) if n not in found and n not in same]
        if left:
            raise BattleError("%s: %s is missing" % (os.path.basename(path), ", ".join(map(str, left[:9]))))
        body, at = pool(texts, wheres)
        own = [found[same[n][0] if n in same else n] for n in range(count)]
        return {ADDRESSES[self.table]: body, self.table: addresses(self.table, [at[i] + skip for i, skip in own])}


SPEECH = Texts("speech_addresses", X.BATTLE, """What is said in a battle; the scripts of the monsters ask for it by its number.
[next] empties the window, [key] waits for a button and empties it, [wait] waits for a button or one second, [second] one second,
[pause 3] 30 frames.""")
NOTICE = Texts("notice_addresses", X.BATTLE, """What the battle and its menu say themselves. [experience], [thing], [coins], [member], [value] and [spell] put these in.""")
FILES = {
    "monsters.txt": (monsters_text, monsters_build), "attacks.txt": (attacks_text, attacks_build), "packs.txt": (packs_text, packs_build),
    "formations.txt": (formations_text, formations_build), "things.txt": (things_text, things_build), "spells.txt": (spells_text, spells_build),
    "members.txt": (members_text, members_build), "levels.txt": (levels_text, levels_build), "shops.txt": (shops_text, shops_build),
    "backdrops.txt": (backdrops_text, backdrops_build), "speech.txt": (SPEECH.text, SPEECH.build), "notices.txt": (NOTICE.text, NOTICE.build),
}


def names_of(d, songs):
    """The words of all kinds, from the names in the ROM."""
    def rows(table, size):
        return [d[table][i:i + size].rstrip(b" ") for i in range(0, len(d[table]), size)]
    return Names({"monster": X.symbols(rows("monster_names", 13), "monster"), "attack": X.symbols(rows("attack_names", 13), "attack"),
                  "thing": X.symbols(rows("thing_names", 15), "thing"), "spell": X.symbols(rows("spell_names", 15), "spell"),
                  "member": X.symbols(rows("member_names", 10), "member"), "song": list(songs), "event": [], "number": []})
