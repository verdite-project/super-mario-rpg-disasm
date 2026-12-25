# Scenes: logos, title, sword, opening, star pictures, mine cart, game machine, parade

Pictures with a program of their own. Three words of the console come often: **mode 7** is one map that can be turned, shrunk and enlarged; **HDMA** changes a register of the picture between two
lines, for shades and curved edges; **vblank** is the pause between two pictures, when the video memory can be written. The kernel they share with the pages, its records and its interrupt are in [menu.md](menu.md), the files in [formats/menu.md](formats/menu.md).

| Scene | Started by | Code | Blocks |
|---|---|---|---|
| logos, title, show of the game | power-on, `Title_Run` | `C0:7347-7797`, `C9:E0F6-FA83` | `IntroScreen000`, `002` |
| the sword falls into the castle | command `FD F8` (`sword_scene`), `SwordScene_Show` | `C0:7434`, `C9:EA1B-EE71`, `C9:F20A-F969` | `IntroScreen002` |
| picture with a line of letters | command `FD 66` (`picture`) | `C9:E3E0` | `IntroScreen001` |
| opening | page 14, `Page_Opening` | `C3:B61D-C6F1` | `TitleScreen` |
| the great star, last picture | page 13, `Page_StarShow` | `C3:C6F1-D123` | `StarScreen000-007`, `Picture000-007` |
| the fall | page 15, `Page_Fall` | `C3:D123-D379` | `StarScreen008-011` |
| game machine | line of the menu, `Arcade_Run` | `C3:D379-DE78` | `Picture008-015` |
| mine cart | pages 9 and 11, `Page_MineCart` | `C3:92DB-B61D` | `MineCart` |
| flight | page 16, `Page_Flight` | `C3:86EF-8F70` | `MenuScreen` |
| parade | command `FD 67`, `Parade_Enter` | `FF:A000-BBFF` | `Parade` |

