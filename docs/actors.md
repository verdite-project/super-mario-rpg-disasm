# Persons and things on the maps

Module `actor` (`C0:0D68-1AE0`, `C0:83CE-B88B`), on the SA-1 unless a header says otherwise. Pictures: [formats/sprites.md](formats/sprites.md). Scripts: [script.md](script.md). When in a
frame it runs: [engine.md](engine.md).

## The list of objects

An object is a record of `$60` bytes, `struct MapObject` (`db/modules/script/structs.txt`), from `40:2000` on; the SA-1 sees the block at `$6000`.

| At | Number in `$309E` | |
|---|---|---|
| `$6000` | 0 | the hero |
| `$6060` | 1 on | the other members, as many as `$303F` less 1 |
| `$6120` | 4 | camera, then the three layers: they have scripts and motions like objects |
| `$62A0` | `$10` on | the objects of the map, `$3100` of them |
| behind them | `$80` on | what is made while the map runs, `$3101` of them; bit 7 of `+0E` is set as long as one exists |

There is room for 35 records. Places have 4 bits behind the point: `+00` x, `+02` y, `+04` height. On the picture y is y less height.

## From the record of the map to an object

`D4:8000` has an address for each map. `Actor_ReadObjects` reads the list: a byte with the number of the picture setting (`DD:DE00`), then groups. A group is a head of 8 bytes and
1 to 16 objects of 4 bytes.

| Head | | Goes to |
|---|---|---|
| byte 0 | bits 0-3 number of objects less 1, 4-5 kind | `+58` |
| byte 1 | bits 0-2 speed; 3 turns to the hero; 4 cells of the ground with `only_party` are closed to it; 5 without effect; 6 feet move; 7 stands on objects | `+06`, `+07`, `+08`, `+09`, `+59`, `+0C` |
| byte 2 | what it meets, a bit each | `+0A` |
| bytes 3-5 | bits 0-1 what happens at a wall; 2-11 figure; 12-21 script | `+0B`, record at `DD:B800`, `+32` |
| bytes 6-7 | bits 0-11 event, or for kind 2: 0-8 battle, 9-11 what comes after it; 12-15 what starts it | `+52`, `+53`, `+59` |

| Object | |
|---|---|
| byte 0 | by the kind, below |
| byte 1 | bits 0-6 x, 7 it is there at the start of a game (kept in `40:2D20`, so a script can change it) |
| byte 2 | bits 0-6 y, 7 half a step higher |
| byte 3 | bits 0-4 height, 5-7 direction |

| Kind | | Byte 0 |
|---|---|---|
| 0 | person or thing | bits 0-2 are added to the figure, 3-4 to the script, 5-7 to the event |
| 1 | chest | **what is inside**: it goes to `+54` and from there to the event. `$FF` when its second bit (`40:3D80`) says that it was taken |
| 2 | monster | bits 0-3 are added to the script, 4-7 to the battle |

