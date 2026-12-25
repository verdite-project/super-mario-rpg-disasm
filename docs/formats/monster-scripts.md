# Scripts of the monsters

Every monster has a script of its own in bank F9: 256 addresses at F9:30AA (`MonsterScript_Addresses`), 256 scripts from F9:32AA on
(`MonsterScript_Scripts`). `tools/formats/monster/` writes each as a text file `assets/monster/NNN_name.txt` and builds all of them back.

```sh
python tools/formats/monster/cli.py extract
python tools/formats/monster/cli.py verify       # there and back in a fresh directory, compared with the ROM
python tools/formats/monster/cli.py stats        # how often the ROM uses each command and condition
python tools/formats/monster/selftest.py errors  # mistakes that are refused; every first byte with 200 different parameters there and back
```

## How a script runs

`MonsterScript_NextCommand` (C2:A38C) reads the commands. A script has two parts, each ended by `$FF`:

- `turn:` runs when it is the monster's turn (`Rules_RunScript`), up to the next command that is an action, such as an attack. The
  engine then shows this action and calls again for the next one, until the turn is over. The place in the script is kept in the monster's record
  (`Fighter::scriptPos`): after `end_turn` the next turn goes on behind it, after the end of the part it starts from the top.
- `reaction:` runs after something hit the monster (`Rules_RunReactions`), also when that beat it. Then every condition is false but `if beaten self`, and what
  stands behind this one runs as usual. A monster that the script keeps from its end this way needs `stays` in its `traits`.

`else` has two uses, because there is only one command for both. Reached from above it leaves the part. An `if` that is false goes on
behind the next `else`, whatever stands between. So several `if` in a row mean *and*, and there are no blocks in blocks:

```
turn:
  if below own, 3
    if alone
    attack 5
  else
  random_attack 1, 2, none
```

Both must be true for attack 5; when one is not, the line behind `else` runs. An `if` without an `else` behind it in its part would run on behind the end of
the script, so the codec refuses it.

Numbers can stand for all words. `none` in `random_attack`, `random_thing` and `random_spell` is a place that does nothing (`$FB`): the
monster then has no action. `bytes $F5` writes any command that has no form of its own; its numbers are taken as they are.

## Commands

Lengths: C2:B234. The table that the codec uses is `COMMANDS` in `tools/formats/monster/monsterscript.py`.

| Bytes | Line | Effect |
|---|---|---|
| `00`-`DF` | `attack A` | the attack, on the targets that `target` chose, or else on a random member |
| `E0 a b c` | `random_attack A, B, C` | one of three |
| `E1 a b c` | `random_thing A, B, C` | one of three things; no script has it |
| `E2 c` | `target C` | chooses the targets for the next attack |
| `E3 n` | `say N` | text N of `assets/battle/speech.txt`; the codec puts its beginning behind the line as a remark |
| `E4 a w w` | `action6 A, W` | action 6 of the engine; no script has it |
| `E5 n` | `event N` | an event of the battle (FA:6000) |
| `E6 f v` | `add_one V`, `take_one V` | variable + 1, - 1 |
| `E7 f v b` | `set V, BITS`, `unset V, BITS` | sets or takes away bits of a variable |
| `E8 v` | `clear V` | variable = 0 |
| `E9 a b` | `leave A, B` | leaves as after an action, without one; no script has it |
| `EA f x c` | `remove C`, `bring_back C`, `bring_back_as_before C` | out of the battle as beaten; in it again, with all HP; with the HP it had when it was taken out, which are 0 when a hit has beaten it. Behind these two the script goes on |
| `EB f c` | `protect C`, `unprotect C` | nothing hurts the first of the chosen fighters; the end of this |
| `EC` | `end_battle` | |
| `ED n` | `random N` | 0 to N-1 into the variable `random` |
| `EE` | `stuck` | does not step on: the game hangs; no script has it |
| `EF n` | `cast S` | a spell, on the targets of its record; without the FP, or silent, a text instead |
| `F0 a b c` | `random_spell A, B, C` | one of three |
| `F1 n` | `sequence N` | a movement of the monster's own object |
| `F2 f p` | `hide P`, `show P` | the monster in place 1 to 8, or `self`: not there, but not beaten; there again |
| `F3 f b` | `allow X`, `forbid X` | commands of all members: `attack`, `special`, `thing`; `forbid` replaces what was forbidden before |
| `F4 n a b` | `special N, A, B` | 0: takes the things of the bag away (A = 0) or gives them back; 1: sets the HP; 2-31 nothing |
| `F5`-`FB` | `bytes $F5` | the turn is over, without a step on; no script has them |
| `FC n a b` | `if ...` | see below |
| `FD` | `end_turn` | the turn is over; the next one goes on here |
| `FE` | `else` | see above |
| `FF` | | written by the codec at the end of a part |

