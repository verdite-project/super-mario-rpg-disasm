# Sound

The console has a second small processor with 64 KB of memory of its own, the sound CPU (SPC700). It plays the songs and effects;
the game only sends it data and commands through four one-byte ports.

Numbers in this document come from `python tools/formats/sound/cli.py stats`, those about callers from
`python tools/formats/sound/cli.py uses`, unless another command stands beside them. Code of the main CPU: module `sound`
(`db/modules/sound/`). Program of the sound CPU: `assets/sound/program/*.s`, made from the ROM with the names of
`tools/formats/sound/driver.map`.

## Where it lies

| ROM | What | File in `assets/sound/` |
|---|---|---|
| C4:0000-0D0C | player: commands and tasks of the main CPU | (code) |
| C4:0921, C4:092A | addresses of the sets of effects and of their priorities | (calculated) |
| C4:0D0D-2332 | word with the length, program of the sound CPU | `program/*.s` |
| C4:2333-2746 | samples: address, loop offset, envelope, tuning | `samples/NNN.blocks` |
| C4:2747, C4:2748 | number of songs, addresses of the songs | (calculated) |
| C4:2826, C4:3E26 | effects of the field and the menus, effects of the battles | `effects_field.txt`, `effects_battle.txt` |
| C4:5426, C4:54A6 | their priorities | the same |
| C4:5526-C6:0938 | songs 1-73 | `songs/NN.txt` |
| C6:0939-C9:3F29, D4:6000-7FFA, DC:8000-E9FF | samples | `samples/NNN.wav`, `NNN.blocks` |
| C9:3F2A-3FFF, D4:7FFB-7FFF | zeros | (room) |

Songs and samples lie one behind the other, also over bank edges. The calls of field, battle and menus are in C0:F2B1-F5BF,
C2:9EA5-9FC9 and C3:7ABE-7B4B.

Entry 0 of three tables is no address of an object: song 0 is `C1:8010`, set 0 `$306000`, its priorities `$307F80`. They stay
as numbers. The player refuses song 0 except in command `$08`; the game gives that one only 8 and `fieldSong`.

**Unread:** 1,243 bytes behind the last track of the field effects (lines `left_over`; `stats` follows all tracks from their
addresses and counts the rest) and 46 zeros in the set of the battles. The end of bank C0 from C0:FBEE on holds a remainder of
an earlier version of this bank (first the 620 bytes of C0:F960-FBCB once more, then a table with other addresses and older
routines like those of `FieldSound`, up to C0:FF8B); no traced code enters it.

## Which processor

The main processor runs everything: the ports $2140-$2143 are its own. `python tools/formats/sound/portlog.py baserom.sfc
inputs/power_on.inp --count --frames 4000` counts 126,309 writes to them, all by the main processor in bank C4.
The SA-1 asks by a message: `sub_C0F5C0` (C0:F5C0) waits until I-RAM $317F is 0 (no command is running), writes the kind of
request to $3050 and its values to $3051, $3052, and interrupts the main processor, which runs `FieldSound_ServeSa1`. Effects are the only sound it can ask for.

| Kind in $3050 | What |
|---|---|
| 0, 1 | effect $3051 on the voices 6 and 7: in the middle, or with the pan in $3052 |
| 2 | fade of the effects |
| 3 | command `$16`, which does not exist |
| 4, 5 | as 0 and 1, on the voices 4 and 5 |
| 6 and more | stops the effects; the scripts send 6 |

## Commands of the player

`Sound_Command` (C4:0000) takes a number in 7E:1D00 and values in 7E:1D01-1D03. Names: `db/modules/sound/consts.txt`; what each
does stands in the header of its routine. `Sound_Task` (C4:0004) does one piece of the tasks that wait, `Sound_Boot`
(C4:0008) sends the program after power-on.

