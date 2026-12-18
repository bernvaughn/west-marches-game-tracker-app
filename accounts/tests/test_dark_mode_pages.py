"""Dark mode contract (D4): ensure listed CSS files have no hard-coded colours."""

import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]

# ----------------------------------------------------------------------
# Allowed literals per file (hex, rgb, rgba, white, black)
# ----------------------------------------------------------------------
ALLOWED = {
    # goals.css – the three warning colours are allowed; everything else must be var() or tokens
    ("static/css/areas/goals.css", "#fff4d6"),
    ("static/css/areas/goals.css", "#d99a00"),
    ("static/css/areas/goals.css", "#4a3500"),
    # accounts.css – no hard-coded colour literals are allowed (they are var()/token based)
    # build_choices.css – the #0d6efd focus‑ring colour is allowed
    ("static/css/areas/build_choices.css", "#0d6efd"),
    # coin_spinner.css – the spinner colours are allowed
    ("static/css/coin_spinner.css", "#1a1a1a"),
    ("static/css/coin_spinner.css", "#333"),
    ("static/css/coin_spinner.css", "#e0e0e0"),
    ("static/css/coin_spinner.css", "#d4a017"),
    ("static/css/coin_spinner.css", "#c0c0c0"),
    ("static/css/coin_spinner.css", "#b87333"),
    ("static/css/coin_spinner.css", "#e6e6fa"),
    # Any rgba literal is allowed (shadows, etc.)
    # white / black literals are also allowed globally
}


# ----------------------------------------------------------------------
# Helper: strip @media print blocks
# ----------------------------------------------------------------------
def strip_media_print(css: str) -> str:
    in_print = False
    lines = []
    for line in css.splitlines():
        if re.search(r"@media print", line):
            in_print = True
            continue
        if in_print:
            if line.strip() == "}":
                in_print = False
            continue
        lines.append(line)
    return "\n".join(lines)


# ----------------------------------------------------------------------
# Helper: strip var(--x, <fallback>) fallbacks – keep the token name
# ----------------------------------------------------------------------
def strip_var_fallbacks(css: str) -> str:
    # Replace var(--x, <fallback>) with just --x
    def repl(match):
        return match.group(1)  # the token name before the comma

    return re.sub(r"var\(\s*--([a-z0-9-]+)\s*,\s*[^)]*\)", r"--\1", css)


# ----------------------------------------------------------------------
# Helper: extract literal colour values (hex, rgb, rgba, white, black) from CSS
# ----------------------------------------------------------------------
# Matches: hex (#RRGGBB or #RGB), rgb(...), rgba(...), white, black
HEX_RE = r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b"
RGB_RE = r"rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*(?:,\s*[\d.]+\s*)?\)"
NAMED_RE = r"\b(?:white|black)\b"
LITERAL_PATTERN = re.compile(HEX_RE + r"|" + RGB_RE + r"|" + NAMED_RE)


def extract_literals(css: str):
    """Yield all literal colour values found in css."""
    for match in LITERAL_PATTERN.finditer(css):
        yield match.group(0).lower()


# ----------------------------------------------------------------------
# Helper: determine if a literal is allowed for a given file
# ----------------------------------------------------------------------
def is_allowed(file_path: str, literal: str) -> bool:
    """Return True if literal is allowed for the given file path."""
    if (file_path, literal) in ALLOWED:
        return True
    if literal.lower().startswith("rgba(") and literal.lower().endswith(")"):
        return True
    if literal in ("white", "black"):
        return True
    return False


# ----------------------------------------------------------------------
# Main test: ensure no disallowed literals exist in each CSS file
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "file_path",
    [
        "static/css/areas/goals.css",
        "static/css/areas/accounts.css",
        "static/css/areas/build_choices.css",
        "static/css/coin_spinner.css",
    ],
)
def test_no_disallowed_literals(file_path):
    css_path = pathlib.Path(ROOT) / file_path
    css = css_path.read_text(encoding="utf-8")

    # 1. strip @media print blocks
    css = strip_media_print(css)

    # 2. strip var(--x, <fallback>) fallbacks – keep the token name
    css = strip_var_fallbacks(css)

    # 3. collect literals, ignoring those inside [data-bs-theme="dark"] blocks
    literals = []
    in_dark_block = False
    for line in css.splitlines():
        if '[data-bs-theme="dark"]' in line:
            in_dark_block = True
        if in_dark_block:
            continue
        literals.extend(extract_literals(line))

    # 4. check each literal against ALLOWED dict
    for literal in literals:
        if not is_allowed(file_path, literal):
            pytest.fail(
                f"Disallowed literal {literal!r} found in {file_path}. "
                f"Allowed literals: {[lit for _f, lit in ALLOWED if _f == file_path]}"
            )
