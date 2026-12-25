# Commands of the scripts of the field

Made by `python tools/formats/script/cli.py docs` from `tools/formats/script/commands.txt`. The languages, the memory and how to change a script: [script.md](../script.md).
`python tools/formats/script/cli.py uses NAME` lists the scripts that have a command.

A command is a code of one byte (behind `FD`: of two) and its values, one behind the other; several values can share a byte or a word, and then their bits are given.
What stands in [ ] may be left out: a word alone sets its bit, `[name=type]` is written as `name=value` when it is not 0.
The words `w` lie at `40:3000 + 2n` and are called `7000` and on; `result` is the word of the place of the event, or `700C` for the scripts of objects.

| Type of a value | |
|---|---|
| n, n2 | a number of one byte, of two bytes |
| x, x2 | the same, written `$1F` |
| s, s2 | a number with a sign |
| label | a label of the same bank |
| obj | an object: `hero`, `camera`, `thing5`, a member by its name, or a number |
| obj8 | an object; `squares` behind it asks for squares instead of pixels |
| var | a word: `w7000` to `w71FE` |
| byte | a byte: `b70A0` to `b719F` |
| flag | a flag: `f7040.0` to `f709F.7` |
| code | a number that lies in the code of the command |
| item, song, effect, map, text | their numbers, or a name of `names.txt` |
| event, action | number of an event, of a script of objects |
| bit | a word that may stand there or not |

An event gives commands to an object with one of these heads; the lines behind it, indented, are commands of the scripts of objects:

| In a script file | Stored | What it does |
|---|---|---|
| `act OBJECT:` | object, length | the object runs them; the event goes on at once |
| `act OBJECT, wait:` | object, length and bit 7 | the event goes on when the object is done |
| `act_after OBJECT:` | object, `F0`, length | the same, but behind what an event told the object before |
| `act_drop OBJECT:` | object, `F1`, length | what an event told the object before is dropped |

## Commands of the events

