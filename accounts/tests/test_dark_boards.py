"""Dark mode on the quest corkboard and the downtime chalkboard (story U615)."""

import re
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders

from accounts.design_tokens import contrast_ratio, read_tokens
from downtime.wheel import COLOURS, NEUTRAL

QUESTS_CSS = Path(finders.find("css/areas/quests.css"))
DOWNTIME_CSS = Path(finders.find("css/areas/downtime.css"))

# (foreground token, background token): every pair must pass 4.5:1 in dark.
DARK_BOARD_PAIRS = [
    ("text", "notice-paper"),
    ("accent", "notice-paper"),
    ("success", "notice-paper"),
    ("danger", "notice-paper"),
    ("chalk", "slate"),
    ("chalk-muted", "slate"),
    ("chalk-accent", "slate"),
    ("chalk", "slate-edge"),
    ("chalk-muted", "slate-edge"),
    ("chalk-accent", "slate-edge"),
    # Primary chalk button: slate text on the chalk-accent button.
    ("slate", "chalk-accent"),
]


def _token_colour(tokens, name):
    key = name if name.startswith("--wm-") else f"--wm-{name}"
    value = tokens[key]
    assert value.startswith("#"), f"{key} is {value!r}"
    return value


@pytest.mark.story("U615")
@pytest.mark.parametrize("fg,bg", DARK_BOARD_PAIRS)
def test_dark_board_text_pairs_pass_aa(fg, bg):
    tokens = read_tokens("dark")
    assert contrast_ratio(_token_colour(tokens, fg), _token_colour(tokens, bg)) >= 4.5


def _strip_var(colour):
    assert colour.startswith("var(") and colour.endswith(")")
    return colour[4:-1]


@pytest.mark.story("U615")
def test_wheel_label_reads_on_every_slice():
    css = DOWNTIME_CSS.read_text(encoding="utf-8")
    match = re.search(r"\.wm-wheel-label\s*\{[^}]*?fill:\s*var\((--wm-[a-z0-9-]+)\)", css)
    assert match, ".wm-wheel-label must set fill to a design token"
    label_fill = match.group(1)

    for colour in COLOURS:
        bg_token = _strip_var(colour)
        for theme in ("light", "dark"):
            tokens = read_tokens(theme)
            ratio = contrast_ratio(tokens[label_fill], tokens[bg_token])
            assert ratio >= 4.5, (
                f"wheel label {label_fill} on {bg_token} is {ratio:.2f}:1 in {theme}"
            )

    bg_token = _strip_var(NEUTRAL)
    tokens = read_tokens("dark")
    ratio = contrast_ratio(tokens[label_fill], tokens[bg_token])
    assert ratio >= 4.5, f"wheel label {label_fill} on {bg_token} is {ratio:.2f}:1 in dark"


def _remove_print_blocks(css):
    """Strip @media print { ... } blocks, matching nested braces."""
    while True:
        match = re.search(r"@media\s+print\s*\{", css)
        if not match:
            return css
        end = match.end() - 1  # the opening brace
        depth = 0
        for i in range(end, len(css)):
            if css[i] == "{":
                depth += 1
            elif css[i] == "}":
                depth -= 1
                if depth == 0:
                    break
        css = css[: match.start()] + css[i + 1 :]


_HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{3,6}(?![0-9a-fA-F])")


@pytest.mark.story("U615")
def test_board_css_has_no_hard_coded_colours():
    for path in (DOWNTIME_CSS, QUESTS_CSS):
        css = _remove_print_blocks(path.read_text(encoding="utf-8"))
        assert not _HEX_COLOUR.search(css), (
            f"{path.name} still has hard-coded colours outside print blocks"
        )


@pytest.mark.story("U615")
def test_wheel_strokes_follow_the_theme():
    css = DOWNTIME_CSS.read_text(encoding="utf-8")
    assert ".wm-wheel-disc path { stroke: var(--wm-surface-raised); }" in css
    pointer = (
        ".wm-wheel-pointer { fill: var(--wm-text); "
        "stroke: var(--wm-surface-raised); stroke-width: 1; }"
    )
    assert pointer in css


def _rgb(hex_colour):
    h = hex_colour.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def _to_hex(rgb):
    return f"#{round(rgb[0]):02x}{round(rgb[1]):02x}{round(rgb[2]):02x}"


def _blend(top, bottom, alpha):
    return tuple(alpha * t + (1 - alpha) * b for t, b in zip(top, bottom, strict=False))


@pytest.mark.story("U615")
def test_faded_notice_reads_in_dark():
    css = QUESTS_CSS.read_text(encoding="utf-8")
    match = re.search(
        r'\[data-bs-theme="dark"\]\s*\.wm-notice--faded\s*\{\s*opacity:\s*([0-9.]+)', css
    )
    assert match, "dark mode must set an opacity on .wm-notice--faded"
    opacity = float(match.group(1))

    tokens = read_tokens("dark")
    text = _rgb(_token_colour(tokens, "text-muted"))
    paper = _rgb(_token_colour(tokens, "notice-paper"))

    for background in ("surface-sunken", "board-cork"):
        visible = _blend(paper, _rgb(_token_colour(tokens, background)), opacity)
        ratio = contrast_ratio(_to_hex(text), _to_hex(visible))
        assert ratio >= 4.5, (
            f"text-muted on the faded notice over {background} is {ratio:.2f}:1 in dark"
        )
