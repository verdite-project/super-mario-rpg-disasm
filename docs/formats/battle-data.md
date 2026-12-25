# Tables of the battle

Banks F9 and FA hold what the rules of the battle work with. Each begins with words: the addresses of its tables. All code that reads the tables
adds to these words (`lda f:Battle_ThingPointer`), so a table can move when its word follows.
`tools/formats/battle/` writes them as text files below `assets/battle/` and builds them back; the scripts of the monsters have a
[codec of their own](monster-scripts.md).

```sh
python tools/formats/battle/cli.py extract
python tools/formats/battle/cli.py verify       # there and back in a fresh directory, compared with the ROM
python tools/formats/battle/cli.py stats        # every range with address and size
python tools/formats/battle/selftest.py errors  # mistakes that are refused
```

## The files

| File | What a section is |
|---|---|
| `monsters.txt` | a monster: name, values, protection, elements, states, size, bonus, reward, what the mind-reading spell shows |
| `attacks.txt` | an attack of a monster: name, strength, chance, states, boosts. 224 have a name, 129 a record |
| `packs.txt` | a pack: three formations, one of which comes |
| `formations.txt` | a formation: up to eight monsters with their places, hidden ones, song, chance to run, event at the start |
| `things.txt` | a thing: name, who can wear it, values, elements, states, routine, price, window for the timed press, description |
| `spells.txt` | a spell: name, FP, targets, element, power, chance, states, routine, description |
| `members.txt` | names of the members; members and bags of a new game and of the demonstration |
| `levels.txt` | experience, growth, bonus and spell of the levels 2 to 30; amounts of experience for events of the field |
| `shops.txt` | up to 15 things, the discount |
| `backdrops.txt` | pictures, map, colours and event of a backdrop; the four backdrops of each map area |
| `speech.txt` | texts that scripts of monsters ask for |
| `notices.txt` | texts of the battle's own code |

```
monster 1 spikey          ; what it is, its number, its word
  hp = 20
  nullElements = jump
```

- The top of each file explains its fields. A field that is not there has its usual value: 0, nothing or nobody.
- **Words.** The third word of a section stands for the number in all other files, also in the scripts of the monsters: things in shops, spells of the levels, monsters of
  formations. It comes from the name in the ROM; a second one of the same name has its number behind it. It can be changed, in all files that
  use it. A number is always accepted too, except where the words are numbers themselves: `capture` and `escape`.
- `;` begins a remark. Numbers are decimal, or `$1F`.
- `unread0D = bit0`: bits that are set in the ROM but that nothing reads. They are kept.
- `order` in `monsters.txt`: the order of the records in the ROM, which is not that of the numbers.
- Refused, with file, line and field: numbers out of range, per cent above 100, unknown words and fields, names that are too long, letters that the font does not have, sections that are missing or doubled.

## Text

A letter stands for itself; `[$8E]` is any byte. The names have a font of their own (E4:9400), where some bytes are pictures: `[fist]`, `[hammer]`, `[shell]`, `[heart]`, `[note]`, `[fan]`, `[chain]`, `[stick]`,
`[fork]`, `[bottle]`, `[square]`, `[bomb]`, `[shirt]`, `[ring]`, `[can]`, `[star]`, `[blank]`. The texts of the battle have the font at F7:C000.

| Word | Byte | In `speech.txt`, `notices.txt` and `thought` (C1:5598) |
|---|---|---|
| `[next]` | `01` | empties the window |
| `[key]` | `02` | waits for a button, then empties it |
| `[wait]` | `03` | waits for a button or a second |
| `[second]` | `0C` | one second |
| `[pause N]` | `0D N` | N * 10 frames |
| `[experience]` `[thing]` `[coins]` `[member]` `[value]` `[spell]` | `1C`, `30`-`37` | puts in a number or a name |

In the descriptions of the menu `[line]` (`01`) is a new line. They have the small font at F7:D800, 16 bytes for each letter from `$20` on, widths at E4:9380 (C3:686D); it knows
fewer signs, and - and ' are `$7D` and `$7E` there.

Names have a fixed length: 13 letters for monsters and attacks, 15 for things and spells (the first is the picture), 10 for members. All other texts can have any length; their addresses
are calculated.

## Bank F9

