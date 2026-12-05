"""Find handlers that swallow exceptions a function's docstring promises."""
import ast
from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterator, List, Optional, Tuple, Union

from . import hierarchy
from .docstrings import documented

FuncNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


@dataclass(frozen=True)
class Finding:
    line: int
    function: str
    exception: str
    style: str
    construct: str
    relation: str  # all, same, base or subclass
    reason: str  # none, nested, converted or suppressed


@dataclass(frozen=True)
class Function:
    name: str
    first: int
    last: int
    documented: int
    findings: Tuple[Finding, ...]


_LOCAL_PREFIX = "<local>:"


def _canonical_builtin(name: str) -> str:
    """Collapse builtins.<Exc> (and built-in aliases) to the hierarchy name."""
    if name.startswith("builtins."):
        tail = name[len("builtins."):]
        if "." not in tail:
            aliased = hierarchy.ALIASES.get(tail, tail)
            if aliased in hierarchy.BUILTIN_PARENTS or tail == "object":
                return aliased
    return hierarchy.ALIASES.get(name, name)


def _display_name(name: str) -> str:
    """Strip internal local-class markers before reporting an exception name."""
    if name.startswith(_LOCAL_PREFIX):
        _, _, tail = name[len(_LOCAL_PREFIX):].partition(":")
        return tail or name[len(_LOCAL_PREFIX):]
    return name


class Module:
    """Module-level imports and classes, used to resolve names statically."""

    def __init__(self, tree: ast.Module) -> None:
        self.modules: Dict[str, str] = {}
        self.names: Dict[str, str] = {}
        self.local: Dict[str, str] = {}
        self._next_local = 0
        self.parents: Dict[str, Tuple[str, ...]] = dict(hierarchy.BUILTIN_PARENTS)
        self.parents.update(hierarchy.STDLIB_PARENTS)
        for node in tree.body:
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.asname:
                        bound = a.asname
                        self.modules[bound] = a.name
                    else:
                        bound = a.name.split(".")[0]
                        self.modules[bound] = bound
                    self.names.pop(bound, None)
                    self.local.pop(bound, None)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    prefix = "." * node.level + (node.module + "." if node.module else "")
                elif node.module:
                    prefix = node.module + "."
                else:
                    continue
                for a in node.names:
                    if a.name == "*":
                        continue
                    bound = a.asname or a.name
                    self.names[bound] = prefix + a.name
                    self.modules.pop(bound, None)
                    self.local.pop(bound, None)
            elif isinstance(node, ast.ClassDef):
                resolved_bases: List[str] = []
                for b in node.bases:
                    base = self.resolve(b)
                    if not base or base == "object":
                        continue
                    resolved_bases.append(base)
                self._next_local += 1
                local_key = "%s%d:%s" % (_LOCAL_PREFIX, self._next_local, node.name)
                self.names.pop(node.name, None)
                self.modules.pop(node.name, None)
                self.local[node.name] = local_key
                self.parents[local_key] = tuple(resolved_bases)

    def resolve_text(self, text: str) -> str:
        """Map a dotted name, as written in this module, to its canonical name."""
        head, _, rest = text.partition(".")
        if not rest:
            if text in self.local:
                return self.local[text]
            if text in self.names:
                return _canonical_builtin(self.names[text])
            return hierarchy.ALIASES.get(text, text)
        if head in self.local:
            return self.local[head] + "." + rest
        if head in self.modules:
            return _canonical_builtin(self.modules[head] + "." + rest)
        if head in self.names:
            return _canonical_builtin(self.names[head] + "." + rest)
        return _canonical_builtin(text)

    def resolve(self, node: ast.expr) -> Optional[str]:
        text = written(node)
        return None if text is None else self.resolve_text(text)

    def ancestors(self, name: str) -> FrozenSet[str]:
        return hierarchy.ancestors(name, self.parents)

    def relation(self, caught: Optional[str], exc: str) -> Optional[str]:
        """How a handler for `caught` (None = bare except) meets `exc`."""
        if caught is None:
            return "all"
        if caught == exc:
            return "same"
        if caught in self.ancestors(exc):
            return "base"
        if exc in self.ancestors(caught):
            return "subclass"
        return None


