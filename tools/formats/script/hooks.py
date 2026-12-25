"""What the generic tools ask the codec of the scripts (toolkit/snesdis/codec/registry.py). All its addresses count from the start of the bank in which
they stand, and the files are `fixed` in db/modules.txt, so the database has none of them as a pointer."""

whole = True


def edited_fields(_address, _data, _tree):
    return []
