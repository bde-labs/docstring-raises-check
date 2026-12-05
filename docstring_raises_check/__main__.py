"""Run the checker: python3 -B -m docstring_raises_check [--json] [--diff DIFF] FILE.py..."""
import sys

from .cli import main


def main_cli() -> None:
    raise SystemExit(main(sys.argv[1:], sys.stdout, sys.stderr))


if __name__ == "__main__":
    main_cli()
