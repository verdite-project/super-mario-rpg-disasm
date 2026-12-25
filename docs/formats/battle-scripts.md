# Scripts of the battle objects

Everything that moves in a battle is an object with a script: the fighters, their shots and numbers, the shadows, the one that gives the turns,
the one that ends the battle. The parade at the end of the game and the level-up screen use the same engine. `tools/formats/battle_script/` turns
the scripts into text files under `assets/battle_script/` and builds them back. How the engine runs them: [../battle.md](../battle.md).

```sh
python tools/formats/battle_script/cli.py extract
python tools/formats/battle_script/cli.py verify              # there and back in a fresh directory, compared with the ROM
python tools/formats/battle_script/cli.py stats               # what there is, how often each command is used
python tools/formats/battle_script/cli.py uses layer_fx       # where a command stands
python tools/formats/battle_script/cli.py room                # how much longer the scripts can get
python tools/formats/battle_script/selftest.py errors         # mistakes that are refused; the words for cells against the database
python tools/formats/battle_script/selftest.py longer         # longer scripts: every address still leads where it did
python tools/formats/battle_script/objplay.py --out build/objplay     # battles in the emulator: which commands the game reads
```

## Where they are

| Range | Files | What |
|---|---|---|
| C2:E654-F967 | `common_sets`, `common` | 56 sets for the objects of the engine itself: the leader of the battle, cursors, numbers, menus, the level-up screen |
| C2:F967-F9A3 | `words` | 7 words that `show_word` writes with sprites, a letter each |
| F5:0000-FEEB | `sets`, `members`, `monsters`, `attacks`, `spells`, `pieces`, `spell_objects`, `attack_objects`, `spell_pieces`, `member_actions`, `specials`, `things`, `weapons` | all that fighters do |
| FA:6000-ED44 | `event_sets`, `events`, `event_pieces`, `event_objects`, `event_fighters`, `backgrounds` | 102 events of the battle; what a background brings with it |
| FF:BBFF-E8E4 | `parade_sets`, `parade`, `parade_names` | 49 sets of the parade |
| FF:E8E4-F105 | `parade_words` | 117 words that the parade writes |

A script is reached in three steps: a table of sets, a set (a table of scripts), a place in it.

- F5:0000 holds the address of the table of the fighters. Set 0 to 4 are the members, 256 + n is monster n. The scripts of a member: 0 stands, 1 is hit, 2 is out,
  3 weapon, 4 special move, 5 thing, 6 has won, 7 runs away. Those of a monster: 0 stands, 1 is hit, 2 is out, 3 spell, 4 attack, 5 another order of its
  own script. Script 3 goes on through a table by the number of the spell, script 4 by the number of the attack less 64. Other sets without a fighter of
  their own hold objects that those scripts make; monsters that look and move alike share a set.
- FA:6000 holds the address of the table of the events, FA:6002 that of the one for backgrounds: one set, whose entry is the number in the record of the background.
- The table at C2:E654 and the one at FF:BBFF have no address in front; the code names them (`create_common`, `create_parade`).

`stats` prints how many bytes nothing leads to. They stand in the files behind `; nothing leads here`, as commands where they are commands, so that they come back
the same.

## The files

```
; set 7
set_7000:
    table s_7004 s_7010

s_7004:
    sprite way=used+seen slot=loops number=40 sequence=s0 look=$00 vram=$0000
    set_byte v0=own_fighter:xPos
    call s_7020
    end
```

- A label ends with a colon. The names say where the place is in the ROM as it was; a new label can have any name. A label is known in its own range only.
- A line is a command and its fields, `name=value` in this order. A command with one field has the value alone.
- Numbers are decimal, `$` in front makes them hexadecimal, and a number can stand for any word. A negative number is written in two's complement: -1 in a byte is 255. Words for bits are joined by `+`.
- `table`, `words`, `bytes`, `letters`, `name`, `steps`, `goals`, `colours`, `rows` are lists. What a list has to be is known from the command that leads to it, and the
  codec refuses another kind: `call_by` wants a table, `follow_goals` goals.
