# The rules of a battle

Module `rules`, C2:A000-E654: what a hit does, how the monsters think, how a press of a button counts, what a battle
brings. The engine around it (whose turn it is, objects, pictures) is C2:0000-9FFF, the menus of a battle are bank C1.
The tables are in `F9` and `FA`: [formats/battle-data.md](formats/battle-data.md); the scripts of the monsters:
[formats/monster-scripts.md](formats/monster-scripts.md).

Every formula below names the routine that proves it: `python tools/show.py Damage_Compute` prints it. All divisions round
down, random numbers are whole and every value of the range is as likely as the others.

## Interface

The engine calls sixteen far entries at C2:A000-A02D (and three behind them) with `jsl`, in any register widths. Each one
jumps to a frame `RulesEntry_...` that keeps P, DB and D, sets D and DB to 0 and the registers to 16 bits.

| Entry | Does | Input |
|---|---|---|
| `Rules_ResetScriptVariables` | a new battle | |
| `Rules_StartScript` | puts a monster's script at its start | X = monster |
| `Rules_RunScript`, `Rules_RunReactions` | next action of a monster; what it does after a hit | X = monster |
| `Rules_DoAction` | what an attack, a spell or a thing does to its targets | `battleAction`, `actionNumber`, `battleTargets`, `actingFighter` |
| `Rules_StartTurn` | states at the start of a turn | X = fighter |
| `Rules_JudgeTiming` | presses of buttons | X = 0 weapon, 2 defence, 4 spell, 6 before a spell, 8 behind it |
| `Rules_ComputeMember` | values of a member with its equipment | X = member |
| `Rules_AddFieldExperience`, `Rules_ShareExperience` | experience and levels | |
| `Rules_CollectRewards` | experience, coins and thing of a battle | |
| `Rules_PickAnyFighter`, `Rules_ChooseTargets` | targets | X = who chooses, Y = choice |
| `Rules_UseBag` | the three bags | X = job, `$E0` = thing |
| `Rules_DrawMessage`, `Rules_StepLevelUp` | texts by the SA-1, the programme of new levels | |

## Fighters

Three members at 7E:FA80, FB00, FB80 and eight monsters at 7E:FC00-FF80, 128 bytes each: struct `Fighter`
(`db/modules/rules/structs.txt`). A member has its 20 bytes of the saved game at +$10, a monster its 16 bytes of the
table at +$13. The words `speedNow` to `magicDefenceNow` are what the formulas use.

`status`: `FIGHTER_BEATEN` ($40), `FIGHTER_OUT` ($80: an empty place, hidden, or gone). Who has neither *stands* and can be hit.

**A member's values** (`Member_Compute`, `Member_AddThing`): value of the record + weapon + armour + accessory, each a signed byte. Speed,
attack, defence and magic attack do not fall below 0 (after each of the three); magic defence can. Without a weapon the
record 0-4 with the member's number counts as one. Elements and boosts of the three add up.

## A hit

`Action_HitTargets` does this for one target after the other:

1. **Hit or miss** (`Hit_Roll`). A chance of 100 always hits. Else an attack that defeats at once misses whoever is protected from it,
   a monster evades with its own chance (one for physical, one for magic hits), and then the chance of the hit
   decides. Both draw from 0-99. A member has no evasion.
   A member's weapon has 99 %, a thing 100 %, a spell and a monster's attack what their records say.
2. A fighter with `STATE_UNTOUCHABLE` or `PROTECT_ALL` is passed over, unless the hit heals.
3. **Damage** (below).
4. **States** (below).
5. **HP** (`Hit_ChangeHp`): down to 0, or up to the most.
6. At 0 HP the target is beaten (`Fighter_Defeat`), but not a monster with bit 0 of `traits`. A member's weapon may then
   bring the **bonus** of the monster.

A spell that defeats at once and misses still does the usual damage of its values. Such an attack of a monster does nothing when it misses.

### Damage

`Damage_Compute`; the steps in this order, with *A* for the values of the attacker and *T* for those of the target.

