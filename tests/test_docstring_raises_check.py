"""Offline tests. Every source and diff is made up and built in memory or read from samples/."""
import builtins
import importlib
import io
import json
import os
import textwrap
import unittest
from typing import Dict, List, Tuple

from docstring_raises_check import hierarchy
from docstring_raises_check.cli import main

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(files: Dict[str, str], *args: str) -> Tuple[int, str, str]:
    def reader(path: str) -> bytes:
        if path.startswith("samples/"):
            with open(os.path.join(ROOT, path), "rb") as f:
                return f.read()
        if path == "dir":
            raise IsADirectoryError(path)
        if path not in files:
            raise FileNotFoundError(path)
        data = files[path]
        return data.encode("utf-8") if isinstance(data, str) else data

    out, err = io.StringIO(), io.StringIO()
    code = main(list(args), out, err, reader)
    return code, out.getvalue(), err.getvalue()


def findings(src: str) -> List[dict]:
    code, out, err = run({"m.py": textwrap.dedent(src)}, "--json", "m.py")
    report = json.loads(out)
    assert code == (1 if report["findings"] else 0) and err == ""
    return report["findings"]


def short(src: str) -> List[Tuple[str, str, str, str]]:
    return [(d["function"], d["exception"], d["construct"], d["relation"] + "/" + d["reason"])
            for d in findings(src)]


class StyleTests(unittest.TestCase):
    def test_google_raises_section(self) -> None:
        self.assertEqual(short('''
            def f(x):
                """Do it.

                Args:
                    x: A value.

                Raises:
                    ValueError: If x is bad.
                        Details: in the notes.
                """
                try:
                    return int(x)
                except Exception:
                    pass
            '''), [("f", "ValueError", "except Exception", "base/none")])
        tabbed = 'def g(t):\n    """Get it.\n\n    Raises:\n    \tKeyError: missing.\n    """\n    try:\n        return t[0]\n    except KeyError:\n        return None\n'
        self.assertEqual([d["exception"] for d in findings(tabbed)], ["KeyError"])

    def test_numpy_raises_section(self) -> None:
        self.assertEqual(short('''
            def f(x):
                """Do it.

                Raises
                ------
                ValueError, TypeError
                    If x is bad.
                    KeyError

                Notes
                -----
                KeyError
                """
                try:
                    return int(x)
                except (TypeError, KeyError):
                    return 0
            '''), [("f", "TypeError", "except TypeError", "same/none")])

    def test_sphinx_raises_fields(self) -> None:
        got = short('''
            def f(x):
                """Do it.

                :param x: A value.
                :raises ValueError: one
                :raise TypeError: two
                :except KeyError: three
                :exception IndexError: four
                """
                try:
                    return x[0]
                except:
                    return None
            ''')
        self.assertEqual([g[1] for g in got], ["IndexError", "KeyError", "TypeError", "ValueError"])
        self.assertEqual({g[2] + " " + g[3] for g in got}, {"bare except all/none"})
        self.assertEqual({d["style"] for d in findings('''
            def f(x):
                """:raises ValueError: one"""
                try:
                    return x
                except ValueError:
                    return None
            ''')}, {"sphinx"})

    def test_google_section_ends_on_dedent(self) -> None:
        self.assertEqual(short('''
            def f(x):
                """Do it.

                Raises: see below.
                    KeyError: not a section.

                Raises:
                    ValueError: If x is bad.
                Note:
                    TypeError: not in the section.
                """
                try:
                    return x
                except (KeyError, TypeError):
                    return None
                except ValueError:
                    return None
            '''), [("f", "ValueError", "except ValueError", "same/none")])

    def test_unparsed_entries_ignored(self) -> None:
        code, out, _ = run({"m.py": textwrap.dedent('''
            def f(x):
                """Raises:
                    `ValueError`: quoted.
                    Value Error: two words.
                    Valu\u00e9Error: not ASCII.

                Raises ValueError when bad.
                :raises: ValueError
                """
                try:
                    return x
                except Exception:
                    return None
            ''')}, "m.py")
        self.assertEqual((code, out), (0, "result: 1 file(s), 0 function(s) with documented exceptions, 0 finding(s)\n"))

    def test_no_docstring_no_findings(self) -> None:
        self.assertEqual(short('''
            def f(x):
                try:
                    return x
                except Exception:
                    pass
            '''), [])


