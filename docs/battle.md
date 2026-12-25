# The battle

How a battle runs, from the formation to the end, and which part does what. The rules (damage, turns' order, monsters' scripts, rewards) are in
[battle-rules.md](battle-rules.md), the scripts of everything that moves in [formats/battle-scripts.md](formats/battle-scripts.md).

Words of this page:

- A *member* is one of the player's party, a *fighter* a member or a monster. A *formation* is a group of monsters with their places; a *pack* is three formations, and the game takes one of them.
- An *object* is anything in a battle that has a script: a fighter, a shot, a number, a shadow. A *set* is the list of scripts that an object can have.
- A *layer* is one of the planes of the picture behind and in front of the sprites. A *picture* in the names is a packed one for a layer.
- The *NMI* is the interrupt at the end of each picture. Then the *vblank* begins, the short time without drawing in which the memory of the picture chip can be written.
- The *SA-1* is the second processor, in the cartridge. *I-RAM* (2 KB, 00:3000) and *BW-RAM* (32 KB, 40:0000) are memories that both processors reach.

| Range | Module | What |
|---|---|---|
| C2:0000-9EA5 | `battle`, `battle/battle.s` | start, loop, end, interrupts; the objects and the interpreter of their scripts; sprites; the level-up screen |
| C2:9EA5-9FCA | `sound` | the songs and effects of a battle |
| C1:0000-FFFF | `battle`, `battle/commands.s` | the "windows", which here means all that is drawn on layers: lists, choice of targets, messages, layer pictures, effects, backgrounds |
| C2:A000-E654 | `rules` | what an action does; scripts of the monsters |
| C2:E654, F5, FA:6000, FF:BBFF | `battle`, codec `battle_script` | the scripts of the objects, of the events, of the parade |

## Course

`Battle_Enter` (C2:0009) is what the field calls. It takes its orders from the direct page: `$48` the pack (two bytes), `$4A` which of its three formations, `$4B` the background.

1. `Battle_Run` (C2:8C88) puts its handlers into `nmiHandler`, `irqHandler` and `sa1IrqHandler`, sets the registers and loads the effects of the sound.
   `Battle_ChooseFormation` finds the formation. Pack `$FFFF` is the lesson: formation 3 with members and a bag of its own.
2. For each formation: all objects and sprites are freed, `Battle_PlaceFighters` fills the records of the fighters, makes an object and a sprite for each and puts their
   addresses into `turnOrder`. It also makes the object that leads the battle, and the object of the event that belongs to the formation or to the background.
   The order `TASK_LOAD_GROUND` loads the background. After four frames in the dark the picture gets light.
3. The loop, once a frame: `BattleObject_RunAll` (the scripts of all objects), `Windows_Run` (C1), then the SA-1 makes the sprites (`BattleSa1_BuildFrame`) and the main
   processor waits for the NMI. It ends with `BATTLE_OVER` in `battleFlags`.
4. With `nextBattle` set the same begins again with the formation in `battleFormation`: a monster's script can change to another battle.
5. `Battle_KeepResults` writes HP, FP, coins and variables back into the saved game. When a member has enough experience, `LevelUp_Run` shows the level-up screen, which has a
   loop of its own. `battleResult` says how it ended: 0 won, 1 lost, 2 got away. It is at 7F:7040, in the copy that `Part_KeepMemory` makes of 40:2000-343F for the time of the battle,
   so the event scripts find it in the flags `f7040.0` and `f7040.1`.

## A turn

The object that leads the battle runs `lead_battle` (`BattleCmd_LeadBattle`, C2:1CF5):

- A round begins with `BattleLead_StartRound`: `battleRound` + 1, and `turnOrder` is sorted by speed. Then each fighter gets the bit `OBJECT_HAS_TURN` in its object, and the leader waits
  until the bit is gone.
- The script of a member stands at `member_turn` (C2:1F24), that of a monster at `monster_turn` (C2:24A4). They wait for the bit. Then the states count down, and the first of
  them says how it goes on: asleep gives the turn back, poison shows a number first, confused attacks somebody.
- A member gets the four buttons above it (set 18 of the common scripts, `choose_action`): A attacks, Y special moves, X things, B the rest. The object of the choice asks the windows for a
  list (`TASK_LIST`), and the answer comes back in `battleAction`, `actionNumber` and `battleTargets`.
