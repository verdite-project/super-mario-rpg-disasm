"""The codecs of this game for the generic tools (toolkit/snesdis/codec/registry.py, game.toml [plugins] codecs).

A codec is a directory here with a cli.py that knows `extract` and `build`; it has the same name in assets/ and in
db/assets/<codec>.txt. It can have a hooks.py with any of

    pointer_fields(rom)                     addresses that its ranges hold
    edited_fields(address, data, tree)      the same in an edited range
    text_labels(rom, tree)                  where its labels are
    padding = 0xFF                          what may follow a file that is shorter than its range in a modified build
    whole = True                            each range is one object (a picture, a map)

A new codec needs no line in this file.
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

if HERE not in sys.path:
    sys.path.append(HERE)

from snesdis.codec import registry                 # noqa: E402

CODEC_NAMES = tuple(sorted(d for d in os.listdir(HERE) if os.path.isfile(os.path.join(HERE, d, "cli.py"))))


def hook(codec, name, default=None):
    """An attribute of the codec's hooks.py, or the default."""
    path = os.path.join(HERE, codec, "hooks.py")
    if not os.path.isfile(path):
        return default
    module = "hooks_" + codec
    if module not in sys.modules:
        spec = importlib.util.spec_from_file_location(module, path)
        sys.modules[module] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[module])
    return getattr(sys.modules[module], name, default)


class GameCodecs(registry.Codecs):
    names = CODEC_NAMES
    sources = ("tools/formats", "db/assets", "toolkit/snesdis/codec")
    whole = tuple(c for c in CODEC_NAMES if hook(c, "whole", False))

    def extract_command(self, codec):
        return [sys.executable, os.path.join(HERE, codec, "cli.py"), "extract"]

    def padding(self, codec):
        return hook(codec, "padding")

    def pointer_fields(self, rom):
        return [f for c in self.names for f in hook(c, "pointer_fields", lambda _rom: [])(rom)]

    def edited_fields(self, codec, address, data, tree):
        return hook(codec, "edited_fields", lambda *_a: None)(address, data, tree)

    def text_labels(self, codec, rom, tree=None):
        return hook(codec, "text_labels", lambda *_a: {})(rom, tree)


CODECS = GameCodecs()
