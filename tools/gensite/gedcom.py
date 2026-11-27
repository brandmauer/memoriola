"""Разбор GEDCOM 5.5/5.5.1 в дерево узлов. Неизвестные теги сохраняются."""
import re

_LINE = re.compile(r"^\s*(\d+)\s+(?:(@[^@\s]+@)\s+)?([A-Za-z0-9_]+)(?:[ \t](.*))?$")


class Node:
    __slots__ = ("level", "xref", "tag", "value", "children", "line")

    def __init__(self, level, xref, tag, value, line):
        self.level, self.xref, self.tag, self.value, self.line = level, xref, tag, value or "", line
        self.children = []

    def get(self, tag):
        for c in self.children:
            if c.tag == tag:
                return c
        return None

    def all(self, tag):
        return [c for c in self.children if c.tag == tag]

    def val(self, tag, default=""):
        c = self.get(tag)
        return c.value if c else default

    def is_ref(self):
        return len(self.value) > 2 and self.value.startswith("@") and self.value.endswith("@")


def parse(text):
    """Возвращает (records, problems). records: узлы уровня 0 (кроме TRLR)."""
    records, problems, stack = [], [], []
    for n, raw in enumerate(text.split("\n"), 1):
        if not raw.strip():
            continue
        m = _LINE.match(raw)
        if not m:
            problems.append("строка %d: не разобрана: %r" % (n, raw[:60]))
            continue
        level, xref, tag, value = int(m.group(1)), m.group(2), m.group(3).upper(), m.group(4) or ""
        if tag in ("CONC", "CONT") and stack:
            sep = "" if tag == "CONC" else "\n"
            stack[-1].value += sep + value
            continue
        if level > len(stack):
            problems.append("строка %d: пропущен уровень вложенности" % n)
            level = len(stack)
        del stack[level:]
        node = Node(level, xref, tag, value, n)
        if level == 0:
            records.append(node)
        elif stack:
            stack[-1].children.append(node)
        stack.append(node)
    return [r for r in records if r.tag != "TRLR"], problems