- A monster asks its script (`Rules_RunScript`), which sets the same three.
- Then the rules work out the action, and the fighter goes on with another script of its set, which shows it.

### A hit

The script of the attacker comes to `start_hit`: every fighter in `battleTargets` gets the script of a hit from its own set, and `BATTLE_HIT_SHOWN` is on. The leader now steps through
three marks, `BATTLE_HIT_PART1` to `BATTLE_HIT_PART3`: each is set when no fighter that was hit has the bit `OBJECT_IN_HIT` any more. By them the numbers, the hit and the way back follow one another.
At the end `BATTLE_REACTIONS` is set, and the fighters that were hit get a turn for what follows: a monster runs the second part of its script, one who is beaten leaves.

The presses of buttons come from the NMI: `padRing` keeps those of the last 128 frames, `padRingPosition` is the place of the next. `judge_hit`, `judge_prepare`, `judge_press2` and
their like say when the time for a press begins and ends; the rules look into the ring afterwards.

### The end

When a side is beaten the rules set `BATTLE_SIDE_BEATEN` and `beatenSides`, and the script of the leader comes to `end_battle` (`BattleCmd_EndBattle`, C2:4C36). It plays the song, has the
members rejoice, shows the rewards (effect 12 of `layer_fx`, with the game of the lucky boxes), and sets `BATTLE_OVER`.

## Who does what

| When | Main processor | SA-1 |
|---|---|---|
| in the frame | scripts of the objects, rules, windows | the movement of each object (`BattleSa1_MoveObject`), numbers into digits, letters, edges of shapes, wave lists, pieces of large pictures: one program at a time, the main processor waits |
| end of the frame | waits for the NMI | `BattleSa1_BuildFrame`: steps the sequences of all sprites, sorts them, makes the list of the hardware sprites, copies the tiles of new pictures into BW-RAM |
| vblank | `Battle_NmiFrame`: list, tiles and colours of the sprites; `Windows_Vblank`: layers; registers from their copies at 7E:0B00; one random number; pads | |

A program of the SA-1 in C2 is started by its address in `battleSa1Program` and bit 0 of `sa1Order`; it sets `sa1Done`. The main processor waits in a loop in work RAM at 00:0800, so that it does not take the ROM from the SA-1.
The windows use `Windows_CallSa1` (C1:0262) with a loop of their own at 00:04F0; there the SA-1 runs with D = `$3000` and DB = `$40`.

When the SA-1 is not done at the NMI, sprites and layers stay as they are for this picture, and only the windows go on.

## Objects

An object is a `BattleObject` of `$80` bytes in BW-RAM from 40:2000 on. The three lists at `BattleObjectSlots1` (C2:01B1) name the places in the order in which they run: 8 for the leader and the
fighters, 16 for shadows and the like, 24 for effects. A new object gets the first free place from its group on. An object with 0 in `flags` is free.

`BattleObject_RunCommand` (C2:0C4F) reads a command at `objectScript` and jumps through `BattleCommands` (C2:0D3D). A command goes back to it for the next one, or to
`BattleObject_EndFrame` when the object is done for this frame. A command that takes several frames keeps its step in `BattleObject::step` and is read again in each frame.
The addresses to which calls go back are kept in the record too, from its end downwards (`BattleObject::callStack`); there is room for seven.

Mistakes in a script do not stop the game: `Battle_Fault` makes an object that shows their number.

What is seen of an object is a `BattleSprite` of `$40` bytes from 40:4000 on, 48 places. Two lists, `spritesInFront` and `spritesBehind`, name those that are drawn: the second one
is for shadows and the like, and what is in the first covers it. Both are sorted by y in each frame, so that the lower one in the picture covers the higher one. In a frame only
so many bytes of new tiles are sent as `spriteBudget` allows, another number for even and odd frames. The windows lower it when they have much to send.

### Pictures of the sprites (bank E5)

The battle reads the same tables as the field and the menus. `BattleSprite_Create` (C2:70F2), `BattleSprite_SetPicture` (C2:7301) and `LayerPicture_ReadRecord` (C1:89F8) are the readers:

