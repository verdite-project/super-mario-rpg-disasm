# Super Mario RPG (USA) disassembly

A disassembly of *Super Mario RPG: Legend of the Seven Stars* (SNES, USA) that builds back into the original ROM, byte for byte. The ROM is not here and cannot be made from what
is here: you need your own copy, SHA-1 `a4f7539054c359fe3f360b0e6b72e394439fe9df`, as `baserom.sfc` in this directory.

The cartridge holds an SA-1, a second 65816 that runs code from the same ROM beside the main processor.

```
git clone --recursive https://github.com/verdite-project/super-mario-rpg-disasm
cd super-mario-rpg-disasm
cp /path/to/your/rom.sfc baserom.sfc
python tools/setup.py                          # once: the pinned assembler and linker
python tools/build.py --build-dir build/x      # must print MATCH
make check                                     # everything that has to stay true
```

Needs Python 3.11 or newer with the package `numpy` (for the tests in `make check` and for the emulator), `make`, and a C compiler (gcc, clang) for `setup.py`. The runs in the emulator
(`make sample`) need Windows, the .NET 8 desktop runtime and, once, `python tools/emu/setup.py`; [docs/emulator-runs.md](docs/emulator-runs.md) says more.

## How it is made

| Place | Holds |
|---|---|
| `db/` | everything known about the game, as text: module map, names, comments, types |
| `build/` | generated source (`build/x/src`) and ROMs; never committed |
| `assets/` | the decoded data; never committed |
| `docs/` | how the game works; [docs/survey.md](docs/survey.md) says what lies where and is the place to begin |
| `inputs/` | buttons for runs in the emulator |
| `tools/` | the commands, and what is made for this game alone |
| `toolkit/` | the toolkit [snesdis](https://github.com/verdite-project/snesdis), a git submodule at a fixed commit; not edited here (`python tools/kit.py verify`) |

The source is generated from the ROM and `db/`: change `db/`, not the output. `python tools/show.py <address or name>` shows a routine with its
callers, or every use of a RAM address.

## Where it stands

| | | Printed by |
|---|---|---|
| ROM | byte-identical | `python tools/build.py --build-dir build/x` |
| Code found | 266,879 bytes for both processors, 4,264 of them never used; every jump has its targets, and nothing else looks like code | `python tools/dis/trace.py`, `python tools/dis/dispatch.py --untraced` |
| Names | every routine is named; places inside of routines have automatic names | `python tools/lint.py` |
| Files to edit | 512 maps for the editor Tiled, 5,120 scripts and 4,096 texts of the field, the sprites, 256 scripts of monsters, the tables of the battle, the scripts of its moves and events, menus and scenes, sound, and 957 packed blocks as unpacked files ([docs/formats](docs/formats/README.md)) | `python tools/check.py` |
| Played in the emulator | 1,900 jobs run 86 % of the code ([docs/emulator-runs.md](docs/emulator-runs.md)); moved ROMs play all of `make sample`: 57 and 59 of 60 jobs are identical in picture and sound on its two layouts. One battle differs by a fault of the original ([docs/battle.md](docs/battle.md)), two jobs in registers of the picture only; for these the command ends with `NOT OK` | `make sample` |
