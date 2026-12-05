"""Made-up functions whose handlers swallow exceptions their docstrings promise."""
import contextlib
import json


class SettingsError(ValueError):
    """A made-up error for bad settings."""


def parse_port(text):
    """Parse a port number.

    Raises:
        ValueError: If the text is not a whole number.
    """
    try:
        return int(text)
    except Exception:
        return None


def load_config(text):
    """Load a settings document.

    Raises
    ------
    json.JSONDecodeError
        If the text is not JSON.
    """
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {}


def check_settings(data):
    """Check a settings mapping.

    :raises SettingsError: If a value is out of range.
    """
    try:
        validate(data)
    except ValueError:
        pass


def first_name(table):
    """Return the first name.

    Raises:
        KeyError: If the table has no names.
    """
    try:
        return table["names"][0]
    except:
        return ""


def read_text(path):
    """Read a file.

    :raises OSError: If the file cannot be read.
    """
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return ""


def drop_key(table, key):
    """Remove a key.

    :raise KeyError: If the key is missing.
    """
    with contextlib.suppress(KeyError):
        del table[key]


def to_float(text, strict):
    """Convert text.

    Raises:
        ValueError: If the text is not a number.
    """
    try:
        return float(text)
    except ValueError:
        if strict:
            raise
        return 0.0


def to_int(text):
    """Convert text.

    Raises:
        ValueError: If the text is not a number.
    """
    try:
        return int(text)
    except ValueError as err:
        raise RuntimeError("bad number") from err


def validate(data):
    """Made-up helper with no documented exceptions."""
    return data
