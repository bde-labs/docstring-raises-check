"""Command line: python3 -B -m docstring_raises_check [--json] [--diff FILE] FILE.py..."""
import ast
import json
import posixpath
from typing import Callable, Dict, List, Optional, Set, TextIO, Tuple

from .diff import DiffError, added_lines
from .scan import Function, check_source

USAGE = "usage: docstring-raises-check [--json] [--diff DIFF] FILE.py [FILE.py ...]"
Reader = Callable[[str], bytes]
_REASONS = {
    "none": "no re-raise",
    "nested": "the only re-raise is nested or unreachable",
    "converted": "the handler raises a different exception",
    "suppressed": "suppress() never re-raises",
}


class InputError(Exception):
    pass


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def _parse_args(argv: List[str]) -> Tuple[bool, Optional[str], List[str]]:
    as_json, diff, files = False, None, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            as_json = True
        elif a == "--diff":
            if i + 1 >= len(argv) or diff is not None:
                raise InputError("--diff needs exactly one file")
            diff = argv[i + 1]
            i += 1
        elif a == "--":
            files.extend(argv[i + 1:])
            break
        elif a.startswith("-") and a != "-":
            raise InputError("unknown option " + a)
        else:
            files.append(a)
        i += 1
    if not files:
        raise InputError("no Python file given")
    return as_json, diff, files


def _load(path: str, reader: Reader) -> bytes:
    try:
        return reader(path)
    except FileNotFoundError:
        raise InputError(path + ": no such file")
    except IsADirectoryError:
        raise InputError(path + ": is a directory")
    except OSError as e:
        raise InputError("%s: cannot read (%s)" % (path, e.strerror or type(e).__name__))


def _parse(path: str, data: bytes) -> ast.Module:
    if b"\0" in data:
        raise InputError(path + ": contains a NUL byte")
    try:
        return ast.parse(data, filename=path)
    except SyntaxError as e:
        raise InputError("%s: syntax error at line %s: %s" % (path, e.lineno, e.msg))
    except (ValueError, RecursionError, MemoryError) as e:
        raise InputError("%s: cannot parse (%s)" % (path, type(e).__name__))


def _scope(diff: Dict[str, Set[int]], path: str) -> Set[int]:
    norm = posixpath.normpath(path)
    out: Set[int] = set()
    for p, lines in diff.items():
        if norm == p or norm.endswith("/" + p):
            out |= lines
    return out


def run(argv: List[str], reader: Reader) -> Tuple[dict, bool]:
    as_json, diff_path, files = _parse_args(argv)
    diff: Optional[Dict[str, Set[int]]] = None
    if diff_path is not None:
        raw = _load(diff_path, reader)
        try:
            diff = added_lines(raw.decode("utf-8"))
        except UnicodeDecodeError:
            raise InputError(diff_path + ": diff is not UTF-8")
        except DiffError as e:
            raise InputError("%s: %s" % (diff_path, e))
    report: dict = {"files": len(files), "functions": 0, "findings": []}
    if diff is not None:
        report["diff_added_lines"] = 0
    for path in files:
        funcs: List[Function] = check_source(_parse(path, _load(path, reader)))
        scope = _scope(diff, path) if diff is not None else None
        if scope is not None:
            report["diff_added_lines"] += len(scope)
            funcs = [f for f in funcs if any(f.first <= n <= f.last for n in scope)]
        for f in funcs:
            if f.documented:
                report["functions"] += 1
            for x in f.findings:
                report["findings"].append({
                    "file": path, "line": x.line, "function": x.function,
                    "exception": x.exception, "style": x.style, "construct": x.construct,
                    "relation": x.relation, "reason": x.reason})
    report["findings"].sort(key=lambda d: (files.index(d["file"]), d["line"], d["exception"], d["construct"]))
    return report, as_json


def _text(report: dict) -> List[str]:
    out = []
    for d in report["findings"]:
        extra = "" if d["relation"] != "subclass" else "; catches only a subclass"
        out.append("%s:%d: %s: swallows %s (documented, %s) via %s; %s%s" % (
            d["file"], d["line"], d["function"], d["exception"], d["style"],
            d["construct"], _REASONS[d["reason"]], extra))
    line = "result: %d file(s), %d function(s) with documented exceptions, %d finding(s)" % (
        report["files"], report["functions"], len(report["findings"]))
    if "diff_added_lines" in report:
        line += ", diff scope %d added line(s)" % report["diff_added_lines"]
    out.append(line)
    return out


def main(argv: List[str], stdout: TextIO, stderr: TextIO, reader: Reader = _read) -> int:
    try:
        report, as_json = run(argv, reader)
    except InputError as e:
        stderr.write("docstring-raises-check: error: %s\n%s\n" % (e, USAGE))
        return 2
    if as_json:
        stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    else:
        stdout.write("\n".join(_text(report)) + "\n")
    return 1 if report["findings"] else 0