| Step | Physical | Magic | Routine |
|---|---|---|---|
| Flag "no damage" | 0 | 0 | `Damage_Compute` |
| Defeats at once, and hit | 9,999 | 9,999 | `Damage_Compute` |
| Share of the HP (spells) | | HP (for healing: most HP) * power / 16 | `Damage_Compute` |
| Attack | *A*.attack | *A*.magic attack + power; 0 when the power is 0; the power alone with the flag "fixed" | `Damage_AttackAndDefence` |
| Spread, a member's weapon only | max(0, attack - v) + 0 to 2v | | `Damage_Compute` |
| Defence, unless the flag says no | - *T*.defence, 1 at least | - *T*.magic defence, 1 at least | `Damage_Compute` |
| Strength of a monster's attack | * 1, 1.5, 2, 4, 8, 16, 32 or 64 | the same | `Damage_ByStrength` |
| Half, once (1 at least) | *A* is afraid or a mushroom, *T* is a mushroom, *T* defends or has the boost of defence | the same with the boost of magic defence | `Damage_ByStates` |
| Half more, once | *T* is afraid or *A* has the boost of attack | the same with the boost of magic attack | `Damage_ByStates` |
| Elements | below | below | `Damage_ByElement` |
| Limit | 9,999 | 9,999 | `Damage_Compute` |

- *v* is the spread in the record of the weapon. An attack that is 0 behind the spread stays 0: only then, and by the elements, can a hit take nothing.
- The power of a monster's magic attack is the number of its strength, 0-7. So a magic attack of strength 0 takes nothing, and strength
  3 adds 3 to the magic attack and then multiplies the difference by 4.
- The two steps "half" and "half more" do not count for healing, all others do.
- A thing has the flags "fixed" and "no defence": its damage is its power, changed only by states and elements. Things that heal have a special routine (below).
- A physical hit ends `STATE_ASLEEP`.

**Elements** (`Damage_ByElement`). The bits are $10-$80, and a hit can have several. When *all* of them are among the elements that
do nothing to the target, the damage is 0. Else, when all are among its second set, a member takes half (1 at least) and a
monster twice as much. Accessory $4C lets a member's element $80 through where it would do nothing.

### States

One byte, `Fighter::states`:

| Bit | Name | Effect |
|---|---|---|
| $01 | `STATE_SILENT` | no special moves |
| $02 | `STATE_ASLEEP` | no command; a physical hit ends it |
| $04 | `STATE_POISONED` | each turn takes a tenth of the HP |
| $08 | `STATE_AFRAID` | gives half, takes half more |
| $10 | `STATE_CONFUSED` | the engine lets the fighter hit anybody |
| $20 | `STATE_MUSHROOM` | no command, gives and takes half, each turn gives a tenth of the HP |
| $40 | `STATE_SCARECROW` | special moves only |
| $80 | `STATE_UNTOUCHABLE` | nothing hits |

- `States_Inflict`: the states of the hit without those that the target is immune to. They take the place of the old ones, but
  only when the byte is not smaller than the old one: a fighter that is afraid cannot fall asleep. They end a defence.
- `Turn_Start`, `Turn_CountStates`: states last for four turns and end at the start of the fifth. The tenth is of the HP left, at least 1; poison leaves 1 HP.
- `States_Cure` takes away the states in the record of the spell or the thing.
- `Fighter::protection` holds the boosts ($08 magic attack, $10 attack, $20 magic defence, $40 defence), `PROTECT_ALL`, `PROTECT_DEFEAT` and
  the defence of this turn. Boosts last until defeat, or until something takes them away.

### Special routines

Spells (`SpellSpecialTable`) and things (`ThingSpecialTable`) can name a routine that does all of the work:

| Spell | | Thing | |
|---|---|---|---|
| 0 | shows the HP of the target | 0 | turns a monster into a thing |
| 1 | nothing | 1 | brings back with all HP |
| 2 | the monster leaves, without reward | 2 | FP |
| 3 | brings back with half of the HP | 3 | raises the five values for good |
| 4 | adds variable 16 of the scripts (7E:E010) to the magic attack | 4 | HP by the power, for all targets, and cures |
| | | 5 | all HP of those that stand, all FP |
| | | 6 | raises the most FP, up to 99 |
| | | 7 | as 0 for all monsters, without a thing |

A monster becomes a thing with 0, 10, 50 or 100 % (chance out of 101, see below) by bits 2 and 3 of `Fighter::chances`; what it becomes is in its reward record. A
failure of routine 0 leaves thing $76.