class ResolutionTests(unittest.TestCase):
    def test_stdlib_qualified_and_imported(self) -> None:
        self.assertEqual(short('''
            import json as j
            from json import JSONDecodeError
            from urllib import error as uerr
            from .json import JSONDecodeError as VendoredError

            def f(t):
                """Raises:
                    json.JSONDecodeError: bad.
                """
                try:
                    return j.loads(t)
                except j.JSONDecodeError:
                    return None

            def g(t):
                """Raises:
                    JSONDecodeError: bad.
                """
                try:
                    return j.loads(t)
                except ValueError:
                    return None

            def h(u):
                """Raises:
                    urllib.error.HTTPError: bad.
                    VendoredError: not the stdlib class.
                """
                try:
                    return u.open()
                except ValueError:
                    return None
                except uerr.URLError:
                    return None
            '''), [("f", "json.JSONDecodeError", "except j.JSONDecodeError", "same/none"),
                   ("g", "json.JSONDecodeError", "except ValueError", "base/none"),
                   ("h", "urllib.error.HTTPError", "except uerr.URLError", "base/none")])

    def test_local_subclass_chain(self) -> None:
        self.assertEqual(short('''
            class A(ValueError):
                pass

            class B(A):
                pass

            class Loop1(Loop2):
                pass

            class Loop2(Loop1):
                pass

            def f(x):
                """:raises B: bad."""
                try:
                    return x
                except ValueError:
                    return None

            def loop(x):
                """:raises Loop1: bad."""
                try:
                    return x
                except ValueError:
                    return None

            def g(x):
                """:raises A: bad."""
                try:
                    return x
                except B:
                    return None
                except TypeError:
                    return None
            '''), [("f", "B", "except ValueError", "base/none"),
                   ("g", "A", "except B", "subclass/none")])

    def test_unknown_names_assumed_exception(self) -> None:
        self.assertEqual(short('''
            import pkg

            def f(x):
                """Raises:
                    pkg.Error: bad.
                """
                try:
                    return x
                except KeyboardInterrupt:
                    return 1
                except pkg.Other:
                    return 2
                except pkg.Error:
                    return 3

            def g(x):
                """Raises:
                    pkg.Error: bad.
                """
                try:
                    return x
                except Exception:
                    return None
            '''), [("f", "pkg.Error", "except pkg.Error", "same/none"),
                   ("g", "pkg.Error", "except Exception", "base/none")])

    def test_base_exception_only_classes(self) -> None:
        self.assertEqual(short('''
            def f(x):
                """Raises:
                    KeyboardInterrupt: on ctrl-c.
                """
                try:
                    return x
                except Exception:
                    return 1
                except BaseException:
                    return 2

            def g(x):
                """Raises:
                    SystemExit: on exit.
                """
                try:
                    return x
                except:
                    return 3
            '''), [("f", "KeyboardInterrupt", "except BaseException", "base/none"),
                   ("g", "SystemExit", "bare except", "all/none")])

    def test_local_class_without_bases(self) -> None:
        self.assertEqual(short('''
            class Plain:
                pass

            class Root(object):
                pass

            def f(x):
                """Raises:
                    Plain: never.
                    Root: never.
                """
                try:
                    return x
                except Exception:
                    return None
            '''), [])

    def test_builtins_qualified_and_imported_aliases(self) -> None:
        self.assertEqual(short('''
            import builtins
            import builtins as bi
            from builtins import ValueError as Invalid, IOError as MyIO

            def f(x):
                """Raises:
                    ValueError: bad.
                """
                try:
                    return x
                except builtins.Exception:
                    return None

            def g(x):
                """Raises:
                    Invalid: bad.
                """
                try:
                    return x
                except ValueError:
                    return None

            def h(x):
                """Raises:
                    MyIO: bad.
                """
                try:
                    return x
                except bi.OSError:
                    return None
            '''), [
            ("f", "ValueError", "except builtins.Exception", "base/none"),
            ("g", "ValueError", "except ValueError", "same/none"),
            ("h", "OSError", "except bi.OSError", "same/none"),
        ])

    def test_local_class_replaces_imported_name(self) -> None:
        self.assertEqual(short('''
            from some_library import Error

            class Error(ValueError):
                pass

            def f(x):
                """Raises:
                    Error: bad.
                """
                try:
                    return x
                except ValueError:
                    return None
            '''), [("f", "Error", "except ValueError", "base/none")])

        self.assertEqual(short('''
            import some_library
            from some_library import Error

            class Error(Error):
                pass

            def f(x):
                """Raises:
                    Error: bad.
                """
                try:
                    return x
                except some_library.Error:
                    return None
            '''), [("f", "Error", "except some_library.Error", "base/none")])

    def test_local_class_shadowing_builtin_stays_distinct_from_qualified_builtin(self) -> None:
        self.assertEqual(short('''
            import builtins
            import json

            class ValueError(TypeError):
                pass

            def f(x):
                """Raises:
                    ValueError: local error.
                """
                try:
                    return x
                except builtins.ValueError:
                    return None

            def g(x):
                """Raises:
                    ValueError: local error.
                """
                try:
                    return x
                except TypeError:
                    return None

            def h(x):
                """Raises:
                    json.JSONDecodeError: stdlib error.
                """
                try:
                    return x
                except ValueError:
                    return None
            '''), [("g", "ValueError", "except TypeError", "base/none")])

        self.assertEqual(short('''
            import builtins

            class ValueError(ValueError):
                pass

            def f(x):
                """Raises:
                    ValueError: local subclass of builtin.
                """
                try:
                    return x
                except builtins.ValueError:
                    return None

            def g(x):
                """Raises:
                    builtins.ValueError: builtin error.
                """
                try:
                    return x
                except ValueError:
                    return None
            '''), [
            ("f", "ValueError", "except builtins.ValueError", "base/none"),
            ("g", "ValueError", "except ValueError", "subclass/none"),
        ])

    def test_relative_import_shadows_builtin_and_prior_imports(self) -> None:
        self.assertEqual(short('''
            import builtins
            import json
            from json import JSONDecodeError
            class Local(ValueError):
                pass
            from .errors import ValueError
            from .errors import JSONDecodeError
            from .errors import Local
            from ..errors import ValueError as ParentValueError
            from . import json

            def f(x):
                """Raises:
                    ValueError: local error.
                """
                try:
                    return x
                except builtins.ValueError:
                    return None

            def g(x):
                """Raises:
                    ValueError: local error.
                """
                try:
                    return x
                except ValueError:
                    return None

            def h(x):
                """Raises:
                    JSONDecodeError: local error.
                """
                try:
                    return x
                except builtins.ValueError:
                    return None

            def k(x):
                """Raises:
                    builtins.ValueError: stdlib builtin.
                """
                try:
                    return x
                except json.JSONDecodeError:
                    return None

            def m(x):
                """Raises:
                    json.JSONDecodeError: local module error.
                """
                try:
                    return x
                except Exception:
                    return None

            def n(x):
                """Raises:
                    Local: relative import replaced local class.
                    ValueError: distinct from parent package error.
                """
                try:
                    return x
                except builtins.ValueError:
                    return None
                except ParentValueError:
                    return None
            '''), [
            ("g", ".errors.ValueError", "except ValueError", "same/none"),
            ("m", ".json.JSONDecodeError", "except Exception", "base/none"),
        ])

    def test_redefined_local_class_preserves_prior_subclass_ancestry(self) -> None:
        self.assertEqual(short('''
            class Error(ValueError):
                pass

            class Child(Error):
                pass

            class Error(TypeError):
                pass

            def f(x):
                """Raises:
                    Child: bad.
                """
                try:
                    return x
                except ValueError:
                    return 1

            def g(x):
                """Raises:
                    Child: bad.
                """
                try:
                    return x
                except TypeError:
                    return 2

            def h(x):
                """Raises:
                    Child: bad.
                """
                try:
                    return x
                except Error:
                    return 3

            def k(x):
                """Raises:
                    Error: bad.
                """
                try:
                    return x
                except TypeError:
                    return 4
            '''), [
            ("f", "Child", "except ValueError", "base/none"),
            ("k", "Error", "except TypeError", "base/none"),
        ])

        self.assertEqual(short('''
            class Error(ValueError):
                pass

            class Error(Error):
                pass

            class Child(Error):
                pass

            from other_mod import Error

            def f(x):
                """Raises:
                    Child: bad.
                """
                try:
                    return x
                except ValueError:
                    return 1

            def g(x):
                """Raises:
                    Child: bad.
                """
                try:
                    return x
                except Error:
                    return 2
            '''), [
            ("f", "Child", "except ValueError", "base/none"),
        ])

    def test_alias_ioerror(self) -> None:
        self.assertEqual(short('''
            def f(p):
                """Raises:
                    IOError: bad.
                """
                try:
                    return open(p)
                except EnvironmentError:
                    return None
            '''), [("f", "OSError", "except EnvironmentError", "same/none")])

    def test_builtin_table_matches_runtime(self) -> None:
        matched = 0
        for name, parents in hierarchy.BUILTIN_PARENTS.items():
            cls = vars(builtins).get(name)
            if cls is not None:
                matched += 1
                self.assertEqual(parents, tuple(b.__name__ for b in cls.__bases__ if b is not object), name)
        self.assertGreaterEqual(matched, 64)
        self.assertEqual(len(hierarchy.BUILTIN_PARENTS), 68)
        for alias, name in hierarchy.ALIASES.items():
            self.assertIs(vars(builtins)[alias], vars(builtins)[name])

    def test_stdlib_table_matches_runtime(self) -> None:
        def load(dotted: str) -> type:
            if dotted in vars(builtins):
                return vars(builtins)[dotted]
            mod, _, attr = dotted.rpartition(".")
            return getattr(importlib.import_module(mod), attr)

        self.assertEqual(len(hierarchy.STDLIB_PARENTS), 18)
        for name, parents in hierarchy.STDLIB_PARENTS.items():
            self.assertEqual(len(parents), 1, name)
            self.assertIn(load(parents[0]), load(name).__mro__[1:2], name)