| Code | In a script file | Handler | Uses | What it does |
|---|---|---|---|---|
| 30 | `freeze` | `C0:416B` | 45 | the members, the layers and all objects of the map stop their own scripts (40:2006 bit 6) |
| 31 | `unfreeze` | `C0:4175` | 37 | the objects that `freeze` stopped go on |
| 32 | `if_hidden` who (obj), to (label) | `C0:4184` | 92 | jumps when the object is not shown (+07 bit 7) |
| 33 | `if_acting` who (obj), to (label) | `C0:4197` | - | jumps when a script from an event or from `run` is on the object (+30 bit 7) |
| 34 | `pad_script` mask (x) | `C0:41BF` | 161 | the buttons that count from now on (00:3113), $FF when the event ends |
| 35 | `pad_player` mask (x) | `C0:41CA` | 114 | the buttons the player has at all (00:3112) |
| 36 | `member` who (obj, bits 0-5), [joins: bit 7] | `C0:41D5` | 14 | the member comes, or leaves |
| 37 | `count_members` | `C0:422F` | 6 | result = number of members |
| 38 | `member_at` place (obj) | `C0:423C` | 3 | result = number of the member who walks at this place: `first`, `second` or `third` |
| 39 | `if_standing_on` what (obj), to (label) | `C0:4266` | 1 | jumps when the hero stands on the object |
| 3A | `if_near` a (obj), b (obj), distance (x2), to (label) | `C0:427F` | 5 | jumps when the two are not further apart than this on the ground, 16 to a pixel |
| 3B | `if_near_height` a (obj), b (obj), distance (x2), to (label) | `C0:42AF` | 1 | the same with the heights |
| 3C | `if_facing` a (obj), b (obj), angle (n), to (label) | `C0:4308` | - | jumps when a looks at b, not further aside than this, 256 to a turn |
| 3D | `if_hero_jumping` to (label) | `C0:4358` | 100 | jumps when the hero is in the air |
| 3E | `create_at` kind (n), where (obj), to (label) | `C0:437A` | 126 | makes a new object (record kind of DD:B000) where another one is; jumps when there is no room |
| 3F | `create` kind (n), to (label) | `C0:43E7` | 47 | makes a new object at the first place; jumps when there is no room |
| 40 | `start` event (event, bits 0-11), [leave: bit 13], [place=n, bits 14-15], [rest12: bit 12] | `C0:446E` | 181 | an event runs beside this one, in one of three places (0 to 2); `leave`: it ends with the map |
| 41 | `if_third` to (label) | `C0:44C2` | 2 | jumps when this event runs in the third place, which a touched object or floor uses while another event has the control |
| 42 | `if_from` a (label), b (label) | `C0:44D6` | 27 | jumps to a or b by bit 2 or bit 3 of the flags of the place of this event; nothing in the field sets these bits |
| 44 | `timer` event (event, bits 0-11), [busy: bit 12], [always: bit 13], clock (n, bits 14-15) | `C0:456A` | 7 | the event starts when the word of the clock (701C to 7022) has come to 0; busy: also while another one has the control; always: the clock runs then, too |
| 45 | `timer_here` event (event, bits 0-11), [busy: bit 12], [always: bit 13], clock (n, bits 14-15) | `C0:456E` | 35 | as `timer`, but only on this map |
| 46 | `timer_off` clock (n) | `C0:4597` | 16 | the clock stops |
| 47 | `timer_on` clock (n) | `C0:45B1` | 4 | the clock goes on |
| 48 | `battle_for_object` | `C0:45CB` | - | a battle with the pack in 700E, on the ground of the object in 70A8 |
| 49 | `battle_for_hero` | `C0:45CB` | 16 | a battle with the pack in 700E, on the ground of the hero |
| 4A | `battle` pack (x2), ground (n) | `C0:4602` | 142 | a battle with this pack on this battlefield |
| 4B | `world_map` point (x2) | `C0:462F` | 37 | leaves for this point of the world map |
| 4C | `shop` shop (n) | `C0:465D` | 32 | the page of a shop (page 3 of bank C3) |
| 4E | `page_with` page (n), value (n) | `C0:467B` | 10 | a page of bank C3 with a value for it (00:0371) |
| 4F | `page` page (n) | `C0:4687` | 2 | a page of bank C3 |
| 50 | `give` thing (item) | `C0:46E8` | 83 | puts a thing into its bag; when that is full, page 5 comes, where the player may throw one away |
| 51 | `take` thing (item) | `C0:46F4` | 38 | takes one of them out of the bag |
| 52 | `coins_add` n (n) | `C0:4700` | 21 | up to 999 |
| 53 | `frogs_add` n (n) | `C0:470E` | 34 | the second kind of coins, up to 999 |
| 54 | `wear` who (obj), thing (item) | `C0:471C` | 2 | the thing goes to its place at the member and the old one into the bag |
| 55 | `count_room` | `C0:4722` | 4 | result = free places in the bag of the things to use |
| 56 | `hurt` who (obj) | `C0:4728` | 1 | the member loses `result` life, but keeps 1 |
| 57 | `flowers_sub` | `C0:472E` | - | the points for spells less `result`, not below 0 |
| 58 | `flowers_get` | `C0:4734` | - | result = the points for spells |
| 5B | `wait_page` | `C0:47D0` | 20 | waits while the menu is wanted that the player opens with X (00:3178) |
| 5C | `if_sword_seen` to (label) | `C0:47D9` | 1 | jumps when the game was once seen up to the scene of the sword (40:0FFE, kept with the saved games) |
| 5D | `touch_ground` | `C0:47EB` | 14 | 00:3177 = the object the hero stands on: its event for landing starts once more |
| 5E | `window_letters` | `C0:47FA` | 1 | starts the third window of the title (00:3197 = 1) |
| 5F | `window_outline` | `C0:4808` | 1 | makes an outline of the picture of the title in work RAM (00:3198 = 1) |
| 60, bit 23 = 0 | `say_at` text (text, bits 0-12), [close=n, bits 13-14], [wait: bit 15], row (n, bits 16-17), [frame: bit 21], [tall: bit 22], [rest12=x, bits 18-20] | `C0:481F` | 1450 | the same with the window above (row 0), in the middle (1) or below (2), and with or without a frame |
| 60, bit 23 = 1 | `say` text (text, bits 0-12), [close=n, bits 13-14], [wait: bit 15], who (obj, bits 16-21), [tall: bit 22] | `C0:481F` | 1267 | a text in a window with a frame, above or below, where the object is not; tall: three lines, else one; close: 0 the window stays, 1 it goes away at the end, 2 or 3 after 90 frames; wait: the event waits until the text ends |
| 61, bit 15 = 0 | `say_result_at` [close=n, bits 5-6], [wait: bit 7], row (n, bits 8-9), [frame: bit 13], [tall: bit 14], [rest0=n, bits 0-4], [rest10=n, bits 10-12] | `C0:4834` | 12 | as `say_at`, with the number of the text in `result` |
| 61, bit 15 = 1 | `say_result` [close=n, bits 5-6], [wait: bit 7], who (obj, bits 8-13), [tall: bit 14], [rest0=n, bits 0-4] | `C0:4834` | 3 | as `say`, with the number of the text in `result` |
| 62 | `say_on` text (text, bits 0-12), [close=n, bits 13-14], [wait: bit 15] | `C0:481F` | 64 | a text in the window of the last one, as it is |
| 63 | `say_on_result` [close=n, bits 5-6], [wait: bit 7], [rest0=n, bits 0-4] | `C0:4834` | 3 | as `say_on`, with the number of the text in `result` |
| 64 | `close_window` | `C0:48B5` | 100 | the text and its window go away |
| 65 | `wait_text` | `C0:48CB` | 108 | waits until the text has ended |
| 66 | `if_second` to (label) | `C0:496A` | 163 | jumps when the player did not choose the first answer |
| 67 | `if_choice` second (label), third (label) | `C0:4972` | 37 | jumps for the second and for the third answer |
| 68 | `go_map` map (map, bits 0-8), x (n, bits 16-22), y (n, bits 24-30), z (n, bits 32-36), way (n, bits 37-39), [title: bit 11], [half: bit 31], [event: bit 15] | `C0:4991` | 565 | to a square of a map; way: direction; title: the name of the place is shown; event: the event of the map runs |
| 6A | `change` map (map, bits 0-8), change (n, bits 9-13), [wait: bit 14], [on: bit 15] | `C0:49C9` | 717 | a change of the picture of a map is done or taken back; it stays (bits from 40:3DA0) |
| 6B | `change_ground` map (map, bits 0-8), change (n, bits 9-14), [on: bit 15] | `C0:49F3` | 195 | a change of the ground of a map (bits from 40:3DB0) |
| 70 | `light` | `C0:4A15` | 77 | the picture gets light, 8 frames to a step |
| 71 | `light_wait` | `C0:4A15` | 595 | as `light`, and the event waits |
| 72 | `light_slow` speed (n) | `C0:4A39` | 32 | as `light`, with this speed |
| 73 | `light_slow_wait` speed (n) | `C0:4A39` | 7 | as `light`, with this speed, and the event waits |
| 74 | `dark` | `C0:4A15` | - | the picture gets dark, 8 frames to a step |
| 75 | `dark_wait` | `C0:4A15` | 30 | as `dark`, and the event waits |
| 76 | `dark_slow` speed (n) | `C0:4A39` | 28 | as `dark`, with this speed |
| 77 | `dark_slow_wait` speed (n) | `C0:4A39` | 50 | as `dark`, with this speed, and the event waits |
| 78 | `light_from` speed (n), colour (n) | `C0:4A1F` | 5 | the picture comes out of one colour |
| 79 | `dark_to` speed (n), colour (n) | `C0:4A1F` | 2 | the picture goes into one colour: 0 black, 1 blue, 2 red, 3 purple, 4 green, 5 light blue, 6 yellow, 7 white |
| 7A | `star_open` | `C0:4AA6` | 6 | light, through a star that grows |
| 7B | `star_close` | `C0:4ABB` | 6 | dark, by a star that shrinks |
| 7C | `circle_open` | `C0:4AD0` | 1 | light, through a circle that grows |
| 7D | `circle_close` | `C0:4AEB` | - | dark, by a circle that shrinks |
| 7E | `battle_dark` | `C0:4B00` | 2 | the sound and the picture in front of a battle, and waits |
| 7F | `wait_picture` | `C0:4B22` | 110 | waits until the picture is dark or light and all its effects have ended |
| 80 | `tint` red (n, bits 0-4), green (n, bits 5-9), blue (n, bits 10-14), layers (x, bits 16-18), [half: bit 22], [back: bit 21], [objects: bit 20], [sub: bit 23], [fade: bit 19], speed (n, bits 24-31), [wait: bit 15] | `C0:4B29` | 18 | adds a colour to the layers; fade: in steps of 2^speed frames |
| 81 | `blend` main (x), sub (x), math (x) | `C0:4BE3` | 18 | the layers of the main and the second picture and how they are added ($212C, $212D, $2131) |
| 82 | `blend_off` | `C0:4C11` | 10 | the layers are added as the map says |
| 83 | `flash` colour (n) | `C0:4C25` | 28 | the whole picture in one colour for 3 frames, colours as in dark_to |
| 84 | `mosaic` layers (x, bits 0-3), size (n, bits 4-7), speed (n, bits 8-13), [fade: bit 14], [wait: bit 15] | `C0:4C36` | 17 | big dots; fade: in steps of 2^speed frames |
| 87 | `circle_with` who (obj), size (n), speed (n) | `C0:4F27` | 5 | as `circle`, and it goes with the object |
| 88 | `tiles` from (n, bits 0-7), to (x, bits 8-17), frames (n, bits 18-22), [b23: bit 23], count (n, bits 24-30), [row: bit 31], last (n, bits 32-37), [half: bit 38], [b39: bit 39] | `C0:4CB1` | - | tiles that move: another record behind those of the map (7E:0100) |
| 89, bits 5-6 = 0 | `colours_turn` frames (n, bits 0-4), [once: bit 7], row (n, bits 8-11), last (n, bits 20-23), first (n, bits 16-19), [rest12=x, bits 12-15] | `C0:4CDC` | 1 | colours of a row go round: another record behind those of the map (7E:0158) |
| 89, bits 5-6 = 1 | `colours_run` frames (n, bits 0-4), [once: bit 7], row (n, bits 8-11), sets (n, bits 12-14), [b15: bit 15], first (n, bits 16-19), count (n, bits 20-23), set (n, bits 24-31) | `C0:4CDC` | - | some colours of a row come from one set after the other |
| 89, bits 5-6 = 2 | `colours_sets` frames (n, bits 0-4), [once: bit 7], row (n, bits 8-11), sets (n, bits 12-14), [b15: bit 15], set (n, bits 16-23) | `C0:4CDC` | - | a whole row comes from one set after the other |
| 89, bits 5-6 = 3 | `colours_fade` frames (n, bits 0-4), [once: bit 7], row (n, bits 8-11), sets (n, bits 12-14), [b15: bit 15], set (n, bits 16-23) | `C0:4CDC` | 111 | a whole row fades from one set to the next |
| 8A | `palette` row (n, bits 0-3), rows (n, bits 4-7), set (n, bits 8-15) | `C0:4E03` | 40 | rows + 1 rows of colours from the sets at F7:A000 |
| 8B | `colour_get` n (n) | `C0:4E23` | - | result = this colour of the picture |
| 8C | `colour_set` n (n) | `C0:4E3B` | - | this colour = result |
| 8D | `colours_add` first (n), count (n) | `C0:4E59` | - | count + 1 colours get lighter by the colour in `result` |
| 8E | `colours_sub` first (n), count (n) | `C0:4EC3` | - | count + 1 colours get darker by the colour in `result` |
| 8F | `circle` who (obj), size (n), speed (n) | `C0:4F30` | 30 | a circle around the object becomes so big |
| 90 | `song_as_loud` song (song) | `C0:5061` | 8 | plays a song, as loud as the last one was |
| 91 | `song` song (song) | `C0:507E` | 129 | plays a song with full loudness |
| 92 | `song_fade_in` song (song) | `C0:5090` | 7 | plays a song that gets louder |
| 93 | `sound_fade_out` | `C0:509C` | - | song and effects get quiet |
| 94 | `sound_stop` | `C0:50AB` | 10 | song and effects stop |
| 95 | `song_fade` time (n), to (n) | `C0:50B4` | 111 | the song goes to this loudness |
| 96 | `nothing96` a (n), b (n) | `C0:50C8` | - | no effect |
| 97 | `tempo` time (n), by (s) | `C0:50D7` | 17 | the song goes to another speed |
| 98 | `pitch` time (n), by (s) | `C0:50E9` | - | the song goes to another pitch |
| 9B | `effects_stop` | `C0:50FE` | 26 | the effects stop |
| 9C | `effect` sound (effect) | `C0:5104` | 798 | an effect of the sound |
| 9D | `effect_at` sound (effect), side (n) | `C0:5110` | 16 | an effect of the sound from a side: 0 left, 128 middle, 255 right |
| 9E | `effects_fade` time (n), to (n) | `C0:5122` | 39 | the effects go to this loudness |
| 9F | `nothing9f` a (n), b (n) | `C0:5136` | - | no effect |
| A0-A2 | `flag_set` flag (flag) | `C0:525A` | 1539 | the flag becomes 1 |
| A3 | `flag_set_result` | `C0:5260` | 7 | the flag with the number in `result` becomes 1 |
| A4-A6 | `flag_clear` flag (flag) | `C0:5266` | 1156 | the flag becomes 0 |
| A7 | `flag_clear_result` | `C0:526C` | 4 | the flag with the number in `result` becomes 0 |
| A8 | `byte_set` to (byte), n (n) | `C0:5278` | 589 | byte = n |
| A9 | `byte_add` to (byte), n (s) | `C0:527E` | 61 | byte + n; sets the status |
| AA | `byte_inc` to (byte) | `C0:5284` | 219 | byte + 1; sets the status |
| AB | `byte_dec` to (byte) | `C0:528A` | 37 | byte - 1; sets the status |
| AC | `result_set` n (x2) | `C0:5290` | 164 | result = n |
| AD | `result_add` n (x2) | `C0:5296` | 88 | result + n; sets the status |
| AE | `result_inc` | `C0:529C` | 52 | result + 1; sets the status |
| AF | `result_dec` | `C0:52A2` | 11 | result - 1; sets the status |
| B0 | `set` to (var), n (x2) | `C0:52BA` | 746 | word = n |
| B1 | `add` to (var), n (x2) | `C0:52C0` | 52 | word + n; sets the status |
| B2 | `inc` to (var) | `C0:52C6` | 57 | word + 1; sets the status |
| B3 | `dec` to (var) | `C0:52CC` | 27 | word - 1; sets the status |
| B4 | `result_from_byte` from (byte) | `C0:52D2` | 251 | result = byte |
| B5 | `result_to_byte` to (byte) | `C0:52D8` | 169 | byte = low byte of result |
| B6 | `result_random` below (n2) | `C0:52DE` | 32 | result = a random number from 0 to below - 1 |
| B7 | `random` to (var), below (n2) | `C0:52E4` | 13 | word = a random number from 0 to below - 1 |
| B8 | `result_add_var` by (var) | `C0:52EA` | 19 | result + word; sets the status |
| B9 | `result_sub_var` by (var) | `C0:52F0` | 26 | result - word; sets the status |
| BA | `result_from` from (var) | `C0:52F6` | 224 | result = word |
| BB | `result_to` to (var) | `C0:52FC` | 153 | word = result |
| BC | `copy` from (var), to (var) | `C0:5302` | 50 | the second word = the first |
| BD | `swap` a (var), b (var) | `C0:5308` | 14 | the two words change places |
| BE | `place_keep` | `C0:530E` | - | the second place (7016, 7018, 701A) = the first (7010, 7012, 7014) |
| BF | `place_back` | `C0:5314` | - | the first place = the second |
| C0 | `result_compare` n (x2) | `C0:5372` | 171 | sets the status from result - n |
| C1 | `result_compare_var` with (var) | `C0:5378` | 33 | sets the status from result - word |
| C2 | `compare` a (var), n (x2) | `C0:537E` | 39 | sets the status from word - n |
| C3 | `get_map` | `C0:5384` | 72 | result = number of the map |
| C4 | `get_x` who (obj8) | `C0:5393` | 31 | result = x of the object, 16 to a pixel, or its square |
| C5 | `get_y` who (obj8) | `C0:539C` | 23 | result = y of the object |
| C6 | `get_z` who (obj8) | `C0:53A5` | 29 | result = height of the object |
| C7 | `get_place` who (obj8) | `C0:53AE` | 39 | the first place = x, y, height of the object |
| C8 | `get_place2` who (obj8) | `C0:53B7` | 23 | the second place = x, y, height of the object |
| C9 | `get_way` who (obj) | `C0:53C0` | 20 | result = direction of the object: 0 to the right, then clockwise to 7 |
| CA | `pad_held` | `C0:53F3` | 48 | result = the buttons that are held: B, Y, A, X, up, down, left, right from bit 7 to 0 |
| CB | `pad_pressed` | `C0:53F8` | 79 | result = the buttons just pressed, bits as in `pad_held` |
| D0 | `goto_event` event (event2) | `C0:5421` | 376 | goes on with another event |
| D1 | `call_event` event (event2) | `C0:5440` | 533 | runs another event and comes back; one level only |
| D2 | `goto` to (label) | `C0:5456` | 1335 | goes on there |
| D3 | `call` to (label) | `C0:545D` | 339 | runs the commands there up to `return`; one level only |
| D4 | `repeat` times (n) | `C0:5474` | 156 | what follows up to `again` runs so many times more |
| D5 | `repeat_long` times (n2) | `C0:5483` | 2 | as `repeat`, with a word as the number |
| D6 | `repeat_var` times (var) | `C0:5492` | 25 | as `repeat`, with the number in a word less 1 |
| D7 | `again` | `C0:54A0` | 183 | back to behind `repeat` |
| D8-DA | `if_flag` flag (flag), to (label) | `C0:54B2` | 1835 | jumps when the flag is 1 |
| DB | `if_flag_result` to (label) | `C0:54C3` | 3 | jumps when the flag with the number in `result` is 1 |
| DC-DE | `if_not_flag` flag (flag), to (label) | `C0:54CA` | 641 | jumps when the flag is 0 |
| DF | `if_not_flag_result` to (label) | `C0:54D1` | 1 | jumps when the flag with the number in `result` is 0 |
| E0 | `if_byte` a (byte), n (n), to (label) | `C0:54D8` | 197 | jumps when byte = n; the status shows the byte |
| E1 | `if_not_byte` a (byte), n (n), to (label) | `C0:54E3` | 14 | jumps when byte is not n; the status shows the byte |
| E2 | `if_result` n (x2), to (label) | `C0:54EF` | 570 | jumps when result = n; sets the status from result - n |
| E3 | `if_not_result` n (x2), to (label) | `C0:5502` | 57 | jumps when result is not n; sets the status from result - n |
| E4 | `if_var` a (var), n (x2), to (label) | `C0:5509` | 122 | jumps when word = n; sets the status from word - n |
| E5 | `if_not_var` a (var), n (x2), to (label) | `C0:5510` | 93 | jumps when word is not n; sets the status from word - n |
| E6 | `if_no_bits` mask (x2), to (label) | `C0:5517` | 40 | jumps when result has none of these bits |
| E7 | `if_bits` mask (x2), to (label) | `C0:551E` | 123 | jumps when result has one of these bits |
| E8 | `if_random2` to (label) | `C0:5525` | 61 | jumps in one of two cases |
| E9 | `if_random3` a (label), b (label) | `C0:5542` | 37 | jumps to each of the two in one of three cases |
| EA | `if_equal` to (label) | `C0:555C` | 16 | jumps when the status says zero (Z) |
| EB | `if_not_equal` to (label) | `C0:5566` | 23 | jumps when the status does not say zero |
| EC | `if_not_below` to (label) | `C0:5570` | 120 | jumps when the status has the carry (C): not below in a comparison, over $FFFF in a sum |
| ED | `if_below` to (label) | `C0:557A` | 86 | jumps when the status has no carry |
| EE | `if_plus` to (label) | `C0:5584` | 7 | jumps when the status is not negative (N) |
| EF | `if_minus` to (label) | `C0:558E` | 5 | jumps when the status is negative |
| F0 | `wait` frames (n) | `C0:5598` | 3668 | waits; 0 is until the next frame |
| F1 | `wait_long` frames (n2) | `C0:55A1` | 20 | waits |
| F2 | `there` map (map, bits 0-8), who (obj, bits 9-14), [on: bit 15] | `C0:55B3` | 1077 | the object of this map is there from now on, or not (bits from 40:2D20) |
| F3 | `active` map (map, bits 0-8), who (obj, bits 9-14), [on: bit 15] | `C0:55D9` | 81 | as `there`, for the second row of bits (40:3D80), which only groups of kind 1 have |
| F4 | `there_on` | `C0:55FF` | 2 | the object in 70A8 is there on this map from now on |
| F5 | `there_off` | `C0:5605` | 10 | the object in 70A8 is not there on this map from now on |
| F6 | `active_on` | `C0:5620` | - | the object in 70A8, second row of bits: on |
| F7 | `active_off` | `C0:5626` | 7 | the object in 70A8, second row of bits: off |
| F8 | `if_there` map (map, bits 0-8), who (obj, bits 9-14), [on: bit 15], to (label, bits 16-31) | `C0:5641` | 207 | jumps when the object is there (with `on`), or when it is not |
| FB | `restart` | `C0:5716` | 53 | the event ends and page 10 of bank C3 loads the slot that was used last (C0:02CD): the way back after a lost battle |
| FC | `reset` | `C0:5724` | 2 | the game starts anew |
| FE | `return` | `C0:573D` | 2956 | back behind the call, or the end of the event |
| FF | `end` | `C0:5752` | 264 | the end of the event, also in a call |

