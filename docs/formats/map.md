# Maps

The codec `map` (`tools/formats/map/`) turns the 512 maps of the game into files for the editor [Tiled](https://www.mapeditor.org) and text files, and turns these back. Tiles, metatiles and
colours: [graphics.md](graphics.md). The code that uses all this: [../map.md](../map.md).

```
python tools/formats/map/cli.py extract             ROM -> assets/map/
python tools/formats/map/cli.py refresh             after an edit: draw the pictures again, give all copies of a shared block the same contents
python tools/formats/map/cli.py verify              write all files, read them back, compare with the ROM
python tools/formats/map/maptest.py errors          wrong files and the messages for them
python tools/formats/map/maptest.py mod             a tree with many edits, built and read back
python tools/formats/map/mapemu.py load             the game loads all maps; its memory is compared with the files
python tools/formats/map/mapemu.py run              the same for the picture while the game runs
python tools/formats/map/mapwalk.py [--ways]        where the hero can walk and at what height [where the ways lead], compared with the files
python tools/build.py --build-dir build/x --mod --assets DIR
```

`mapemu.py run` and `mapwalk.py` need a saved state: `python tools/emu/mkstate.py --states build/states/base`. The state holds addresses, so both are
for the original and for edited builds whose code stays; `load` starts from power-on and also takes a moved build (`tools/build.py --shift`).

In the tables of lists the words behind the last list are the end of the table, for the game reads a list up to the next
word. The source writes them as the label of the table plus its length, so they stay right when a table moves or grows. `load` takes a moved build with `--rom`:

```
python tools/build.py --build-dir build/pad --shift pad=16,data=16
python tools/formats/map/mapemu.py load --rom build/pad/smrpg.sfc --out build/map-emu-pad
```

## The files

| File in `assets/map/` | |
|---|---|
| `maps/01D.txt` | a map: record, ways out, floors, objects, masks, changes |
| `graphics.txt` | the graphics sets: which blocks belong together |
| `sets/017/layers.tmx` | the three layers of a set, for Tiled |
| `sets/017/ground.tmx` | its ground, for Tiled, over a picture of the set |
| `metatiles/`, `tiles/` | blocks that the layers are made of |
| `ground0.txt`, `ground1.txt` | the kinds of ground |
| `colours.txt`, `colour_rows.txt`, `moving_colours.txt`, `moving_tiles.txt`, `screens.txt`, `masks.txt`, `masks.png`, `cell.txt` | tables that maps share |
| `seen.txt` | what each block was when the files were written. Do not edit it |
| `*.tsx`, `layer?.png`, `picture.png`, `ground?.png` | drawn from the others, only to look at |

A map has no tile maps of its own: `map graphics=17` leads to `sets/017/`. Which maps a set belongs to stands in the properties of `layers.tmx` (`maps`), and which other sets have the same
block in the properties of each layer (`shared with`).

## How to edit a map in Tiled

1. `cp -r assets build/my-files`, with its hidden files. Keep the copy below `build/`, which git ignores.
2. Look up the set in `map/maps/NNN.txt` and open `map/sets/SSS/layers.tmx`. Choose a layer, then take metatiles from the tileset with the same name: a metatile of `layer2` on `layer1` is
   refused, as are mirrored or turned ones. An empty place is metatile 0. The size of the map stays.
3. Open `ground.tmx` for the ground. Its cells are diamonds of 32 x 16 pixels, every second row half a cell to the right; the tile map calls this *staggered*. A tile is a record of
   `ground0.txt` or `ground1.txt`, drawn as the block that it is; its property `means` says the same in words.
4. `python tools/formats/map/cli.py refresh --assets build/my-files/map`.
5. `python tools/build.py --build-dir build/mine --mod --assets build/my-files`. The ROM is `build/mine/smrpg.sfc`.

Keep the layers in CSV or in base64 with zlib or gzip, and the map finite.

**Shared blocks.** A tile map that several sets use stands in the `layers.tmx` of each. Edit one of them, then `refresh` copies it into the others. When two copies were edited in different ways,
the build and `refresh` do not choose: they name the files and stop. To give a set a block of its own, choose a number in `graphics.txt` that no other set uses, and `refresh`.
Only the blocks that a set of the game names have files here; the others (7 of `MapCells`, 10 of `MapMetatiles`, 10 of `MapTilemap`) are raw files of the codec `packed`.

**Room in the ROM.** Lists and blocks may get longer; the build finds a place or says that there is none. A table with a list for each map stays in its bank. Free there, next to the tables of the original: 9,330 bytes for ways,
masks, changes and what moves (all in bank `DD`), 4,073 for objects (`D4`), 571 for floors (`E0`): the lines `filler` in `db/modules/map/trace.txt` and `db/modules/actor/trace.txt`.

**Room in memory.** What the game loads for one map has a fixed place, and the game does not test whether it fits. So the build refuses more than 28 objects, 24 masks with 16 different pictures, or 128 cells with a way or a floor
on a map, and lists of more than 6 `tiles` or 8 colour lines. All maps together have at most 3,424 objects and 256 chests, for the game keeps a bit for each.

## Coordinates

| | |
|---|---|
| metatile | 16 x 16 pixels; a map is 64 x 64 |
| cell | a diamond, 32 x 16 pixels, on the ground. Column `x` 0 to 32, row `y` 0 to 128. Its middle is at pixel 32`x` (+16 in odd rows), 8`y` |
| level | 8 pixels of height, half a cell side. A thing at level `l` is drawn 8`l` pixels higher than its cell |

The two directions of a cell are down-right and down-left; from cell (`x`,`y`) they lead to (`x` + `y` mod 2, `y`+1) and (`x` - 1 + `y` mod 2, `y`+1).
`facing` and other directions count from 0 = right on the screen, clockwise by an eighth: 1 = down-right, 3 = down-left, 5 = up-left, 7 = up-right.

## The text files

A line is a word and parts `name=value`. A part without `=` is a switch; leaving it out clears it. `$` marks hexadecimal numbers. `#` starts a comment. A part that has its usual value is
not written. `bit12` and `unread` are bits that are set in the ROM and that no code tests; they are kept so that the build gives the original.

### The record of the map

| Line | Part | |
|---|---|---|
| `map` | `graphics` | the graphics set |
| | `name` | the text with the name of the place; without it no name |
| `edges` | `left`, `top`, `right`, `bottom` | the part of the tile map that is the map, in metatiles; `right` and `bottom` are the last ones |
| | `camera_inside` | the camera stops at the edges |
| `layer1` | `repeats_x`, `repeats_y` | the layer goes on at the edge with the other side |
| | `whole` | the whole layer stays in the video memory; else only the part around the screen |
| `layer2`, `layer3` | the same, and `shift_x`, `shift_y` | where the layer lies, in metatiles, -64 to 63 |
| | `follows_x`, `follows_y` | how far it goes with the camera: `same`, `double`, `half`, `quarter` |
| | `speed`, `direction` | it moves by itself |
| | `stays` | it does not go with the camera |
| `look` | `screens` | the line in `screens.txt`: which layers are shown, how they are mixed |
| | `waves` | layer 3 moves in waves, 1 to 15 |
| | `moving_tiles`, `moving_colours` | lists in the files of these names |

### Ways, floors

    way to=$01E x=13 y=20 level=4 levels=0 beside arrive_x=5 arrive_y=92 arrive_level=8 facing=1 cells=2 goes=up

A way takes the hero to the map `to`, when the hero comes to one of the cells. It counts for a hero who stands as high as `level` or up to `levels` higher. `beside`: at the upper end of these heights it
counts for every cell that the body of the hero covers; without it only for the one below the middle.
`cells` cells in a row are the same way; `goes` is the direction in which they follow, `up` (up-right) or `down` (down-right). The hero comes out at `arrive_x`, `arrive_y`,
`arrive_level` and looks to `facing`. `shows_name`: the name of the new place is shown. `way_to_world` leads to the map of the world, to `point`.

`start song=2 event=$2D0`: the music, and the event that runs when the map is entered. `floor event=... x= y= level= levels=`: an event that starts when the hero comes to the cells.
A map with a `floor` needs a `start`.

### Objects

    objects sprites=32
    group kind=thing figure=mushroom_man_red_64 script=idle_00f start=press turns feet meets=for_party event=$26D
      object x=8 y=14 level=8 facing=2 there
      object x=9 y=20 level=8 facing=2 there figure+=1 event+=2   # mushroom_man_blue_65

`objects` starts the list; `sprites` is the setting in `picture-settings.txt` that shares out the video memory for the figures ([sprites.md](sprites.md)). `group` has what several objects share, and 1 to 16 lines
`object` below it have their own values. How the game uses all this: [../actors.md](../actors.md).

| `group` | |
|---|---|
| `kind` | `thing`: a person or thing; `chest`; `monster` |
| `figure` | what it looks like: a line of `figures.txt` in the files of the sprites |
| `script` | what it does by itself ([script-commands.md](script-commands.md)) |
| `speed` | 0 to 7 |
| `start` | how the player starts its event or battle: `press`, `press_facing`, `press_or_land_or_hit`, `press_or_touch`, `press_or_touch_facing`, `any`, `hit`, `land`, `land_or_hit`, `touch`, `touch_facing`, `touch_or_land_or_hit`. *press* is the button A, *touch* walking against it, *land* a jump on it, *hit* a jump against it from below; with *facing* the hero has to look at it. Without `start` nothing does |
| `turns` | it turns to the hero before the event |
| `barred` | cells of the ground with `only_party` are closed to it |
| `feet` | its feet move when it walks |
| `lands` | it stands on other objects |
| `always` | without effect |
| `meets` | what stops it, with commas between the words: `ground`, `hero`, `party`, `things`; `for_party` and `for_things`: those are stopped by it. No code was found that reads `unread_1` and `unread_2` |
| `stop` | what becomes of a movement that does not get through. `waits` (the usual one, not written): it is tried again in each frame. `waits_2`: the same, but its height may follow the ground. `slides`: it goes as far as it is free, and the rest is lost. `gives_up`: like `waits` while the object stands on the middle of a cell, else like `slides`; a movement by cells ends in front of a closed one |
| `event` | the event that starts. For a monster one of `$010` to `$017`: they run the battle and what comes after it |
| `battle` | only for monsters: the pack of enemies, a line of `packs.txt` ([battle-data.md](battle-data.md)) |

| `object` | |
|---|---|
| `x`, `y`, `level`, `facing` | its place and direction |
| `there` | it is there at the start of a game. Scripts can change that, and the game keeps it |
| `figure+`, `script+`, `event+` | for a thing: added to the numbers of the group, up to 7, 3 and 7. The words of the sums stand behind the line as a comment |
| `holds` | for a chest: the number of what is inside. The event of the chest gets it |
| `script+`, `battle+` | for a monster: added to the numbers of the group, up to 15 |

**Words and numbers.** A number is understood wherever a word stands. The words for `kind`, `start`, `meets`, `stop` and the switches are those of `tools/formats/objects/names.txt`. A figure is named after its sprite and a script
after what its commands do, both with their number behind: `python tools/formats/objects/list.py figures` and `scripts` print them, figures with a decimal and scripts with a hexadecimal number. These words come from the
ROM of the game. They stay when you change a figure or a script, and a wrong pair of word and number is refused.

### Masks

`mask kind=70 x=14 y=25 level=4`: a picture from `masks.txt` that hides the figures behind it, such as a gate. `tall`: two of the masks above each other.

### Changes

A script can show or hide a change by its number, counted in the map from 0.

    tiles x=10 y=20 width=2 height=1
      layer1 0 0
      layer1_set 34 35
    cells x=5 y=40 width=1 height=2
      ground 0 / 7

`tiles` replaces metatiles: `layer1` is the picture that is put there, `layer1_set` the second one when the change is set back. `cells` replaces kinds of ground: a row goes down-right, the next
row lies down-left of it. `kept`: the game remembers the change and it is saved; there is room for 128 of each kind, 106 and 56 are used. The kept changes of a map stand in front of the others.
Changes that are not kept last until the map is loaded again.

## The ground

A line `ground N` in `ground0.txt` or `ground1.txt` is what a cell can be. `height`, `gap`, `thick`, `depth` count in **steps of two levels** (16 pixels): `height=4` is level 8 in a way or an
object.

| Part | |
|---|---|
| `height` | the height of the floor |
| `half` | one level more, half a step; for the part that `shape` names |
| `thick`, `gap` | a second, upper floor: above the lower one is a `gap` of air, then `thick` of ground. Someone with room in the gap walks below, someone on top above |
| `shape` | which of the two floors `quarters`, `half`, `slope`, `not_with` and `moves` belong to: `lower` or `upper` |
| `quarters` | which quarters of the diamond the floor fills, bits: 1 above, 2 left, 4 right, 8 below. Without it the whole cell |
| `slope`, `rises` | the floor climbs by one step from one edge of the cell to the other. The shape is one of four in `cell.txt`, by `rises` / 2: 0 and 1 are high above, 2 and 3 high below |
| `lower_half` | the slope climbs by half a step only. In an `upper` part a `depth` of 8 or more does that |
| `wall` | from the height of the upper floor's lower side on, nobody passes the quarters of the cell |
| `not_with` | cells that a body must not cover together with this one, bits: 1 up-left, 2 up-right, 4 down-left, 8 down-right. It makes an edge between two cells |
| `climb` | the hero climbs here |
| `water`, `depth` | water, and how far its surface lies above the ground |
| `moves`, `direction` | the ground carries along: speed 1 to 3 to a direction. In place of `not_with` |
| `priority`, `upper_priority` | how figures here are drawn against the layers, 0 to 3; `upper_priority` for those on the upper floor |
| `counter` | the player can speak to someone behind it |
| `only_party` | closed to objects of the map that are `barred` |
| `struck`, `struck_kind` | a block that the hero can hit from below, and what becomes of it |
| `battle` | which of the four backgrounds of `battles=` in `graphics.txt` a battle has that starts here. 0 in all records of the game |

**When is a place free?** The body of the hero is a square on the ground, its sides 3/8 of those of a cell. The game looks at all quarters of cells that it covers. In a cell with two floors the upper one
counts when the head reaches its lower side, else the lower one. The place is free when no floor that counts is higher than the feet; the hero stands on the highest one. Without a slope
the hero does not walk up at all: a step up needs a jump, or `climb`.

Which of the two files a set uses stands in `graphics.txt` (`ground=`).

## Edits that are refused

Numbers out of range and numbers of things that do not exist, unknown parts and words, more than a map has room for, mirrored tiles, tiles of a wrong tileset, a layer of another size, a shared block with two versions, changes in the wrong order, too many kept changes, lists of
map `$1FF` (its tables have no end). Each message has the file and the line, or column and row.

## Limits

- 512 maps, 156 sets, 1,024 kinds of ground in each list, 104 kinds of masks, 94 colour lists, 256 rows of colours: the tables have fixed sizes.
- A layer has 64 x 64 metatiles, the ground 33 x 129 cells.
