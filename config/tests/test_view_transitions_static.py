"""Static checks for the page cross-fade (U970)."""

from pathlib import Path

import pytest

pytestmark = pytest.mark.story("U970")

ROOT = Path(__file__).resolve().parents[2]
COMPONENTS = (ROOT / "static/css/components.css").read_text()
BOTTOM = (ROOT / "static/css/bottom_bar.css").read_text()


def _block(text, header):
    start = text.index(header)
    open_at = text.index("{", start)
    depth = 0
    for i in range(open_at, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[open_at + 1 : i]
    raise AssertionError("unbalanced braces")


def test_view_transition_rule_is_inside_reduced_motion_query():
    block = _block(COMPONENTS, "@media (prefers-reduced-motion: no-preference)")
    assert "@view-transition" in block
    assert "navigation: auto" in block
    assert COMPONENTS.count("@view-transition") == 1


def test_bar_names_are_set_once():
    assert COMPONENTS.count("view-transition-name: wm-top-bar") == 1
    assert BOTTOM.count("view-transition-name: wm-bottom-bar") == 1


def test_no_hx_boost_in_base_template():
    assert "hx-boost" not in (ROOT / "templates/base.html").read_text()
