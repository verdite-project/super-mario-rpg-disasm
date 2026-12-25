# Texts of the field

4,096 numbers, stored in the banks E2, E3 and E4, shown by module `text` (`C0:57FD-6953`, main processor). The texts of battles and of the pages of the menu are others.
How scripts show them: [script.md](../script.md).

```
python tools/formats/text/cli.py extract         ROM -> assets/text/
python tools/formats/text/cli.py verify          both ways, and the comparison with the ROM
python tools/formats/text/selftest.py errors     wrong edits and the messages for them
python tools/formats/text/selftest.py longer     longer texts in all blocks: every other text stays as it was
python tools/build.py --build-dir build/x --mod --assets DIR      a ROM from changed files
```

## How to change a text

`text/000.txt`, `200.txt` ... `E00.txt` have 512 numbers each.

```
=== $123 $125-$127
The first line,
 {answer}yes
 {answer}no{wait}{close}
```

- `=== $123 $125-$127` begins the text of these numbers; `=== $BFA-$BFF none` says that they have none. `=#` begins a remark.
- A new line of the file is a new line of the window. Behind `{wait_line}`, `{wait_page}` and `{page}` it says nothing: these codes begin a line or a page themselves.
- A text ends with `{end}` (waits for the button) or `{close}`. `{text $124}` inside a text: this number begins there.
- Every letter of the set is written as itself, the apostrophe as `'`, quotation marks as `“` and `”`. A space at the end of a line is `{space}`.
- Lines break by themselves in front of a word that does not fit into 28 columns of 8 pixels. Three lines fit into a tall window; a fourth scrolls.
- Words and runs of spaces are packed by the tool.
- Room for longer texts: 803 bytes for `$000-$7FF`, 3,371 for `$800-$BFF`, 24 for `$C00-$FFF`. Shorter texts of the same bank give more.

`words.txt` has the words for packing, `letters.txt` the picture and the width of each letter.

## Storage

| Where | |
|---|---|
| `E2:0000`, `E3:0000`, `E4:0000` | a word for each block of 512 texts: 4, 2 and 2; the first word is the length of this table |
| `F7:E000` | `TextOffsets`: a word for each text, from the start of its block |
| `E4:9000`, `E4:9100` | `TextWordOffsets`: 128 words, from `E4:9100` on; the words behind them, each with a 0 at its end |
| `E4:9280` | `TextLetterWidths`: a byte for each letter `$20-$9F`, in pixels; one more is left free |
| `F7:C000` | `TextLetters`: 48 bytes for each letter, 16 by 12 pixels with two bits: left half, then right half |

`C0:57FD` finds a text: it takes `number >> 9` off by the lengths of the three tables, so the number of blocks in a bank could change. All texts lie one behind the other in the order of their
numbers. 2,677 texts serve the 4,096 numbers; 886 numbers have no text: their offset leads to the end of their block.

## Codes

| Byte | In a file | |
|---|---|---|
| `00` | `{end}` | the text waits for the button and is at its end; it ends an inserted piece, too |
| `01` | new line | a new line |
| `02` | `{wait_line}` | waits for the button, then a new line |
| `03` | `{wait_page}` | waits for the button, then a new page |
| `04` | `{page}` | a new page at once |
| `05` | `{wait}` | waits for the button, then goes on |
| `06` | `{close}` | the end of the text at once |
| `07` | `{answer}` | one more answer. The answers are the last lines of the window, as many as there were codes; at the next `00`, `02`, `03` or `05` the player chooses |
| `08`, `09`, `0A` | spaces | 2, 3, 4 spaces |
| `0B n` | spaces | n spaces |
| `0C`, `0D n` | `{pause}`, `{pause n}` | 10 or n frames |
| `0E-17` | | the words 0 to 9 |
| `18`, `19` | `{name34}`, `{name35}` | the name of the member whose number is in `$34`, `$35`. Right for member 0 only: names are 10 bytes apart, `C0:6049` multiplies by 8 |
| `1A` | `{item}` | the name of the thing in `b70A7` |
| `1B` | `{nothing}` | nothing |
| `1C 00` | `{result}` | the word `result` of the event, up to three digits |
| `1C 01` | `{number}` | the word `w7024`, up to three digits |
| `1C 02` | `{time}` | the word `result` in 60ths of a second: minutes, seconds, hundredths |
| `1C 03` | `{given_name}` | the eight letters at `7F:F8B5`, which the page for a name fills; a short name has spaces behind it |
| `1C 04-09` | `{insert n}` | nothing |
| `1C 0A-0F` | | would jump through the bytes behind the table `C0:693F`: the tool refuses them |
| `1C 10-7F` | `{word n}` | a word of `words.txt` |
| `1D-1F n` | | letters `$1xx` to `$3xx`: there are no pictures for them, and the tool refuses them |
| `20-9F` | itself | a letter; those without a sign are `{letter $5B}` |

The words 0 to 9 stand in the texts wherever their letters come, and every run of spaces is packed. No text uses the words from 10 on. No code reaches 10 to 15, and 19 to 127 lead behind the last word.

`C0:64EC` measures a word only up to the next code. So a word whose middle or end comes from `words.txt` can break in the wrong place;
words for packing do best with a space in front or behind.

## Window

`say` gives the form ([script-commands.md](script-commands.md)): with or without a frame, one line or three, above, in the middle or below; with an object above or below, where it is not.

- The state is in `7E:0210-023F` (`db/modules/text/ram.txt`). Bits 0 to 2 of `7E:0210`: 0 none, 1 has closed (30 frames), 2 opens, 3 letters, 4 closes after 90 frames, 5 closes. `C0:5CC2` runs one
  frame: one letter, or a pause, a scrolled pixel, the button.
- An event that waits for its text has bit 7 of its flags set; `C0:5ED6` clears it. `wait_button` and `wait_new_page` set the bits 0 and 1 of `7E:0213` and wait until the button and the new page have cleared them.
- `result`, `w7024` and `b70A7` are copied when the text begins. The choice is in `7E:0225`.
- A letter is drawn into `7E:2C00` (`C9:D0AE` gives it a dark edge and moves it to its pixel) and sent in the vblank by `C0:676E` to the tiles from `$2700` on; the map of the letters is `7E:2A00`.
  The letters of the three lines are kept at `7F:7C00`, `7C80`, `7D00`: after a page or a battle `C0:59EF` draws them again.
- The frame: pictures `FD:F000`, map made by `C0:6595`, its shape by `C9:746B` and `C9:7522`. Arrows: `FD:FA00` for answers, `FD:FAE0` for the button, colours `FD:FF28`. Colours of the
  window: `FD:FF02` with a frame, `FD:FF22` without.
- The name of a map is a text, too: `C0:5988` draws it at once and knows letters and spaces only.

## What nobody reads

Found by following every offset (`verify`) and all readers of these banks (`python tools/show.py --refs E2:FCDD`):

- `E2:FCDD-FFFF`, `E3:F2D5-FFFF`, `E4:8FE8-8FFF` behind the last texts and `E4:9140-927F` behind the last word. No text and no word begins there but for the numbers without a text, which lead
  to the first byte.
- 755 of the 3,210 numbers with a text are named by no command. Most of them share their text with a number that is named; 223 texts are left.
  `$000-$07E` can be names of maps (byte 1 of the record of a map, `C0:1BDE`), others come by the commands that take the number from `result`.