`Rules_Chance` asks whether a number from 0 to `randomHigh` is below `randomLow`. For hits `randomHigh` is 99, so the
number is a percentage. For the capture, the things of a battle and the bonus it is 100: "10 %" is 10 of 101, and 100 % fails once in 101 times.

## Bonus

`Bonus_Draw`, table F9:[$22], a byte for each monster: a member's weapon that beats it draws with the upper half (0-10, times 10 of 101)
one bonus: 1 both boosts of attack, 2 both boosts of defence, 3 all HP, 4 another turn, 5 sets 7E:FA1F, which the engine passes to the
job that shows what was won (C2:4E62). No bonus comes when the last monster falls.

## Presses

The NMI (C2:9049-906D) writes the buttons that were newly pressed in each frame into a ring of 128 words, `padRing` (40:3E00); `padRingPosition` is the place in it. The SA-1 judges
(`Timing_JudgePress`): there must be exactly one frame with A, B, X or Y between two outer limits; it is better when the press lies between two inner ones.
In a demonstration (`pressAlwaysGood`) every press is good.

| | Limits | Good | Better |
|---|---|---|---|
| Weapon (`Timing_Weapon`) | `windowStart` to `windowEnd` of the weapon, frames from the start of the attack | damage + half | damage + all of it |
| Defence (`Timing_Defence`) | one press alone in the last 62 frames before the hit; 4 to 24 frames back, better 12 to 16 | half of the damage back | all of it back |

The defence works on what the hit has already done: it gives HP back, and a member that fell stands up again with its states and boosts. With an
attack that defeats at once the good press leaves 1 HP.

**Spells** (`TimingSpellTable`, a routine for each of the 32 numbers). `Timing_PrepareSpell` first puts a part of the damage of the spell itself aside,
`Fighter::hitUnit`, 1 at least:

| Spells | Way | More |
|---|---|---|
| 0, 6, 14, 22, 24, 27-31 | one press | a quarter of the damage or of the healing, better a half |
| 7, 21 | one press | a quarter |
| 1, 3 / 2 | a press for each further hit | 1/16 / 1/8 for each |
| 4 / 5 | a press for each further hit on any monster | in full the first time, then 1/8 / 1/16 |
| 11, 15 | many presses, counted by the SA-1 | 1/16 for each, up to the number of the engine |
| 12, 13, 25 | something the engine counts | the same |
| 16, 19, 20 | hold and let go, five steps | 1/4, 1/2, 3/4, 1, 0 |
| 8, 10 | buttons counted by the engine | the spell hits the other monsters too |
| 9 | one press | all HP |
| 17 | one press | both boosts of defence |
| 18 | one press | defeat, 9,999 |
| 23 | one press | only judged here |
| 26 | a press for each further hit on all | 1/16 for each |

## What a battle brings

`Rewards_Collect`, over the monsters that are beaten *and* gone (both bits of `status`):

- Experience: the sum, divided by the number of members (3 at most), rounded up. `Levels_Share` gives it to every member of the
  party, also to those that did not fight. Accessory $50 doubles it for its member. 9,999 is the most.
- Coins: the sum. The engine adds them, up to 999, and doubles them for accessory $58 (C2:92DD).
- One thing: for each monster until one comes up, the rare one with 5 of 101, else the common one with 25 of 101; a monster
  with the same thing in both places always leaves it. With a full bag it is lost.

**Levels** (`Levels_Share`, `LevelUp_Step`): a member rises as long as its experience reaches the entry of its level in FA:[$0C]. `LevelUp_AddGrowth` adds the
growth of the level (HP, and four values up to 255), `LevelUp_AddSpell` the spell, `LevelUp_Confirm` the bonus that the player chooses: attack
and defence, HP, or magic attack and magic defence. The HP become the most HP.

Outside a battle `Rules_AddFieldExperience` gives the experience of an entry of F9:[$24]. The field calls it once with `memberLevels` = 0, which only notes the members and
their levels (C0:07E2), and then for each amount (C0:07D8); `$4F` tells who has risen.

## Proof