class HandlerTests(unittest.TestCase):
    def test_tuple_handler_names_one_type(self) -> None:
        self.assertEqual(short('''
            def f(x):
                """Raises:
                    ValueError: bad.
                """
                try:
                    return x
                except (TypeError, ValueError, Exception):
                    return None

            def g(p):
                """Raises:
                    OSError: bad.
                """
                try:
                    return open(p)
                except (FileNotFoundError, OSError):
                    return None
            '''), [("f", "ValueError", "except ValueError", "same/none"),
                   ("g", "OSError", "except OSError", "same/none")])
        chain = ".".join(["a"] * 1200)
        deep = 'def h(x):\n    """Raises:\n        %s: deep.\n    """\n    try:\n        return x\n    except %s:\n        pass\n' % (chain, chain)
        self.assertEqual([d["construct"] for d in findings(deep)], ["except " + chain])

    def test_reraise_forms_clean(self) -> None:
        self.assertEqual(short('''
            class Sub(ValueError):
                pass

            def f(x):
                """Raises:
                    ValueError: bad.
                """
                try:
                    a = int(x)
                except ValueError:
                    raise
                try:
                    b = int(x)
                except ValueError as err:
                    print(err)
                    raise err
                try:
                    c = int(x)
                except ValueError as err:
                    raise err from None
                try:
                    d = int(x)
                except Exception:
                    raise ValueError("again")
                try:
                    e = int(x)
                except ValueError:
                    raise Sub
                try:
                    g = int(x)
                except TypeError:
                    return None
                return a + b + c + d + e + g
            '''), [])

    def test_converted_and_nested(self) -> None:
        self.assertEqual(short('''
            def f(x, strict):
                """Raises:
                    ValueError: bad.
                """
                try:
                    a = int(x)
                except ValueError as err:
                    raise RuntimeError("no") from err
                try:
                    b = int(x)
                except ValueError:
                    if strict:
                        raise
                    b = 0
                try:
                    c = int(x)
                except ValueError:
                    return None
                    raise
                try:
                    d = int(x)
                except ValueError:
                    def later():
                        raise
                    d = later
                try:
                    e = int(x)
                except ValueError as err:
                    raise problem
                return a, b, c, d, e
            '''), [("f", "ValueError", "except ValueError", "same/converted"),
                   ("f", "ValueError", "except ValueError", "same/nested"),
                   ("f", "ValueError", "except ValueError", "same/nested"),
                   ("f", "ValueError", "except ValueError", "same/none"),
                   ("f", "ValueError", "except ValueError", "same/converted")])

    def test_handler_order(self) -> None:
        self.assertEqual(short('''
            def f(t, k):
                """Raises:
                    ValueError: bad.
                    LookupError: missing.
                """
                try:
                    return t[int(k)]
                except ValueError:
                    raise
                except KeyError:
                    return None
                except LookupError:
                    raise
                except Exception:
                    return None

            def g(t, k):
                """Raises:
                    LookupError: missing.
                """
                try:
                    return t[k]
                except KeyError:
                    raise
                except LookupError:
                    return None
            '''), [("f", "LookupError", "except KeyError", "subclass/none"),
                   ("g", "LookupError", "except LookupError", "same/none")])

    def test_suppress_forms(self) -> None:
        self.assertEqual(short('''
            import contextlib
            import contextlib as cl
            from contextlib import suppress

            def f(t, k):
                """Raises:
                    KeyError: missing.
                """
                with contextlib.suppress(KeyError):
                    del t[k]
                with suppress(OSError), suppress(LookupError):
                    del t[k]
                with cl.suppress(TypeError, Exception):
                    del t[k]
                with open(k) as fh, other.suppress(KeyError):
                    del t[fh]
            '''), [("f", "KeyError", "contextlib.suppress(KeyError)", "same/suppressed"),
                   ("f", "KeyError", "contextlib.suppress(LookupError)", "base/suppressed"),
                   ("f", "KeyError", "contextlib.suppress(Exception)", "base/suppressed")])

    def test_scopes_and_names(self) -> None:
        self.assertEqual(short('''
            class C:
                """Raises:
                    ValueError: a class is not a function.
                """
                try:
                    import fast
                except ValueError:
                    fast = None

                def m(self, x):
                    """Raises:
                        ValueError: bad.
                    """
                    def inner():
                        try:
                            return int(x)
                        except ValueError:
                            return 0
                    try:
                        return inner()
                    except ValueError:
                        return 0

            async def outer(x):
                async def helper(y):
                    """:raises KeyError: missing."""
                    try:
                        return y[x]
                    except KeyError:
                        return None
                return helper
            '''), [("C.m", "ValueError", "except ValueError", "same/none"),
                   ("outer.helper", "KeyError", "except KeyError", "same/none")])


