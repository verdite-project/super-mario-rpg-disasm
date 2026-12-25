# Tiles, metatiles and colours of the maps

Part of the codec `map`; the page for the maps themselves is [map.md](map.md).

A map names a **graphics set** (`assets/map/graphics.txt`), and the set names the blocks: tiles, metatiles, tile maps, ground, colours. Sets share blocks: a change in a block shows in
every map whose set names it.

## `graphics.txt`

156 sets with four lines each. 135 of them are used by a map. All numbers are those of the packed blocks (`Tiles136`, `MapTilemap076`, `MapMetatiles038`, `MapCells037`).

| Line | Parts |
|---|---|
| `graphics` | `tilemap1` to `tilemap3`: a `MapTilemap` for each layer (layers 1 and 2: 64 to 319, layer 3: 0 to 63). `shape`: `square` is 64 x 64 metatiles, `tall` 32 x 128, `wide` 128 x 32; the game's sets are all square. `cells`: a `MapCells`, the ground. `ground`: which list of kinds the ground is made of, `ground0.txt` or `ground1.txt` |
| `metatiles` | `layer1` to `layer3`: a `MapMetatiles` for each (layers 1 and 2: from 32 on, layer 3: from 0 on). `layer3_in_front`: the tiles of layer 3 with `!` stand in front of everything |
| `tiles` | `a` to `e`: the blocks of tiles of layers 1 and 2 (`Tiles`, 72 on), `layer3`: that of layer 3. A part that is missing is left as it was in the video memory |
| `other_parts` | `colours`: the number in `colours.txt`. `battles`: the picture behind a battle that starts here |

Where the tiles go; a metatile of layers 1 and 2 counts them from VRAM word `$3000`, one of layer 3 from `$2000`:

| Part | VRAM (words) | Number in a metatile |
|---|---|---|
| `a` | `$3000` | 0 to 255 |
| `b` | `$4000` | 256 to 383 |
| `c` | `$4800` | 384 to 511 |
| `d` | `$5000` | 512 to 639 |
| `e` | `$5800` | 640 to 767 |
| `layer3` | `$2000`-`$23FF` | 0 to 127, four colours |

Of a block larger than its place only the first part is loaded.

## `tiles/*.png`

One picture for a block, 16 tiles wide, with a palette of 128 colours: 8 rows of 16. The palette shows the colours of the first set that uses the block. **Only the numbers of the
colours count**, not the colours themselves: a paint program must keep the palette (indexed colours). Colour number 0 of each row is transparent.

- A tile uses one row of 16 colours, a tile of layer 3 a row of 4. Which one is not in the block: the metatile says it. In the picture a tile must keep to one row; a mix is refused.
- The height may change in steps of 8 pixels, up to 128. The packer finds the room in the ROM, or says that it has none.
- Tiles for the moving tiles (`Tiles040` to `Tiles070`) are here as well.

## `metatiles/*.txt`

A metatile is 16 x 16 pixels, four tiles: above left, above right, below left, below right.

    metatile 4 0.7 12.3h 0.1 5.6v!

`12.3h`: tile 12 with the colours of row 3, mirrored left to right. `v` is mirrored top to bottom, `!` in front of the figures (the bit of the tile map). Tile numbers go from 0 to 1023, rows
from 0 to 7. A block has 512 metatiles, for layer 3 128.

## Colours

- `colours.txt`: 94 lists. The number behind `colours N` is the colour behind all layers; then rows 1 to 7 of 15 colours, `red/green/blue`, each 0 to 31. `+` is the bit 15 of the word, which has no effect.
  `row0` is the row 0 that all maps have.
- `colour_rows.txt`: 256 rows for colours that move or change.
- `moving_colours.txt`: lists of what the colours do. A map names one with `moving_colours=`.

| Line | Does |
|---|---|
| `turn` | the colours `first` to `last` of a row change places in a ring, one step every `speed`; `down`: the other way round |
| `change` | the row takes one row of `colour_rows.txt` after another, `pictures` of them from `rows` on |
| `fade` | the same, but by small steps from one to the next |
| `part` | the same as `change`, only for the colours `first` to `last` |

`once`: stops at the last one. `to_and_fro`: turns back at the last one instead of starting again.

## `moving_tiles.txt`

A map names a list with `moving_tiles=`. `source`, `source2`: the blocks with the pictures, for layers 1 and 2 and for layer 3.

| Part | |
|---|---|
| `from` | the first tile in the source |
| `to` | the first tile that is replaced, numbered as in a metatile |
| `frames` | how long a picture stands |
| `count`, `pictures` | how many tiles one picture has, how many pictures follow each other in the source |
| `to_and_fro`, `backwards`, `once` | there and back; starts with the last picture; stops at the end |
| `layer3` | the tiles have four colours and come from `source2` |

## Pictures that are only looked at

`sets/NNN/layer1.png` to `layer3.png` (the metatiles as tilesets of Tiled), `sets/NNN/picture.png` (all layers together), `ground0.png`, `ground1.png` are drawn from the files above. An edit of
them does nothing; `cli.py refresh` draws them again.