`tools/game/battlemodel.py` holds these rules in Python: every attack, spell and thing with all special routines, the start of a turn, the presses for weapon and defence, and
what a battle brings. `tools/game/battlecheck.py` plays the battles of `inputs/battles.jsonl` in the emulator. At each call of `Action_Attack`, `Action_Spell`, `Action_Thing`,
`Turn_Start`, `Timing_Weapon`, `Timing_Defence` and `Rewards_Collect` it writes down the RAM of the battle before and after, and the random numbers in between. The model gets the
RAM before and these numbers; every byte that it leaves is compared with the RAM after.

```sh
python tools/game/battlecheck.py run      # four emulators, six minutes
python tools/game/battlecheck.py check
```

In these 20 battles the model and the game agree on all calls. The last run had 544 of them, with 247 targets hit, healed or missed: 37 attacks with a weapon and 76 of monsters, 44 spells of members and
26 of monsters, 16 things; no byte differs. How many there are changes with the saved states that the battles start from, because the numbers by chance do.

Not in the model: what a press adds to a spell (`Timing_Spell`), and the levels.

`python tools/formats/battle/selftest.py play build/edit` proves the way from the tables to the battle: in an edited game a monster has other HP and a longer script, a spell another
power and a text another length, and all four are seen in the battle.

## Faults of the original

All are proved by the code. The game itself has no script and no thing that sets most of them off, so the last column says what was needed to
see one in the emulator: the game as it is, or a game that was built with an edited table or script. A dash: not tried.

| Where | What | Seen |
|---|---|---|
| `Rules_Chance` with 100 | Draws from 0 to 100 and asks for less than 100: a certain capture fails once in 101 times. | The game as it is: a terrapin (capture 100) and thing 109. From one saved state, with the buttons pressed one frame later each time, 330 throws: the capture failed in the 4 that drew 100, and in no other. |
| `Target_Attacker` | The choice `attacker`, "who hit me last", reads that fighter and then stores the monster itself as the target. No script asks for this choice. | Edited script: the monster that was hit attacks itself. When nobody has hit it yet, it takes a member at random. |
| `MonsterCondition_LevelBelow`, `MonsterCondition_LevelFrom` | They compare a word at `Fighter::level`, whose upper byte is the low byte of the HP. The second counts every target in both cases. No script has them. | Edited script, members of level 20: the compared words were $9D14, $8914 and $9F14. `level_from all_members, 99` is true, and `level_below all_members, 30` too, because these words are negative. |
| `MonsterCommand_Stuck` | Command $EE does not step forward: the game hangs. No script has it. | Edited script: from the first turn of the monster on the processor does not leave `MonsterScript_NextCommand`. |
| `Member_AddThing` | Magic defence has no lower limit, as the four other values have. No thing that can be worn takes any away. | Edited accessory with magic defence -100: a member with 50 fights with -50 ($FFCE). |
| `ThingSpecial_AddValues` | The lasting values are bytes that are added without a limit: above 255 they start from 0. No thing has this routine (`addValues`). | Edited thing with 20 for the magic attack: 250 becomes 14. |
| `Timing_AddCharge` | Stores $0100 at `hitDamage` where the other routines set `targetIsMember` and `attackerIsMember`. The spell itself has left the values of its last target there, a monster, so that `Fighter_Defeat` still takes the right way. | - |
| `Bag_AddSpecial`, `Bag_RemoveSpecial` | They look at 30 places, but only 15 belong to the bag: behind them are the coins (7F:F8AF), the FP and the lasting variables of the monsters' scripts. A 16th special thing would be written there as soon as one of these bytes is $FF. The field gives things with a routine of its own, `Script_GiveThing`, which looks at 15. | - |
| `MonsterScript_Start` | Finds the second part of a script behind the first byte `$FF`, also when this byte is a parameter. No script has such a one, and the build refuses it. | - |

## Work of the SA-1

C2:D237-DC49 runs on the SA-1, whose direct page is the I-RAM that the main processor has at $3000 (`python tools/snesdis.py cpu` lists the ranges): `Timing_JudgePress` and
`Timing_CountRecent`, `BattleText_Build` (makes `battleTextQueue`, 40:7E00, out of a message: letter, font and place, 4 bytes each) and `BattleText_Draw`
(draws some of them in each frame into `battleTextPicture`, 40:6800, through its view with one byte for each point, 61:A000). The main
processor puts the address into `$306E`, clears `$3060`, sets bit 0 of `$3000` and waits in RAM until `$3060` is 1.
