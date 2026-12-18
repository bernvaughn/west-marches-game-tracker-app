"""Contrast checks for the area themes (docs/design/AREA_THEMES.md).

Each theme child calls `area_theme_failures` from its own test file.
"""

import re
from pathlib import Path

from django.contrib.staticfiles import finders

from accounts.design_tokens import contrast_ratio, read_tokens

GUIDE = Path(__file__).resolve().parent.parent / "docs" / "design" / "AREA_THEMES.md"

ROLES = (
    "surface",
    "panel",
    "text",
    "muted",
    "accent",
    "frame",
    "on-frame",
    "texture",
    "trim",
)

TEXT_PAIRS = [
    (fg, bg) for fg in ("text", "muted", "accent") for bg in ("surface", "panel", "texture")
] + [("on-frame", "frame")]
NON_TEXT_PAIRS = [("frame", "surface")]

SITE_TEXT = (
    "coin-cp",
    "coin-sp",
    "coin-gp",
    "coin-pp-text",
    "success",
    "warning",
    "danger",
    "info",
    "accent",
    "text-muted",
)
SITE_BACKGROUNDS = ("surface", "panel")

TEXT_MIN = 4.5
NON_TEXT_MIN = 3.0

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_DECL = re.compile(r"--wm-area-([a-z-]+)\s*:\s*([^;]+);")
_ROW = re.compile(r"^\|\s*`--wm-area-([a-z-]+)`\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|", re.M)
_HEADING = re.compile(r"^### ([A-Za-z]+):", re.M)


def _block_values(css_text, selector):
    """Return {role: value} for the rule whose selector is exactly `selector`."""
    values = {}
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", css_text):
        selectors = [s.strip() for s in match.group(1).split(",")]
        if selector in selectors:
            values.update({role: val.strip() for role, val in _DECL.findall(match.group(2))})
    return values


def theme_blocks(css_text, root):
    """Return (light, dark) dicts of role to value for the theme root `root`."""
    css_text = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
    light = _block_values(css_text, root)
    dark = _block_values(css_text, f'[data-bs-theme="dark"] {root}')
    return light, dark


def guide_palettes(path=None):
    """Parse the guide into {area: (light, dark)} dicts of role to hex."""
    text = Path(path or GUIDE).read_text(encoding="utf-8")
    parts = _HEADING.split(text)
    palettes = {}
    for area, body in zip(parts[1::2], parts[2::2], strict=True):
        rows = _ROW.findall(body)
        palettes[area.lower()] = (
            {role: light for role, light, _ in rows},
            {role: dark for role, _, dark in rows},
        )
    return palettes


def contrast_failures(values, site=None):
    """Return readable failures for one palette (light or dark).

    `site` is a token dict. When given, each SITE_TEXT colour needs 4.5:1 on surface and panel.
    """
    failures = []
    missing = [role for role in ROLES if role not in values]
    if missing:
        return [f"missing roles: {', '.join(missing)}"]
    bad = [role for role in ROLES if not _HEX.match(values[role])]
    if bad:
        return [f"{role} is not a literal #rrggbb: {values[role]}" for role in bad]
    for fg, bg in TEXT_PAIRS:
        ratio = contrast_ratio(values[fg], values[bg])
        if ratio < TEXT_MIN:
            failures.append(f"{fg} on {bg} is {ratio:.2f}:1, needs {TEXT_MIN}:1")
    for fg, bg in NON_TEXT_PAIRS:
        ratio = contrast_ratio(values[fg], values[bg])
        if ratio < NON_TEXT_MIN:
            failures.append(f"{fg} on {bg} is {ratio:.2f}:1, needs {NON_TEXT_MIN}:1")
    for name in SITE_TEXT if site else ():
        colour = site.get(f"--wm-{name}", "")
        if not _HEX.match(colour):
            failures.append(f"site colour --wm-{name} is not a literal #rrggbb: {colour}")
            continue
        for bg in SITE_BACKGROUNDS:
            ratio = contrast_ratio(colour, values[bg])
            if ratio < TEXT_MIN:
                failures.append(f"--wm-{name} on {bg} is {ratio:.2f}:1, needs {TEXT_MIN}:1")
    return failures


def area_theme_failures(area, css, root, site_light=None, site_dark=None):
    """Check one area's theme CSS, light and dark, and compare it with the guide."""
    path = finders.find(css)
    if not path:
        return [f"{css} not found"]
    light, dark = theme_blocks(Path(path).read_text(encoding="utf-8"), root)
    failures = [f"light: {f}" for f in contrast_failures(light, site_light or read_tokens())]
    failures += [f"dark: {f}" for f in contrast_failures(dark, site_dark)]
    guide = guide_palettes().get(area)
    if guide is None:
        return failures + [f"{area} is not in the guide"]
    for mode, css_values, guide_values in (("light", light, guide[0]), ("dark", dark, guide[1])):
        for role in ROLES:
            if css_values.get(role, "").lower() != guide_values.get(role, "").lower():
                failures.append(
                    f"{mode} {role}: css {css_values.get(role)} differs from guide "
                    f"{guide_values.get(role)}"
                )
    return failures
