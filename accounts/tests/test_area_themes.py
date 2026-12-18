import pathlib

import pytest
from django.conf import settings

from accounts.design_tokens import read_tokens
from core import area_themes
from core.area_themes import contrast_failures, guide_palettes, theme_blocks

pytestmark = [pytest.mark.story("U622")]

ROOT = pathlib.Path(__file__).resolve().parents[2]
AREAS = ("shops", "sessions", "catalogue", "sheet")

GOOD = {
    "surface": "#ffffff",
    "panel": "#ffffff",
    "text": "#000000",
    "muted": "#444444",
    "accent": "#8c1f1a",
    "frame": "#222222",
    "on-frame": "#ffffff",
    "texture": "#eeeeee",
    "trim": "#ff0000",
}


def _css(values, root=".wm-theme-x"):
    body = "".join(f"  --wm-area-{k}: {v};\n" for k, v in values.items())
    return f"{root} {{\n{body}}}\n"


def test_theme_blocks_read_light_and_dark():
    dark = {**GOOD, "surface": "#000000"}
    css = _css(GOOD) + _css(dark, '[data-bs-theme="dark"] .wm-theme-x')
    light_values, dark_values = theme_blocks(css, ".wm-theme-x")
    assert light_values["surface"] == "#ffffff"
    assert dark_values["surface"] == "#000000"


def test_good_palette_passes():
    assert contrast_failures(GOOD) == []


def test_failing_pair_is_reported():
    failures = contrast_failures({**GOOD, "muted": "#dddddd"})
    assert any("muted on surface" in f for f in failures)


def test_missing_role_is_reported():
    values = {k: v for k, v in GOOD.items() if k != "trim"}
    assert "missing roles: trim" in contrast_failures(values)[0]


def test_var_value_is_reported():
    failures = contrast_failures({**GOOD, "text": "var(--wm-text)"})
    assert any("not a literal" in f for f in failures)


def test_site_colour_on_surface_is_checked():
    site = {f"--wm-{n}": "#eeeeee" for n in area_themes.SITE_TEXT}
    assert any("--wm-coin-cp on surface" in f for f in contrast_failures(GOOD, site))


def test_css_that_differs_from_guide_is_reported(tmp_path, monkeypatch):
    shops_light, shops_dark = guide_palettes()["shops"]
    css_file = tmp_path / "shops.css"
    css_file.write_text(
        _css({**shops_light, "trim": "#000001"}, ".wm-theme-shops")
        + _css(shops_dark, '[data-bs-theme="dark"] .wm-theme-shops')
    )
    real_find = area_themes.finders.find
    monkeypatch.setattr(
        "core.area_themes.finders.find",
        lambda name: str(css_file) if name == "x.css" else real_find(name),
    )
    failures = area_themes.area_theme_failures("shops", "x.css", ".wm-theme-shops")
    assert failures == ["light trim: css #000001 differs from guide #b8322e"]


def test_guide_has_the_four_themes():
    assert set(guide_palettes()) == set(AREAS)


@pytest.mark.parametrize("area", AREAS)
def test_guide_palette_passes(area):
    light, dark = guide_palettes()[area]
    assert contrast_failures(light, read_tokens()) == []
    assert contrast_failures(dark) == []


@pytest.mark.story("U621")
def test_print_css_resets_themed_areas():
    css = (pathlib.Path(settings.BASE_DIR) / "static/css/print.css").read_text()
    block = css[css.index("Area themes") :]
    assert "@media print" in block
    for rule in (
        "transform: none !important",
        "background: none !important",
        "box-shadow: none !important",
        "color: #000",
    ):
        assert rule in block
    assert ".wm-themed-decor" in block
