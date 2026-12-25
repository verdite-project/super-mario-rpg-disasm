# Texts, windows, world map and pictures of the pages and scenes

What bank C3 and the title show, as files below `assets/menu/`. The programs are described in [../menu.md](../menu.md) and [../scenes.md](../scenes.md). `tools/formats/menu/` writes the files and
builds them back: 64 ranges of the ROM and 102 packed blocks, which it hands to the codec `packed` ([README.md](README.md)).

```sh
python tools/formats/menu/cli.py extract
python tools/formats/menu/cli.py verify        # there and back in a fresh directory, compared with the ROM
python tools/formats/menu/cli.py stats         # every range and block with address, size and file
python tools/formats/menu/selftest.py errors   # mistakes that are refused
python tools/formats/menu/selftest.py screens  # pictures made from the files, against the video memory of the running game
python tools/formats/menu/selftest.py explanations   # the small letters: all 283 explanations of things and spells, as the running game writes them
python tools/formats/menu/selftest.py play build/menu-play     # an edited game against the edited files
```

| File | What | In the ROM |
|---|---|---|
| `texts.txt` | labels of all pages, texts of the lessons | `FE:EF00`, `F000` |
| `windows.txt` | windows, labels, places of the hand, letters for a name | tables in bank C3 |
| `lessons.txt` | scripts of the lessons | `C3:DE78`, `DE82` |
| `world.txt`, `names.txt` | areas, points and ways of the world map; names of the points | `FE:F700-FBAF`, `FD00-FF20` |
| `course.txt` | course of the mine cart | `MineCart014`, `004`, `005` |
| `letters.txt` | width and picture of the letters of the pages, and of the small ones of the explanations | `E4:9300-9FFF`, `F7:D800` |
| `colours.txt` | colours of pages and scenes; of the title (`FF:0000`), of the second row for letters (`FD:FF20`) | packed blocks |
| `objects/opening.txt`, `last.txt` | motions and poses of the objects of two scenes | `TitleScreen017`, `Picture000` |
| `maps/*.txt` | 46 tile maps | packed blocks |
| `tiles/*.png` | 36 pictures of tiles | packed blocks, `C3:F400`, `F800`, `FF:F800` |

The head of each file explains it. `;` begins a remark; an error names file and line. A longer text moves what follows it, also in the ROM; the build says so when a bank is full.
Descriptions of things and spells, names, and the goods of the shops are in the tables of the battle ([battle-data.md](battle-data.md)).

## Texts

`[4C]` is a number of a text, hexadecimal; `[number number]` a text that several numbers show. A label is one line and must end before the edge of its map. Only the lessons show texts of several
lines: a new line in the file is a new line in the window, `{button}` waits for a button, `{clear}` goes on in an empty line, `{button_clear}` does both. `{XX}`, `{20}` to `{9F}`, is a letter that has no
sign in the file; other numbers are refused, because the game takes them for codes and goes wrong. The labels have the letters of the pages (`letters.txt`, `menu`), the lessons those of the texts of
the field ([text.md](text.md)).

Names of the world map in `names.txt` have the numbers of the points that show them: `[8]`. `[8 end of 2]` shows only the end of another name; the ROM does this where one name ends like another. When
the first of them is changed, write the second one as a text of its own. A space is 3 points wide, every other letter one point more than its width in `assets/text/`. There is room for 128 points.

## Letters

`[menu 41]` or `[small 41]` with the number of the letter in the texts, `width N` in dots, then 12 or 8 lines of 8 signs: `.` nothing, `#` the letter, `+` and `o` the two other colours. A letter of a page always takes 8 dots and
stands in their middle, so its width moves only the picture; behind a small letter the next one begins `width` dots further. The game adds the dark edge. The letters of the field are in `assets/text/` ([text.md](text.md)).

## Windows

```
[NameWindows]                              ; a table of bank C3
window frame 2,1  size 28x8                ; map, column, row, size in letters
label page 5,9  text 4C                    ; the text is a number of texts.txt
```

