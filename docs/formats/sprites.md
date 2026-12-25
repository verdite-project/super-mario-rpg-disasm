# Sprites

Codec: `tools/formats/sprites/`. Numbers in this document come from `python tools/formats/sprites/cli.py stats`, unless another command stands beside them.
How a map uses the sprites: [../actors.md](../actors.md). Code that reads them: `C0:87A1-B88B` for the maps (module `actor`), `BattleSprite_Create` (`C2:70F2`), `BattleSprite_SetPicture` (`C2:7301`) and `LayerPicture_ReadRecord` (`C1:89F8`) for the battle, `C3:0B77` on for the pages.

## Where it lies

| ROM | What | File in `assets/sprites/` |
|---|---|---|
| `E5:0000` | 1,024 sprites, 4 bytes: pictures, colours, poses | `sprites.txt` |
| `E5:1000` | 128 effects of a battle, 4 bytes | `battle-effects.txt` |
| `E5:1800` | 338 sets of pictures, 4 bytes: address, address of the colours; room for 512 | `pictures.txt` |
| `E5:2000` | 444 sets of poses, 3 bytes: address; room for 1,024 | (calculated) |
| `E5:2C00` | 64 sets of an effect, 3 bytes: address; room for 256 | (calculated) |
| `E5:3000-8A1D` | 769 rows of 15 colours | `colours.txt` |
| `E5:9000-FCEC`, E6, E7, F6 | sets of poses | `poses/NNN.txt` |
| E8 to F2 | tiles, 32 bytes each, not packed | `pictures/NNN.png` |
| F3, `F4:0000-C943` | effects of a battle: tiles, colours, maps and sequence together | `effects/NN.png`, `NN.txt` |
| `DD:B000` | 80 things that are made while a map runs, 5 bytes | `made-objects.txt` |
| `DD:B800` | 512 figures: how the persons and things of the maps look, 7 bytes | `figures.txt` |
| `DD:DE00` | 120 settings of the video memory for a map, 4 bytes; room for 128 | `picture-settings.txt` |

Behind each of them is room up to the next: zeros, in bank `DD` `$FF`. `F4:D000` on are colours of the backgrounds of a battle and belong to no sprite.
The last byte of the banks of poses (`E5:FFFF`, `E6:FFFF`, `E7:FFFF`, `F6:FFFF`) has to stay 0, and the codec leaves it free: in a battle a sprite that gets another number has the address `$FFFF` for its
pose until the next step, and `BattleSa1_ReadPiece` reads the end of a pose there.

## A sprite

`sprite $040: pictures 291 colours 0 poses 303   # mushroom_man_red`

| Bits | |
|---|---|
| 0-8 | set of pictures |
| 9-11 | row of colours, counted from the first one of the set of pictures |
| 12-15 | 0, 8 or 12; no code reads them. The file keeps them as `bits` |
| 16-31 | set of poses |

Several sprites share pictures or poses. 594 of the 1,024 records are different; most of the others are one and the same stand-in, a red cross. The words behind `#` are ours
(`tools/formats/sprites/names.txt`); the codec does not read them.

**Address of the pictures.** The word at `E5:1800` has the bank in its bits 0-3 (E8 and more) and the address in bits 4-15, so a set begins at a multiple of 16. That is why the
banks E8 to F2 do not move with a `--shift`: the codec places the pictures and writes the word. `python tools/emu/audit.py` lists these words as addresses that the database holds
as numbers; that is right and needs nothing. The same goes for words in the set at `F6:0000`: the words in a set of poses count from its start, which here is 0.

## Poses

```
# poses 303: sprites $040
blocks 8

sequence 0: 0*8 1*8 0*8 2*8
sequence 1: 3*8 4*8 3*8 5*8
sequence 2: none

mould 0: grid 3x4
    ...
mould 6: parts
    at   -8 -16 : 1 2 3 4 flip-x
    copy 8 -16 : 2 from part 0 of mould 4
```

(An example of the form, not the bytes of the game.)