- `names.txt` takes your own words for numbers: `effect 13 = jump`, `picture 5 = clouds`; kinds: effect, song, sprite, picture, ground, common, event. The words for
  monsters and members come from `assets/battle/`.
- All addresses are worked out new, so a script can get longer or shorter and labels can move. `entry` and `set` are checked: the set has to be there and has to
  have that many scripts. A table of sets must not get shorter than in the ROM, for the engine and the records of the monsters count its places; a new set goes to the end of the
  table, because one in the middle gives all sets behind it another number, which the codec cannot see. A bank holds only so much: `cli.py room`.

### Variables and places

An object has 16 bytes of variables, `v0` to `v15`. The number counts bytes. A command that ends in `_byte` takes one byte; the others take two, so `set v2=5` fills `v2` and `v3`,
and the words that do not touch each other are `v0`, `v2`, `v4` to `v14`. What stands on the other side of the variable:

| Word | Meaning |
|---|---|
| `v3=5` | the number |
| `v3=work:windowTask` | a cell in bank 7E |
| `v3=work2:$F864` | a cell in bank 7F |
| `v3=own:xPos`, `parent:`, `target:` | a field of this object, of the one that made it, of the object of the fighter that is aimed at |
| `own_sprite:`, `parent_sprite:`, `target_sprite:` | a field of its sprite |
| `own_fighter:`, `parent_fighter:`, `target_fighter:` | a field of its record as a fighter |
| `bank0:`, `shared:` | a cell of I-RAM or a register; a cell in bank 40 |

The target is in `v0`, a word: `take_target` puts it there. The words for the cells (`cells.txt`) are the names of the database.

### Moving

`place` and `goal` count from the point (0, 0) of the screen (`screen`), from where the own fighter stands (`stand`), from the target or from the parent. `x`, `y`, `height` say which axes
are meant. A height above the ground is negative; the engine sets a positive one back to 0. A speed is in 1/256 pixels a frame. `aim` works out the speeds that lead to the goal: `flat` on the ground, `space` on all three axes, `jump`, `dip` and `leap` with a height that
rises and falls. `wait_motion until=x+y` waits until both goals are reached, `until=ground` for the end of a fall, `until=frames` for time. Of these three the first that comes true ends the wait.

### Order of a hit

`start_hit` in the script of the attacker gives script 1 of its set to every fighter that the action hits. `wait_hit1` to `wait_hit3` and `hit_part_done` are the marks by which the two sides
run together, `wait_amount` waits until the number has been seen. `judge_prepare`, `judge_press2` and their like open the time in which a press of a button counts.

## Pieces nobody uses

Of the 250 commands (230 of the engine and 20 steps of `E3`, which only the parade has) the scripts use 219; `cli.py stats` shows 0 for the others. Their code is there and
the codec writes them all.

## Proof

| | |
|---|---|
| `cli.py verify` | all six ranges come back byte for byte, with the same addresses |
| `selftest.py errors`, `longer` | mistakes are refused with file and line; with lines added in four ranges every address leads to the same command |
| `objplay.py` | the fetches of the interpreter at C2:0C4F in the emulator: each is the start of a command here, and the one before leads to it; 215 of the 219 kinds ran, 196 of them went on to the command behind (the two calls below) |
| `playedit.py` | two longer scripts, which move everything behind them in the banks C2 and F5, and changed numbers, seen in the running game |

These two calls gave the numbers; the second adds its jobs to those of the first:

```sh
python tools/formats/battle_script/objplay.py --out build/objjobs --jobs tools/emu/joblists/long.jsonl#credits,tools/emu/joblists/skills.jsonl,tools/emu/joblists/bosses_a.jsonl,tools/emu/joblists/bosses_b.jsonl,tools/emu/joblists/groups_a.jsonl,tools/emu/joblists/groups_b.jsonl,tools/emu/joblists/groups_c.jsonl,tools/emu/joblists/groups_d.jsonl,tools/emu/joblists/groups_e.jsonl,tools/emu/joblists/groups_f.jsonl
python tools/formats/battle_script/objplay.py --out build/objjobs --jobs tools/formats/battle_script/jobs.jsonl
```

