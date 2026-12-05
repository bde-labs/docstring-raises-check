"""Read the exception names a docstring promises to raise.

Three forms are read, and nothing else (fail closed):
- Google: a "Raises:" line, then entries "Name: text" one level deeper.
- NumPy: a "Raises" line over a line of dashes, then "Name" or "Name, Name"
  lines at the heading's indent, up to the next heading.
- Sphinx: ":raises Name:" (also ":raise", ":except", ":exception").
"""
import re
from typing import List, Tuple

NAME = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
_GOOGLE_HEAD = re.compile(r"( *)Raises: *")
_GOOGLE_ENTRY = re.compile(r"(" + NAME + r") *:.*")
_NUMPY_HEAD = re.compile(r"( *)Raises *")
_DASHES = re.compile(r" *-+ *")
_NUMPY_ENTRY = re.compile(r"(" + NAME + r"(?: *, *" + NAME + r")*) *")
_SPHINX = re.compile(r" *:(?:raises|raise|except|exception) +(" + NAME + r") *:.*")

Entry = Tuple[int, str, str]  # (docstring line index, name, style)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _google(lines: List[str], start: int, head: int) -> List[Entry]:
    found: List[Entry] = []
    level = -1
    for i in range(start, len(lines)):
        line = lines[i]
        if not line.strip():
            continue
        ind = _indent(line)
        if ind <= head:
            break
        if level < 0:
            level = ind
        if ind == level:
            m = _GOOGLE_ENTRY.fullmatch(line.strip())
            if m:
                found.append((i, m.group(1), "google"))
    return found


def _numpy(lines: List[str], start: int, head: int) -> List[Entry]:
    found: List[Entry] = []
    for i in range(start, len(lines)):
        line = lines[i]
        if not line.strip():
            continue
        if _indent(line) != head:
            continue
        if i + 1 < len(lines) and _DASHES.fullmatch(lines[i + 1]):
            break
        m = _NUMPY_ENTRY.fullmatch(line.strip())
        if m:
            for name in m.group(1).split(","):
                found.append((i, name.strip(), "numpy"))
    return found


def documented(doc: str) -> List[Entry]:
    """Return (line index, name, style) for each promised exception."""
    lines = doc.expandtabs(8).splitlines()
    found: List[Entry] = []
    for i, line in enumerate(lines):
        g = _GOOGLE_HEAD.fullmatch(line)
        if g:
            found.extend(_google(lines, i + 1, len(g.group(1))))
        n = _NUMPY_HEAD.fullmatch(line)
        if n and i + 1 < len(lines) and _DASHES.fullmatch(lines[i + 1]):
            found.extend(_numpy(lines, i + 2, len(n.group(1))))
        s = _SPHINX.fullmatch(line)
        if s:
            found.append((i, s.group(1), "sphinx"))
    return found