class DiffTests(unittest.TestCase):
    def test_diff_scopes_to_touched_functions(self) -> None:
        code, out, err = run({}, "--diff", "samples/change.diff", "samples/swallowed.py", "samples/clean.py")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out.splitlines(), [
            "samples/swallowed.py:32: load_config: swallows json.JSONDecodeError (documented, numpy) "
            "via except json.JSONDecodeError; no re-raise",
            "samples/swallowed.py:102: to_int: swallows ValueError (documented, google) "
            "via except ValueError; the handler raises a different exception",
            "result: 2 file(s), 2 function(s) with documented exceptions, 2 finding(s), "
            "diff scope 3 added line(s)",
        ])

    def test_diff_path_matching(self) -> None:
        src = 'def f(x):\n    """:raises ValueError: bad."""\n    try:\n        return x\n    except ValueError:\n        pass\n'
        diff = ("diff --git a/pkg/m.py b/pkg/m.py\n--- a/pkg/m.py\n+++ b/pkg/m.py\n@@ -9 +5 @@\n-        raise\n+        pass\n"
                "--- a/gone.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x = 1\n")
        files = {"d": diff, "./pkg/m.py": src, "src/pkg/m.py": src, "m.py": src, "other/m.py": src}
        code, out, _ = run(files, "--json", "--diff", "d", "./pkg/m.py", "src/pkg/m.py", "m.py", "other/m.py")
        report = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual([d["file"] for d in report["findings"]], ["./pkg/m.py", "src/pkg/m.py"])
        self.assertEqual(report["diff_added_lines"], 2)

    def test_diff_tolerated_forms(self) -> None:
        src = "def f(x):\n    return x\n"
        diff = ("From 1 Mon Sep 17 00:00:00 2001\nSubject: made-up change\n\n"
                "--- m.py\t2026-01-01 00:00:00\r\n+++ m.py\t2026-01-01 00:00:01\r\n"
                "@@ -1,2 +1,2 @@\r\n def f(x):\r\n-    return 1\r\n+    return x\r\n\\ No newline at end of file\n")
        code, out, err = run({"d": diff, "m.py": src}, "--diff", "d", "m.py")
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith(", 0 finding(s), diff scope 1 added line(s)\n"))

    def test_diff_errors_exit_2(self) -> None:
        head = "--- a/m.py\n+++ b/m.py\n"
        bad = {
            head + "@@ -1,2 +1 @@\n-a\n+b\n+c\n": "d: line 6: hunk does not match its header",
            head + "@@ -1 +1 @@\n-a\n+b\nnoise\n": "d: line 6: not a unified diff line",
            '--- "a/m.py"\n+++ "b/m.py"\n': "d: line 2: quoted file names are not supported",
            "+++ b/m.py\n": "d: line 1: '+++' without '---'",
            "diff --git a/m.py b/m.py\n+++ b/m.py\n": "d: line 2: '+++' without '---'",
            head + "@@ -1 +1,2 @@\n-a\n b\n+c\n": "d: line 5: hunk does not match its header",
            head + "@@ -1 +1,2 @@\n-a\n-b\n+c\n": "d: line 5: hunk does not match its header",
            head + "@@ -1 +1 @@\n-a\n+b\n--- a/n.py\n@@ -1 +1 @@\n": "d: line 7: not a unified diff line",
            head + "@@ -1,3 +1,3 @@\n a\n": "d: the last hunk ends early",
            b"--- a/m.py\n+++ b/\xff.py\n": "d: diff is not UTF-8",
        }
        for diff, msg in bad.items():
            code, out, err = run({"d": diff, "m.py": "x = 1\n"}, "--diff", "d", "m.py")
            self.assertEqual((code, out), (2, ""), msg)
            self.assertEqual(err.splitlines()[0], "docstring-raises-check: error: " + msg)