Four kinds in use never ran. `decrease` stands once, behind the end of a script, where nothing leads. `wait_buttons` is a secret of the parade: the player has to hold B, Y and up for three seconds.
`song_fade_in` and `change_list` stand once each, in events that these battles did not reach. Their names come from the code.

## Commands

■: the script does not go on behind it. A type in brackets has the words in the second table; the others are numbers.

<!-- commands: written by `cli.py docs` -->

| | Command | Fields | |
|---|---|---|---|
| 00 | `sprite` | `way` (flags) `slot` (flags2) `number` (sprite) `sequence` `look` `vram` | gives the object a sprite. way: bits of BattleSprite+0; slot: bits of +1; vram: its place in the video memory |
| 01 | `place` | `from` (place) `x` `y` `height` | puts the object somewhere: axes, and from what the numbers count |
| 02 | `stay` ■ |  | the script stays here; the object goes on moving |
| 03 | `change_sprite` | `way` (flags) `slot` (flags2) `number` (sprite) `sequence` (turned) | another picture for the sprite, in a frame with an even number |
| 04 | `wait_motion` | `until` (until) `frames` | waits until all the named goals are reached, or the ground, or the frames are over |
| 05 | `remove_sprite` |  | takes the sprite away |
| 06 | `create` | `flags` (object) `set` (set) `entry` (entry) `group` (group) | makes an object with a script of a set of this bank |
| 07 | `end` ■ |  | frees the object |
| 08 | `speed` | `axes` (speeds) `speed` `goal` `change` | for the named axes: the speed, the speed it goes to, the change in a frame; 256 is one pixel |
| 09 | `jump` ■ | `to` (script) | goes on there |
| 0A | `next_frame` |  | goes on in the next frame |
| 0B | `goal` | `from` (place) `x` `y` `height` | where the object stops |
| 0C | `aim` | `way` (aim) `value` `value2` | works out the speeds that lead to the goal |
| 0D | `chase` | `frames` `speed` | turns towards the goal in each frame until it is there or the frames are over |
| 0E | `clear_goals` |  | no goals |
| 0F | `stop` |  | all speeds 0 |
| 10 | `call` | `to` (script) | a piece of script that ends with return |
| 11 | `return` ■ |  | back behind the call |
| 12 | `wait_speed` | `axes` (axes) | until the speed of one of these axes is from 0 to below one pixel, or is its goal |
| 13 | `lead_battle` ■ |  | gives the turns: the first object of the battle |
| 14 | `member_turn` ■ |  | the turn of a member |
| 15 | `monster_turn` ■ |  | the turn of a monster |
| 16 | `end_turn` |  | gives the turn back |
| 17 | `sprite_from_variables` |  | as sprite, with the values from v1 on |
| 18 | `wait_flags` | `flags` (battle) | until one of these bits of battleFlags is set |
| 19 | `wait_no_turn` |  | until no fighter has the turn |
| 1A | `set_sprite_flags` | `bits` (flags) | bits of BattleSprite+0 |
| 1B | `clear_sprite_flags` | `bits` (flags) | the same |
| 1C | `set_sprite_flags2` | `bits` (flags2) | bits of BattleSprite+1 |
| 1D | `clear_sprite_flags2` | `bits` (flags2) | the same |
| 1E | `set_object_flags` | `bits` (object) | bits of the object |
| 1F | `clear_object_flags` | `bits` (object) | the same |
| 20 | `set_byte` | `place` (source) | a byte into a variable |
| 21 | `set` | `place` (source) | a word into a variable |
| 22 | `store_byte` | `place` (source) | the byte of a variable to that place |
| 23 | `store` | `place` (source) | the word of a variable to that place |
| 24 | `if_byte_equal` | `place` (source) `to` (script) | jumps when both are the same |
| 25 | `if_equal` | `place` (source) `to` (script) | the same for words |
| 26 | `if_byte_other` | `place` (source) `to` (script) | jumps when they are not the same |
| 27 | `if_other` | `place` (source) `to` (script) | the same for words |
| 28 | `if_byte_less` | `place` (source) `to` (script) | jumps when the variable is less, by the sign of the difference |
| 29 | `if_less` | `place` (source) `to` (script) | the same for words |
| 2A | `if_byte_not_less` | `place` (source) `to` (script) | jumps when it is not less |
| 2B | `if_not_less` | `place` (source) `to` (script) | the same for words |
| 2C | `add_byte` | `place` (source) | to a variable |
| 2D | `add` | `place` (source) | the same for words |
| 2E | `subtract_byte` | `place` (source) | from a variable |
| 2F | `subtract` | `place` (source) | the same for words |
| 30 | `increase_byte` | `variable` (var) | plus 1 |
| 31 | `increase` | `variable` (var) | the same for a word |
| 32 | `decrease_byte` | `variable` (var) | minus 1 |
| 33 | `decrease` | `variable` (var) | the same for a word |
| 34 | `clear_byte` | `variable` (var) | 0 |
| 35 | `clear` | `variable` (var) | the same for a word |
| 36 | `set_bits` | `variable` (var) `bits` | bits of a variable |
| 37 | `clear_bits` | `variable` (var) `bits` | the same |
| 38 | `if_bits` | `variable` (var) `bits` `to` (script) | jumps when one of them is set |
| 39 | `if_no_bits` | `variable` (var) `bits` `to` (script) | jumps when none of them is |
| 3A | `start_hit` |  | the objects of all fighters in battleTargets get script 1 of their sets |
| 3B | `hit_part_done` |  | this object has done its part of the hit |
| 3C | `wait_no_flags` | `flags` (battle) | until none of these bits of battleFlags is set |
| 3D | `picture_time` | `value` | puts a number into layerPictureFixed; only an order of the windows that no script can give reads it |
| 3E | `show_amount` |  | the number of the last hit flies up from the object; for a fighter that was missed a word |
| 3F | `create_common` | `flags` (object) `set` (common) `entry` (entry) `group` (group) | as create, with a set of common.txt |
| 40 | `wait_bits` | `variable` (var) `bits` | until one of them is set |
| 41 | `wait_no_bits` | `variable` (var) `bits` | until none of them is |
| 42 | `be_shadow` ■ |  | the object is the shadow of its parent |
| 43 | `animate` | `sequence` (sequence) | starts a sequence of the sprite |
| 44 | `goal_in_row` | `line` | a goal on the slanting line y + x/2 through the fighter in v0: the point of it where y - x/2 is this number |
| 45 | `take_target` |  | the first of battleTargets into v0 |
| 46 | `resume_after_hit` ■ |  | the hit is done; a fighter that has hit itself goes on with its own script |
| 47 | `call_by` | `variable` (var) `table` (scripts) | calls the piece that the table has for the value of a variable |
| 48 | `jump_by` ■ | `variable` (var) `table` (scripts) | goes on there |
| 49 | `choose_action` ■ |  | the player chooses with the four buttons what the member does |
| 4A | `choose_other` ■ |  | between defence and running away |
| 4B | `choose_enemy` ■ |  | the target of the weapon |
| 4C | `choose_special` ■ |  | a special move |
| 4D | `choose_thing` ■ |  | a thing |
| 4E | `wait_sequence` |  | until the sequence of the sprite has come to its end |
| 4F | `stop_if_gone` |  | the object stops here when its fighter is beaten and taken out |
| 50 | `if_beaten` | `to` (script) | jumps when its fighter is beaten |
| 51 | `if_not_beaten` | `to` (script) | jumps when it is not |
| 52 | `if_flags` | `flags` (battle) `to` (script) | jumps when one of these bits of battleFlags is set |
| 53 | `if_no_flags` | `flags` (battle) `to` (script) | jumps when none of them is |
| 54 | `wait_hit1` |  | for the first part of the hit |
| 55 | `wait_hit2` |  | for the second |
| 56 | `wait_hit3` |  | for the third |
| 57 | `wait_amount` |  | until the number of the hit is gone |
| 58 | `make_shadow` |  | makes the shadow of the object |
| 59 | `show_shadow` |  | the shadow is seen |
| 5A | `hide_shadow` |  | it is not |
| 5B | `set_flags` | `flags` (battle) | bits of battleFlags |
| 5C | `clear_flags` | `flags` (battle) | the same |
| 5D | `lend` | `whom` (lend) `number` `script` (script) | the object of a fighter runs this script and then goes on with its own |
| 5E | `end_lent` ■ |  | the end of such a script |
| 5F | `if_member` | `member` (member) `to` (script) | jumps when this member is among the three |
| 60 | `if_no_member` | `member` (member) `to` (script) | jumps when it is not |
| 61 | `next_frame2` |  | as next_frame |
| 62 | `show_members` ■ |  | the three members, to choose one |
| 63 | `show_name` | `what` | the name of an attack (0), a spell (1) or a thing (2) by the number in v0, for $30 frames |
| 64 | `call_by_first` | `table` (scripts) | as call_by, with v0 |
| 65 | `jump_by_first` ■ | `table` (scripts) | as jump_by, with v0 |
| 66 | `look_up_byte` | `table` (words) `variable` (var) | the byte for v0 from a table of words |
| 67 | `look_up` | `table` (words) `variable` (var) | the word |
| 68 | `create_own` | `table` (sets) `entry` (entry) | makes an object with a set of this script; v0 = its number |
| 69 | `take_action` |  | actionNumber into v0 |
| 6A | `random_byte` | `variable` (var) `below` | a random number into a variable |
| 6B | `random` | `variable` (var) `below` | the same for a word |
| 6C | `show_hit` |  | the picture of a member that is hit, by the hit and by the states |
| 6D | `stand_after_hit` |  | the picture in which a member stands after it |
| 6E | `show_fall` |  | a member without HP falls |
| 6F | `follow_path` | `way` (path) `steps` `list` (steps) `frames` | from step to step, x and y |
| 70 | `add_sprites` |  | layer 1 gets the colours of the sprites added; layers 2 and 3 are not seen |
| 71 | `layers_plain` |  | no colour sum |
| 72 | `show_picture` | `end` (end) `number` (picture) | loads a layer picture at the place of the object |
| 73 | `remove_picture` |  | ends it and wipes its layer |
| 74 | `wait_window_flags` | `bits` | until one of these bits of windowFlags is set |
| 75 | `wait_no_window_flags` | `bits` | until none of them is |
| 76 | `forget_picture` |  | the layer picture stays where it is, without the object |
| 77 | `show_layer` | `how` (layers) | starts the layer picture and shows its layer; the kind says what it is added to |
| 78 | `hide_layer` | `how` (layers) | stops it and hides the layer |
| 79 | `change_cycle` | `which` `first` `last` `frames` | changes one of the two colour cycles of the background |
| 7A | `show_message` | `how` (message) `number` | a text in the window for messages |
| 7B | `wait_window` |  | until the windows have no order |
| 7C | `create_event` | `flags` (object) `set` (event) `entry` (entry) `group` (group) | as create, with a set of the events |
| 7D | `end_battle` ■ |  | what follows when one side is beaten |
| 7E | `fade_picture_out` | `frames` | the colours of the layer picture go to black |
| 7F | `stand_still` |  | sequence 0 of the sprite |
| 80 | `turn_colours` | `way` `places` `frames` | makes an object that turns the colours of the sprite |
| 81 | `end_colours` |  | ends the turning of the colours that turn_colours has begun |
| 82 | `turn_colours_step` ■ |  | what the object of turn_colours does |
| 83 | `copy_sprite` | `how` (flags) | a sprite that shows what that of the parent shows |
| 84 | `sprite_row` | `whose` (whose) `row` | another row of colours for a sprite; bit 7 of whose: its former one |
| 85 | `tint_colours` | `what` (tint) `frames` | fades colours of the picture |
| 86 | `start_swing` | `layers` `x` `y` `speed` | layers swing to and fro: x and y say how far; the upper byte of layers is the angle at which y begins |
| 87 | `end_swing` |  | they stop |
| 88 | `show_sprite` |  | the sprite is seen |
| 89 | `hide_sprite` |  | it is not |
| 8A | `fade_picture_in` | `frames` | the colours of the layer picture come from black |
| 8B | `set_layers` | `shown` `sum` | TM and TS, CGWSEL and CGADSUB |
| 8C | `thaw` |  | everything moves again |
| 8D | `freeze` |  | all objects that are there now stand still |
| 8E | `tint_layers` | `what` `how` | colours of the background go to another colour and back |
| 8F | `set_window` | `kind` | the registers of the windows, from a row of WindowKinds |
| 90 | `clear_window` |  | no windows |
| 91 | `nothing2` | `value` | nothing |
| 92 | `nothing3` | `value` | nothing |
| 93 | `nothing5` | `value` `value2` | nothing |
| 94 | `word_letters` ■ |  | what the object of show_word does |
| 95 | `make_word` |  | prepares the object that brings the letters |
| 96 | `show_word` | `unread` `number` `x` `y` | writes a word with letters that are objects |
| 97 | `end_word` |  | waits for it and takes it away |
| 98 | `show_bonus` |  | the word of the bonus that the fighter has won |
| 99 | `fixed_colour` | `way` `red` `green` `blue` | the fixed colour, with the colour sum unless bit 7 of way is set |
| 9A | `no_fixed_colour` |  | black |
| 9B | `light` | `way` (light) `speed` `colour` | light from above or below comes or goes; waits for it |
| 9C | `start_wave` | `layer` `way` `speed` `height` `length` | a wave runs through a layer |
| 9D | `end_wave` | `layer` | it ends |
| 9E | `sprite_depth` | `whose` (whose) `depth` | between which layers the sprite stands |
| 9F | `await_turn_end` |  | until no turn is under way |
| A0 | `event_over` |  | the event is over |
| A1 | `leave_battle` |  | the fighter goes, as script 2 of its set says |
| A2 | `follow_goals` | `from` (place) `way` (aim) `until` (until) `count` `list` (goals) | one goal after the other |
| A3 | `layer_fx` | `number` (fx) | one of the large effects on the layers |
| A4 | `show_puff` |  | the cloud in which a beaten monster goes |
| A5 | `take_parent` |  | has its parent back |
| A6 | `leave_parent` |  | the object does not move with its parent |
| A7 | `judge_hit` | `good` (script) | waits for the sequence, works the attack out and judges the press; a good one jumps |
| A8 | `wait_window_done` | `bits` | until one of these bits of windowDone is set |
| A9 | `nothing5b` | `value` `value2` | nothing |
| AA | `sound` | `request` `values` | any request to the sound |
| AB | `effect` | `number` (effect) | in the middle |
| AC | `effect_at` | `number` (effect) `pan` | with its place, 0 left, 255 right |
| AD | `nothing4` | `value` `value2` | nothing |
| AE | `effect2` | `number` (effect) | in the other two voices |
| AF | `effect2_at` | `number` (effect) `pan` | the same with its place |
| B0 | `song` | `number` (song) | with the full volume |
| B1 | `song_fade_in` | `number` (song) `time` `volumes` | a song that gets louder: 1/250 s for each step (lower half of the byte, 0 for none), volume at the start (lower half) and at the end (upper half) |
| B2 | `effects_stop` |  | the effects stop |
| B3 | `song_stop` |  | the song stops |
| B4 | `song_resume` | `time` `volumes` | the stopped song goes on, time and volumes as for song_fade_in |
| B5 | `effects_fade` | `time` `goal` | the effects go to this volume, 1/250 s for each step, 0: at once |
| B6 | `song_fade` | `time` `goal` | the song goes to this volume, as effects_fade |
| B7 | `sound_stop` |  | song and effects stop |
| B8 | `change_colour` | `frames` `place` `count` `list` (colours) | one colour of the sprite takes one value after the other |
| B9 | `change_colour_step` ■ |  | what the object of change_colour does |
| BA | `window_values` | `values` (words) | words for windowArgs from the second on |
| BB | `choose_target` | `rule` | the rules choose; the first target into v0 |
| BC | `bag_thing` | `thing` | into the bag, or out of it when negative; result in v2 |
| BD | `bag_special` | `thing` | the same for the special things |
| BE | `coins` | `amount` | gives or takes coins; v2 is not 0 when it does not go in full |
| BF | `sprite_colours` | `whose` (whose) `distance` | other colours for a sprite: a distance in E5 |
| C0 | `start_cycle` | `how` `row` `from` `rows` | a colour cycle |
| C1 | `bag_equipment` | `thing` | as bag_thing, for what is worn |
| C2 | `raise_by_target` | `what` (raise) | the place or the goal higher by half the height of the fighter in v0 |
| C3 | `start_shape` | `kind` (shape) | the object shows a shape from now on |
| C4 | `end_shape` |  | it does not |
| C5 | `forget_shape` |  | the shape stays, without the object |
| C6 | `shape_values` | `values` (bytes) | the bytes of the shape, and shows it |
| C7 | `fade_in` | `step` | makes the picture light, by so many of the 15 units of light in a frame |
| C8 | `fade_out` | `step` | makes it dark, by so many halves of a unit |
| C9 | `load_ground` | `number` (ground) | another background; 255: that of the field |
| CA | `judge_defence` |  | the press of a member that is hit; when it was not hit the object ends and sets v15 of its parent to 1 |
| CB | `sprite_speed` | `speed` | how fast the sequences run: 0 and 1 as they are, 2 twice, 3 four times, 4 eight times as fast |
| CC | `judge_prepare` |  | the press while a spell begins |
| CD | `judge_end` |  | the press at the end of a spell |
| CE | `judge_press4` | `back` `start` `good` `good_end` `end` `other` (script) | four limits, from so many frames back on; without a good press it jumps |
| CF | `judge_press2` | `back` `start` `end` `other` (script) | the same with two |
| D0 | `judge_within` | `frames` `other` (script) | gives the player so many frames |
| D1 | `start_clock` |  | the clock of the presses |
| D2 | `judge_many` | `frames` | the frames since start_clock; result in v2 |
| D3 | `count_turns` | `frames` `most` | how often the cross changes in this time; result in v2 |
| D4 | `hold_button` | `limit1` `limit2` `limit3` `limit4` `frames` | how long a button is held; v2 is the button, 0 when it was let go, $FFFF when none was down; v4 is how many limits were passed |
| D5 | `join_monster` | `how` (join) `monster` (monster) `unread` | the object is a monster of the battle, in the first free one of six places |
| D6 | `leave_monster` |  | it is not any more |
| D7 | `level_up` ■ |  | the screen of new levels |
| D8 | `take_target_at` | `last` (script) | battleTargets at the place v2 (0, 1, 2 ...) into v0; behind the last it jumps |
| D9 | `run_away` ■ |  | the party runs away |
| DA | `create_here` | `flags` (object) `script` (script) `group` (group) | makes an object with a script of this one; `child` has no effect here |
| DB | `create_by_variables` | `table` (sets) `variable` (var) | makes an object: v0 = set, the variable = its script |
| DC | `number_colours` |  | the second row of colours for the numbers |
| DD | `start_line_colours` | `band` `length` `colour` `lines` `times` | another colour on each line; waits for it |
| DE | `end_line_colours` |  | it ends |
| DF | `freeze_fighters` |  | the fighters stand still, everything else goes on |
| E0 | `bag_thing_of_first` |  | as bag_thing, with v0 |
| E1 | `call_event` | `set` (event) `entry` (entry) | a script of the events |
| E2 | `return_event` ■ |  | back into this bank |
| E4 | `change_list` |  | from the sprites in front to those behind, or back |
| E5 | `hold_cycles` | `on` | the colour cycles stand still or go on |
| E6 | `revive_members` |  | beaten members stand up with 1 HP |
| E3 00 | `mix_rows` | `steps` `frames` `row1` `row2` `to` `first` `last` | a row of colours goes from one of the packed rows to another |
| E3 01 | `play_rows` | `list` (rows) `count` `to` `first` `last` | one packed row after the other, each for its frames |
| E3 02 | `turn_row` | `frames` `row` `first` `last` | turns the colours of a row, with bit 7 the other way |
| E3 03 | `mix_sprite_rows` | `steps` `frames` `row1` `row2` `first` `last` | the same as mix_rows for the colours of the object's sprite |
| E3 04 | `end_rows` |  | ends what turn_row has begun |
| E3 05 | `freeze_others` | `off` | 0: the other objects stand still; else they go on |
| E3 06 | `play_rows2` | `list` (rows) `count` `to` `first` `last` | as play_rows, among the second objects |
| E3 07 | `roll_in` | `way` `picture` `row` `to` | a picture comes into the first layer, column by column; the object stands on it |
| E3 08 | `create_parade` | `flags` (object) `set` `entry` (entry) `group` (group) | as create, with a set of the parade |
| E3 09 | `if_right_of` | `x` `to` (script) | jumps when the object is at this place or right of it |
| E3 0A | `wait_left` | `x` | until it is there or left of it |
| E3 0B | `wait_right` | `x` | until it is right of it |
| E3 0C | `wait_up` | `y` | until it is there or above it |
| E3 0D | `mix_colours` | `steps` `frames` `colour1` `colour2` | the colours of the first row go from a mix with one colour to a mix with the other |
| E3 0E | `set_row` | `from` `to` | a packed row at once |
| E3 0F | `random_place` |  | one of 32 places |
| E3 10 | `send` | `from` `vram` `length` | sends pictures: all three without their lower byte |
| E3 11 | `wait_buttons` |  | $B4 frames; the object ends unless the player holds B, Y and up all the time |
| E3 12 | `write` | `number` `at` `look` `frames` | writes a word letter by letter on layer 3 |
| E3 13 | `wait_song` |  | until the song is over |

