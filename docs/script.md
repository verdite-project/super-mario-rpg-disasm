# Scripts of the field

What happens on a map is told by two kinds of scripts. **Events** (`DE:0000` to `E0:DFFF`, 4,096 numbers) talk, ask, give things, start battles, change maps; the main processor
runs them. **Scripts of objects** (`E1:0000-BFFF`, 1,024 numbers) move the persons and things of a map, one script for each at a time; the SA-1 runs them. An event holds pieces of
the second language, too: commands that it gives to an object. All commands: [formats/script-commands.md](formats/script-commands.md). Texts: [formats/text.md](formats/text.md).

```
python tools/formats/script/cli.py extract            ROM -> assets/script/
python tools/formats/script/cli.py verify             both ways, and the comparison with the ROM
python tools/formats/script/cli.py stats              how many commands; which no script uses
python tools/formats/script/cli.py uses battle go_map where commands stand
python tools/formats/script/cli.py flags f7044.3      who sets, clears and tests a flag; without one a summary
python tools/formats/script/cli.py room               how much longer the scripts can get
python tools/formats/script/selftest.py errors        wrong files and the messages for them
python tools/formats/script/selftest.py longer        longer scripts: everything else stays as it was
python tools/formats/script/playcheck.py --help       the commands that the running game fetches, against the files
python tools/formats/script/playedit.py --help        a changed script and changed texts in the running game
python tools/build.py --build-dir build/x --mod --assets DIR         a ROM from changed files
```

## How to change a script

1. `cp -r assets build/my-files` (with its hidden files). Keep the copy below `build/`, which git ignores: it is the content of the game.
2. `script/events/100.txt` has the events `$100` to `$13F`, `script/actions/000.txt` the scripts of objects `$000` to `$03F`. Behind `event $NNN` stands which map, floor or object starts it.
3. Change it, then `python tools/build.py --build-dir build/mine --mod --assets build/my-files`. A mistake is reported with file, line and reason.

```
event $FFF
    if_flag f709F.7, again
    act thing0, wait:
        turn_to_hero
        jump 64
        wait 15
    say $0123, close=1, wait, thing0, tall
    flag_set f709F.7
    return
again:
    song_fade 1, 96
    return
```

- One command stands on a line, its values behind it with commas between them. `#` begins a remark. A label ends with `:` and belongs to its bank: a jump cannot leave it, `goto_event` can.
- Below `act OBJECT:` stand commands of the other language, indented. With `, wait` the event waits for their end.
- `event $NNN` begins an event. Several such lines, one below the other, are numbers with the same commands; they stand in the file
  of the first. Every number has to be there once.
- An event ends with `return` (or `end`, also out of a call); one that runs into the next event does what stands there. The original does that in many places, so the tool allows it.
- Numbers are decimal or `$` and hexadecimal. `names.txt` has names for members and things and takes more: `flag f7044.3 = bridge_is_down`.
- The banks are full. Free at their ends: 174 bytes for the events `$000-$5FF`, 8 for `$600-$BFF`, 34 for `$C00-$FFF`, 1,332 for the scripts of objects. All addresses follow a longer
  script, but a script cannot go to another bank. Room comes from scripts that nobody needs: an event of one `return` takes one byte.

## Events

Seven places at `40:2F58` hold one running event each, `$18` bytes (struct `EventPlace`). `C0:3C47` goes over them once in a frame:

| Place | Started by | |
|---|---|---|
| 0 | a touched object or floor (`C0:B8BE`), `start_first`; event `$080` at the start of a game (`C0:033D`) | takes the control from the player |
| 1 | the event of the map, when it is entered (`C9:6E49`) | the same |
| 2 | an object or floor that is touched while another event has the control | the same |
| 3 | a clock (`C0:BBB5`) | the same |
| 4, 5, 6 | the command `start` | beside all others; the player keeps the control |

In a frame only one of the places 0 to 3 runs: 1, else 3, else 2, else 0.

