"""Finds the scripts of a bank: from its tables on, along every address in a command, until nothing new comes.

The ROM does not say how long a table is. It ends where a script begins that one of its own addresses names, or where something else is known to be.
Bytes that no script leads to are taken as scripts too, when they are whole commands up to an end; else they stay bytes.
"""
import objlang as L

# a table of sets; the scripts of one set; a table of scripts for call_by and jump_by; addresses of tables of sets
SETS, LIST, SCRIPTS, HEAD = "sets", "list", "scripts", "head"


def word(data, at):
    return data[at] | data[at + 1] << 8


class Scan:
    """data: the bytes from `first`, the address of the first one; roots: [(address, kind, number of words or None)]; known: {address: number of words}."""

    def __init__(self, data, first, roots, known={}, unused=()):
        self.data, self.first, self.end, self.known = data, first, first + len(data), known
        self.items, self.owner = {}, [None] * len(data)     # {address: Op or List}; which item a byte belongs to
        self.tables, self.lists, self.names = {}, set(), {}         # what is still to be read; addresses that are no script; {address: kind}
        self.unused = set()
        for r in roots:
            self._add(*r)
        self._tables()
        for r in unused:                                    # tables that nothing uses: what they lead to is their proof
            self.unused.add(r[0])
            self._add(*r)
            self._tables()
        self._rest()

    def _add(self, at, kind, count=None):
        self.tables.setdefault(at, (kind, count))
        self.lists.add(at)

    def _free(self, at, size):
        return self.first <= at and at + size <= self.end and not any(self.owner[at - self.first:at - self.first + size])

    def _put(self, at, item):
        if not self._free(at, item.size):
            raise L.ObjError("%04X: %s stands over something else" % (at, getattr(item, "kind", "?")))
        self.items[at] = item
        for i in range(item.size):
            self.owner[at - self.first + i] = item

    def _script(self, start, strict=True):
        todo = [start]
        while todo:
            at = todo.pop()
            while at not in self.items and at not in self.lists:
                op = L.op_at(self.data, at - self.first) if self.first <= at < self.end else None
                if op is None or not self._free(at, op.size):
                    if strict:
                        raise L.ObjError("%04X: no command there" % at)
                    return False
                self._put(at, op)
                for _o, kind, i in op.pointers():
                    v = op.values[i]
                    if kind == "script":
                        todo.append(v)
                    elif kind == "table":
                        self._add(v, SETS if op.command.fields[i][1] == "sets" else SCRIPTS)
                    elif v not in self.items:
                        n = op.field("steps" if kind == "steps" else "count")
                        size = n * L.SIZES[kind]
                        self._put(v, L.list_of(kind, self.data[v - self.first:v - self.first + size]))
                at += op.size
                if op.command.ends:
                    break
        return True

    def _count(self, at, guess):
        """How many words the table has, or None when its end is not sure."""
        if at in self.known:
            return self.known[at]
        n, least = 0, self.end
        while True:
            p = at + 2 * n
            if p >= least:
                return n
            if p + 2 > self.end or n and (self.owner[p - self.first] or p in self.lists):
                return n if guess else None
            w = word(self.data, p - self.first)
            if not self.first <= w < self.end:
                return n if guess else None
            if w > at:
                least = min(least, w)
            n += 1

    def _tables(self):
        while True:
            left, done = sorted(a for a in self.tables if a not in self.names), False
            if not left:
                return
            for guess in (False, True):
                for at in left:
                    kind, n = self.tables[at]
                    n = n or self._count(at, guess)
                    if n:
                        self._table(at, kind, n)
                        done = True
                        if guess:
                            break
                if done:
                    break
            if not done:
                raise L.ObjError("no end for the table at %04X" % left[0])

    def _table(self, at, kind, n):
        self.names[at] = kind
        table = L.List("table", [word(self.data, at - self.first + 2 * i) for i in range(n)])
        self._put(at, table)
        if kind in (SETS, HEAD):
            for v in table.values:
                self._add(v, LIST if kind == SETS else SETS)
        else:
            for v in table.values:
                self._script(v)

    def gaps(self):
        at = self.first
        while at < self.end:
            start = at
            while at < self.end and self.owner[at - self.first] is None:
                at += 1
            if at > start:
                yield start, at
            else:
                at += self.owner[at - self.first].size if at in self.items else 1

    def _rest(self):
        """What nothing leads to: a script where its bytes are commands up to an end, else bytes."""
        while True:
            gap = next(self.gaps(), None)
            if gap is None:
                return
            at, end = gap
            self.unused.add(at)
            if self._whole(at, end):
                self._script(at)
                self._tables()
            else:
                self._put(at, L.List("bytes", list(self.data[at - self.first:end - self.first])))

    def _whole(self, at, end):
        while at < end:
            op = L.op_at(self.data, at - self.first)
            if op is None or not self._free(at, op.size) or not all(self.first <= op.values[i] < self.end for _o, _k, i in op.pointers()):
                return False
            if op.command.ends:
                return True
            at += op.size
        return False