No command, the event ends: `43`, `4D`, `59-5A`, `69`, `6C-6F`, `85-86`, `99-9A`, `CC-CF`, `F9-FA`.

## Commands of the events, second page: the byte `FD`, then the code

| Code | In a script file | Handler | Uses | What it does |
|---|---|---|---|---|
| FD 30 | `layers_free` | `C0:4254` | 132 | 00:3117 = 0: the layers follow the camera |
| FD 31 | `layers_own` | `C0:425D` | 162 | 00:3117 = 1: the layers do not follow the camera |
| FD 32 | `wait_acts` | `C0:417D` | 377 | waits until all objects this event has moved are done |
| FD 33 | `if_going` who (obj), to (label) | `C0:41A3` | 9 | jumps when the own script of the object goes on (+06 bit 5 clear) |
| FD 34 | `if_in_medium` who (obj), to (label) | `C0:41B1` | - | jumps when +0C of the object has bit 4 or 5 (see medium_slow, medium_20) |
| FD 3D | `if_jumping` who (obj), to (label) | `C0:4365` | 7 | jumps when the object is in the air (+0C bit 6) |
| FD 3E | `create_with_event` kind (n), event (event2), to (label) | `C0:43A7` | 6 | as `create`, and this event belongs to the object |
| FD 3F | `create_follow` kind (n), to (label) | `C0:43E1` | - | as `create`, and the object goes with the one in 70A8 |
| FD 40-42 | `touch_mode` mode (code) | `C0:44EC` | 80 | what a touched object may start while an event runs (00:3176) |
| FD 43 | `stop_4` | `C0:44F8` | 41 | the event of the first place beside the others ends |
| FD 44 | `stop_5` | `C0:44FC` | 10 | the event of the second place beside the others ends |
| FD 45 | `stop_6` | `C0:4500` | 13 | the event of the third place beside the others ends |
| FD 46 | `start_first` event (event2) | `C0:4512` | 37 | an event runs in the first place; the one that is there ends |
| FD 47 | `stop_first` | `C0:4537` | 13 | the events of the first and the third place end |
| FD 48 | `ways_open` | `C0:4559` | - | the ways out of the map work again (00:3114 = 0); one that was just touched is forgotten |
| FD 49 | `ways_shut` | `C0:4561` | 6 | the ways out of the map do not work |
| FD 4A | `page_save` | `C0:4699` | 4 | page 4 of bank C3: saving |
| FD 4B | `experience_give` | `C0:46A3` | 3 | the members get the experience that experience_begin has chosen; result = 1 when anybody has risen a level |
| FD 4C | `page_lesson` value (n) | `C0:46C3` | 3 | page 7 of bank C3: the menu shown by itself as a lesson, which one by the value |
| FD 4D | `page_star_piece` which (n) | `C0:46CD` | 14 | page 8 of bank C3: a star piece (1-7) joins the others; 8: the end of the story |
| FD 4E | `page_mine_cart` | `C0:46D7` | 2 | page 9 of bank C3: the ride in the mine cart |
| FD 4F | `page_cart_show` | `C0:46E1` | 1 | page 11 of bank C3: a part of the ride that plays by itself |
| FD 50 | `give_byte` | `C0:473A` | 19 | as `give`, the thing in 70A7 |
| FD 51 | `take_byte` | `C0:4740` | 1 | as `take`, the thing in 70A7 |
| FD 52 | `coins_add_result` | `C0:4746` | 9 | coins + result, up to 999 |
| FD 53 | `coins_sub_result` | `C0:4756` | 37 | coins - result, not below 0 |
| FD 54 | `frogs_add_result` | `C0:4766` | 5 | the second kind of coins + result |
| FD 55 | `frogs_sub_result` | `C0:4776` | 4 | the second kind of coins - result, not below 0 |
| FD 56 | `flowers_add_result` | `C0:4782` | 1 | the points for spells + result, up to the most |
| FD 57 | `flowers_most_add_result` | `C0:478E` | 16 | the most points for spells + result, up to 99 |
| FD 58 | `count` thing (item) | `C0:479A` | 29 | result = how many of them the bag has |
| FD 59 | `coins_get` | `C0:47A6` | 34 | result = coins |
| FD 5A | `frogs_get` | `C0:47AC` | 3 | result = the second kind of coins |
| FD 5B | `heal` | `C0:47B2` | 73 | all members have all their life |
| FD 5C | `flowers_fill` | `C0:47B8` | 73 | the points for spells = the most |
| FD 5D | `worn` who (obj), place (n) | `C0:47BE` | 6 | result = what the member wears: 0 weapon, 1 armor, 2 accessory |
| FD 5E | `count_byte` | `C0:47C4` | 7 | as `count`, the thing in 70A7 |
| FD 60 | `wait_button` | `C0:48D2` | 13 | waits until the text has waited for a button and got it |
| FD 61 | `wait_new_page` | `C0:48E3` | 96 | waits until the text begins a new page |
| FD 62 | `if_text` to (label) | `C0:4954` | 2 | jumps while a text runs |
| FD 64 | `experience_begin` | `C0:48F4` | 4 | for experience_give: notes the members and their levels; `result` = number of the entry of Battle_FieldExperience |
| FD 65 | `level_up` | `C0:4914` | 3 | the screen for new levels when the picture is dark |
| FD 66 | `picture` row (n), number (n) | `C0:4922` | 6 | puts a line of letters (0-5) over the map, from the row behind `row` on; then 6 frames |
| FD 67 | `parade` | `C0:4946` | 1 | the parade when the picture is dark |
| FD 88 | `tiles_stop` n (x) | `C0:4D12` | 28 | record n of the moving tiles stops; with bit 7 set: of the moving colours; $3F and $FF: the last record of each |
| FD 89 | `tiles_go` n (x) | `C0:4D12` | 12 | record n of the moving tiles or colours goes on |
| FD 8A | `tiles_drop` n (x) | `C0:4D12` | - | record n of the moving tiles or colours is taken away; right for the last record only ($3F, $FF): for another one MVN changes Y, and the event goes on at a wrong address |
| FD 8B | `tiles_once` n (x) | `C0:4D12` | - | record n of the moving tiles or colours goes to its end and stops |
| FD 8C | `colours_from` level (n, bits 0-5), frames (n, bits 6-15), rows (x, bits 16-23) | `C0:4FAA` | 1 | the colours of the objects come from this level (0 to 50; 50 is normal) |
| FD 8D | `wait_tiles` | `C0:4FD2` | 122 | waits until all records of the moving tiles have a new picture to show |
| FD 8E | `colours_to` level (n, bits 0-5), frames (n, bits 6-15), rows (x, bits 16-23) | `C0:4FD9` | 45 | all colours but these rows of the objects go to this level, 0 to 50 |
| FD 8F | `circle_state` n (n) | `C0:501E` | 5 | 1: the circle ends (00:31EE bit 1); 2: 00:3179 = 1; else: a circle in the middle of the picture |
| FD 90 | `song_replace` old (song), new (song) | `C0:5145` | - | from now on the second song plays instead of the first |
| FD 91 | `song_replace_off` | `C0:5158` | - | `song_replace` counts no longer |
| FD 92 | `map_song_off` | `C0:5161` | - | maps do not start their songs |
| FD 93 | `map_song_on` | `C0:516A` | - | maps start their songs again |
| FD 94 | `voices_mute` mask (x) | `C0:5173` | 8 | these voices of the song are silent |
| FD 95 | `wait_song_at` n (n) | `C0:517F` | - | waits until the song has come to this mark |
| FD 96 | `if_song_at` n (n), to (label) | `C0:518C` | - | jumps when the song has come to this mark or a later one |
| FD 97 | `if_song_not_at` n (n), to (label) | `C0:519C` | 19 | jumps when the song is at another mark |
| FD 98 | `leave_loops` n (x) | `C0:51AB` | - | the song leaves its loops |
| FD 99 | `song_resume` | `C0:51BA` | - | the song goes on, as loud as it was |
| FD 9A | `wait_song` | `C0:51D1` | - | waits until the song has ended |
| FD 9C | `effect2` sound (effect) | `C0:51D8` | 70 | an effect on the second pair of voices |
| FD 9D | `effect2_at` sound (effect), side (n) | `C0:51E4` | - | as `effect_at`, on the second pair of voices |
| FD 9E | `song_push` song (song) | `C0:51F6` | - | plays a song and remembers the old one |
| FD 9F | `song_pop` | `C0:5213` | 1 | back to the remembered song |
| FD A0 | `song8_load` | `C0:522A` | 1 | loads song 8 without playing it |
| FD A1 | `song8_back` | `C0:5230` | 1 | loads the old song again |
| FD A2 | `song_stop` | `C0:5236` | 25 | the song stops |
| FD A3 | `song_fade_out` | `C0:523C` | 10 | the song gets quiet |
| FD A4 | `song_slow` | `C0:5248` | 7 | the song gets slow |
| FD A5 | `song_normal_speed` | `C0:524E` | 1 | normal speed again |
| FD A6 | `song_restart` | `C0:5254` | - | the song begins again |
| FD A8-AA | `flag_flip` flag (flag) | `C0:5272` | 3 | the flag changes |
| FD AC | `get_saved` at (x2) | `C0:52A8` | 3 | result = the byte 7F:F800 + n of what a save holds |
| FD B0 | `result_and` n (x2) | `C0:531A` | 66 | result AND n; sets the status |
| FD B1 | `result_or` n (x2) | `C0:5320` | 10 | result OR n; sets the status |
| FD B2 | `result_xor` n (x2) | `C0:5326` | 20 | result XOR n; sets the status |
| FD B3 | `result_and_var` by (var) | `C0:532C` | 1 | result AND word; sets the status |
| FD B4 | `result_or_var` by (var) | `C0:5332` | 9 | result OR word; sets the status |
| FD B5 | `result_xor_var` by (var) | `C0:5338` | - | result XOR word; sets the status |
| FD B6 | `shift` what (var), by (s) | `C0:533E` | 32 | the word goes to the left by so many bits, with a number below 0 to the right |
| FD B7 | `result_random_var` below (var) | `C0:5344` | 1 | result = a random number from 0 to the word less 1 |
| FD B8 | `get_f8cd` | `C0:5363` | 5 | result = the word at 7F:F8CD |
| FD C4 | `to_places` | `C0:53C9` | 14 | the first place: squares become the middle of the square, 16 to a pixel |
| FD C5 | `to_squares` | `C0:53CF` | - | the first place: back to squares |
| FD C6 | `to_places2` | `C0:53D5` | - | the second place: squares to places |
| FD C7 | `to_squares2` | `C0:53DB` | 1 | the second place: places to squares |
| FD C8 | `ground_at` x (n), y (n) | `C0:53E1` | - | result = the word of the map for this square (7F:B000) |
| FD C9 | `ground_here` | `C0:53E7` | 2 | as `ground_at`, for the square in the first place |
| FD CA | `ground_here2` | `C0:53ED` | 1 | as `ground_at`, for the square in the second place |
| FD D0 | `goto_event_result` | `C0:5415` | 1 | goes on with the event with the number in `result` |
| FD F0 | `if_active` map (map, bits 0-8), who (obj, bits 9-14), [on: bit 15], to (label, bits 16-31) | `C0:567E` | 106 | as if_there for the second row of bits |
| FD F8 | `sword_scene` | `C0:569F` | 1 | the scene in which the sword falls into the castle, when the picture is dark; then map 010 |
| FD F9 | `extra_colours_on` | `C0:56B3` | 2 | the record of moving colours at 7E:01D8 starts |
| FD FA | `extra_colours_once` | `C0:56E1` | 2 | the record of moving colours at 7E:01D8 goes to its end and stops |
| FD FB | `figures_less` | `C0:56EE` | 24 | in every second frame only $400 bytes of the pictures of the objects go to the PPU, and changed tiles of the map only in these frames (7E:0248 = 1) |
| FD FC | `figures_all` | `C0:56F7` | 38 | the pictures of the objects and changed tiles of the map go to the PPU in every frame (7E:0248 = 0) |
| FD FD | `figures_off` | `C0:5700` | 15 | the pictures of the objects do not go to the PPU, and changed tiles of the map only in every second frame (7E:0248 = 2) |
| FD FE | `flip_3105` | `C0:5709` | 6 | 00:3105 changes between 0 and 1; C0:B451 reads it when it draws objects |

