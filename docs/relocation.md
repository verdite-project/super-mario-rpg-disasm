# Moved ROMs: what they prove, and what stays in its place

A build in which code and data lie at other addresses plays like the original only when every address in the source is a name. How the tools work: `toolkit/docs/relocation.md`. This page
says what is special in this game. The jobs: [emulator-runs.md](emulator-runs.md).

```
python tools/build.py --build-dir build/x --moved                                     two moved ROMs, checked without an emulator
python tools/game/tablecheck.py --rom build/x-pad/smrpg.sfc                           every pointer of every table, followed
make sample                                                                           59 jobs on two moved ROMs, a few minutes
make proof                                                                            258 jobs that run all code any job runs, 20 minutes
```

## The layouts

| `--shift` | bytes moved | keeps the clocks | moves nothing in |
| --- | --- | --- | --- |
| `pad=16,data=16` | 2,444,780 | yes | **C1** (no room for padding), C4, C5-C8, DE, DF, E2, E3, E8-F2 |
| `shuffle=1,keep=2` | 1,643,964 | yes | C5-C8, DE-E3, E6-F6 |
| `shuffle=1` | 1,829,613 | no | the same |
| `rotate` | 694,522 | no | C4-DC, DE-E3, E6-F3, F5-F7, FB-FE |

`pad` and `shuffle=1,keep=2` are the pair to use. Together they move 266,550 of the 266,879 bytes of code. `pad` alone moves most of C3, the tables of the sprites and the scripts of the fighters;
`shuffle` alone moves C1 and C4; the rest of the code moves in both, by other distances. Left are the vectors, 3 bytes at `C4:0000`, and 310 bytes around `C1:7CE0-800E`: a shuffle leaves the block that lies
over the middle of a bank in its place. `rotate=16,areas=BANK_C1` moves these too.

Why the clocks matter: the SA-1 needs one more for a jump to `8000-FFFF` and for a taken branch to an odd address there. With code at an odd distance a frame comes sooner or later here and there. A
random number is drawn in every frame, so from then on a blow does other damage and an object takes another way, and the picture says nothing about addresses any more. With an even distance inside the same half of
a bank these clocks stay, and the picture of every job has to be the same. What may differ in other channels, and why: [emulator-runs.md](emulator-runs.md#moved-roms).

For the other two layouts there is `tools/emu/samecommands.py` ([emulator-runs.md](emulator-runs.md#moved-roms)). `rotate` proves little here: it moves about a quarter of what the two others move together.

What an even distance cannot show: code that depends on bit 0 of an address. `tools/build.py --moved` builds `rotate` too, and its check without an emulator has no fault there.

## What no layout moves

| place | why | what moves it |
| --- | --- | --- |
| `C0:7F90-7FFF` | the header and the vectors | nothing can |
| `C4:2747-C9:3FFF` | effects, songs and samples lie one behind the other over the edges of the banks | the codec `sound`: it lays out all songs and samples anew and writes the tables of addresses in C4 |
| the last byte of E5, E6, E7 and F6 | a sprite can be given the pose `$FFFF`, and the byte there has to be 0, the end of a pose ([sprites.md](formats/sprites.md)) | nothing has to |
| `DA:8000`, `F8:8000` | two loaders set bit 15 of the address (`ora #$8000`), so the table must begin at `8000` | the codec `packed` puts the blocks behind the table where they fit |
| the start of each bank from CA to DC and of FB, FC, FD and FE | the table of the packed blocks of a bank stands at its start, the first block right behind it ([packing.md](formats/packing.md)) | the codec `packed`, all but the table |
| `DE`, `DF`, `E0:0000-DFFF`, `E1:0000-BFFF` | scripts. The table of a bank is read as `$0000,x`, the banks are nearly full, and the addresses inside the scripts are known to the codec alone | the codec `script`: a longer script moves all behind it, and every address follows |
| `E2`, `E3`, `E4:0000-927F` | texts. The table of the blocks is read from the start of the bank | the codec `text`, in the same way |
| `E8`-`F2` | pictures of the sprites. The word at `E5:1800` holds the bank in four bits and the address in twelve | the codec `sprites` places the pictures and writes the word |

So these files can be edited like all others: `python tools/build.py --build-dir build/x --mod --assets DIR` builds them longer or shorter, as long as the bank has room. What cannot be done is to give such a bank
another number, or to put something in front of its table. A script or a text cannot go to another bank.

The proof for them is another one: each codec has a self-test with longer content (`selftest.py longer`, `playedit.py`, for the sound `selftest.py play`), which reads back everything that was not edited.

What would set them free:

- **`DA:8000` and `F8:8000`:** a changed game can write `clc` and `adc` with the address of the table in place of `ora #$8000`, at `C3:CECA` and `C3:D110` for DA and at `C3:B5F8` for F8, as the loaders of the other
  tables do. Then the two files need no `fixed`. The original cannot: its bytes are the `ora`.
- **Pictures:** the build knows addresses of 16 and 24 bits, not one of bank and address in a single word. With such a kind of field, and an alignment of 16 for each set, they would move like the rest.
- **Scripts and texts:** `hooks.py` of the codec would have to name every address inside (`pointer_fields`), and the readers use a name in place of `$0000`.
- **Sound:** a label for every song and every sample, and blocks that may lie over the edge of a bank.

## How a wrong address shows

An address that the database takes for a number stays what it was when its target moves. Each way to look finds another kind:

| way | finds | does not find |
| --- | --- | --- |
| `tools/build.py --moved` | a known address that does not lead where it should | an address nobody has marked |
| `tools/game/tablecheck.py` | an entry of a table of data that leads to other bytes | an address in code |
| `make proof` | code that ran and gave another picture or sound; also what DMA sends | code that no job runs (14 %), an address whose wrong target holds the same bytes |
| `tools/emu/samereads.py` | an instruction that reads another place, also when the picture is the same | what DMA reads |

The usual form in this game is a constant that is added to a number: `asl a` some times, then `adc #$5000`, with the bank in another place of the program. `ptrimm` in `db/modules/*/trace.txt` marks it.

`samereads.py` was run over the 210 jobs of `proof.txt` with up to 1,500 frames on `pad`: 1,553 instructions read 10,658,892 places of the ROM, and three things differ. None is a wrong address:

- `C3:79BB` (`Name_Get`) always copies 14 letters. Behind the last name of a table with shorter names it takes what comes next.
- `C0:429B` in `event_C91`: the event names an object that is not there. Its number, `$F0`, gives `00:BA00`, which is ROM; the address is the same number in both ROMs.
- `long_A66`, as it was then: started on a map without its object, it sent an object to a script that is not there. It plays on the right map now.

On `even`, over 48 jobs of `sample.txt`, one thing differs: `C1:5BC8` (`MessageBox_CopyLists`) copies 207 bytes as words, so it takes one byte of what comes next, which nothing uses.

As a test of the tool itself, the address of the names of the things (`C3:79EA`) was set back to the old one in the moved ROM: it was named at once, `C3:799A`. The colours of `C0:56D5` go out by DMA, and there only the picture tells.

`audit.py` lists more than 300 places as "addresses with no origin", "words in data used as addresses" or "reads that reach another byte". They are addresses made of a number and a table (the scripts DE-E1, the texts E2-E4, the
poses in E5-E7 and F6, the packed blocks). Nearly all of these instructions ran in the jobs above and read the same places. What it lists as "sent to the PPU" are the bytes left over in hidden sprites.