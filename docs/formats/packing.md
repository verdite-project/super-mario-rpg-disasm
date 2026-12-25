# The packing

The game has one general unpacker, `Packing_Unpack` (`C0:F7AC`), which runs on both processors, and one of another kind for the parade at the end,
`Packing_UnpackParade` (`FF:A57A`). 989 blocks in 28 tables are packed for the first: 1,481,999 bytes, 5,623,682 unpacked. Six blocks are packed for
the second: 27,524 bytes, 67,328 unpacked. The packers in `tools/formats/` give all 995 back byte for byte.

```
python tools/formats/packing.py verify            unpack and pack the 989 blocks, compare with the ROM
python tools/formats/packing.py tight             how much shorter the blocks of each table can get
python tools/formats/packing.py unpack ADDRESS FILE
python tools/formats/packing_lzss.py verify       the same proof for the six blocks (also: list, search, emu)
python tools/formats/packed_list.py list          each block: name, address, sizes, table and number, contents, who names it
python tools/formats/packed_list.py runs          the runs of tables
python tools/formats/packed_list.py unnamed       the blocks that no record and no loader names
python tools/formats/packed_list.py banks         what is packed in each bank and where the last block ends
python tools/formats/packed_list.py search        is there a block that no table names?
python tools/formats/packing_emu.py all           the game's own unpacker on all blocks, on both processors, compared with packing.py
python tools/formats/packing_emu.py maps          the game loads its 512 maps; the blocks it unpacks, compared with those the records name
python tools/formats/packing_emu.py play --list   the blocks that a run loads (--inputs inputs/demo.inp: title, demo, a battle)
python tools/formats/packed/cli.py verify         the files of the codec
python tools/formats/packed/packedtest.py run     a game with changed and longer blocks, read through its tables and played
python tools/formats/packed/packedtest.py moved   the blocks in another order, played
```

## The blocks

A block starts with the byte 1, which nothing reads. Then come commands, up to `$FF`. There is no length in front. A block must end in its bank, and so
must what is unpacked.

| Command | Bytes behind it | Writes |
|---|---|---|
| `00`-`EF` | n + 1 bytes | these bytes |
| `F0` | b | the high nibble of b, (b & 15) + 3 times |
| `F1` | n v | v, n + 4 times |
| `F2` | n b | the low nibble of b as a byte, then the high one, n + 2 times |
| `F3` | n lo hi | the word, n + 2 times |
| `F4` | n a b c | three bytes, n + 2 times |
| `F5` | n v, n + 4 bytes | v in front of each of them |
| `F6` | n v w, n + 3 bytes | v w in front of each |
| `F7` | n u v w, n + 2 bytes | u v w in front of each |
| `F8`, `F9` | n v | v, v + 1, v + 2 ... or v, v - 1 ...: n + 4 bytes |
| `FA` | n v s | v, v + s, v + 2s ...: n + 5 bytes |
| `FB` | n lo hi s | words, each s more than the one before (s with a sign): n + 3 words |
| `FC` | lo hb | a copy: distance ((hb & 15) << 8 \| lo) + 1, length (hb >> 4) + 4 |
| `FD` | d n | a copy: distance d + 1, length n + 20 |
| `FE` | b | a copy: distance (high nibble) * 8 + 8, length (b & 15) + 3 |
| `FF` | | the end |

`FC` and `FD` move words, `FE` a word and then bytes. A copy that reached into itself would not repeat what it writes; the blocks have none.

### How the original packs

`pack()` in `tools/formats/packing.py` gives the bytes of the ROM for all 989 blocks. It goes through the data once and never looks ahead:

- **Runs first.** The gain of a run is its length less its cost. The kinds are tried in the order `F8 F9 FA F1 F2 F0 F4 F3 FB`; a later one wins only
  with a larger gain. A run needs a gain of 1 while a literal is open, else of 0.
- When there is none, `F5`, `F6`, `F7`, with at least 4, 3 and 2 groups. `F5` stops where three of its bytes follow at equal steps, `F6` where two of
  them are equal.
- `F4` to `F7` are used only while 1,024 bytes or more are left. One value 514 times or more is written as `F4`. `FB` takes 514 bytes at most.
- **Then a copy**: the longest one from every second place of the last 4,096 bytes, then from the places between them; the length is at most the
  distance and 256. It takes the place of a run only when its cost for each byte is smaller.
