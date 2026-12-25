# The engine

Module `system`: `C0:0088-0D68` (start, main loop, change of the part, state of the game), `C0:6953-733F` (pads, chance, products, list of the sprites, sines), `C0:7F90-83CE` (resets, commands of
the SA-1). Tables of the commands, messages, interrupts and parts: [survey.md](survey.md). Persons and things: [actors.md](actors.md). Events: [script.md](script.md).

## Two processors

The main processor owns picture, DMA, pads and sound and has work RAM. The SA-1 has the direct page in I-RAM (`00:3000`) and BW-RAM. In the field the SA-1 moves and draws everything; the main processor runs
the events and sends what was made.

| Cell | | Written by |
|---|---|---|
| `sa1Command` `$3000` | the command, 0 when it has been taken | main; the SA-1 clears it |
| `sa1Waits` `$3001` | 1: it is free | SA-1 |
| `sa1Halfway` `$3002` | 1: scrolling is known, the objects are still to be drawn | SA-1 |
| `mainIsReady` `$3003` | 1: the main processor has read what it needs of the map | main |
| `messageDone` `$304B` | goes up by 1 when a message has been answered | main |

The main processor waits in four loops in work RAM (`7F:F760` on), because it slows the SA-1 down when it reads the ROM. Two of them also fetch cells of the map for the SA-1, which cannot see work RAM.

## The main loop

`Field_BeginMap` (`C0:042C`) prepares a map; then `C0:04B4-0517` runs once for each picture:

1. `C0:3682`: waits until the SA-1 is free and the picture has been drawn; writes the brightness; sends sprites (`Oam_Send`), one half of the pictures of the objects (`Actor_SendPictures`), changed layers and colours; reads the pads (`Pad_Read`).
2. X opens the menu when no event has the control.
3. `Field_RunFrame`, below.
4. A change of the map (`leavingMap`, or a way out that was touched) leaves the loop; else `FieldSound_RunTask`.

## One frame

Lines behind the end of the picture (line 225; a frame has 262, so the next picture begins at 37). `python tools/game/frametime.py --maps 010,0AC,1C3,155` measures them; here the medians of map `0AC`, which has
many objects. Every pass took one frame on these maps.

| Line | Main processor | Line | SA-1 |
|---|---|---|---|
| 0 | `Oam_Send` and the other transfers | | waits |
| 18 | `Pad_Read` | | |
| 20 | `Field_RunFrame`: clocks of the events, command `$10`, moving tiles and colours | 21 | `$10`: what the hero touches: things with A (`C9:7062`), floors and ways out (`C9:813C`) |
| 27 | waits until it is free, then `Event_RunPlaces`: the scripts of the events | 27 | waits |
| 28 | command `$11`; text windows; then waits for the mark, fetching cells | 28 | `$11`: light, then `Actor_MoveAll` |
| | | 32 | scripts of the objects, ways, gravity, ground, collisions |
| | | 45 | scrolling (`C9:4000`), then the mark |
| 46 | edges of the layers, changes of the map, light and dark; `mainIsReady` | 49 | animation |
| 47 | `FieldSound_RunTask`, then waits for the SA-1 | 51 | masks, pictures and sprites of the objects |
| | | 70 | shadows, `Oam_MakeList` |
| | waits for the end of the picture | about 80 | waits: circles, waves and the like when there are any; it also draws a number by chance |

So what the pad says in one frame is on the screen in the next: the pad is read at line 18, the list of the sprites is ready at about 80, and it is sent at the end of that picture. A new picture of an object may be
one frame later still, because the two halves of its room are sent in turn.

When the SA-1 has more to do than fits, the loop takes two frames; nothing is left out.

## Pads

`Pad_Read` keeps for each pad the buttons that are held and those that are new; for pad 1 also the new ones with repeats of the cross: after 22 frames, then every 6. L, R, Select and Start together start the game anew.
`buttonsAllowed` and `buttonsOfPlayer` hold what events leave of them.

## Chance

`randomSeed` = (`randomSeed` + 1) x `$3D09`; a number below a limit is the upper word of the product with the limit. Main (`Random_Below`) and SA-1 (`Random_BelowSa1`) use the same cell. Each command `$11` draws one more, so chance
depends on how long one waits.

## The list of the sprites

Objects enter **figures**: groups of sprites that are ordered as one by a priority of 0 to 3, the place in depth, and the heights of foot and head. `Oam_AddSprite` adds a sprite (5 bytes from `40:3660`), `Oam_MakeList` orders the figures by priority and depth,
looks once more at those that lie above each other, and writes the 544 bytes of the PPU's list to `40:3440`. The main processor sends them.

## Tables

`SineTable` (`C0:70BD`): 256 words, sine of 256 parts of a circle, 256 to 1. `TangentTable` (`C0:72BD`): 65 words, tangent of a quarter. `Object_GetAngle` and the motions of the scripts use them.

## State of the game

- A new game (`State_BeginNew`, commands `$07`, `$08`): map 2, the hero alone, all buttons allowed, no event; the bits of all maps from their records. The show between the opening and the title (`Field_StartDemo`) begins with map `$F8` and always the same chance.
- `State_WriteField` puts the state of the field into the image of a saved game at `7F:FBC0`: map, members, songs, places of the hero, camera and layers; from `7F:FBF0` the 256 bytes of words and flags of the scripts
  (`40:3000`), 428 bytes with a bit for each object, 32 with a bit for each chest, and twice 16 for changes of the map. `State_ReadPlaces` and `State_ReadScripts` read them back. The menu saves the image
  (`tools/game/saveslot.py` has its layout).
- `Part_RunBattle`, `Part_RunPage` and the others keep the memory that the next part writes over in `7F:5000` on, call it, and put memory and interrupts back.