No command, the event ends: `35-3C`, `5F`, `63`, `68-87`, `9B`, `A7`, `AB`, `AD-AF`, `B9-C3`, `CB-CF`, `D1-EF`, `F1-F7`, `FF`.

## Commands for an object, in an event: the object (`00` to `2F`), then the code

| Code | In a script file | Handler | Uses | What it does |
|---|---|---|---|---|
| F2 | `own_script` script (action2) | `C0:3FB3` | 1808 | the object gets another script of its own (bank E1) |
| F3 | `own_script_wait` script (action2) | `C0:3FB3` | 590 | as `own_script`, and the event waits until this script ends |
| F4 | `run` script (action2) | `C0:3FFF` | 85 | a script of bank E1 runs on the object; then its own goes on |
| F5 | `run_wait` script (action2) | `C0:3FFF` | 18 | as `run`, and the event waits |
| F6 | `wait_own` | `C0:3FE9` | 64 | waits until the own script of the object has ended |
| F7 | `show_at_hero` | `C0:4085` | 29 | the object is shown at the place, height and direction of the hero |
| F8 | `show` | `C0:40F7` | 179 | the object is shown |
| F9 | `hide` | `C0:4102` | 573 | the object is not shown, and its own script stops |
| FA | `stop` | `C0:410A` | 460 | its own script stops |
| FB | `go` | `C0:413D` | 83 | its own script goes on, when it has not ended |
| FC | `touch_on` | `C0:414E` | 23 | the hero can touch it (+30 bit 4 clear) |
| FD | `touch_off` | `C0:4159` | 76 | the hero cannot touch it (+30 bit 4 set) |
| FE | `wait_act` | `C0:3FF4` | 59 | waits until the object has done what an event told it |
| FF | `drop_step` | `C0:4164` | 83 | the movement in which it is ends at once |

