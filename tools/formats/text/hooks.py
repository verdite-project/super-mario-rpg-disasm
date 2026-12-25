"""What the generic tools ask the codec of the texts (toolkit/snesdis/codec/registry.py). Its offsets count from the start of a block or a bank, and the banks of
the texts are constants of C0:57FD and C0:60EF: these files are `fixed` in db/modules.txt."""

whole = True


def edited_fields(_address, _data, _tree):
    return []
