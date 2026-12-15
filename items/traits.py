"""Parse and normalize item traits (U322).

Traits are stored as comma separated text. Older data and agent proposals may
hold a printed Python list such as ``['Weapon', 'Handaxe']``. These helpers
read both forms.
"""

import ast
import re
import zlib

PALETTE = [
    ("red", "Red"),
    ("orange", "Orange"),
    ("gold", "Gold"),
    ("green", "Green"),
    ("teal", "Teal"),
    ("blue", "Blue"),
    ("purple", "Purple"),
    ("pink", "Pink"),
]

PALETTE_KEYS = [key for key, _label in PALETTE]

_PRINTED_LIST = re.compile(r"^\s*\[.*\]\s*$")
_QUOTES = "'\""


def _clean_part(part):
    text = str(part).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in _QUOTES:
        text = text[1:-1].strip()
    return text


def _split_line(line):
    if _PRINTED_LIST.match(line):
        try:
            parsed = ast.literal_eval(line.strip())
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            parsed = None
        if isinstance(parsed, (list, tuple)):
            return [str(item) for item in parsed]
        return line.strip()[1:-1].split(",")
    return line.split(",")


def parse_traits(value):
    """Return the trait names in ``value``: trimmed, no blanks, no case duplicates."""

    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        raw = [str(item) for item in value]
    else:
        raw = []
        for line in str(value).splitlines():
            raw.extend(_split_line(line))
    seen = set()
    result = []
    for part in raw:
        name = _clean_part(part)
        key = name.casefold()
        if not name or key in seen:
            continue
        seen.add(key)
        result.append(name)
    return result


def normalize_traits(value):
    """Comma separated text for ``value``."""

    return ", ".join(parse_traits(value))


def default_color(name):
    """Stable palette key for a trait name, the same in every process."""

    index = zlib.crc32(str(name).casefold().encode("utf-8")) % len(PALETTE_KEYS)
    return PALETTE_KEYS[index]