- A literal is written out when it has 240 bytes.

`pack_tight()` finds a shorter form (1,428,496 bytes for all). Only changed games use it, and only when a bank is full.

## The second format

`Packing_UnpackParade` reads six blocks in bank `F8`; `FF:A98F` and the code behind it name them by constants. The head has two numbers of 32 bits,
high byte first: the unpacked length, which nothing reads, and the packed length without the head. Then a byte of flags, bit 0 first, for the next
eight items. 1 is a byte as it is. 0 is a copy in two bytes: the first one and, as bits 8-11, the high nibble of the second are the distance
(1-4095), the low nibble of the second is the length less 3. A copy goes byte by byte and may reach into itself.

The original packer takes the longest copy, of several the nearest, but writes a byte as it is when the next place has a longer one.
`packing_lzss.py` gives all six blocks back; its `search` finds no seventh.

| Block | | Unpacked | |
|---|---|---|---|
| `Parade000` | `F8:0000` | 24,576 | tiles, to VRAM `$0000` |
| `Parade001` | `F8:4800` | 4,096 | to `7E:A000`; what it is used for is not worked out |
| `Parade002` | `F8:5800` | 8,192 | tiles, to VRAM `$4000` |
| `Parade003` | `F8:6000` | 26,624 | tile maps by the look of its words, to `7E:2000` |
| `Parade004` | `F8:7400` | 2,560 | to `7E:B000`, as `Parade001` |
| `Parade005` | `F8:7A00` | 1,280 | to `7E:BA00`, as `Parade001` |

## Who unpacks

`Packing_Call` (`C0:0000`) is the way in for the other banks: `jsl` with a number in `$40`. Its header lists the eight services; 2 unpacks the block at
an address, 3 the block with a number. 4 and 5 would let the SA-1 do the same, but no caller asks for them.

| | Main processor | SA-1 |
|---|---|---|
| address of the block, or number and first bank | `$20`-`$22` | `$3020`-`$3022` |
| where to | `$23`-`$25` | `$3023`-`$3025` |
| other cells | `$26`-`$2B` | `$3026`-`$302B` |
| asked by | `Packing_Call`; `C0:73DD`, `C0:73EB` directly | commands of `$3000`: `04` a number, to `40:4000`; `05` a number; `06` an address; `12` the metatiles of a map |

These cells have no names: other code uses them for other things between the calls.

- The SA-1 unpacks what belongs to a map; the main processor the backgrounds of the battles and all screens outside the maps.
- The registers of the SA-1 for bit streams (`$2258`-`$225B`, `$230C`) are not used: the ROM has no store to `$2258`, and the byte pairs of the others lie
  inside data or operands. The conversion of characters is used in one place, `C2:9DEA`, for a picture that the battle draws in `40:6800`; its data is not packed.
- **Records of ground.** `C9:CE5D` (SA-1, command `13`) makes 1,024 records of 12 bytes at `7F:8000` from 1,024 of 6 bytes at `FD:C000`; bit 7 of byte A of
  a graphics set takes the second set, at `FD:D800`. This spreads bit fields out and is no packing.
- The pictures in `F3` and `F4` that `C1:8CEC` puts together have a list of tile numbers, `$FF` for an empty tile. Their tiles are not packed.

## The tables

A table is a list of words. How many there are follows from the first one: the first block stands directly behind the table.

