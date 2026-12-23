"""Build a small icon file that holds only the Bootstrap icons the site uses."""

import re
from pathlib import Path

from django.conf import settings

from config.static_bundles import _read, _write

VENDOR_SPRITE = "vendor/bootstrap-icons-1.11.3/bootstrap-icons.svg"
ICON_SPRITE = "bundles/icons.svg"

# Names that the scan cannot see. item_picker.js builds the "#box" id from parts.
EXTRA_ICONS = ("box",)

SKIP_DIRS = {
    ".venv",
    "venv",
    "staticfiles",
    "node_modules",
    ".git",
    ".ch-session",
    "migrations",
    "tests",
    "vendor",
    "__pycache__",
}
SCAN_SUFFIXES = {".html", ".py", ".js"}

_SYMBOL_RE = re.compile(r'<symbol\b[^>]*\bid="([^"]+)"[^>]*>.*?</symbol>', re.S)
_TEMPLATE_NAME_RE = re.compile(r'icon\.html"\s+with\s+name="([^"]+)"')
_QUOTED_RE = re.compile(r"""["']#?([a-z0-9][a-z0-9-]*)["']""")
_FRAGMENT_RE = re.compile(r"\.svg#([a-z0-9-]+)")


def vendor_symbols(text):
    """Return {icon name: symbol xml} for the vendor sprite text."""
    return {m.group(1): m.group(0) for m in _SYMBOL_RE.finditer(text)}


def _source_files(suffixes):
    base = Path(settings.BASE_DIR)
    for path in base.rglob("*"):
        if path.suffix not in suffixes or not path.is_file():
            continue
        rel = path.relative_to(base)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]):
            continue
        if rel.name.startswith("test_") or rel.name == "conftest.py":
            continue
        yield path


def template_literal_names():
    """Return {name: sorted files} for names given as literals to icon.html."""
    found = {}
    base = Path(settings.BASE_DIR)
    for path in _source_files({".html"}):
        for name in _TEMPLATE_NAME_RE.findall(path.read_text(encoding="utf-8")):
            found.setdefault(name, set()).add(str(path.relative_to(base)))
    return {name: sorted(files) for name, files in found.items()}


def names_in_use(symbols):
    """Return the icon names the site may draw. Over-inclusion only adds a few bytes."""
    names = set(EXTRA_ICONS) | set(template_literal_names())
    for path in _source_files(SCAN_SUFFIXES):
        text = path.read_text(encoding="utf-8")
        names.update(_QUOTED_RE.findall(text))
        names.update(_FRAGMENT_RE.findall(text))
    return {name for name in names if name in symbols} | set(EXTRA_ICONS)


def build_icon_sprite(storage):
    """Write the small icon file next to the bundles. Return the names written."""
    text = _read(storage, VENDOR_SPRITE)
    symbols = vendor_symbols(text)
    root = re.match(r"\s*(?:<\?xml[^>]*\?>\s*)?<svg\b[^>]*>", text)
    if not root:
        raise RuntimeError(f"No <svg> root found in {VENDOR_SPRITE}")
    chosen = "".join(symbols[name] for name in sorted(names_in_use(symbols)))
    _write(storage, ICON_SPRITE, f"{root.group(0)}{chosen}</svg>\n")
    return [ICON_SPRITE]
