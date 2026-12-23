"""File checks for the phone fold helpers (U904)."""

import re
from pathlib import Path

import pytest
from django.conf import settings

from config.static_bundles import GLOBAL_JS

pytestmark = pytest.mark.story("U904")

BASE = Path(settings.BASE_DIR)
CSS = (BASE / "static" / "css" / "components.css").read_text()
MARKER = "/* Phone fold helpers (U904)."
MEDIA = "@media screen and (scripting: enabled) and (max-width: 575.98px) {"
ALLOWED = {"5", "10", "15", "20"}
LIMIT_RE = re.compile(r"""data-wm-phone-limit\s*=\s*["']([^"']*)["']""")


def _bad_limits(text):
    return [n for n in LIMIT_RE.findall(text) if n not in ALLOWED]


def test_script_is_in_the_global_bundle():
    assert ("js/phone_fold.js", "") in GLOBAL_JS
    assert (BASE / "static" / "js" / "phone_fold.js").exists()


def test_css_block_is_last_and_has_a_rule_for_each_limit():
    block = CSS[CSS.index(MARKER) :]
    assert block.count(MARKER) == 1
    assert MEDIA in block
    for n in ALLOWED:
        assert f'[data-wm-phone-limit="{n}"]' in block


def test_hide_rules_sit_inside_the_media_query():
    block = CSS[CSS.index(MARKER) :]
    start = block.index(MEDIA)
    inside = block[start : block.index("\n}\n", start)]
    outside = block.replace(inside, "")
    assert "display: none" in inside
    assert "[data-wm-phone-limit" not in outside
    assert "[data-wm-phone-fold" not in outside


def test_templates_use_an_allowed_limit():
    bad = []
    for path in BASE.rglob("*.html"):
        if ".venv" in path.parts or "node_modules" in path.parts:
            continue
        if _bad_limits(path.read_text(errors="ignore")):
            bad.append(str(path))
    assert bad == []


def test_bad_limit_is_found():
    assert _bad_limits('<tbody data-wm-phone-limit="12">') == ["12"]
    assert _bad_limits('<tbody data-wm-phone-limit="10">') == []
