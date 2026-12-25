# Runs in the emulator

The harness is `snesdis.emu` of the toolkit; what it has to know of this game is in `tools/game/emu.py` (named in `game.toml`), with `tools/game/romdata.py` for the tables
of the ROM and `tools/game/saveslot.py` for saved games. The head of each file has the full list of actions, requirements and commands.

```sh
python tools/emu/setup.py                                       # once: fetches the emulator; Windows and the .NET 8 desktop runtime are needed
python tools/emu/mkstate.py --states build/states/base          # the states control and party, half a minute
python tools/emu/jobcmp.py lint LIST.jsonl
python tools/emu/jobcmp.py run LIST.jsonl OUT --states build/states --workers 4
python tools/game/saveslot.py make inputs/saves/shop.txt build/shop.srm
python tools/game/saveslot.py prove                             # the layout of a saved game, on the running game
python tools/game/romdata.py 010                                # ways out, floors, objects and arrivals of a map, as numbers
```

## Input scripts

| script | from | does |
| --- | --- | --- |
| `inputs/power_on.inp` | power-on | title, new game, name, then buttons by chance |
| `inputs/start.inp` | power-on | to the first control, on map 003; `mkstate.py` starts from it |
| `inputs/opening.inp` | power-on | the first castle, its fights and its boss, the scenes behind it, the house, a save at the block of map 010, the menu |
| `inputs/load.inp` | power-on with a battery file | loads the first slot |
| `inputs/shop.inp` | the same, with the file made from `inputs/saves/shop.txt` | talks across a counter, buys two things, leaves the shop |

`opening.inp` was recorded in one session from power-on by a program that looks at the RAM. It must not be put together from pieces that start at saved states: one frame
more or less before the first fight and the fight goes another way.

## Where the state is

The field part and the scripts keep their state in memory that both processors see: I-RAM (`00:3000-37FF`) and BW-RAM (`40:0000-7FFF`; the main processor sees `40:2000-3FFF`
at `00:6000-7FFF`, because it sets BMAPS to 1). The battle keeps it in work RAM. The plug-in reads and writes all three by their address (`snesdis.emu.ram`).

| cell | what | evidence |
| --- | --- | --- |
| `7E:0009-000B` | target of the interrupt, and so the part of the game: `C0:0283` field, `C2:0656` battle, `C3:00DF` pages | set at C0:088E and at the starts of the others |
| `7E:0058` | the page of bank C3: 0 files, 1 menu, 2 world map, 3 shop, 4 saving | index of the table C3:00BD |
| `00:3030` | map, 9 bits | C0:324A writes it, C0:1AE0 finds the record of the map with it |
| `00:3032`, `3033-3037` | number of members, the members | command 36; C0:0B43 saves them |
| `00:3115` | a change of map is waiting | tested at C0:049D |
| `00:316C` | scripts that run: bits 0-3 the four places that take the control, 4-6 those beside them | C0:3C47, C0:B8E6 |
| `00:316D`, `316E` | the place that runs now, the number of its event | C0:3C47, C0:B8E6 |
| `00:3174`, `3172` | a way out was touched, its record in bank DD | C0:04FC on, C0:324A |
| `00:3178` | a page of bank C3 is to open | C0:0474 on |
| `00:3180` | the picture: 0 dark, 1 lit, 4 and 6 getting light, 5 and 7 getting dark | C0:3915, C0:392E |
| `40:2000`, `2002`, `2004` | x, y, height of the hero, 16 to a pixel; other objects every `$60` bytes | C0:32E5; `saveslot.py prove` |
| `40:2D20-2ECB` | a bit for each object of all maps: it is there | C0:9870 |
| `40:2F58` and every `$18` bytes | seven places for scripts: flags, bank at +2, address at +4 | C0:3E93, C0:B8E6 |
| `40:3000-30FF` | words and flags of the scripts, which call them 7000-70FF | C0:BC26 clears them, C0:BC4F finds a bit |
| `7F:F800-FFFF` | what a save holds; the layout is in `saveslot.py` | C3:4B70, C3:4C99 |
| `7E:0700`, `0701` | the battle: bit 0 of the first over, bit 1 all monsters beaten; bit 4 of the second a member has the choice, bit 7 the fighters are up | seen in fights, frame by frame |
| `7E:FA0C` | the points for spells in a battle | C2:9208 writes them at the start, C1:5EEC and C2:C063 after a spell |
| `40:3062` | bits 0-3: four more entries of the menu, see below | C3:1572 |
| `7E:0730` | the fighters aimed at, addresses of records, 0 behind the last | seen while the cursor moved between two |
| `7E:FA0E` | the formation | C2:9130, C2:9325 |
| `7E:FA80`, `FB00`, `FB80`; `FC00` to `FF80` | three members, eight monsters, `$80` bytes each: +0 bits 6-7 not there or beaten, +1 number, +11 life, +13 most life (words) | C2:0127, C2:012D; seen in fights |
| `7F:9800-AFFF` | nothing wrote there on any map, in 17 battles, in the shop and in the menus, each watched every 10 to 12 frames | the plug-in puts its scripts at `7F:A000`. `7E:1000` was no such place: the event of map 177 writes from `7E:0C20` on |