def written(node: ast.expr) -> Optional[str]:
    """The dotted name as written (a.b.C), or None for any other expression."""
    parts: List[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return ".".join(reversed(parts))


def _walk(body: List[ast.stmt]) -> Iterator[ast.AST]:
    """Yield every node under body, not entering nested functions or classes."""
    todo: List[ast.AST] = list(reversed(body))
    while todo:
        node = todo.pop()
        yield node
        if isinstance(node, _SCOPES):
            continue
        todo.extend(reversed(list(ast.iter_child_nodes(node))))


def _types(mod: Module, node: Optional[ast.expr]) -> List[Tuple[Optional[str], str]]:
    """(canonical name or None for bare, text) for each type an except names."""
    if node is None:
        return [(None, "bare except")]
    elts = node.elts if isinstance(node, ast.Tuple) else [node]
    out: List[Tuple[Optional[str], str]] = []
    for e in elts:
        text = written(e)
        if text is not None:
            out.append((mod.resolve_text(text), text))
    return out


def _reraises(mod: Module, raise_node: ast.Raise, alias: Optional[str], exc: str) -> bool:
    target = raise_node.exc
    if target is None:
        return True
    if isinstance(target, ast.Name) and alias is not None and target.id == alias:
        return True
    if isinstance(target, ast.Call):
        target = target.func
    name = mod.resolve(target)
    return name is not None and exc in mod.ancestors(name)


def _handler_reason(mod: Module, h: ast.ExceptHandler, exc: str) -> Optional[str]:
    """None when the handler re-raises exc on its main path, else why not."""
    for stmt in h.body:
        if isinstance(stmt, ast.Raise):
            return None if _reraises(mod, stmt, h.name, exc) else "converted"
        if isinstance(stmt, (ast.Return, ast.Continue, ast.Break)):
            break
    for node in _walk(h.body):
        if isinstance(node, ast.Raise) and _reraises(mod, node, h.name, exc):
            return "nested"
    return "none"


def _try_findings(mod: Module, node: ast.AST, exc: str) -> Iterator[Tuple[int, str, str, str]]:
    for h in getattr(node, "handlers", []):
        caught = _types(mod, h.type)
        best = None
        for name, text in caught:
            rel = mod.relation(name, exc)
            if rel and (best is None or best[0] == "subclass"):
                best = (rel, text)
        if best is None:
            continue
        rel, text = best
        reason = _handler_reason(mod, h, exc)
        if reason is not None:
            construct = text if h.type is None else "except " + text
            yield h.lineno, construct, rel, reason
        if rel != "subclass":
            return


def _suppress_findings(mod: Module, node: ast.With, exc: str) -> Iterator[Tuple[int, str, str, str]]:
    for item in node.items:
        call = item.context_expr
        if not isinstance(call, ast.Call) or mod.resolve(call.func) != "contextlib.suppress":
            continue
        for name, text in _types(mod, ast.Tuple(elts=list(call.args))):
            rel = mod.relation(name, exc)
            if rel:
                yield node.lineno, "contextlib.suppress(" + text + ")", rel, "suppressed"


def check_function(mod: Module, qual: str, fn: FuncNode) -> Function:
    doc = ast.get_docstring(fn, clean=False) or ""
    promised: Dict[str, str] = {}
    for _, text, style in documented(doc):
        promised.setdefault(mod.resolve_text(text), style)
    findings: List[Finding] = []
    for exc, style in promised.items():
        for node in _walk(fn.body):
            if isinstance(node, ast.Try):
                hits = list(_try_findings(mod, node, exc))
            elif isinstance(node, ast.With):
                hits = list(_suppress_findings(mod, node, exc))
            else:
                continue
            for line, construct, rel, reason in hits:
                findings.append(Finding(line, qual, _display_name(exc), style, construct, rel, reason))
    findings.sort(key=lambda f: (f.line, f.exception, f.construct))
    last = getattr(fn, "end_lineno", None) or fn.lineno
    return Function(qual, fn.lineno, last, len(promised), tuple(findings))


def functions(tree: ast.Module) -> Iterator[Tuple[str, FuncNode]]:
    """Yield (qualified name, node) for every function and method, in order."""
    todo: List[Tuple[str, ast.AST]] = [("", n) for n in reversed(tree.body)]
    while todo:
        prefix, node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            qual = prefix + node.name
            if not isinstance(node, ast.ClassDef):
                yield qual, node
            todo.extend((qual + ".", n) for n in reversed(list(ast.iter_child_nodes(node))))
        else:
            todo.extend((prefix, n) for n in reversed(list(ast.iter_child_nodes(node))))


def check_source(tree: ast.Module) -> List[Function]:
    mod = Module(tree)
    return [check_function(mod, q, fn) for q, fn in functions(tree)]
