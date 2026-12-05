"""Read the added line numbers from a unified diff (fail closed)."""
import posixpath
import re
from typing import Dict, List, Set

_HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*")
_META = ("diff ", "index ", "new file mode", "deleted file mode", "old mode",
         "new mode", "similarity index", "dissimilarity index", "rename from",
         "rename to", "copy from", "copy to", "Binary files ")


class DiffError(ValueError):
    pass


def _path(line: str, n: int) -> str:
    raw = line[4:].split("\t", 1)[0].rstrip()
    if raw.startswith('"'):
        raise DiffError("line %d: quoted file names are not supported" % n)
    if raw.startswith("b/"):
        raw = raw[2:]
    return posixpath.normpath(raw)


def added_lines(text: str) -> Dict[str, Set[int]]:
    """Map each new-side file path to the line numbers the diff adds."""
    out: Dict[str, Set[int]] = {}
    lines: List[str] = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    started = False
    current = None
    old_left = new_left = 0
    new_no = 0
    for n, line in enumerate(lines, 1):
        if old_left > 0 or new_left > 0:
            tag = line[:1] or " "
            if tag == " " and old_left > 0 and new_left > 0:
                old_left, new_left, new_no = old_left - 1, new_left - 1, new_no + 1
            elif tag == "-" and old_left > 0:
                old_left -= 1
            elif tag == "+" and new_left > 0:
                out[current].add(new_no)
                new_left, new_no = new_left - 1, new_no + 1
            elif tag != "\\":
                raise DiffError("line %d: hunk does not match its header" % n)
            continue
        if line.startswith("\\"):
            continue
        if line.startswith("--- "):
            started, current = True, None
            continue
        if line.startswith("+++ "):
            if n < 2 or not lines[n - 2].startswith("--- "):
                raise DiffError("line %d: '+++' without '---'" % n)
            current = _path(line, n)
            out.setdefault(current, set())
            continue
        m = _HUNK.fullmatch(line)
        if m and current is not None:
            old_left = int(m.group(2) or "1")
            new_left = int(m.group(4) or "1")
            new_no = int(m.group(3))
            continue
        if line.startswith(_META):
            started = True
            continue
        if started:
            raise DiffError("line %d: not a unified diff line" % n)
    if old_left > 0 or new_left > 0:
        raise DiffError("the last hunk ends early")
    return out