| Address | Entries | What | Read by |
|---|---|---|---|
| 0000 | 19 words | addresses of the tables | |
| 0026, 0226 | 256 * 2, 256 * 16 | monsters | `Record_ReadMonster`, C2:9325 |
| 1226 | 129 * 4 | attacks | `Record_ReadAttack` |
| 142A, 162A | 256 * 2, 256 * 6 | rewards | `Record_ReadReward` |
| 1C2A-2229 | | unused: zeros. The words 0006 and 0008 lead here, and nothing reads them | |
| 222A | 512 * 4 | packs; bits 0-2 of the last byte are the ninth bits of the three numbers | C2:90CA, C0:C5E0 |
| 2A2A-2AA9 | | unused: zeros, word 000C | |
| 2AAA | 512 * 3 | formations | C2:914A, C1:6E46, C0:C61A |
| 30AA, 32AA | 256 * 2 | scripts of the monsters | `MonsterScript_Start` |
| 59F4 | 224 * 13 | names of the attacks | C2:41B1 |
| 6554, 6754 | 256 * 2 | speech. Address 24 is that of the second byte of its text (`skip 1`) | C2:268A, C2:4B91 |
| 92D1 | 256 * 13 | names of the monsters | C1:6C05 |
| 9FD1, A1D1 | 256 * 2 | thoughts of the monsters | C2:4BAE |
| B644 | 64 * 8 | backdrops | C1:2202, C1:2214, C1:227D |
| B844 | 256 | event of a backdrop; two have one. Only 64 backdrops exist: the rest is $FF | C2:91A3 |
| B944 | 256 | size of a monster's picture | C2:9426 |
| BA44 | 64 * 4 | backdrops of a map area | C0:57EE |
| BB44 | 256 | bonus for beating a monster | `Bonus_Draw` |
| BC44 | 10 words | experience for events of the field | `Levels_AddFieldExperience` |
| BC58-BFFF | | unused: zeros. The scripts take the number of an experience from four bits: 10 to 15 would be read here, and no script or chest has them | |
| C000 | 512 * 26 | places of a formation: bits of those that are taken and hidden, then number, x, y of eight. Read at its fixed address | C2:9364-9396 |
| F400-FFFF | | unused: zeros | |

## Bank FA

| Address | Entries | What | Read by |
|---|---|---|---|
| 0000 | 22 words | addresses of the tables | |
| 002C | 181 bytes | members and bags of a new game, as the save holds them at 7F:F800 | C2:9907 |
| 00E1 | 6 * 18 | records of an unknown use | only `Record_ReadUnused`, a job of `Record_Read` that nobody asks for |
| 014D | 256 * 18 | things | `Record_ReadThing` |
| 134D | 5 * 10 | names of the members | C0:605F, C1:56D0 |
| 137F | 128 * 15 | names of the spells | C1:56EB, C2:41E5 |
| 1AFF, 1B39, 1CEC | 29 * 2, * 15, * 15 | experience, growth, bonus | `Levels_Share`, `LevelUp_AddGrowth`, `LevelUp_Confirm` |
| 1E9F-20F0 | | unused: $02. No address leads here, and the 29 levels in front of it end here | |
| 20F1 | 128 * 12 | spells | `Record_ReadSpell` |
| 26F1, 274D | 46 * 2 | notices | C1:6CAE, C1:7875, C2:22B5 |
| 2A00-2B7F | 128 * 2 | unused: addresses of 128 bytes $02. Nothing reads word 0016 | |
| 2B80, 2BB6 | 27 * 2 | descriptions of the spells | C3:6558 |
| 2F20, 3120 | 256 * 2 | descriptions of the things | C3:6529 |
| 40F2 | 256 * 2 | prices | C3:7A87, C0:C57F |
| 42F2, 4386, 4388 | 3, 2, 2 bytes | unused: the words 001E, 0022, 0024 lead here, and nothing reads them | |
| 42F5 | 29 * 5 | spells of the levels | `LevelUp_AddSpell` |
| 438A | 40 * 4 | windows of the timed press for the things 0 to 39 | `Record_ReadWeaponTiming` |
| 442A | 181 bytes | members and bags of the demonstration | C2:96E5, C2:994A, C2:99B0 |
| 44DF | 33 * 16 | shops | C3:3CC1 |
| 46EF | 256 * 15 | names of the things | C0:60B9, C1:56B4 |
| 55EF-5FFF | | unused: zeros | |
| 6000-ED43 | | events of the battle, in the language of the engine in bank C1; not part of this codec | C1 |
| ED44-FFFF | | zeros behind them | |

"Unused" rests on this: every table is reached through its word at the start of the bank, or for F9:C000 at a fixed address. All instructions
that name a word are in the database (`python tools/show.py --refs F9:0006`), and the readers of the tables in front multiply an index by the
size of a record, with the number of entries given here. The unused ranges are named as room (`filler`, `db/modules/rules/trace.txt`), so longer texts and scripts take theirs from them.

## Fields that need a word more

- **Things, `does`.** `immune`: the states are those that the thing keeps off. `boosts`, `cures`: what it does when used. `party`, `fp` and `hp` tell the menu whom it is for and what it fills up.
- **`targets`** of things and spells (C1:924D, `Target_ForRecord`): `choose`: the cursor can go to another; without `foes` it begins on the own side; `sideFixed` keeps it there. `beaten`: those that are beaten can be chosen too.
- **Shops:** bit 0 `once` sells each thing once. Bit 1 is set in one shop, and the code of the shops (C3:3CC1) does not test it.
- **Attacks:** the power of a magic attack is its strength ([battle-rules.md](../battle-rules.md#damage)).
- **Levels:** `growth_x` and `bonus_x` have five values: HP, attack, defence, magic attack, magic defence. All but the HP are 0 to 15.
- **`free1`-`free8`** of a formation: places that no monster takes. The ROM has the numbers of monsters there that were taken out; nothing reads them.
