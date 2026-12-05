"""Static exception hierarchy: built-in classes and a small stdlib allowlist.

Nothing here imports or runs the code being checked.
"""
from typing import Dict, FrozenSet, Set, Tuple

# "Parent: child child ..." -- the built-in exception tree (Python 3.9 to 3.13).
_BUILTIN_TREE = """
BaseException: Exception GeneratorExit KeyboardInterrupt SystemExit BaseExceptionGroup
BaseExceptionGroup: ExceptionGroup
Exception: ArithmeticError AssertionError AttributeError BufferError EOFError
Exception: ExceptionGroup ImportError LookupError MemoryError NameError OSError
Exception: ReferenceError RuntimeError StopAsyncIteration StopIteration SyntaxError
Exception: SystemError TypeError ValueError Warning
ArithmeticError: FloatingPointError OverflowError ZeroDivisionError
ImportError: ModuleNotFoundError
LookupError: IndexError KeyError
NameError: UnboundLocalError
OSError: BlockingIOError ChildProcessError ConnectionError FileExistsError
OSError: FileNotFoundError InterruptedError IsADirectoryError NotADirectoryError
OSError: PermissionError ProcessLookupError TimeoutError
ConnectionError: BrokenPipeError ConnectionAbortedError ConnectionRefusedError
ConnectionError: ConnectionResetError
RuntimeError: NotImplementedError PythonFinalizationError RecursionError
SyntaxError: IndentationError
IndentationError: TabError
ValueError: UnicodeError
UnicodeError: UnicodeDecodeError UnicodeEncodeError UnicodeTranslateError
Warning: BytesWarning DeprecationWarning EncodingWarning FutureWarning ImportWarning
Warning: PendingDeprecationWarning ResourceWarning RuntimeWarning SyntaxWarning
Warning: UnicodeWarning UserWarning
"""

# Stdlib classes the checker knows, each with its one parent.
_STDLIB_TREE = """
Exception: configparser.Error csv.Error pickle.PickleError re.error struct.error
Exception: subprocess.SubprocessError tarfile.TarError unittest.SkipTest
Exception: zipfile.BadZipFile
ValueError: binascii.Error json.JSONDecodeError
OSError: shutil.Error urllib.error.URLError
urllib.error.URLError: urllib.error.HTTPError
pickle.PickleError: pickle.PicklingError pickle.UnpicklingError
subprocess.SubprocessError: subprocess.CalledProcessError subprocess.TimeoutExpired
"""

ALIASES: Dict[str, str] = {"IOError": "OSError", "EnvironmentError": "OSError"}


def _parse(tree: str) -> Dict[str, Tuple[str, ...]]:
    parents: Dict[str, Tuple[str, ...]] = {}
    for line in tree.strip().splitlines():
        parent, children = line.split(":", 1)
        for child in children.split():
            parents[child] = parents.get(child, ()) + (parent,)
    return parents


BUILTIN_PARENTS = _parse(_BUILTIN_TREE)
BUILTIN_PARENTS["BaseException"] = ()
STDLIB_PARENTS = _parse(_STDLIB_TREE)
ASSUMED = ("Exception", "BaseException")


def ancestors(name: str, parents: Dict[str, Tuple[str, ...]]) -> FrozenSet[str]:
    """Return name plus every class it derives from.

    A name with no known parents is assumed to derive from Exception.
    """
    seen: Set[str] = set()
    todo = [name]
    while todo:
        cur = todo.pop()
        if cur in seen:
            continue
        seen.add(cur)
        if cur in parents:
            todo.extend(parents[cur])
        else:
            todo.extend(ASSUMED)
    return frozenset(seen)
