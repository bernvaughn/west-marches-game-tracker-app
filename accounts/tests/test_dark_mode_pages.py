"""Dark mode contract (D4): ensure listed CSS files have no
hard-coded colours that break readability in dark mode."""

import pathlib
import re

import pytest

from accounts.design_tokens import contrast_ratio, read_tokens

ROOT = pathlib.Path(__file__).resolve().parents[2]

# ----------------------------------------------------------------------
# All CSS files that must pass the dark-mode contract
# (from the task description)
# ----------------------------------------------------------------------
CSS_FILES = [
    "static/css/areas/accounts.css",
    "static/css/areas/goals.css",
    "static/css/areas/memorial.css",
    "static/css/areas/containers.css",
    "static/css/areas/year-review.css",
    "static/css/areas/agent.css",
    "static/css/areas/build_choices.css",
    "static/css/areas/build_features.css",
    "static/css/areas/build_skills.css",
    "static/css/areas/build_history.css",
    "static/css/bottom_bar.css",
    "static/css/nav_roles.css",
    "static/css/entry_lines.css",
    "static/css/coin_spinner.css",
    "static/css/container_fanfare.css",
]

# ----------------------------------------------------------------------
# Explicit ALLOWED dict: (file, literal) -> reason
# Only these hard-coded colour literals are permitted outside @media print
# and [data-bs-theme="dark"] blocks. Everything else must be a token/var.
# ----------------------------------------------------------------------
ALLOWED = {
    # goals.css – the three warning colours are allowed in the light rule;
    # the dark override uses tokens (--wm-warning-bg, --wm-warning, --wm-text)
    ("static/css/areas/goals.css", "#fff4d6"): "light .goal-give-warning background",
    ("static/css/areas/goals.css", "#d99a00"): "light .goal-give-warning border",
    ("static/css/areas/goals.css", "#4a3500"): "light .goal-give-warning text",
    # build_choices.css – focus ring colour passes 3:1 in dark
    ("static/css/areas/build_choices.css", "#0d6efd"): "focus ring",
    # coin_spinner.css – the spinner widget is dark in both modes
    ("static/css/coin_spinner.css", "#1a1a1a"): "wheel background",
    ("static/css/coin_spinner.css", "#333"): "wheel border",
    ("static/css/coin_spinner.css", "#e0e0e0"): "digit text",
    ("static/css/coin_spinner.css", "#d4a017"): "gp unit",
    ("static/css/coin_spinner.css", "#c0c0c0"): "sp unit",
    ("static/css/coin_spinner.css", "#b87333"): "cp unit",
    ("static/css/coin_spinner.css", "#e6e6fa"): "pp unit",
    # containers.css – rgba shadow
    ("static/css/areas/containers.css", "rgba(0, 0, 0, 0.15)"): "chest shadow",
    # nav_roles.css – rgba shadow
    ("static/css/nav_roles.css", "rgba(0, 0, 0, 0.15)"): "role badge shadow",
    # white-space property occurrences (not actual colour values)
    ("static/css/nav_roles.css", "white"): "white-space property",
    ("static/css/areas/accounts.css", "white"): "white-space property",
    ("static/css/areas/agent.css", "white"): "white-space property",
    # container_fanfare.css – rgba shadow
    ("static/css/container_fanfare.css", "rgba(0, 0, 0, 0.3)"): "fanfare shadow",
    # year_review.css – black inside @media print (excluded anyway, but listed)
    ("static/css/areas/year-review.css", "black"): "print-only",
}


# ----------------------------------------------------------------------
# Helper: strip @media print { ... } blocks using brace matching
# ----------------------------------------------------------------------
def strip_media_print(css: str) -> str:
    out = []
    i = 0
    n = len(css)
    while i < n:
        if css.startswith("@media print", i):
            # find opening brace
            brace_pos = css.find("{", i)
            if brace_pos == -1:
                break
            depth = 1
            i = brace_pos + 1
            while i < n and depth > 0:
                if css[i] == "{":
                    depth += 1
                elif css[i] == "}":
                    depth -= 1
                i += 1
            continue
        out.append(css[i])
        i += 1
    return "".join(out)


# ----------------------------------------------------------------------
# Helper: strip [data-bs-theme="dark"] { ... } blocks using brace matching
# ----------------------------------------------------------------------
def strip_dark_blocks(css: str) -> str:
    out = []
    i = 0
    n = len(css)
    while i < n:
        if '[data-bs-theme="dark"]' in css[i : i + 40]:
            # find the selector's opening brace
            brace_pos = css.find("{", i)
            if brace_pos == -1:
                out.append(css[i:])
                break
            depth = 1
            i = brace_pos + 1
            while i < n and depth > 0:
                if css[i] == "{":
                    depth += 1
                elif css[i] == "}":
                    depth -= 1
                i += 1
            continue
        out.append(css[i])
        i += 1
    return "".join(out)


# ----------------------------------------------------------------------
# Helper: strip var(--x, <fallback>) fallbacks – keep the token name
# ----------------------------------------------------------------------
def strip_var_fallbacks(css: str) -> str:
    return re.sub(r"var\(\s*--([a-z0-9-]+)\s*,\s*[^)]*\)", r"--\1", css)