| Command | Values | What |
|---|---|---|
| `$00`, `$01` | effect, pan | plays it on voices 6 and 7, or 4 and 5; pan 0 left, `$80` middle, `$FF` right |
| `$04`, `$05` | song, volume; or song, time, volumes | loads and starts a song, at once or with a fade |
| `$06`, `$07`, `$0E` | as `$04`, `$05`; time, volumes | puts the song aside and plays another; brings the first one back |
| `$08` | song, volume, not 0: without its instruments | loads and starts a song in small pieces (tasks), while the game goes on |
| `$0A`, `$0C`, `$0D` | | stops the effects; stops the song; goes on with it |
| `$11`, `$12`, `$13`, `$15` | time, goal | fades tempo, volume of the effects, volume of the song, pitch |
| `$1D`, `$1E`, `$1F` | | song faster (unused), slower, normal |
| `$20`, `$21` | ; volume | stops all; song from its start |
| `$22`, `$23` | rounds; | when loops with `loop_until` end; reads cue, tempo and rounds of the song |
| `$24`, `$2C` | 1; bits | mono; turned phases |
| `$25`, `$26` | mask, bits; limit | how the priorities of the effects are changed, and which are too low |
| `$27`, `$28`, `$2A` | volume; voices, 1; echo | main volume; voices the song must not use; echo |
| `$2D`, `$2E` | set, 1: as tasks | loads a set of effects, unless it is there; also then |
| `$10`, `$14` | | nothing |
| `$80`-`$90` | | steps of the others, and reading of the state |

Fade times are in 1/250 s for each step. A byte of two volumes has the start in the low and the goal in the high nibble, n * 8 + 7.

An effect whose priority is below `priorityLimit`, or below that of the effect on its voices, is not played.

## Protocol with the sound CPU

The main CPU puts values into ports 1 to 3 and a number into port 0. The sound CPU does it and shows the number in port 0; if the
command needs more, each next value of port 0 brings three more bytes. At the end it shows `$FF` until port 0 is 0, then 0. While
no command runs, port 1 shows the serial of the last effect, port 2 the active tracks of the song, port 3 its cue. Commands
`$01`-`$33` are the table at sound memory `$16D9`; the comments of `program/host.s` say what each takes.

## Sound memory

| Address | What |
|---|---|
| 0000-01FF | variables, stack |
| 0200-1823 | program, then variables |
| 2000-2FFF | song; one that is longer lies over effects |
| 3000-45FF | set of effects |
| 4600-47FF | directory of the samples and what belongs to it, 32 slots |
| 4800-51D7 | samples 0-9, always there |
| 51D8- | samples of the song |
| -FFFF | echo buffer, 2 KB for each step of the delay |

Song 72 is the only one longer than its place (8,925 bytes): the lower effects cannot be played with it. The samples of song 68
need most: up to `$DDA9`. `python tools/formats/sound/portlog.py baserom.sfc inputs/power_on.inp --memory 1480` compares the
program in the memory of the running game with the ROM: 5,646 of 5,668 bytes are the same, 22 are parts of instructions that the
program writes itself.

## Songs

73 songs with 502 tracks. In the ROM: delay, feedback and volume of the echo; pairs of instrument and volume up to a byte from
`$80` on; a word with the length; then what goes to `$2000`: the kit (records of five bytes: which of the 12 notes, instrument,
note, volume, pan) up to such a byte, eight track addresses (0: none), the tracks. The text has the same parts in the same order.

A track starts with volume 100, octave 6, instrument 4, gate 15. A tick is `tempo`/8000 s, so a larger `tempo` is slower.

### Events

A byte below `$C4` is 14 * length + note. Notes 0-11 are c to b, 12 is a rest `r`, 13 a tie `^` that lets the last note sound
on. Lengths 0-12 are 192, 144, 96, 72, 48, 36, 32, 24, 16, 12, 8, 6 and 3 ticks; with 13 a byte with the ticks follows. The
codec writes the short form where there is one, and `c:48!` where the ROM has the long form.