## Commands of the scripts of objects

| Code | In a script file | Handler | Uses | What it does |
|---|---|---|---|---|
| 00 | `show` | `C0:CE53` | 827 | the object is shown |
| 01 | `hide` | `C0:CE5D` | 1135 | the object is not shown |
| 02 | `steps_on` | `C0:CE65` | 131 | its feet move when it does |
| 03 | `steps_off` | `C0:CE6F` | 114 | its feet do not move |
| 04 | `steps_always` | `C0:CE77` | 632 | its feet move also when it stands |
| 05 | `steps_moving` | `C0:CE7F` | 320 | its feet move only when it moves |
| 06 | `face_keep` | `C0:CE87` | 564 | the picture keeps its direction, whichever way it goes |
| 07 | `face_free` | `C0:CE9A` | 479 | the picture has the direction of the movement again |
| 08 | `pose` a (x), b (x) | `C0:CEAF` | 3956 | a picture or a row of pictures: a bits 0-2 part, bit 3 single picture; b number, bit 7 mirrored (+10, +11) |
| 09 | `pose_off` | `C0:CEC4` | 1151 | back to the picture for standing |
| 0A | `touches_set` mask (x) | `C0:CECD` | 78 | what the object meets (+0A): bit 2 the ground of the map; the others kinds of objects |
| 0B | `touches_add` mask (x) | `C0:CED8` | 701 | sets some of the bits of `touches_set` |
| 0C | `touches_drop` mask (x) | `C0:CEE1` | 869 | clears some of the bits of `touches_set` |
| 0D | `row` row (n) | `C0:CEEC` | 10 | the row of colours, 0 to 7 |
| 0E | `row_add` n (n) | `C0:CF1B` | 29 | the row of colours goes on by n |
| 0F | `row_add_result` | `C0:CF21` | - | the row of colours goes on by `result` |
| 10 | `speed` n (n, bits 0-2), [walk: bit 6], [steps: bit 7] | `C0:CF37` | 5495 | the speed of the movement (walk), of the pictures (steps), or of both; bits 3 to 5 have no use |
| 11 | `bits_0d` n (x) | `C0:CF63` | - | the low four bits of +0D; nothing in the field reads them |
| 12 | `ground_mode` n (n) | `C0:CF72` | 58 | +0B bits 0-1: 0 stops at the ground, 1 waits like 0 only in the middle of a square, else goes on like 3, 3 goes through |
| 13 | `in_front` n (n) | `C0:CF81` | 375 | +08 bits 6-7, from 0 to 3: which of two objects is in front |
| 14 | `goes_with` n (n) | `C0:CF99` | 109 | +0E bits 0-3: 0 alone; to 10 the object so many places before it; 11 the first layer; 12 to 14 the members; 15 the object in 70AB |
| 15 | `bits_0c` n (x) | `C0:CFA8` | 4 | the low three bits of +0C; nothing in the field reads them |
| 20 | `motion` axes (x) | `C0:D130` | 301 | gives records for a motion to x (bit 0), y (bit 1) and height (bit 2), and takes the others away |
| 21 | `motion_off` | `C0:D18F` | 291 | takes all records of motions of the object away |
| 22 | `wait_motion` | `C0:D197` | - | waits until the object has none any more |
| 23 | `wait_motion_axes` axes (x) | `C0:D19B` | - | waits until the object has no motion on these axes any more |
| 24 | `motion_speed` x (s2), y (s2) | `C0:D1A8` | 138 | speed for x and y, and nothing else in these records |
| 25 | `motion_speed_z` speed (s2), pull (s2) | `C0:D1ED` | 186 | speed and change of the speed for the height |
| 26 | `motion_x` speed (s2, bits 0-15), pull (s2, bits 16-31), lead (n, bits 32-39), angle (n, bits 40-47), swing (x2, bits 48-63), damp (x2, bits 64-79), grow (s2, bits 80-95), turn (s2, bits 96-111), [mode=n, bits 112-114], [bit6: bit 118], [place: bit 119] | `C0:D211` | 55 | the whole record for x: speed and its change, in 256ths of a pixel; a swing: the sine of an angle that goes on by `turn` in each frame, times `swing`, which becomes swing * damp / 256 + grow; the swing is a speed, with `place` the distance from the middle. Nothing reads `lead`, `mode` and `bit6` |
| 27 | `motion_y` speed (s2, bits 0-15), pull (s2, bits 16-31), lead (n, bits 32-39), angle (n, bits 40-47), swing (x2, bits 48-63), damp (x2, bits 64-79), grow (s2, bits 80-95), turn (s2, bits 96-111), [mode=n, bits 112-114], [bit6: bit 118], [place: bit 119] | `C0:D211` | 54 | the whole record for y, as `motion_x` |
| 28 | `motion_z` speed (s2, bits 0-15), pull (s2, bits 16-31), lead (n, bits 32-39), angle (n, bits 40-47), swing (x2, bits 48-63), damp (x2, bits 64-79), grow (s2, bits 80-95), turn (s2, bits 96-111), [mode=n, bits 112-114], [bit6: bit 118], [place: bit 119] | `C0:D211` | 70 | the whole record for the height, as `motion_x` |
| 29 | `motion_to` who (obj) | `C0:D27D` | 3 | the motion aims at an object |
| 2A | `motion_aim` angle (n), turn (n), speed (x2) | `C0:D34F` | 3 | x and y go to the aim: angle at the start, how fast it turns, speed |
| 2B | `motion_aim_z` angle (n), turn (n), speed (x2) | `C0:D3B2` | 1 | as `motion_aim`, for the height |
| 2C | `motion_pull_x` by (s2) | `C0:D3E3` | - | x is pulled to the aim |
| 2D | `motion_pull_y` by (s2) | `C0:D3E3` | - | y is pulled to the aim |
| 2E | `motion_pull_z` by (s2) | `C0:D3E3` | - | the height is pulled to the aim |
| 2F | `motion_chase` who (obj), angle (n), turn (n), speed (x2), faster (s) | `C0:D414` | 1 | as motion_to and motion_aim, and the speed changes by `faster` |
| 30 | `motion_mark_x` by (s2) | `C0:D558` | - | +12 of the record for x = x of the object and this; nothing in the field reads it |
| 31 | `motion_mark_y` by (s2) | `C0:D567` | - | +12 of the record for y = y of the object and this; nothing in the field reads it |
| 32 | `motion_mark_z` by (s2) | `C0:D577` | - | +12 of the record for the height = height of the object and this; nothing in the field reads it |
| 33 | `motion_mark_at` x (n), y (n) | `C0:D59F` | - | +12 of the records = this square; nothing in the field reads it |
| 34 | `motion_mark_height` z (n) | `C0:D5D9` | - | +12 of the record for the height; nothing in the field reads it |
| 35 | `motion_word` axis (n), word (n) | `C0:D5F7` | 100 | word n of the record for this axis = result |
| 36 | `motion_stop` | `C0:D769` | 1 | the motions rest |
| 37 | `motion_go` | `C0:D786` | 1 | the motions go on |
| 3A | `if_near` who (obj), distance (x2), to (label) | `C0:D7A6` | 22 | jumps when the other object is not further away than this on the ground, 16 to a pixel |
| 3B | `if_near_height` who (obj), distance (x2), to (label) | `C0:D7D5` | 41 | the same with the heights |
| 3C | `if_facing` who (obj), angle (n), to (label) | `C0:D82F` | 2 | jumps when this object looks at the other one, not further aside than this, 256 to a turn |
| 3D | `if_hero_jumping` to (label) | `C0:D878` | 159 | jumps when the hero is in the air |
| 3E | `create_at` kind (n), where (obj), to (label) | `C0:D89A` | 37 | makes a new object (record kind of DD:B000) where another one is; jumps when there is no room |
| 3F | `create` kind (n), to (label) | `C0:D8F9` | 9 | makes a new object at the first place; jumps when there is no room |
| 40 | `step_right` | `C0:D997` | 43 | one square to the right |
| 41 | `step_down_right` | `C0:D997` | 249 | one square down and to the right |
| 42 | `step_down` | `C0:D997` | 64 | one square down |
| 43 | `step_down_left` | `C0:D997` | 288 | one square down and to the left |
| 44 | `step_left` | `C0:D997` | 20 | one square to the left |
| 45 | `step_up_left` | `C0:D997` | 195 | one square up and to the left |
| 46 | `step_up` | `C0:D997` | 40 | one square up |
| 47 | `step_up_right` | `C0:D997` | 277 | one square up and to the right |
| 48 | `step` | `C0:D997` | 76 | one square ahead |
| 4A | `step_higher` | `C0:D997` | 103 | one square higher |
| 4B | `step_lower` | `C0:D997` | 90 | one square lower |
| 50 | `walk_right` n (n) | `C0:D99B` | 56 | n squares to the right |
| 51 | `walk_down_right` n (n) | `C0:D99B` | 603 | n squares down and to the right |
| 52 | `walk_down` n (n) | `C0:D99B` | 102 | n squares down |
| 53 | `walk_down_left` n (n) | `C0:D99B` | 669 | n squares down and to the left |
| 54 | `walk_left` n (n) | `C0:D99B` | 34 | n squares to the left |
| 55 | `walk_up_left` n (n) | `C0:D99B` | 580 | n squares up and to the left |
| 56 | `walk_up` n (n) | `C0:D99B` | 112 | n squares up |
| 57 | `walk_up_right` n (n) | `C0:D99B` | 714 | n squares up and to the right |
| 58 | `walk` n (n) | `C0:D99B` | 76 | n squares ahead |
| 59 | `walk_result` | `C0:D9A1` | 12 | `result` squares ahead |
| 5A | `rise` n (n) | `C0:D99B` | 180 | n squares higher |
| 5B | `sink` n (n) | `C0:D99B` | 109 | n squares lower |
| 5C | `rise_result` | `C0:D9A1` | - | `result` squares higher |
| 5D | `sink_result` | `C0:D9A1` | - | `result` squares lower |
| 60 | `move_right` n (n) | `C0:D9AB` | 143 | n pixels to the right |
| 61 | `move_down_right` n (n) | `C0:D9AB` | 424 | n pixels down and to the right |
| 62 | `move_down` n (n) | `C0:D9AB` | 269 | n pixels down |
| 63 | `move_down_left` n (n) | `C0:D9AB` | 594 | n pixels down and to the left |
| 64 | `move_left` n (n) | `C0:D9AB` | 136 | n pixels to the left |
| 65 | `move_up_left` n (n) | `C0:D9AB` | 369 | n pixels up and to the left |
| 66 | `move_up` n (n) | `C0:D9AB` | 233 | n pixels up |
| 67 | `move_up_right` n (n) | `C0:D9AB` | 507 | n pixels up and to the right |
| 68 | `move` n (n) | `C0:D9AB` | 27 | n pixels ahead |
| 69 | `move_result` | `C0:D9BE` | 4 | `result` pixels ahead |
| 6A | `lift` n (n) | `C0:D9AB` | 312 | n pixels higher |
| 6B | `lower` n (n) | `C0:D9AB` | 376 | n pixels lower |
| 6C | `lift_result` | `C0:D9BE` | - | `result` pixels higher |
| 6D | `lower_result` | `C0:D9BE` | - | `result` pixels lower |
| 70 | `turn_right` | `C0:DA50` | 72 | looks to the right |
| 71 | `turn_down_right` | `C0:DA50` | 650 | looks down and to the right |
| 72 | `turn_down` | `C0:DA50` | 136 | looks down |
| 73 | `turn_down_left` | `C0:DA50` | 932 | looks down and to the left |
| 74 | `turn_left` | `C0:DA50` | 50 | looks to the left |
| 75 | `turn_up_left` | `C0:DA50` | 718 | looks up and to the left |
| 76 | `turn_up` | `C0:DA50` | 57 | looks up |
| 77 | `turn_up_right` | `C0:DA50` | 762 | looks up and to the right |
| 78 | `turn_to_hero` | `C0:DA58` | 104 | looks at the hero |
| 79 | `turn_side` | `C0:DA5D` | 6 | one step more towards the hero |
| 7A | `turn_random` | `C0:DAAC` | 84 | looks somewhere |
| 7B | `turn_by` n (n) | `C0:DAB1` | 178 | n eighths of a turn clockwise |
| 7C | `turn_result` | `C0:DAC1` | 64 | looks in the direction in `result` |
| 7D | `turn_to` who (obj) | `C0:DAD5` | 48 | looks at another object |
| 7E | `jump` speed (s2) | `C0:DB02` | 493 | jumps up with this speed, silently |
| 7F | `jump_sound` speed (s2) | `C0:DB1B` | 553 | as `jump`, with the sound when it is the hero |
| 80 | `walk_to` x (n), y (n) | `C0:DB34` | 421 | walks to a square |
| 81 | `walk_by` x (s), y (s) | `C0:DB40` | - | walks so many squares |
| 82 | `put_at` x (n), y (n) | `C0:DB6D` | 288 | is on this square at once |
| 83 | `put_by` x (s), y (s) | `C0:DB7B` | 4 | is at once so many squares further |
| 84 | `shift_by` x (s), y (s) | `C0:DBCB` | 32 | is at once so many pixels further |
| 87 | `put_on` who (obj) | `C0:DC29` | 37 | is where another object is |
| 88 | `walk_to_place` | `C0:DC66` | 19 | walks to the second place |
| 89 | `put_at_place` | `C0:DC75` | 10 | is at the second place |
| 8A | `put_at_square` | `C0:DCA4` | 8 | as `put_at_place`, when the second place holds squares |
| 90 | `fly_to` x (n), y (n), z (n) | `C0:DCBC` | 130 | goes to a square and height |
| 91 | `fly_by` x (s), y (s), z (n) | `C0:DCC8` | - | goes so many squares, to a height |
| 92 | `put_at_height` x (n), y (n), z (n) | `C0:DD1F` | 865 | is on this square and height |
| 93 | `put_by_height` x (s), y (s), z (s) | `C0:DD4C` | 21 | is at once so many squares further and higher |
| 94 | `shift_by_height` x (s), y (s), z (s) | `C0:DD86` | 263 | is at once so many pixels further and higher |
| 95-96 | `put_on_height_same` who (obj) | `C0:DDCC` | - | other codes of put_on_height, with the same handler |
| 97 | `put_on_height` who (obj) | `C0:DDCC` | 15 | is where another object is, also in height |
| 98 | `fly_to_place` | `C0:DDEB` | 10 | goes to the second place (squares and height) |
| 99 | `put_at_place_height` | `C0:DDFE` | 37 | is at the second place, also in height |
| 9A | `put_at_square_height` | `C0:DE16` | 13 | as `put_at_place_height`, when the second place holds squares |
| 9B | `effects_stop` | `C0:DE3F` | 28 | the effects of the sound stop |
| 9C | `effect` sound (effect) | `C0:DE47` | 189 | an effect of the sound |
| 9D | `effect_at` sound (effect), side (n) | `C0:DE55` | 4 | an effect of the sound from a side: 0 left, 128 middle, 255 right |
| 9E | `effects_fade` time (n), to (n) | `C0:DE69` | 3 | the effects go to this loudness |
| 9F | `nothing9f` a (n), b (n) | `C0:DE7F` | - | no effect |
| A0-A2 | `flag_set` flag (flag) | `C0:DF1A` | 329 | the flag becomes 1 |
| A3 | `flag_set_result` | `C0:DF20` | 3 | the flag with the number in `result` becomes 1 |
| A4-A6 | `flag_clear` flag (flag) | `C0:DF26` | 289 | the flag becomes 0 |
| A7 | `flag_clear_result` | `C0:DF2C` | 3 | the flag with the number in `result` becomes 0 |
| A8 | `byte_set` to (byte), n (n) | `C0:DF32` | 83 | byte = n |
| A9 | `byte_add` to (byte), n (s) | `C0:DF38` | - | byte + n; sets the status |
| AA | `byte_inc` to (byte) | `C0:DF3E` | 36 | byte + 1; sets the status |
| AB | `byte_dec` to (byte) | `C0:DF44` | 19 | byte - 1; sets the status |
| AC | `result_set` n (x2) | `C0:DF4A` | 60 | result = n |
| AD | `result_add` n (x2) | `C0:DF50` | 74 | result + n; sets the status |
| AE | `result_inc` | `C0:DF56` | 8 | result + 1; sets the status |
| AF | `result_dec` | `C0:DF5C` | 2 | result - 1; sets the status |
| B0 | `set` to (var), n (x2) | `C0:DF62` | 134 | word = n |
| B1 | `add` to (var), n (x2) | `C0:DF68` | 53 | word + n; sets the status |
| B2 | `inc` to (var) | `C0:DF6E` | 28 | word + 1; sets the status |
| B3 | `dec` to (var) | `C0:DF74` | 18 | word - 1; sets the status |
| B4 | `result_from_byte` from (byte) | `C0:DF7A` | 13 | result = byte |
| B5 | `result_to_byte` to (byte) | `C0:DF80` | 14 | byte = low byte of result |
| B6 | `result_random` below (n2) | `C0:DF86` | 35 | result = a random number from 0 to below - 1 |
| B7 | `random` to (var), below (n2) | `C0:DF8C` | - | word = a random number from 0 to below - 1 |
| B8 | `result_add_var` by (var) | `C0:DF92` | 3 | result + word; sets the status |
| B9 | `result_sub_var` by (var) | `C0:DF98` | 13 | result - word; sets the status |
| BA | `result_from` from (var) | `C0:DF9E` | 72 | result = word |
| BB | `result_to` to (var) | `C0:DFA4` | 62 | word = result |
| BC | `copy` from (var), to (var) | `C0:DFAA` | 6 | the second word = the first |
| BD | `swap` a (var), b (var) | `C0:DFB0` | 3 | the two words change places |
| BE | `place_keep` | `C0:DFB6` | 2 | the second place (7016, 7018, 701A) = the first (7010, 7012, 7014) |
| BF | `place_back` | `C0:DFBC` | - | the first place = the second |
| C0 | `result_compare` n (x2) | `C0:DFEC` | 50 | sets the status from result - n |
| C1 | `result_compare_var` with (var) | `C0:DFF2` | 18 | sets the status from result - word |
| C2 | `compare` a (var), n (x2) | `C0:DFF8` | 19 | sets the status from word - n |
| C3 | `get_map` | `C0:DFFE` | 32 | result = number of the map |
| C4 | `get_x` who (obj8) | `C0:E00B` | 20 | result = x of the object, 16 to a pixel, or its square |
| C5 | `get_y` who (obj8) | `C0:E014` | 11 | result = y of the object |
| C6 | `get_z` who (obj8) | `C0:E01D` | 30 | result = height of the object |
| C7 | `get_place` who (obj8) | `C0:E026` | 10 | the first place = x, y, height of the object |
| C8 | `get_place2` who (obj8) | `C0:E02F` | 42 | the second place = x, y, height of the object |
| C9 | `get_way` who (obj) | `C0:E038` | 76 | result = direction of the object: 0 to the right, then clockwise to 7 |
| CA | `get_self` | `C0:E041` | 124 | result = the number of this object |
| D0 | `goto_script` script (action2) | `C0:E0A2` | 3 | goes on with another script of bank E1 |
| D2 | `goto` to (label) | `C0:E0C5` | 1176 | goes on there |
| D3 | `call` to (label) | `C0:E0CC` | 192 | runs the commands there up to `return`; one level only, and only in the own script of an object |
| D4 | `repeat` times (n) | `C0:E0DF` | 555 | what follows up to `again` runs so many times more |
| D6 | `repeat_var` times (var) | `C0:E0EF` | 58 | as `repeat`, with the number in a word less 1 |
| D7 | `again` | `C0:E0F9` | 609 | back to behind `repeat` |
| D8-DA | `if_flag` flag (flag), to (label) | `C0:E107` | 340 | jumps when the flag is 1 |
| DB | `if_flag_result` to (label) | `C0:E118` | - | jumps when the flag with the number in `result` is 1 |
| DC-DE | `if_not_flag` flag (flag), to (label) | `C0:E11F` | 169 | jumps when the flag is 0 |
| DF | `if_not_flag_result` to (label) | `C0:E126` | 2 | jumps when the flag with the number in `result` is 0 |
| E0 | `if_byte` a (byte), n (n), to (label) | `C0:E12D` | 77 | jumps when byte = n; the status shows the byte |
| E1 | `if_not_byte` a (byte), n (n), to (label) | `C0:E138` | 8 | jumps when byte is not n; the status shows the byte |
| E2 | `if_result` n (x2), to (label) | `C0:E144` | 450 | jumps when result = n; sets the status from result - n |
| E3 | `if_not_result` n (x2), to (label) | `C0:E157` | 48 | jumps when result is not n; sets the status from result - n |
| E4 | `if_var` a (var), n (x2), to (label) | `C0:E15E` | 63 | jumps when word = n; sets the status from word - n |
| E5 | `if_not_var` a (var), n (x2), to (label) | `C0:E165` | 11 | jumps when word is not n; sets the status from word - n |
| E6 | `if_no_bits` mask (x2), to (label) | `C0:E16C` | 2 | jumps when result has none of these bits |
| E7 | `if_bits` mask (x2), to (label) | `C0:E173` | 3 | jumps when result has one of these bits |
| E8 | `if_random2` to (label) | `C0:E17A` | 180 | jumps in one of two cases |
| E9 | `if_random3` a (label), b (label) | `C0:E197` | 63 | jumps to each of the two in one of three cases |
| EA | `if_equal` to (label) | `C0:E1B1` | 5 | jumps when the status says zero (Z) |
| EB | `if_not_equal` to (label) | `C0:E1BB` | 4 | jumps when the status does not say zero |
| EC | `if_not_below` to (label) | `C0:E1C5` | 38 | jumps when the status has the carry (C): not below in a comparison, over $FFFF in a sum |
| ED | `if_below` to (label) | `C0:E1CF` | 35 | jumps when the status has no carry |
| EE | `if_plus` to (label) | `C0:E1D9` | 4 | jumps when the status is not negative (N) |
| EF | `if_minus` to (label) | `C0:E1E3` | 8 | jumps when the status is negative |
| F0 | `wait` frames (n) | `C0:E1ED` | 7500 | waits; 0 is until the next frame |
| F1 | `wait_long` frames (n2) | `C0:E1F6` | 92 | waits |
| F2 | `there` map (map, bits 0-8), who (obj, bits 9-14), [on: bit 15] | `C0:E208` | 9 | the object of this map is there from now on, or not (bits from 40:2D20) |
| F3 | `active` map (map, bits 0-8), who (obj, bits 9-14), [on: bit 15] | `C0:E233` | - | as `there`, for the second row of bits (40:3D80), which only groups of kind 1 have |
| F4 | `there_on` | `C0:E265` | - | the object in 70A8 is there on this map from now on |
| F5 | `there_off` | `C0:E26B` | - | the object in 70A8 is not there on this map from now on |
| F6 | `active_on` | `C0:E28B` | - | the object in 70A8, second row of bits: on |
| F7 | `active_off` | `C0:E291` | - | the object in 70A8, second row of bits: off |
| F8 | `if_there` map (map, bits 0-8), who (obj, bits 9-14), [on: bit 15], to (label, bits 16-31) | `C0:E2AA` | 22 | jumps when the object is there (with `on`), or when it is not |
| FE | `return` | `C0:E300` | 822 | back behind the call; the end of a script from an event; the end of the own script |
| FF | `end` | `C0:E338` | 9 | the end of the own script |