| Run | Tables | Blocks | A word is | Loaded by |
|---|---|---|---|---|
| `Tiles` | `CA:0000` ... `D4:0000` | 272 | an address in the bank | number, from bank `CA` |
| `BattleTilemap` | `D5:0000` | 61 | an address in the bank | number, from bank `D5`, to `7E:7000` |
| `MapTilemap` | `D6:0000` ... `DA:0000` | 309 | an address in the bank | number, from bank `D6` |
| `MapCells` | `DB:0000`, `DC:0000` | 120 | an address in the bank | number, from bank `DB` |
| `MapMetatiles` | `FB:0000`, `FC:0000`, `FD:0000` | 125 | an address in the bank | number, from bank `FB` |
| `TitleScreen` | `F7:0000` | 18 | an address in the bank | index, `C3:C1A5` |
| `MenuScreen` | `FE:0000` | 38 | an address in the bank | index, `C3:6D4E`, to bank `7E` |
| `Picture` | `DA:8000` | 16 | counted from the table; `ora #$8000` at `C3:D110` | index, `C3:D0FF` |
| `MineCart` | `F8:8000` | 15 | counted from the table; `ora #$8000` | index, `C3:B5E7` |
| `StarScreen` | `E1:C000` | 12 | counted from the table; `adc #$C000` at `C3:CD21` | index, `C3:CD0F` |
| `IntroScreen` | `FF:0248` | 3 | counted from the table; `adc` at `C0:7355`, `73F2`, `741D`, `7441` | index, `C0:735F`, `73EB`, `7427`, `744B` |

`Packing_UnpackNumber` takes the first word of a bank as the length of its table. A number behind the last block goes on in the next bank, so a run is
numbered through: `Tiles078` is the first block of `CB`. Hence what a changed game must keep: a table at the start of its bank, the first block directly
behind it, and the number of blocks in each bank. The other blocks may lie in any order.

`db/modules/packing/trace.txt` has a `ptrfield` line for each of the tables of addresses and a `ptrimm` line for each constant that is added to a word.
The tables at `DA:8000` and `F8:8000` cannot leave `8000`: their files are `fixed` in `db/modules.txt`.

### The records with numbers

| Record | Bytes | Number of |
|---|---|---|
| a map: `DD:0030` holds the address (`$0040`), 512 x 18 bytes | word 0, bits 0-8 | the graphics set |
| a graphics set: `DD:0032` (`$2440`), 156 x 15 bytes | 0-4 | `Tiles`, + `$48`; to VRAM `$3000`, `$4000`, `$4800`, `$5000`, `$5800` |
| | 5, 6 (bits 0-6) | `MapMetatiles`, + `$20` |
| | 7, 8 | `MapTilemap`, + `$40` |
| | 9 | `MapCells` |
| | A | bits 0-6 the colours, `E4:A000` + `$D4` x n; bit 7 the records of ground |
| | B, C | layer 3: `Tiles` (VRAM `$2000`), `MapMetatiles` |
| | D | bits 0-5 layer 3: `MapTilemap`; bits 6-7 its size |
| moving tiles: `DD:003C` (`$9AAF`), a table of words | byte 0 | low nibble `Tiles` + `$38`, high nibble + `$28`; to `7E:4000`, `7E:5000`; 15: none |
| background of a battle: `F9:001A` (`$B644`), 64 x 8 bytes | 0-4 | `Tiles`, + `$48` |
| | 6 | `BattleTilemap` |
| | 7 | the colours, `F4:D000` + `$B6` x n |

`$FF` in the bytes for tiles is no block. Four `BattleTilemap` have constants: `$37` and `$38` at `C1:4717`, `$39` at `C1:4C77`, `$3A` at `C1:4801`.

### What the screen blocks hold

`packed_list.py list` has the kind of each block, from where its loader sends it: VRAM of a tile set, VRAM of a tile map, colours. The others:

| Block | |
|---|---|
| `StarScreen008` + `010`, `MineCart000` + `003` | tiles with 16 colours; the second block has a byte for each tile, whose high nibble is added: tiles for mode 7 |
| `MineCart001` | metatiles, 4 bytes each |
| `MineCart004`, `005`, `009` | maps for mode 7 |
| `MineCart011` | loaded right behind `009` for the same scene |
| `MineCart014` | the track, to `7E:E000` |
| `Picture000`, `TitleScreen017` | objects for the kernel of the pages, to `40:3D00`: words of offsets first |
| `TitleScreen013` | a table of bytes |
| `IntroScreen000`, `002` | tiles and tile maps in one block |

`Picture000`-`007` is the picture behind the last star, `008`-`015` the two views of page 16. `TitleScreen` belongs to page 14, `StarScreen000`-`007` to 13,
`008`-`011` to 15, `MineCart` to 9 and 11, `MenuScreen` to the file list, the menus, the shops, the world map (pages 0, 2, 4, 5, 8) and 16. The number of
the page is in `$58`, their table at `C3:00BD`.

### Is the list complete?

