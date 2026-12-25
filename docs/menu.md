# The pages of bank C3: files, menu, shops, saving, world map

What the player sees outside of maps and battles is a **page**: a program of bank C3 that has the whole picture until it ends. This page tells how such a program runs and what each of those
with windows does; those that are scenes (pictures that play by themselves, or games of their own) are in [scenes.md](scenes.md), their files in [formats/menu.md](formats/menu.md). Code: module `menu` (`C3:0000-92DB`, without the sound's piece at
`7ABE-7B4C`); its RAM in `db/modules/menu/ram.txt`, its records in `structs.txt`.

```sh
python tools/show.py Page_Shop                          # a routine with its header and callers
python tools/formats/menu/selftest.py screens           # 26 pages and scenes drawn from the files, against the video memory of the running game
python tools/formats/menu/selftest.py play build/x      # the same with an edited game
```

- [How a page runs](#how-a-page-runs)
- [The pages](#the-pages)
- [Menu](#menu), [equipment, things, spells](#equipment-things-spells), [shops](#shops)
- [Saved games](#saved-games)
- [The lessons](#the-lessons)
- [The world map](#the-world-map)
- [What the code never does](#what-the-code-never-does), [faults of the original](#faults-of-the-original)

## How a page runs

`Page_Run` (`C3:0000`) is the way in from the other banks. `$58` (`runningPage`) is the number in the table `Pages` (`C3:00BD`), `$59` (`pageParameter`) a value for it. It sets the interrupts, clears
the direct page from `$60` on and the video memory, and jumps. Every page ends at `Page_Return` with a dark picture and the interrupts off. The scripts of the maps start one with command `4F`
(page) or `4E` (page and parameter), shops with `4C`, the world map with `4B`.

The main loop of a page begins with `Page_WaitFrame`. Beside it run:

| | Where | What |
|---|---|---|
| `Page_Nmi` | `C3:00DF` | in each vblank (the pause between two pictures, when the video memory can be written): scroll values, list of sprites, maps, the list `frameRoutines`, brightness, pads |
| `frameRoutines` | `$A0-$A7` | up to four routines of the kind `Frame_...`, called in each vblank. `Page_AddFrameRoutine` puts one in; most take themselves out after one call. That is how all sending is done |
| `sendMaps` | `$94` | which of the three maps in work RAM go to the video memory in the next vblank (`Page_SendMaps`) |
| `fadeWay` and others | `Page_StepBrightness` | a change of the brightness that runs on by itself |

| Map in RAM | Video memory | For |
|---|---|---|
| `7E:4000` | word `$0000`, tiles from `$1000` | texts; each letter is a column of two tiles, number `2 x (letter - $20)` |
| `7E:5000` | word `$0800`, tiles from `$3000` | the pattern behind, which moves |
| `7E:5800` | word `$0C00`, tiles from `$5000` | frames of the windows |

**The SA-1**, the second processor in the cartridge, does what takes long: it sorts and builds the list of sprites, puts the pictures of the figures together, outlines letters, turns, shrinks and mixes. `Sa1_Run` (`C3:0651`) starts a program with its
address in Y and waits for it; the loop that waits runs from work RAM (`WaitForSa1`), so that the main processor leaves the ROM to the other. Each such program ends with `Sa1_Done`. Their
headers say "On the SA-1"; `python tools/snesdis.py cpu --why ADDRESS` names the start.

**What moves** is one of three kinds:

| Records | Struct | Pictures from |
|---|---|---|
| eight at `00:3200` | `PageFigure` | a sprite of the game (tables in bank E5): `Figure_Show`, then in each frame `Figures_Step`, `Figures_MakePictures`, `Figures_Draw`. Two figures at most get a new picture in a frame, those that waited longest |
| the same eight | `PageFigure`, view `object` | a packed block of a scene: `Object_Show`, `Objects_Animate`, `Objects_Move`, `Objects_Draw`. Each has a routine for its way |
| 16 at `7E:3400` | `Thing` | tiles that are already in the video memory: a script of the commands `ThingCommands` (`C3:0981`): show, go to, place, form, colours, priority, list, sound, repeat |

All of them end in `Sprites_Add`; `Sprites_Build` makes the object table out of it.

## The pages

| | Routine | What |
|---|---|---|
| 0, 4 | `Page_Files`, `Page_Save` | the choice of a file; saving is the same program with `pageList` = 1 |
| 1, 7 | `Page_Menu`, `Page_MenuLesson` | the menu; 7 lets a script press the buttons |
| 2 | `Page_World` | the world map; parameter: the point |
| 3 | `Page_Shop` | a shop; parameter: its number |
| 5 | `Page_ChooseItem` | the bag is full: one thing has to go; parameter: the new thing |
| 6 | | none |
| 8 | `Page_StarPiece` | a star piece joins the others; parameter: which, 1 to 7. 8 is the end of the story |
| 10, 12 | `Page_LoadLast`, `Page_CheckSlots` | without a picture: load the slot used last after a lost battle; look at the four slots. 12 looks for an adapter for more pads first, and shows a page of its own (`Page_MultitapFound`) while one is plugged in |
| 9, 11, 13, 14, 15, 16 | | scenes: [scenes.md](scenes.md) |

## Menu

`Page_Menu` copies the members into the records of the battle (`7E:FA80`, `Members_Load`) and lets the rules of the battle work their values out (`C2:A01B`); everything that shows or changes a value works on these records,
and `Members_Store` writes them back at the end. So a rule that is changed for the battle holds in the menu, too.

Five lines are always there (`MenuLines`). Bits 0 to 3 of the word `7062` of the scripts add the order of the members, the map, the star pieces and the game machine, each at the end.
Buttons: up, down; A or Y opens; B or X leaves. In the lists behind it B goes back one step and X leaves the menu. With L and R held, a direction changes how the pattern behind moves; the byte is
kept in the saved game (`backgroundDrift`).

## Equipment, things, spells

The three pages share a way of moving things. A thing taken with A or Y is **in the hand** (`thingInHand`): its name is drawn into tiles for sprites (`Things_MakeFlyingName`) and flies in 16 frames to where it goes
(`Things_MoveFlyingName`). The lists of the bag are 2 columns of 15 places at `7E:2940`; the list at `7E:2A00` marks what cannot be chosen.

- **Who can wear what**: `Equip_CanWear` tests the bit of the member in the record of the thing (`FA`, 18 bytes, [battle-data.md](formats/battle-data.md)).
- **Better or worse**: `Equip_TryOn` puts the thing on a copy of the member, works it out and shows the new values, each with a mark: better, worse or the same.
- **After each change** `Equip_TakeOffForbidden` looks for something that a member may not wear and lets it fly into the bag. Only with a full bag the change is refused at once.
- **Use**: a thing or spell runs through the rules of the battle outside of a battle (`Rules_UseOutside`, `C3:2C3F`, which calls `C2:A012`). `Item_IsUsable` and the bit in the record of the spell make the others grey.
- **Throwing away**: the last place of the bag holds the entry `$A0`; a thing that is put on it is gone.

The order of the bag is by number (`Bag_Sort`), done each time a list is opened.

## Shops

The goods are data of the rules of the battle: the table at `FA:44DF`, in `assets/battle/shops.txt`. A shop is a byte with flags and 15 things. What the code of the page does with it:

| First byte | |
|---|---|
| 0 | the counter: buy, sell things to use, sell what is worn, change what is worn |
| else | at once the list of the goods |

The lower four bits go into `shopMode`: 0 for coins, 1 for frog coins with goods that are sold once, 2 for frog coins. What is sold once has a bit in the word `704A`. Buying needs the coins and a free place in the bag; the page refuses with `Menu_Refuse`
(a sound, and the picture goes coarse for a moment) otherwise. The list shows who can wear a thing (`Shop_ShowWearers`, places in `WearerPlaces`). Changing what is worn is the page of the menu, with another way back.

## Saved games

Four slots of `$800` bytes at `40:0000`, struct `SavedGame` in `db/modules/menu/structs.txt`:

| At | Bytes | |
|---|---|---|
| `000` | 5 x 20 | the members (`SavedMember`) |
| `064`, `082`, `0A0` | 30, 30, 15 | what can be worn, what can be used, things of the story |
| `0AF` | | coins, points for spells (now, at most), frog coins, name |
| `0BD` | 16 | the last variables of the monsters' scripts |
| `0CD` | 2 | the best time in the mine cart, `FFFF` before the first ride (`bestCartTime`) |
| `0CF` | 1 | how the pattern behind the menu moves (`backgroundDrift`) |
| `3C0` | `$30` | where the hero is (`SavedPlace`), with the members in their order |
| `3F0` | `$100` | the cells 7000-70FF of the scripts |
| `4F0` | `$1EC` | a bit for each object of the maps: it is there, from `69C` on: it has something inside; from `6BC` on changes of the ground |
| `7FC` | 2 | check sum: the bytes before it, all bits turned round |
| `7FE`, `7FF` | | in the first slot alone: the slot used last, the setting of the speakers |

`python tools/game/saveslot.py prove` checks the layout on the running game. `Save_CheckAll` (`C3:4C11`) marks a slot whose sum is wrong as empty ($FF in its first byte).

After a lost battle `Page_LoadLast` loads the slot used last, but the members in it keep level, values, experience and spells: only what they wear comes out of the slot. Life and the points for spells are full.

## The lessons

A script in `LessonScripts` (`C3:DE82`) drives the menu: it opens a window, writes texts, moves a figure, and puts the buttons into the cells that the menu reads. `Lesson_Step` runs one frame of it; the 16
commands are in the table `LessonCommands`. The pad of the player reaches the menu only through the command `await_and_press`.

## The world map

One area is shown at a time. `Page_World` finds the area of a point by counting (`World_GetArea`: the areas have their points one after the other), unpacks its tile map, and shows the way in:
`World_MakeMode7` gives each tile that comes up a number and sends it again with a byte for each dot, so that the area can grow (`World_StepZoom`), then the page goes back to mode 1.

A point (16 bytes, `WorldPoints`) has its place, a flag that shows it, either the number of an event or the point of another area it leads to, and for each direction a neighbour with a flag of its
own. `World_FindWays` lists the neighbours that are open; `World_DrawWays` has the SA-1 draw the dots to them. A direction walks there within 10 frames. A or Y on a point with an event ends the page: the number of the event stands in `7000`, and the
map goes on with it.

The line of the menu for the map shows the **great map** (`Page_WorldOverview`): land made of blocks of 2 x 2 tiles, clouds and waves above it. `Overview_AddCastle` adds a piece of it when bit 4 of `708C` is set.
Page 16, the flight, is the same picture with a round window over it.

## What the code never does

Nothing calls or reaches these; the search is that of `tools/unrefcheck.py` and of the trace: `Menu_UnusedWait` (`C3:1952`), `Bag_UnusedDrawArrows` (`1E0D`), `Equip_UnusedClearBox` (`2371`), an older `Bag_UnusedSort` (`2DB2`), `Shop_UnusedRefuse` (`3F33`), `Files_UnusedDrawSlot` (`4A41`), a clock
(`Menu_UnusedDrawTime`, `64AA`), `Frame_UnusedSendInfo` (`664D`), `Page_UnusedClearTexts` (`7114`), `Number_Draw2Zeros` (`78DE`, called by the clock only), numbers of six digits (`Number_UnusedDraw6`, `790A`). The entry of a name has the
code for a second alphabet and for a space, but the table of its columns never leads there (`C3:4245`, entries 0 and 1).

## Faults of the original

The first two are read in the code and were not seen in a run.

- `Page_RemoveFrameRoutine` (`C3:018A`) pushes the flags and, when the routine is not in the list, returns without pulling them: `rts` then takes a wrong address. All four callers take out a routine that they put in before.
- `Page_AddFrameRoutine` (`C3:015B`) has four places. When all are taken the routine is lost, and song `$2D` starts, perhaps as an alarm for the makers of the game.
- `Menu_ShowStarPieces` (`C3:5470`) places the pieces in a loop that counts down first: with none found it runs 65,536 times and reads the code behind `StarPiecePlaces` as places. Seen when page 8 is started
  with parameter 0; the scripts give 1 to 8 only.

The word at `C0:7FAC` (`$1601` in the game) switches keys for testing. With 0, Select skips a part of the mine cart, a button ends the opening, Select held at a new game leaves out the choice of the name, and a name of spaces alone is taken.