`page` is the map with the letters, `frame` the one with the windows; `bag` and `members`, with their frames, are larger than the picture and slide; `box` counts from a place that the code gives. Tables of numbers are heights
or lines for the hand, in points. A table keeps its number of entries: the code knows it.

## Lessons

`lesson N NAME` says where the script of each of the five numbers begins (two of them share one); a label is a name with a colon. Buttons are `up`, `down`, `a` and so on.

| Command | |
|---|---|
| `open_window LINE`, `close_window` | the window; the line of the picture where it is |
| `text NN` | starts a text |
| `await_and_press KEYS` | waits for exactly these keys, and the menu gets them |
| `await KEYS` | the same, and the menu does not see them |
| `press KEYS` | the menu gets them at once |
| `pause N` | frames |
| `show_figure`, `move_figure`, `hide_figure`, `set_flags`, `clear_flags` | a figure in front of the menu |
| `await_text` | waits until the text is written |
| `await_text_and_button` | the same, and then until A, B or Y is pressed |
| `line N` | puts the hand of the menu on a line |
| `end` | the player has the menu |

## World map

An `area` has the number of its tile map (`maps/world_area_N.txt`), a shift of the picture and a count of points; the points stand in order, so the first area has the first ones.

| Line of a point | |
|---|---|
| `at x,y` | on the picture, 128,128 in the middle of the map |
| `shown FLAG` | the point is there when this flag of the scripts is set: `f7065.1` is bit 1 of the cell 7065 |
| `event N` | the script that a button starts, hexadecimal |
| `leads N if FLAG` | instead of it: the point of another area |
| `right`, `down`, `left`, `up` | `N if FLAG`: a neighbour in the same area. The way back is a line of the other point |
| `great x,y` | the place on the great map of the menu and the flight |

Dots of a way are drawn between the two points, whatever lies there. Point 55 and area 10 are without use; so is `maps/world_unread.txt`, which nothing reads. A new point needs a name in `names.txt`.

## Mine cart

Parts 1 and 3 are maps of 64 x 64 fields in `maps/cart_rails_1.txt` and `3`; a field is 2 x 2 tiles of `maps/cart_fields.txt`, and its **number** tells the program what the rails do, not its picture. `course.txt` has eight
mushrooms of each. For parts 2 and 4 it has `end`, the things by the place of the cart, and lists of the 16 screens in `maps/cart_screens.txt`.

## Pictures

A picture of tiles has the 256 colours it is shown with, and each tile uses one row of 16 of them. A paint program must keep the colours in their order. Which row is meant comes from the tile map; the row in the picture serves
for looking only. A mistake is refused with the place of the tile. The colours themselves are changed in `colours.txt`: `#RRGGBB`, of which the console keeps five bits each.

A cell of a tile map is `0A35h-`: number of the tile (hexadecimal, 3 digits), row of colours, how it is turned (`-`, `h`, `v`, `b` for both), then `!` when it is in front of the sprites, else `-`. Maps of mode 7 and of fields have numbers only.

A motion in `objects/` is a list `show POSE FRAMES`; a pose is a list of sprites with place, tile, row, turning and size, 128 at most.

## Unread

No instruction has an address in these ranges and no table leads there; `filler` lines in `db/seeds.txt` give them up as room: `C3:E257-F3FF`, `F7C0-F7FF`, `FC40-FFFF`, `FD:FF58-FFFF`, `FE:F603-F6FF`,
`F770-F7FF`, `FBB0-FCFF`, `FF21-FFFF`. They hold `$00` or `$FF`; `FE:FBB0` and `FF21` also 81 other bytes.

In front of `FD:FF58` stands something that is read, though no instruction has its address: the arrow for the button (`C0:68A5`) takes three colours for each of its eight pictures from `FD:FF28-FF57`, by an index. The first twelve of these 24 colours are the end of the row `labels` in `colours.txt`.

## Limits

- A block that is packed keeps its unpacked size: pictures and maps cannot get larger, texts, names, lessons and the course can.
- `maps/flight_land.txt`: the right half is never read.
- The palettes of `tiles/` show one of the ways a picture is seen; the title mixes colours while it runs.