- `blocks`: the room in video memory for the battle, 8, 16, 24 or 32 squares of 2 x 2 tiles; no other number.
- `sequence N`: steps `mould*frames`, over and over. A step has 1 to 255 frames. In the field a frame counts 4 at normal speed (`+21`, `+41` of the object). `none`: no address in
  the table. `no steps`: the end follows at once. `as K`: the same address as sequence K.
- Which numbers the field starts for a direction: [../actors.md](../actors.md#which-picture).
- `mould N: grid WxH` with 3 or 4 tiles each way, row by row; `.` is an empty tile, the others count from 1 = the first tile of the pictures. `down`, `up` shift it by a pixel.
  The foot of the object is in the middle, 4 pixels above the lower edge.
- `mould N: parts`: squares of 2 x 2 tiles anywhere, `at x y`, from the foot. A tile that the bytes do not name is `.`; a named empty one is 0. `flip-x`, `flip-y`.
- `copy x y : n from part p of mould m`: n parts of an earlier mould once more, moved.
- `mould N: none`: no picture. `as K`: the same address as mould K.

19 sequences name a mould that the set does not have. The game then draws the bytes behind the table. `python tools/game/objectcheck.py pictures` meets one of them, on map `09B`.

Not read by any code: byte `+A` of the head (always 2), bits 2 and 3 of a `copy`. The codec keeps them.

## Effects of a battle

`effect $NN: pictures 5 colours 1 centre 128 80` chooses a set, a palette of the picture and the middle. In `effects/NN.txt`: `depth` 2 or 4 bits for a pixel, `size` of the maps
in squares, colours, which tile each cell takes, one sequence, and the maps. The runs of equal cells are packed again by the build. `+A` and `+B` of the head are not read.

A fault of the original: in 54 of the 64 sets the list `tiles-of` names tiles that the set does not have. The game copies the bytes behind its tiles to the video memory. Sets 36 and 38 lie at the end
of `F3`, so there it reads on in `F4` (set 36: `F4:15B0` and `F4:16D0`). No map of a sequence takes one of these tiles, so nothing of it is seen, and after an edit other bytes may stand there.

## Changing something

1. `cp -r assets build/my-assets`, edit, `python tools/build.py --build-dir build/my --mod --assets build/my-assets`.
2. A picture: any program that keeps the 16 colours of a PNG with a palette. Colour 0 is transparent. The palette in the PNG is for looking at; the game takes `colours.txt`.
3. More tiles: make the PNG higher and give the new number in `pictures.txt`. Rows of 16 tiles; the last row may be partly unused.
4. `python tools/formats/sprites/cli.py show '$040' --build-dir build/sprites` draws all moulds of a sprite.
5. A new sprite: take a number that has the stand-in, add sets at the end of `pictures.txt` and `poses/`.

The build places pictures and poses into the banks by itself. What is left: 3,045 bytes for pictures in pieces of up to 1,184, 5,887 for poses (3,729), 1,843 for effects (1,724),
1,515 for colours. When something does not fit, the build says which set, how many bytes it needs and what the largest piece is, and stops.

## What is not used

- Pictures 71, 131, 280 and poses 48, 64, 111, 198, 281, 370: no sprite has them.
- 296 tiles in 65 sets: no mould of a sprite with these pictures names them.
- 279 rows of colours: no set begins at them or runs over them. Scripts can ask for further rows (`row_add`), so this does not prove that nothing shows them.

## Proof

| Command | Says |
|---|---|
| `python tools/formats/sprites/cli.py verify` | all 26 ranges back byte for byte, 1,095,519 bytes |
| `python tools/formats/sprites/selftest.py errors` | 46 wrong edits are refused with a message that names file and line |
| `python tools/formats/sprites/selftest.py longer` | larger pictures, poses, colours, effects are read again as they were written, all others as before |
| `python tools/game/objectcheck.py run --maps 90`, then `pictures` | the moulds put together from the tables against the sprites, video memory and colours of the running game |