- [From power-on to the files](#from-power-on-to-the-files)
- [The sword](#the-sword)
- [Scenes made of steps](#scenes-made-of-steps)
- [The mine cart](#the-mine-cart)
- [The game machine](#the-game-machine)
- [The parade](#the-parade)
- [Leftovers](#leftovers), [faults of the original](#faults-of-the-original)

## From power-on to the files

`Title_Run` (`C0:7347`) shows the logos, runs page 14, then the show of the game (maps and battles played by scripts, and page 11), then the title, and begins again. A button leads from the opening and from the show to the title, and from there (A or Start) to page 0; the logos take none.

- The first logo lights up once, then it turns into the second in eight steps; the nine pictures have 8 x 3 tiles each (`Logos_SendStep`).
- `Title_ShowTitle` waits 900 frames. The letters come in slowly after the show, and stand there at once after a button. A byte (`swordWasSeen`, `40:0FFE`) says that the game was once seen up to the scene of the sword; from then on the title shows the sword. The command `if_sword_seen` of the scripts looks at it, too.
- The letters are black at first. The falling stars are added to them, and only to them, so that the stars seem to shine through; then the letters get lighter, turn white and take their colours (`Title_MixLetterColours`, 256, 64 and 16 frames). The SA-1 mixes the colours (command `$14`).
- The objects of the title are records `TitleObject` at `40:2008`; the SA-1 makes the sprites (`Title_DrawSprites`, command `$0F`).
- `Pads_FindMultitap` (`C9:E04B`) looks for an adapter for more pads and answers in bits 7 and 6 of `$41`. Page 12 asks it through service 7 of `Packing_Call` ([menu.md](menu.md#the-pages)). The two texts beside the code (`C9:E02E`, `E0AC`) only mark where it begins and ends; nothing reads them.

`FD 66 row number` (`picture`) puts one of six lines over the map, from the row behind `row` on: three rows of 32 cells of `IntroScreen001`, sent in five steps, one in each vblank (`C9:E58D`). Four HDMA tables make the band in which it stands (`C9:E3E0`).

## The sword

`SwordScene_Run` (`C9:EA1B`) plays with the pictures of the title and takes no button. The big star turns in the clouds and breaks into seven, these into sparks (`SevenStars_Start`, `Sparks_Start`); the sword comes down while the
seven go around it (`SevenStars_Circle`), hits the castle, and the picture shakes. The letters come as in the title, then the seven stars fly away one after the other (`StarsLeave_Move`). At the end the byte `40:0FFE` is set, and the field goes on with
map `010` (`C0:0591`).

## Scenes made of steps

Opening, great star, last picture, fall and the end of the page with the star pieces have the same form: a table of steps with their length, a routine for each step that is called in each frame, and `sceneStepIsNew` = 1 in its
first frame. Objects have a routine each (`Objects_Move`), again with a table of steps.

| Opening | Step |
|---|---|
| 0, 1 | the picture moves down to the garden; clouds drift. Two maps and 28 shades of the sky by HDMA |
| 2 | dark within 63 frames: the SA-1 mixes 224 colours between day and night (`Opening_MixColours`) |
| 3, 4 | the enemy's craft; a film of 19 maps for the lightning (`TitleScreen000`) |
| 5, 6 | the garden goes black, the craft flies away in mode 7 |
| 7 | the call for help |
| 8 to 11 | the garden by day, the hero comes out and runs |

The great star (page 13): the piece with the number `pageParameter` starts to turn at frame 120, a round light opens at its place at frame 240 (`Light_SetCircle`, the edges come from the SA-1) and closes in the form of a star. With parameter 6 the
last picture follows.

## The mine cart

Four parts. 1 and 3 lie on a plane in mode 7, 2 and 4 are seen from the side.

**On the plane** the rails are a map of 64 x 64 fields. When the cart reaches the middle of a field, `Cart_EnterField` reads its number: straight, curve, fork (left and right choose, else chance), obstacle, end. In a curve that is taken too fast, and at an
obstacle that the cart does not jump over, it flies off the rails, turns by itself and comes back. The matrix for 160 lines comes from the SA-1 (`Cart_MakeMatrixOnSa1`). The mushrooms are drawn in 16 sizes that `Cart_MakeThingTiles` makes from the largest one at the start. They hang in the air: only a cart that jumps takes one (`Cart_TakeMushroom`).

**From the side** the picture is a list of screens of 16 x 16 fields. The fields 0-15 and 80-95 hold the cart, others stop it from below (`Cart_IsRail`). Things come from a list by the place of the cart: a row has a number of coins or mushrooms,
one each 32 dots, and two rows can run at once. In part 2 the cart has a light, a triangle in front of it. In part 4 the rails go up and down, and the light fades.

| Button | |
|---|---|
| B | jump |
| A, Y | brake |
| X | uses a mushroom: 120 frames faster; eight at most |
| L, R | horn |
| Start | stops the ride |

Page 11 is part 3 with the buttons of the list `CartDemoButtons`, 330 frames. The time stands in minutes, seconds and hundredths at the end.

## The game machine

A shooting game in the menu, once it was found. 96 records `ArcadeObject` at `40:2000`, all moved and drawn by the SA-1; each has a kind with a routine and a table of steps: player, shot, shell, piece of a shell, hurt player, points, count, heart.

- Shells come every 25 frames at first; every 480 frames this time gets shorter by one, down to 6, and the shells get faster.
- A shell that is hit breaks into four pieces (three while 16 pieces fly) that break others; each hit of a row gives twice as much as the one before (`ArcadePointsValues`).
- A, B and Y shoot. A hit player has 150 frames to press them `damage + 4` times. Every touch adds damage, a heart takes three points of it away. Hearts come at 10,000 points and then each 70,000.
- Bit 0 of `7034` chooses one of two sets of pictures. The most points stay in the saved game.

## The parade

`FF:A000` is a program without the kernel of the pages. It copies parts of the engine of the battle: the same kind of objects, their scripts (`FF:BBFF` on, [../db/modules.txt](../db/modules.txt)), and the interrupts by way of
`$306E-$3077`. Its own part is the ground that moves through (`Parade_StepGround`, pieces of ten columns), effects on colours and the letters.

The scripts call it with command `$E3` (`Parade_CommandFar`): 20 commands in the table `ParadeCommands`, among them new objects, a piece of ground, the colours of the sky, and texts. An effect is a record `ParadeEffect`, eight at `40:3A00` for colours and eight at `40:3B00` for texts (an effect on colours takes one of these, too, when the first eight are in use), with seven kinds (`ParadeEffectKinds`): blend colours, move whole rows in a circle, rotate colours in a row, blend an object's, blend the sky's, copy colours, write a text. The show ends when bit 0 of `7E:0700` is set; with bit 1, too, it starts again. Command 17 looks at the pad for 180 frames: only when B, Y and Up are held in all of them its script goes on, else the object goes.

## Leftovers

`python tools/game/leftovers.py` prints how much of each stands elsewhere in the ROM.

| Range | |
|---|---|
| `C0:7797-7F90`, `C9:FA83-FF71` | code of older builds of the title |
| `FF:F105-F800`, `FF:FE00-FFAD` | the letters of the parade, 2,048 bytes in front of their place, and pieces of its scripts |
| `FF:A01D`, `A2F3`, `A874` | a list of addresses, tiles of digits and a list for an effect, each without a reader |

No instruction has an address in one of these ranges, and no table leads there.

## Faults of the original

`RotateColours_Turn` (`FF:B25C`, the instruction at `FF:B2C4`) takes a wrong pointer when it turns the colours backwards. No script of the parade asks for that way, so it is not seen; it is read in the code only.

`SwordScene_Run` calls `SwordScene_StepFadeOut` 100 times (loop `C9:ED94`) before it sets the two cells that count for it (`C9:EDA1`), so it counts with what the field has left there. With 0 in `7E:006D`, as in a run that starts the scene by its command,
nothing happens in that time; with 1 to 100 the brightness would change too early.

`ArcadePoints_Add` (`C3:DC19`) means to put a new heart of the game machine at the place 0,0, but stores A, which is 8, where it cleared X. The heart starts 8 lines lower, and `ArcadeHeart_Start` chooses the column anyway. Read in the code only.
