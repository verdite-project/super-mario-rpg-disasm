"""The letters of the battle texts and of the names, and the text of an asset file for them (docs/formats/battle-data.md).

A letter stands for itself. What has no letter is a word in brackets: [key]; any byte can be written as [$8E]. The texts and
the names have different fonts, so some bytes show something else in a name.
"""
import re


class BattleError(ValueError):
    pass


PLAIN = {c: chr(c) for c in list(range(0x30, 0x3A)) + list(range(0x41, 0x5B)) + list(range(0x61, 0x7B)) + [0x20]}
SIGNS = {0x8E: ":", 0x8F: ";", 0x90: "<", 0x91: ">", 0x92: "\u2026", 0x93: "#", 0x94: "+", 0x95: "\u00d7", 0x96: "%", 0x97: "\u2191",
         0x98: "\u2192", 0x99: "\u2190", 0x9A: "*", 0x9B: "`", 0x9C: "&"}
# the font of the texts, F7:C000
TEXT = {**PLAIN, **SIGNS, 0x21: "!", 0x22: "\u201c", 0x23: "\u201d", 0x24: "\u2665", 0x25: "\u266a", 0x26: "\u2018", 0x27: "'", 0x28: "(", 0x29: ")",
        0x2A: "\u00b7", 0x2B: "\u2025", 0x2C: ",", 0x2D: "-", 0x2E: ".", 0x2F: "/", 0x3A: "~", 0x3B: "\u300c", 0x3C: "\u300d", 0x3D: "\u300e",
        0x3E: "\u300f", 0x3F: "?", 0x40: "\u00a9"}
# the font of the names, E4:9400
NAME = {**PLAIN, **SIGNS, 0x2A: "\u00b7", 0x2C: ",", 0x2F: "/", 0x3A: "~", 0x3F: "?", 0x7B: "!", 0x7C: "#", 0x7D: "-", 0x7E: "'", 0x80: ":", 0x81: "."}
for _c in (0x8E, 0x93):                     # the two signs that this font has twice
    del NAME[_c]
# the small font of the descriptions, F7:D800; it has - and ' twice, and the texts use the second ones
SMALL = {**{c: t for c, t in TEXT.items() if c < 0x80 and c not in (0x27, 0x2D)}, 0x7D: "-", 0x7E: "'", 0x9C: "&"}
NAME_WORDS = {0x21: "fist", 0x22: "hammer", 0x23: "shell", 0x24: "heart", 0x25: "note", 0x26: "fan", 0x27: "chain", 0x28: "stick", 0x29: "fork",
              0x2D: "bottle", 0x2E: "square", 0x3B: "bomb", 0x3C: "shirt", 0x3D: "ring", 0x3E: "can", 0x40: "star", 0x7F: "blank"}
# what a text can do: in a battle (C1:55C8), and in the descriptions of the menus
BATTLE_WORDS = {0x01: "next", 0x02: "key", 0x03: "wait", 0x0C: "second"}
VALUE_WORDS = {0: "experience", 1: "thing", 2: "coins", 3: "member", 4: "value", 7: "spell"}          # behind $1C
MENU_WORDS = {0x01: "line"}


class Letters:
    """One way to write bytes. words: {byte: word}; battle: the commands with a byte behind them count too."""

    def __init__(self, letters, words, battle=False):
        self.letters, self.words, self.battle = letters, words, battle
        self.back = {v: k for k, v in letters.items()}
        self.word_back = {v: k for k, v in words.items()}
        assert len(self.back) == len(letters) and len(self.word_back) == len(words)

    def show(self, data):
        out, i = [], 0
        while i < len(data):
            c = data[i]
            i += 1
            if self.battle and c == 0x0D and i < len(data) and 0 < data[i] < 16:
                out.append("[pause %d]" % data[i])
                i += 1
            elif self.battle and c == 0x1C and i < len(data) and data[i] - 0x30 in VALUE_WORDS:
                out.append("[%s]" % VALUE_WORDS[data[i] - 0x30])
                i += 1
            elif c in self.letters:
                out.append(self.letters[c])
            else:
                out.append("[%s]" % self.words.get(c, "$%02X" % c))
        return '"%s"' % "".join(out)

    def read(self, text, where):
        if len(text) < 2 or text[0] != '"' or text[-1] != '"':
            raise BattleError("%s: a text stands between two \", not %s" % (where, text))
        out = bytearray()
        for m in re.finditer(r"\[([^\[\]]*)\]|(.)", text[1:-1], re.S):
            word, letter = m.groups()
            if letter is not None:
                if letter not in self.back:
                    raise BattleError("%s: no letter '%s' here%s" % (where, letter, "; a word in brackets is not closed" if letter in "[]" else ""))
                out.append(self.back[letter])
            elif re.fullmatch(r"\$[0-9A-Fa-f]{2}", word):
                out.append(int(word[1:], 16))
            elif word in self.word_back:
                out.append(self.word_back[word])
            elif self.battle and re.fullmatch(r"pause (\d|1[0-5])", word) and word != "pause 0":
                out += bytes((0x0D, int(word[6:])))
            elif self.battle and word in VALUE_WORDS.values():
                out += bytes((0x1C, 0x30 + next(k for k, v in VALUE_WORDS.items() if v == word)))
            else:
                raise BattleError("%s: no word [%s]" % (where, word))
        return bytes(out)


NAMES = Letters(NAME, NAME_WORDS)
ATTACK_NAMES = Letters(TEXT, {})                    # shown with the font of the texts
BATTLE = Letters(TEXT, BATTLE_WORDS, True)
MENU = Letters(SMALL, MENU_WORDS)


def symbol(data):
    """The word that stands for something with this name: its letters and digits, small, joined by _."""
    plain = "".join(chr(c) if c in PLAIN else "" if c in (0x27, 0x7E) else " " for c in data)
    return "_".join(plain.lower().split())


def symbols(names, kind):
    """[symbol] of a list of names. A second one of the same name gets its number, one without a name is <kind>_<number>."""
    out, seen = [], set()
    for n, name in enumerate(names):
        s = symbol(name)
        if not s or s[0].isdigit():
            s = "%s_%s" % (kind, s) if s else "%s_%03d" % (kind, n)
        if s in seen or s == "none":
            s = "%s_%03d" % (s, n)
        if s in seen:
            raise BattleError("two symbols %s" % s)
        seen.add(s)
        out.append(s)
    return out