## Conditions

| n | Line | True when |
|---|---|---|
| 0 | `if object_cell A, B` | the word +$3A of its object is not 0; no script has it |
| 1 | `if last_action A, B` | the last hit was one of two kinds: `attack`, `special`, `thing` |
| 2, 3 | `if last_spell A, B`, `if last_thing A, B` | it was one of two spells, things |
| 4 | `if last_element E` | it had one of these elements |
| 5 | `if was_hit` | it took or gave HP |
| 6 | `if hp_of C, N` | a chosen fighter has no more than N * 16 HP; no script has it |
| 7 | `if hp N` | the monster has no more than N HP |
| 8, 9 | `if has_state C, S`, `if has_not_state C, S` | a chosen fighter has one, none of these states |
| 10, 11 | `if turns N`, `if round N` | the monster's turns, the rounds of the battle are at least N; no script has the second |
| 12, 13 | `if below V, N`, `if from V, N` | variable < N, >= N; right only while the two are at most 127 apart |
| 14, 15 | `if level_below C, N`, `if level_from C, N` | meant for the level, but does not work ([battle-rules.md](../battle-rules.md#faults-of-the-original)); no script has them |
| 16 | `if stands C`, `if beaten C` | a chosen fighter is not beaten, is beaten |
| 17, 18 | `if any_set V, BITS`, `if none_set V, BITS` | one, none of the bits of a variable is set |
| 19 | `if formation N` | the battle has this formation |
| 20 | `if alone` | no other monster stands |

## Who is chosen

A member by name (byte 0-4), or: `first_member`, `second_member`, `third_member` by place; `monster_1` to `monster_8`; `self`; `other_monsters`, `another_monster` (at random), `all_monsters`, `any_monster`;
`all_members`, `any_member`; the same for those that are beaten: `beaten_members`, `beaten_member`, `beaten_monsters`, `beaten_monster`, `beaten_monster_1` to `_8`;
`self_or_any` ($1B): itself, or a random monster when it does not stand; `attacker` ($26): does not work.

When the choice finds nobody and takes a random fighter instead, `remove`, `protect` and all conditions that choose count as failed.

## Variables

`v0` to `v15` belong to all monsters of a battle and start at 0; `v16` to `v31` outlast it, in the saved game. Three have a name: `own` (4) and `turns` (6) are the monster's
own, copied from its record before the script and back; `random` (5) is what `random` draws. Bits: `bit0+bit3`.

## Longer scripts

`MonsterScript_Start` finds the second part behind the first *byte* `$FF`, not behind the first command `$FF`. So no parameter in `turn:` can be 255 (`if hp 255`, all eight bits
of a variable, `say 255`); the codec refuses it. In `reaction:` it can.

`build` calculates all addresses. A script can be longer or shorter; what stands behind it moves. The room comes from the unused bytes at the end of bank F9. `order.txt` has the order of the
scripts in the ROM, which is not that of their numbers.

Script 116 belongs to a monster without a name that no formation has. It uses attack 130, but only the attacks 0 to 128 have a record: its values would come from the bytes behind the table.