- `packing_emu.py all`: the game's unpacker gives what `packing.py` gives, for 989 blocks on the main processor and 987 on the SA-1. The other two have more
  than the 32 KB of its RAM.
- `packing_emu.py maps`: the SA-1 unpacks 655 blocks for the maps, all of them among the 662 that the records name. Seven are named by maps that switch the
  layer off (`MapTilemap020`, `021`, `028`, `044`, `045`, `053`, `MapMetatiles017`). The loader does not come to its end for map 511, whose record is empty.
- `packing_emu.py play` with `inputs/power_on.inp` and `inputs/demo.inp`: every call of the unpacker, on either processor, has a block of the list.
- **80 blocks are named by no record and no loader** (`unnamed`); 32 of them are all zero.
- **Bank `C1` has six more blocks that nothing loads**: `C1:D004`, `D59C`, `D818`, `E004`, `E1BC`, `E342`, tiles and tile maps, behind old tables at `C1:D000` and
  `C1:E000`. No call names the bank, no operand leads there, and the 17 pages of bank `C3` read none of it in 2,500 frames each. They pack to the same bytes and stay
  bytes of the bank.
- `search` tries every byte 1 outside the blocks. Apart from those six, only pieces of samples and tables that mean something by chance are left.

## What the banks hold

`packed_list.py banks` has the ends of the packed parts. In brackets: code that names the place or was seen reading it; (S) is the SA-1.

| Bank | Not packed | Packed |
|---|---|---|
| `C0`-`C3` | code and its tables ([survey](../survey.md)). `C0:FBEC-FFFF` pieces of older builds. `C1:9564` 2,048 zeros, to clear VRAM; `C1:ED00`, `F200`, `FA00` data for VRAM in a battle (`C1:11F4`-`124D`), `C1:EF20` colours; `C3:F800` the same (`C2:6F40`) | six old blocks in `C1:D000-E66F` |
| `C4` | code and tables of the sound; from `5526` songs | |
| `C5`-`C8`, `C9:0000-3F29` | songs up to `C6:0938`, then samples ([sound.md](sound.md)) | |
| `C9` | from `4000` code | |
| `CA`-`D3` | | `Tiles` |
| `D4` | `6000-7FFA` samples; `8000` the objects of the maps, 512 words first (`C0:9870`) | `Tiles`, the last 11 |
| `D5` | | `BattleTilemap` |
| `D6`-`D9` | | `MapTilemap` |
| `DA` | | `MapTilemap`; from `8000` `Picture` |
| `DB` | | `MapCells` |
| `DC` | `8000-E9FF` samples; `EA00` (`C9:4BAE` (S)), `F600` kinds of cells (`C9:8003`, `C0:F6DA`), `F800` (`C9:C15C` (S)) | `MapCells`, the last 40 |
| `DD` | the records of the maps: addresses of eight tables from `0030` on (maps, graphics sets, ways out, `4905` (`C9:4B47`), `5EBD` and `8DB0` (`C9:4D0C`), moving tiles, `9CF1`); `A000-AB67` code; `B801` (`C0:8CDC`), `E000` records of 32 bytes (`C9:4C6D`) | |
| `DE`, `DF`, `E0` | event scripts, a table of words first (`C0:B94C`); `E0:E000` the floors of the maps (`C9:6DFA`) | |
| `E1` | up to `BADE` the scripts of the objects, 1,024 words first (`C0:8DA2`, `C0:CE44` (S)) | from `C000` `StarScreen` |
| `E2`-`E4` | texts of the field, a table of words first (`C0:57FD`) | |
| `E4` | from `9000`: `9000` words, where each packing word of the texts begins (`C0:60F8`), `9280`, `9300` and `9380` widths of letters, `9400` letters (`C3:6DC9`), `A000` colours of the maps, `$D4` bytes a set (`C0:2BF5`) | |
| `E5` | tables of the sprites: `0000` 4 bytes each, `1800` place of the tiles and of the colours, `2000` addresses of the poses (`C0:9BEE` (S)); `1000` and `2C00` pictures of the battle, with addresses in `F3` and `F4` (`C1:89F8`); from `3000` colours of the sprites, 30 bytes a set (`C0:87CF`), from `9000` poses | |
| `E6`, `E7` | poses (`C0:9C38`, `C2:76CA` (S)) and tiles of the sprites | |
| `E8`-`F2` | tiles of the sprites: the number in `E5:1800` gives bank `E8` and up (`C0:9C4A`); a routine in the RAM of the SA-1 copies them | |
| `F3`, `F4` | pictures of the battle, colours, lists of tiles, tiles (`C1:8CEC`, `C1:8E00` (S)); `F4:D000` colours of the backgrounds of the battle, `$B6` bytes a set (`C1:2214`) | |
| `F5` | scripts of the objects and effects of a battle, words first (`C2:0C51`) | |
| `F6` | poses of the sprites (`C0:9C38` (S)) | |
| `F7` | `A000` colours, 30 bytes a set (`C0:C1E9`, `C0:27CD`); `C000` letters (`C3:6815`, `C9:D178`); `D800` letters (`C3:686D`); `E000` 4,096 words, the places of the texts of the field (`C0:57FD`) | `TitleScreen` |
| `F8` | `5000-53FF` colours (`FF:ACC0`, `FF:A98F`), `5400` pictures out of tile numbers (`FF:ACC0`) | `Parade`; from `8000` `MineCart` |
| `F9` | tables of the battles, their addresses first; `B644` backgrounds, `C000` 26 bytes for each formation (`C2:9325`) | |
| `FA` | things, spells, members and shops, the addresses of the tables first; `6000` (`C2:26A9`) | |
| `FB`, `FC` | | `MapMetatiles` |
| `FD` | `C000`, `D800` records of ground (`C9:CE5D` (S)); `F000` tiles, `$700` bytes (`C1:527D`); `F700` (`C0:868B` (S)); `FF00`, `FF02`, `FF20` colours; `FF22-FF2D` addresses (`C0:5E2B`) | `MapMetatiles`, the last 34 |
| `FE` | tables of the menus and of the world map: `EF00` words that count from `F000`, `F700`, `F800`, `F820`, `F830`, `FD00`, `FD80` | `MenuScreen` |
| `FF` | up to `0247` colours of the logos and the title (`C9:E0F6`, `C9:E916`); `A000-BBFE` code of the parade, then tables; `F800` `$600` bytes for VRAM (`FF:A98F`) | `IntroScreen` |

