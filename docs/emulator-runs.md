# Runs in the emulator

The harness is `snesdis.emu` of the toolkit; what it has to know of this game is in `tools/game/emu.py` (named in `game.toml`), with `tools/game/romdata.py` for the tables
of the ROM and `tools/game/saveslot.py` for saved games. The head of each file has the full list of actions, requirements and commands.

```sh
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
at `00:6000-7FFF`, because it sets BMAPS to 1). The battle keeps it in work RAM. The harness gives a game its work RAM only, so the plug-in adds the two others to it.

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
