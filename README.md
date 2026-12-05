# docstring-raises-check

[![Checks](https://github.com/bde-labs/docstring-raises-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/docstring-raises-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

An offline checker for Python source. It reads the exceptions a function's docstring promises to raise, then finds `try`/`except` handlers and `contextlib.suppress(...)` blocks in that function that swallow one of them.

A common way to clear a lint warning about a broad `except Exception:` is to narrow it to the exact exception the function is documented to raise. The warning goes away and CI turns green, but the promised exception still never reaches the caller. This tool catches that pattern without running the code.

It reads only the files you name, writes nothing, never imports or runs the code it checks, and never uses the network. Python 3.9 or later, standard library only.

## Run

```
python3 -B -m docstring_raises_check [--json] [--diff DIFF] FILE.py [FILE.py ...]
```

Each finding is one line:

```
<file>:<line>: <function>: swallows <exception> (documented, <style>) via <construct>; <reason>
```

The line is the `except` line or the `with` line. The function name includes its class and enclosing functions (`Parser.read`, `outer.helper`). After the findings comes one `result:` line. `--json` prints one JSON object (`files`, `functions`, `findings`, and `diff_added_lines` in diff mode) with sorted keys. Each finding has `file`, `line`, `function`, `exception`, `style` (`google`, `numpy`, `sphinx`), `construct`, `relation` (`all`, `same`, `base`, `subclass`) and `reason` (`none` for no re-raise, `nested`, `converted`, `suppressed`).

Exit codes: 0 when there is no finding, 1 when there is at least one, 2 for a usage problem, a file that cannot be read, a file that is not valid Python for the running interpreter, or a diff that cannot be read. Exit 2 prints one `error:` line and the usage line on stderr and nothing on stdout.

## Docstring forms

Only these three forms are read; any other text is ignored (fail closed):

- Google: a `Raises:` line alone, then entries `Name: text` one indent level deeper. The section ends at the first line indented no deeper than `Raises:`.
- NumPy: a `Raises` line alone over a line of dashes, then lines `Name` or `Name, Name` at the heading's indent, up to the next heading (a line over a line of dashes). A NumPy heading on the docstring's first line is not read.
- Sphinx: `:raises Name:`, `:raise Name:`, `:except Name:` or `:exception Name:` at the start of a line.

A name is ASCII letters, digits and underscores, optionally dotted (`json.JSONDecodeError`).

## How names are resolved

Statically, from the module's top-level `import`, `import ... as`, `from ... import` lines and top-level `class` statements. Relative imports are not followed.

- Built-in exceptions use a fixed copy of Python's built-in tree. `IOError` and `EnvironmentError` are read as `OSError`.
- A short allowlist of stdlib classes is known: `binascii.Error`, `configparser.Error`, `csv.Error`, `json.JSONDecodeError`, `pickle.PickleError`, `pickle.PicklingError`, `pickle.UnpicklingError`, `re.error`, `shutil.Error`, `struct.error`, `subprocess.SubprocessError`, `subprocess.CalledProcessError`, `subprocess.TimeoutExpired`, `tarfile.TarError`, `unittest.SkipTest`, `urllib.error.URLError`, `urllib.error.HTTPError`, `zipfile.BadZipFile`.
- A class defined at the top of the same module uses its written bases.
- Any other name is assumed to derive from `Exception`.

## What counts as swallowing

For each documented exception E, in that function's own body (nested functions and classes are checked on their own):

- An `except` clause whose type is E, a base class of E, or bare `except:` catches E. Within one `try`, only the first clause that catches E counts; a clause before it that catches only a subclass of E is checked too and marked `catches only a subclass`.
- Such a clause swallows E unless its first top-level `raise` statement, reached before any top-level `return`, `continue` or `break`, is `raise`, `raise <the as-name>`, or a `raise` of E or a subclass of E. The reason is `no re-raise`, `the only re-raise is nested or unreachable` (for example `if strict: raise`, so a conditional re-raise is reported), or `the handler raises a different exception` (for example `raise RuntimeError(...) from err`).
- `with contextlib.suppress(...)` naming E, a base class or a subclass of E always swallows (`suppress() never re-raises`). Each matching argument is one finding.

## Diff mode

`--diff DIFF` reads a unified diff (`git diff` or `diff -u`) and reports only functions whose lines (from `def` to the end of the body) include a line the diff adds. Files not named in the diff get no findings. A file is matched when its path, as given, equals the diff's `+++` path (without `b/`) or ends with `/` and that path. Text before the first file header is skipped; after it, every line must be a diff line, or the run stops with exit 2. Quoted file names are not supported.

## Not checked

Whether the `try` body can raise E at all, names imported from other modules of the same project, `except*`, `async with`, re-raises in called helpers, `sys.exit` and similar exits, and whether the docstring itself is right. A finding is a mismatch between the docstring and the handler, not proof of a bug.

## Samples and tests

`samples/swallowed.py` and `samples/clean.py` are made-up modules, and `samples/change.diff` is a made-up change to `swallowed.py`:

```
python3 -B -m docstring_raises_check samples/swallowed.py                         # 8 findings, exit 1
python3 -B -m docstring_raises_check samples/clean.py                             # exit 0
python3 -B -m docstring_raises_check --diff samples/change.diff samples/swallowed.py  # 2 findings, exit 1
```

`bash check` runs the unit tests and these three commands offline.

## Prior art

The idea follows "Green CI, Swallowed Errors" (arXiv:2612.02421), whose replication repository ships a short MIT-licensed `contract_check.py` for built-in exceptions in Google-style docstrings. This project is a separate implementation; it copies no code.

## Quickstart

Run directly with `uvx` or install with `pipx` / `pip` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own file or directory
uvx --from git+https://github.com/bde-labs/docstring-raises-check docstring-raises-check path/to/module.py

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/docstring-raises-check
docstring-raises-check path/to/module.py

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/docstring-raises-check.git && cd docstring-raises-check
python3 -B -m docstring_raises_check samples/swallowed.py
```

## Contributing

Bug reports, sanitized edge-case fixtures, and rule ideas are welcome. Open an [issue](https://github.com/bde-labs/docstring-raises-check/issues) or start a [discussion](https://github.com/bde-labs/docstring-raises-check/discussions). Run `bash check` from the repository root to verify all tests offline.