| Type | Words |
|---|---|
| place | one of `screen`, `stand`, `target`, `parent`; and any of `x`, `y`, `height` |
| path | one of `screen`, `stand`, `target`, `parent`; and any of `on` |
| until | any of `x`, `y`, `height`, `ground`, `frames` |
| axes | any of `x`, `y`, `height`, `slow`, `reached` |
| speeds | any of `x`, `y`, `height`, `speed`, `goal`, `change` |
| aim | one of `flat`, `space`, `jump`, `dip`, `leap` |
| object | any of `moves`, `turn`, `hit` |
| battle | any of `over`, `side_beaten`, `white`, `demo`, `frozen`, `reactions`, `hit3`, `hit2`, `hit1`, `amount`, `choosing`, `turn`, `event_over`, `light` |
| group | one of `first`, `second`, `third`; and any of `child` |
| sequence | `s0` to `s15`; and any of `loop`, `stopped`, `mirrored` |
| turned | `s0` to `s15`; and any of `mirrored` |
| whose | one of `own`, `target`, `parent`, `all`; and any of `back` |
| lend | any of `members`, `monsters`, `target`, `by_number`, `at_once` |
| end | one of `wipes`, `again`, `stopped`, `stays` |
| message | one of `action`, `monster`, `party`; and any of `two_lines`, `low`, `same_window` |
| tint | one of `picture`, `sprite`, `layer`; and any of `back`, `half` |
| raise | one of `place`, `place1`, `goal`; and any of `half` |
| shape | one of `none`, `points1`, `points2`, `circle`, `circle4`, `corners`, `ellipse`, `arc`, `arc8`, `beam`, `low_circle`; and any of `second`, `kept` |
| layers | one of `plain`, `with_all`, `on_sprites`, `on_all`; and any of `layer2`, `layer3`, `clipped`, `keep` |
| light | one of `above_comes`, `above_goes`, `below_comes`, `below_goes` |
| flags | any of `used`, `behind`, `seen`, `copy`, `square16`, `square8`, `still` |
| flags2 | any of `first`, `copying`, `ended`, `loops`, `stopped`, `colours`, `keep`, `kept` |
| join | any of `starts`, `own_script` |
| fx | `star_fall`, `ball_of_light`, `meteor`, `circle`, `nothing4`, `star_shrinks`, `floors`, `turned_ground`, `light_column`, `ray`, `rays`, `second_ground`, `rewards`, `ground_at`, `lines`, `monster_layers`, `last_battle`, `shapes`, `star_turns`, `star_jumps`, `fade_pictures`, `nothing21` |

<!-- end of the commands -->