An event runs until a command gives the processor back: a wait, a text with `wait`, another picture. The place keeps the kind of wait (`+10`, table `EventWaitChecks`) and its values.

- **Variables.** Words `w7000` to `w71FE`, bytes `b70A0` to `b719F`, flags `f7040.0` to `f709F.7`: all in `40:3000-31FF`, which lie one over the other. So `w70A8` is `b70A8` and `b70A9`.
  From `7100` on are the records of motions: do not use them. `result` is a word of the place: `w7000` for the places 0 and 1, then `w7002` and on.
- **Status.** A comparison or a sum keeps the processor status in a byte of the place (`b70A0` and on); `if_equal` (zero), `if_not_below` (carry), `if_minus` and their opposites look at it.
- **Calls.** `call` keeps one address. A call inside a call overwrites it, and the first `return` behind it ends in the wrong place.
- **Loops.** `repeat N` ... `again`: one level, too.

| Fixed variables | |
|---|---|
| `w700C` | `result` of the scripts of objects |
| `w700E` | pack of the battle for `battle_for_hero` |
| `w7010`, `w7012`, `w7014`; `w7016`, `w7018`, `w701A` | two places on the map: x, y, height |
| `w701C` to `w7022` | the four clocks of `timer`, in frames |
| `w7024` | second number for texts |
| `b70A6` | status of the scripts of objects |
| `b70A7`, `b70A8` | a thing; the object that started the event. Each place has its own copy |

572 of the 768 flags are named by commands (`cli.py flags`); 196 are free. `C0:BC26` clears `7000-70FF`, words, flags and bytes, when a new game begins.

## Scripts of objects

35 objects of `$60` bytes stand from `40:2000` on (struct `MapObject`): the hero, two members, the camera, three layers, then up to 28 things of the map (`C0:932C` makes no more). For each of them the SA-1 runs in every
frame `C0:CA45` (commands, start of a movement), the movement itself, and `C0:CD09` (what is left of it).

- The commands run until one of them starts a movement or waits: 31 kinds, tables `ObjectMoveStarts` and `ObjectMoveSteps`. A wait is one of them.
- An object has an own script (`+32`, bank E1) and can get another one from an event or by `run` (`+36`, `+31`, end `+42`). While that runs, the own one stands still; the movement it was in is
  put aside (`40:2ECC`) and goes on afterwards.
- An object that does not get further stays in its movement and tries again in each frame, so a script can hang behind the player. `+0B` bit 0 changes that: the movement is given up.
- **Motions** (struct `Motion`, 28 records from `40:3100` on, one for each axis of an object) add a way in each frame: a speed with a change, a sine with a swing that grows or fades, and a pull
  towards a place or an object (`C0:EB47`). Nothing reads some of their values; the commands for these have no effect, which the table says.

## Maps that change

| Command | Keeps | How it comes to the map |
|---|---|---|
| `there`, `active`, `if_there` | a bit for each object of each map, `40:2D20` and `40:3D80` | `C0:9AE8` and `C0:9B1B` read them, one object after the other, when the objects of the map are set up; in the running map the object comes or goes at once |
| `change` | a bit for each map, `40:3DA0`; which of its changes in the counters `7E:3800` | `C9:571B` copies tiles from the list of the map (`DD:[0038]`) into the layers |
| `change_ground` | the same for heights and walls, `40:3DB0`, `7E:3C00` | `C9:579D`, list `DD:[003A]` |
| `go_map` | - | `$3115` gets the place of the event and bit 7; the main loop ends and loads the map (`C0:32AA`) |
| `world_map`, `battle`, `shop`, `page` | - | the event waits until the picture is dark; then `C0:3D1E` goes to the program |

## Cells

Both processors see I-RAM at `00:3000` and BW-RAM at `40:2000` as `$6000`; names in `db/modules/script/ram.txt`.