Room and leftovers:

- Zeros follow the last block of every table, up to the end of the bank or to `D4:6000`, `DA:8000`, `DC:8000`, `F7:A000`, `FD:C000` and `FF:A000`. In `FE`
  something else follows.
- **`FE:E03B-EEFF` is not read**: the end of an older and longer version of the bank, a piece of code at `E140`, a table of words at `ED00`, and `$FF`. `C3:6D4E`
  takes only what the table names, all other operands with this bank are `EF00` or above, and with a watch on every byte the 17 pages read none of it, on either
  processor. The same watch does report the bytes of the blocks that the pages read.
- `C1:D000-E66F` and `C0:FBEC-FFFF` were watched in the same way.

## The files

`assets/packed/Tiles017.bin` has the unpacked bytes of `Packed_Tiles017`. Blocks that another codec hands over through the hook `packed_blocks`
([README.md](README.md)) have no file here. An unchanged block keeps the bytes of the ROM.

## Changed blocks in a build

A changed block is packed like the original. When a bank runs out of room, blocks of its table are packed as short as possible, the changed ones first,
until all fit; when they do not, the build stops and says how many bytes are missing. The linker moves the blocks behind a longer one, and the words of the
table follow. The six blocks of the parade are never packed shorter: the zeros in bank `F8` are their room.
A block may unpack to more bytes than before, up to 65,535. The build says so, but it cannot know whether the game has room for them in its memory.

`packedtest.py run` puts 1,500 bytes of noise into five blocks, one of them in the nearly full bank `CE`, makes one 64 bytes longer and changes a byte in
two. Every block of the new ROM must unpack to its file, read through its table; then the game is played twice, and what it unpacks must be right as well. Five
of the eight changed blocks come up in these runs. `Tiles145`, `StarScreen001` and `Parade001` do not: they are proved in the ROM only.

`packedtest.py moved` puts the blocks into another order (`--shift shuffle`). The demo then unpacks 141 blocks with 53 and 158 calls, as in the original.