| Number | Word | What |
|---|---|---|
| `$C4`, `$C5`, `$C6` | `>` `<` `octave=n` | octave up, down, set |
| `$C7` | `slur` | the next note goes on without a new start |
| `$C8`, `$DF`, `$C9`, `$CA` | `noise=n` `noise_add=n` `noise_on` `noise_off` | noise in place of the sample, its clock |
| `$CB`, `$CC` | `modulation_on` `modulation_off` | the pitch follows the voice before; in effects on the second voice only |
| `$CD`, `$CE` | `go_track0=n` `go_track1=n` | goes on with a track of effect n |
| `$CF` | `tuning=n` | n/16 semitones up, in place of `transpose` |
| `$D0` | `end` | goes to the loop point, or ends |
| `$D1`, `$F2` | `tempo=n` `tempo_add=n` | |
| `$D2`, `$D3` | `cue=n` `cue_add=n` | number the main CPU can read, for scripts that wait for a place in the song |
| `$D4`, `$D5`, `$D6` | `loop=n` `loop_end` `loop_leave` | n rounds (0: 256), three inside each other; `loop_leave` leaves in the last round |
| `$FE` | `loop_until` | end of a loop that goes on until the main CPU has given its number of rounds; no track has it |
| `$D7` | `loop_point` | here the track goes on after its end |
| `$D9`-`$DC`, `$D8` | `attack` `decay` `sustain_level` `sustain_rate`, `envelope_reset` | parts of the envelope; that of the instrument again |
| `$DD`, `$E0` | `gate=n` `release=n` | sounding part of a note in sixteenths; rate at its end |
| `$DE` | `instrument=n` | number of the sample |
| `$E2`, `$E3`, `$E4` | `volume=n` `volume_add=n` `volume_fade=t,n` | |
| `$E5`, `$E6`, `$F6` | `slide=t,n` `slide_endless` `auto_slide=n` | n semitones in t ticks; without an end; from each note to the next |
| `$E7`, `$E8`, `$E9` | `pan=n` `pan_fade=t,n` `auto_pan=t,n` | 0 left, 128 middle, 255 right |
| `$EC`, `$ED` | `transpose=n` `transpose_add=n` | n/4 semitones |
| `$EE`, `$EF` | `kit_on` `kit_off` | the notes are those of the kit |
| `$F0`, `$F1`, `$F3` | `vibrato=t,n` `vibrato_delay=t,n,w` `vibrato_off` | |
| `$F4`, `$F5`, `$F7` | `tremolo=t,n` `tremolo_delay=t,n,w` `tremolo_off` | |
| `$F8`, `$F9` | `legato_on` `legato_off` | |
| `$FA`, `$FB`, `$FC` | `echo_on` `echo_off` `echo=d,f,v` | |
| `$E1`, `$EA`, `$EB`, `$FD`, `$FF` | `up_e1` .. | lead to the routine of `>`; no track has them |

### Where they play

`uses` prints for each song its locations and the calls with a constant number. In short:

| Song | Where |
|---|---|
| 0 | locations without a song of their own: the last one goes on |
| 2, 4, 5, 7, 11, 13, 15, 17, 18, 22, 26, 27, 30-34, 37, 39, 41-44, 47, 48, 50, 51, 53, 54, 56, 61, 62, 65-67, 71 | locations; song 2 begins the list with location 0, song 27 has most (36) |
| 3, 6, 25, 35, 38, 59, 62, 68 | battles, one of eight by bits 2-4 of 7E:FA1E |
| 9, 60 | while a battle ends (C2:4C96: 60 when 7E:FA0E is `$15E`); 9 also in the start of a battle (C2:9AC9) |
| 8 | in place of the song of the location, loaded in pieces by a script |
| 10 | from power-on at the title and again after the menu (`inputs/power_on.inp`, frames 453 and 1501) |
| 29 | menu of the saved games (frame 864 of the same run) |
| 54, 57 | opening scenes of a new game (C0:738E, C0:7458) |
| 35, 55 | two screens of the menus (C3:93F2; C3:7DD2 and C3:8D75) |
| 45 | when more than four things wait in a list of the menu code (C3:0179): a sign for its programmers |