| Cell | |
|---|---|
| `00:3103` | number of motions |
| `00:3112`, `00:3113` | buttons that the player has, that the events allow |
| `00:3115` | map change |
| `00:316C`, `00:316D`, `00:316E` | places in use, the number of the running place plus 1, the event in place 0 |
| `00:3176`, `00:3177` | what touching an object may start; the object that does not start again |
| `00:3178` | not 0: the player has pressed X, and the menu (bank C3) comes when the picture is dark |
| `00:3180` | the light: 0 dark, 1 lit, 2 the picture is in one colour, 4 and up on the way |
| `7E:0250` | the four clocks: event and bits |
| `7F:F800-F8B4` | members, bags, coins and points, as a save holds them |

## What is in the banks

Each bank begins with a word for each of its scripts; the bank of an event comes from the lengths of these tables (`C0:B94C`). Behind them is nothing but commands: `verify` reads all of them and
builds the same bytes. Between the events stand pieces for objects that a jump in an `act` leads to (`actions:` in the files).
The piece at `DF:DAD9` is run by an event, too: its two commands are the same in both languages. The rest:

- `DE:FF52-FFFF`, `DF:FFF8-FFFF`, `E0:DFDE-DFFF` are `$FF`; no address leads there.
- `E1:BACC-BADF` holds ends of commands of an older version: the last script ends in front of it, no table entry and no jump leads into it. Behind it is `$FF`.

## Faults of the original

- A `goto` at `DE:6801` leads to `DE:0105`, into the table of addresses. The tool keeps it as a number. It would run if that place were reached.
- `if_from` looks at bits 2 and 3 of the flags of its place. No instruction of the field sets them, so its 27 uses never jump.
- `tiles_drop` is right for the last record only: to close the gap behind another one `C0:4D68` uses MVN, which changes Y, the pointer of the event. The event goes on at a wrong address. No
  script uses the command.
- `shift` by 0 steps leaves 0: the loop at `C0:BEA6` goes round 65,536 times.
- `frogs_sub_result` takes only the low byte of `result`; the high byte of the number is what `$71` holds from the command before (`C0:4776`).
- `battle_for_object` takes the number in `b70A8` as a place in the list of objects (`C0:45EA`), without the 13 that lie between the two numberings. No script uses the command.
- `goto_script` tests +30 at X = twice the number of the new script instead of the object (`C0:E0B4`). When bit 7 of that byte is set, the byte behind it becomes `$E1`, and one byte too many stays on the stack (`C0:E0BC`), so the interpreter would return to a wrong address. Three scripts use the command.
- `walk_to` straight down can go past the place by less than the way of one frame, and then comes back (`C0:CC8B`): the smaller number is not stored as it is for the other directions.
- The square of a distance (`C0:E762`, `C0:E7E6`) loses the carry between its two words. So `if_near` can jump a little too early.
- 42 of the 286 commands of events and 52 of the 266 of objects are in no script (`cli.py stats`). A code without a command ends the event.

## Proof

- `verify`: 5,120 scripts, 236,020 bytes, the same as in the ROM. `selftest.py`: wrong edits are refused; longer scripts leave every other command, jump and start as it was.
- `playcheck.py --maps --events` plays maps and events in the emulator and notes each address at which the interpreters fetch a command. Each one has to be the start of a command in the files, and
  the command before has to lead there.
- `playcheck.py --forced` plays each of the 566 commands alone, also those that no script uses, and looks where the next command is fetched. 497 go on to the byte behind them, 29 jump to their
  label, 9 go to another script or back, and `tiles_drop` goes wrong as described above. Behind the other 30 nothing is fetched, because they start a battle, a page or a map, wait for something
  that does not come in the test (a button, the end of a way, a song) or end the script: this test shows that they run, but not their length.
- `playedit.py` changes a script and texts, and looks for them in the running game. The start states: `python tools/emu/mkstate.py --states build/states/base`, with `--rom` for the changed ROM.
