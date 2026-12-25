# Moved ROMs: what they prove, and what stays in its place

A build in which code and data lie at other addresses plays like the original only when every address in the source is a name. How the tools work: `toolkit/docs/relocation.md`. This page
says what is special in this game. The jobs: [emulator-runs.md](emulator-runs.md).

```
python tools/build.py --build-dir build/x --moved                                     two moved ROMs, checked without an emulator
python tools/game/tablecheck.py --rom build/x-pad/smrpg.sfc                           every pointer of every table, followed
make sample                                                                           60 jobs on two moved ROMs, a few minutes
python tools/emu/movedcheck.py build/x --list tools/emu/joblists/proof.txt --layout pad=pad=16,data=16 --layout even=shuffle=1,keep=2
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
a bank the clocks stay, and every channel of a job has to be the same, the sound too.

For the other two layouts `tools/emu/samecommands.py` compares, one script at a time, the commands that battles, events and objects read, and the state at the end; `--steady` holds the random number still in both
ROMs. With it all jobs of the sample that have another picture on `shuffle=1` or `rotate` end in the same state, and their scripts read the same commands. In one, `revive`, an object of the battle gets another
place in the table of objects.

## What no layout moves

| place | why | what moves it |
| --- | --- | --- |
| `C0:7F90-7FFF` | the header and the vectors | nothing can |
| `C4:2747-C9:3FFF` | effects, songs and samples lie one behind the other over the edges of the banks | the codec `sound`: it lays out all songs and samples anew and writes the tables of addresses in C4 |
| `DA:8000`, `F8:8000` | two loaders set bit 15 of the address (`ora #$8000`), so the table must begin at `8000` | the codec `packed` puts the blocks behind the table where they fit |
| the start of each bank from CA to DC and of FB, FC, FD and FE | the table of the packed blocks of a bank stands at its start, the first block right behind it ([packing.md](formats/packing.md)) | the codec `packed`, all but the table |
| `DE`, `DF`, `E0:0000-DFFF`, `E1:0000-BFFF` | scripts. The table of a bank is read as `$0000,x`, the banks are nearly full, and the addresses inside the scripts are known to the codec alone | the codec `script`: a longer script moves all behind it, and every address follows |
| `E2`, `E3`, `E4:0000-927F` | texts. The table of the blocks is read from the start of the bank | the codec `text`, in the same way |
| `E8`-`F2` | pictures of the sprites. The word at `E5:1800` holds the bank in four bits and the address in twelve | the codec `sprites` places the pictures and writes the word |

So these files can be edited like all others: `python tools/build.py --build-dir build/x --mod --assets DIR` builds them longer or shorter, as long as the bank has room. What cannot be done is to give such a bank
another number, or to put something in front of its table. A script or a text cannot go to another bank.

The proof for them is another one: each codec has a self-test with longer content (`selftest.py longer`, `playedit.py`, for the sound `selftest.py play`), which reads back everything that was not edited.

What would set them free:

- **Pictures:** the build knows addresses of 16 and 24 bits, not one of bank and address in a single word. With such a kind of field, and an alignment of 16 for each set, they would move like the rest.
- **Scripts and texts:** `hooks.py` of the codec would have to name every address inside (`pointer_fields`), and the readers use a name in place of `$0000`.
- **Sound:** a label for every song and every sample, and blocks that may lie over the edge of a bank.
