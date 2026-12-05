"""Made-up functions that keep the exceptions their docstrings promise."""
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
    except ValueError:
        raise


def load_config(text):
    """Load a settings document.

    Raises
    ------
    json.JSONDecodeError
        If the text is not JSON.
    """
    try:
        return json.loads(text)
    except json.JSONDecodeError as err:
        print("bad settings")
        raise err


def check_settings(data):
    """Check a settings mapping.

    :raises SettingsError: If a value is out of range.
    """
    try:
        return int(data["port"])
    except ValueError as err:
        raise SettingsError("bad port") from err
    except Exception:
        return None


def first_name(table):
    """Return the first name.

    Raises:
        KeyError: If the table has no names.
    """
    try:
        return table["names"][0]
    except IndexError:
        return ""


def drop_key(table, key):
    """Remove a key.

    :raises KeyError: If the key is missing.
    """
    with contextlib.suppress(AttributeError):
        table.pop(key)
    del table[key]


def plain(text):
    """Return the text.

    Raises:
        TypeError: If text is not a string.
    """
    return text.upper()
