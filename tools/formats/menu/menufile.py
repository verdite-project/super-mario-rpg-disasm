"""What all files of assets/menu/ share: sections, remarks, numbers, letters, and errors that name the line."""
import re

LETTER = {0x22: "“", 0x23: "”", 0x24: "♥", 0x25: "♪", 0x26: "‘", 0x27: "’", 0x2A: "·", 0x2B: "‥", 0x3A: "~", 0x3B: "「", 0x3C: "」", 0x3D: "『", 0x3E: "』", 0x40: "©",
          0x8E: ":", 0x8F: ";", 0x90: "<", 0x91: ">", 0x92: "…", 0x93: "#", 0x94: "+", 0x95: "×", 0x96: "%", 0x97: "↑", 0x98: "→", 0x99: "←", 0x9A: "*", 0x9B: "'", 0x9C: "&"}
LETTER.update({c: chr(c) for c in (0x20, 0x21, 0x28, 0x29, 0x2C, 0x2D, 0x2E, 0x2F, 0x3F, *range(0x30, 0x3A), *range(0x41, 0x5B), *range(0x61, 0x7B))})
CODE = {v: k for k, v in LETTER.items()}


class MenuError(Exception):
    pass


def read(path):
    with open(path, "rb") as f:
        return f.read()


def u16(data, at):
    return data[at] | data[at + 1] << 8


def word(value):
    return bytes((value & 0xFF, value >> 8 & 0xFF))


def signed(value):
    return value - 256 if value > 127 else value


class Lines:
    """The lines of a file; `fail` names the one that was read last."""

    def __init__(self, path):
        self.path, self.number = path, 0
        try:
            with open(path, encoding="utf-8-sig") as f:
                self.lines = f.read().split("\n")
        except (OSError, UnicodeDecodeError) as e:
            raise MenuError("%s: %s" % (path, getattr(e, "strerror", None) or e))

    def fail(self, text):
        raise MenuError("%s:%d: %s" % (self.path, self.number, text))

    def sections(self, raw=False):
        """[(name, line of the head, [(line number, text)])]. Behind ` ;` stands a remark, but not with raw, where only a line with `;` in front is one."""
        out = []
        for i, line in enumerate(self.lines, 1):
            self.number = i
            text = line if raw else re.sub(r"(^|\s);.*", "", line)
            if raw and line.startswith(";"):
                continue
            m = re.fullmatch(r"\[([^\]]+)\]\s*", text)
            if m:
                out.append((m[1].strip(), i, []))
            elif out:
                if raw or text.strip():
                    out[-1][2].append((i, text if raw else text.strip()))
            elif text.strip():
                self.fail("this line stands in front of the first [section]")
        return out

    def once(self, raw=False):
        """sections(), but the same name must not come twice"""
        out = self.sections(raw)
        for i, (name, self.number, _rows) in enumerate(out):
            if name in [n for n, _l, _r in out[:i]]:
                self.fail("[%s] is there twice" % name)
        return out

    def num(self, text, low=0, high=0xFF, what="a number", base=10):
        try:
            v = int(text, base)
        except ValueError:
            self.fail("%s: %r is no number" % (what, text))
        if not low <= v <= high:
            self.fail("%s is %s, but only %s to %s are possible" % ((what, text) + (("%X" % low, "%X" % high) if base == 16 else (low, high))))
        return v

    def match(self, pattern, text, form):
        m = re.fullmatch(pattern, text)
        if not m:
            self.fail("%r is not like: %s" % (text, form))
        return m


def letters(data, codes=None):
    """Bytes without their end, as text; what is no letter as {name} or {1F}"""
    return "".join("{%s}" % codes[c] if codes and c in codes else LETTER.get(c, "{%02X}" % c) for c in data)


def unletters(f, text, codes=None):
    """Text as bytes. {XX} is a letter without a sign here, 20 to 9F: there are no pictures for more, and below 20 only `codes` mean something."""
    names, out = {v: k for k, v in (codes or {}).items()}, bytearray()
    for m in re.finditer(r"\{([^{}]*)\}|(.)", text):
        if m[1] is not None:
            if m[1] in names:
                out.append(names[m[1]])
            elif re.fullmatch(r"[2-9][0-9A-F]", m[1]):
                out.append(int(m[1], 16))
            else:
                f.fail("no code {%s}; possible are %sthe number of a letter, {20} to {9F}" % (m[1], "".join("{%s}, " % n for n in names)))
        elif m[2] in CODE:
            out.append(CODE[m[2]])
        else:
            f.fail("the letters of the pages have no %r" % m[2])
    return bytes(out)