class CliTests(unittest.TestCase):
    def test_samples_text_output(self) -> None:
        code, out, err = run({}, "samples/swallowed.py")
        self.assertEqual((code, err), (1, ""))
        p = "samples/swallowed.py:"
        self.assertEqual(out.splitlines(), [
            p + "18: parse_port: swallows ValueError (documented, google) via except Exception; no re-raise",
            p + "32: load_config: swallows json.JSONDecodeError (documented, numpy) via except json.JSONDecodeError; no re-raise",
            p + "43: check_settings: swallows SettingsError (documented, sphinx) via except ValueError; no re-raise",
            p + "55: first_name: swallows KeyError (documented, google) via bare except; no re-raise",
            p + "67: read_text: swallows OSError (documented, sphinx) via except FileNotFoundError; no re-raise; catches only a subclass",
            p + "76: drop_key: swallows KeyError (documented, sphinx) via contextlib.suppress(KeyError); suppress() never re-raises",
            p + "88: to_float: swallows ValueError (documented, google) via except ValueError; the only re-raise is nested or unreachable",
            p + "102: to_int: swallows ValueError (documented, google) via except ValueError; the handler raises a different exception",
            "result: 1 file(s), 8 function(s) with documented exceptions, 8 finding(s)",
        ])
        self.assertEqual(run({}, "samples/clean.py"), (
            0, "result: 1 file(s), 6 function(s) with documented exceptions, 0 finding(s)\n", ""))

    def test_json_output(self) -> None:
        first = run({}, "--json", "samples/clean.py", "samples/swallowed.py")
        self.assertEqual(first, run({}, "--json", "samples/clean.py", "samples/swallowed.py"))
        report = json.loads(first[1])
        self.assertEqual(sorted(report), ["files", "findings", "functions"])
        self.assertEqual((report["files"], report["functions"], len(report["findings"])), (2, 14, 8))
        self.assertEqual(report["findings"][4], {
            "construct": "except FileNotFoundError", "exception": "OSError", "file": "samples/swallowed.py",
            "function": "read_text", "line": 67, "reason": "none", "relation": "subclass", "style": "sphinx"})

    def test_file_order_follows_arguments(self) -> None:
        src = 'def f(x):\n    """:raises ValueError: bad."""\n    try:\n        return x\n    except ValueError:\n        pass\n'
        code, out, _ = run({"b.py": "\n" + src, "a.py": src}, "b.py", "a.py")
        self.assertEqual([line.split(":")[0:2] for line in out.splitlines()[:2]], [["b.py", "6"], ["a.py", "5"]])

    def test_input_errors_exit_2(self) -> None:
        files = {"ok.py": "x = 1\n", "bad.py": "def f(:\n", "nul.py": b"x = 1\0\n", "d": ""}
        cases = [
            ([], "no Python file given"),
            (["--yaml", "ok.py"], "unknown option --yaml"),
            (["ok.py", "--diff"], "--diff needs exactly one file"),
            (["--diff", "d", "--diff", "d", "ok.py"], "--diff needs exactly one file"),
            (["missing.py"], "missing.py: no such file"),
            (["dir"], "dir: is a directory"),
            (["ok.py", "bad.py"], "bad.py: syntax error at line 1"),
            (["--json", "nul.py"], "nul.py: contains a NUL byte"),
        ]
        for argv, msg in cases:
            code, out, err = run(files, *argv)
            self.assertEqual((code, out), (2, ""), argv)
            first, usage = err.splitlines()
            self.assertTrue(first.startswith("docstring-raises-check: error: " + msg), err)
            self.assertTrue(usage.startswith("usage: docstring-raises-check "))
        self.assertEqual(run(files, "--", "ok.py")[0], 0)


if __name__ == "__main__":
    unittest.main()
