# What lies where

The cartridge has 4 MB, seen as banks `$C0-$FF`; the code runs there. The banks `$00-$3F` show the same ROM in pieces of 32 KB (`00:8000` is `C0:0000`,
`01:8000` is `C0:8000`); the vectors use this view.

Two processors run code of this ROM at the same time: the main processor of the console and the SA-1 of the cartridge.

| Question | Command |
|---|---|
| Is the code map complete, does anything else look like code? | `python tools/dis/trace.py --check`, `python tools/dis/dispatch.py --untraced` |
| Which processor runs an instruction, and how does it come there? | `python tools/snesdis.py cpu --why C0:6DA1`; without `--why` it prints all ranges of the SA-1 |
| Who calls a routine, who uses a cell? | `python tools/show.py C0:3E93` |
| What are the stretches behind the last routine of a bank? | `python tools/game/leftovers.py` |

- [Modules](#modules)
- [Banks](#banks)
- [Start](#start)
- [Interrupts](#interrupts)
- [The two processors](#the-two-processors)
- [The main loop of the field](#the-main-loop-of-the-field)
- [How the program changes its part](#how-the-program-changes-its-part)
- [The 17 pages of bank C3](#the-17-pages-of-bank-c3)
- [The battle](#the-battle)
- [Scripts](#scripts)
- [How the code finds its way](#how-the-code-finds-its-way)
- [Memory](#memory)
- [Code that nothing reaches](#code-that-nothing-reaches)
- [What is not known](#what-is-not-known)

## Modules

`db/modules.txt` has the exact borders. "Main" and "SA-1" say who runs most of it.

| Module | Range | What | Runs on |
|---|---|---|---|
| system | `C0:0000-0A88` | far entries, start, interrupts, change to another part and back, messages, wait loops | main |
| system | `C0:0A88-0D68` | state of a new game; field state into the image of a saved game (`0B43`) and back (`0C4E`, `0D31`) | both parts |
| system | `C0:6953-733F` | pads (`6A56`), products, chance (`6B16`), list of the sprites (`6DA1`), table of sines (`70BD`) | both parts |
| system | `C0:8000-83CE` | start, interrupt, main loop and commands of the SA-1 | SA-1 |
| actor | `C0:0D68-1AE0` | movement of the objects of a map, one frame (command `11`) | SA-1 |
| actor | `C0:83CE-B88B` | objects of a map: made (`8B81`), taken away, pictures, the image of each for the sprite list | SA-1, a few entries main |
| map | `C0:1AE0-3C47` | loading and drawing a map, scrolling, moving colours, lights, vblank transfers | main; `2950`, `2CF0`, `37E6`, `3B47` SA-1 |
| map | `C9:4000-E02E` | scrolling and layers of a map, masks (`4B47`), changes (`4D0C`), ways and floors (`6C6F`, `813C`), the button (`7062`), line tables, movement (`79C7`) and collision | both |
| script | `C0:3C47-57FD` | event scripts: places, interpreter, commands; from `5770` far entries for bank C9 | main |
| script | `C0:B88B-CA45` | starting a script (`B8E6`), the words and flags of the scripts (`BC4A-C2EF`), things and coins (`C2EF-C637`), the command tables | both |
| script | `C0:CA45-F2B1` | interpreter and commands of the scripts of objects ([script.md](script.md)) | SA-1 |
| text | `C0:57FD-6953` | windows and letters of the field ([formats/text.md](formats/text.md)) | main |
| title | `C0:733F-7797` | logos, title and demo (`7347`); the scene of the sword (`7434`); sprites of both (`7460`, command `0F`). Behind it, up to `7F90`, a leftover | main, SA-1 |
| title | `C9:E02E-FA83` | check for a multitap (an adapter for more pads, `E04B`), logos, title and the sword ([scenes.md](scenes.md)) | main |
| battle | `C1:0000-10000` | commands, menus, targets and windows of a battle, written as coroutines; test menus | main, some SA-1 |
| battle | `C2:0000-A000` | battle: start, loop, interrupt, objects and effects, sprites (SA-1), level-up screen | main, sprites SA-1 |
| rules | `C2:A000-E654` | scripts of the monsters, targets, damage, states, experience; messages of the level-up on the SA-1 (`D2C6`): [battle-rules.md](battle-rules.md) | main, messages SA-1 |
| battle | `C2:E654-10000` | scripts of battle objects | data |
| menu | `C3:0000-1568` | kernel of the pages: list of routines for each frame, records, sprites | both |
| menu | `C3:1568-7C03`, `C3:DE78-10000` | files, menu, shop, saving, item list; tables | main |
| menu | `C3:7C03-92DB` | world map and the flight between islands | main |
| scene | `C3:92DB-B61D` | mine-cart ride | main |
| scene | `C3:B61D-DE78` | opening, star pictures, falling figures | both |
| scene | `FF:A000-BBFF` | parade at the end | both |

The sound has its own module, `sound` ([formats/sound.md](formats/sound.md)): `C0:F2B1-F5C0` serves the field, `C2:9EA5-9FCA` the battle, `C3:7ABE-7B4C` the pages, and bank C4 is the player.

The unpackers and the packed banks have a module, `packing` ([formats/packing.md](formats/packing.md)): `C0:0000-0088`, `C0:F782-FBEC`, `FF:A57A-A638`.

The frame, start, interrupts, messages and commands are the module `system` ([engine.md](engine.md)): `C0:0088-0D68`, `C0:6953-733F`, `C0:7F90-83CE`, `C0:F5C0-F5D5`.
The persons and things of the maps are `actor` ([actors.md](actors.md)): `C0:0D68-1AE0`, `C0:83CE-B88B`, and `DD:B000-DFFF`. Their pictures are `sprites` ([formats/sprites.md](formats/sprites.md)): E5 to F3, F4 up to `D000`, F6.

The engine of the battle is `battle` ([battle.md](battle.md)): C1, most of C2 up to `9FFF`, and the scripts in `C2:E654`, F5, `FA:6000` and `FF:BBFF`.

The module `unsorted` has what belongs to several parts or to none: the header of the cartridge, some data and the copies of the wait loops (`db/modules.txt`).

## Banks

"Read at" is the code that names the bank or was seen reading it. Many blocks are reached through addresses in other tables, so the column names the last step.
Which blocks the packed banks hold, by number, and who loads them: [formats/packing.md](formats/packing.md).
"Head" means that the bank starts with a table of words, the offsets of its blocks.

| Bank | Holds | Read at |
|---|---|---|
| C0-C3 | code (see above) with its tables; behind the code packed blocks that nothing loads (C1), tables of the battle objects (C2), of the pages (C3) | `C2:0C4F` (C2) |
| C4 | `0000-0D0D` code of the sound, then its tables and the program and data for the sound processor | `C4:03C9-060D` |
| C5-C8 | songs up to `C6:0938`, then samples; more samples in `D4:6000` and `DC:8000` on | `C4:04E6`, `C4:0547`, `C4:060A` |
| C9 | `0000-3F29` samples, `4000-FA83` code | `C4:0547` |
| CA-CE | packed blocks, head | the unpackers, on the SA-1 |
| CF, D0-D3 | packed blocks, head | the unpackers, mostly on the main processor |
| D4 | packed blocks, head; `6000` samples; `8000` the objects of the maps, an address for each map and records | `C0:8B81`, `C0:9870` |
| D5-DB | packed blocks, head; DA has two heads, `0000` and `8000`, for the pages | `C0:2CC8` (D6), `C0:2E06` (DB), `C3:D10C`, `C3:CEC6` (DA) |
| DC | packed blocks, head; `8000` samples; tables `EA00` (`C9:4BAE`), `F600` (kinds of map cells), `F800` | `C0:F6FC`, `C9:C2EE`, `C9:C168` |
| DD | records of the maps, ways out, masks, changes, moving tiles and colours, their addresses at `0030-003F`; code `A000-AB68`; `B000`, `B800`, `DE00` figures of the maps, `E000` pictures of the masks | `C0:1AE0`, `C0:324A`, `C9:4B47` |
| DE, DF, E0 | event scripts, each bank with the addresses of its events first (1,536, 1,536, 1,024) | `C0:B94C`, `C0:3E93` |
| E0 | `E000` the floors of the maps, at which an event or a way is touched | `C9:6DFA` |
| E1 | scripts of the objects, 1,024 addresses first | `C0:8E19`, `C0:CE1F` |
| E2, E3, E4 | texts of the field in eight parts; each bank has the addresses of its parts first (4, 2, 2) | `C0:5816` |
| E4 | behind the texts: `9000` where each packing word of the texts begins, `9280` widths of the letters (battle and pages read them, too), `9300` and `9380` widths of other letters of battle and pages, `9400` the first of them, `A000` colours of the maps | `C0:60FF`, `C0:2BF5` |
| E5 | `0000-2FFF` tables of the sprites, `3000` colours, `9000` poses ([formats/sprites.md](formats/sprites.md)) | `C2:7121` on, `C0:87EC` |
| E6, E7 | poses of the sprites | the same |
| E8-F2 | pictures of the sprites, not packed | the SA-1 copies them: `C2:758D` on (battle), `C3:10AE` (pages), `C0:A663` (field) |
| F3 | effects of the battle: pictures, colours, maps | `C1:8D2D` on |
| F4 | the rest of the effects; `D000` colours of the backgrounds of a battle | `C1:2226`, `C1:226D` |
| F5 | scripts of the objects and effects of a battle | `C2:13BA`, `C2:0C4F` |
| F6 | poses of the sprites | `C2:758D` on, `C3:0F4B` |
| F7 | packed blocks, head; `A000` rows of colours that move; `C000` and `D800` pictures of the large and the small letters, `E000` the offset of each text of the field in its part | `C1:1B41`, `C2:DA22`, `C3:689D`, `C0:5805` |
| F8 | packed blocks; `5000` colours and `5400` pieces of the ground for the parade | the unpackers, `FF:AD22` |
| F9 | the battle, 19 addresses at the start (below) | see below |
| FA | things, spells, members, 22 addresses at the start (below) | see below |
| FB, FC, FD | packed blocks, head; FB through `C0:2D08`; `FD:C000` records of the ground of a map, `F000` pictures for texts, `FF00-FF57` colours of the letters and of the button arrow | the unpackers, `C9:CE80`, `C0:68DA` |
| FE | packed blocks, head; `EF00-FD80` tables of the pages and of the world map | `C3:6D55`, `C3:788A`, `C3:7F93` |
| FF | `0000` colours of the title, `0248` packed blocks, head; `A000-BBFF` code; `BBFF` tables and scripts of battle objects | `C0:7350`, `C2:0C4F` |

Room: banks C9 to FF end in zeros, C2, C3, D4, DE, DF and E0 in `FF`, E2 and E3 in remains of other texts ([formats/text.md](formats/text.md)). C4 to C8, DC and F7 are full to the last byte.
The lines `filler` in `db/seeds.txt` and `db/modules/*/trace.txt` name all room that the build may use; what is known to read there all the same stands beside them.

[formats/battle-data.md](formats/battle-data.md) describes the tables of F9 and FA. The words at their start are the addresses of the tables. Each user adds an index to the word, so these are the places from which the tables can be worked out:

| Word | What | Read at |
|---|---|---|
| `F9:0000` | for each of 256 monsters the address of 16 bytes: strength | `C2:93E2` |
| `F9:0002` | 129 attacks, 4 bytes | `C2:B3E7` |
| `F9:0004` | for each monster the address of 6 bytes: what it leaves behind | `C2:B565` |
| `F9:000A` | 512 packs of monsters, 4 bytes | `C2:90CA` |
| `F9:000E` | 512 formations, 3 bytes; 26 bytes more for each at `F9:C000`: who, and where | `C1:6E46`, `C2:9364` |
| `F9:0010` | addresses of the scripts of the monsters | `C2:A2E4` |
| `F9:0012` | names of the attacks, 13 letters | `C2:41B1` |
| `F9:0014`, `0016`, `0018` | what a monster says, by a number in its script; names of the monsters, 13 letters; what a monster thinks | `C2:268A`, `C1:6C05`, `C2:4BAE` |
| `F9:001A`, `001C` | 64 backgrounds, 8 bytes; the event of each | `C1:20DB`, `C2:91A3` |
| `F9:001E` | a byte for each monster, the size of its picture in two halves; it goes to `+37` of its record | `C2:9426` |
| `F9:0020` | 64 times four bytes, for the kinds of ground of a map: the background of the battle | `C0:57EE` |
| `F9:0022` | the bonus for beating a monster | `C2:C6C4` |
| `F9:0024` | ten numbers: experience that a script gives | `C2:DC51` |
| `FA:0000` | the 181 bytes of members, bag and coins at the start | `C2:9907` |
| `FA:0002` | six records of 18 bytes that nothing asks for | `C2:B4E4` |
| `FA:0004` | 256 things, 18 bytes | `C2:B404` |
| `FA:0006` | names of the five members, 10 letters | `C1:56D0` |
| `FA:0008`, `000A` | names of 128 spells and of the things, 15 letters | `C1:56EB`, `C0:60B9` |
| `FA:000C`, `000E`, `0020` | for the levels 2 to 30: experience, growth, spells learnt | `C2:4EE1`, `4F35`, `4F5C` |
| `FA:0012` | 128 spells, 12 bytes | `C1:5E3D`, `C1:667D` |
| `FA:0014` | addresses of the notices of a battle | `C1:6CAE`, `C2:4BBE` |
| `FA:0018`, `001A`, `001C` | addresses of the descriptions of spells and of things; prices | `C3:6569`, `653A`, `7A87` |
| `FA:0026`, `0028` | the time in which a press counts, 4 bytes for each weapon; 20 bytes for each member, for a battle that does not use the saved ones | `C2:B58E`, `C2:96E5` |
| `FA:002A` | 33 shops, 16 bytes | `C3:3CCB` |

## Start

**Main processor.** Reset is `00:FF90` = `C0:7F90`, which jumps to `C0:0088`:

1. work RAM `0000-1FFF`, I-RAM cleared; interrupt jumps written to `00:0008` and `00:000C` (`C0:0104`);
2. registers of picture and DMA (`C0:013A`); interrupts from the SA-1 allowed (`C0:0267`);
3. vectors and memory banks of the SA-1 set and the SA-1 let go: `$2200 = 0` (`C0:0208`);
4. wait loops copied to `7F:F760` (`C0:09DF`), sound started (`C4:0008`);
5. `C0:02C3`: page 12 of bank C3 looks at the save slots, logos, title and demo (`C0:7347`), page 0 is the choice of a file.

`$5F` says what the player chose: not 0 is a saved game (`C0:0346`), 0 is a new one (`C0:02F3`). `$42` is 1 while the demo plays itself; `$43` ends it.
The event command `FB` jumps to `C0:02CD` with a fresh stack: page 10 loads the slot that was used last. This is the way back after a lost battle.

**SA-1.** Reset is `00:FFA0` = `C0:7FA0`, which jumps to `C0:8002`: registers (`C0:803B`), interrupt on (`C0:8073`), then the loop `C0:8167`.

The texts at `C0:80C7` (a note for the wrong console) and at `C9:E02E` and `E0AC` (marks around the check for a multitap) lie between routines; nothing reads them.

## Interrupts

The vectors in the ROM (`C0:7FE4-7FFF`) lead into RAM or to an endless loop at `C0:02BE`, so that each part can have its own handlers:

| Processor | NMI | IRQ |
|---|---|---|
| main | `00:0008`, `jml` to the handler of the part that runs | `00:000C`, the same: line of the picture, and messages of the SA-1 |
| SA-1 | `00:0008` = `00:3008` for the main processor, `jml C0:808F` | `00:000C` = `00:300C`, `jml C0:80AB` |

| Part | NMI | IRQ | IRQ of the SA-1 | Set at |
|---|---|---|---|---|
| field, title | `C0:0283` | `C0:02A2` | `C0:8362` | `C0:0104`, `C0:088E` |
| pages of C3 | `C3:00DF` | `C3:0302`, only an `rti` | off | `C3:0053` |
| battle | `C2:0656`, which goes on through `$3070` (`C2:8F74`; level-up `C2:9CA9`) | through `$3072` (`C2:907B`; `C2:9E75`) | `$3076` (`C2:907C`; `C2:9DD4`) | `C2:8C88`, `C2:99DA` |
| parade | `FF:A4E2`, through `$3070` (`FF:A899`) | `$3072` (`FF:A978`) | `$3076` (`FF:A979`) | `FF:A000` |

The word at `7E:0009` therefore shows which part runs.

## The two processors

They share the ROM, I-RAM (`00:3000-37FF`; the SA-1 sees it at `00:0000` too, so its direct page is there) and BW-RAM (`40:0000-7FFF`). Work RAM, picture, DMA and sound ports belong to
the main processor alone. While both read the ROM, each slows the other, so the main processor waits in small loops that were copied to work RAM (`7F:F760`, `00:04F0`,
`7E:FA00`, `00:0800`; `db/modules.txt` has them as sources of their own). The four at `7F:F760` (from `C0:09F2`):

| At | Waits |
|---|---|
| `7F:F760` `Wait_Sa1Free` | until the SA-1 is free (`$3001`) |
| `7F:F766` `Wait_Sa1HalfwayServing` | for the mark `$3002`; meanwhile it fetches cells of the map for the SA-1 (`$304C`, `$304D`, address `$3048`, answer `$3050`) |
| `7F:F7A5` `Wait_NextVblank` | for the beginning of the next vblank |
| `7F:F7B2` `Wait_Sa1FreeServing` | like the first, but fetching cells |

**What runs where.** `python tools/snesdis.py cpu` follows the code from the starts of each processor, its interrupts, the 28 commands and the handler cells:

| | Instructions |
|---|---|
| SA-1 only | 40,327 |
| both | 1,977 |
| main only, with about 1,400 that nothing reaches | 77,412 |

Both run the unpackers, the tests of map cells, the flags and words of the scripts (`C0:BC4A-C2EF`), and the list and record routines of the pages (`C3:0565`, `C3:0700`).

**Commands** go from the main processor to the SA-1. It writes the number to `$3000`; the SA-1 clears `$3001` and `$3002`,
jumps through `C0:8376` (28 entries, at `C0:8181`), and sets `$3001` when it waits again. `$3002` is an earlier mark: in the middle of command `11` (`C0:0EB3`, `82C6`), at the end of a program of the pages (`C3:068A`).
Parameters are in `$3018-3022` and in the state of the field itself.

| | At | Does | Given at |
|---|---|---|---|
| `00` | | nothing: the SA-1 waits | |
| `01` | `8184` | runs the program behind the `jml` at `00:3004`; so battle, pages and parade use the SA-1 | `C1:0262`, `C3:0651` |
| `02`, `03` | `819F`, `81A4` | its interrupt on, off | `C0:088E`, `C0:0939` |
| `04` | `81A9` | unpacks a block, by number, to `40:4000` | `C0:2CBF`, `2DF9`, `2F67` |
| `05`, `06` | `81B2`, `81B7` | unpacks a block by number, by address, to where the caller says | `C0:003A`, `0045`, which nothing asks for |
| `07`, `08` | `81BC`, `81CD` | state of a new game; `08` keeps more when a game is loaded | `C0:02E0`; `C0:02F3`, `0346` |
| `09` | `81F3` | the objects and the ways out of the map | `C0:02FE`, `0346` |
| `0A` | `8203` | the objects again, after a page or a battle | `C0:0393` |
| `0B` | `8216` | the objects of the next map | `C0:03D1` |
| `0C` | `822C` | first picture of the objects | `C0:042C` |
| `0D` | `8245` | clears the places of the scripts | `C0:082F` |
| `0E` | `824E` | the hero at the origin | `C0:0591` |
| `0F` | `8269` | sprites of the title | `C9:E640-EE3A` |
| `10` | `826F` | the hero's movement, what is touched | `C0:05CD` |
| `11` | `82A0` | one frame of the field: lights, objects and their scripts, sprite list, effects of the layers, chance | `C0:05CD` |
| `12` | `830B` | unpacks the pictures of the map | `C0:2C3D` |
| `13` | `8311` | spreads the records of the ground | `C0:2E27` |
| `14`, `15` | `8318`, `831E` | a step of the colours | `C0:26E5`, `3947`, `3A60` |
| `16`, `17` | `8324`, `832A` | a member joins, leaves | `C0:41D5` |
| `18` | `8330` | a new object | `C0:440F` |
| `19` | `8336` | the picture of an object for its direction | `C0:32E5`, `BA01` |
| `1A` | `833E` | waves of a layer: a shift for each line from the table of sines (`DD:A067`) | `DD:A000` |
| `1B`, `1C` | `834F`, `8352` | nothing; no code gives them | |

**Messages** go the other way, when the SA-1 needs something that only the main processor can reach. The SA-1 writes the number to `$2209`; the main processor's interrupt reads
`$2300 & $0F`, jumps through `C0:83AE` (16 entries, at `C0:06AA`) and adds 1 to `$304B` when it is done.

| | At | Does | Sent at |
|---|---|---|---|
| `6` | `06B3` | 6 bytes from work RAM `7F:B000` / `7E:6000`: a cell of the map | `C0:F71C` |
| `7` | `06E0` | 12 bytes of `7F:8000` | `C9:B732` on |
| `8` | `0705` | like `9` | nowhere |
| `9` | `0724` | bytes of `7F:D200`, `7F:E300` | `C9:B766`, `C9:B7B3` |
| `A` | `0738` | `C9:6FB7` | `C9:BE7F` |
| `B` | `073F` | `C0:9613`, colours of an object | `C0:D91B` |
| `D` | `0745` | `C0:F56E`, a sound (kind in `$3050`) | `C0:F5C0` |
| `E` | `074B` | a word at the address in `$3048-304A` | `C0:0765`, `C0:C124` |
| `0`, `1-5`, `C`, `F` | | nothing | |

## The main loop of the field

A map is loaded in `C0:02FE` (new game), `C0:0346` (saved game) or `C0:03D1` (next map); `C0:0393` is the shorter way back from a page or a battle. All of them end in
`C0:042C`, and then the loop `C0:04B4-0517` runs until something takes the player out of the map:

1. `C0:3682` waits for vblank and does the transfers: brightness, sprites, layers, colours; then it reads the pads (`C0:6A56`);
2. `C0:04DF` opens the menu when X is pressed: no script runs that takes the control, the picture is lit, `$3112` and `$3113` allow it;
3. `C0:05CD` is one frame: command `10`, the moving colours and layers (`C0:2495`, `2625`), the event scripts (`C0:3C47`), command `11`, text windows (`C0:5CC2`), fixed colour and mosaic (`C0:3408`),
   the edges of the layers (`C9:63E6`), changed places (`C9:52B9`, `5815`), getting light and dark (`C0:3947`);
4. `C0:F421` does the next piece of a song that is being loaded.

A script opens a page through `$3178`, which is tested in `C0:0474` and in the frame.
`$3115` (a script changes the map) and `$3174` (a way out was touched, its record at `$3172` in bank DD) end the loop: `C0:32AA` or `C0:324A` finds the next map, then `C0:03D1`.
`$0202 = 1` leads to `C0:0591`, the scene in which the sword falls into the castle ([scenes.md](scenes.md#the-sword)).

## How the program changes its part

`C0:0772-0A88`: each of these stops the SA-1's interrupt (`C0:0936`), keeps the memory of the field that the other part uses in `7F:5000` on (`094F`, `096C`), calls the other
part with `jsl`, and puts handlers (`088E`) and memory (`0997`, `09B4`) back.

| From | Calls | What | Asked for by |
|---|---|---|---|
| `C0:0772` | `C2:0009` | a battle | event command `4A`, touching a monster |
| `C0:07B4` | `C2:0000` | first records of the members (`7F:F800`) | title |
| `C0:07BE` | `C2:0006` | nothing: it only returns | each new map |
| `C0:07C8` | `FF:A000` | the parade | event command `FD 67` |
| `C0:07D8`, `07E2` | `C2:A01E` | experience outside of a battle: `07E2` notes the members and their levels, `07D8` gives it, result in `$4F` | `FD 4B`, `FD 64` |
| `C0:07F5` | `C2:0012` | the level-up screen | `FD 65` |
| `C0:0817`, `0824`, `082F`, `0876`, `0883` | `C3:0000` | pages 12, 0, 2, 14, 10 | start, start, `4B`, title, `FB` |
| `C0:084D` | `C3:0000` | the page in `$58` | the button X, event commands |

## The 17 pages of bank C3

`$58` has the number, `$59` a parameter; `C3:00BA` jumps through the table `C3:00BD`. All leave through `C3:0044`. What a page shows was seen on the screen, except where the table says otherwise.

| | At | What |
|---|---|---|
| 0 | `4615` | choice of a file |
| 1 | `156D` | the menu |
| 2 | `7C05` | the world map |
| 3 | `3789` | a shop; `$59` is its number |
| 4 | `4635` | saving; the same program as 0 |
| 5 | `504D` | choice of a thing from the list |
| 6 | | empty |
| 7 | `1568` | the menu, shown by itself as a lesson |
| 8 | `542E` | the star pieces, on the background of the menu; `$59` which |
| 9 | `92DB` | the ride in the mine cart |
| 10 | `7B4C` | no picture: loads the slot used last |
| 11 | `92DB` | the program of 9 for the show of the game: part 3 of the ride with buttons out of a list, 330 frames ([scenes.md](scenes.md#the-mine-cart)) |
| 12 | `4BBF` | no picture: looks at the four save slots |
| 13 | `C6F1` | the picture of the stars |
| 14 | `B61D` | the opening scene |
| 15 | `D123` | figures that fall and whirl |
| 16 | `86EF` | the flight between two islands |

The NMI calls the routines in the list `$A0-$A7`; what moves is a record, `PageFigure` or `Thing` ([menu.md](menu.md#how-a-page-runs)).
A program of its own for the SA-1 is started by `C3:0651` with its address in Y (`python tools/snesdis.py cpu --why` names the start).

## The battle

`C2:8C88` sets the handlers and starts the SA-1, `C2:9130` reads the formation (`7E:FA0E`) and puts up the fighters. The loop is `C2:8E23-8E7D`, once for each picture:

- `C2:0BEB` goes over the objects of the battle, figures and effects: each runs its script from bank F5 (231 commands, `C2:0C5C`);
- `C1:0006` goes on with the coroutines of bank C1: commands of the members, menus, targets, numbers;
- the SA-1 program `C2:8F5B` makes the list of the sprites and prepares pictures;
- `C2:8EE1` pause, end of the demo.

Bit 0 of `7E:0700` ends it: `C2:99C5`, then the experience (`C2:A021`) and the level-up screen (`C2:99DA`), which has a loop of its own from `C2:9B90`. With `7E:0B82` not 0 the next formation
follows at once (`C2:8D97`). The rules are behind sixteen entries at `C2:A000-A02D`: scripts of the monsters, choice of a target, damage, states, experience.

Bank C1 yields with `ldx #next-1 : jmp C1:0318` and goes on at `C1:038E`; `$08` holds the address, `0B80` the state for the table `C1:03A5`.

The parade has the same frame as the battle (loop `FF:A7A6-A7DF`) and uses objects of C2 through the entries `C2:001B`, `001E`, `002A`.

## Scripts

There are four kinds, each with an interpreter and a table of its own:

| Scripts | Runs on | Where | Interpreter |
|---|---|---|---|
| events | main | DE, DF, E0 | `C0:3E93`; seven at once, places at `40:2F58`, `$18` bytes each, stepped by `C0:3C47` |
| objects of a map | SA-1 | E1 | `C0:CE12` |
| objects and effects of a battle | main | F5, C2, FF | `C2:0C4F` |
| monsters | main | F9 | `C2:A39F` |

A command of an event below `30` names an object. The byte behind it is `F2-FF`, one of 14 things done at once, or the length of a script for this object, which follows in
the event itself; bit 7 lets the event wait for its end. `F0` and `F1` stand in front of such a length: the script comes behind the one that runs, or in its place. `FD` is a prefix; the byte behind it is the number in the second table plus `30`.
Commands that lead to other parts: `36` a member joins or leaves, `4A` battle, `4B` world map, `4C` shop, `4E` and `4F` a page, `68` another map, `70` light and dark, `FB` back to the last
save, `FC` reset; `FD 4A` save, `FD 4B` and `FD 64` experience, `FD 4C` page 7, `FD 4D` page 8, `FD 4E` page 9, `FD 4F` page 11, `FD 65` level-up, `FD 67` parade.

## How the code finds its way

The jump tables that others build on; `db/modules/*/code.txt` lists all 161.

| Table | Entries | Jump | What selects the entry |
|---|---|---|---|
| `C0:8376` | 28 | `C0:8181` | the command to the SA-1, `$3000` |
| `C0:83AE` | 16 | `C0:06AA` | the message to the main processor, `$2300 & $0F` |
| `C0:C6A5` | 256 | `C0:3EA2` | command of an event script |
| `C0:C8A5` | 208 | `C0:573A` | the same behind `FD`, less `30` |
| `C0:C64F` | 27 | `C0:3CEA` | what an event waits for, `+$10` of its place |
| `C0:C685` | 16 | `C0:3F95` | what is done with an object |
| `C0:6905`, `693F` | 29, 10 | `C0:5F26`, `6138` | control codes of the texts of the field |
| `C0:EEB1` | 256 | `C0:CE50` | command of an object's script |
| `C0:F0B1` | 256 | `C0:E2FD` | the same behind `FD` |
| `C0:EE35`, `EE73` | 31, 31 | `C0:CA7F`, `CD35` | what an object does, what it waits for |
| `C0:FBCC` | 16 | `C0:F7C8` | kind of a packed block |
| `C1:03A5` | 19 | `C1:03A2` | state of the menus of the battle, `0B80` |
| `C1:10C6` | 32 | `C1:10C3` | what is drawn in vblank |
| `C1:0DFF` | 13 tables of 13 | `C1:0DFF` | a button, for thirteen states |
| `C2:0D3D` | 231 | `C2:0C5C` | command of a battle object's script |
| `C2:A3C3` | 32 | `C2:A39F` | command of a monster's script |
| `C2:A852` | 32 | `C2:A84F` | condition, behind the command `FC` of a monster's script |
| `C2:A8DE` | 48 | `C2:A8DB` | choice of a target |
| `C2:B5B6` | 121 | `C2:B5B3` | which part of a record of F9 or FA the rules want (`C2:B5AB`, called at `C2:A487`, `AE6C`, `BFF4`) |
| `C2:CACE`, `D05B`, `D1E0` | 32 each | `C2:CACB`, `D058`, `D1DD` | the action at `$072C`, one after the other from `C2:A0D7` |
| `C3:00BD` | 17 | `C3:00BA` | the page, `$58` |
| `C4:0893`, `08F3` | 48, 17 | `C4:004D`, `0065` | request to the sound |

There are also cells that hold an address: `$306E` program for the SA-1 in battle and parade, `$3070`, `$3072`, `$3076` handlers, `$3004` program of command `01`. `db/seeds.txt` has each value
that is stored there.

## Memory

The ranges follow the instructions that name them; the cells named one by one were followed.

**Work RAM** (main processor only)

| Range | What |
|---|---|
| `7E:0000-01FF` | direct page of the main processor: `0008-000F` interrupt jumps, `42`, `43` demo, `58`, `59` page and parameter, `5F` new or saved game |
| `7E:0200-03FF` | field: `0202` the scene of the sword, `0210-0221` the text that runs, `0330-033C` sound, `0359-036F` copies of the registers for windows and HDMA |
| `7E:04F0`, `0800` | wait loops |
| `00:0460` (I-RAM) | a block copy that the SA-1 changes and runs for the rows of tiles |
| `7E:0500-06FF` | bank C1: `0530`, `0532` the two stacks of the coroutines |
| `7E:0700-08FF` | battle: `0700`, `0701` its state, `072C` the action, `0730` who is aimed at |
| `7E:0900-0AFF` | the pages of bank C3 |
| `7E:0B00-0BFF` | battle: `0B80` state of the menus, `0B82` the next formation |
| `7E:1D00-1EFF` | the sound: request and answer (`1D00-1D03`), state, loaded instruments, the tasks that wait (`1E00`) |
| `7E:1FFF` | the stack goes down from here |
| `7E:2000-29FF` | colours, in all parts |
| `7E:3000-FFFF` | field: layers from `3000`, `6000` cells of the map; battle: layers, `FA0E` the formation, `FA80-FFFF` the fighters, `$80` bytes each |
| `7F:0000-F75F` | maps: `8000` and `B000` the kinds and the cells, `D200`, `E300`; `5000-76EF` and `D200` what a change of part keeps (`C0:094F`) |
| `7F:F760-F7F5` | wait loops |
| `7F:F800-FFFF` | the image of a saved game: members, bag, coins, flags; `FBC0` state of the field |

**I-RAM** (`00:3000-37FF`, for the SA-1 also `00:0000-07FF`)

| Range | What |
|---|---|
| `3000-3002` | command to the SA-1, two marks |
| `3004-300F` | `jml` of command `01`, NMI, IRQ of the SA-1 |
| `3010-3017` | pads: what is held, what was just pressed |
| `3018-3022` | parameters of the commands |
| `3030-303F` | map, members (`3032` how many, `3033-3037` who) |
| `3040-3054` | battle flags; address, answer and mark of the messages |
| `3060-3098` | battle and parade: mark of the SA-1, handler cells |
| `3100-31FF` | field: masks of the buttons `3112`, `3113`, change of the map `3115`, scripts `316C-316F`, way out `3172`, `3174`, page to open `3178`, light `3180-318E`, special pictures `3197`, `3198`, `31EC-31EE` |
| `3200-32FF` | battle: eight sets of colours, `$20` bytes each, the first a mark that it has changed (`C2:8B74`) |
| `3490-34DF` | battle: work cells of the SA-1 programs |
| `34E0-36FF` | battle: list of the sprites (`C2:6DE5`) |
| `37FF` | the stack of the SA-1 goes down from here |

**BW-RAM** (`40:0000-7FFF`; the main processor sees `40:2000-3FFF` at `00:6000`, bank register `$2224 = 1`)

| Range | What |
|---|---|
| `0000-1FFF` | four save slots of `$800` bytes; `07FE` the slot used last |
| `2000-2D1F` | field: objects of the map, `$60` bytes each, the hero first |
| `2D20-2ECB` | field: a bit for each object of all maps, is it there |
| `2F58-2FFF` | field: seven places for event scripts |
| `3000-31FF` | words and flags of the scripts, which call them `7000-71FF`; from `3100` records of motions |
| `2000-343F` | battle: its objects, `$80` bytes each (addresses `C2:01B1`); the field's cells lie in `7F:6000` meanwhile (`C0:094F`) |
| `3440-365F` | field: list of the sprites (`C0:6DA1`, sent by `C0:6C60`) |
| `35E0-37FF`, `3800` | pages: list of the sprites, and what is to go into it (`C3:0597`) |
| `4000-7FFF` | work space: blocks that were just unpacked, pictures of sprites, line tables |

## Code that nothing reaches

4,264 bytes in 98 stretches are routines, or ends of routines, without a caller (`t2` in `db/modules/*/code.txt`): most of them in the battle (C1 1,942 bytes, C2 1,041), the parade
(666, with the longest range `FF:A353-A4BB`) and the pages (446).

Three stretches behind the last routine are what an older build of the game left in the buffer of its linker. They are copies of code and tables that stand elsewhere in the bank, shifted by
some hundred bytes: `C0:7797-7F90`, `C0:FBEC-FFFF`, `C9:FA83-FF71` (`python tools/game/leftovers.py`). `FE:E140-E200` is a piece of code between packed blocks, also a leftover.

## What is not known

- The commands of the scripts beyond those named above, and which test menus a cable or a button could once open.
- The commands `1B` and `1C`, the message `8` and the entry `C2:0006` do nothing or are never used; what they once did cannot be seen.
- The marks in the tables of BW-RAM and work RAM leave gaps: cells that only one part of the program uses are not listed.