- E5:0000, 4 bytes for each sprite: bits 0-8 of the first word are the number of its tiles, bits 9-11 which row of colours behind the first; the second word is the number of its animation.
- E5:1800, 4 bytes for each set of tiles: the upper 12 bits of the first word are the address, its lower 4 bits + `$E8` the bank; the second word is the address of the colours in E5.
- E5:2000, 3 bytes for each animation: its address. It begins with offsets to its sequences and its arrangements of tiles ("molds") and the number of tiles. A sequence is pairs of a time and a mold, ended by 0.
- E5:1000, 4 bytes for each layer picture, and E5:2C00, 3 bytes for each: address.

## Windows and effects (C1)

What takes longer than a frame in C1 is a coroutine: a routine that stops in the middle and goes on at the same place in the next frame. `Windows_RunFrame` (C1:02C3) has a stack of its own for it (`stackOfTask`). `Window_YieldAt` (C1:0318) keeps the address to go on in `windowTaskResume` and gives the
processor back until the next frame; `Window_AwaitSend` (C1:035E) first has something sent in vblank.

A script asks for one of them with `windowTask` and up to nine words in `windowArgs`; 0 in `windowTask` says that it is done. There is one order at a time.

| `windowTask` | |
|---|---|
| 1 | test menu |
| 2 | loads a background |
| 3 | a message: `show_message` |
| 4 | layer picture: loads, starts, stops, drops |
| 5 | the lists: spells, things, the other commands; then the target |
| 6, 16, 18 | colour cycles: change, start, hold |
| 7 | fades the colours of a picture, a sprite, the background |
| 8 | layers swing |
| 10 | tints the layers |
| 11 | a wave runs through a layer |
| 12 | light or dark from above or below |
| 13 | one of the 22 large effects, `layer_fx` |
| 14 | box with the name of the monster that is aimed at |
| 15 | a colour for each line |
| 17 | a shape cut out by the windows of the picture chip |

What goes on by itself afterwards (pictures, waves, fades, shapes) is stepped in every frame by `Windows_StepEffects` (C1:19ED); `windowFlags` says what runs and what is over.

What monsters say is written by `MessageBox_WriteText` (C1:5598); numbers and names in it come from codes in the text.

### Test menus

The cartridge has two menus for tests: effects, songs, sprites, backgrounds, waves, any formation. `WindowTask_TestMenu` (C1:069E) opens only when Start is pressed and
four bytes in the header of the cartridge are 0; in this one they are not. `TestMenu2_Show` (C1:07F1) is called by nothing. So nothing behind them is ever reached; the headers say "Not reached".

## Level-up screen and parade

`LevelUp_Enter` (C2:0012) shows the level-up screen from the field as well. It has its own NMI (`LevelUp_NmiFrame`) and draws its letters on a bitmap that the SA-1 turns into tiles while they are sent.

The parade at the end of the game (FF:A000) uses the engine of the objects through the far entries C2:0018-002A, with scripts and 20 further steps of its own (command `E3`).

## Backgrounds

`BattleGround_Load` takes the record of the background from bank F9 (`Battle_BackdropPointer`, 8 bytes each): five blocks of tiles, a byte that is not read here, the packed picture
of the layer and the number of its colours. The colours are in `GroundColours` (F4:D000), 182 bytes for each of 47 sets.

The original has a mistake here: `BattleGround_LoadColours` adds the address of `GroundColours` twice when it reads the first of the 91 colours. It takes this one, the colour behind all layers, from
F5:A000 + 182 n, in the middle of the scripts. When the scripts there change, it changes too.

A player sees this colour only where no layer has a picture. To find these places, the colour was replaced by a bright one in the running game and the pixels were counted:

- With the picture at rest it shows in single pixels: one in the backgrounds 13, 15 and 29, two in 24, three in 16 and eight in 43. In 15 the right colour is the same, black.
- When an effect makes the background swing, a wavy strip at the right edge, two or three pixels wide, is free. There the colour shows for as long as the effect lasts: seen with special move 20, thing `$7E` and
  a weapon, on background 2, where it is a dull purple in place of a light blue.
- In the backgrounds 6, 26, 27, 31 and 50 to 61 it fills 146 to 39,776 pixels, but no map and no `battle` command of the events uses these.
- The other backgrounds showed none at rest.

## The layers of a picture part, switched on too late

Seen in formation 10B, job `group_10B`, frame 275: `Windows_SendAll` (C1:103E) sets up HDMA channel 4 for the list `LayersOfPictureParts` in line 261, sends the parts of the picture and writes `HDMAEN` last, at C1:105C.
That is in line 1 of the next picture. The chip loads the start addresses of its lists in line 0, for the channels that are on by then. So channel 4 begins with the address that is left from power-on, $FFFF, and reads C1:FFFF twice.
From the next picture on all is right. The byte is 0, the end of a list. In a moved ROM another one can lie there, and one picture differs.

