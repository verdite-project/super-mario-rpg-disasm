# Formats of the game's data

Each kind of data has a **codec**: a directory in `tools/formats/` that turns it into files a person can edit, and turns these files back into the
bytes of the ROM. The build uses the files; without a change it gives the original.

| Codec | Files in `assets/` | Page |
|---|---|---|
| `battle` | monsters, formations, attacks, spells, things, members, texts of the battle | [battle-data.md](battle-data.md) |
| `map` | maps for Tiled, ground, tiles, colours, ways out, objects | [map.md](map.md), [graphics.md](graphics.md) |
| `menu` | texts, windows, world map, colours, tiles and tile maps of pages and scenes | [menu.md](menu.md) |
| `monster` | scripts of the monsters | [monster-scripts.md](monster-scripts.md) |
| `battle_script` | scripts of the objects of a battle, of its events and of the parade | [battle-scripts.md](battle-scripts.md) |
| `packed` | the packed blocks that no other codec has, unpacked | [packing.md](packing.md) |
| `script` | events and the scripts of objects | [../script.md](../script.md), [script-commands.md](script-commands.md) |
| `sound` | songs, effects, samples | [sound.md](sound.md) |
| `sprites` | persons, things, monsters, effects of the battle: pictures, colours, poses; figures of the maps | [sprites.md](sprites.md) |
| `text` | texts of the field, letters | [text.md](text.md) |

What each bank of the ROM holds: [packing.md](packing.md#what-the-banks-hold).

```
python tools/formats/<codec>/cli.py extract     ROM -> assets/<codec>/
python tools/formats/<codec>/cli.py build       assets/<codec>/ -> build/<codec>/assets/<codec>/*.bin
python tools/formats/<codec>/cli.py verify      both, in a fresh directory, and the comparison with the ROM
python tools/build.py --build-dir build/x --strict-assets             the ROM from the files alone; an error if one is missing
python tools/build.py --build-dir build/x --mod --assets DIR          the ROM from changed files
```

For changes copy `assets/` with its hidden files (`cp -r assets DIR`): they record what was extracted, and by that the build knows what was edited.
Do not put the copy at `<build-dir>/assets`, where the built files go.

## A new codec

`tools/formats/plugin.py` finds every directory in `tools/formats/` that has a `cli.py`; there is no list to change.

| File | |
|---|---|
| `tools/formats/<codec>/cli.py` | `extract` and `build` as above, with `--assets` and `--build-dir` |
| `tools/formats/<codec>/hooks.py` | optional: any of the functions below |
| `db/assets/<codec>.txt` | the ranges of the ROM it covers, each with the file that is built for it |

| In `hooks.py` | |
|---|---|
| `packed_blocks(top)` | packed blocks that this codec has as files of its own: `{name: unpacked bytes}`, the name as in `packed_list.py list` without `Packed_`: `Tiles017`. `top` is the directory above that of the codec and may be a tree without its files; then those of the ROM |
| `edited_fields(address, data, tree)` | the addresses inside a range whose files were changed |
| `whole` | `True`: each range is one object |

- The default of `--assets` must follow the environment variable `SMRPG_ASSETS`, the directory above that of the codec. `build.py --assets` and `--mod`
  set it; a codec that ignores it builds from the unchanged files.
- Modules of a codec need names that no other codec has: the hooks of all codecs are loaded into one process.
- A codec for what is **inside** packed blocks (tiles, tile maps, colours) returns them from `packed_blocks`. `packed` then writes no files for these
  names, takes the bytes from the hook, packs them and finds the room. Such a codec needs ranges in `db/assets/` only for data that is not packed.
- A codec may also have whole blocks as ranges of its own: `packed` leaves out every block whose address stands in another manifest in `db/assets/`. That
  works for the blocks of the tables at the start of a bank; those of the tables in the middle of one are a single range.
- After a new codec, build an edited tree as well, not only the original one; `tools/formats/packed/packedtest.py` is an example.