A location has its song in the first byte of its event record (table E0:E000, read to `locationSong` at C9:6E10). The other songs
(1, 12, 14, 16, 19-21, 23, 24, 28, 36, 40, 46, 49, 52, 58, 63, 64, 69, 70, 72, 73) can only come from a script. The commands
for them in the scripts of the locations (main processor, table C0:C6A5) are `$90`-`$95`, `$97`, `$98`; with
`$FD` in front (table C0:C8A5) `$90`-`$9A` and `$9C`-`$A6`: replace a song, songs of the locations off, mute voices, wait for a cue or
jump by it, put aside, load, slow down. `$96`, `$99`, `$9A` and `$9F` do nothing.

## Effects

Two sets of 256 numbers, of which one is in the sound memory: that of the field and the menus, and that of the battles
(`BattleSound_LoadEffects`). The field has the effects 0-162, the battles 0-210 without 24, 91, 147, 162 and 163. An effect
has up to two tracks, for two voices next to each other; tracks may share bytes, so that the text has marks (`5.0:`) inside
them. In the ROM: two addresses for each effect, then the tracks. Priorities are 0-15, two in a byte.

Most calls take the number from a script: `$9C`, `$9D` (main CPU, C0:C6A5; with `$FD` in front, C0:C8A5, for voices 4 and 5) and
`$9C`-`$9E` in the tables of the SA-1 (C0:EEB1, and with `$FD` in front C0:F0B1; `$9E` of the first is the fade). `uses` prints the constants in the
code. What some of them are seen to do:

| Effect | Where |
|---|---|
| 0 | the title answers a button |
| 1 | a screen of the menus opens (C3:6F87, called where 13 screens begin); a letter of a name is taken (C3:4320) |
| 2 | such a screen closes (C3:6FBC); a letter is taken back (C3:4347) |
| 3 | the cursor of a list moves (C3:17D9, C3:38A7) |
| 4 | a choice in the menu of the saved games (C3:4EE3); also asked for by the SA-1 (C0:17B6) |
| 88 | nine routines of the menus, each time with a short wait behind it (C3:1967) |
| 93, 111 | the SA-1 for its objects (C0:1A52, C0:17BA) |
| 97 | the picture goes over into a battle (C0:4B10) |
| 100 | a screen of the menus, twice in 32 steps of a counter, on the voices 4 and 5 (C3:AF89) |

## Instruments

110 samples with the numbers 0-9 and 16-115; 70 with a loop. In the ROM a word with the length, then the blocks of 9 bytes.
The WAV holds the values the chip decodes, `NNN.blocks` the shift and filter of each block and the settings:

    envelope 15 7 7 0      attack, decay, sustain level, sustain rate
    tuning 1571            added to every note, 256 is a semitone
    loop 130               block at which it goes on

The tables of loops, envelopes and tunings are made from these lines. Songs name the samples they need with their volumes;
0-9 are always there.

## Editing

`assets/sound/` is made by the first build. After an edit: `python tools/build.py --build-dir build/x --mod`. The codec lays out
everything anew and calculates all tables; an object may grow as long as the pool of its bank range has room (214 bytes at the
end, 1,243 more without the lines `left_over`, and what other objects give up). It refuses what would not play: `python
tools/formats/sound/selftest.py errors` shows the cases. It checks also that the samples of each song end before the echo buffer. A WAV with
another rate than 32,000 is taken with a note: the values count, not the rate.

`python tools/formats/sound/selftest.py play` builds a tree with a longer song, a changed note, a tuned and a changed instrument
and a changed effect, plays it beside the original and finds all of it in the registers and the memory of the sound chip, with
the other notes as before.