## A choice that a script takes away

In five events of a battle (37 to 41) a monster has a member under its control. The event waits until a choice begins (`BATTLE_CHOICE` in `battleFlags`), writes an action of its own
into `battleAction` and `actionNumber` and clears the bit. The turn of the member goes on with this action, as if the player had chosen it. The original forgets one thing: the object that shows the four
buttons above the member (`choose_action`) is not freed, and it still takes presses.

In formation 158 (event 41) this can make the processor run data as code. Seen in the emulator, with special move 16 as the action of the event:

1. The event writes action 3 and number 16; the member begins the script of this special move.
2. The player presses Y or X. The forgotten object opens a list for it (`BattleChoose_Open`), and a list begins with `actionNumber` = $FFFF, "nothing chosen yet".
3. The special move comes to its object at `F5:B581`, which has the rules prepare the press of a button (`judge_prepare`). `Timing_PrepareSpell` (C2:D053) takes the number of the move from
   `actionNumber`, and with $FFFF it reads the word in front of its table. This word is the operand of its own jump, the address of the table: the processor runs the table as code.

In the original the first bytes of the table are, as code, `txy` and a `bne` to an `rts`, so nothing happens. In a ROM in which the table has moved its bytes are others, and the game can stop there: it does in
the build `--shift shuffle=1`. `Timing_Spell` (C2:CAC6) has the same weakness.

`Action_Spell` (C2:BCE6) has it, too. With $FFFF for the number it reads a record behind the last spell, takes one of its bytes for the number of a special routine and jumps through a word far behind
`SpellSpecialTable`. Seen in formation 154, job `group_154`: byte $61, and the processor goes on in the middle of the battle's code at C2:091F. In a moved ROM the byte is another one.

The table would have to stay at C2:D053 to keep the old behaviour (a line of its own with `fixed` in `db/modules.txt`). The build then has no room for longer code in C2:0000-D053, because the free bytes
of the bank are behind it. So it is not held. A changed game does better to test `actionNumber` in `Timing_PrepareSpell`.

## Checked

- `objplay.py` (see [formats/battle-scripts.md](formats/battle-scripts.md#proof)) compares what the interpreter reads in the emulator with the script files. In 537 jobs it read 11,603,136 commands
  and none that the files do not have. 19,060 of the 31,575 commands ran, and 215 of the 219 kinds in use; the others are read from the code only. The parade is among them: the job `credits` plays the end of
  the game by the command `FD 67` of the events and runs 1,702 of its 2,157 commands.
- An earlier run over 118 battles, which have each monster and each event among them (`objplay.py --formations cover`), found two reads outside the scripts, both in formation 158: there the game leaves the
  scripts by itself.
- 36 battles were played from the start to the end, with a player that presses buttons, in the original and in two builds in which the banks C1, C2, F5, FA and FF were moved
  (`tools/build.py --shift "shuffle=1,areas=BANK_C1+BANK_C2+BANK_F5+BANK_FA+BANK_FF"`, and `rotate`). In 31 of them the scripts read the same commands in all three to the end, in 24 of these
  in the same frames and with the same random numbers. In four more this holds for one of the two builds, in one for neither. Those that part do so at a frame that ends one command
  earlier or later than in the original, or behind the last command by the random number alone; a random number is drawn in each NMI, so what follows can be another battle.
- `tools/emu/audit.py --moved` over 24 battles of 4000 frames, in the build with those five banks rotated: no read reaches another byte than in the original.
- With all banks moved, by `--shift rotate` and by `--shift shuffle=1`, 19 battles of the job lists were played (`tools/emu/joblists/sample.txt`). All did what their job asks for, but for two:
  formation 158 in the shuffled build (see above), and `run`, whose escape is drawn by a random number: with the seeds 0 to 23 the party had not got away after the 900 frames of the job in 13 cases, in the original and in the shuffled build alike.
- The edited and the two longer scripts of `playedit.py` run in the game also when all banks are moved (`--mod --shift shuffle=2`). The build writes the
  `shift-map.tsv` that the plug-in needs; an edited range is one piece in it.