The words for these numbers are in `tools/formats/objects/names.txt`; the map files use them ([formats/map.md](formats/map.md#objects)). `python tools/formats/objects/list.py show 010` prints a map with them, `stats` counts:
3,135 objects in 1,831 groups on 481 maps (2,414 things, 536 monsters, 185 chests), 351 figures, 412 scripts. The word of a script says what its commands do, not more:
`wanders_005`, `hunts_004`, `walks_091`.

**What starts the event** (`+59` bits 4-7, `C9:CCCE`):

| | A | walks against it | lands on it | hits it from below |
|---|---|---|---|---|
| 1, 2 | x | | | |
| 3 | x | | x | x |
| 4, 5 | x | x | | |
| 6 | x | x | x | x |
| 7 | | | | x |
| 8 | | | x | |
| 9 | | | x | x |
| 10, 11 | | x | | |
| 12 | | x | x | x |

With 2, 5 and 11 the hero has to look at it.

**What it meets** (`+0A`, `C9:C45E`): bit 2 the ground of the map; 3 the hero; 4 the hero and those members that have bit 6; 5 objects that have bit 7; 6 the party meets it; 7 other objects
meet it. No code was found that reads bits 0 and 1.

**At a wall** (`+0B` bits 0-1): 0 and 2 take back a movement that does not get through and try it again in the next frame; 3 goes as far as it is free, and the rest is lost. 1 does as 0
while the object stands on the middle of a square (`+0B` bit 7), else as 3; a movement by squares ends in front of a closed square (`C0:CB13`).

## A frame of an object

`Actor_MoveAll`, in this order, for hero, members, layers, objects of the map, objects made in play:

1. `Actor_PrepareMoves`: the way of the frame (`+48`, `+4A`, `+4C`) is 0. One that is hidden and has no given script does not take part.
2. `Actor_FindWays`: conveyor below it, its script until a command takes time, motions of the script, for the hero the pad; gravity; edges of the map; ground and other objects (`C9:79C7`).
3. `Actor_FindWaysOfRiders`, `Actor_FindWaysOfCompanions`: one that stands on an object, or goes with one, adds its way to its own and is tested then.
4. `Actor_TakeWays`: the ways are added to the places; `C9:4000` moves the camera; the mark `$3002` lets the main processor go on.
5. `Actor_AnimateAll`: the next step of the sequence. 6. `Actor_DrawMasks`, `Actor_LoadAndDrawAll`, `Actor_DrawShadows`.

**Ways** are in 16ths of a pixel for a frame. The speeds 0 to 7 (`+06` bits 0-2) are 16, 32, 48, 64, 128, 8, 4, 4. In a slanting direction y goes half as far as x. Directions: 0 right, 1 right down,
2 down, and on clockwise to 7.

**The hero** walks with his speed, runs with Y with twice that, and swims with half of it, or all of it with Y. B starts a jump with the speed `$6C`, under water `$22`. On a slope the direction bends to that of the slope.

**In the air** (`+0C` bit 6) the height grows by the speed less 4, and the speed falls by 8 down to `-$70`. Under water it grows by the speed, which falls by 1. Something above ends the rise: the speed becomes 0.
The object lands where the ground (`+4E`) is reached.

`python tools/game/objectmoves.py run --maps 50`, then `check`, computes all this again on 58 maps: for 57 heroes and 107 moving objects, 12,800 and 23,661 frames, place, height and speed are those of the RAM to
the end. The counts depend a little on the saved state that the runs start from. Its last line says what is taken from the log and not computed: the starts of movements and jumps by scripts, the way of motions, and what `C9:79C7` leaves of a way.

## Which picture

`+20` is the place of the first sprite of the object in `spriteCache`; the body (`+59` bits 0-2) says how many directions its pictures have. `+10` and `+11` say which pose is wanted, `+12` which one
runs, `+13` the mould, bit 7 mirrored.

- `Actor_Stand` starts the sequence for a direction; m is mirrored:

| Body | right | right down | down | left down | left | left up | up | right up |
|---|---|---|---|---|---|---|---|---|
| 0, 3 | 1 m | 0 m | 0 m | 0 | 0 | 1 | 1 | 1 m |
| 1 | 1 m | 0 m | 10 | 0 | 0 | 1 | 1 | 1 m |
| 2 | 0 m | 0 m | 0 m | 0 | 0 | 0 | 0 | 0 m |
| 4 and more | 12 m | 0 m | 10 | 0 | 12 | 1 | 11 | 1 m |

  So sequence 0 is the front and 1 the back, seen slantwise.
- The hero has more sprites behind his first one: 1 for jumping (moulds 0-4 up, 5-9 down) and swimming (sequences 10-14), 6 for climbing (sequences 7 and 8).

**Room for pictures.** The sprites of the field use the video memory `$6000-7FFF`; the SA-1 puts pictures together at `40:4000`, and the main processor sends one half of it in each frame. So a new picture can be
seen a frame later than its place. A block is 2 x 2 tiles, eight blocks in a row. Persons have blocks of their own, and only the mould that is shown is there. Up to three *common sets*
(`struct CommonSet`) hold all moulds of a thing that many objects have, such as coins; they are chosen by the picture setting of the map. `Actor_LeaveSetRoom` is to give a place in a common set back. A fault of the original: it finds the right bit only for
the first row of the set (`C0:A0F2`), so a place further down stays in use until the map is loaded again.

**Drawing.** x is (`+00` + `+5C` - camera) / 16 + 8; y is (`+02` + `+5E` - `+5A` - height - camera) / 16 + 8. A mould of 3 tiles goes from x - 12 to x + 11, one of 4 from x - 16 to x + 15; its lower edge
is at y + 4. A mirrored point x is at -1 - x. In a common set the left edge is always x - 12 (mirrored: x - 20 for the sets with `+16` bits 5-6 = 1), so such a picture can stand some pixels beside its
place in the file. A square that begins more than 8 pixels outside the picture is left out. The entries go to figures, which `Oam_MakeList` orders by priority and depth.

**Colours.** The rows of the objects are 8 to 15 of the palettes; objects with the same row of `E5:3000` share one. On maps with water only four, the other four are the same colours under water. The sprites `$5B`, `$60` and `$80`
take the row of sprite 0, `$AC` that of `$19`. The list of moving colours of a map (`DD:9CF1`) can also turn a row of the objects, for example that of the save blocks.

`python tools/game/objectcheck.py run --maps 90`, then `pictures`, compares this with the running game at three moments of each map: 969 objects on 113 maps, with 96 sprites, in the last run. All pictures are those
of the files, all colours too, but for 28 objects whose row the map makes move. The hero was seen on all maps, members 1 to 4 on the maps with room for them
(`--party 0,1,2 --members` and `--party 0,3,4 --members`). The three pictures it calls "a mould that the file does not have" are those of map `09B`, see [formats/sprites.md](formats/sprites.md#poses).

## Made in play

`Actor_MakeFree` makes an object from a record at `DD:B000`: coins, flowers, clouds of dust, what a script asks for (`create`). Kinds 0 to 7 take the blocks of the common set of coins. When there is no record, room or
colours free, nothing is made and the script jumps to its label. `Actor_DropLastFree` takes the last ones away when they have ended.
