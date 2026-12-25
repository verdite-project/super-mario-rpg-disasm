# Maps

What runs while the hero walks on a map: loading, drawing, movement of tiles and colours, the ground and what blocks on it. The files and how to edit them: [formats/map.md](formats/map.md),
[formats/graphics.md](formats/graphics.md). The code is in `db/modules/map/`; `python tools/show.py NAME` prints a routine with its header.

## Where things are

| ROM | |
|---|---|
| `C0:1AE0-3C47` | reading the records, loading blocks, transfers in vblank (main processor) |
| `C0:F5D5-F782` | places to cells (either processor) |
| `C9:4000-E02E` | camera, layers, changes, masks, windows of text, objects against the ground, moving tiles and colours, light, circles (mostly the SA-1; the header says so) |
| `DC:EA00-10000` | kinds of masks, a font that nothing reads, shape of a cell |
| `DD:0000-B000` | records and lists of the maps; at `A000` the code of the waves |
| `DD:DE00-10000` | groups of figures, pictures of masks |
| `D4:8000`, `E0:E000`, `E4:A000`, `F7:A000`, `FD:C000` | objects, floors, colours, rows of colours, kinds of ground |

The packed blocks (tiles, metatiles, tile maps, cells) are in the banks that [formats/packing.md](formats/packing.md#what-the-banks-hold) lists.

## Loading

The main processor reads the records, the SA-1 unpacks. In order:

1. `Map_ReadRecord`: the 18 bytes at `DD:0040` + 18 x map, then the 15 bytes of the graphics set at `DD:2440`. The results stand in I-RAM (`$3119`-`$315C`).
2. `Map_PlaceCamera`: camera and layers at the place of the hero.
3. Tile maps, metatiles and the cells of the ground (`groundCells`).
4. `Map_LoadTiles`: tiles to VRAM, the first picture of moving tiles over them. Tiles of layers 1 and 2 at word `$3000`, of layer 3 at `$2000`.
5. `Map_SpreadGround` on the SA-1: the 6 bytes of each kind of ground become 12 (`GroundRecord`), copied to `groundRecords` in work RAM.
6. `Map_StartChanges`: the changes that have to be kept are put on the tile maps and the ground.
7. `Map_LoadPlaces`: ways out and floors are marked on the cells (`placeMarks`, `placeKinds`).
8. `Map_PlaceHero`: the place that the way out gave.

The list of ways, masks, changes, moving tiles and moving colours is found through words at `DD:0030`; those of the floors and objects start their banks' parts themselves.

## Drawing

Three layers of 64 x 64 metatiles, of which the video memory holds 16 x 14 (or all of a layer, `whole`). While the camera moves, the SA-1 marks the edges to draw (`edgesToDraw`) and
builds the new row or column; the main processor sends it in vblank. The first and last 8 pixels of the screen are hidden by window 1 and HDMA, because the maps in the picture unit have no room for them.
Between two metatiles layer 3 has no tiles for the last 4 pixels, and shows its first column there.

`scroll1X` to `scroll3Y` have 4 bits behind the point, like the places of objects. Layers 2 and 3 go with the camera whole, double, half or a quarter of its way, or by themselves.

Order in vblank: scroll, brightness, registers, windows, colours, new rows and columns, moving tiles, figures, text, sound.

## The ground

A cell is a diamond of 32 x 16 pixels. A place in x, y (1/16 pixel) and height z becomes a cell and a quarter of it with `DC:F600`. A thing is drawn at `y - z`; height does not change x, y.

`Map_TestStep` looks at all quarters below the square of the hero for each step of a frame. `Map_TestGround` compares one with feet and head: with two floors the upper one counts when the head
is as high as its lower side. `Map_FindGroundHere` afterwards sets the height of the ground, slope, water, ceiling and priority of the object. `Map_TestNeighbours` keeps two cells apart that a
body must not cover together. Slopes take their height from `DC:F800` at the middle of the object.

An object record has `$60` bytes from `40:2000`: 0 is the hero, 1 and 2 the companions, 3 the camera, 4 to 6 the layers, then the things of the map. The place (x, y) is the upper corner of the
body; its middle is at `xOffset`, `yOffset`.

The routines for the ground share their work cells in I-RAM and take them from each other:

| | |
|---|---|
| `$3048`-`$304D` | question to the main processor and its answer: it fetches cells and ground records from work RAM, which the SA-1 cannot see |
| `$3050`-`$305B` | `groundRecord`, the record that is tested |
| `$3060`-`$3067` | what is left of the way of this frame, x and y; `$3068`-`$306D` the way already made, x, y, height |
| `$3094`-`$309B` | the way that the object wants, and its flags |
| `$30B4`-`$30BF` | found by `Map_FindGroundHere`: ceiling, ground, ground for the shadow, priority, slope, conveyor |
| `$30C2`-`$30CD` | the corners of the body in x and y |
| `$30CE`-`$30E3` | feet and head, in units and in levels, width and depth of the body, flags of the object; from `Map_FetchObject` |
| `$30E4`-`$30F6` | the cell, its mark and quarter, the place that is tested |

Every one of these routines changes `$3048`-`$3055`; the headers do not repeat that. "Also reads" in a header names the cells that a caller has set.

## Ways out and floors

`Map_StepOnFloor` runs once a frame on the SA-1. It finds a marked cell below the hero, compares the height, and sets `wayTouched` and `leavingMap`, or starts the event of the floor.
The main processor then reads the record again (`Map_TakeWay`) and loads the new map.

## Changes

A script names a change of the tiles or the ground by its number. A bit for each stands in `tileChangeStates` and `cellChangeStates`, 128 for each kind, and is saved. Changes without the
bit `kept` last until the map is loaded again. `Map_StartChanges` numbers the kept ones over all maps; that is why the build refuses more than 128.

## Light

`lightState` says how the picture gets dark, light, or of one colour; `dimState` dims the colours, with some rows left out. The bounds of circle, zigzag and star are made by the SA-1 and written
by HDMA. The waves of layer 3 are tables for HDMA channel 5 that the SA-1 makes (command `$1A`).

## Faults of the original

Found by reading the code; only the fault of `Map_StartChanges` was seen in the running game.

| Where | What | When it matters |
|---|---|---|
| `Map_StepDownRight`, `Map_StepDownLeft` | One `ldx` where `stx` is meant (C9:A8B7, C9:AC70): the new y of a corner of the body is lost, and the walls are tested with the old one. | Only on maps on which the hero walks around the edge to the other side: five maps, `repeats_x` in the files (`$00E`, `$036`, `$044`, `$095`, `$097`). |
| `Map_StepUpLeft` | The call of `Map_WrapPlaceX` that the three other slanting ways have is missing at C9:A311: a corner beyond the edge is not brought to the other side. | The same maps |
| `Map_FindBlock1` to `Map_FindBlock3` | For a layer that is `whole` in the video memory they read its edges with the data bank on work RAM, not on I-RAM where the edges are: a change would be drawn at a wrong place or not at all. | Never: 38 maps have a `whole` layer, and no change of tiles touches one. An edited map can have both. |
| `Map_StartChanges` | It writes the number of the first change for the maps up to `$1FE`, but not the one behind it, which is the end of the list of `$1FE`. `Map_ApplyChanges` (C9:4F3E) takes what stands in that cell of `tileChangeIndex` and `cellChangeIndex` for it and goes through bytes that are no changes, from the end of the two lists on. | Only on map `$1FE`, which has no change and to which no way and no script leads. The point `$37` of the world map would, but it is without use. |

## Bytes that nothing reads

- `DC:F200-F600`: a font. The code reads the tables beside it with fixed lengths.
- Zeros and `$FF` at the ends of the banks and between tables: fillers in `db/modules/map/trace.txt` and `db/modules/actor/trace.txt`. In bank `DD` they are `9EB6-9FFF`, `AB68-AFFF`, `B190-B7FF`, `C600-DDFF` and `DFE0-DFFF`.
  Only the fault with map `$1FE` (above) reads there: seen in `9EB6-9FFF` and `C600-DDFF`; with another number in the cell it would come to the three others, too. What stands there changes nothing on any other map.
- In the records of the maps byte `+$11`, bits 7 of `+$C` and bit 12 of ways and floors; bit 13 of a way.
- 21 of the 156 graphics sets are named by no map, and the blocks that no set names are the raw files of `packed`.
- `DD:EBE0-10000`, zeros after the last mask picture (no kind names one there), and the mask kinds from 104 on, zero.

## Checks

| | Command | Result |
|---|---|---|
| files | `python tools/formats/map/cli.py verify` | all tables and 710 blocks are as in the ROM |
| memory after loading | `mapemu.py load` | 511 of 512 maps have the tiles, colours, tile maps, ground and changes of the files. Map `$1FF` has no end in its lists |
| picture while it runs | `mapemu.py run` | tiles, colours and what the screen shows of three layers: the same in 346 of the 347 maps that ways lead to; map `$04C` never gave control |
| ground | `mapwalk.py` | height and walls as in the files on 37 of 40 maps; on the other three the hero could not be led, and nothing was compared |
| ways out | `mapwalk.py --ways` | 41 ways: 38 led to the place of the file, in front of two stood a thing, one map did not get ready |
| edited | the same with `--rom` and `--assets` of `maptest.py mod` | the game shows the edited files |

The checks in the emulator are not part of `make check`; they need about a minute each, `run` three.