# ----------------------------------------------------------------------
# Helper: extract literal colour values (hex, rgb, rgba, white, black) from CSS
# ----------------------------------------------------------------------
HEX_RE = r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b"
RGB_RE = r"rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*(?:,\s*[\d.]+\s*)?\)"
NAMED_RE = r"\b(?:white|black)\b"
LITERAL_PATTERN = re.compile(HEX_RE + r"|" + RGB_RE + r"|" + NAMED_RE)


def extract_literals(css: str):
    """Yield all literal colour values found in css."""
    for match in LITERAL_PATTERN.finditer(css):
        yield match.group(0).lower()


# ----------------------------------------------------------------------
# Main test: ensure no disallowed literals exist in each CSS file
# ----------------------------------------------------------------------
@pytest.mark.story("U616")
@pytest.mark.parametrize("file_path", CSS_FILES)
def test_no_disallowed_literals(file_path):
    css_path = pathlib.Path(ROOT) / file_path
    css = css_path.read_text(encoding="utf-8")

    # 1. strip @media print blocks
    css = strip_media_print(css)

    # 2. strip [data-bs-theme="dark"] blocks
    css = strip_dark_blocks(css)

    # 3. strip var(--x, <fallback>) fallbacks – keep the token name
    css = strip_var_fallbacks(css)

    # 4. collect literals
    literals = list(extract_literals(css))

    # 5. check each literal against ALLOWED dict
    for literal in literals:
        if (file_path, literal) not in ALLOWED:
            pytest.fail(
                f"Disallowed literal {literal!r} found in {file_path}. "
                f"Allowed: {[lit for (f, lit), r in ALLOWED.items() if f == file_path]}"
            )


# ----------------------------------------------------------------------
# Contract checks from the plan
# ----------------------------------------------------------------------
@pytest.mark.story("U616")
def test_build_choices_focus_ring_contrast():
    """#0d6efd has at least 3:1 against dark --wm-surface, --wm-surface-raised,
    --wm-surface-sunken."""
    dark = read_tokens("dark")
    ring = "#0d6efd"
    for surface in ("--wm-surface", "--wm-surface-raised", "--wm-surface-sunken"):
        ratio = contrast_ratio(ring, dark[surface])
        assert ratio >= 3, f"{ring} on {surface} ({dark[surface]}) is {ratio:.2f}:1"


@pytest.mark.story("U616")
def test_goals_warning_dark_rule_contrast():
    """goals.css has the dark .goal-give-warning rule. Text passes 4.5:1,
    border 3:1 in dark."""
    dark = read_tokens("dark")
    text = dark["--wm-text"]
    border = dark["--wm-warning"]
    bg = dark["--wm-warning-bg"]
    assert contrast_ratio(text, bg) >= 4.5, f"text on warning-bg {contrast_ratio(text, bg):.2f}:1"
    assert contrast_ratio(border, bg) >= 3, (
        f"border on warning-bg {contrast_ratio(border, bg):.2f}:1"
    )


@pytest.mark.story("U616")
def test_goals_light_warning_colours_unchanged():
    """The light .goal-give-warning rule keeps #fff4d6, #d99a00, #4a3500."""
    css_path = pathlib.Path(ROOT) / "static/css/areas/goals.css"
    css = css_path.read_text(encoding="utf-8")
    # Find the light .goal-give-warning rule (not inside dark block)
    in_dark = False
    for line in css.splitlines():
        if '[data-bs-theme="dark"]' in line:
            in_dark = True
            continue
        if in_dark and "}" in line:
            in_dark = False
            continue
        if not in_dark and ".goal-give-warning" in line and "{" in line:
            # Found the light rule, now collect until its closing brace
            rule_lines = []
            depth = 0
            idx = css.splitlines().index(line)
            for ln in css.splitlines()[idx:]:
                rule_lines.append(ln)
                depth += ln.count("{") - ln.count("}")
                if depth == 0:
                    break
            rule = "\n".join(rule_lines)
            assert "#fff4d6" in rule, "light background #fff4d6 missing"
            assert "#d99a00" in rule, "light border #d99a00 missing"
            assert "#4a3500" in rule, "light text #4a3500 missing"
            return
    pytest.fail("Could not find light .goal-give-warning rule")


@pytest.mark.story("U616")
def test_accounts_dark_selectors_start_with_data_bs_theme():
    """accounts.css dark selectors start with [data-bs-theme="dark"]."""
    css_path = pathlib.Path(ROOT) / "static/css/areas/accounts.css"
    css = css_path.read_text(encoding="utf-8")
    for line in css.splitlines():
        stripped = line.strip()
        if stripped.startswith('[data-bs-theme="dark"]'):
            assert any(
                selector in stripped
                for selector in (".bg-light:not(.text-dark)", ".btn-outline-dark")
            ), f"dark rule missing expected selector: {stripped}"


@pytest.mark.story("U616")
def test_accounts_text_on_surface_sunken_contrast():
    """--wm-text on --wm-surface-sunken passes 4.5:1 in dark."""
    dark = read_tokens("dark")
    ratio = contrast_ratio(dark["--wm-text"], dark["--wm-surface-sunken"])
    assert ratio >= 4.5, f"--wm-text on --wm-surface-sunken is {ratio:.2f}:1"