No command, the script ends: `16-1F`, `38-39`, `49`, `4C-4F`, `5E-5F`, `6E-6F`, `85-86`, `8B-8F`, `CB-CF`, `D1`, `D5`, `F9-FC`.

## Commands of the scripts of objects, second page: the byte `FD`, then the code

| Code | In a script file | Handler | Uses | What it does |
|---|---|---|---|---|
| FD 00 | `shadow_on` | `C0:CFB7` | 124 | the object has a shadow (+0D bit 7) |
| FD 01 | `shadow_off` | `C0:CFC2` | 311 | the object has no shadow |
| FD 02 | `stands_on` | `C0:CFCD` | 340 | it stands on other objects and goes with them (+0C bit 7) |
| FD 03 | `stands_off` | `C0:CFDE` | 356 | it does not stand on other objects, and a jump ends (+0C bits 6 and 7 clear) |
| FD 04 | `bit_0e_4_on` | `C0:CFEC` | - | +0E bit 4; nothing in the field reads it |
| FD 05 | `bit_0e_4_off` | `C0:CFF7` | - | +0E bit 4 clear |
| FD 06 | `bit_0e_5_on` | `C0:CFFF` | - | +0E bit 5; nothing in the field reads it |
| FD 07 | `bit_0e_5_off` | `C0:D007` | - | +0E bit 5 clear |
| FD 08 | `bit_09_7_on` | `C0:D00F` | 6 | +09 bit 7: squares for the party only (`only_party`) stop it, too (C9:B838) |
| FD 09 | `bit_09_7_off` | `C0:D01A` | 1 | +09 bit 7 clear: these squares do not stop it |
| FD 0A | `turns_on` | `C0:D022` | 2 | it looks at the hero when the hero speaks to it (+08 bit 4) |
| FD 0B | `turns_off` | `C0:D02D` | 14 | it does not look at the hero when the hero speaks to it (+08 bits 3 and 4 clear) |
| FD 0C | `touch_on` | `C0:D035` | 145 | the hero can touch it (+30 bit 4 clear) |
| FD 0D | `touch_off` | `C0:D062` | 167 | the hero cannot touch it (+30 bit 4 set) |
| FD 0E | `cover_free` | `C0:D06D` | 36 | the map covers it as the place says (+09 bit 6) |
| FD 0F | `cover` n (n) | `C0:D07A` | 649 | +09 bits 4 to 6: how the map covers it, for good |
| FD 10 | `pictures_go` | `C0:D08E` | 1 | its pictures move (+12 bit 5 clear) |
| FD 11 | `pictures_stop` | `C0:D099` | 1 | its picture rests |
| FD 12 | `order_random` | `C0:D0A1` | 18 | +58 bits 6-7 = 0 or 1 in 40 of 100 cases each, or 2 in 20 |
| FD 13 | `medium_none` | `C0:D0CF` | 1 | +0C bits 3 to 5 clear |
| FD 14 | `medium_20` | `C0:D0DD` | 1 | +0C bit 5 (C0:1871) |
| FD 15 | `medium_slow` | `C0:D0E5` | 2 | +0C bit 4: it falls slowly |
| FD 16 | `ground_on` | `C0:D0F5` | 1 | its height follows the ground (+0B bit 3 clear) |
| FD 17 | `ground_off` | `C0:D100` | 32 | its height does not follow the ground (+0B bit 3) |
| FD 18 | `colours_own` | `C0:D10B` | 3 | the ground does not change its row of colours (+3C bit 6) |
| FD 19 | `objects_through` | `C0:D122` | 11 | other objects do not stop it (+0D bit 6) |
| FD 20 | `motion_to_square` x (n), y (n), z (n) | `C0:D2E4` | - | the motion aims at a square and height |
| FD 21 | `motion_to_place` | `C0:D2CA` | - | the motion aims at the second place |
| FD 22 | `motion_angle_place` | `C0:D48F` | - | the angle of the swing for x and y: towards the second place |
| FD 23 | `motion_angle` a (obj), b (obj) | `C0:D4E4` | - | the direction from one object to another |
| FD 24 | `get_angle` a (obj), b (obj) | `C0:D51C` | 17 | result = the direction from one object to another, 256 to a turn |
| FD 25 | `motion_angle_result` | `C0:D512` | 4 | the angle of the swing = result |
| FD 30-32 | `motion_mark` mark (code), x (s2), y (s2), z (s2) | `C0:D62D` | - | +12, +14 or +16 of the three records = place of the object and these; nothing in the field reads them |
| FD 33 | `motion_marks_z` a (n), b (n), c (n) | `C0:D6AA` | - | +12, +14 and +16 of the record for the height, so many squares higher; nothing in the field reads them |
| FD 34 | `motion_mark_place` | `C0:D6F5` | - | +12 of the records = the second place; nothing in the field reads them |
| FD 35 | `motion_mark_square` | `C0:D70D` | - | as `motion_mark_place`, when the second place holds squares; nothing in the field reads them |
| FD 3D | `if_jumping` who (obj), to (label) | `C0:D885` | 130 | jumps when the object is in the air (+0C bit 6) |
| FD 3E | `create_with_event` kind (n), event (event2), to (label) | `C0:D8C2` | 2 | as `create`, and this event belongs to the object |
| FD 3F | `create_follow` kind (n), to (label) | `C0:D8F3` | - | as `create`, and the object goes with the one in 70A8 |
| FD 9C | `effect2` sound (effect) | `C0:DE90` | 28 | an effect on the second pair of voices |
| FD 9D | `effect2_at` sound (effect), side (n) | `C0:DE9E` | - | as `effect_at`, on the second pair of voices |
| FD 9E | `effect_here` sound (effect) | `C0:DEB2` | 616 | an effect from the side where the object is on the picture |
| FD B0 | `result_and` n (x2) | `C0:DFC2` | 86 | result AND n; sets the status |
| FD B1 | `result_or` n (x2) | `C0:DFC8` | 18 | result OR n; sets the status |
| FD B2 | `result_xor` n (x2) | `C0:DFCE` | 5 | result XOR n; sets the status |
| FD B3 | `result_and_var` by (var) | `C0:DFD4` | 3 | result AND word; sets the status |
| FD B4 | `result_or_var` by (var) | `C0:DFDA` | - | result OR word; sets the status |
| FD B5 | `result_xor_var` by (var) | `C0:DFE0` | - | result XOR word; sets the status |
| FD B6 | `shift` what (var), by (s) | `C0:DFE6` | 4 | the word goes to the left by so many bits, with a number below 0 to the right |
| FD C4 | `to_places` | `C0:E069` | - | the first place: squares become the middle of the square, 16 to a pixel |
| FD C5 | `to_squares` | `C0:E06F` | - | the first place: back to squares |
| FD C6 | `to_places2` | `C0:E075` | - | the second place: squares to places |
| FD C7 | `to_squares2` | `C0:E07B` | 2 | the second place: places to squares |
| FD C8 | `ground_at` x (n), y (n) | `C0:E081` | - | result = the word of the map for this square (7F:B000) |
| FD C9 | `ground_here` | `C0:E087` | - | as `ground_at`, for the square in the first place |
| FD CA | `ground_here2` | `C0:E08D` | 2 | as `ground_at`, for the square in the second place |
| FD D0 | `goto_script_result` | `C0:E096` | - | goes on with the script with the number in `result` |
| FD F2 | `there_self_off` | `C0:E25E` | 74 | this object is not there on this map from now on |
| FD F3 | `active_self_off` | `C0:E284` | - | as `there_self_off`, for the second row of bits |

No command, the script ends: `1A-1F`, `26-2F`, `36-3C`, `40-9B`, `9F-AF`, `B7-C3`, `CB-CF`, `D1-F1`, `F4-FF`.