**The player has control** when the field part runs, bits 0-3 of `316C` are 0, nothing waits in `3115`, `316D`, `3174`, `3178`, and `3180` is 1 (`MarioRpg.ready`).

## How a job gets somewhere

The plug-in writes a script of a few bytes into unused work RAM and starts it in the first of the seven places, as C0:B8E6 starts an event. The commands it uses: `36` members,
`4A` battle, `4B` world map, `4C` shop, `4F` page, `50` and `54` things, `68` to a map, `70` light.

A formation is reached by a pack that has it, with the choice among its three set in `7E:004A`. For the 35 formations with monsters that no pack has, the plug-in uses what a
monster's own script can do: it changes the formation in the first round (C1:A0B9). All 398 formations with monsters come up this way, with the monsters of the table in
their places. Formations 12D and 130 change monsters in their first frames, so the check looks at what was there before.

Some maps stay dark, because their event makes the picture light only at another point of the story. After 60 dark frames without a script the plug-in runs command `70`.

## The battery file

Four slots of `$800` bytes from `40:0000`; the head of `saveslot.py` has every field. `prove` has the game save and compares all 2,046 bytes with the memory they come from, then
loads a made file and compares what the game has read. A made save starts without flags of the story unless the description sets them.

## Timed blows

The scripts of the attacks look at the pad themselves. For the hero without a weapon in the first fight, A pressed 35 to 41 frames after the press that confirms the target gives
the full effect, 27 to 34 and 42 to 49 frames the half one (counted by pressing at every frame in turn from one saved state). Other weapons and blocks were not measured. The
profile `fight` and `opening.inp` press A at chance moments, so they meet the window now and then, not each time.

## What the original reads by chance

In some places the original reads bytes that have nothing to do with the purpose. In a moved ROM other bytes lie there, so the result differs although no address is wrong.

The first two spoil many jobs. Before a job starts, the plug-in (`even_out` in `tools/game/emu.py`) sets both right, in the original ROM and in the moved one alike, in the memory of the emulator only:

| place | what the original does | what the plug-in does |
| --- | --- | --- |
| `C1:2214` | adds the address of `GroundColours` twice for the first colour of a battlefield; the game reads a word out of the battle scripts | takes one of the two away |
| `C9:4F3E` | never sets the end of the lists of changes of map `1FE`, the last one; the game goes through thousands of changes that are none | sets the end to the start; not in a job from power-on, where the lists do not exist yet |

So a comparison says nothing about these two places themselves. A run of `run.py` or `compare.py` with an input script has neither, and `audit.py` names C1:2226 among the "reads that reach another byte": it looks at the operand before
the change. The others meet single jobs:

| place | what the original does | jobs |
| --- | --- | --- |
| `C2:BD0D`, `C2:D053`, `C2:CAC6` | uses the number $FFFF for an action and jumps through what stands behind or in front of a table ([battle.md](battle.md#a-choice-that-a-script-takes-away)) | `group_154`, `group_158`, `event_088`, `event_096` |
| `C4:2748` | song 0 is "no song", but its entry in the table is the address `C1:8010`. The command `song8_back` without a song before it plays code as a song | `event_C04` |
| `C1:FFFF` | switches an HDMA channel on when the picture has begun, before the address of its list is loaded ([battle.md](battle.md#the-layers-of-a-picture-part-switched-on-too-late)) | `group_10B`: one picture on `even` |

These jobs prove nothing in a moved ROM, so neither `sample.txt` nor `proof.txt` has them.

## Moved ROMs

`make sample` plays `sample.txt` on two ROMs in which code and data lie elsewhere, `make proof` plays `proof.txt`. Every frame is compared with the original: picture, sound registers, state of the sound CPU, map and video memory.
Which layouts, why these, and what none of them moves: [relocation.md](relocation.md).

| job list | `pad` | `even` |
| --- | --- | --- |
| `sample.txt`, 59 jobs, 56,000 frames | the same picture and sound in all; 57 identical in every channel | 59 identical in every channel |
| `proof.txt`, 258 jobs, 311,000 frames | the same picture in all; 237 identical in every channel | the same picture in all; 257 identical in every channel |

**A picture that differs is a fault**, of the build or of the original. The proof list found five addresses that the database had taken for numbers, which no job of the sample meets: the arrow of the answers (`C0:689D`), the colours of
the end of the game (`FF:B042`, `B059`, `B160`) and the row of colours of the command `extra_colours_on` (`C0:56D5`).

The files `sample_pad.tsv`, `proof_pad.tsv` and so on beside the lists say what else may differ; `?@N` is a channel that is not judged from frame N on. There are two reasons for a row in them:

1. **Hidden sprites** (`ppu`). The battle empties the list of the sprites by writing y = $E0, below the picture, into each entry (`C2:6DC4`). The other three bytes stay what they were, and
   the part of the game before used this I-RAM for something else, addresses among it. In a moved ROM the addresses are others. Looked at in every frame of these jobs: only entries with y from $E0 on differ, and
   the colours and the tiles in video memory are the same.
2. **Clocks of the main processor** (`spc`, `apu`, `ppu` for some frames in `cart`). An indexed read needs one clock more when it crosses a page, and a pointer into packed data gets its carry at another byte. So a sound command can reach the
   sound CPU a few clocks sooner or later, and a screen that is filled while the picture is dark is some cells further at the end of a frame. The random number does not depend on it, so the picture is the same.

On a layout with odd distances (`rotate`, plain `shuffle=1`) a frame comes sooner or later, other random numbers are drawn, and the picture decides nothing. There `samecommands.py` compares the commands that the scripts of the battle, of the
events and of the objects read, one script at a time, and the state at the end. With `--steady` no random number differs, so what is left is time alone.

```
python tools/emu/samecommands.py tools/emu/joblists/sample.txt --ids map_193,boss_1F0 --rom build/x/rot/smrpg.sfc --states build/x/states --steady
```

## Job lists

`tools/emu/joblists/make.py` writes the lists from the tables of the ROM and the rules in its head; the lists are tracked, so a change of the generator shows as a change of jobs.

| list | jobs | what they do |
| --- | --- | --- |
| `story` | 4 | input scripts from power-on. Two need `build/shop.srm`, made from `inputs/saves/shop.txt` as above |
| `long` | 3 | four minutes each: `opening.inp`; the show of the title that nobody stops, 14,000 frames with 18 maps; the parade of the end |
| `maps_a` to `_d` | 468 | a map with its own event, then to its objects, with A and B before each |
| `scenes` | 43 | the maps whose own event is a scene or a game, 2400 frames |
| `maps_still` | 43 | the same maps without that event: control and the way to the objects |
| `groups_a` to `_f` | 398 | a formation; the members attack, cast, use things and defend in turn |
| `bosses_a`, `_b` | 60 | the monsters with long scripts, in long fights |
| `skills` | 72 | every spell of the members, every thing for a battle, every weapon; a level gained, run away, lost, a member down and up again, a full bag |
| `pages` | 125 | shops, menu, world map, saving, all other pages of bank C3 and the two games there (mine cart, shells) |
| `events_long` | 61 | the events with rare commands, 1200 frames, and fourteen commands alone |
| `events_a` to `_f` | 624 | six events in a row on a map they belong to, each cut off after 150 frames; the long ones alone |

```
python tools/emu/mkstate.py --states build/states/base                                                # once, half a minute
python tools/emu/jobcmp.py run tools/emu/joblists/skills.jsonl OUT --states build/states --workers 4  # one list on the original
python tools/emu/joblists/outcome.py OUT                                                              # which jobs did what they say
python tools/emu/joblists/outcome.py OUT --scripts                                                    # how much of the events' and monsters' scripts the game read
python tools/emu/joblists/coderun.py OUT                                                              # how much code ran, by bank and by processor
python tools/emu/joblists/never.py OUT                                                                # the routines that never ran, and where the way to them parts from what ran
python tools/emu/joblists/never.py OUT --tables                                                       # the entries of jump tables that were never taken
python tools/emu/movedcheck.py build/x --sample                                                       # the sample, on moved ROMs
```

OUT may be a folder with the folders of several runs in it. The emulator plays about 95 frames a second in each process, so four of them do 20,000 to 27,000 frames in a minute.
A result of the original is stored: the next run of the same job takes no time as long as neither the plug-in nor the toolkit changed.

| what to run | jobs | frames | time with 4 processes | code bytes run |
| --- | --- | --- | --- | --- |
| `sample.txt` (`make sample` plays it on the original and on moved ROMs) | 59 | 56,000 | 2 to 3 minutes for each ROM | 68 % |
| `proof.txt` (`make proof`): the fewest jobs that run every byte of code the lists run, chosen by `proof.py` | 258 | 311,000 | 15 to 20 minutes for both moved ROMs with 6 processes, 5 more when the original has to be played | 85.9 % |
| all lists | 1901 | 1,712,000 | 70 minutes | 85.9 % |

All 1901 jobs do what they say. They run 84 % of the code of the main processor, 89 % of that of the SA-1 and 93 % of what both run. Of the 4401 pieces of code with a label of their
own 768 never ran, 22,542 bytes; the rest are branches inside routines that did run.

### Maps

Map 1FF is none: its place in the tables lies behind their end. All the other 511 give control when a job enters them without their own event (`"map event": false`).
With it, 468 give control as well, 22 of them only after 230 to 1270 frames (`SLOW` in `make.py`). The other 43 (`SCENES`) do not in 1500 frames:
their event is a scene, a page, a battle or a game, or it leads to another map. Five of these (`DARK`) go on before their picture is lit.

### Battles

- The buttons of the commands also confirm: Y takes a spell from the list, X a thing; A changes to a blow.
- A list needs about 40 frames to open. The member's turn, the blow and the answer of the monsters take 300 to 500 frames, so a job of 1000 frames has two or three choices.
- The battle works on copies: life in the records of the fighters, points for spells in `7E:FA0C`, experience from about 20 frames after the command on. A change of the records in
  `7F:F800` after that is overwritten at the end.
- Bit 0 of `7E:0700` ends a battle in an orderly way at any time, with bit 1 as if it were won.
- `C2:CACB` and `C2:D058` jump through a table by the word `7E:072C`. When it is -1 the table entry is the operand of the jump itself, and the processor runs into the table. It happens in battle
  155 when A is pressed in the first frames of a choice in which the monster takes the hero away: job `event_090` with seed 0 hangs there, with seed 2 it goes on. In battle 158
  `C2:D058` came to nothing worse than three bytes of the table.
- A lost battle comes back to the event like a won one: what follows is up to the event.
- A lucky blow brings the game with the three eggs behind the battle. The wrong egg can take the experience away.

### Menus and pages

- The menu has four more entries, each with a bit of the flag cell `7062`: 0 the map, 1 the star pieces, 2 the order of the members, 3 the game with the shells
  (C3:1572, C3:D379). With bit 3 the first opening shows a hint, as long as `40:30E3-30E6` are 0.
- A shop has the entry for the things to wear only when it sells some; the shops for frog coins have no entries at all.
- Points 00 to 37 of the world map are there. From 38 on the game starts anew.
- Pages of C3 beside menu, shop, map and saving: 5 a full bag, 7 the lesson about equipment, 8 the star pieces (their number is in `40:30D5`; 0 is not provided for), 9 the ride in the mine cart, 0B its way in, 0D the seven stars, 0E the
  title, 0F the fall of the party, 10 three flights over the map. 0A loads the slot that was used last (command `FB`). 6 and 0C show nothing by themselves. Command `FD 67` is the parade of the end, `FD F8` the last scene of the title, `FD 65` loads the field again.

### Events

- The 4,096 numbers share 2,128 starts; 583 of these are an end at once. A script that several numbers share is played once.
- An event is started on the lowest map that starts it, or on that of the number before it. What a choice, a flag or a member asks for is not set, so many events end after a
  few frames: `outcome.py OUT --events` lists how each one ended, `--scripts` how many of its bytes the game read.
- All commands one by one, also those that no script has: `python tools/formats/script/playcheck.py --forced` ([script.md](script.md)).
- `docs/formats/script-commands.md` and `cli.py uses NAME` tell which event has a command.

## What no job reaches

`never.py OUT` lists it routine by routine. The large parts:

- **No way in**, 4,600 bytes: nothing in the ROM is known to call it. None of the code that the database marks as `t2` (4,264 bytes) ran in any job.
- **The test menu of the battle**, 2,700 bytes (`C1:069E-0880`, `C1:9F64-B0FF`): `C1:069E` asks for `00` in the four bytes at `C0:7FAC`, in front of the header, and for the button Start; this
  cartridge has other values there. `C2:8EE1`, `C3:43B0`, `C3:484E`, `C3:9A8D`, `C3:AEB5` and `C3:BA20` ask for the same bytes.
- **Commands of scripts that no script uses**, 2,700 bytes with those that stand behind a choice: 95 of the 566 commands never ran, 81 of them are in no script.
- **Commands of the figures and effects in a battle**: 37 of the 231 at `C2:0D3D`, 6 of the 22 at `C1:2641`. Every formation, spell, weapon and thing was played, so probably no figure has them.
- **Rules of the battle**: conditions, targets and record fields that the scripts of the monsters do not use (`never.py --tables`, module `rules`).
- **Sound**: 28 of the 48 commands to the sound program.
